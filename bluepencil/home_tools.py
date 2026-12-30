"""Home tool cards, local input choices, and inline output."""
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from .i18n import _
from .pdf_tools import Job
from .tool_dialogs import (
    CONVERSIONS, HINTS, TOOLS, _tool_button, default_target, file_list, home_button, tool_icon, tool_settings,
)
from .tool_result import ToolResult
from .transitions import prepare_transition


class ToolForm(QWidget):
    requested = Signal()
    change_format = Signal(str)

    def __init__(self, action, converter=False):
        super().__init__()
        self.action = action
        self.source = None
        self.folder = None
        self.files = None
        self.valid = True
        self.multi = action in ('images', 'merge')
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(9)
        self.submit = QPushButton(_('Uložiť bez hesla') if action == 'unlock' else _(TOOLS[action]))
        self.submit.setObjectName('primary')
        self.submit.clicked.connect(self.requested)
        if converter:
            formats = self.add(QComboBox())
            formats.setAccessibleName(_('Vyberte formát'))
            formats.setObjectName('conversionFormat')
            for key in CONVERSIONS:
                formats.addItem(tool_icon(key), _(TOOLS[key]), key)
            formats.setCurrentIndex(formats.findData(action))
            formats.activated.connect(lambda i: self.change_format.emit(formats.itemData(i)))

        self.pattern = 'PDF (*.pdf)'
        message = _('Sem presuňte súbory PDF.') if self.multi else _('Sem presuňte PDF.')
        self.extensions = ('.pdf',)
        if action == 'images':
            self.pattern = _('Obrázky (*.jpg *.jpeg *.png)')
            self.extensions = ('.jpg', '.jpeg', '.png')
            message = _('Sem presuňte obrázky JPG alebo PNG.')
        elif action == 'presentation':
            self.pattern = 'PowerPoint (*.pptx)'
            self.extensions = ('.pptx',)
            message = _('Sem presuňte prezentáciu PowerPoint.')
        self.zone = self.add(QFrame(), 1)
        self.zone.setObjectName('toolDrop')
        self.zone.setAcceptDrops(True)
        zone = QHBoxLayout(self.zone)
        zone.setContentsMargins(14, 8, 14, 8)
        self.filename = QLabel(message, textFormat=Qt.TextFormat.PlainText, wordWrap=True)
        self.filename.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        zone.addWidget(self.filename, 1)
        self.pick = QPushButton(_('Vybrať súbory') if self.multi else _('Vybrať súbor'))
        self.pick.clicked.connect(self.choose_input)
        zone.addWidget(self.pick)
        if self.multi:
            self.files, self.controls, self.append_files = file_list(self, action, self.pattern, compact=True)
            self.files.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
            self.body.setStretchFactor(self.files, 3)
            for signal in (self.files.model().rowsInserted, self.files.model().rowsRemoved):
                signal.connect(self._display_list)
            self._display_list()
        elif action in HINTS:
            self.add(QLabel(_(HINTS[action]), wordWrap=True)).setObjectName('muted')
        self.settings = tool_settings(self, action)
        footer = QHBoxLayout()
        self.destination = QPushButton(_('Vedľa pôvodného súboru'))
        self.destination.setObjectName('destination')
        self.destination.setAccessibleName(_('Zmeniť priečinok'))
        self.destination.setToolTip(_('Zmeniť priečinok'))
        self.destination.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.destination.clicked.connect(self.choose_folder)
        footer.addWidget(self.destination, 1)
        footer.addWidget(self.submit)
        self.body.addLayout(footer)
        if not self.multi:
            self.set_valid(self.valid)

    def add(self, widget, stretch=0):
        self.body.addWidget(widget, stretch)
        return widget

    def _display_list(self):
        populated = self.files.count() > 0
        self.files.setVisible(populated)
        self.controls.setVisible(populated)
        self.zone.setVisible(not populated)
        if populated:
            self.files.setToolTip(_('Pridať súbory'))

    def sources(self):
        if self.multi:
            return [self.files.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.files.count())]
        return [self.source] if self.source else []

    def set_valid(self, valid):
        self.valid = valid
        self.submit.setEnabled(valid and self.source is not None)

    def accepts(self, paths):
        return bool(paths and (self.multi or len(paths) == 1) and
                    all(p.suffix.lower() in self.extensions and p.is_file() for p in paths))

    def set_files(self, paths):
        if not self.accepts(paths):
            return
        if self.multi:
            self.append_files(paths)
        else:
            self.source = paths[0]
            self.filename.setToolTip(str(self.source))
            self._fit_name()
            self.set_valid(self.valid)
        if field := self.findChild(QLineEdit):
            field.setFocus()

    def _fit_name(self):
        if self.source:
            self.filename.setText(self.filename.fontMetrics().elidedText(
                self.source.name, Qt.TextElideMode.ElideMiddle, max(50, self.filename.width())))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_name()
        self._fit_destination()

    def choose_input(self):
        args = (self, _(TOOLS[self.action]), '', self.pattern)
        if self.multi:
            names, _filter = QFileDialog.getOpenFileNames(*args)
        else:
            name, _filter = QFileDialog.getOpenFileName(*args)
            names = [name] if name else []
        if names:
            self.set_files([Path(name) for name in names])

    def choose_folder(self):
        paths = self.sources()
        start = self.folder or (paths[0].parent if paths else '')
        folder = QFileDialog.getExistingDirectory(self, _('Priečinok výstupu'), str(start))
        if folder:
            self.folder = Path(folder)
            self._fit_destination()

    def _fit_destination(self):
        caption = str(self.folder) if self.folder else _('Vedľa pôvodného súboru')
        self.destination.setToolTip(_('Zmeniť priečinok') + '\n' + caption)
        self.destination.setText(self.destination.fontMetrics().elidedText(
            caption, Qt.TextElideMode.ElideMiddle, max(30, self.destination.width() - 12)))

    def job(self):
        paths = self.sources()
        target = default_target(self.action, paths[0], self.folder)
        return Job(self.action, paths, target, **self.settings())


