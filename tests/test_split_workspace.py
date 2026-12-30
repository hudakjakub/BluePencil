import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pymupdf
from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from bluepencil.main import Editor, STYLE
from bluepencil.pdf_tools import process
from bluepencil.tool_dialogs import TOOLS


class SplitWorkspaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle('Fusion')
        cls.app.setStyleSheet(STYLE)

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.path = self.root / 'pages.pdf'
        with pymupdf.open() as pdf:
            for index in range(6):
                pdf.new_page(width=340, height=440).insert_text((20, 40), f'Page {index + 1}')
            pdf.save(self.path)
        settings = QSettings(str(self.root / 'settings.ini'), QSettings.Format.IniFormat)
        with patch('bluepencil.main.QSettings', return_value=settings):
            self.window = Editor()
        self.window._error = lambda e: self.fail(str(e))
        self.window.resize(950, 640)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        if self.window.split_panel:
            self.window.split_panel.cancel.click()
        if self.window.pdf:
            self.window.pdf.close()
            self.window.pdf = None
        self.window.pending = False
        self.window.close()
        self.app.processEvents()

    def start(self):
        self.window.open_file(path=self.path)
        self.window.run_tool('split')
        self.app.processEvents()
        return self.window.split_panel

    def click(self, index, *, cut=False):
        grid = self.window.split_panel.grid
        item = grid.item(index)
        grid.scrollToItem(item)
        self.app.processEvents()
        rect = grid.visualItemRect(item)
        point = grid.cut_rect(rect).center() if cut else rect.center()
        QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=point)

    def test_scissors_exclusions_and_manual_ranges_stay_in_sync(self):
        panel = self.start()
        self.assertTrue(panel.isVisible())
        self.assertFalse(self.window.splitter.isVisible())
        self.assertEqual(self.window.width(), 950)
        self.assertEqual(panel.grid.count(), 6)
        self.assertFalse(panel.submit.isEnabled())
        self.click(1, cut=True)
        self.assertEqual(panel.groups, [(0, 1), (2, 5)])
        self.assertTrue(panel.submit.isEnabled())
        self.click(1, cut=True)
        self.assertFalse(panel.submit.isEnabled())
        self.click(2)
        self.assertEqual(panel.groups, [(0, 1), (3, 5)])
        self.click(2)
        self.assertEqual(panel.groups, [(0, 5)])
        panel.separate.click()
        self.assertEqual(len(panel.groups), 6)
        panel.reset.click()
        self.assertEqual(panel.groups, [(0, 5)])
        panel.ranges.setText('2-3, 5, 6')
        self.assertEqual(panel.groups, [(1, 2), (4, 4), (5, 5)])
        self.click(4, cut=True)
        self.assertEqual(panel.groups, [(1, 2), (4, 5)])
        self.click(0)
        self.assertEqual(panel.groups, [(0, 2), (4, 5)])
        panel.ranges.setText('6, 2–3, 2')
        self.assertTrue(panel.submit.isEnabled())
        self.assertEqual(panel.groups, [(5, 5), (1, 2), (1, 1)])
        self.assertFalse(panel.grid.isEnabled())
        for text in ('', '1-', '0', '6–9', '3,'):
            panel.ranges.setText(text)
            self.assertFalse(panel.submit.isEnabled())
        panel.reset.click()
        for index in range(6):
            self.click(index)
        self.assertFalse(panel.submit.isEnabled())
        self.click(3)
        self.assertTrue(panel.submit.isEnabled())
        self.assertEqual(panel.groups, [(3, 3)])

    def test_export_uses_unsaved_edits_and_keeps_source_and_editor(self):
        window = self.window
        original = self.path.read_bytes()
        window.open_file(path=self.path)
        window.select_text(window.pdf.spans(0)[0])
        window.text.setPlainText('New')
        with patch.object(QFileDialog, 'getOpenFileName') as choose:
            window.tool_actions[list(TOOLS).index('split')].trigger()
            choose.assert_not_called()
        self.app.processEvents()
        self.click(1, cut=True)
        self.click(3)
        panel = window.split_panel
        with patch.object(QFileDialog, 'getExistingDirectory', return_value=''):
            panel.submit.click()
        self.assertIs(window.split_panel, panel)
        self.assertEqual(panel.groups, [(0, 1), (2, 2), (4, 5)])
        with patch.object(QFileDialog, 'getExistingDirectory', return_value=str(self.root)), \
                patch('bluepencil.tool_dialogs.execute', side_effect=lambda editor, job: process(job)):
            panel.submit.click()
        self.assertIsNone(window.split_panel)
        self.assertTrue(window.splitter.isVisible())
        self.assertEqual(window.pdf.page_count, 6)
        self.assertTrue(window.pdf.dirty)
        self.assertEqual(self.path.read_bytes(), original)
        results = []
        for path in sorted((self.root / 'pages_split').glob('*.pdf')):
            with pymupdf.open(path) as output:
                results.append([p.get_text().strip() for p in output])
        self.assertEqual(results, [['New', 'Page 2'], ['Page 3'], ['Page 5', 'Page 6']])

    def test_escape_and_shortcuts_leave_editor_unchanged(self):
        window = self.window
        window.open_file(path=self.path)
        window.duplicate_page()
        window.run_tool('split')
        panel = window.split_panel
        panel.grid.setFocus()
        panel.grid.setCurrentRow(2)
        QTest.keyClick(panel.grid, Qt.Key.Key_Space)
        self.assertEqual(panel.groups, [(0, 2), (3, 6)])
        QTest.keyClick(panel.grid, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(window.pdf.page_count, 7)
        with patch.object(QFileDialog, 'getSaveFileName') as save:
            QTest.keyClick(panel.grid, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
            save.assert_not_called()
        QTest.keyClick(panel.grid, Qt.Key.Key_Escape)
        self.assertIsNone(window.split_panel)
        self.assertTrue(window.splitter.isVisible())
        self.assertEqual(window.pdf.page_count, 7)

    def test_split_cross_goes_home_and_keeps_unsaved_editor_changes(self):
        window = self.window
        window.open_file(path=self.path)
        window.duplicate_page()
        window.run_tool('split')
        self.app.processEvents()
        panel = window.split_panel
        self.click(2, cut=True)
        self.assertLess(panel.width() - panel.home_button.geometry().right(), 32)
        with patch.object(QFileDialog, 'getExistingDirectory') as choose:
            panel.home_button.click()
            choose.assert_not_called()
        self.assertTrue(window.empty.isVisible())
        self.assertIsNone(window.split_panel)
        window.back_button.click()
        self.assertTrue(window.splitter.isVisible())
        self.assertEqual(window.pdf.page_count, 7)
        self.assertTrue(window.pdf.dirty)

    def test_home_split_returns_to_a_draggable_output_folder(self):
        window = self.window
        panel = window.home_tools
        panel.buttons['split'].click()
        self.assertEqual(panel.form.destination.text(), '')
        self.assertFalse(panel.form.destination.icon().isNull())
        self.assertFalse(panel.form.folder_label.isVisible())
        panel.form.set_files([self.path])
        self.assertIsNotNone(window.split_panel)
        self.app.processEvents()
        self.click(2, cut=True)
        with patch('bluepencil.tool_dialogs.execute', side_effect=lambda editor, job: process(job)), \
                patch.object(QFileDialog, 'getExistingDirectory') as choose:
            window.split_panel.submit.click()
            choose.assert_not_called()
        QTest.qWait(1320)
        self.assertFalse(window._busy())
        self.assertTrue(panel.result.row.isVisible())
        self.assertEqual(panel.result.path, self.root / 'pages_split')
        self.assertEqual(len(list(panel.result.path.glob('*.pdf'))), 2)
        panel.again.click()
        self.assertFalse(panel.form.submit.isEnabled())
        self.assertTrue(panel.form.pick.isVisible())

    def test_welcome_split_uses_selected_file_until_cancelled(self):
        with patch.object(QFileDialog, 'getOpenFileName', return_value=(str(self.path), 'PDF')):
            self.window.run_tool('split')
            self.window.home_tools.form.pick.click()
        self.app.processEvents()
        panel = self.window.split_panel
        self.assertEqual(panel.grid.count(), 6)
        panel.home_button.click()
        self.assertIsNone(self.window.pdf)
        self.assertTrue(self.window.empty.isVisible())
        self.path.rename(self.root / 'available.pdf')
