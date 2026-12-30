import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf
from PIL import Image

from bluepencil.pdf_tools import Job, ToolError, process


class ImageConversionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.output = self.root / 'out.pdf'
        self.folder = self.root / 'images'

    def picture(self, name, orientation=1):
        path = self.root / name
        png = path.suffix.lower() == '.png'
        with Image.new('RGBA' if png else 'RGB', (120, 60), (255, 0, 0)) as image:
            image.paste((0, 0, 255, 0) if png else (0, 0, 255), (60, 0, 120, 60))
            exif = Image.Exif()
            exif[274] = orientation
            image.save(path, dpi=(96, 96), exif=exif)
        return path

    def test_roundtrip_preserves_order_jpeg_stream_orientation_and_png_alpha(self):
        jpg = self.picture('photo.JPEG', orientation=6)
        png = self.picture('príloha.png')
        original = jpg.read_bytes()
        process(Job('images', [png, jpg, png], self.output))
        with pymupdf.open(self.output) as doc:
            self.assertEqual(doc.page_count, 3)
            self.assertEqual([p.rect.width / p.rect.height for p in doc], [2, 0.5, 2])
            self.assertEqual(doc.extract_image(doc[1].get_images()[0][0])['image'], original)
            self.assertEqual(doc[0].get_pixmap(alpha=True).pixel(70, 20)[3], 0)
        self.assertEqual(jpg.read_bytes(), original)
        for action in ('jpg', 'png'):
            folder = self.root / action
            process(Job(action, [self.output], folder, dpi=96))
            self.assertEqual(sorted(p.name for p in folder.iterdir()), [f'{n}.{action}' for n in (1, 2, 3)])
            for n in (1, 2, 3):
                with Image.open(folder / f'{n}.{action}') as image:
                    self.assertEqual(image.format, 'JPEG' if action == 'jpg' else 'PNG')
                    self.assertEqual(image.size, (60, 120) if n == 2 else (120, 60))
                    self.assertGreater(image.getpixel((10, 10))[0], 240)
                    if n == 2:
                        self.assertGreater(image.getpixel((10, 90))[2], 240)
                        self.assertLess(image.getpixel((10, 90))[0], 15)
                    else:
                        self.assertGreater(min(image.getpixel((90, 10))), 240)

    def test_rotated_png_and_mirrored_jpeg(self):
        sources = [self.picture('a.png', orientation=8), self.picture('b.jpg', orientation=2)]
        process(Job('images', sources, self.output))
        with pymupdf.open(self.output) as doc:
            self.assertGreater(doc[0].rect.height, doc[0].rect.width)
            self.assertEqual(doc[0].get_pixmap(alpha=True).pixel(10, 10)[3], 0)
            self.assertGreater(doc[1].get_pixmap().pixel(10, 10)[2], 240)

    def test_tiny_image_and_non_square_dpi_preserve_pixel_aspect(self):
        source = self.root / 'small.png'
        with Image.new('RGB', (1, 20), 'blue') as image:
            image.save(source, dpi=(300, 150))
        process(Job('images', [source], self.output))
        with pymupdf.open(self.output) as doc:
            self.assertAlmostEqual(doc[0].rect.height / doc[0].rect.width, 20)
            self.assertEqual(doc[0].get_pixmap().pixel(0, 0), (0, 0, 255))

    def test_exports_current_snapshot_with_rotation_padding_and_dpi(self):
        with pymupdf.open() as doc:
            for _ in range(10):
                doc.new_page(width=72, height=144)
            doc[0].set_rotation(90)
            doc[9].draw_rect((0, 0, 72, 144), fill=(0, 1, 0))
            snapshot = doc.tobytes()
        for job in (Job('png', [snapshot], self.folder), Job('jpg', [snapshot], self.root / 'jpg', dpi=300)):
            process(job)
            dpi = 150 if job.action == 'png' else 300
            with Image.open(job.target / f'01.{job.action}') as image:
                self.assertEqual(image.size, (dpi * 2, dpi))
                self.assertAlmostEqual(image.info['dpi'][0], dpi, delta=0.1)
            with Image.open(job.target / f'10.{job.action}') as image:
                self.assertGreater(image.getpixel((10, 10))[1], 240)
                self.assertLess(image.getpixel((10, 10))[0], 15)

    def test_large_page_output_is_bounded_and_proportional(self):
        with pymupdf.open() as doc:
            doc.new_page(width=14400, height=144)
            process(Job('png', [doc.tobytes()], self.folder, dpi=300))
        with Image.open(self.folder / '1.png') as image:
            self.assertLessEqual(image.width, 10000)
            self.assertEqual(image.width, 100 * image.height)

    def test_rejects_mismatched_truncated_and_non_image_inputs_atomically(self):
        jpg = self.picture('valid.jpg')
        png = self.picture('valid.png')
        for name, data in [('jpeg.png', jpg.read_bytes()), ('png.jpg', png.read_bytes()),
                           ('invalid.png', b'not png'), ('cut.jpg', jpg.read_bytes()[:-10]),
                           ('other.gif', jpg.read_bytes())]:
            bad = self.root / name
            bad.write_bytes(data)
            with self.subTest(name=name), self.assertRaises(ToolError):
                process(Job('images', [jpg, bad], self.output))
            self.assertFalse(self.output.exists())
        for sources in ([], [jpg.read_bytes()]):
            with self.assertRaises(ToolError):
                process(Job('images', sources, self.output))
        fake_pdf = self.root / 'bad.pdf'
        fake_pdf.write_bytes(jpg.read_bytes())
        for sources in ([jpg.read_bytes()], [], [fake_pdf], [b'broken'], [self.root / 'missing.pdf']):
            with self.assertRaises(ToolError):
                process(Job('png', sources, self.folder))
            self.assertFalse(self.folder.exists())

    def test_invalid_dpi_restricted_pdf_and_no_clobber(self):
        png = self.picture('a.png')
        process(Job('images', [png], self.output))
        original = self.output.read_bytes()
        with self.assertRaises(FileExistsError):
            process(Job('images', [png], self.output))
        self.assertEqual(self.output.read_bytes(), original)
        with self.assertRaises(ToolError):
            process(Job('jpg', [self.output], self.folder, dpi=9999))
        restricted = self.root / 'restricted.pdf'
        with pymupdf.open(self.output) as doc:
            doc.save(restricted, encryption=pymupdf.PDF_ENCRYPT_AES_256,
                     permissions=pymupdf.PDF_PERM_PRINT, owner_pw='owner', user_pw='')
        with self.assertRaises(ToolError):
            process(Job('jpg', [restricted], self.folder))
        self.assertFalse(self.folder.exists())
        self.folder.mkdir()
        with self.assertRaises(FileExistsError):
            process(Job('jpg', [self.output], self.folder))
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_second_image_write_failure_publishes_nothing(self):
        jpg = self.picture('a.jpg')
        process(Job('images', [jpg, jpg], self.output))
        save = pymupdf.Pixmap.save

        def fail_second(pixmap, path, *args, **kwargs):
            if path.name == '2.png':
                raise OSError('disk full')
            save(pixmap, path, *args, **kwargs)

        with patch.object(pymupdf.Pixmap, 'save', fail_second), self.assertRaises(OSError):
            process(Job('png', [self.output], self.folder))
        self.assertFalse(self.folder.exists())
        self.assertFalse(list(self.root.glob('.blue-pencil-*')))
