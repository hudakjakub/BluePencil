"""Embedded progress and drag-out results for local document tools."""

from pathlib import Path

from PySide6.QtCore import QEasingCurve, QMimeData, QPoint, QRectF, Qt, QTimer, QUrl, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QDesktopServices, QDrag, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QBoxLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton, QSizePolicy,
    QVBoxLayout, QWidget,
)

from .i18n import _
from .tool_dialogs import format_compression_sizes


class _Checkmark(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(28, 28)
        self.animation = QVariantAnimation(self)
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.setDuration(300)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.valueChanged.connect(self.update)

    def paintEvent(self, event):
        progress = self.animation.currentValue()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(progress)
        painter.translate(14, 14)
        painter.scale(0.65 + 0.35 * progress, 0.65 + 0.35 * progress)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor('#dbf4ea'))
        painter.drawEllipse(QRectF(-13, -13, 26, 26))
        painter.setPen(QPen(QColor('#117559'), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPolyline([QPoint(-6, 0), QPoint(-2, 4), QPoint(6, -5)])
        painter.end()


def result_icon(folder):
    pixmap = QPixmap(72, 72)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor('#365f9e'), 1.6, Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(QColor('#e4edfb'))
    if folder:
        painter.drawPolygon([QPoint(3, 7), QPoint(14, 7), QPoint(17, 11), QPoint(33, 11),
                             QPoint(33, 30), QPoint(3, 30)])
        painter.drawLine(3, 15, 33, 15)
    else:
        painter.drawPolygon([QPoint(7, 3), QPoint(21, 3), QPoint(29, 11), QPoint(29, 33), QPoint(7, 33)])
        painter.drawPolyline([QPoint(21, 3), QPoint(21, 11), QPoint(29, 11)])
        painter.drawLine(12, 18, 24, 18)
        painter.drawLine(12, 23, 21, 23)
    painter.end()
    return pixmap


class _Location(QLineEdit):
    """Keep the original path available to keyboard and mouse selection."""

    def paintEvent(self, event):
        if self.hasFocus() or self.hasSelectedText() or self.fontMetrics().horizontalAdvance(self.text()) <= self.width():
            super().paintEvent(event)
            return
        painter = QPainter(self)
        painter.setPen(QColor('#536884'))
        text = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideMiddle, self.width() - 4)
        painter.drawText(self.rect().adjusted(2, 0, -2, 0),
                         Qt.AlignmentFlag.AlignLeading | Qt.AlignmentFlag.AlignVCenter, text)
        painter.end()


class _OutputRow(QFrame):
    """Drag the icon or file name. The path remains selectable for copying."""

    def __init__(self):
        super().__init__()
        self.setObjectName('resultRow')
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.path = None
        self._press = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(10)
        self.icon = QLabel()
        self.icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(self.icon)
        info = QVBoxLayout()
        info.setSpacing(2)
        self.name = QLabel(textFormat=Qt.TextFormat.PlainText)
        self.name.setObjectName('resultName')
        self.name.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        info.addWidget(self.name)
        self.location = _Location()
        self.location.setObjectName('resultLocation')
        self.location.setReadOnly(True)
        self.location.setCursor(Qt.CursorShape.IBeamCursor)
        info.addWidget(self.location)
        layout.addLayout(info, 1)

    def set_output(self, path):
        self.path = path
        self._press = None
        self.setToolTip(str(path))
        self.retranslate()
        self.icon.setPixmap(result_icon(path.is_dir()))
        self.location.setText(str(path))
        self._fit_name()

    def retranslate(self):
        if self.path:
            self.setAccessibleName(_('Uložené do {path}').format(path=self.path))
            self.setAccessibleDescription(_('Potiahnutím skopírujete výsledok.'))
            self.location.setAccessibleName(self.accessibleName())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = self.width() < 280
        margin = 6 if compact else 12
        self.layout().setContentsMargins(margin, 8, margin, 8)
        self.layout().setSpacing(5 if compact else 10)
        self.layout().activate()
        self._fit_name()

    def _fit_name(self):
        if self.path:
            self.name.setText(self.name.fontMetrics().elidedText(
                self.path.name, Qt.TextElideMode.ElideMiddle, self.name.width()))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press = event.position().toPoint()
        else:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self._press = None
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event):
        if self._press is None or not event.buttons() & Qt.MouseButton.LeftButton:
            return
        if (event.position().toPoint() - self._press).manhattanLength() < QApplication.startDragDistance():
            return
        self._press = None
        if self.path and self.path.exists():
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(str(self.path))])
            drag = QDrag(self)
            drag.setMimeData(mime)
            drag.setPixmap(self.icon.pixmap())
            drag.exec(Qt.DropAction.CopyAction)


