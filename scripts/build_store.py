"""Build an unsigned MSIX ready for Microsoft Store submission."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from xml.sax.saxutils import escape, quoteattr

from scripts.build_windows import ROOT, VERSION, validate_version
from bluepencil.app_info import STORE_DISPLAY_NAME
from bluepencil.i18n import LANGUAGES


def manifest(name, publisher, publisher_display_name, display_name, version):
    major, minor, patch, _ = validate_version(version)
    if major == 65535:
        raise ValueError('Store major version must be less than 65535')
    # Store package major versions must be positive; keep updates monotonic for 0.x releases.
    package_version = f'{major + 1}.{minor}.{patch}.0'
    locale_tags = {'en': 'en-US', 'sk': 'sk-SK', 'ar': 'ar-SA', 'bg': 'bg-BG',
                   'cs': 'cs-CZ', 'da': 'da-DK', 'de': 'de-DE', 'el': 'el-GR',
                   'es': 'es-ES', 'et': 'et-EE', 'fi': 'fi-FI', 'fr': 'fr-FR',
                   'ga': 'ga-IE', 'hi': 'hi-IN', 'hr': 'hr-HR', 'hu': 'hu-HU',
                   'id': 'id-ID', 'it': 'it-IT', 'ja': 'ja-JP', 'ko': 'ko-KR',
                   'lt': 'lt-LT', 'lv': 'lv-LV', 'mt': 'mt-MT', 'nl': 'nl-NL',
                   'pl': 'pl-PL', 'pt': 'pt-BR', 'ro': 'ro-RO', 'ru': 'ru-RU',
                   'sl': 'sl-SI', 'sv': 'sv-SE', 'tr': 'tr-TR', 'zh': 'zh-CN'}
    resources = '\n'.join(f'    <Resource Language="{locale_tags[code]}"/>'
                          for code in ['en', *sorted(LANGUAGES - {'en'})])
    return f'''<?xml version="1.0" encoding="utf-8"?>
<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10"
    xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10"
    xmlns:uap10="http://schemas.microsoft.com/appx/manifest/uap/windows10/10"
    xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
    IgnorableNamespaces="uap uap10 rescap">
  <Identity Name={quoteattr(name)} Publisher={quoteattr(publisher)}
      Version="{package_version}" ProcessorArchitecture="x64"/>
  <Properties>
    <DisplayName>{escape(display_name)}</DisplayName>
    <PublisherDisplayName>{escape(publisher_display_name)}</PublisherDisplayName>
    <Description>Local PDF editor for Windows</Description>
    <Logo>Assets\\StoreLogo.png</Logo>
  </Properties>
  <Resources>
{resources}
  </Resources>
  <Dependencies>
    <TargetDeviceFamily Name="Windows.Desktop" MinVersion="10.0.19041.0" MaxVersionTested="10.0.26100.0"/>
  </Dependencies>
  <Applications>
    <Application Id="BluePencil" Executable="BluePencil.exe"
        uap10:RuntimeBehavior="packagedClassicApp" uap10:TrustLevel="mediumIL">
      <uap:VisualElements DisplayName={quoteattr(display_name)} Description="Local PDF editor for Windows"
          Square150x150Logo="Assets\\Square150x150Logo.png" Square44x44Logo="Assets\\Square44x44Logo.png"
          BackgroundColor="transparent"/>
      <Extensions>
        <uap:Extension Category="windows.fileTypeAssociation">
          <uap:FileTypeAssociation Name="bluepencilpdf">
            <uap:SupportedFileTypes>
              <uap:FileType>.pdf</uap:FileType>
            </uap:SupportedFileTypes>
          </uap:FileTypeAssociation>
        </uap:Extension>
      </Extensions>
    </Application>
  </Applications>
  <Capabilities>
    <rescap:Capability Name="runFullTrust"/>
  </Capabilities>
</Package>
'''


def makeappx_path():
    override = os.environ.get('MAKEAPPX')
    if override:
        return Path(override)
    installed = shutil.which('makeappx.exe')
    if installed:
        return Path(installed)
    sdk = Path(os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)')) / 'Windows Kits' / '10' / 'bin'
    candidates = sorted(sdk.glob('*/x64/makeappx.exe'), reverse=True)
    if candidates:
        return candidates[0]
    raise FileNotFoundError('Install the Windows SDK or set MAKEAPPX to makeappx.exe')


def store_tile(size):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap

    tile = QPixmap(size, size)
    tile.fill(Qt.GlobalColor.transparent)
    painter = QPainter(tile)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor('#f0f5ff'))
    painter.drawRoundedRect(tile.rect(), size * 0.21, size * 0.21)
    icon = QIcon(str(ROOT / 'bluepencil' / 'assets' / 'blue-pencil-light.svg'))
    icon.paint(painter, tile.rect())
    painter.end()
    return tile


def pack_app(source, output, identity, packer):
    from PySide6.QtWidgets import QApplication

    if not (source / 'BluePencil.exe').is_file() or not (source / '_internal').is_dir():
        raise FileNotFoundError('Run scripts/build_windows.py --store-layout first')
    output.parent.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    with tempfile.TemporaryDirectory(prefix='store-package-', dir=ROOT / 'build') as folder:
        stage = Path(folder)
        # python-docx reads default.docx. Its unpacked development copy
        # contains a second [Content_Types].xml, a reserved name in MSIX.
        shutil.copytree(source, stage, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('default-docx-template'))
        (stage / 'AppxManifest.xml').write_text(manifest(*identity, VERSION), encoding='utf-8')
        assets = stage / 'Assets'
        assets.mkdir()
        for filename, size in [('StoreLogo.png', 50), ('Square150x150Logo.png', 150), ('Square44x44Logo.png', 44)]:
            if not store_tile(size).save(str(assets / filename), 'PNG'):
                raise RuntimeError(f'Could not create {filename}')
        subprocess.run([str(packer), 'pack', '/d', str(stage), '/p', str(output), '/o', '/h', 'SHA256'], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name', required=True, help='Package/Identity/Name from Partner Center')
    parser.add_argument('--publisher', required=True, help='Package/Identity/Publisher from Partner Center')
    parser.add_argument('--publisher-display-name', required=True, help='PublisherDisplayName from Partner Center')
    parser.add_argument('--display-name', default=STORE_DISPLAY_NAME, help='Reserved Store listing name')
    parser.add_argument('--pack-only', action='store_true', help='Reuse the existing Store application build')
    args = parser.parse_args()
    identity = (args.name, args.publisher, args.publisher_display_name, args.display_name)
    if not all(value.strip() for value in identity):
        parser.error('Package identity values must not be empty')
    packer = makeappx_path()
    if not args.pack_only:
        subprocess.run([sys.executable, '-m', 'scripts.build_windows', '--store-layout'], check=True, cwd=ROOT)
    pack_app(ROOT / 'build' / 'store-app' / 'BluePencil',
             ROOT / 'build' / 'store' / 'BluePencil-x64.msix', identity, packer)


if __name__ == '__main__':
    main()
