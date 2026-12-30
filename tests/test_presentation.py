import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from pptx import Presentation
import pymupdf

from bluepencil import presentation


class PresentationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name) / "Žltý kôň & '1' $test.pptx"
        self.target = self.source.with_suffix('.pdf')
        deck = Presentation()
        for title in ('Blue Pencil', 'Second slide'):
            slide = deck.slides.add_slide(deck.slide_layouts[0])
            slide.shapes.title.text = title
        deck.save(self.source)

    def test_only_the_private_copy_is_sent_to_the_converter(self):
        original = self.source.read_bytes()

        def render(source, output):
            self.assertNotEqual(source, self.source)
            self.assertEqual(source.read_bytes(), original)
            self.assertFalse(output.exists())
            output.write_bytes(b'PDF output')
            return True

        with patch.object(presentation, '_powerpoint', side_effect=render) as convert:
            presentation.presentation_to_pdf(self.source, self.target)
            self.assertFalse(convert.call_args.args[0].exists())
            self.assertEqual(self.target.read_bytes(), b'PDF output')
            self.assertEqual(self.source.read_bytes(), original)
            with self.assertRaises(FileExistsError):
                presentation.presentation_to_pdf(self.source, self.target)
            convert.assert_called_once()

    def test_external_media_and_active_content_never_reach_office(self):
        with patch.object(presentation, '_powerpoint') as convert:
            for name, data in (
                ('ppt/vbaProject.bin', b'macro'),
                ('ppt/activeX/activeX1.bin', b'control'),
                ('ppt/slides/_rels/test.xml.rels',
                 b'<Relationships><Relationship TargetMode="External" Type="image" '
                 b'Target="https://example.invalid/picture.png"/></Relationships>'),
                ('ppt/slides/_rels/test.xml.rels',
                 b'<Relationships><Relationship Target="%5c%5cserver%5cimage.jpg"/></Relationships>'),
            ):
                with self.subTest(name=name):
                    source = self.source.with_name('invalid.pptx')
                    source.write_bytes(self.source.read_bytes())
                    with ZipFile(source, 'a') as archive:
                        archive.writestr(name, data)
                    with self.assertRaises(ValueError):
                        presentation.presentation_to_pdf(source, self.target)
            convert.assert_not_called()
            self.assertFalse(self.target.exists())

    def test_missing_provider_and_timeout_leave_no_output(self):
        with patch.object(presentation, '_powerpoint', return_value=False), patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(presentation.PresentationUnavailable):
                presentation.presentation_to_pdf(self.source, self.target)
        with patch.object(presentation, '_powerpoint', side_effect=subprocess.TimeoutExpired('renderer', 120)):
            with self.assertRaises(subprocess.TimeoutExpired):
                presentation.presentation_to_pdf(self.source, self.target)
        self.assertFalse(self.target.exists())

    def test_isolated_libreoffice_fallback(self):
        program = self.source.parent / 'LibreOffice/program/soffice.com'
        program.parent.mkdir(parents=True)
        program.touch()

        def render(args):
            self.assertEqual(args[0], program)
            self.assertIn('--headless', args)
            source = args[-1]
            profile = source.parent / 'profile'
            self.assertIn(f'-env:UserInstallation={profile.as_uri()}', args)
            config = (profile / 'user/registrymodifications.xcu').read_text(encoding='utf-8')
            self.assertIn('DisableMacrosExecution', config)
            self.assertIn('<value>true</value>', config)
            source.with_suffix('.pdf').write_bytes(b'PDF output')
            return 0

        with (patch.dict(os.environ, {'ProgramW6432': str(self.source.parent)}),
              patch.object(presentation, '_powerpoint', return_value=False),
              patch.object(presentation, '_run', side_effect=render)):
            presentation.presentation_to_pdf(self.source, self.target)
        self.assertEqual(self.target.read_bytes(), b'PDF output')

    @unittest.skipUnless(os.environ.get('BLUE_PENCIL_TEST_OFFICE') == '1', 'Requires a local desktop renderer')
    def test_installed_renderer(self):
        presentation.presentation_to_pdf(self.source, self.target)
        with pymupdf.open(self.target) as pdf:
            self.assertEqual([p.get_text().strip() for p in pdf], ['Blue Pencil', 'Second slide'])
