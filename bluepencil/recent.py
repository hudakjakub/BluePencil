"""Local history of PDFs saved from the editor."""
import ctypes
import os
from pathlib import Path
from stat import S_ISREG

from PySide6.QtCore import QDateTime, QLocale, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QSizePolicy, QToolButton, QVBoxLayout, QWidget,
)

from .i18n import _


_KEY = 'recent/pdfFiles'
_LIMIT = 10


def _local_pdf(path):
    if path.suffix.lower() != '.pdf' or not path.is_absolute() or path.as_posix().startswith('//'):
        return False
    # Skip mapped network drives before asking Windows for file metadata.
    return os.name != 'nt' or ctypes.windll.kernel32.GetDriveTypeW(path.anchor) in (2, 3, 6)


def _pdf_icon():
    icon = QPixmap(52, 64)
    icon.setDevicePixelRatio(2)
    icon.fill(Qt.GlobalColor.transparent)
    painter = QPainter(icon)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor('#bc4638'), 1.25, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    for x1, y1, x2, y2 in ((3, 2, 16, 2), (16, 2, 23, 9), (23, 9, 23, 30),
                           (23, 30, 3, 30), (3, 30, 3, 2), (16, 2, 16, 9), (16, 9, 23, 9)):
        painter.drawLine(x1, y1, x2, y2)
    font = QFont('Segoe UI')
    font.setPixelSize(9)
    font.setBold(True)
    painter.setFont(font)
    painter.drawText(0, 12, 26, 14, Qt.AlignmentFlag.AlignCenter, 'PDF')
    painter.end()
    return icon


class _ElidedLabel(QLabel):
    def __init__(self, value, name):
        super().__init__(textFormat=Qt.TextFormat.PlainText)
        self.value = value
        self.setObjectName(name)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def resizeEvent(self, event):
        self.setText(self.fontMetrics().elidedText(self.value, Qt.TextElideMode.ElideMiddle, self.width()))
        super().resizeEvent(event)


class _FileList(QListWidget):
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.updateEditorGeometries()

    def keyPressEvent(self, event):
        if self.currentItem() and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.itemClicked.emit(self.currentItem())
            return
        super().keyPressEvent(event)


class RecentFiles(QWidget):
    selected = Signal(str)

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self._icon = _pdf_icon()
        self.setMaximumSize(900, 310)
        self.setMinimumHeight(100)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setStyleSheet('''
            QLabel#recentTitle { font-size: 18px; font-weight: 600; }
            QToolButton#clearRecent { color: #365f9e; padding: 4px 8px; }
            QListWidget { background: white; border: 0; border-top: 1px solid #dbe4f1; }
            QListWidget::item { border-bottom: 1px solid #e9eef6; }
            QListWidget::item:hover { background: #f5f8fd; }
            QListWidget::item:selected { background: #e5efff; }
            QLabel#recentName { font-size: 14px; font-weight: 600; }
            QLabel#recentDetail { font-size: 12px; color: #52647b; }
            QToolButton#forgetFile { font-size: 18px; color: #5f6f85; padding: 0; }
        ''')
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(8)
        header = QHBoxLayout()
        title = QLabel(_('Naposledy upravené'))
        title.setObjectName('recentTitle')
        header.addWidget(title, 1)
        self.clear_button = QToolButton()
        self.clear_button.setObjectName('clearRecent')
        self.clear_button.setText(_('Vymazať zoznam'))
        self.clear_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_button.clicked.connect(self.clear)
        header.addWidget(self.clear_button)
        body.addLayout(header)
        self.hint = QLabel(_('Tu sa zobrazia súbory, ktoré upravíte a uložíte.'))
        self.hint.setObjectName('muted')
        self.hint.setWordWrap(True)
        body.addWidget(self.hint, 1, Qt.AlignmentFlag.AlignTop)
        self.list = _FileList()
        self.list.setAccessibleName(title.text())
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list.setMouseTracking(True)
        self.list.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        self.list.itemClicked.connect(lambda item: self.selected.emit(item.data(Qt.ItemDataRole.UserRole)))
        body.addWidget(self.list, 1)
        self.refresh()

    def _history(self):
        stored = self.settings.value(_KEY, [])
        if isinstance(stored, str):
            stored = [stored]
        if not isinstance(stored, list):
            return []
        return [s for s in stored[:_LIMIT] if isinstance(s, str) and s]

    def remember(self, path):
        path = Path(path).absolute()
        if not _local_pdf(path):
            return
        entries = [str(path)] + [s for s in self._history() if Path(s) != path]
        self.settings.setValue(_KEY, entries[:_LIMIT])
        self.refresh()

    def _forget(self, path):
        entries = [s for s in self._history() if Path(s) != path]
        if entries:
            self.settings.setValue(_KEY, entries)
            self.refresh()
        else:
            self.clear()

    def clear(self):
        self.settings.remove(_KEY)
        self.refresh()

    def refresh(self):
        self.list.clear()
        entries = self._history()
        for value in entries:
            path = Path(value)
            if not _local_pdf(path):
                continue
            try:
                details = path.stat()
            except (OSError, ValueError):
                # A disconnected drive may become available again later.
                continue
            if S_ISREG(details.st_mode):
                self._add_row(path, int(details.st_mtime))
        self.clear_button.setVisible(bool(entries))
        self.hint.setVisible(not self.list.count())
        self.list.setVisible(bool(self.list.count()))

    def _add_row(self, path, modified):
        item = QListWidgetItem(self.list)
        item.setData(Qt.ItemDataRole.UserRole, str(path))
        item.setData(Qt.ItemDataRole.AccessibleTextRole, str(path))
        item.setToolTip(str(path))
        item.setSizeHint(QSize(0, 54))
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(9, 5, 6, 5)
        layout.setSpacing(12)
        icon = QLabel()
        icon.setPixmap(self._icon)
        layout.addWidget(icon)
        info = QVBoxLayout()
        info.setSpacing(0)
        info.addWidget(_ElidedLabel(path.name, 'recentName'))
        info.addWidget(_ElidedLabel(str(path.parent), 'recentDetail'))
        layout.addLayout(info, 1)
        timestamp = QDateTime.fromSecsSinceEpoch(modified)
        date = QLabel(QLocale.system().toString(timestamp, QLocale.FormatType.ShortFormat))
        date.setObjectName('recentDetail')
        layout.addWidget(date)
        remove = QToolButton()
        remove.setObjectName('forgetFile')
        remove.setText('×')
        remove.setFixedSize(28, 28)
        remove.setToolTip(_('Odstrániť zo zoznamu'))
        remove.setAccessibleName(f'{remove.toolTip()} {path.name}')
        remove.clicked.connect(lambda: self._forget(path))
        layout.addWidget(remove)
        self.list.setItemWidget(item, row)
