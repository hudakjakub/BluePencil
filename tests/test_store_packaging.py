import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

from bluepencil.app_info import STORE_DISPLAY_NAME
from scripts.build_store import manifest, pack_app


class StorePackagingTests(unittest.TestCase):
    def test_keep_word_template_without_unpacked_opc_manifest(self):
        def verify_stage(args, **kwargs):
            templates = Path(args[args.index('/d') + 1]) / '_internal/docx/templates'
            self.assertTrue((templates / 'default.docx').exists())
            self.assertFalse((templates / 'default-docx-template').exists())

        with TemporaryDirectory() as tmp, patch.dict(os.environ, {'QT_QPA_PLATFORM': 'offscreen'}):
            root = Path(tmp)
            (root / 'build').mkdir()
            source = root / 'app'
            templates = source / '_internal/docx/templates'
            (templates / 'default-docx-template').mkdir(parents=True)
            (templates / 'default.docx').touch()
            (templates / 'default-docx-template/[Content_Types].xml').touch()
            (source / 'BluePencil.exe').touch()
            with patch('scripts.build_store.ROOT', root), patch('scripts.build_store.subprocess.run', side_effect=verify_stage):
                pack_app(source, root / 'out.msix', ('Example.App', 'CN=Example', 'Example', STORE_DISPLAY_NAME), 'makeappx')

    def test_manifest_uses_partner_center_identity_and_store_version(self):
        root = ET.fromstring(manifest('Example.BluePencil', 'CN=Example', 'Example & Co', STORE_DISPLAY_NAME, '0.1.22'))
        ns = {'m': 'http://schemas.microsoft.com/appx/manifest/foundation/windows10',
              'uap': 'http://schemas.microsoft.com/appx/manifest/uap/windows10',
              'rescap': 'http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities'}
        identity = root.find('m:Identity', ns)
        self.assertEqual(identity.attrib, {
            'Name': 'Example.BluePencil', 'Publisher': 'CN=Example',
            'Version': '1.1.22.0', 'ProcessorArchitecture': 'x64',
        })
        self.assertEqual(root.findtext('m:Properties/m:PublisherDisplayName', namespaces=ns), 'Example & Co')
        self.assertEqual(root.findtext('m:Properties/m:DisplayName', namespaces=ns), 'Blue Pencil – Easy PDF Editor')
        app = root.find('m:Applications/m:Application', ns)
        self.assertEqual(app.attrib['Id'], 'BluePencil')
        self.assertEqual(app.attrib['Executable'], 'BluePencil.exe')
        self.assertEqual(app.find('uap:VisualElements', ns).attrib['DisplayName'], STORE_DISPLAY_NAME)
        association = app.find("m:Extensions/uap:Extension[@Category='windows.fileTypeAssociation']/uap:FileTypeAssociation", ns)
        self.assertIsNotNone(association)
        self.assertEqual(association.findtext('uap:SupportedFileTypes/uap:FileType', namespaces=ns), '.pdf')
        self.assertEqual(root.find('m:Capabilities/rescap:Capability', ns).attrib['Name'], 'runFullTrust')
        resources = [resource.attrib['Language'] for resource in root.findall('m:Resources/m:Resource', ns)]
        self.assertEqual(resources[0], 'en-US')
        self.assertIn('es-ES', resources)
        self.assertIn('zh-CN', resources)
        self.assertIn('ar-SA', resources)
