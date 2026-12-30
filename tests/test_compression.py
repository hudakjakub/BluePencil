import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

from bluepencil.pdf_tools import Job, ToolError, process


class CompressionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / 'report.pdf'
        self.output = self.root / 'small.pdf'

    def make_pdf(self, image=False):
        with pymupdf.open() as doc:
            page = doc.new_page(width=240, height=300)
            page.insert_text((30, 30), 'Annual report')
            page.draw_rect((25, 15, 155, 35))
            if image:
                # Deterministic RGB pixels with little redundancy.
                data = b'P6\n480 480\n255\n' + random.Random(42).randbytes(480 * 480 * 3)
                page.insert_image((40, 60, 184, 204), stream=data)
            page.insert_link({'kind': pymupdf.LINK_GOTO, 'from': pymupdf.Rect(20, 15, 120, 40), 'page': 0})
            doc.save(self.source)
        return self.source.read_bytes()

    def test_lossless_first_even_if_the_source_equals_the_limit(self):
        original = self.make_pdf(image=True)
        with patch.object(pymupdf.Document, 'rewrite_images', side_effect=AssertionError):
            process(Job('compress', [self.source], self.output, max_bytes=len(original)))
        self.assertLess(self.output.stat().st_size, len(original))
        with pymupdf.open(self.source) as before, pymupdf.open(self.output) as after:
            self.assertEqual(before[0].get_pixmap().samples, after[0].get_pixmap().samples)

    def test_targeted_compression_stops_when_small_enough_without_flattening(self):
        original = self.make_pdf(image=True)
        attempts = []
        rewrite = pymupdf.Document.rewrite_images

        def track(doc, **options):
            attempts.append((options['dpi_target'], options['quality'], doc[0].get_images()[0][8]))
            return rewrite(doc, **options)

        with patch.object(pymupdf.Document, 'rewrite_images', track):
            process(Job('compress', [original], self.output, max_bytes=70_000))
        self.assertLess(self.output.stat().st_size, 70_000)
        self.assertGreater(len(attempts), 1)
        self.assertLess(len(attempts), 6)
        self.assertEqual(attempts, sorted(attempts, reverse=True))
        self.assertTrue(all(codec != 'DCTDecode' for _, _, codec in attempts))
        with pymupdf.open(self.output) as doc:
            page = doc[0]
            self.assertEqual(page.get_text().strip(), 'Annual report')
            self.assertTrue(page.get_drawings())
            self.assertEqual(page.get_links()[0]['page'], 0)
            self.assertEqual(page.get_images()[0][8], 'DCTDecode')
        self.assertEqual(self.source.read_bytes(), original)

    def test_already_small_uses_on_disk_size_for_editor_snapshot(self):
        data = self.make_pdf()
        for source, size in ((self.source, None), (data, len(data) - 100)):
            with self.subTest(source=type(source)), self.assertRaisesRegex(ToolError, 'PDF je už menšie'):
                process(Job('compress', [source], self.output, max_bytes=(size or len(data)) + 1, original_size=size))
        self.assertEqual(list(self.root.iterdir()), [self.source])

    def test_text_only_document_is_never_converted_to_an_image(self):
        self.make_pdf()
        with patch.object(pymupdf.Document, 'rewrite_images', side_effect=AssertionError):
            with self.assertRaisesRegex(ToolError, 'Tento limit sa nepodarilo dosiahnuť'):
                process(Job('compress', [self.source], self.output, max_bytes=200))
        self.assertEqual(list(self.root.iterdir()), [self.source])

    def test_legacy_downsample_still_works_without_a_target(self):
        data = self.make_pdf(image=True)
        process(Job('compress', [self.source], self.output, downsample=True))
        self.assertLess(self.output.stat().st_size, len(data))
        with pymupdf.open(self.output) as doc:
            self.assertEqual(doc[0].get_images()[0][8], 'DCTDecode')

    def test_equal_output_is_too_large_and_impossible_limits_leave_nothing_behind(self):
        data = self.make_pdf(image=True)
        process(Job('compress', [data], self.output, max_bytes=70_000))
        limit = self.output.stat().st_size
        second = self.root / 'second.pdf'
        process(Job('compress', [data], second, max_bytes=limit))
        self.assertLess(second.stat().st_size, limit)
        for limit in (0, 1):
            with self.subTest(limit=limit), self.assertRaisesRegex(ToolError, 'Tento limit sa nepodarilo dosiahnuť'):
                process(Job('compress', [self.source], self.root / 'impossible.pdf', max_bytes=limit))
        self.assertEqual(self.source.read_bytes(), data)
        self.assertEqual(set(self.root.iterdir()), {self.source, self.output, second})
