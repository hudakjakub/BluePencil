import os
from pathlib import Path
from string import Formatter
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QToolButton
import pymupdf

from bluepencil.app_info import APP_NAME
from bluepencil.i18n import EN, LANGUAGES, catalog, configure_language, language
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


if __name__ == '__main__':
    unittest.main()
