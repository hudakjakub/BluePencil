"""Qt entry points for the file tools on the start screen and in the editor."""
import multiprocessing
from pathlib import Path

from PySide6.QtCore import QLocale, QPoint, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QImageReader, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QPushButton, QProgressBar, QSizePolicy, QStyle, QStyleOptionToolButton,
    QStylePainter, QToolButton, QVBoxLayout, QWidget,
)

from .i18n import _
from .pdf_tools import Job, run_worker


TOOLS = {
    'merge': 'Spojiť PDF', 'split': 'Rozdeliť PDF', 'compress': 'Komprimovať PDF', 'converter': 'Prevodník PDF',
    'word': 'PDF do Wordu', 'slides': 'PDF do PowerPointu', 'jpg': 'PDF do JPG', 'png': 'PDF do PNG',
    'images': 'JPG do PDF', 'presentation': 'PowerPoint do PDF',
    'lock': 'Zamknúť PDF', 'unlock': 'Odomknúť PDF',
}
HINTS = {
    'word': 'Text môžete upraviť. Rozloženie sa môže zmeniť.',
    'slides': 'Každá strana sa uloží ako obrázok na samostatnej snímke.',
    'jpg': 'Každá strana sa uloží ako samostatný obrázok JPG.',
    'png': 'Každá strana sa uloží ako samostatný obrázok PNG.',
    'images': 'Potiahnutím zmeňte poradie obrázkov. Každý obrázok bude na samostatnej strane.',
    'presentation': 'Vyžaduje sa PowerPoint alebo LibreOffice.',
}


