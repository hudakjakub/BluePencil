"""Document tools. Each operation writes a verified new file or a new directory."""
from contextlib import contextmanager, closing
from dataclasses import dataclass, field
from io import BytesIO
import math
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import pymupdf

from .pdf_document import PdfDocument, SignedPdfError


class ToolError(ValueError):
    """A message key which is safe to show in the UI."""


@dataclass
class Job:
    action: str
    sources: list[Path | bytes] = field(repr=False)
    target: Path
    ranges: str = ''
    password: str = field(default='', repr=False)
    downsample: bool = False
    allow_signed: bool = False
    original_size: int | None = None
    dpi: int = 150
    max_bytes: int | None = None


def page_ranges(text, count):
    if not text.strip():
        return [(index, index) for index in range(count)]
    groups = []
    for part in text.split(','):
        match = re.fullmatch(r'\s*(\d{1,9})(?:\s*[-–]\s*(\d{1,9}))?\s*', part)
        if not match:
            raise ToolError('Vyberte platnú stranu.')
        start, end = match.groups()
        if not 1 <= int(start) <= int(end or start) <= count:
            raise ToolError('Vyberte platnú stranu.')
        groups.append((int(start) - 1, int(end or start) - 1))
    return groups


@contextmanager
def _input(source, job):
    if isinstance(source, bytes):
        # The editor has already checked signatures and permissions.
        try:
            snapshot = pymupdf.open('pdf', source)
        except pymupdf.FileDataError as exc:
            raise ToolError('Skontrolujte súbor a skúste to znova.') from exc
        with snapshot as doc:
            if not doc.is_pdf or not doc.page_count or doc.needs_pass:
                raise ToolError('Skontrolujte súbor a skúste to znova.')
            yield doc
    else:
        if not isinstance(source, Path) or source.suffix.lower() != '.pdf':
            raise ToolError('Na vloženie ďalších strán vyberte PDF súbor.')
        try:
            pdf = PdfDocument(source, allow_signed=job.allow_signed,
                              unlock_password=job.password if job.action == 'unlock' else None)
        except SignedPdfError:
            raise
        except (OSError, pymupdf.FileDataError) as exc:
            raise ToolError('Skontrolujte súbor a skúste to znova.') from exc
        except ValueError as exc:
            raise ToolError(str(exc)) from exc
        with closing(pdf):
            yield pdf.document


def _verify_pdf(path, count=None, password=None):
    with pymupdf.open(path) as check:
        if password and (not check.needs_pass or not check.authenticate(password)):
            raise ToolError('Uložené PDF sa nepodarilo overiť.')
        if (not check.is_pdf or check.is_encrypted or check.is_repaired or not check.page_count
                or (count is not None and check.page_count != count)):
            raise ToolError('Uložené PDF sa nepodarilo overiť.')
        for page in check:
            page.get_displaylist()


def _write_pdf(doc, path, *, password=None, compress=False, max_bytes=None):
    options = dict(garbage=4 if compress else 3, deflate=True)
    if compress:
        options.update(deflate_images=True, deflate_fonts=True, use_objstms=1, compression_effort=100)
    if password is not None:
        if not password.strip() or '\0' in password:
            raise ToolError('Nové heslo')
        if len(password) > 40:
            raise ToolError('Heslo môže mať najviac 40 znakov.')
        options.update(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw=password, user_pw=password)
    else:
        options.update(encryption=pymupdf.PDF_ENCRYPT_NONE)
    doc.save(path, **options)
    if max_bytes is not None and path.stat().st_size >= max_bytes:
        return False
    _verify_pdf(path, doc.page_count, password)
    return True


def _compress(doc, source, job, path):
    before = (job.original_size or len(source)) if isinstance(source, bytes) else source.stat().st_size
    limit = job.max_bytes
    if limit is None:
        if job.downsample:
            doc.rewrite_images(dpi_threshold=200, dpi_target=150, quality=85, bitonal=False)
        _write_pdf(doc, path, compress=True)
        if path.stat().st_size >= before:
            raise ToolError('Súbor sa už nedá viac zmenšiť.')
        return

    unreachable = 'Tento limit sa nepodarilo dosiahnuť. Skúste väčšiu veľkosť.'
    if type(limit) is not int or limit <= 0:
        raise ToolError(unreachable)
    if before < limit:
        raise ToolError('PDF je už menšie ako zvolený limit.')
    _write_pdf(doc, path, compress=True)
    if path.stat().st_size < limit:
        return
    if not any(page.get_image_info() for page in doc):
        raise ToolError(unreachable)

    # Start every attempt from the same verified lossless PDF so JPEG losses
    # never accumulate. Only change embedded images, keeping page objects live.
    candidate = path.with_suffix('.attempt.pdf')
    for dpi, quality in ((200, 90), (150, 82), (120, 72), (96, 60), (72, 45)):
        with pymupdf.open(path) as trial:
            trial.rewrite_images(dpi_threshold=dpi + 1, dpi_target=dpi, quality=quality, bitonal=False)
            fits = _write_pdf(trial, candidate, compress=True, max_bytes=limit)
        if fits:
            os.replace(candidate, path)
            return
    raise ToolError(unreachable)


