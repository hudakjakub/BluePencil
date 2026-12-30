import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from bluepencil.tool_result import ToolResult


class ToolResultTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve() / 'výstup #1'
        self.folder.mkdir()
        self.pdf = self.folder / ('very long name ' * 6 + '.pdf')
        self.pdf.touch()
        self.result = ToolResult()
        self.addCleanup(self.result.close)
        self.result.resize(420, 190)
        self.result.show()
        self.done = Mock()
        self.result.finished.connect(self.done)

    def finish_fast(self, path):
        self.result.start()
        self.result._minimum.stop()
        self.result.complete(path)
        self.app.processEvents()
        self.done.assert_called_once_with()

    def test_fast_work_stays_busy_and_finishes_once(self):
        result = self.result
        start = time.monotonic()
        times = []
        result.finished.connect(lambda: times.append(time.monotonic() - start))
        result.start()
        result.complete(self.pdf)
        self.assertEqual(result.progress.maximum(), 0)
        self.assertFalse(result.row.isVisible())
        self.assertFalse(self.done.called)
        deadline = start + 3
        while not times and time.monotonic() < deadline:
            QTest.qWait(20)
        self.done.assert_called_once_with()
        self.assertGreaterEqual(times[0], 1.24)
        self.assertEqual(result.progress.value(), 100)
        self.assertTrue(result.row.isVisible())
        self.assertTrue(result.check.isVisible())
        result.complete(self.folder)
        self.done.assert_called_once_with()
        self.assertEqual(result.path, self.pdf)

    def test_slow_work_waits_for_completion_and_reset_disarms_timer(self):
        result = self.result
        result.start()
        result.complete(self.pdf)
        result.reset()
        self.assertFalse(result._minimum.isActive())
        self.assertIsNone(result.path)
        self.assertFalse(result.row.isVisible())
        result.complete(self.pdf)
        self.done.assert_not_called()
        result.start()
        result._minimum.start(1)
        QTest.qWait(35)
        self.done.assert_not_called()
        result.complete(self.folder)
        self.done.assert_called_once_with()
        self.assertEqual(result.path, self.folder)

    def test_open_folder_never_opens_the_file_and_long_path_is_selectable(self):
        with patch('bluepencil.tool_result.QDesktopServices.openUrl') as open_url:
            self.finish_fast(self.pdf)
            open_url.assert_not_called()
            self.assertLess(self.result.minimumSizeHint().height(), 180)
            self.assertEqual(self.result.width(), 420)
            self.assertEqual(self.result.row.toolTip(), str(self.pdf))
            self.result.row.location.selectAll()
            self.assertEqual(self.result.row.location.selectedText(), str(self.pdf))
            self.result.open_folder.click()
            self.assertEqual(Path(open_url.call_args.args[0].toLocalFile()), self.folder)
            self.done.reset_mock()
            self.finish_fast(self.folder)
            self.result.open_folder.click()
            self.assertEqual(Path(open_url.call_args.args[0].toLocalFile()), self.folder)

    def test_narrow_result_stacks_controls_without_losing_path_or_drag(self):
        result = self.result
        self.finish_fast(self.pdf)
        for width in (194, 277, 420, 194):
            with self.subTest(width=width):
                result.resize(width, 206 if width < 420 else 180)
                self.app.processEvents()
                self.assertEqual(result.width(), width)
                self.assertLessEqual(result.minimumSizeHint().width(), 194)
                self.assertLessEqual(result.hint.heightForWidth(result.hint.width()), result.hint.height())
                self.assertTrue(result.rect().contains(result.open_folder.geometry()))
                self.assertFalse(result.hint.geometry().intersects(result.open_folder.geometry()))
                self.assertEqual(result.open_folder.y() > result.hint.geometry().bottom(), width < 420)
                self.assertEqual(result.row.toolTip(), str(self.pdf))
                result.row.location.selectAll()
                self.assertEqual(result.row.location.selectedText(), str(self.pdf))
                self.assertIn('.pdf', result.row.name.text())

    def test_drag_exports_one_local_url_copy_only_after_threshold(self):
        for path in (self.pdf, self.folder):
            with self.subTest(path=path), patch('bluepencil.tool_result.QDrag') as drag:
                self.done.reset_mock()
                self.result.resize(194 if path.is_file() else 420, 206)
                self.finish_fast(path)
                row = self.result.row
                QTest.mousePress(row, Qt.MouseButton.LeftButton, pos=QPoint(16, 20))
                QTest.mouseMove(row, QPoint(17, 20))
                drag.assert_not_called()
                QTest.mouseMove(row, QPoint(16 + QApplication.startDragDistance(), 25))
                QTest.mouseRelease(row, Qt.MouseButton.LeftButton)
                drag.return_value.exec.assert_called_once_with(Qt.DropAction.CopyAction)
                mime = drag.return_value.setMimeData.call_args.args[0]
                self.assertEqual([Path(url.toLocalFile()) for url in mime.urls()], [path])
