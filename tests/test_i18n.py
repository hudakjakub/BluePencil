import os
from pathlib import Path
from string import Formatter
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QToolButton
import pymupdf

from bluepencil.app_info import APP_NAME
from bluepencil.i18n import EN, LANGUAGES, LANGUAGE_SETTING, catalog, configure_language, language
from bluepencil.main import Editor, apply_light_theme


class LanguageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_system_languages_and_standard_buttons(self):
        for language, open_label, save_label, print_label in [('sk', 'Otvoriť súbor (Ctrl+O)', 'Uložiť', 'Tlačiť (Ctrl+P)'),
                                                               ('en', 'Open file (Ctrl+O)', 'Save', 'Print (Ctrl+P)'),
                                                               ('de', 'Datei öffnen (Ctrl+O)', 'Speichern', 'Drucken (Ctrl+P)'),
                                                               ('hi', 'फ़ाइल खोलें (Ctrl+O)', 'सहेजें', 'प्रिंट करें (Ctrl+P)'),
                                                               ('id', 'Buka berkas (Ctrl+O)', 'Simpan', 'Cetak (Ctrl+P)')]:
            with self.subTest(language=language), patch('bluepencil.i18n.language', return_value=language):
                configure_language(self.app)
                window = Editor()
                box = QMessageBox()
                box.setStandardButtons(QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Cancel)
                self.assertEqual(window.windowTitle(), APP_NAME)
                self.assertIn(APP_NAME, window.findChild(QToolButton, 'brand').accessibleName())
                self.assertEqual(window.open_button.toolTip(), open_label)
                self.assertEqual(window.print_button.toolTip(), print_label)
                self.assertEqual(box.button(QMessageBox.StandardButton.Save).text().replace('&', ''), save_label)
                window.close()
        configure_language(self.app)

    def test_first_system_ui_language_and_fallback(self):
        with patch('bluepencil.i18n.QLocale') as locale:
            for languages, expected in [(['sk-SK', 'en-US'], 'sk'), (['en-US', 'sk-SK'], 'en'),
                                        (['de-DE'], 'de'), (['zh-Hans-CN'], 'zh'), (['pt_BR'], 'pt'),
                                        (['sw-KE', 'fr-FR'], 'fr'), (['sw-KE'], 'en'), ([], 'en')]:
                locale.system.return_value.uiLanguages.return_value = languages
                self.assertEqual(language(), expected)

    def test_welcome_text_fits_each_language(self):
        apply_light_theme(self.app)
        self.addCleanup(configure_language, self.app)
        for code in sorted(LANGUAGES):
            with self.subTest(language=code), patch('bluepencil.i18n.language', return_value=code):
                configure_language(self.app)
                window = Editor()
                try:
                    window.show()
                    for width, height in ((950, 640), (1320, 780)):
                        window.resize(width, height)
                        self.app.processEvents()
                        self.assertEqual(window.size().width(), width)
                        self.assertEqual(window.size().height(), height)
                        for key in ('headline', 'subtitle'):
                            label = window.findChild(QLabel, key)
                            self.assertGreaterEqual(label.height(), label.heightForWidth(label.width()), key)
                finally:
                    window.close()
                    window.deleteLater()

    def test_translation_placeholders_match(self):
        formatter = Formatter()
        eu_languages = {'bg', 'cs', 'da', 'de', 'el', 'en', 'es', 'et', 'fi', 'fr', 'ga', 'hr',
                        'hu', 'it', 'lt', 'lv', 'mt', 'nl', 'pl', 'pt', 'ro', 'sk', 'sl', 'sv'}
        self.assertTrue(eu_languages <= LANGUAGES)
        for source, translation in EN.items():
            with self.subTest(source=source):
                self.assertEqual({name for _, name, _, _ in formatter.parse(source) if name},
                                 {name for _, name, _, _ in formatter.parse(translation) if name})
        for code in LANGUAGES - {'sk', 'en'}:
            translations = catalog(code)
            self.assertEqual(set(translations), set(EN.values()), code)
            for source, translation in translations.items():
                with self.subTest(language=code, source=source):
                    self.assertTrue(translation.strip())
                    self.assertEqual(sorted(name for _, name, _, _ in formatter.parse(source) if name),
                                     sorted(name for _, name, _, _ in formatter.parse(translation) if name))

    def test_document_status_and_errors_in_both_languages(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'test.pdf'
            with pymupdf.open() as pdf:
                pdf.new_page().insert_text((50, 80), 'Original text')
                pdf.save(path)
            for code, page_label, message, ocr in [('sk', 'Strana 1 z 1', 'Dokument nemá žiadnu stranu.', 'Automatické rozpoznanie'),
                                                    ('en', 'Page 1 of 1', 'The document has no pages.', 'Automatic text recognition')]:
                with self.subTest(language=code), patch('bluepencil.i18n.language', return_value=code):
                    window = Editor()
                    with patch.object(window, '_auto_ocr'):
                        window.show()
                        window.open_file(path=path)
                        self.assertEqual(window.page_label.accessibleName(), page_label)
                        with patch.object(QMessageBox, 'warning') as warning:
                            window._error(ValueError('The document has no pages.'))
                            self.assertEqual(warning.call_args.args[2], message)
                        window._ocr_failed('details')
                        self.assertIn(ocr, window.statusBar().currentMessage())
                        window.pdf.close()
                        window.pdf = None
                        window.close()

    def test_signed_document_confirmation_in_both_languages(self):
        for code, title, disclaimer in [('sk', 'Digitálne podpísané PDF', 'neoveruje jeho platnosť'),
                                         ('en', 'Digitally signed PDF', 'does not verify its validity')]:
            with self.subTest(language=code), patch('bluepencil.i18n.language', return_value=code):
                window = Editor()
                with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.No) as question:
                    self.assertFalse(window._confirm_signed_pdf())
                    self.assertEqual(question.call_args.args[1], title)
                    self.assertIn(disclaimer, question.call_args.args[2])
                    self.assertEqual(question.call_args.args[-1], QMessageBox.StandardButton.No)
                window.close()