class HomeTools(QStackedWidget):
    """Expand a tool in its own column. Keep the editor draft separate."""

    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.form = None
        self.running = False
        self.key = None
        self.grid = QWidget()
        grid = QGridLayout(self.grid)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(9)
        self.buttons = {}
        for i, (key, entry) in enumerate(zip(TOOLS, editor.tool_actions, strict=True)):
            button = _tool_button(key, entry)
            button.setMinimumHeight(43)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            button.clicked.connect(entry.trigger)
            self.buttons[key] = button
            grid.addWidget(button, i // 2, i % 2)
            grid.setColumnStretch(i % 2, 1)
        self.addWidget(self.grid)
        self.detail = QFrame()
        self.detail.setObjectName('toolDetail')
        self.body = QVBoxLayout(self.detail)
        self.body.setContentsMargins(16, 12, 16, 14)
        self.body.setSpacing(10)
        header = QHBoxLayout()
        self.icon = QLabel()
        header.addWidget(self.icon)
        self.title = QLabel()
        self.title.setObjectName('toolTitle')
        header.addWidget(self.title, 1)
        self.back = home_button(header, self.collapse)
        self.body.addLayout(header)
        self.result = ToolResult()
        self.result.finished.connect(self._finished)
        self.body.addWidget(self.result, 1)
        self.again = QPushButton(_('Ďalší súbor'))
        self.again.clicked.connect(self._reset)
        self.body.addWidget(self.again, 0, Qt.AlignmentFlag.AlignRight)
        self.addWidget(self.detail)
        self.setMinimumHeight(316)
        self.setMaximumHeight(422)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setStyleSheet('''
            #toolDetail { border: 1px solid #c8d4e5; border-radius: 9px; background: white; }
            #toolTitle { font-size: 17px; font-weight: 600; }
            #toolDrop, #inputFiles { background: #f5f8fd; border: 1px dashed #93abc9; border-radius: 7px; }
            #inputFiles { padding: 4px; }
            #inputFiles::item { padding: 5px 8px; border-radius: 4px; }
            #inputFiles::item:selected { background: #dce8fb; color: #244674; }
            #toolDetail[active="true"] #toolDrop, #toolDetail[active="true"] #inputFiles {
                border-color: #365f9e; background: #e6effc; }
            QPushButton { padding: 7px 10px; }
            QPushButton#pdfTool { text-align: left; padding: 2px 10px; border-radius: 7px; }
            QPushButton#destination { text-align: left; color: #365f9e; border: none; padding: 3px; }
            QPushButton#destination:hover { background: #edf4ff; text-decoration: underline; }
            QLineEdit, QComboBox { padding: 5px 8px; }
        ''')

    def highlight(self, active):
        if bool(self.detail.property('active')) == active:
            return
        self.detail.setProperty('active', active)
        if self.form:
            for item in (self.form.zone, self.form.files):
                if item is not None:
                    item.style().unpolish(item)
                    item.style().polish(item)
                    item.update()

    def expand(self, key):
        if self.running:
            return
        play = prepare_transition(self, self.buttons[key])
        self.key = key
        self.icon.setPixmap(tool_icon(key).pixmap(26, 26))
        self.title.setText(_(TOOLS[key]))
        self._set_form('word' if key == 'converter' else key)
        self.setCurrentWidget(self.detail)
        self.form.pick.setFocus()
        play(self.detail)

    def _discard_form(self):
        if self.form:
            for field in self.form.findChildren(QLineEdit):
                field.clear()
            self.body.removeWidget(self.form)
            self.form.hide()
            self.form.deleteLater()
            self.form = None

    def _set_form(self, action):
        self._discard_form()
        self.result.reset()
        self.again.hide()
        self.result.hide()
        self.form = ToolForm(action, self.key == 'converter')
        self.form.requested.connect(self._submit)
        self.form.change_format.connect(self._switch_format)
        self.body.insertWidget(1, self.form, 1)
        self.form.show()

    def _switch_format(self, action):
        previous = self.form
        if previous.action == action:
            return
        paths, folder = previous.sources(), previous.folder
        self._set_form(action)
        self.form.folder = folder
        self.form._fit_destination()
        self.form.set_files(paths)

    def _reset(self):
        self._set_form(self.form.action)
        self.form.pick.setFocus()

    def collapse(self, *, animate=True):
        if self.running or not self.key:
            return
        target = self.buttons[self.key]
        if animate:
            play = prepare_transition(self, self.detail, expanding=False)
        self.setCurrentWidget(self.grid)
        self._discard_form()
        self.key = None
        self.result.reset()
        if animate:
            target.setFocus()
            play(target)

    def _submit(self):
        if self.running or self.editor._busy() or not self.form.submit.isEnabled():
            return
        try:
            if self.form.action == 'split':
                self.editor.run_tool('split', self.form.source)
            else:
                self.execute(self.form.job())
        except Exception as exc:
            self.editor._error(exc)

    def execute(self, job):
        self.running = True
        self.back.setEnabled(False)
        self.form.hide()
        self.result.show()
        self.result.start()
        self.editor._update_actions()
        if self.editor._execute_job(job):
            for field in self.form.findChildren(QLineEdit):
                field.clear()
            self.result.complete(job.target)
        else:
            self.result.reset()
            self.result.hide()
            self.form.show()
            self._finished(success=False)

    def _finished(self, success=True):
        self.running = False
        self.back.setEnabled(True)
        self.again.setVisible(success)
        self.editor._update_actions()
        if success:
            self.result.open_folder.setFocus()
