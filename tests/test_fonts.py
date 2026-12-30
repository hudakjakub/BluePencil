from io import BytesIO
import os
import struct
import unittest
from pathlib import Path
from unittest.mock import patch

from bluepencil.fonts import _read_face, available_families, resolve_font


class FontTests(unittest.TestCase):
    def test_lists_installed_text_families_once(self):
        names = available_families()
        self.assertEqual(names, tuple(sorted(set(names), key=str.casefold)))
        self.assertTrue({'Segoe UI', 'Arial', 'Times New Roman', 'Courier New'} <= set(names))
        self.assertFalse({'Segoe UI Symbol', 'Segoe UI Emoji', 'Wingdings', 'Symbol', 'Arial Bold'} & set(names))
        for family in names:
            face = resolve_font(family)
            self.assertEqual(face.family, family)
            self.assertEqual(face.path.parent, Path(os.environ['WINDIR']) / 'Fonts')
            self.assertEqual(face.path.suffix.lower(), '.ttf')
            self.assertTrue(face.path.is_file())
            self.assertFalse(face.bold or face.italic)

    def test_pdf_names_and_styles(self):
        for source, expected, bold, italic in (
                ('ABCDEF+ArialMT', 'Arial', False, False),
                ('ABCDEF+TimesNewRomanPS-BoldItalicMT', 'Times New Roman', True, True),
                ('CourierNewPS-ItalicMT', 'Courier New', False, True),
                ('Helvetica-BoldOblique', 'Arial', True, True),
                ('Times-Roman', 'Times New Roman', False, False),
                ('Courier-Oblique', 'Courier New', False, True),
                ('SegoeUI-Semibold', 'Segoe UI', True, False),
                ('SegoeUI-Bold', 'Segoe UI', True, False)):
            with self.subTest(source=source):
                face = resolve_font(None, source)
                self.assertEqual((face.family, face.bold, face.italic), (expected, bold, italic))

    def test_user_change_preserves_style_and_distinct_resources(self):
        resources = set()
        for family in ('Arial', 'Times New Roman'):
            for flags in (0, 2, 16, 18):
                face = resolve_font(family, 'SegoeUI', flags)
                self.assertEqual(face.family, family)
                self.assertEqual((face.bold, face.italic), (bool(flags & 16), bool(flags & 2)))
                self.assertRegex(face.resource, r'^[A-Za-z][A-Za-z0-9]+$')
                self.assertEqual(face.resource, resolve_font(family, flags=flags).resource)
                resources.add(face.resource)
        self.assertEqual(len(resources), 8)

    def test_fallback_uses_class_and_never_opens_a_supplied_filename(self):
        available_families()
        with patch.object(Path, 'open', side_effect=AssertionError):
            self.assertEqual(resolve_font(None).family, 'Segoe UI')
            self.assertEqual(resolve_font(None, 'Unknown', 4).family, 'Times New Roman')
            self.assertEqual(resolve_font(None, 'Unknown', 12).family, 'Courier New')
            self.assertEqual(resolve_font('../external.ttf', 'Helvetica').family, 'Arial')
            self.assertEqual(resolve_font(None, r'C:\other\Arial.ttf').family, 'Segoe UI')

    def test_skip_restricted_fonts(self):
        path = resolve_font('Arial').path
        data = bytearray(path.read_bytes())
        count, = struct.unpack_from('>H', data, 4)
        tables = {name: offset for name, offset in struct.iter_unpack('>4s4xI4x', data[12:12 + 16 * count])}
        for rights in (2, 4, 0x0200):
            struct.pack_into('>H', data, tables[b'OS/2'] + 8, rights)
            with patch.object(Path, 'open', return_value=BytesIO(data)):
                self.assertIsNone(_read_face(path))
