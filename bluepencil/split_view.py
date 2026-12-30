"""Visual page ranges for the editor's Split PDF workspace."""
from collections import OrderedDict

from PySide6.QtCore import QPoint, QPointF, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
    QSizePolicy, QStyledItemDelegate, QVBoxLayout, QWidget,
)

from .i18n import _
from .pdf_tools import ToolError, page_ranges
from .tool_dialogs import home_button


# The number identifies the output even after the colors repeat.
COLORS = ('#365f9e', '#08776e', '#8654a1', '#a6532b', '#396d87')
HINT = 'Kliknutím na nožnice rozdelíte PDF. Kliknutím na stranu ju vynecháte alebo vrátite.'


def _ranges(groups):
    return ', '.join(str(a + 1) if a == b else f'{a + 1}–{b + 1}' for a, b in groups)


class PageDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return self.parent().gridSize()

    def paint(self, painter, option, index):
        grid = self.parent()
        row = index.row()
        rect = option.rect
        page = grid.page_rect(rect)
        number = grid.outputs[row]
        color = QColor(COLORS[(number - 1) % len(COLORS)] if number else '#8593a6')
        hovered = grid.hover == (row, False)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setPen(QPen(color if hovered else QColor('#d5dfec'), 1.5 if hovered else 1))
        painter.setBrush(QColor('#ffffff') if number else QColor('#edf0f5'))
        painter.drawRoundedRect(page, 6, 6)
        image = grid.thumbnail(row)
        if image:
            preview = page.adjusted(8, 8, -8, -36)
            size = image.size().scaled(preview.size(), Qt.AspectRatioMode.KeepAspectRatio)
            target = QRect(0, 0, size.width(), size.height())
            target.moveCenter(preview.center())
            if not number:
                painter.setOpacity(0.25)
            painter.drawPixmap(target, image)
            painter.setOpacity(1)
        if grid.hasFocus() and grid.currentRow() == row:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor('#365f9e'), 1, Qt.PenStyle.DotLine))
            painter.drawRoundedRect(page.adjusted(-3, -3, 3, 3), 7, 7)
        painter.setPen(Qt.PenStyle.NoPen)
        band = page.adjusted(1, page.height() - 31, -1, -1)
        fill = QColor(color)
        fill.setAlpha(23)
        painter.setBrush(fill)
        painter.drawRoundedRect(band, 4, 4)
        painter.setPen(QColor('#263449'))
        font = painter.font()
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(band.adjusted(10, 0, -10, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                         str(row + 1))
        font.setBold(False)
        font.setPixelSize(12)
        painter.setFont(font)
        painter.setPen(color if number else QColor('#52647b'))
        label = f'PDF {number:02}' if number else _('Vynechaná')
        painter.drawText(band.adjusted(4, 0, -10, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                         painter.fontMetrics().elidedText(label, Qt.TextElideMode.ElideRight, band.width() - 52))
        if grid.can_cut(row):
            cut = grid.cut_rect(rect)
            active = number != grid.outputs[row + 1]
            over = grid.hover == (row, True)
            ink = QColor('#365f9e') if over or active else QColor('#7c8da6')
            x, y = cut.center().x(), cut.center().y()
            painter.setPen(QPen(ink, 1.5 if active else 1, Qt.PenStyle.DashLine))
            painter.drawLine(x, page.top() + 8, x, page.bottom() - 8)
            painter.setPen(QPen(ink, 1))
            painter.setBrush(ink if active else QColor('#e5efff' if over else '#ffffff'))
            painter.drawEllipse(QPointF(x, y), 15, 15)
            painter.setPen(QPen(QColor('#ffffff') if active else ink, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for side in (-1, 1):
                painter.drawEllipse(QPointF(x + 4 * side, y + 5), 2.5, 2.5)
                painter.drawLine(x + 3 * side, y + 3, x - 5 * side, y - 7)
        painter.restore()


class PageGrid(QListWidget):
    toggled = Signal(int, bool)

    def __init__(self, pdf, icons):
        super().__init__()
        self.pdf = pdf
        self.icons = icons
        self.cache = OrderedDict()
        self.outputs = [1] * pdf.page_count
        self.hover = None
        self.setObjectName('splitPages')
        self.setAccessibleName(_('Náhľady strán'))
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setMovement(QListWidget.Movement.Static)
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setUniformItemSizes(True)
        self.setMouseTracking(True)
        self.setGridSize(QSize(194, 224))
        self.setItemDelegate(PageDelegate(self))
        for row in range(pdf.page_count):
            item = QListWidgetItem(str(row + 1))
            item.setData(Qt.ItemDataRole.AccessibleTextRole, _('Strana {page} z {count}').format(
                page=row + 1, count=pdf.page_count))
            self.addItem(item)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Icon mode lays out against the space reserved for a vertical scrollbar.
        width = max(1, self.viewport().width() - self.verticalScrollBar().sizeHint().width() - 2)
        size = QSize(width // max(1, width // 184), 224)
        if size != self.gridSize():
            self.setGridSize(size)

    def thumbnail(self, row):
        # Reuse the editor's previews. Standalone files render only as pages scroll into view.
        icon = self.icons.get(self.pdf.page_versions[row])
        if icon is not None:
            return icon.pixmap(120, 160)
        if row not in self.cache:
            try:
                rect = self.pdf.document[row].rect
                pix = self.pdf.render(row, min(240 / rect.width, 320 / rect.height))
                image = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888)
                self.cache[row] = QPixmap.fromImage(image.copy())
            except (ValueError, RuntimeError, ZeroDivisionError):
                return None
            if len(self.cache) > 64:
                self.cache.popitem(last=False)
        self.cache.move_to_end(row)
        return self.cache[row]

    @staticmethod
    def page_rect(rect):
        area = QRect(0, 0, min(162, rect.width() - 46), 200)
        area.moveCenter(rect.center() - QPoint(18, 0))
        return area

    @staticmethod
    def cut_rect(rect):
        return rect.adjusted(rect.width() - 37, 12, 0, -12)

    def can_cut(self, row):
        return row + 1 < self.count() and bool(self.outputs[row] and self.outputs[row + 1])

    def _hit(self, position):
        item = self.itemAt(position)
        if item:
            row = self.row(item)
            rect = self.visualItemRect(item)
            if self.page_rect(rect).contains(position):
                return row, False
            if self.can_cut(row) and self.cut_rect(rect).contains(position):
                return row, True
        return None

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        self.hover = self._hit(event.position().toPoint())
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if self.hover else Qt.CursorShape.ArrowCursor)
        tip = ''
        if self.hover:
            row, cut = self.hover
            if cut:
                tip = (_('Rozdeliť za stranou {page}') if self.outputs[row] == self.outputs[row + 1]
                       else _('Zrušiť rozdelenie za stranou {page}'))
            else:
                tip = _('Vynechať stranu {page}') if self.outputs[row] else _('Vrátiť stranu {page}')
            tip = tip.format(page=row + 1)
        self.viewport().setToolTip(tip)
        self.viewport().update()

    def leaveEvent(self, event):
        self.hover = None
        self.viewport().update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        hit = self._hit(event.position().toPoint())
        if hit and event.button() == Qt.MouseButton.LeftButton:
            self.toggled.emit(*hit)

    def keyPressEvent(self, event):
        row = self.currentRow()
        if row >= 0 and event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Delete, Qt.Key.Key_Return):
            cut = event.key() == Qt.Key.Key_Space
            if not cut or self.can_cut(row):
                self.toggled.emit(row, cut)
            return
        super().keyPressEvent(event)


class SplitPanel(QWidget):
    """Keep cut positions and excluded pages separate from the source PDF."""
    cancelled = Signal()
    requested = Signal()
    home_requested = Signal()

    def __init__(self, pdf, icons):
        super().__init__()
        self.setObjectName('splitWorkspace')
        self.setStyleSheet('''
            #splitWorkspace { background: white; }
            #splitPages { background: #f3f6fb; border: 1px solid #dbe4f1; border-radius: 6px; padding: 6px; }
            #splitCount { font-weight: 600; color: #244674; }
            #splitTitle { font-size: 21px; font-weight: 600; }
            #splitReset { color: #365f9e; border: none; padding: 6px; }
            #splitReset:hover, #splitReset:focus { background: #edf4ff; }
            #splitReset:disabled { color: #8191a7; }
        ''')
        body = QVBoxLayout(self)
        body.setContentsMargins(26, 20, 26, 20)
        body.setSpacing(14)
        header = QHBoxLayout()
        title = QLabel(_('Rozdeliť PDF'))
        title.setObjectName('splitTitle')
        header.addWidget(title)
        name = QLabel(pdf.source.name, textFormat=Qt.TextFormat.PlainText)
        name.setToolTip(str(pdf.source))
        name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        name.setObjectName('muted')
        header.addSpacing(8)
        header.addWidget(name, 1)
        self.reset = QPushButton(_('Obnoviť'))
        self.reset.setObjectName('splitReset')
        self.separate = QPushButton(_('Každú stranu uložiť zvlášť'))
        header.addWidget(self.reset)
        header.addWidget(self.separate)
        self.home_button = home_button(header, self.home_requested.emit)
        body.addLayout(header)
        self.hint = QLabel(_(HINT))
        self.hint.setObjectName('muted')
        self.hint.setWordWrap(True)
        body.addWidget(self.hint)
        self.grid = PageGrid(pdf, icons)
        body.addWidget(self.grid, 1)

        footer = QHBoxLayout()
        footer.setSpacing(12)
        label = QLabel(_('Rozsahy strán'))
        footer.addWidget(label)
        self.ranges = QLineEdit()
        self.ranges.setMaxLength(max(32767, pdf.page_count * 14))
        self.ranges.setPlaceholderText(_('Strany (napr. 1–3, 5)'))
        self.ranges.setAccessibleName(label.text())
        label.setBuddy(self.ranges)
        footer.addWidget(self.ranges, 1)
        self.count = QLabel()
        self.count.setObjectName('splitCount')
        footer.addWidget(self.count)
        self.cancel = QPushButton(_('Zrušiť'))
        self.submit = QPushButton(_('Rozdeliť PDF'))
        self.submit.setObjectName('primary')
        footer.addWidget(self.cancel)
        footer.addWidget(self.submit)
        body.addLayout(footer)
        self.grid.toggled.connect(self._toggle)
        self.ranges.textChanged.connect(self._manual)
        self.ranges.returnPressed.connect(self.submit.click)
        self.cancel.clicked.connect(self.cancelled)
        self.submit.clicked.connect(self.requested)
        self.reset.clicked.connect(self._reset)
        self.separate.clicked.connect(lambda: self._reset(True))
        self._reset()

    def _reset(self, separate=False):
        self.excluded = set()
        self.cuts = set(range(self.grid.count() - 1)) if separate else set()
        self._visual()

    def _toggle(self, row, cut):
        if cut:
            self.cuts.symmetric_difference_update({row})
        else:
            self.excluded.symmetric_difference_update({row})
        self._visual()

    def _visual(self):
        groups = []
        for row in range(self.grid.count()):
            if row in self.excluded:
                continue
            if not groups or row - 1 in self.cuts or groups[-1][1] != row - 1:
                groups.append((row, row))
            else:
                groups[-1] = (groups[-1][0], row)
        self.ranges.blockSignals(True)
        self.ranges.setText(_ranges(groups))
        self.ranges.setCursorPosition(0)
        self.ranges.blockSignals(False)
        self._show(groups)

    def _manual(self, text):
        try:
            if not text.strip():
                raise ToolError('Vyberte platnú stranu.')
            groups = page_ranges(text, self.grid.count())
        except ToolError as exc:
            self._show([], error=_(str(exc)))
            return
        # The file tool also accepts repeated pages and out-of-order ranges.
        # Keep those exact instructions, never silently reorder them on a click.
        ordered = all(a[1] < b[0] for a, b in zip(groups, groups[1:]))
        self._show(groups, ordered=ordered)
        if ordered:
            self.excluded = {i for i, number in enumerate(self.grid.outputs) if not number}
            self.cuts = {end for _, end in groups if end + 1 < self.grid.count() and self.grid.outputs[end + 1]}

    def _show(self, groups, *, error='', ordered=True):
        self.groups = groups
        size = self.grid.count()
        outputs = [0] * size
        for number, (a, b) in enumerate(groups, 1):
            outputs[a:b + 1] = [number] * (b + 1 - a)
        self.grid.outputs = outputs
        self.grid.hover = None
        self.grid.viewport().setToolTip('')
        self.grid.setEnabled(ordered and not error)
        self.grid.viewport().update()
        self.hint.setText(error or (_(HINT) if ordered else _('Rozdelenie upravíte v poli Rozsahy strán.')))
        self.hint.setStyleSheet('color: #b42318;' if error else '')
        self.count.setText(_('Počet súborov: {count}').format(count=len(groups)))
        self.reset.setEnabled(bool(error) or groups != [(0, size - 1)])
        self.submit.setEnabled(bool(groups) and groups != [(0, size - 1)])
