"""Match PDF font names to editable, installed Windows TrueType faces."""
from dataclasses import dataclass
from functools import cache
from hashlib import sha256
import os
from pathlib import Path
import re
import struct


@dataclass(frozen=True, slots=True)
class FontFace:
    family: str
    path: Path
    bold: bool
    italic: bool

    @property
    def resource(self) -> str:
        # A document can contain several styles of the same family on one page.
        return 'BP' + sha256(self.path.name.casefold().encode()).hexdigest()[:20]


def _read_face(path):
    # Read just the OpenType table directory, permissions, style and names.
    # Opening every font in a renderer would also load large glyph tables.
    with path.open('rb') as file:
        version, count = struct.unpack('>4sH6x', file.read(12))
        if version != b'\x00\x01\x00\x00' or count > 256:
            return
        tables = {tag: (offset, length) for tag, offset, length in
                  struct.iter_unpack('>4s4xII', file.read(count * 16))}
        if not {b'OS/2', b'name', b'glyf'} <= tables.keys() or b'fvar' in tables:
            return
        offset, length = tables[b'OS/2']
        if length < 64:
            return
        file.seek(offset)
        rights, latin, cjk, style = struct.unpack('>8xH32xII12xH', file.read(64))
        # fsType must permit installable or editable embedding. Require basic
        # Latin and Latin-1 text coverage, excluding CJK and symbol collections.
        if rights not in (0, 8) or latin & 3 != 3 or cjk & (1 << 27):
            return
        offset, length = tables[b'name']
        if length > 1024 * 1024:
            return
        file.seek(offset)
        data = file.read(length)

    _, count, start = struct.unpack_from('>3H', data)
    names = {}
    for platform, encoding, lang, key, size, offset in struct.iter_unpack('>6H', data[6:6 + count * 12]):
        if platform == 3 and encoding in (1, 10) and lang == 0x409 and key in (1, 6, 17):
            names[key] = data[start + offset:start + offset + size].decode('utf-16-be').strip()
    family = names.get(1, '')
    # Some Windows families expose additional weights as separate legacy
    # names. Keep the four standard styles, without duplicates in the picker.
    if names.get(17, '').casefold().removesuffix(' italic') in {'light', 'semilight', 'medium', 'semibold'}:
        return
    if not family or re.search(r'\b(symbols?|icons?|emoji|historic|collection|wingdings|webdings)\b', family, re.I):
        return
    face = FontFace(family, path, bool(style & 32), bool(style & 1))
    return face, names.get(6, '')


def _key(name):
    name = re.sub(r'^[A-Z]{6}\+', '', (name or '').strip().lstrip('/'), flags=re.I)
    return re.sub(r'[\s,_-]', '', name.casefold())


@cache
def _catalog():
    folder = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
    families, names = {}, {}
    for path in sorted(folder.glob('*.ttf')):
        try:
            result = _read_face(path)
        except (OSError, UnicodeError, struct.error):
            continue
        if result:
            face, postscript = result
            families.setdefault(face.family, {})[face.bold, face.italic] = face
            if postscript:
                names[_key(postscript)] = face
    # A family whose normal face is in a .ttc collection cannot be offered
    # as a plain TrueType choice even when its italic or bold file is present.
    families = {name: styles for name, styles in families.items() if (False, False) in styles}
    names = {key: face for key, face in names.items() if face.family in families}
    for family, styles in families.items():
        names[_key(family)] = styles[False, False]
    return families, names


def available_families() -> tuple[str, ...]:
    return tuple(sorted(_catalog()[0], key=str.casefold))


_ALIASES = {
    'helvetica': 'arial', 'helveticaneue': 'arial', 'helv': 'arial',
    'times': 'timesnewroman', 'timesroman': 'timesnewroman', 'timesnewromanps': 'timesnewroman',
    'cambria': 'timesnewroman',
    'courier': 'couriernew', 'couriernewps': 'couriernew', 'cour': 'couriernew',
}


def resolve_font(family: str | None, original: str = '', flags: int = 0) -> FontFace:
    """Choose a local face. PDF and user strings are lookup keys only."""
    families, names = _catalog()
    key = _key(original)
    source = names.get(key)
    bold, italic = bool(flags & 16), bool(flags & 2)
    if not source:
        style = re.search(r'((?:semi)?bold)?(italic|oblique)?(?:regular|medium|(?:semi)?light|mt)?$', key)
        bold |= bool(style[1])
        italic |= bool(style[2])
        base = key[:style.start()]
        source = names.get(base) or names.get(_ALIASES.get(base))
    if source:
        bold |= source.bold
        italic |= source.italic
    requested = _key(family)
    chosen = names.get(requested) or names.get(_ALIASES.get(requested))
    fallback = 'Courier New' if flags & 8 else 'Times New Roman' if flags & 4 else 'Segoe UI'
    for name in (chosen and chosen.family, source and source.family, fallback, 'Segoe UI', 'Arial'):
        if name in families:
            styles = families[name]
            return (styles.get((bold, italic)) or styles.get((bold, False))
                    or styles.get((False, italic)) or styles[False, False])
    if families:
        return next(iter(families.values()))[False, False]
    raise FileNotFoundError('No supported Windows text fonts are installed.')