def _append_image(doc, source):
    from PIL import Image, ImageOps

    formats = {'.png': 'PNG', '.jpg': 'JPEG', '.jpeg': 'JPEG'}
    invalid = 'Na konverziu vyberte obrázok JPG alebo PNG.'
    if not isinstance(source, Path) or source.suffix.lower() not in formats or not source.is_file():
        raise ToolError(invalid)
    try:
        if source.stat().st_size > 256 * 1024 * 1024:
            raise ToolError(invalid)
        data = source.read_bytes()
        with Image.open(BytesIO(data), formats=[formats[source.suffix.lower()]]) as image:
            if image.width * image.height > 64_000_000 or getattr(image, 'is_animated', False):
                raise ToolError(invalid)
            image.load()  # Reject truncated images before publishing the PDF.
            width, height = image.size
            orientation = image.getexif().get(274, 1)
            if orientation in (5, 6, 7, 8):
                width, height = height, width
            # MuPDF handles JPEG rotation and mirroring without recompressing it,
            # but PNG eXIf orientation needs to be applied before embedding.
            if image.format == 'PNG' and orientation in range(2, 9):
                buffer = BytesIO()
                with ImageOps.exif_transpose(image) as rotated:
                    rotated.save(buffer, 'PNG')
                data = buffer.getvalue()
            dpi = image.info.get('dpi', (96, 96))[0] or 96
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ToolError(invalid) from exc

    # Use one physical scale for both axes even when the image has unequal DPI.
    # MuPDF treats a page smaller than one point as an empty unit square.
    scale = max(1 / min(width, height), min(72 / dpi, 14400 / max(width, height)))
    with pymupdf.open(stream=data) as image:
        if image.metadata['format'] != 'Image' or image.page_count != 1:
            raise ToolError(invalid)
        with pymupdf.open('pdf', image.convert_to_pdf()) as layer:
            page = doc.new_page(width=width * scale, height=height * scale)
            page.show_pdf_page(page.rect, layer, 0, keep_proportion=False)


def _export_images(doc, path, job):
    from PIL import Image

    if job.dpi not in (96, 150, 300):
        raise ToolError('Skontrolujte súbor a skúste to znova.')
    path.mkdir()
    digits = len(str(doc.page_count))
    for index, page in enumerate(doc, 1):
        # Bound both memory and the longest edge for posters and engineering drawings.
        rect = page.rect
        scale = min(job.dpi / 72, 10000 / max(rect.width, rect.height),
                    math.sqrt(24_000_000 / rect.get_area()))
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        effective_dpi = max(1, round(72 * scale))
        pixmap.set_dpi(effective_dpi, effective_dpi)
        output = path / f'{index:0{digits}d}.{job.action}'
        pixmap.save(output)
        del pixmap
        with Image.open(output) as image:
            image.load()  # A JPEG can have a valid header and still be truncated.


def _create(job, path):
    if job.action == 'images':
        if not job.sources:
            raise ToolError('Na konverziu vyberte obrázok JPG alebo PNG.')
        with pymupdf.open() as doc:
            for source in job.sources:
                _append_image(doc, source)
            _write_pdf(doc, path)
        return
    if job.action == 'presentation':
        from .presentation import PresentationUnavailable, presentation_to_pdf
        try:
            presentation_to_pdf(job.sources[0], path)
        except PresentationUnavailable as exc:
            raise ToolError('Vyžaduje sa PowerPoint alebo LibreOffice.') from exc
        _verify_pdf(path)
        return
    if job.action == 'merge':
        if len(job.sources) < 2:
            raise ToolError('Vyberte aspoň dva súbory PDF.')
        with pymupdf.open() as merged:
            for source in job.sources:
                with _input(source, job) as doc:
                    merged.insert_pdf(doc, annots=True, widgets=True)
            _write_pdf(merged, path)
        return

    if len(job.sources) != 1:
        raise ToolError('Skontrolujte súbor a skúste to znova.')
    source, = job.sources
    with _input(source, job) as doc:
        if job.action in ('jpg', 'png'):
            _export_images(doc, path, job)
        elif job.action == 'split':
            groups = page_ranges(job.ranges, doc.page_count)
            path.mkdir()
            for index, (first, last) in enumerate(groups, 1):
                with pymupdf.open() as part:
                    part.insert_pdf(doc, from_page=first, to_page=last, annots=True, widgets=True)
                    _write_pdf(part, path / f'{index:0{len(str(len(groups)))}d}.pdf')
        elif job.action == 'compress':
            _compress(doc, source, job, path)
        elif job.action in ('lock', 'unlock'):
            _write_pdf(doc, path, password=job.password if job.action == 'lock' else None)
        elif job.action in ('word', 'slides'):
            from .office_export import export_slides, export_word
            export = export_word if job.action == 'word' else export_slides
            export(doc, path)
            with ZipFile(path) as archive:
                if archive.testzip() is not None:
                    raise ToolError('Skontrolujte súbor a skúste to znova.')
        else:
            raise ValueError('Unknown tool')


def process(job):
    if job.target.exists():
        raise FileExistsError(job.target)
    with TemporaryDirectory(prefix='.blue-pencil-', dir=job.target.parent) as tmp:
        path = Path(tmp) / job.target.name
        _create(job, path)
        if os.name == 'nt' or path.is_dir():
            os.rename(path, job.target)
        else:
            os.link(path, job.target)


def run_worker(job, connection):
    # Keep PyMuPDF in a separate process. Only send message keys back to Qt.
    with connection:
        try:
            process(job)
        except SignedPdfError:
            connection.send('signed')
        except FileExistsError:
            connection.send('Tento súbor už existuje. Vyberte nový názov PDF.')
        except ToolError as exc:
            connection.send(str(exc))
        except Exception:
            connection.send('Skontrolujte súbor a skúste to znova.')
        else:
            connection.send(None)
