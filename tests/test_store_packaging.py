import unittest
from xml.etree import ElementTree as ET

from bluepencil.app_info import STORE_DISPLAY_NAME
from scripts.build_store import manifest


class StorePackagingTests(unittest.TestCase):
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
