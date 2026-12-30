import tempfile
import unittest
from pathlib import Path

import pymupdf

from bluepencil.pdf_tools import Job, ToolError, page_ranges, process


class PdfToolTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / 'one.pdf'
        self.output = self.root / 'output.pdf'
        with pymupdf.open() as doc:
            for name in ['Apple', 'Pear', 'Plum']:
                doc.new_page().insert_text((24, 50), name)
            doc.save(self.source)

    def contents(self, path):
        with pymupdf.open(path) as doc:
            return [p.get_text().strip() for p in doc]

    def test_merge_uses_requested_order_and_current_edits(self):
        with pymupdf.open() as doc:
            doc.new_page().insert_text((24, 50), 'First')
            edited = doc.tobytes()
        process(Job('merge', [edited, self.source], self.output))
        self.assertEqual(self.contents(self.output), ['First', 'Apple', 'Pear', 'Plum'])

    def test_split_ranges_and_individual_pages(self):
        for ranges, groups in [('1–2, 3', [['Apple', 'Pear'], ['Plum']]), ('', [['Apple'], ['Pear'], ['Plum']])]:
            folder = self.root / ('ranges' if ranges else 'pages')
            process(Job('split', [self.source], folder, ranges=ranges))
            self.assertEqual([self.contents(p) for p in sorted(folder.glob('*.pdf'))], groups)
            with self.assertRaises(FileExistsError):
                process(Job('split', [self.source], folder))

    def test_invalid_ranges_leave_no_partial_files(self):
        for bad in ['0', '2-1', '1,4', '-3', '2.5', '1,,3', '1-999999999']:
            with self.subTest(bad=bad), self.assertRaises(ToolError):
                process(Job('split', [self.source], self.output, ranges=bad))
            self.assertFalse(self.output.exists())
        self.assertEqual(list(page_ranges('3, 1-2', 3)), [(2, 2), (0, 1)])

    def test_compress_reduces_uncompressed_content_and_preserves_text(self):
        process(Job('compress', [self.source], self.output))
        self.assertLess(self.output.stat().st_size, self.source.stat().st_size)
        self.assertEqual(self.contents(self.output), self.contents(self.source))

    def test_lock_unlock_and_wrong_password(self):
        original = self.source.read_bytes()
        password = 'Čaj so škoricou'
        process(Job('lock', [self.source], self.output, password=password))
        with pymupdf.open(self.output) as doc:
            self.assertTrue(doc.needs_pass)
            self.assertFalse(doc.authenticate('incorrect'))
            self.assertTrue(doc.authenticate(password))
            self.assertIn('AES', doc.metadata['encryption'])
        unlocked = self.root / 'unlocked.pdf'
        with self.assertRaisesRegex(ToolError, 'Nesprávne'):
            process(Job('unlock', [self.output], unlocked, password='wrong'))
        self.assertFalse(unlocked.exists())
        process(Job('unlock', [self.output], unlocked, password=password))
        self.assertEqual(self.contents(unlocked), ['Apple', 'Pear', 'Plum'])
        self.assertEqual(self.source.read_bytes(), original)
        self.assertNotIn(password, repr(Job('lock', [self.source], self.output, password=password)))

    def test_restricted_pdf_requires_owner_authorization(self):
        locked = self.root / 'restricted.pdf'
        with pymupdf.open(self.source) as doc:
            doc.save(locked, encryption=pymupdf.PDF_ENCRYPT_AES_256,
                     permissions=pymupdf.PDF_PERM_PRINT, owner_pw='owner', user_pw='reader')
        with self.assertRaisesRegex(ToolError, 'vlastníka'):
            process(Job('unlock', [locked], self.output, password='reader'))
        self.assertFalse(self.output.exists())
        process(Job('unlock', [locked], self.output, password='owner'))
        self.assertEqual(self.contents(self.output), self.contents(self.source))

    def test_owner_restrictions_cannot_be_removed_by_other_tools(self):
        limited = self.root / 'restricted.pdf'
        with pymupdf.open(self.source) as doc:
            doc.save(limited, encryption=pymupdf.PDF_ENCRYPT_AES_256,
                     permissions=pymupdf.PDF_PERM_MODIFY, owner_pw='owner', user_pw='')
        for action in ('word', 'slides', 'compress', 'lock', 'split'):
            with self.subTest(action=action), self.assertRaises(ToolError):
                process(Job(action, [limited], self.output, password='new'))
            self.assertFalse(self.output.exists())

    def test_unlock_plain_pdf_fails(self):
        with self.assertRaisesRegex(ToolError, 'nie je chránený'):
            process(Job('unlock', [self.source], self.output, password='anything'))
        self.assertFalse(self.output.exists())

    def test_input_and_existing_files_are_never_overwritten(self):
        original = self.source.read_bytes()
        with self.assertRaises(FileExistsError):
            process(Job('lock', [self.source], self.source, password='a'))
        for password in ['', ' ', 'x' * 41, 'a\0b']:
            with self.assertRaises(ToolError):
                process(Job('lock', [self.source], self.output, password=password))
        self.assertEqual(self.source.read_bytes(), original)
        self.assertFalse(self.output.exists())
