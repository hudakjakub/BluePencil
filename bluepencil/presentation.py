"""Local PPTX rendering with the user's desktop presentation software."""

import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import unquote
from xml.etree import ElementTree
from zipfile import ZipFile


class PresentationUnavailable(RuntimeError):
    """Neither desktop renderer is available."""


# PowerPoint can return an existing application. Restore its automation setting
# immediately after opening the private copy and never quit the shared instance.
_POWERPOINT = r"""
$ErrorActionPreference = 'Stop'
try {
    $app = New-Object -ComObject PowerPoint.Application
} catch {
    exit 2
}
$deck = $null
try {
    $security = $app.AutomationSecurity
    try {
        $app.AutomationSecurity = 3  # msoAutomationSecurityForceDisable
        $deck = $app.Presentations.Open($env:BLUE_PENCIL_INPUT, -1, -1, 0)
    } finally {
        $app.AutomationSecurity = $security
    }
    $deck.SaveAs($env:BLUE_PENCIL_OUTPUT, 32)  # ppSaveAsPDF
} finally {
    if ($null -ne $deck) {
        $deck.Close()
        [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($deck)
    }
    [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($app)
}
"""

_PROFILE = """<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry">
  <item oor:path="/org.openoffice.Office.Common/Security/Scripting">
    <prop oor:name="DisableMacrosExecution" oor:op="fuse"><value>true</value></prop>
  </item>
</oor:items>
"""


def _check_presentation(path):
    """Reject active content and linked resources before opening the local copy."""
    with ZipFile(path) as archive:
        parts = archive.infolist()
        names = {part.filename.casefold() for part in parts}
        if (len(parts) != len(names) or len(parts) > 20000
                or sum(part.file_size for part in parts) > 1024**3
                or not {'[content_types].xml', 'ppt/presentation.xml', '_rels/.rels'} <= names):
            raise ValueError('Invalid or oversized presentation.')
        for part in parts:
            name = part.filename.casefold()
            if ('vbaproject' in name or name.startswith(('ppt/activex/', 'ppt/embeddings/'))
                    or '\\' in name or '..' in name.split('/')):
                raise ValueError('Embedded programs or objects are unsupported.')
            if not (name.endswith('.rels') or name == '[content_types].xml'):
                continue
            if part.file_size > 8 * 1024**2:
                raise ValueError('Invalid presentation metadata.')
            root = ElementTree.fromstring(archive.read(part))
            if name == '[content_types].xml':
                types = {entry.get('ContentType', '').casefold() for entry in root}
                if ('application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml' not in types
                        or any('macroenabled' in t or 'vba' in t or 'activex' in t for t in types)):
                    raise ValueError('Only macro-free PPTX presentations are supported.')
                continue
            for entry in root:
                kind = entry.get('Type', '').casefold()
                target = unquote(entry.get('Target', '')).strip()
                # Ordinary clickable web links do not load a resource on open.
                if kind.endswith('/hyperlink') and target.lower().startswith(('https://', 'http://')):
                    continue
                if (entry.get('TargetMode', 'Internal') != 'Internal' or ':' in target
                        or '\\' in target or target.startswith('//')
                        or kind.endswith(('/oleobject', '/vbaproject', '/control', '/externallink'))):
                    raise ValueError('Externally linked resources are unsupported.')


def _run(args, **options):
    return subprocess.run(args, timeout=120, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                          **options).returncode


def _powerpoint(source, output):
    powershell = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    if os.name != 'nt' or not powershell.is_file():
        return False
    env = dict(os.environ, BLUE_PENCIL_INPUT=str(source), BLUE_PENCIL_OUTPUT=str(output))
    code = _run([powershell, '-NoProfile', '-NonInteractive', '-STA', '-Command', _POWERPOINT], env=env)
    if code == 2:
        return False
    if code:
        raise RuntimeError('PowerPoint could not export this presentation.')
    return True


def _libreoffice(source):
    paths = (Path(os.environ[key]) / 'LibreOffice/program/soffice.com'
             for key in ('ProgramW6432', 'ProgramFiles', 'ProgramFiles(x86)') if os.environ.get(key))
    executable = next((path for path in paths if path.is_file()), None)
    if executable is None:
        raise PresentationUnavailable
    profile = source.parent / 'profile'
    (profile / 'user').mkdir(parents=True)
    (profile / 'user/registrymodifications.xcu').write_text(_PROFILE, encoding='utf-8')
    if _run([executable, f'-env:UserInstallation={profile.as_uri()}', '--headless', '--norestore',
             '--convert-to', 'pdf:impress_pdf_Export', '--outdir', source.parent, source]):
        raise RuntimeError('LibreOffice could not export this presentation.')


def presentation_to_pdf(source: Path, destination: Path):
    """Convert to a fresh temporary PDF. The caller verifies and publishes it."""
    if source.suffix.lower() != '.pptx':
        raise ValueError('Only PPTX presentations are supported.')
    if destination.exists():
        raise FileExistsError(destination)
    with TemporaryDirectory(prefix='blue-pencil-') as tmp:
        deck = Path(tmp) / 'slides.pptx'
        output = deck.with_suffix('.pdf')
        shutil.copy2(source, deck)
        _check_presentation(deck)
        if not _powerpoint(deck, output):
            _libreoffice(deck)
        with output.open('rb') as pdf, destination.open('xb') as target:
            shutil.copyfileobj(pdf, target)