def tool_icon(action):
    icon = QPixmap(64, 64)
    icon.fill(Qt.GlobalColor.transparent)
    painter = QPainter(icon)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(2, 2)
    color = QColor({'word': '#225bb4', 'slides': '#b44929', 'presentation': '#b44929',
                    'jpg': '#79529e', 'png': '#167582', 'images': '#79529e',
                    'lock': '#08776e', 'unlock': '#08776e'}.get(action, '#365f9e'))
    painter.setPen(QPen(color, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    if action in ('lock', 'unlock'):
        painter.drawRoundedRect(QRectF(6, 14, 20, 14), 3, 3)
        painter.drawLine(16, 20, 16, 23)
        painter.drawArc(10, 3, 12, 12, 0, 180 * 16)
        painter.drawLine(10, 9, 10, 14)
        painter.drawLine(22, 9, 22, 14 if action == 'lock' else 10)
    elif action == 'word':
        painter.drawRoundedRect(QRectF(7, 3, 19, 26), 2, 2)
        painter.drawPolyline([QPoint(11, 11), QPoint(13, 21), QPoint(16, 14), QPoint(19, 21), QPoint(22, 11)])
    elif action == 'converter':
        for _side in range(2):
            painter.drawLine(4, 10, 28, 10)
            painter.drawPolyline([QPoint(22, 4), QPoint(28, 10), QPoint(22, 16)])
            painter.translate(32, 32)
            painter.rotate(180)
    elif action in ('images', 'jpg', 'png'):
        painter.drawRoundedRect(QRectF(4, 3, 24, 17), 2, 2)
        painter.drawEllipse(QRectF(8, 7, 4, 4))
        painter.drawPolyline([QPoint(5, 19), QPoint(11, 14), QPoint(15, 17), QPoint(21, 10), QPoint(28, 17)])
        if action != 'images':
            painter.translate(32, 0)
            painter.scale(-1, 1)
        painter.drawLine(8, 26, 24, 26)
        painter.drawPolyline([QPoint(20, 23), QPoint(24, 26), QPoint(20, 29)])
    elif action in ('slides', 'presentation'):
        painter.drawRoundedRect(QRectF(4, 5, 24, 17), 2, 2)
        painter.drawLine(16, 22, 16, 28)
        painter.drawLine(11, 28, 21, 28)
        if action == 'slides':
            painter.translate(32, 0)
            painter.scale(-1, 1)
        painter.drawLine(10, 14, 22, 14)
        painter.drawLine(18, 10, 22, 14)
        painter.drawLine(18, 18, 22, 14)
    elif action == 'compress':
        for _side in range(4):
            painter.drawLine(4, 4, 12, 12)
            painter.drawLine(6, 12, 12, 12)
            painter.drawLine(12, 6, 12, 12)
            painter.translate(32, 0)
            painter.rotate(90)
    else:
        if action == 'split':
            painter.translate(0, 32)
            painter.scale(1, -1)
        for x in (6, 26):
            painter.drawLine(x, 4, x, 9)
            painter.drawLine(x, 9, 16, 17)
            if action == 'split':
                painter.drawLine(x - 4, 8, x, 4)
                painter.drawLine(x + 4, 8, x, 4)
        painter.drawLine(16, 17, 16, 28)
        if action == 'merge':
            painter.drawLine(11, 23, 16, 28)
            painter.drawLine(21, 23, 16, 28)
    painter.end()
    return QIcon(icon)


def tool_available(editor, action):
    pdf = editor.pdf
    if editor.on_home or pdf is None:
        return True  # The welcome screen lets each tool pick its own input.
    if not pdf.page_count or action in ('images', 'presentation'):
        return False
    if action == 'split':
        return pdf.page_count > 1
    if action == 'unlock':
        # A PDF with only an owner password may open with full editing rights.
        # Unlock needs the original encrypted bytes, not an edited snapshot.
        if (editor.pending or pdf.dirty or pdf.can_undo or not pdf.document.name
                or pdf.document.xref_get_key(-1, 'Encrypt')[0] == 'null'):
            return False
        try:
            return pdf._file_stamp(pdf.source) == pdf._source_stamp
        except OSError:
            return False
    return True


def add_tool_actions(editor):
    actions = []
    for action, label in TOOLS.items():
        entry = editor.app_menu.addAction(tool_icon(action), _(label))
        entry.triggered.connect(lambda checked=False, key=action: editor.run_tool(key))
        entry.setToolTip(_(HINTS[action]) if action in HINTS else '')
        actions.append(entry)
    editor.app_menu.setToolTipsVisible(True)
    return actions


CONVERSIONS = {'word': 'Word', 'slides': 'PowerPoint', 'jpg': 'JPG', 'png': 'PNG',
               'images': 'JPG / PNG', 'presentation': 'PowerPoint'}


class ToolTile(QToolButton):
    """Keep the icon and caption together as the tile grows taller."""

    def paintEvent(self, event):
        option = QStyleOptionToolButton()
        self.initStyleOption(option)
        option.icon, option.text = QIcon(), ''
        painter = QStylePainter(self)
        painter.drawComplexControl(QStyle.ComplexControl.CC_ToolButton, option)
        self.initStyleOption(option)
        height = option.iconSize.height() + option.fontMetrics.height() + 10
        inset = max(0, (self.height() - height) // 2)
        option.rect = option.rect.adjusted(0, inset, 0, -inset)
        painter.drawControl(QStyle.ControlElement.CE_ToolButtonLabel, option)


class ConversionChoices(QWidget):
    """Keep the two conversion directions distinct, including in the editor."""

    def __init__(self, actions, choose):
        super().__init__()
        self.buttons = {}
        self.headings = {}
        self.setStyleSheet('''
            QLabel { color: #52647b; font-size: 12px; font-weight: 600; }
            QToolButton { background: white; border: 1px solid #d5e0ef; border-radius: 6px;
                          padding: 2px; font-size: 12px; font-weight: 600; }
            QToolButton:hover, QToolButton:focus { background: #edf4ff; border-color: #365f9e; }
            QToolButton:checked { background: #e6effc; border-color: #6381ab; }
            QToolButton:disabled { color: #8191a7; background: #f5f8fd; }
        ''')
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(6)
        for row, title, keys in ((0, 'Z PDF', ('word', 'slides', 'jpg', 'png')),
                                 (3, 'Do PDF', ('images', 'presentation'))):
            self.headings[title] = QLabel()
            grid.addWidget(self.headings[title], row, 0, 1, 2)
            for index, key in enumerate(keys):
                button = ToolTile()
                button.setObjectName('conversionChoice')
                button.setProperty('action', key)
                button.setText(CONVERSIONS[key])
                button.setIcon(actions[key].icon())
                button.setIconSize(QSize(22, 22))
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
                button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
                button.setMinimumHeight(49)
                button.setEnabled(actions[key].isEnabled())
                button.clicked.connect(lambda checked=False, action=key: choose(action))
                grid.addWidget(button, row + 1 + index // 2, index % 2)
                grid.setColumnStretch(index % 2, 1)
                self.buttons[key] = button
        self.retranslate()

    def retranslate(self):
        for key, label in self.headings.items():
            label.setText(_(key))
        for key, button in self.buttons.items():
            button.setAccessibleName(_(TOOLS[key]))
            button.setToolTip(_(TOOLS[key]))


def home_button(row, go_home, dialog=None):
    """Keep the Home cross at the physical right edge, including in mirrored layouts."""
    button = QToolButton()
    button.setText('×')
    button.setObjectName('closeToHome')
    button.setToolTip(_('Domov'))
    button.setAccessibleName(_('Domov'))
    button.setFixedSize(32, 32)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    if dialog is not None:
        button.clicked.connect(dialog.reject)
    button.clicked.connect(go_home)
    if QApplication.layoutDirection() == Qt.LayoutDirection.RightToLeft:
        row.insertWidget(0, button)
    else:
        row.addWidget(button)
    return button


class Options(QDialog):
    def __init__(self, parent, action):
        super().__init__(parent)
        self.finished.connect(self.deleteLater)
        self.setWindowTitle(_(TOOLS[action]))
        self.setMinimumWidth(420)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(22, 20, 22, 18)
        self.body.setSpacing(12)
        header = QHBoxLayout()
        self.heading = QLabel(self.windowTitle(), textFormat=Qt.TextFormat.PlainText, wordWrap=True)
        header.addWidget(self.heading, 1)
        self.home_button = home_button(header, parent.show_home, self)
        self.body.addLayout(header)
        self.footer = QHBoxLayout()
        cancel = QPushButton(_('Zrušiť'))
        cancel.clicked.connect(self.reject)
        self.submit = QPushButton(_('Uložiť bez hesla') if action == 'unlock' else self.windowTitle())
        self.submit.setObjectName('primary')
        self.submit.setDefault(True)
        self.submit.clicked.connect(self.accept)
        self.footer.addStretch()
        self.footer.addWidget(cancel)
        self.footer.addWidget(self.submit)
        self.body.addLayout(self.footer)

    def set_valid(self, valid):
        self.submit.setEnabled(valid)

    def add(self, widget):
        self.body.insertWidget(self.body.count() - 1, widget)
        return widget


def choose_conversion(editor):
    dialog = Options(editor, 'converter')
    dialog.heading.setText(_('Vyberte formát'))
    dialog.submit.setDefault(False)
    dialog.submit.hide()
    selected = None

    def choose(key):
        nonlocal selected
        selected = key
        dialog.accept()

    actions = dict(zip(TOOLS, editor.tool_actions, strict=True))
    choices = dialog.add(ConversionChoices(actions, choose))
    choices.buttons['word'].setFocus()
    return selected if dialog.exec() else None


def _image_thumbnail(path):
    reader = QImageReader(str(path), b'png' if path.suffix.lower() == '.png' else b'jpeg')
    reader.setAutoDetectImageFormat(False)
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isEmpty():
        return QIcon()
    preview = size.scaled(QSize(128, 128), Qt.AspectRatioMode.KeepAspectRatio)
    reader.setScaledSize(preview.expandedTo(QSize(1, 1)))
    return QIcon(QPixmap.fromImage(reader.read()))


def _bind_translation(dialog, update):
    """Home forms stay open during language changes. Modal options are created on demand."""
    signal = getattr(dialog, 'language_changed', None)
    if signal is not None:
        signal.connect(update)
    else:
        update()


def file_list(dialog, action, pattern, *, compact=False):
    images = action == 'images'
    if images and not compact:
        dialog.heading.setText(_(HINTS[action]))
    files = dialog.add(QListWidget())
    files.setObjectName('inputFiles')
    files.setDragDropMode(QListWidget.DragDropMode.InternalMove)
    if compact:
        files.setMinimumSize(0, 62)
    else:
        files.setMinimumSize(450, 280 if images else 180)
    if images:
        files.setIconSize(QSize(34, 34) if compact else QSize(64, 64))
        files.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)

    def add_items(items):
        for path in items:
            item = QListWidgetItem(path.name)
            item.setToolTip(str(path))
            item.setData(Qt.ItemDataRole.UserRole, path)
            if images:
                item.setIcon(_image_thumbnail(path))
            files.addItem(item)
        files.setCurrentRow(files.count() - 1)

    def add_more():
        names, _filter = QFileDialog.getOpenFileNames(dialog, _('Pridať súbory'), '', _(pattern))
        if names:
            add_items(map(Path, names))

    def move(offset):
        row = files.currentRow()
        if row >= 0 and 0 <= row + offset < files.count():
            files.insertItem(row + offset, files.takeItem(row))
            files.setCurrentRow(row + offset)

    controls = QWidget()
    row = QHBoxLayout(controls)
    row.setContentsMargins(0, 0, 0, 0)
    if compact:
        row.setSpacing(5)
    tips = {}
    for name, tip, callback in (
        ('+' if compact else _('Pridať súbory'), 'Pridať súbory', add_more),
        ('↑', 'Presunúť stranu vyššie', lambda: move(-1)),
        ('↓', 'Presunúť stranu nižšie', lambda: move(1)),
        ('×', 'Odstrániť zo zoznamu', lambda: files.takeItem(files.currentRow())),
    ):
        button = QPushButton(name)
        tips[button] = tip
        if compact:
            button.setMinimumHeight(27)
            button.setStyleSheet('padding: 2px; font-size: 16px;')
        button.setAutoDefault(False)
        button.clicked.connect(callback)
        row.addWidget(button)
    if not compact:
        row.addStretch()
    dialog.add(controls)
    minimum = 1 if images else 2

    def translate():
        for button, key in tips.items():
            button.setToolTip(_(key))
            button.setAccessibleName(_(key))
        dialog.submit.setToolTip(_('Na konverziu vyberte obrázok JPG alebo PNG.') if images
                                 else _('Vyberte aspoň dva súbory PDF.'))

    _bind_translation(dialog, translate)
    dialog.submit.setEnabled(False)
    for signal in (files.model().rowsInserted, files.model().rowsRemoved):
        signal.connect(lambda *args: dialog.submit.setEnabled(files.count() >= minimum))
    return files, controls, add_items


def _arrange_files(parent, action, paths, pattern):
    dialog = Options(parent, action)
    files, controls, add_items = file_list(dialog, action, pattern)
    add_items(paths)
    files.setFocus()
    if not dialog.exec():
        return []
    return [files.item(i).data(Qt.ItemDataRole.UserRole) for i in range(files.count())]


def file_size(size):
    """Use decimal upload limits and never round a smaller file up to the limit."""
    unit, scale = ('MB', 1_000_000) if size >= 1_000_000 else ('KB', 1_000)
    if size < 1_000:
        return f'{size} B'
    hundredths = size * 100 // scale
    places = 2 if hundredths % 10 else 1 if hundredths % 100 else 0
    return QLocale.system().toString(hundredths / 100, 'f', places) + ' ' + unit


def compression_sizes(job):
    try:
        after = job.target.stat().st_size
    except OSError:
        return None
    return file_size(job.original_size), file_size(after)


def compression_summary(job):
    return format_compression_sizes(compression_sizes(job))


def format_compression_sizes(sizes):
    if not sizes:
        return _('Hotovo')
    return _('Pôvodne {before} · Teraz {after}').format(before=sizes[0], after=sizes[1])


class CompressionSettings(QWidget):
    LIMITS = (100_000, 200_000, 500_000, 1_000_000, 2_000_000, 5_000_000, 10_000_000, 20_000_000)

    def __init__(self, dialog):
        super().__init__()
        self.source_size = None
        self.automatic = True
        self.set_valid = dialog.set_valid
        dialog.submit.setText(_('Zmenšiť PDF'))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.label = QLabel()
        layout.addWidget(self.label)
        self.target = QComboBox()
        self.label.setBuddy(self.target)
        layout.addWidget(self.target)
        row = QHBoxLayout()
        self.custom = QDoubleSpinBox()
        self.custom.setMinimumHeight(30)
        self.custom.setDecimals(3)
        self.custom.setRange(0.001, 10_000)
        self.custom.setSingleStep(0.1)
        self.custom.setValue(5)
        row.addWidget(self.custom, 1)
        self.units = QComboBox()
        self.units.addItem('MB', 1_000_000)
        self.units.addItem('KB', 1_000)
        row.addWidget(self.units)
        layout.addLayout(row)
        self.hint = QLabel(wordWrap=True)
        self.hint.setObjectName('muted')
        layout.addWidget(self.hint)
        self.target.currentIndexChanged.connect(self._refresh)
        self.target.activated.connect(self._selected)
        self.custom.valueChanged.connect(self._refresh)
        self.units.currentIndexChanged.connect(self._switch_units)
        _bind_translation(dialog, self.retranslate)

    def _limits(self):
        # "Under" is strict, so a file exactly at the limit still needs compression.
        return [limit for limit in self.LIMITS if self.source_size is None or limit <= self.source_size]

    def retranslate(self):
        self.label.setText(_('Cieľová veľkosť'))
        self.target.setAccessibleName(self.label.text())
        self.units.setAccessibleName(self.label.text())
        self.custom.setAccessibleName(_('Vlastný limit'))
        selected = self.target.currentData() if self.target.count() else 5_000_000
        self._populate_limits(self._limits(), selected)
        self._refresh()

    def _selected(self):
        self.automatic = False
        if self.target.currentData() == 'custom':
            self.custom.setFocus()
            self.custom.selectAll()

    def _switch_units(self):
        kb = self.units.currentText() == 'KB'
        value = self.custom.value() * (1000 if kb else 0.001)
        self.custom.setDecimals(0 if kb else 3)
        self.custom.setRange(1 if kb else 0.001, 10_000_000 if kb else 10_000)
        self.custom.setSingleStep(10 if kb else 0.1)
        self.custom.setValue(value)
        self._refresh()

    def _populate_limits(self, limits, selected):
        self.target.blockSignals(True)
        try:
            self.target.clear()
            for limit in limits:
                self.target.addItem(_('Menej ako {size}').format(size=file_size(limit)), limit)
            self.target.addItem(_('Vlastný limit'), 'custom')
            self.target.addItem(_('Bez straty kvality'), None)
            self.target.setCurrentIndex(self.target.findData(selected) if selected else self.target.count() - 1)
        finally:
            self.target.blockSignals(False)

    def set_source(self, size):
        self.source_size = size
        limits = self._limits()
        selected = self.target.currentData()
        if isinstance(selected, int) and selected not in limits:
            self.automatic = True
        if self.automatic:
            selected = limits[-1] if limits else None
        self._populate_limits(limits, selected)
        if selected != 'custom':
            self.units.setCurrentIndex(1 if size < 1_000_000 else 0)
            self.custom.setValue((selected or size * 0.8) / self.units.currentData())
        self._refresh()

    def settings(self):
        limit = self.target.currentData()
        if limit == 'custom':
            limit = round(self.custom.value() * self.units.currentData())
        return dict(max_bytes=limit, original_size=self.source_size)

    def _refresh(self):
        custom = self.target.currentData() == 'custom'
        self.units.setVisible(custom)
        self.custom.setVisible(custom)
        limit = self.settings()['max_bytes']
        already_small = limit is not None and self.source_size is not None and self.source_size < limit
        self.hint.setText(_('PDF je už menšie ako zvolený limit.') if already_small
                          else _('Obrázky môžu stratiť časť detailov.'))
        self.hint.setVisible(limit is not None)
        self.set_valid(not already_small)


def tool_settings(dialog, action):
    """Build the same controls for the editor dialog and Home panel."""
    if action in ('jpg', 'png'):
        row = dialog.add(QWidget())
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        label = QLabel()
        layout.addWidget(label)
        dpi = QComboBox()
        layout.addWidget(dpi, 1)
        dpi.setObjectName('imageDpi')
        label.setBuddy(dpi)

        def translate():
            label.setText(_('Rozlíšenie'))
            dpi.setAccessibleName(label.text())

        _bind_translation(dialog, translate)
        for value in (96, 150, 300):
            dpi.addItem(f'{value} dpi', value)
        dpi.setCurrentIndex(dpi.findData(150))
        return lambda: dict(dpi=dpi.currentData())
    if action == 'compress':
        dialog.compression = dialog.add(CompressionSettings(dialog))
        return dialog.compression.settings
    if action in ('unlock', 'lock'):
        lock = action == 'lock'

        def password_field():
            field = dialog.add(QLineEdit())
            field.setEchoMode(QLineEdit.EchoMode.Password)
            return field

        password = password_field()
        confirm = password_field() if lock else None
        warning = dialog.add(QLabel(wordWrap=True))
        warning.setStyleSheet('color: #b42318; font-size: 12px;')

        def check():
            text = password.text()
            error = ''
            if lock and len(text) > 40:
                error = _('Heslo môže mať najviac 40 znakov.')
            elif lock and confirm.text() and confirm.text() != text:
                error = _('Heslá sa nezhodujú.')
            warning.setText(error)
            warning.setVisible(bool(error))
            dialog.set_valid(bool(text.strip() if lock else text) and not error
                             and (not lock or text == confirm.text()))
        password.textChanged.connect(check)
        if lock:
            confirm.textChanged.connect(check)

        def translate():
            password.setPlaceholderText(_('Nové heslo') if lock else _('Zadajte heslo k PDF'))
            password.setAccessibleName(password.placeholderText())
            if lock:
                confirm.setPlaceholderText(_('Zopakujte heslo'))
                confirm.setAccessibleName(confirm.placeholderText())
            check()

        _bind_translation(dialog, translate)
        return lambda: dict(password=password.text())
    return dict


def _options(parent, job, source):
    dialog = Options(parent, job.action)
    dialog.heading.setText(source.name)
    if job.action in ('jpg', 'png'):
        dialog.add(QLabel(_(HINTS[job.action]), wordWrap=True))
    settings = tool_settings(dialog, job.action)
    if job.action == 'compress':
        dialog.heading.setText(source.name + '\n' + _('Veľkosť súboru: {size}').format(size=file_size(job.original_size)))
        dialog.compression.set_source(job.original_size)
        dialog.compression.target.setFocus()
    elif field := dialog.findChild(QLineEdit):
        field.setFocus()
    if not dialog.exec():
        return False
    for key, value in settings().items():
        setattr(job, key, value)
    return True


def _output_folder(editor, action, source):
    folder = QFileDialog.getExistingDirectory(editor, _(TOOLS[action]), str(source.parent))
    if not folder:
        return None
    return default_target(action, source, Path(folder))


def default_target(action, source, folder=None):
    folder = folder or source.parent
    directory = action in ('split', 'jpg', 'png')
    suffix = '' if directory else {'word': '.docx', 'slides': '.pptx'}.get(action, '.pdf')
    base = source.stem
    if directory or source.suffix.lower() == suffix or (folder / (base + suffix)).exists():
        base += f'_{action}'
    target = folder / (base + suffix)
    index = 2
    while target.exists():
        target = folder / f'{base}_{index}{suffix}'
        index += 1
    return target


def split_job(editor, pdf, ranges):
    target = _output_folder(editor, 'split', pdf.source)
    if target is None:
        return None
    return Job('split', [pdf.document.tobytes()], target, ranges=ranges)


def _output_file(editor, action, source):
    default = default_target(action, source)
    suffix = default.suffix
    name, _filter = QFileDialog.getSaveFileName(
        editor, _(TOOLS[action]), str(default), f'{suffix[1:].upper()} (*{suffix})',
        options=QFileDialog.Option.DontConfirmOverwrite)
    if not name:
        return None
    return Path(name if name.lower().endswith(suffix) else name + suffix)


def prepare_job(editor, action, path=None):
    if action == 'unlock' and path is None and not editor.on_home and editor.pdf is not None:
        path = editor.pdf.source
    current = (not editor.on_home and editor.pdf and editor.pdf.page_count and path is None
               and action not in ('unlock', 'presentation', 'images'))
    if current and editor.pending and not editor.apply_change():
        return None
    title = _(TOOLS[action])
    if action in ('merge', 'images'):
        paths = [editor.pdf.source] if current else []
        pattern = _('Obrázky (*.jpg *.jpeg *.png)') if action == 'images' else 'PDF (*.pdf)'
        if action == 'images' and path is not None:
            paths.append(Path(path))
        else:
            names, _filter = QFileDialog.getOpenFileNames(editor, title, '', pattern)
            if not names:
                return None
            paths.extend(map(Path, names))
        paths = _arrange_files(editor, action, paths, pattern)
        if not paths:
            return None
    elif current:
        paths = [editor.pdf.source]
    elif path is not None:
        paths = [Path(path)]
    else:
        pattern = 'PowerPoint (*.pptx)' if action == 'presentation' else 'PDF (*.pdf)'
        name, _filter = QFileDialog.getOpenFileName(editor, title, '', pattern)
        if not name:
            return None
        paths = [Path(name)]
    source = paths[0]
    job = Job(action, paths, source)
    if action == 'compress':
        if current:
            snapshot = editor.pdf.compression_snapshot()
            job.sources = [snapshot]
            job.original_size = editor.pdf.compression_size(snapshot)
        else:
            job.original_size = source.stat().st_size
    if action in ('compress', 'lock', 'unlock', 'jpg', 'png') and not _options(editor, job, source):
        return None
    target = (_output_folder(editor, action, source) if action in ('jpg', 'png')
              else _output_file(editor, action, source))
    if target is None:
        return None
    job.target = target
    if current and action != 'compress' and editor.pdf.source in paths:
        # A saved copy need not match the file that the editor originally opened.
        snapshot = editor.pdf.document.tobytes()
        job.sources = [snapshot if path == editor.pdf.source else path for path in paths]
    return job


class Working(QDialog):
    """Keep the editor responsive while a process owns the PDF and temporary files."""

    def reject(self):
        # Do not let Escape or Close interrupt the final file operation.
        pass


def execute(parent, job):
    if getattr(parent, 'on_home', False) and parent.home_tools.running:
        from PySide6.QtCore import QEventLoop
        # The Home workspace already shows progress while the worker runs.
        wait = QEventLoop()
        finish = wait.quit
    else:
        wait = Working(parent)
        wait.finished.connect(wait.deleteLater)
        wait.setWindowTitle(_(TOOLS[job.action]))
        wait.setMinimumWidth(360)
        layout = QVBoxLayout(wait)
        layout.addWidget(QLabel(_('Spracúvam…')))
        progress = QProgressBar()
        progress.setRange(0, 0)
        layout.addWidget(progress)
        finish = wait.accept
    context = multiprocessing.get_context('spawn')
    receiver, sender = context.Pipe(duplex=False)
    with receiver, sender:
        worker = context.Process(target=run_worker, args=(job, sender))
        worker.start()
        sender.close()
        timer = QTimer(wait)
        timer.timeout.connect(lambda: finish() if not worker.is_alive() else None)
        timer.start(70)
        wait.exec()
        timer.stop()
        worker.join()
        worker.close()
        try:
            return receiver.recv()
        except EOFError:
            return 'Skontrolujte súbor a skúste to znova.'
