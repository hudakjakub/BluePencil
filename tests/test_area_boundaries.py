import tempfile
import unittest
from pathlib import Path

import pymupdf

from bluepencil.pdf_document import PdfDocument


class AreaBoundaryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'source.pdf'
        self.copy = Path(folder.name) / 'copy.pdf'
        with pymupdf.open() as doc:
            page = doc.new_page(width=340, height=170)
            page.insert_text((50, 80), 'DATE 2026', fontsize=20)
            page.insert_text((50, 120), 'John Smith', fontsize=20)
            doc.save(self.path)
        self.pdf = PdfDocument(self.path)
        self.addCleanup(self.pdf.close)
        self.baseline = self.pdf.document.tobytes()

    @staticmethod
    def pixels(page, rect):
        return page.get_pixmap(matrix=pymupdf.Matrix(3, 3), clip=rect).samples

    def test_editing_blank_band_keeps_both_rows_after_save(self):
        band = (45, 83, 160, 91)
        original = self.pixels(self.pdf.document[0], None)
        self.assertEqual(min(self.pixels(self.pdf.document[0], band)), 255)
        for action, target in [('delete', None), ('move', (200, 83, 315, 91)),
                               ('resize', (45, 83, 175, 95))]:
            with self.subTest(action=action):
                if target is None:
                    self.pdf.cover_region(0, band)
                else:
                    self.pdf.transform_region(0, band, target, self.baseline)
                output = self.copy.with_name(f'{action}.pdf')
                self.pdf.save_copy(output)
                with pymupdf.open(output) as saved:
                    page = saved[0]
                    self.assertEqual(page.get_text(clip=pymupdf.INFINITE_RECT()).splitlines(),
                                     ['DATE 2026', 'John Smith'])
                    self.assertTrue(self.pixels(page, None) == original)
                self.assertTrue(self.pdf.undo())

    def test_moving_a_row_keeps_the_adjacent_row_out_of_the_copy(self):
        source = pymupdf.Rect(45, 83, 160, 132)
        target = source + (155, 0, 155, 0)
        top = (40, 55, 170, 82)
        original = self.pixels(self.pdf.document[0], top)
        self.pdf.transform_region(0, source, target, self.baseline)
        self.pdf.save_copy(self.copy)
        with pymupdf.open(self.copy) as saved:
            page = saved[0]
            self.assertTrue(self.pixels(page, top) == original)
            self.assertEqual(page.get_text(clip=pymupdf.INFINITE_RECT()).count('DATE 2026'), 1)
            self.assertEqual(len(page.search_for('John Smith')), 1)
            self.assertTrue(target.contains(page.search_for('John Smith')[0]))
        self.assertTrue(self.pdf.undo())
        self.assertTrue(source.contains(self.pdf.document[0].search_for('John Smith')[0]))

    def test_cut_through_glyph_is_rejected_without_damaging_text(self):
        source = (60, 53, 160, 88)
        original = self.pixels(self.pdf.document[0], None)
        for target in (None, (200, 53, 300, 88), (60, 53, 180, 90)):
            with self.subTest(target=target):
                with self.assertRaisesRegex(ValueError, 'overlaps neighboring text'):
                    self.pdf.transform_region(0, source, target, self.baseline)
                self.assertFalse(self.pdf.can_undo)
                self.assertTrue(self.pixels(self.pdf.document[0], None) == original)

    def test_fractional_selection_does_not_import_ink_from_next_to_its_edge(self):
        source = pymupdf.Rect(45.04, 83.17, 160.94, 91.61)
        target = source + (155, 0, 155, 0)
        page = self.pdf.document[0]
        page.draw_rect((25, 82, source.x0, 93), color=None, fill=(0, 0, 0))
        before = self.pixels(page, (20, 82, 45, 93))
        self.pdf.cover_region(0, source, target)
        self.pdf.save_copy(self.copy)
        with pymupdf.open(self.copy) as saved:
            page = saved[0]
            self.assertTrue(self.pixels(page, (20, 82, 45, 93)) == before)
            self.assertEqual(min(self.pixels(page, target)), 255)

    def test_blank_band_preserves_drawn_and_logical_text_in_a_shaped_run(self):
        rect = self.pdf.spans(0)[0]['bbox']
        self.pdf.replace_text(0, rect, 'شهر أكتوبر', fontsize=20)
        above = (40, 55, 170, 84)
        before = self.pixels(self.pdf.document[0], above)
        self.pdf.cover_region(0, (45, 85, 160, 91))
        self.pdf.save_copy(self.copy)
        with pymupdf.open(self.copy) as saved:
            page = saved[0]
            self.assertIn('شهر أكتوبر', page.get_text())
            self.assertTrue(self.pixels(page, above) == before)

    def test_partial_scan_pixels_remain_intact_outside_the_selection(self):
        page = self.pdf.document[0]
        scan = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 170, 85), False)
        scan.clear_with(120)
        page.insert_image(page.rect, pixmap=scan, overlay=False)
        before = self.pixels(page, None)
        self.pdf.cover_region(0, (45, 83, 160, 91))
        self.pdf.save_copy(self.copy)
        with pymupdf.open(self.copy) as saved:
            page = saved[0]
            self.assertTrue(self.pixels(page, None) == before)
            self.assertEqual(page.get_text().splitlines(), ['DATE 2026', 'John Smith'])
