import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import weakref

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QToolButton

from bluepencil.i18n import _
from bluepencil.recent import RecentFiles


class RecentFilesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.settings = QSettings(str(self.root / 'settings.ini'), QSettings.Format.IniFormat)
        self.panel = RecentFiles(self.settings)
        self.panel.resize(760, 210)
        self.panel.show()
        self.addCleanup(self.panel.close)
        self.app.processEvents()

    def save(self, name):
        path = self.root / name
        path.write_bytes(b'PDF data')
        self.panel.remember(path)
        return str(path)

    def paths(self, panel):
        return [panel.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(panel.list.count())]

    def test_persist_only_ten_distinct_paths_most_recent_first(self):
        paths = [self.save(f'Dokument {i}.pdf') for i in range(12)]
        self.save('test.txt')
        self.panel.remember(paths[6])
        expected = list(reversed(paths[2:]))
        expected.remove(paths[6])
        expected.insert(0, paths[6])
        self.assertEqual(self.paths(self.panel), expected)
        self.settings.sync()
        restored = RecentFiles(QSettings(self.settings.fileName(), QSettings.Format.IniFormat))
        self.addCleanup(restored.close)
        self.assertEqual(self.paths(restored), expected)
        self.assertEqual(self.settings.allKeys(), ['recent/pdfFiles'])
        self.assertEqual(self.settings.value('recent/pdfFiles'), expected)

    def test_missing_files_reappear_without_probing_unc_paths(self):
        path = self.save('Žiadosť.PDF')
        Path(path).unlink()
        self.panel.refresh()
        self.assertEqual(self.paths(self.panel), [])
        self.assertFalse(self.panel.list.isVisible())
        Path(path).touch()
        self.panel.refresh()
        self.assertEqual(self.paths(self.panel), [path])
        with patch.object(Path, 'stat', side_effect=AssertionError('Network probe')):
            self.panel.remember(r'\\example.invalid\share\report.pdf')
            self.settings.setValue('recent/pdfFiles', [r'\\example.invalid\share\report.pdf'])
            self.panel.refresh()
        self.assertFalse(self.paths(self.panel))

    def test_open_via_mouse_and_keyboard_and_forget_without_removing_pdfs(self):
        older = self.save('one.pdf')
        newer = self.save('two.pdf')
        selected = []
        self.panel.selected.connect(selected.append)
        files = self.panel.list
        self.app.processEvents()
        center = files.visualItemRect(files.item(0)).center()
        QTest.mouseClick(files.viewport(), Qt.MouseButton.LeftButton, pos=center)
        files.setCurrentRow(1)
        QTest.keyClick(files, Qt.Key.Key_Return)
        self.assertEqual(selected, [newer, older])
        files.itemWidget(files.item(0)).findChild(QToolButton).click()
        self.assertEqual(self.paths(self.panel), [older])
        self.assertEqual(selected, [newer, older])
        self.panel.clear_button.click()
        self.assertFalse(self.settings.contains('recent/pdfFiles'))
        self.assertTrue(self.panel.hint.isVisible())
        self.assertTrue(all(Path(path).read_bytes() == b'PDF data' for path in (older, newer)))

    def test_removed_rows_do_not_hold_panel_until_deferred_deletion(self):
        self.save('example.pdf')
        panel = RecentFiles(self.settings)
        reference = weakref.ref(panel)
        panel.clear()
        panel.close()
        del panel
        # A stale row callback releasing the panel during Qt's destruction
        # of that same row could crash the next event loop.
        self.assertIsNone(reference())
        QTest.qWait(1)

    def test_draft_takes_precedence_over_the_on_disk_pdf(self):
        source = self.save('original.pdf')
        copy = self.save('copy.pdf')
        self.panel.set_draft(source)
        self.panel.refresh()
        self.assertEqual(self.paths(self.panel), [source, copy])
        self.assertEqual(self.settings.value('recent/pdfFiles'), [copy, source])
        opened = []
        self.panel.resume_requested.connect(lambda: opened.append('draft'))
        self.panel.selected.connect(opened.append)
        files = self.panel.list
        self.app.processEvents()
        item = files.item(0)
        self.assertIn(_('Neuložené zmeny'), item.data(Qt.ItemDataRole.AccessibleTextRole))
        QTest.mouseClick(files.viewport(), Qt.MouseButton.LeftButton, pos=files.visualItemRect(item).center())
        files.setCurrentRow(0)
        QTest.keyClick(files, Qt.Key.Key_Return)
        files.setCurrentRow(1)
        QTest.keyClick(files, Qt.Key.Key_Return)
        self.assertEqual(opened, ['draft', 'draft', copy])
        self.panel.set_draft(None)
        self.assertEqual(self.paths(self.panel), [copy, source])

    def test_unsaved_draft_stays_in_memory_and_survives_tool_outputs(self):
        source = self.root / 'removed.pdf'
        with patch.object(Path, 'stat', side_effect=AssertionError('Draft needs no disk access')):
            self.panel.set_draft(source)
        self.assertEqual(self.paths(self.panel), [str(source)])
        self.assertTrue(self.panel.clear_button.isVisible())
        self.assertFalse(self.settings.contains('recent/pdfFiles'))
        output = self.save('merged.pdf')
        self.assertEqual(self.paths(self.panel), [str(source), output])
        saved = self.root / 'copy.pdf'
        saved.touch()
        self.panel.remember(saved, saved_document=True)
        self.assertEqual(self.paths(self.panel), [str(saved), output])
        self.assertEqual(self.settings.value('recent/pdfFiles'), [str(saved), output])

    def test_removing_recent_entries_does_not_remove_other_drafts_or_documents(self):
        source = self.save('draft.pdf')
        copy = self.save('saved.pdf')
        self.panel.set_draft(source)
        files = self.panel.list
        files.itemWidget(files.item(0)).findChild(QToolButton).click()
        self.assertEqual(self.paths(self.panel), [copy])
        self.assertEqual(self.settings.value('recent/pdfFiles'), [copy])
        self.panel.set_draft(source)
        files.itemWidget(files.item(1)).findChild(QToolButton).click()
        self.assertEqual(self.paths(self.panel), [source])
        self.panel.clear_button.click()
        self.assertFalse(self.settings.contains('recent/pdfFiles'))
        self.assertTrue(self.panel.hint.isVisible())
        self.assertTrue(all(Path(path).read_bytes() == b'PDF data' for path in (source, copy)))

    def test_long_names_fit_in_both_directions(self):
        self.save('long document name ' * 6 + '.pdf')
        self.panel.resize(480, 155)
        for direction in (Qt.LayoutDirection.LeftToRight, Qt.LayoutDirection.RightToLeft):
            self.panel.setLayoutDirection(direction)
            self.app.processEvents()
            files = self.panel.list
            row = files.itemWidget(files.item(0))
            self.assertLessEqual(row.width(), files.viewport().width())
            self.assertEqual(files.horizontalScrollBar().maximum(), 0)
            self.assertIn('…', row.findChild(QLabel, 'recentName').text())
