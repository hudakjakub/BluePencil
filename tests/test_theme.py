import os
import tempfile
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QFileDialog, QLineEdit, QMessageBox

from bluepencil.main import Editor, apply_light_theme


class LightThemeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.palette = self.app.palette()
        self.stylesheet = self.app.styleSheet()
        self.scheme = self.app.styleHints().colorScheme()
        self.app.setStyleSheet('')
        self.app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
        dark = QPalette()
        for role in (QPalette.ColorRole.Window, QPalette.ColorRole.Base, QPalette.ColorRole.Button,
                     QPalette.ColorRole.ToolTipBase):
            dark.setColor(role, QColor('#222222'))
        self.app.setPalette(dark)
        apply_light_theme(self.app)
        self.window = Editor()

    def tearDown(self):
        self.window.close()
        self.app.styleHints().setColorScheme(self.scheme)
        self.app.setPalette(self.palette)
        self.app.setStyleSheet(self.stylesheet)

    def assert_light(self, widget):
        for role in (QPalette.ColorRole.Window, QPalette.ColorRole.Base, QPalette.ColorRole.Button,
                     QPalette.ColorRole.ToolTipBase):
            self.assertGreater(widget.palette().color(role).lightness(), 230, (type(widget).__name__, role))
        for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
            self.assertLess(widget.palette().color(QPalette.ColorGroup.Active, role).lightness(), 100)

    def test_light_palette_reaches_popups_inputs_and_dialogs_after_dark_startup(self):
        self.assertNotEqual(self.app.styleHints().colorScheme(), Qt.ColorScheme.Dark)
        self.assertFalse(self.app.testAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs))
        with tempfile.TemporaryDirectory() as directory:
            file_dialog = QFileDialog(self.window, 'Otvoriť PDF', directory, 'PDF (*.pdf)')
            message = QMessageBox(QMessageBox.Icon.Warning, 'Upozornenie', 'Skúšobná správa',
                                 QMessageBox.StandardButton.Ok, self.window)
            context_menu = self.window.text.createStandardContextMenu()
            for widget in (self.window, self.window.pages_menu, context_menu, self.window.font_size,
                           self.window.font_size.view(), self.window.white_background,
                           self.window.text, QLineEdit(self.window), file_dialog, message):
                self.assert_light(widget)
            self.assertEqual(file_dialog.palette().color(QPalette.ColorRole.Highlight).name(), '#dce8fb')
            context_menu.close()
            file_dialog.close()
            message.close()

    def test_open_and_save_icons_fill_the_same_toolbar_slot(self):
        window = self.window
        window.show()
        self.app.processEvents()
        window.save_button.setEnabled(True)
        slot = window.open_button.width()

        def icon_bounds(button):
            image = button.grab().toImage()
            scale = image.devicePixelRatio()
            width = round(slot * scale)
            # Only measure the main action, leaving the Save dropdown out.
            origin = image.width() - width if button.isRightToLeft() else 0
            pixels = [(x, y) for x in range(width) for y in range(image.height())
                      if image.pixelColor(origin + x, y).red() < 155]
            self.assertTrue(pixels)
            xs, ys = zip(*pixels)
            return (min(xs) + max(xs) + 1) / (2 * scale), (max(ys) - min(ys) + 1) / scale

        open_center, open_height = icon_bounds(window.open_button)
        save_center, save_height = icon_bounds(window.save_button)
        self.assertAlmostEqual(open_center, slot / 2, delta=1.5)
        self.assertAlmostEqual(save_center, slot / 2, delta=1.5)
        self.assertAlmostEqual(open_height, save_height, delta=2)

    def test_edit_drop_zone_has_visible_dashes_and_gaps_on_every_edge(self):
        self.window.resize(1320, 800)
        self.window.show()
        self.app.processEvents()
        zone = self.window.drop_zone
        for active in (False, True):
            self.window._set_drop_active(active)
            # Capture the window so fractional positioning matches the screen.
            frame = self.window.grab()
            scale = frame.devicePixelRatio()
            origin = zone.mapTo(self.window, QPoint())
            image = frame.toImage().copy(round(origin.x() * scale), round(origin.y() * scale),
                                         round(zone.width() * scale), round(zone.height() * scale))
            margin = round(15 * scale)
            for edge in ('top', 'bottom', 'left', 'right'):
                with self.subTest(edge=edge, active=active):
                    horizontal = edge in ('top', 'bottom')
                    length = image.width() if horizontal else image.height()
                    depth = image.height() if horizontal else image.width()
                    strip = range(round(4 * scale))
                    if edge in ('bottom', 'right'):
                        strip = range(depth - len(strip), depth)
                    # Check a strip so subpixel alignment can shift the stroke.
                    marks = []
                    for i in range(margin, length - margin):
                        red = min(image.pixelColor(i, j).red() if horizontal else image.pixelColor(j, i).red()
                                  for j in strip)
                        marks.append(red < (155 if active else 205))
                    self.assertGreater(sum(marks), len(marks) * 0.35)
                    self.assertLess(sum(marks), len(marks) * 0.75)
                    self.assertGreater(sum(a != b for a, b in zip(marks, marks[1:])), 20)
        self.window._set_drop_active(False)

    def test_actual_menu_background_and_selected_row_are_light(self):
        menu = self.window.pages_menu
        self.window.duplicate_page_action.setEnabled(True)
        menu.popup(QPoint(20, 20))
        menu.setActiveAction(self.window.duplicate_page_action)
        self.app.processEvents()
        image = menu.grab().toImage()
        self.assertGreater(image.pixelColor(image.width() - 8, image.height() - 8).lightness(), 235)
        row = menu.actionGeometry(self.window.duplicate_page_action)
        selected = image.pixelColor(row.left() + 2, row.center().y())
        self.assertGreater(selected.lightness(), 190)
        self.assertGreater(selected.blue(), selected.green())
        menu.close()


if __name__ == '__main__':
    unittest.main()
