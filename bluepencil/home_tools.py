"""Home tool cards, local input choices, and inline output."""
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen
from PySide6.QtWidgets import (
    QBoxLayout, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from .i18n import _
from .pdf_tools import Job
from .tool_dialogs import (
    CONVERSIONS, HINTS, TOOLS, ConversionChoices, ToolTile, compression_sizes, default_target, file_list, file_size,
    home_button, tool_icon, tool_settings,
)
from .tool_result import ToolResult, result_icon
from .transitions import prepare_slide, prepare_transition


class DropZone(QWidget):
    def paintEvent(self, event):
        active = self.property('dragActive')
        pen = QPen(QColor('#365f9e' if active else '#93abc9'), 1.5)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setDashPattern([4, 3])
        # Keep the entire stroke inside the widget even at fractional display scales.
        bounds = QRectF(self.rect()).adjusted(1.25, 1.25, -1.25, -1.25)
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setBrush(QColor('#edf4ff' if active else '#f5f8fd'))
            painter.setPen(pen)
            painter.drawRoundedRect(bounds, 8, 8)


class ToolForm(QWidget):
    requested = Signal()
    language_changed = Signal()

    def __init__(self, action):
        super().__init__()
        self.action = action
        self.source = None
        self.folder = None
        self.files = None
        self.valid = True
        self.multi = action in ('images', 'merge')
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(6)
        self.submit = QPushButton()
        self.submit.setObjectName('primary')
        self.submit.clicked.connect(self.requested)
        self.pattern = 'PDF (*.pdf)'
        self.drop_message = 'Sem presuňte súbory PDF.' if self.multi else 'Sem presuňte PDF.'
        self.extensions = ('.pdf',)
        if action == 'images':
            self.pattern = 'Obrázky (*.jpg *.jpeg *.png)'
            self.extensions = ('.jpg', '.jpeg', '.png')
            self.drop_message = 'Sem presuňte obrázky JPG alebo PNG.'
        elif action == 'presentation':
            self.pattern = 'PowerPoint (*.pptx)'
            self.extensions = ('.pptx',)
            self.drop_message = 'Sem presuňte prezentáciu PowerPoint.'
        self.zone = self.add(DropZone(), 1)
        self.zone.setObjectName('toolDrop')
        self.zone.setAcceptDrops(True)
        zone = QVBoxLayout(self.zone)
        zone.setContentsMargins(7, 7, 7, 7)
        zone.setSpacing(5)
        zone.addStretch()
        self.filename = QLabel(textFormat=Qt.TextFormat.PlainText, wordWrap=True)
        self.filename.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.filename.setAlignment(Qt.AlignmentFlag.AlignCenter)
        zone.addWidget(self.filename)
        self.pick = QPushButton()
        self.pick.clicked.connect(self.choose_input)
        zone.addWidget(self.pick, 0, Qt.AlignmentFlag.AlignCenter)
        zone.addStretch()
        if self.multi:
            self.files, self.controls, self.append_files = file_list(self, action, self.pattern, compact=True)
            self.files.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
            self.body.setStretchFactor(self.files, 3)
            for signal in (self.files.model().rowsInserted, self.files.model().rowsRemoved):
                signal.connect(self._display_list)
            self._display_list()
        elif action in HINTS:
            self.hint = self.add(QLabel(wordWrap=True))
            self.hint.setObjectName('muted')
            self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if action == 'split':
            self.submit.hide()
        self.settings = tool_settings(self, action)
        self.destination = QPushButton()
        self.destination.setObjectName('destination')
        self.destination.setIcon(QIcon(result_icon(folder=True)))
        self.destination.setIconSize(QSize(20, 20))
        self.destination.setFixedSize(32, 32)
        self.destination.clicked.connect(self.choose_folder)
        self.folder_label = self.add(QLabel(textFormat=Qt.TextFormat.PlainText))
        self.folder_label.setObjectName('muted')
        self.folder_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.folder_label.hide()
        self.footer = QHBoxLayout()
        self.footer.addWidget(self.submit, 1)
        self.footer.addWidget(self.destination, 0, Qt.AlignmentFlag.AlignTrailing)
        self.body.addLayout(self.footer)
        self.retranslate()
        if not self.multi:
            self.set_valid(self.valid)

    def retranslate(self):
        labels = {'unlock': 'Uložiť bez hesla', 'compress': 'Zmenšiť PDF'}
        self.submit.setText(_(labels.get(self.action, TOOLS[self.action])))
        self.pick.setText(_('Vybrať súbory') if self.multi else _('Vybrať súbor'))
        if self.multi:
            self._display_list()
        elif self.action in HINTS:
            self.hint.setText(_(HINTS[self.action]))
        if not self.source:
            self.filename.setText(_(self.drop_message))
        self.destination.setAccessibleName(_('Zmeniť priečinok'))
        self.destination.setToolTip(_('Zmeniť priečinok'))
        self.language_changed.emit()
        self._fit_labels()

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

    def clear_passwords(self):
        if self.action in ('lock', 'unlock'):
            for field in self.findChildren(QLineEdit):
                field.clear()

    def accepts(self, paths):
        return bool(paths and (self.multi or len(paths) == 1) and
                    all(p.suffix.lower() in self.extensions and p.is_file() for p in paths))

    def set_files(self, paths):
        if not self.accepts(paths):
            return
        if self.multi:
            self.append_files(paths)
        else:
            if self.action == 'compress':
                try:
                    size = paths[0].stat().st_size
                except OSError:
                    return
                self.compression.set_source(size)
            self.source = paths[0]
            self.filename.setToolTip(str(self.source))
            self._fit_name()
            self.set_valid(self.valid)
        if self.action == 'split':
            self.submit.show()
            self.requested.emit()
        elif self.action in ('lock', 'unlock'):
            self.findChild(QLineEdit).setFocus()

    def _fit_name(self):
        if self.source:
            name = self.filename.fontMetrics().elidedText(
                self.source.name, Qt.TextElideMode.ElideMiddle, max(50, self.filename.width()))
            if self.action == 'compress':
                name += '\n' + _('Veľkosť súboru: {size}').format(size=file_size(self.compression.source_size))
            self.filename.setText(name)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_labels()

    def _fit_labels(self):
        self._fit_name()
        needed = self.submit.sizeHint().width() + self.footer.spacing() + self.destination.width()
        self.footer.setDirection(QBoxLayout.Direction.BottomToTop if self.width() < needed
                                 else QBoxLayout.Direction.LeftToRight)
        self._fit_destination()

    def choose_input(self):
        args = (self, _(TOOLS[self.action]), '', _(self.pattern))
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
        if not self.folder:
            return
        caption = str(self.folder)
        self.destination.setToolTip(_('Zmeniť priečinok') + '\n' + caption)
        self.folder_label.setToolTip(caption)
        self.folder_label.setText(self.folder_label.fontMetrics().elidedText(
            caption, Qt.TextElideMode.ElideMiddle, self.width()))
        self.folder_label.show()

    def job(self):
        paths = self.sources()
        target = default_target(self.action, paths[0], self.folder)
        return Job(self.action, paths, target, **self.settings())


class HomeTools(QWidget):
    """Expand one column of tools while keeping the other column available."""

    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.form = None
        self.running = False
        self.key = None
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(10)
        self.buttons = {}
        actions = dict(zip(TOOLS, editor.tool_actions, strict=True))
        for index, key in enumerate(key for key in TOOLS if key not in CONVERSIONS):
            button = ToolTile()
            button.setDefaultAction(actions[key])
            button.setObjectName('pdfTool')
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setIconSize(QSize(30, 30))
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            self.buttons[key] = button
            self.grid.addWidget(button, index // 2, index % 2)
            self.grid.setColumnStretch(index % 2, 1)
            self.grid.setRowStretch(index // 2, 1)
        self.detail = QFrame(self)
        self.detail.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.detail.hide()
        self.detail.setObjectName('toolDetail')
        self.body = QVBoxLayout(self.detail)
        self.body.setContentsMargins(11, 8, 11, 11)
        self.body.setSpacing(6)
        header = QHBoxLayout()
        self.header = header
        self.icon = QLabel()
        header.addWidget(self.icon)
        self.title = QLabel()
        self.title.setWordWrap(True)
        self.title.setObjectName('toolTitle')
        header.addWidget(self.title, 1)
        self.back = home_button(header, self.collapse)
        self.body.addLayout(header)
        self.choices = ConversionChoices(actions, self._switch_format)
        self.body.addWidget(self.choices, 1)
        self.change = QPushButton()
        self.change.setObjectName('changeFormat')
        self.change.clicked.connect(self._choose_format)
        self.body.addWidget(self.change)
        self.result = ToolResult()
        self.result.finished.connect(self._finished)
        self.body.addWidget(self.result, 1)
        self.again = QPushButton()
        self.again.clicked.connect(self._reset)
        self.body.addWidget(self.again)
        self.retranslate()
        self.setMinimumHeight(316)
        self.setMaximumHeight(422)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setStyleSheet('''
            #toolDetail { border: 1px solid #c8d4e5; border-radius: 9px; background: white; }
            #toolTitle { font-size: 15px; font-weight: 600; }
            #inputFiles { background: #f5f8fd; border: 1px dashed #93abc9; border-radius: 7px; padding: 4px; }
            #inputFiles::item { padding: 5px 8px; border-radius: 4px; }
            #inputFiles::item:selected { background: #dce8fb; color: #244674; }
            #toolDetail[active="true"] #inputFiles {
                border-color: #365f9e; background: #e6effc; }
            QPushButton { padding: 6px 7px; }
            QLabel#muted { font-size: 12px; }
            QToolButton#pdfTool { border: 1px solid #c8d4e5; border-radius: 8px; background: white;
                                  font-size: 14px; font-weight: 600; padding: 4px; }
            QToolButton#pdfTool:hover, QToolButton#pdfTool:focus { background: #f0f5ff; border-color: #6381ab; }
            QToolButton#pdfTool:pressed { background: #e6effc; }
            QPushButton#changeFormat { color: #365f9e; padding: 2px; border: 0; font-size: 12px; }
            QPushButton#destination { padding: 3px; }
            QLineEdit, QComboBox { padding: 5px 8px; }
        ''')

    def retranslate(self):
        self.change.setText(_('Zmeniť formát'))
        self.again.setText(_('Ďalší súbor'))
        self.back.setToolTip(_('Domov'))
        self.back.setAccessibleName(_('Domov'))
        self.header.removeWidget(self.back)
        self.header.insertWidget(0 if self.isRightToLeft() else -1, self.back)
        self.choices.retranslate()
        self.result.retranslate()
        if self.form:
            self.form.retranslate()
        if self.key:
            self._title(self.form.action if self.form and self.choices.isHidden() else self.key)

    def highlight(self, active):
        if bool(self.detail.property('active')) == active:
            return
        self.detail.setProperty('active', active)
        if self.form:
            self.form.zone.setProperty('dragActive', active)
            self.form.zone.update()
            item = self.form.files
            if item is not None:
                item.style().unpolish(item)
                item.style().polish(item)
                item.update()

    def _column(self, key):
        return self.grid.getItemPosition(self.grid.indexOf(self.buttons[key]))[1]

    def _title(self, action):
        self.icon.setPixmap(tool_icon(action).pixmap(21, 21))
        self.title.setText(_(TOOLS[action]))

    def expand(self, action):
        if self.running:
            return
        self.collapse(animate=False)
        self.key = 'converter' if action in CONVERSIONS else action
        button = self.buttons[self.key]
        column = self._column(self.key)
        play = prepare_transition(self, button)
        for key, entry in self.buttons.items():
            entry.setVisible(self._column(key) != column)
        self.grid.addWidget(self.detail, 0, column, 3, 1)
        self.detail.show()
        self.result.hide()
        self.again.hide()
        if action == 'converter':
            self._choose_format()
        else:
            self._set_form(action)
        self.grid.activate()
        play(self.detail)

    def _choose_format(self):
        reveal = prepare_slide(self.detail, forward=False) if self.form else None
        self._title('converter')
        self.change.hide()
        if self.form:
            self.form.hide()
        self.choices.show()
        selected = self.form.action if self.form else 'word'
        self.choices.buttons[selected].setFocus()
        if reveal:
            reveal()

    def _discard_form(self):
        if self.form:
            self.form.clear_passwords()
            self.body.removeWidget(self.form)
            self.form.hide()
            self.form.deleteLater()
            self.form = None

    def _set_form(self, action):
        self._discard_form()
        self.result.reset()
        self.again.hide()
        self.result.hide()
        self.choices.hide()
        self._title(action)
        self.change.setVisible(self.key == 'converter')
        self.form = ToolForm(action)
        self.form.requested.connect(self._submit)
        self.body.insertWidget(self.body.indexOf(self.result), self.form, 1)
        self.form.show()
        self.form.pick.setFocus()

    def _switch_format(self, action):
        reveal = prepare_slide(self.detail)
        previous = self.form
        if previous and previous.action == action:
            self.choices.hide()
            self.change.show()
            self._title(action)
            previous.show()
            previous.pick.setFocus()
        else:
            paths = previous.sources() if previous else []
            folder = previous.folder if previous else None
            self._set_form(action)
            self.form.folder = folder
            self.form._fit_destination()
            self.form.set_files(paths)
        reveal()

    def _reset(self):
        reveal = prepare_slide(self.detail, forward=False)
        self._set_form(self.form.action)
        reveal()

    def collapse(self, *, animate=True):
        if self.running or not self.key:
            return
        target = self.buttons[self.key]
        if animate:
            play = prepare_transition(self, self.detail, expanding=False)
        self.detail.hide()
        self.grid.removeWidget(self.detail)
        self._discard_form()
        self.key = None
        self.result.reset()
        for button in self.buttons.values():
            button.show()
        self.grid.activate()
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
        self.change.hide()
        self.result.show()
        self.result.start()
        self.editor._update_actions()
        if self.editor._execute_job(job):
            self.form.clear_passwords()
            sizes = compression_sizes(job) if job.action == 'compress' else None
            self.result.complete(job.target, sizes)
        else:
            self.result.reset()
            self.result.hide()
            self.change.setVisible(self.key == 'converter')
            self.form.show()
            self._finished(success=False)

    def _finished(self, success=True):
        self.running = False
        self.back.setEnabled(True)
        self.again.setVisible(success)
        self.editor._update_actions()
        if success:
            self.result.open_folder.setFocus()