class ToolResult(QWidget):
    finished = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._minimum = QTimer(self)
        self._minimum.setSingleShot(True)
        self._minimum.setTimerType(Qt.TimerType.PreciseTimer)
        self._minimum.timeout.connect(self._reveal)
        self.setStyleSheet('''
            QLabel#resultStatus { font-size: 17px; font-weight: 600; }
            QProgressBar { border: none; border-radius: 3px; background: #e4edfb; }
            QProgressBar::chunk { border-radius: 3px; background: #365f9e; }
            QFrame#resultRow { background: #f5f8fd; border: 1px solid #d5e0ef; border-radius: 7px; }
            QFrame#resultRow:hover { border-color: #6381ab; background: #edf4ff; }
            QLabel#resultName { font-size: 14px; font-weight: 600; }
            QLineEdit#resultLocation { padding: 0; border: none; background: transparent; color: #536884; }
            QLineEdit#resultLocation:focus { background: #ffffff; }
            QLabel#dragHint { color: #536884; }
        ''')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addStretch()
        title = QHBoxLayout()
        title.setSpacing(7)
        title.addStretch()
        self.check = _Checkmark()
        title.addWidget(self.check)
        self.status = QLabel()
        self.status.setObjectName('resultStatus')
        self.status.setWordWrap(True)
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.addWidget(self.status)
        title.addStretch()
        layout.addLayout(title)
        self.progress = QProgressBar()
        self.progress.setFixedHeight(6)
        self.progress.setTextVisible(False)
        layout.addWidget(self.progress)
        self.row = _OutputRow()
        layout.addWidget(self.row)
        self.footer = QHBoxLayout()
        self.hint = QLabel()
        self.hint.setObjectName('dragHint')
        self.hint.setWordWrap(True)
        self.hint.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.footer.addWidget(self.hint, 1)
        self.open_folder = QPushButton()
        self.open_folder.clicked.connect(self._open_folder)
        self.footer.addWidget(self.open_folder)
        layout.addLayout(self.footer)
        layout.addStretch()
        self.reset()
        self.retranslate()

    def retranslate(self):
        self.hint.setText(_('Potiahnutím skopírujete výsledok.'))
        self.open_folder.setText(_('Otvoriť priečinok'))
        self.row.retranslate()
        if self._running:
            self.status.setText(_('Spracúvam…'))
        elif self.path:
            self.status.setText(format_compression_sizes(self.sizes).replace(' · ', '\n'))
        self.progress.setAccessibleName(self.status.text())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = self.width() < 360
        self.layout().setSpacing(6 if compact else 10)
        self.footer.setDirection(QBoxLayout.Direction.TopToBottom if compact else QBoxLayout.Direction.LeftToRight)
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter if compact else
                               Qt.AlignmentFlag.AlignLeading | Qt.AlignmentFlag.AlignVCenter)

    def reset(self):
        self._minimum.stop()
        self.check.animation.stop()
        self.path = None
        self.sizes = None
        self.row.path = None
        self._running = False
        for widget in (self.check, self.status, self.progress, self.row, self.hint, self.open_folder):
            widget.hide()

    def start(self):
        self.reset()
        self._running = True
        self.retranslate()
        self.status.show()
        self.progress.setRange(0, 0)
        self.progress.show()
        self._minimum.start(1250)

    def complete(self, path: Path, sizes=None):
        if not self._running or self.path is not None:
            return
        self.path = Path(path).absolute()
        self.sizes = sizes
        if not self._minimum.isActive():
            self._reveal()

    def _reveal(self):
        if not self._running or self.path is None:
            return
        self._running = False
        self.retranslate()
        self.progress.setRange(0, 100)
        self.progress.setValue(100)
        self.row.set_output(self.path)
        self.row.show()
        self.hint.show()
        self.open_folder.show()
        self.check.show()
        self.check.animation.start()
        self.finished.emit()

    def _open_folder(self):
        if not self.path:
            return
        folder = self.path if self.path.is_dir() else self.path.parent
        if folder.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
