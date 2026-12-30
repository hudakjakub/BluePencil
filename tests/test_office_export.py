import tempfile
import unittest
from pathlib import Path

import docx
import pptx
import pymupdf

from bluepencil.office_export import export_slides, export_word


class OfficeExportTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.word = Path(folder.name) / 'Príklad.docx'
        self.slides = Path(folder.name) / 'Príklad.pptx'
        self.source = pymupdf.open()
        self.addCleanup(self.source.close)

    def test_editable_runs_images_page_breaks_and_hidden_text(self):
        page = self.source.new_page(width=600, height=800)
        page.insert_text((50, 70), 'Invoice', fontsize=18, fontname='hebi', color=(0, 0, 1))
        page.insert_text((50, 100), 'Old hidden OCR', render_mode=3)
        image = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 120, 60), False)
        image.clear_with(120)
        page.insert_image((50, 140, 170, 200), pixmap=image)
        page = self.source.new_page(width=600, height=800)
        page.insert_htmlbox((50, 40, 550, 80), 'Máj 2026 · Příliš žluťoučký kůň')
        page.insert_htmlbox((50, 90, 550, 130), 'شهر أكتوبر')
        page.insert_htmlbox((50, 150, 550, 190), '中文')
        export_word(self.source, self.word)
        result = docx.Document(self.word)
        paragraphs = [p for p in result.paragraphs if p.text]
        self.assertEqual([p.text for p in paragraphs],
                         ['Invoice', 'Máj 2026 · Příliš žluťoučký kůň', 'شهر أكتوبر', '中文'])
        title = paragraphs[0].runs[0]
        self.assertTrue(title.bold)
        self.assertTrue(title.italic)
        self.assertEqual(title.font.size.pt, 18)
        self.assertEqual(str(title.font.color.rgb), '0000FF')
        self.assertTrue(paragraphs[1].paragraph_format.page_break_before)
        self.assertTrue(paragraphs[2].runs[0].font.rtl)
        self.assertEqual(len(result.inline_shapes), 1)
        logo = result.inline_shapes[0]
        self.assertAlmostEqual(logo.width / logo.height, 2)

    def test_word_retains_scans_and_vector_pages_without_exposing_hidden_ocr(self):
        page = self.source.new_page(width=300, height=600)
        image = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 300, 600), False)
        image.clear_with(150)
        page.insert_image(page.rect, pixmap=image)
        page.insert_text((25, 50), 'Invisible OCR', render_mode=3)
        self.source.new_page().draw_rect((10, 10, 100, 100), fill=(1, 0, 0))
        export_word(self.source, self.word)
        result = docx.Document(self.word)
        self.assertEqual(len(result.inline_shapes), 2)
        self.assertFalse(any(p.text for p in result.paragraphs))
        self.assertEqual(sum(bool(p.paragraph_format.page_break_before) for p in result.paragraphs), 1)
        scan = result.inline_shapes[0]
        self.assertAlmostEqual(scan.width / scan.height, 0.5, places=4)

    def test_word_keeps_multi_line_paragraphs_and_readable_light_text(self):
        page = self.source.new_page(width=400, height=600)
        page.draw_rect((25, 30, 250, 130), fill=(0, 0, 0))
        page.insert_text((50, 70), 'First line\nSecond line', color=(1, 1, 1))
        export_word(self.source, self.word)
        doc = docx.Document(self.word)
        self.assertEqual(len(doc.paragraphs), 1)
        self.assertEqual(doc.paragraphs[0].text, 'First line\nSecond line')
        self.assertIsNone(doc.paragraphs[0].runs[0].font.color.rgb)
        self.assertFalse(doc.core_properties.comments)
        self.assertFalse(doc.core_properties.author)

    def test_word_does_not_uncover_text_behind_an_opaque_rectangle(self):
        page = self.source.new_page(width=400, height=600)
        page.insert_text((50, 70), 'Covered text')
        page.draw_rect((25, 30, 250, 130), fill=(0, 0, 0))
        self.source.new_page().insert_text((50, 70), 'Editable text')
        export_word(self.source, self.word)
        doc = docx.Document(self.word)
        self.assertEqual(len(doc.inline_shapes), 1)
        self.assertEqual([p.text for p in doc.paragraphs if p.text], ['Editable text'])

    def test_slides_fit_rotated_and_cropped_pages_without_stretching(self):
        page = self.source.new_page(width=600, height=800)
        page.draw_rect(page.rect, fill=(0, 0, 1))
        page.set_cropbox(pymupdf.Rect(20, 50, 570, 750))
        page.set_rotation(90)
        self.source.new_page(width=300, height=600).draw_rect((0, 0, 300, 600), fill=(1, 0, 0))
        export_slides(self.source, self.slides)
        deck = pptx.Presentation(self.slides)
        self.assertFalse(deck.core_properties.last_modified_by)
        self.assertEqual(len(deck.slides), 2)
        self.assertAlmostEqual(deck.slide_width / deck.slide_height, 700 / 550)
        for slide, page, expected in zip(deck.slides, self.source, [(0, 0, 255), (255, 0, 0)]):
            self.assertEqual(len(slide.shapes), 1)
            shape = slide.shapes[0]
            self.assertAlmostEqual(shape.width / shape.height, page.rect.width / page.rect.height)
            self.assertAlmostEqual(2 * shape.left + shape.width, deck.slide_width, delta=1)
            self.assertAlmostEqual(2 * shape.top + shape.height, deck.slide_height, delta=1)
            self.assertTrue(shape.width == deck.slide_width or shape.height == deck.slide_height)
            image = pymupdf.Pixmap(shape.image.blob)
            self.assertEqual(image.pixel(image.width // 2, image.height // 2), expected)
            self.assertGreaterEqual(image.height, page.rect.height * 2)

    def test_empty_document_does_not_create_an_office_file(self):
        for export, path in [(export_word, self.word), (export_slides, self.slides)]:
            with self.subTest(export=export.__name__):
                with self.assertRaisesRegex(ValueError, 'no pages'):
                    export(self.source, path)
                self.assertFalse(path.exists())