class LanguageMenuTests(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.addCleanup(configure_language, self.app)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'source.pdf'
        self.settings = QSettings(str(self.path.with_suffix('.ini')), QSettings.Format.IniFormat)
        for target, value in [('bluepencil.main.QSettings', self.settings), ('bluepencil.i18n.system_language', 'en')]:
            control = patch(target, return_value=value)
            control.start()
            self.addCleanup(control.stop)

    def editor(self):
        window = Editor()
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        return window

    def test_both_menus_remember_language_and_restore_system_default(self):
        self.settings.setValue(LANGUAGE_SETTING, 'unknown')
        w = self.editor()
        self.assertIn(w.language_menu.menuAction(), w.home_menu.actions())
        self.assertIn(w.language_menu.menuAction(), w.app_menu.actions())
        self.assertEqual(set(w.language_actions), LANGUAGES | {''})
        self.assertTrue(w.language_actions[''].isChecked())
        self.assertEqual(w.language_menu.title(), 'Language')
        w.language_actions['sk'].trigger()
        self.assertEqual(w.language_menu.title(), 'Jazyk')
        self.assertEqual(w.language_actions[''].text(), 'Použiť jazyk systému')
        self.assertEqual(w.recent.title.text(), 'Naposledy upravené')
        self.assertEqual(self.settings.value(LANGUAGE_SETTING), 'sk')
        w.close()
        reopened = self.editor()
        self.assertEqual(reopened.open_button.toolTip(), 'Otvoriť súbor (Ctrl+O)')
        self.assertTrue(reopened.language_actions['sk'].isChecked())
        reopened.language_actions[''].trigger()
        self.assertFalse(self.settings.contains(LANGUAGE_SETTING))
        self.assertEqual(reopened.open_button.toolTip(), 'Open file (Ctrl+O)')
        self.assertEqual([code for code, action in reopened.language_actions.items() if action.isChecked()], [''])

    def test_switch_preserves_pending_text_page_and_undo(self):
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((50, 80), 'Original')
            pdf.save(self.path)
        self.settings.setValue(LANGUAGE_SETTING, 'ar')
        w = self.editor()
        self.assertTrue(w.isRightToLeft())
        with patch.object(w, '_auto_ocr'):
            w.show()
            w.open_file(path=self.path)
            pdf = w.pdf
            try:
                w.duplicate_page()
                w.select_text(pdf.spans(w.page_index)[0])
                w.text.setPlainText('Draft')
                w.auto_apply_timer.stop()
                w.view.zoom(1.25)
                zoom = w.view.transform().m11()
                selection = w.selection
                w.language_actions['sk'].trigger()
                self.assertFalse(w.isRightToLeft())
                self.assertEqual(w.page_label.accessibleName(), 'Strana 2 z 2')
                self.assertEqual(w.text_label.text(), 'Náhradný text')
                self.assertEqual(w.text.toPlainText(), 'Draft')
                self.assertTrue(w.pending)
                self.assertIs(w.selection, selection)
                self.assertIs(w.pdf, pdf)
                self.assertTrue(pdf.can_undo)
                self.assertEqual(w.view.transform().m11(), zoom)
            finally:
                w.auto_apply_timer.stop()
                pdf.close()
                w.pdf = None
                w.pending = False

    def test_switch_preserves_selected_file_and_manual_compression_limit(self):
        w = self.editor()
        self.path.write_bytes(b' ' * 600_000)
        w.recent.set_draft(self.path)
        w.recent.list.setCurrentRow(0)
        w.home_tools.buttons['compress'].click()
        form = w.home_tools.form
        form.set_files([self.path])
        target = form.compression.target
        target.setCurrentIndex(target.findData('custom'))
        target.activated.emit(target.currentIndex())
        self.assertEqual(form.compression.units.currentText(), 'KB')
        form.compression.custom.setValue(350)
        self.assertEqual(form.job().max_bytes, 350_000)
        w.language_actions['sk'].trigger()
        self.assertEqual(w.recent.list.currentRow(), 0)
        self.assertEqual(form.sources(), [self.path])
        self.assertEqual(form.job().max_bytes, 350_000)
        self.assertEqual(form.compression.label.text(), 'Cieľová veľkosť')
        self.assertEqual(form.submit.text(), 'Zmenšiť PDF')


if __name__ == '__main__':
    unittest.main()
