"""Qt entry points for the file tools on the start screen and in the editor."""
import multiprocessing
from pathlib import Path

from PySide6.QtCore import QPoint, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QPushButton, QProgressBar, QToolButton, QVBoxLayout, QWidget,
)

from .i18n import _
from .pdf_tools import Job, run_worker


TOOLS = {
    'merge': 'Spojiť PDF', 'split': 'Rozdeliť PDF', 'compress': 'Komprimovať PDF',
    'word': 'PDF do Wordu', 'slides': 'PDF do PowerPointu', 'presentation': 'PowerPoint do PDF',
    'lock': 'Zamknúť PDF', 'unlock': 'Odomknúť PDF',
}
HINTS = {
    'word': 'Text môžete upraviť. Rozloženie sa môže zmeniť.',
    'slides': 'Každá strana sa uloží ako obrázok na samostatnej snímke.',
    'presentation': 'Vyžaduje sa PowerPoint alebo LibreOffice.',
}


def tool_icon(action):
    icon = QPixmap(64, 64)
    icon.fill(Qt.GlobalColor.transparent)
    painter = QPainter(icon)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(2, 2)
    color = QColor({'word': '#225bb4', 'slides': '#b44929', 'presentation': '#b44929',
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
    if not pdf.page_count or action == 'presentation':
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


def build_tool_grid(actions, empty_layout):
    grid = QGridLayout()
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setSpacing(10)
    for index, entry in enumerate(actions):
        button = QPushButton(entry.text())
        button.setObjectName('pdfTool')
        button.setIcon(entry.icon())
        button.setIconSize(QSize(22, 22))
        button.setMinimumHeight(52)
        button.clicked.connect(entry.trigger)
        entry.enabledChanged.connect(button.setEnabled)
        button.setToolTip(entry.toolTip())
        grid.addWidget(button, index // 4, index % 4)
        grid.setColumnStretch(index % 4, 1)
    block = QWidget()
    block.setMaximumWidth(900)
    block.setLayout(grid)
    empty_layout.addSpacing(15)
    empty_layout.addWidget(block)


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

    def add(self, widget):
        self.body.insertWidget(self.body.count() - 1, widget)
        return widget


def _merge(parent, paths):
    dialog = Options(parent, 'merge')
    files = dialog.add(QListWidget())
    files.setDragDropMode(QListWidget.DragDropMode.InternalMove)
    files.setMinimumSize(450, 180)

    def add_items(items):
        for path in items:
            item = QListWidgetItem(path.name)
            item.setToolTip(str(path))
            item.setData(Qt.ItemDataRole.UserRole, path)
            files.addItem(item)
        files.setCurrentRow(files.count() - 1)

    def add_more():
        names, _filter = QFileDialog.getOpenFileNames(dialog, _('Pridať súbory'), '', 'PDF (*.pdf)')
        add_items(map(Path, names))

    def move(offset):
        row = files.currentRow()
        if 0 <= row + offset < files.count():
            files.insertItem(row + offset, files.takeItem(row))
            files.setCurrentRow(row + offset)

    controls = QWidget()
    row = QHBoxLayout(controls)
    row.setContentsMargins(0, 0, 0, 0)
    for name, tip, callback in (
        (_('Pridať súbory'), '', add_more),
        ('↑', _('Presunúť stranu vyššie'), lambda: move(-1)),
        ('↓', _('Presunúť stranu nižšie'), lambda: move(1)),
        ('×', _('Odstrániť zo zoznamu'), lambda: files.takeItem(files.currentRow())),
    ):
        button = QPushButton(name)
        button.setAutoDefault(False)
        button.clicked.connect(callback)
        if tip:
            button.setToolTip(tip)
            button.setAccessibleName(tip)
        row.addWidget(button)
    row.addStretch()
    dialog.add(controls)
    dialog.submit.setToolTip(_('Vyberte aspoň dva súbory PDF.'))
    dialog.submit.setEnabled(False)
    for signal in (files.model().rowsInserted, files.model().rowsRemoved):
        signal.connect(lambda *args: dialog.submit.setEnabled(files.count() > 1))
    add_items(paths)
    if not dialog.exec():
        return []
    return [files.item(i).data(Qt.ItemDataRole.UserRole) for i in range(files.count())]


def _options(parent, job, source):
    dialog = Options(parent, job.action)
    dialog.heading.setText(source.name)
    if job.action == 'compress':
        smaller = dialog.add(QCheckBox(_('Zmenšiť aj veľké obrázky (150 dpi)')))
        if dialog.exec():
            job.downsample = smaller.isChecked()
            return True
    elif job.action in ('unlock', 'lock'):
        lock = job.action == 'lock'
        def password_field(placeholder):
            field = dialog.add(QLineEdit())
            field.setEchoMode(QLineEdit.EchoMode.Password)
            field.setPlaceholderText(placeholder)
            field.setAccessibleName(placeholder)
            return field
        password = password_field(_('Nové heslo') if lock else _('Zadajte heslo k PDF'))
        confirm = password_field(_('Zopakujte heslo')) if lock else None
        warning = dialog.add(QLabel())
        def check():
            text = password.text()
            error = ''
            if lock and len(text) > 40:
                error = _('Heslo môže mať najviac 40 znakov.')
            elif lock and confirm.text() and confirm.text() != text:
                error = _('Heslá sa nezhodujú.')
            warning.setText(error)
            dialog.submit.setEnabled(bool(text.strip() if lock else text) and not error
                                     and (not lock or text == confirm.text()))
        password.textChanged.connect(check)
        if lock:
            confirm.textChanged.connect(check)
        check()
        password.setFocus()
        if dialog.exec():
            job.password = password.text()
            return True
    return False


def split_job(editor, pdf, ranges):
    source = pdf.source
    folder = QFileDialog.getExistingDirectory(editor, _(TOOLS['split']), str(source.parent))
    if not folder:
        return None
    target = Path(folder) / (source.stem + '_split')
    index = 2
    while target.exists():
        target = Path(folder) / f'{source.stem}_split_{index}'
        index += 1
    return Job('split', [pdf.document.tobytes()], target, ranges=ranges)


def prepare_job(editor, action, path=None):
    if action == 'unlock' and path is None and not editor.on_home and editor.pdf is not None:
        path = editor.pdf.source
    current = (not editor.on_home and editor.pdf and editor.pdf.page_count and path is None
               and action not in ('unlock', 'presentation'))
    if current and editor.pending and not editor.apply_change():
        return None
    title = _(TOOLS[action])
    if action == 'merge':
        paths = [editor.pdf.source] if current else []
        names, _filter = QFileDialog.getOpenFileNames(editor, title, '', 'PDF (*.pdf)')
        if not names:
            return None
        paths = _merge(editor, paths + [Path(name) for name in names])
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
    if action in ('compress', 'lock', 'unlock') and not _options(editor, job, source):
        return None
    suffix = {'word': '.docx', 'slides': '.pptx'}.get(action, '.pdf')
    default = source.with_suffix(suffix)
    if default == source or default.exists():
        default = source.with_name(f'{source.stem}_{action}{suffix}')
    index = 2
    while default.exists():
        default = source.with_name(f'{source.stem}_{action}_{index}{suffix}')
        index += 1
    name, _filter = QFileDialog.getSaveFileName(
        editor, title, str(default), f'{suffix[1:].upper()} (*{suffix})',
        options=QFileDialog.Option.DontConfirmOverwrite)
    if not name:
        return None
    job.target = Path(name if name.lower().endswith(suffix) else name + suffix)
    if current and editor.pdf.source in paths:
        # A saved copy need not match the file that the editor originally opened.
        snapshot = editor.pdf.document.tobytes()
        job.sources = [snapshot if path == editor.pdf.source else path for path in paths]
        if action == 'compress' and not editor.pdf.dirty and editor.pdf.source.is_file():
            job.original_size = editor.pdf.source.stat().st_size
    return job


class Working(QDialog):
    """Keep the editor responsive while a process owns the PDF and temporary files."""

    def reject(self):
        # Do not let Escape or Close interrupt the final file operation.
        pass


def execute(parent, job):
    dialog = Working(parent)
    dialog.finished.connect(dialog.deleteLater)
    dialog.setWindowTitle(_(TOOLS[job.action]))
    dialog.setMinimumWidth(360)
    layout = QVBoxLayout(dialog)
    layout.addWidget(QLabel(_('Spracúvam…')))
    progress = QProgressBar()
    progress.setRange(0, 0)
    layout.addWidget(progress)
    context = multiprocessing.get_context('spawn')
    receiver, sender = context.Pipe(duplex=False)
    with receiver, sender:
        worker = context.Process(target=run_worker, args=(job, sender))
        worker.start()
        sender.close()
        timer = QTimer(dialog)
        timer.timeout.connect(lambda: dialog.accept() if not worker.is_alive() else None)
        timer.start(70)
        dialog.exec()
        timer.stop()
        worker.join()
        worker.close()
        try:
            return receiver.recv()
        except EOFError:
            return 'Skontrolujte súbor a skúste to znova.'
