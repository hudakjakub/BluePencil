import tempfile
import unittest
from pathlib import Path

import pymupdf

from bluepencil.pdf_document import PdfDocument


class ShapedTextTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        source = self.root / 'original.pdf'
        with pymupdf.open() as doc:
            page = doc.new_page(width=340, height=180)
            page.insert_text((50, 80), 'DATE 2026', fontsize=20)
            page.insert_text((50, 120), 'John Smith', fontsize=20)
            doc.save(source)
        self.pdf = PdfDocument(source)
        self.addCleanup(self.pdf.close)
        self.box = self.pdf.spans(0)[0]['bbox']

    def test_native_replace_search_copy_and_edit_again(self):
        for i, (word, family) in enumerate((('شهر أكتوبر', 'Arabic'), ('संशोधित', 'Devanagari'),
                                            ('हिन्दी', 'Devanagari'), ('سلام', 'Arabic'),
                                            ('विंडोज़', 'Devanagari'), ('مُحَمَّد', 'Arabic'))):
            with self.subTest(word=word):
                self.pdf.replace_text(0, self.box, word, fontsize=20, update_previous=i > 0)
                result = self.root / f'edited-{i}.pdf'
                self.pdf.save_copy(result)
                saved = PdfDocument(result)
                try:
                    page = saved.document[0]
                    self.assertIn('John Smith', page.get_text())
                    self.assertNotIn('DATE', page.get_text())
                    self.assertEqual(page.get_text().count(word), 1)
                    self.assertTrue(page.search_for(word))
                    self.assertTrue(saved.find_text(0, word))
                    self.assertTrue(any(family in s['font'] for s in page.get_texttrace()))
                    self.assertTrue(pymupdf.Rect(self.box).contains(saved.find_text(0, word)[0][0]))
                    span = next(s for s in saved.spans(0) if s['text'] == word)
                    saved.replace_text(0, span['bbox'], 'OK', fontsize=12)
                    self.assertNotIn(word, page.get_text())
                    self.assertIn('OK', page.get_text())
                    self.assertFalse(any(family in s['font'] for s in page.get_texttrace()))
                finally:
                    saved.close()

    def test_mixed_text_preserves_lines_and_numbers(self):
        content = 'شهر أكتوبر 2026\nफ़ाइल नंबर 42\nPDF & العربية'
        self.pdf.replace_text(0, (25, 5, 245, 50), content, fontsize=11, insert_only=True)
        for phrase in content.splitlines():
            self.assertTrue(self.pdf.find_text(0, phrase), self.pdf.document[0].get_text())
        self.assertTrue(self.pdf.undo())
        self.assertFalse(self.pdf.find_text(0, 'أكتوبر'))
        self.assertTrue(self.pdf.redo())
        self.assertTrue(self.pdf.find_text(0, 'أكتوبر'))

    def test_drag_selection_removes_the_entire_shaped_line_and_its_marks(self):
        for word in ('العربية 2026', 'संशोधित'):
            with self.subTest(word=word):
                box = (25, 5, 245, 50)
                self.pdf.replace_text(0, box, word, fontsize=18, insert_only=True)
                selected = [c for c in self.pdf.characters(0) if c['bbox'][1] < 50]
                self.assertEqual(''.join(c['text'] for c in selected), word)
                self.pdf.delete_characters(0, selected)
                self.assertFalse(self.pdf.find_text(0, word))
                self.assertTrue(self.pdf.render(0, clip=pymupdf.Rect(box)).is_unicolor)

    def test_unavailable_glyph_and_overflow_roll_back(self):
        for value in ('संशोधित\U0010ffff', 'مراجعة ' * 60):
            with self.assertRaises(ValueError):
                self.pdf.replace_text(0, self.box, value, fontsize=20)
            self.assertFalse(self.pdf.can_undo)
            self.assertIn('DATE 2026', self.pdf.document[0].get_text())

    def test_searchable_copy_keeps_ocr_words_in_logical_order_without_visible_ink(self):
        words = ['العربية 2026', 'संशोधित']
        self.pdf.page_versions[0].ocr = [
            {'text': word, 'size': 14, 'bbox': (25, 4 + 22 * i, 115, 24 + 22 * i)}
            for i, word in enumerate(words)]
        target = self.root / 'searchable.pdf'
        self.pdf.save_copy(target, searchable=True)
        with pymupdf.open(target) as saved:
            self.assertEqual(self.pdf.document[0].get_pixmap().samples, saved[0].get_pixmap().samples)
            for word in words:
                self.assertTrue(saved[0].search_for(word))
