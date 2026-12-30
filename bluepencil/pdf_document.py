import html
import os
from collections import Counter
from dataclasses import dataclass
from contextlib import nullcontext
from itertools import groupby
from operator import itemgetter
from pathlib import Path
import re
from statistics import median
import tempfile
from unicodedata import bidirectional, category, normalize

import pymupdf

from .fonts import resolve_font


TEXT_DICT = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
TEXT_CHARS = pymupdf.TEXTFLAGS_RAWDICT & ~pymupdf.TEXT_PRESERVE_IMAGES
ALL_PERMISSIONS = (pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_MODIFY | pymupdf.PDF_PERM_COPY
                   | pymupdf.PDF_PERM_ANNOTATE | pymupdf.PDF_PERM_FORM | pymupdf.PDF_PERM_ACCESSIBILITY
                   | pymupdf.PDF_PERM_ASSEMBLE | pymupdf.PDF_PERM_PRINT_HQ)


def _needs_shaping(text):
    return any(bidirectional(c) in ('R', 'AL', 'AN') or '\u0900' <= c <= '\u097f' for c in text)


def character_lines(characters):
    for _, group in groupby(characters, key=itemgetter('line')):
        line = list(group)
        box = pymupdf.Rect(line[0]['bbox'])
        for char in line[1:]:
            box.include_rect(char['bbox'])
        yield box, line


@dataclass(eq=False, slots=True)
class PageVersion:
    ocr: list | None = None
    needs_ocr: bool | None = None
    ocr_error: str | None = None


class SignedPdfError(ValueError):
    pass


class PasswordRequired(ValueError):
    pass


class PdfDocument:
    HISTORY_LIMIT_BYTES = 128 * 1024 * 1024

    def __init__(self, path, *, allow_signed=False, unlock_password=None):
        self.source = Path(path).resolve(strict=True)
        self._source_stamp = self._file_stamp(self.source)
        self.searchable_source = False
        self.document = pymupdf.open(self.source)
        try:
            owner = False
            if unlock_password is not None:
                if not self.document.is_pdf or self.document.xref_get_key(-1, 'Encrypt')[0] == 'null':
                    raise ValueError('Tento súbor nie je chránený heslom.')
                auth = self.document.authenticate(unlock_password) if unlock_password else 0
                if not auth:
                    raise ValueError('Nesprávne heslo.')
                owner = bool(auth & 4)
            elif self.document.needs_pass or self.document.is_encrypted:
                raise PasswordRequired('Encrypted PDFs are not supported.')
            if self.document.is_pdf:
                # All editor and export paths can produce a new, unrestricted file.
                if not owner and self.document.permissions & ALL_PERMISSIONS != ALL_PERMISSIONS:
                    if unlock_password is not None or self.document.permissions & pymupdf.PDF_PERM_MODIFY:
                        raise PasswordRequired('Táto operácia vyžaduje heslo vlastníka PDF.')
                    raise PasswordRequired('This PDF does not permit editing.')
                if not allow_signed:
                    for page in self.document:
                        if any(self._signed_widget(w) for w in (page.widgets() or ())):
                            raise SignedPdfError('PDFs with signature fields are not supported.')
                    for xref in range(1, self.document.xref_length()):
                        if self.document.xref_get_key(xref, 'Type') == ('name', '/Sig'):
                            raise SignedPdfError('Digitally signed PDFs are not supported.')
            else:
                if self.source.suffix.lower() not in ('.jpg', '.jpeg', '.png'):
                    raise ValueError('Only PDF, JPG and PNG files are supported.')
                data = self.document.convert_to_pdf()
                self.document.close()
                self.document = pymupdf.open('pdf', data)
            if not self.document.page_count:
                raise ValueError('The document has no pages.')
            self.recovered = self.document.is_repaired
            if self.recovered:
                self._verify_recovery()
        except Exception:
            self.document.close()
            raise
        self._undo = []
        self._redo = []
        self._last_replace = None
        self._revision = object()
        self._saved_revision = self._revision
        self._source_revision = self._revision if self.source.suffix.casefold() == '.pdf' else None
        self.page_versions = [PageVersion() for _ in self.document]

    def _verify_recovery(self):
        count = self.page_count
        try:
            self._restore(self._snapshot())
            if self.document.is_repaired or count != self.page_count:
                raise ValueError('The recovered page count or PDF structure is invalid.')
            for page in self.document:
                page.get_displaylist()
        except Exception as exc:
            raise ValueError('The PDF could not be recovered.') from exc

    @property
    def dirty(self):
        return self._revision is not self._saved_revision

    def compression_snapshot(self):
        snapshot = self._snapshot()
        if self.searchable_source:
            # Save in place adds the OCR layer to the file, not to the editable pages.
            with pymupdf.open('pdf', snapshot) as output:
                self._add_searchable_text(output)
                return output.tobytes()
        return snapshot

    def compression_size(self, snapshot):
        # Save As clears the dirty flag without changing the original file.
        if self._revision is self._source_revision:
            return self._source_stamp[2]
        return len(snapshot)

    @property
    def page_count(self):
        return self.document.page_count

    @property
    def can_undo(self):
        return bool(self._undo)

    @property
    def can_redo(self):
        return bool(self._redo)

    def _snapshot(self):
        if self.page_count:
            return self.document.tobytes()
        self.document.new_page()
        try:
            return b'empty-pdf:' + self.document.tobytes()
        finally:
            self.document.delete_page(0)

    def _restore(self, data):
        empty = data.startswith(b'empty-pdf:')
        restored = pymupdf.open('pdf', data[10:] if empty else data)
        self.document.close()
        self.document = restored
        if empty:
            self.document.delete_page(0)

    def _capture(self):
        return self._snapshot(), self._revision, self.page_versions.copy()

    def _restore_state(self, state):
        data, self._revision, versions = state
        self._restore(data)
        self.page_versions = versions.copy()

    def _record(self, before, page_index=None):
        if page_index is not None:
            self.page_versions[page_index] = PageVersion()
        self._undo.append(before)
        self._redo.clear()
        self._trim_history(self._undo)
        self._revision = object()
        self._last_replace = None

    def _trim_history(self, latest):
        total = sum(len(state[0]) for history in (self._undo, self._redo) for state in history)
        # Keep the most recent step even if one document exceeds the byte budget.
        while total > self.HISTORY_LIMIT_BYTES and len(self._undo) + len(self._redo) > 1:
            history = self._undo if self._undo and (latest is self._redo or len(self._undo) > 1) else self._redo
            total -= len(history.pop(0)[0])

    def _change_pages(self, page_index, operation, *, allow_empty=False):
        if not isinstance(page_index, int) or not (0 <= page_index < self.page_count or allow_empty and self.page_count == 0 and page_index == -1):
            raise ValueError('Select a valid page.')
        before = self._capture()
        versions = {self.document.page_xref(index): version for index, version in enumerate(self.page_versions)}
        try:
            operation()
        except Exception:
            self._restore_state(before)
            raise
        self.page_versions = [versions.get(self.document.page_xref(index)) or PageVersion()
                              for index in range(self.page_count)]
        self._record(before)

    def delete_page(self, page_index):
        self.delete_pages([page_index])

    def _selected_pages(self, indices):
        indices = list(indices)
        if not indices or not all(isinstance(i, int) and 0 <= i < self.page_count for i in indices):
            raise ValueError('Select a valid page.')
        return sorted(set(indices))

    def delete_pages(self, indices):
        indices = self._selected_pages(indices)
        self._change_pages(indices[0], lambda: self.document.delete_pages(indices))

    def rotate_pages(self, indices, angle):
        indices = self._selected_pages(indices)
        if angle not in (-90, 90):
            raise ValueError('Page rotation must be 90 degrees clockwise or counterclockwise.')
        def rotate():
            for index in indices:
                page = self.document[index]
                page.set_rotation((page.rotation + angle) % 360)
        self._change_pages(indices[0], rotate)
        for index in indices:
            version = self.page_versions[index]
            self.page_versions[index] = PageVersion(ocr=version.ocr or None, needs_ocr=version.needs_ocr)

    def move_pages(self, indices, boundary):
        indices = self._selected_pages(indices)
        if not isinstance(boundary, int) or not 0 <= boundary <= self.page_count:
            raise ValueError('Select a valid page.')
        selected = set(indices)
        order = [index for index in range(self.page_count) if index not in selected]
        destination = boundary - sum(index < boundary for index in indices)
        order[destination:destination] = indices
        if order != list(range(self.page_count)):
            self._change_pages(indices[0], lambda: self.document.select(order))
        return destination

    def duplicate_page(self, page_index):
        def duplicate():
            links = self.document[page_index].get_links()
            destination = page_index + 1
            with pymupdf.open('pdf', self.document.tobytes()) as source:
                self.document.insert_pdf(source, from_page=page_index, to_page=page_index,
                                         start_at=destination, annots=True, widgets=True)
            page = self.document[destination]
            for link in links:
                target = link.get('page', -1)
                if (link['kind'] == pymupdf.LINK_GOTO and isinstance(target, int)
                        and 0 <= target < self.page_count - 1 and target != page_index):
                    # insert_pdf copies self-links and external links, while dropping links outside the copied range.
                    link.pop('xref', None)
                    link.pop('id', None)
                    link['page'] = target + (target >= destination)
                    page.insert_link(link)
        self._change_pages(page_index, duplicate)

    def move_page(self, source, destination):
        if not all(isinstance(i, int) and 0 <= i < self.page_count for i in (source, destination)):
            raise ValueError('Select a valid page.')
        if source == destination:
            return
        before = destination + (source < destination)
        self._change_pages(source, lambda: self.document.move_page(source, before if before < self.page_count else -1))

    def insert_pdf(self, path, after_page_index, *, allow_signed=False):
        with pymupdf.open(path) as check:
            if not check.is_pdf:
                raise ValueError('Only PDF files can be inserted.')
        source = PdfDocument(path, allow_signed=allow_signed)
        try:
            self._change_pages(after_page_index, lambda: self.document.insert_pdf(
                source.document, start_at=after_page_index + 1, annots=True, widgets=True), allow_empty=True)
        finally:
            source.close()

    def spans(self, page_index):
        return [{key: span[key] for key in ('text', 'bbox', 'size', 'color', 'origin', 'font', 'flags')}
                for span in self._visible_spans(self.document[page_index])]

    @staticmethod
    def _visible_spans(page):
        for block in page.get_text('dict', flags=TEXT_DICT)['blocks']:
            for line in block.get('lines', ()):
                for span in line['spans']:
                    if span['text'].strip() and span.get('alpha', 255):
                        yield span

    def characters(self, page_index, clip=None, *, include_hidden=False):
        result = []
        line_id = 0
        for block in self.document[page_index].get_text('rawdict', clip=clip, flags=TEXT_CHARS)['blocks']:
            for line in block.get('lines', ()):
                for span in line['spans']:
                    if not include_hidden and not span.get('alpha', 255):
                        continue
                    chars = span['chars']
                    # The shaped line uses Courier spaces as /ActualText
                    # carriers. Its logical positions and the visible ligatures
                    # do not correspond one-to-one, so re-edit the whole line.
                    if span['font'] == 'Courier':
                        text = ''.join(c['c'] for c in chars)
                        if _needs_shaping(text):
                            chars = [{'c': text, 'bbox': span['bbox'], 'origin': span['origin']}]
                    for char in chars:
                        result.append({'text': char['c'], 'bbox': char['bbox'],
                                       'origin': char['origin'], 'line': line_id, 'direction': line['dir'],
                                       'size': span['size'], 'color': span['color'],
                                       'font': span['font'], 'flags': span['flags']})
                line_id += 1
        return result

    def find_text(self, page_index, query):
        needle = ' '.join(normalize('NFKD', query).casefold().split())
        if not needle:
            return []
        page = self.document[page_index]
        blocks = page.get_text('rawdict', flags=pymupdf.TEXTFLAGS_SEARCH)['blocks']
        text, positions = [], []
        line_number = 0
        for block in blocks:
            for line in block.get('lines', ()):
                dx, dy = line['dir']
                for span in line['spans']:
                    for char in span['chars']:
                        x, y = char['origin']
                        # A dehyphenated line can still occupy multiple baselines on the page.
                        baseline = round(y * dx - x * dy, 1)
                        for unit in normalize('NFKD', char['c']).casefold():
                            if not unit.isspace():
                                text.append(unit)
                                positions.append(((line_number, baseline), char['bbox']))
                            elif text and text[-1] != ' ':
                                text.append(' ')
                                positions.append(None)
                if text and text[-1] != ' ':
                    text.append(' ')
                    positions.append(None)
                line_number += 1
        haystack = ''.join(text)
        hits = []
        start = haystack.find(needle)
        while start >= 0:
            end = start + len(needle)
            fragments = {}
            for position in positions[start:end]:
                if position is not None:
                    line, box = position
                    if line in fragments:
                        fragments[line].include_rect(pymupdf.Rect(box))
                    else:
                        fragments[line] = pymupdf.Rect(box)
            hits.append(tuple(tuple(rect) for rect in fragments.values()))
            start = haystack.find(needle, end)
        return hits

    def delete_characters(self, page_index, characters):
        self._replace_characters(page_index, characters, '', 11, 0, False)

    def _replace_characters(self, page_index, characters, text, fontsize, color, background, *,
                            exact_size=False, font_family=None):
        page = self.document[page_index]
        remaining = self.characters(page_index)
        selected = []
        for char in characters:
            if char not in remaining:
                raise ValueError('The selected text is no longer available.')
            remaining.remove(char)
            selected.append(char)
        if not selected:
            raise ValueError('Select text to delete.')
        if any(annot.type[0] == pymupdf.PDF_ANNOT_REDACT for annot in (page.annots() or ())):
            raise ValueError('Strana obsahuje existujúce redakcie. Pred úpravou ich odstráňte alebo použite inú kópiu.')
        page_rect = page.rect * page.derotation_matrix
        images = [pymupdf.Rect(image['bbox']) for image in page.get_image_info()]
        neighbors = [pymupdf.Rect(char['bbox']) for char in remaining]
        rectangles = []
        for char in selected:
            rect = pymupdf.Rect(char['bbox'])
            if rect.is_empty or rect.is_infinite or not page_rect.contains(rect):
                raise ValueError('Select a valid area inside the page.')
            if any(rect.intersects(image) for image in images):
                raise ValueError('Text nad obrázkom sa nedá priamo upraviť. Nový text pridáte nástrojom T.')
            if _needs_shaping(char['text']):
                redaction = self._text_strip(rect, self._rotation(char['direction']))
            else:
                redaction = pymupdf.Rect(rect.x0 + rect.width * 0.45, rect.y0 + rect.height * 0.25,
                                         rect.x1 - rect.width * 0.45, rect.y1 - rect.height * 0.25)
            if any(redaction.intersects(other) for other in neighbors):
                raise ValueError('The selected area overlaps neighboring text.')
            rectangles.append(redaction)
        lines = list(character_lines(selected)) if text or background else []
        replacements = text.split('\n') if text else []
        if len(replacements) > len(lines):
            raise ValueError('The replacement text does not fit in the selected area.')
        if background and any(box.intersects(other) for box, _ in lines for other in neighbors):
            raise ValueError('The selected area overlaps neighboring text.')
        spans = list(self._visible_spans(page)) if replacements else []
        whole_spans = {tuple(span['bbox']) for span in spans}
        boxes = []
        before = self._capture()
        try:
            for rect in rectangles:
                page.add_redact_annot(rect, fill=False)
            page.apply_redactions(images=0, graphics=0, text=0)
            if background:
                for box, _ in lines:
                    page.draw_rect(box, color=None, fill=(1, 1, 1))
            for (box, line), replacement in zip(lines, replacements):
                if replacement:
                    rotation = self._rotation(line[0]['direction'])
                    strip = self._text_strip(box, rotation)
                    if any(strip.intersects(other) for other in neighbors):
                        raise ValueError('The selected area overlaps neighboring text.')
                    align_right = (rotation == 0 and tuple(box) in whole_spans
                                   and self._is_right_aligned(box, spans))
                    boxes.extend(self._insert_replacement(page, box, replacement, fontsize, color, line[0],
                                                          rotation, align_right=align_right, exact_size=exact_size,
                                                          font_family=font_family))
        except Exception:
            self._restore_state(before)
            raise
        self._record(before, page_index)
        return boxes

    def render(self, page_index, scale=1.5, clip=None):
        page = self.document[page_index]
        matrix = pymupdf.Matrix(scale, scale)
        if not any(w.field_type == pymupdf.PDF_WIDGET_TYPE_SIGNATURE and not self._signed_widget(w) for w in (page.widgets() or ())):
            return page.get_pixmap(matrix=matrix, clip=clip, alpha=False)
        with pymupdf.open('pdf', self.document.tobytes()) as preview:
            page = preview[page_index]
            for widget in list(page.widgets() or ()):
                if widget.field_type == pymupdf.PDF_WIDGET_TYPE_SIGNATURE and not self._signed_widget(widget, preview):
                    page.delete_widget(widget)
            return page.get_pixmap(matrix=matrix, clip=clip, alpha=False)

    def _signed_widget(self, widget, document=None):
        if widget.field_type != pymupdf.PDF_WIDGET_TYPE_SIGNATURE:
            return False
        document = document or self.document
        xref = widget.xref
        visited = set()
        while xref and xref not in visited:
            visited.add(xref)
            if document.xref_get_key(xref, 'V')[0] != 'null':
                return True
            kind, value = document.xref_get_key(xref, 'Parent')
            xref = int(value.split()[0]) if kind == 'xref' else None
        return bool(widget.field_value)

    @staticmethod
    def _sample_background(page, rect):
        scale = 1.5
        clip = (rect + (-4, -4, 4, 4)) * page.rotation_matrix
        pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=clip, alpha=False, annots=False)
        samples = []
        for offset in (1.5, 3):
            for i in range(21):
                x = rect.x0 + rect.width * i / 20
                y = rect.y0 + rect.height * i / 20
                for point in ((x, rect.y0 - offset), (x, rect.y1 + offset),
                              (rect.x0 - offset, y), (rect.x1 + offset, y)):
                    p = pymupdf.Point(point) * page.rotation_matrix * pymupdf.Matrix(scale, scale)
                    px, py = int(p.x) - pix.x, int(p.y) - pix.y
                    if 0 <= px < pix.width and 0 <= py < pix.height:
                        samples.append(pix.pixel(px, py)[:3])
        # shortcut: nonuniform backgrounds get a flat color; use inpainting for photo-like areas.
        return tuple(median(channel) / 255 for channel in zip(*samples)) if samples else (1, 1, 1)

    @staticmethod
    def _region_text(page, rect):
        # Redaction and content clipping both use font metrics. Those boxes can
        # extend into a blank strip between lines, well beyond the actual ink.
        def glyphs(flags):
            # Use drawn glyphs, not the replacement strings in /ActualText.
            flags |= pymupdf.TEXT_IGNORE_ACTUALTEXT
            blocks = page.get_text('rawdict', flags=flags, clip=pymupdf.INFINITE_RECT())['blocks']
            for block in blocks:
                for line in block.get('lines', ()):
                    for span in line['spans']:
                        for char in span['chars']:
                            if not char['synthetic']:
                                yield char

        selected, edges = [], []
        for char in glyphs(TEXT_CHARS):
            box = pymupdf.Rect(char['bbox'])
            if box.is_empty:
                continue
            if rect.contains(box):
                selected.append(box)
            elif rect.intersects(box):
                edges.append((char, box))
        outside = []
        if edges:
            ink = {(c['origin'], c['c']): pymupdf.Rect(c['bbox'])
                   for c in glyphs(TEXT_CHARS | pymupdf.TEXT_ACCURATE_BBOXES)}
            for char, box in edges:
                bounds = ink.get((char['origin'], char['c']), box)
                if char['c'].isspace():
                    (selected if rect.contains(char['origin']) else outside).append(box)
                elif bounds.is_empty or not rect.intersects(bounds):
                    outside.append(box)
                elif rect.contains(bounds):
                    selected.append(box)
                else:
                    raise ValueError('The selected area overlaps neighboring text.')
        return selected, outside

    @staticmethod
    def _remove_region_glyphs(page, boxes, protected):
        def center(box):
            dx, dy = box.width * 0.4, box.height * 0.4
            return box + (dx, dy, -dx, -dy)

        # Combine centers on one baseline to avoid thousands of annotations.
        # If a protected glyph is in the gap, use individual centers instead.
        for _, group in groupby(boxes, key=lambda box: (box.y0, box.y1)):
            row = [center(box) for box in group]
            strip = pymupdf.Rect(row[0])
            for item in row[1:]:
                strip.include_rect(item)
            if not any(strip.intersects(other) for other in protected):
                page.add_redact_annot(strip, fill=False)
                continue
            for item in row:
                if any(item.intersects(other) for other in protected):
                    raise ValueError('The selected area overlaps neighboring text.')
                page.add_redact_annot(item, fill=False)
        page.apply_redactions(images=0, graphics=0, text=0)

    @staticmethod
    def _region_image_interior(page, rect):
        # A redaction clears each touched source pixel in full, even if only
        # a corner falls inside the selection. Leave a one-pixel guard at
        # cut edges and let the exact fill cover the remainder.
        interior = pymupdf.Rect(rect)
        for image in page.get_image_info():
            bounds = pymupdf.Rect(image['bbox'])
            if not rect.intersects(bounds) or rect.contains(bounds):
                continue
            a, b, c, d, _, _ = image['transform']
            dx = abs(a) / image['width'] + abs(c) / image['height']
            dy = abs(b) / image['width'] + abs(d) / image['height']
            interior &= rect + (dx if bounds.x0 < rect.x0 else 0,
                                dy if bounds.y0 < rect.y0 else 0,
                                -dx if bounds.x1 > rect.x1 else 0,
                                -dy if bounds.y1 > rect.y1 else 0)
        return interior

    def cover_region(self, page_index, bbox, destination=None):
        page = self.document[page_index]
        rect = pymupdf.Rect(bbox)
        if rect.is_empty or rect.is_infinite or not (page.rect * page.derotation_matrix).contains(rect):
            raise ValueError('Select a valid area inside the page.')
        if destination is not None:
            target = pymupdf.Rect(destination)
            if target.is_empty or target.is_infinite or not (page.rect * page.derotation_matrix).contains(target):
                raise ValueError('Select a valid area inside the page.')
        if any(annot.type[0] == pymupdf.PDF_ANNOT_REDACT for annot in (page.annots() or ())):
            raise ValueError('Strana obsahuje existujúce redakcie. Pred úpravou ich odstráňte alebo použite inú kópiu.')
        selected, outside = self._region_text(page, rect)
        interior = self._region_image_interior(page, rect)
        separate_text = bool(outside) or interior != rect
        color = self._sample_background(page, rect)
        before = self._capture()
        try:
            if selected and separate_text:
                self._remove_region_glyphs(page, (box & rect for box in selected), outside)
            if not interior.is_empty:
                page.add_redact_annot(interior, fill=False)
                page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS, graphics=0,
                                      text=pymupdf.PDF_REDACT_TEXT_NONE if separate_text else 0)
            # A filled redaction also strokes its border outside the selection.
            page.draw_rect(rect, color=None, fill=color)
            if destination is not None:
                with pymupdf.open('pdf', before[0]) as source:
                    self._insert_region(page, source, page_index, rect, target, selected, outside)
        except Exception:
            self._restore_state(before)
            raise
        self._record(before, page_index)
        return color

    def _insert_region(self, page, source, page_index, rect, target, selected, outside):
        source_page = source[page_index]
        source_page.set_rotation(0)
        rotation = page.rotation
        page.set_rotation(0)
        if selected:
            # A display clip alone would import text and images from outside the selection.
            if outside:
                self._remove_region_glyphs(source_page, outside, selected)
            # MuPDF's content clip uses the media box. Normalize the temporary
            # source page to that box before clipping, then restore its crop.
            cropbox = source_page.cropbox
            clip = rect * ~source_page.transformation_matrix
            source_page.set_mediabox(source_page.mediabox)
            source_page.clip_to_rect(clip * source_page.transformation_matrix)
            source_page.set_cropbox(cropbox)
            self._clear_image_pixels_outside(source_page, rect)
            page.draw_rect(target, color=None, fill=(1, 1, 1))
            page.show_pdf_page(target, source, page_index, keep_proportion=False, clip=rect)
        else:
            # Align fractional PDF edges with pixel edges before rasterization.
            pixels = pymupdf.Rect(0, 0, max(1, round(rect.width * 3)), max(1, round(rect.height * 3)))
            image = source_page.get_pixmap(matrix=rect.torect(pixels), clip=rect, alpha=False, annots=False)
            page.insert_image(target, stream=image.tobytes('png'), keep_proportion=False, overlay=True)
        page.set_rotation(rotation)

    @staticmethod
    def _clear_image_pixels_outside(page, rect):
        bounds = pymupdf.Rect(rect)
        for image in page.get_image_info():
            bounds.include_rect(image['bbox'])
        if bounds == rect:
            return
        strips = (
            pymupdf.Rect(bounds.x0, bounds.y0, rect.x0, bounds.y1),
            pymupdf.Rect(rect.x1, bounds.y0, bounds.x1, bounds.y1),
            pymupdf.Rect(rect.x0, bounds.y0, rect.x1, rect.y0),
            pymupdf.Rect(rect.x0, rect.y1, rect.x1, bounds.y1),
        )
        for strip in strips:
            if not strip.is_empty:
                page.add_redact_annot(strip, fill=False)
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
                              graphics=pymupdf.PDF_REDACT_LINE_ART_NONE, text=pymupdf.PDF_REDACT_TEXT_NONE)

    def transform_region(self, page_index, bbox, destination, baseline):
        current = self._capture()
        self._restore(baseline)
        try:
            if destination is not None and pymupdf.Rect(bbox) == pymupdf.Rect(destination):
                self._record(current, page_index)
            else:
                self.cover_region(page_index, bbox, destination)
                self._undo[-1] = current
                self._trim_history(self._undo)
        except Exception:
            self._restore_state(current)
            raise

    @staticmethod
    def _rotation(direction):
        rotation = {(1, 0): 0, (0, -1): 90, (-1, 0): 180, (0, 1): 270}.get(
            tuple(round(value, 6) for value in direction))
        if rotation is None:
            raise ValueError('Text at this angle cannot be edited directly.')
        return rotation

    @staticmethod
    def _text_strip(rect, rotation):
        if rotation in (90, 270):
            inset = rect.width * 0.25
            return rect + (inset, 0, -inset, 0)
        inset = rect.height * 0.25
        return rect + (0, inset, 0, -inset)

    @staticmethod
    def _is_right_aligned(rect, spans):
        center_y = (rect.y0 + rect.y1) / 2
        tolerance = min(2, max(0.75, rect.height * 0.12))
        left_matches = right_matches = 0
        for span in spans:
            other = pymupdf.Rect(span['bbox'])
            distance = abs((other.y0 + other.y1) / 2 - center_y)
            if rect.height * 0.45 < distance <= rect.height * 8:
                left_matches += abs(other.x0 - rect.x0) <= tolerance
                right_matches += abs(other.x1 - rect.x1) <= tolerance
        return right_matches > left_matches

    def replace_text(self, page_index, bbox, text, fontsize=11, color=0, background=False, *,
                     update_previous=False, insert_only=False, characters=None, exact_size=False, font_family=None):
        """Return the new ink bounds for manual sizing. Always erase only the original selection."""
        characters = tuple(characters) if characters is not None else None
        selection = (page_index, tuple(bbox), insert_only, characters)
        if update_previous:
            if (not self._undo or not self._last_replace
                    or self._last_replace[0] is not self._undo[-1]
                    or self._last_replace[1:] != selection):
                raise ValueError('There is no previous edit to update.')
            current = self._capture()
            original = self._undo.pop()
            try:
                self._restore_state(original)
                return self.replace_text(page_index, bbox, text, fontsize, color, background,
                                         insert_only=insert_only, characters=characters, exact_size=exact_size,
                                         font_family=font_family)
            except Exception:
                self._restore_state(current)
                self._undo.append(original)
                raise
        page = self.document[page_index]
        rect = pymupdf.Rect(bbox)
        if rect.is_empty or rect.is_infinite or not (page.rect * page.derotation_matrix).contains(rect):
            raise ValueError('Select a valid area inside the page.')
        if not isinstance(text, str) or fontsize <= 0:
            raise ValueError('Enter valid text and font size.')
        if characters is not None:
            boxes = self._replace_characters(page_index, characters, text, fontsize, color, background,
                                             exact_size=exact_size, font_family=font_family)
            self._last_replace = (self._undo[-1], *selection)
            return boxes
        redaction = pymupdf.Rect(rect)
        lines = () if insert_only else tuple(
            line for block in page.get_text('dict', flags=TEXT_DICT)['blocks'] for line in block.get('lines', ()))
        native, direction = next(
            ((span, line['dir']) for line in lines for span in line['spans']
             if span.get('alpha', 255) and pymupdf.Rect(span['bbox']) == rect), (None, None))
        over_image = not insert_only and any(
            rect.intersects(pymupdf.Rect(image['bbox'])) for image in page.get_image_info())
        rotation = 0
        align_right = False
        if native:
            if over_image:
                raise ValueError('Text nad obrázkom sa nedá priamo upraviť. Nový text pridáte nástrojom T.')
            rotation = self._rotation(direction)
            redaction = self._text_strip(rect, rotation)
            align_right = rotation == 0 and self._is_right_aligned(
                rect, (span for line in lines if line['dir'] == direction for span in line['spans']
                       if span['text'].strip() and span.get('alpha', 255)))
        elif not insert_only:
            ocr = self.page_versions[page_index].ocr or ()
            if any(pymupdf.Rect(span['bbox']) == rect for span in ocr):
                align_right = self._is_right_aligned(rect, ocr)
        allowed = rect + (-0.05, -0.05, 0.05, 0.05)
        if not insert_only:
            for block in page.get_text('rawdict', flags=TEXT_CHARS)['blocks']:
                for line in block.get('lines', ()):
                    for span in line['spans']:
                        for char in span['chars']:
                            char_rect = pymupdf.Rect(char['bbox'])
                            if redaction.intersects(char_rect) and not allowed.contains(char_rect):
                                raise ValueError('The selected area overlaps neighboring text.')
        if not insert_only and any(annot.type[0] == pymupdf.PDF_ANNOT_REDACT for annot in (page.annots() or ())):
            raise ValueError('Strana obsahuje existujúce redakcie. Pred úpravou ich odstráňte alebo použite inú kópiu.')
        before = self._capture()
        try:
            if not insert_only:
                fill = (1, 1, 1) if background else False
                if over_image and not background:
                    fill = self._sample_background(page, redaction)
                page.add_redact_annot(redaction, fill=fill)
                page.apply_redactions(images=2 if over_image else 0, graphics=0, text=0)
                if native and any(char['text'].strip() and redaction.intersects(pymupdf.Rect(char['bbox']))
                                  for char in self.characters(page_index, clip=allowed, include_hidden=True)):
                    raise ValueError('The original text could not be removed safely.')
            boxes = []
            if text:
                boxes = self._insert_replacement(page, rect, text, fontsize, color, native, rotation,
                                                 align_right=align_right, exact_size=exact_size,
                                                 insert_only=insert_only, font_family=font_family)
        except Exception:
            self._restore_state(before)
            raise
        self._record(before, page_index)
        self._last_replace = (self._undo[-1], *selection)
        return boxes

    def _text_obstacles(self, page, rect, insert_only):
        # Ignore the space between rows and allow a new box to overlay its chosen area.
        obstacles = []
        for char in self.characters(page.number):
            if char['text'].strip():
                vertical = abs(char['direction'][1]) > 0.5
                strip = self._text_strip(pymupdf.Rect(char['bbox']), 90 if vertical else 0)
                if not (insert_only and rect.intersects(strip)):
                    obstacles.append(strip)
        for line in self.page_versions[page.number].ocr or ():
            box = pymupdf.Rect(line['bbox'])
            if not rect.intersects(box):
                obstacles.append(box)
        return obstacles

    @staticmethod
    def _new_text_bounds(page, previous, obstacles):
        # Annotations can appear after the new content in the drawing order.
        bounds = []
        limit = page.rect * page.derotation_matrix
        for kind, box in Counter(page.get_bboxlog()) - previous:
            if kind not in ('fill-text', 'stroke-text'):
                continue
            ink = pymupdf.Rect(box)
            if ink.is_empty:
                continue
            # MuPDF pads text bounds by one point.
            core = ink + (1, 1, -1, -1)
            if not limit.contains(core) or any(core.intersects(other) for other in obstacles):
                raise ValueError('The replacement text does not fit in the selected area.')
            bounds.append(box)
        return bounds

    @staticmethod
    def _layout_areas(page, rect, rotation, right, insert_only, exact_size):
        if not exact_size:
            yield rect
            return
        area = rect * pymupdf.Matrix(rotation)
        limit = page.rect * page.derotation_matrix * pymupdf.Matrix(rotation)
        area.y1 = limit.y1
        # Keep the chosen wrap width first. A long word may need more room.
        if insert_only:
            yield area * pymupdf.Matrix(-rotation)
        if right:
            area.x0 = limit.x0
        else:
            area.x1 = limit.x1
        yield area * pymupdf.Matrix(-rotation)

    def _insert_replacement(self, page, rect, text, fontsize, color, native, rotation, *,
                            align_right=False, exact_size=False, insert_only=False, font_family=None):
        if native and self._rtl(native['text']) and rotation == 180:
            # The logical selection in a right-to-left line runs towards the left.
            rotation = 0
            align_right = True
        if exact_size:
            previous = Counter(page.get_bboxlog())
            obstacles = self._text_obstacles(page, rect, insert_only)
        first_new_object = page.parent.xref_length()
        shaped = _needs_shaping(text)
        face = resolve_font(font_family, native['font'], native['flags']) if native else resolve_font(font_family)
        font = None
        fallback = False
        if native and not shaped and '\n' not in text:
            font = pymupdf.Font(fontfile=str(face.path))
            fallback = any(not font.has_glyph(ord(char), fallback=False) for char in text)
        rgb = '#%06x' % (color & 0xffffff)
        if font is not None and not fallback:
            fitted = fontsize
            if not exact_size:
                width = font.text_length(text, fontsize=fontsize)
                available = rect.height if rotation in (90, 270) else rect.width
                fitted = min(fontsize, native['size'], fontsize * available / width) if width else min(fontsize, native['size'])
            if fitted < fontsize * 0.7:
                raise ValueError('The replacement text does not fit in the selected area.')
            origin = native['origin']
            if align_right:
                # Embedded PDF widths are truncated to thousandths of an em.
                width = sum(int(advance * 1000) for advance in font.char_lengths(text, fontsize=1))
                origin = (rect.x1 - fitted * width / 1000, origin[1])
            page.insert_font(fontname=face.resource, fontfile=str(face.path))
            inserted = page.insert_text(origin, text, fontsize=fitted, rotate=rotation,
                                        fontname=face.resource, color=tuple(int(rgb[i:i+2], 16) / 255 for i in (1, 3, 5)))
            if inserted < 1:
                raise ValueError('The replacement text does not fit in the selected area.')
        else:
            scale_low = 1 if exact_size else 0.7
            right = align_right or self._rtl(text)
            # Use a fixed archive name. PDF-provided font names never become URLs.
            archive = pymupdf.Archive()
            css = f'* {{font-size:{fontsize}pt; color:{rgb}; font-family:sans-serif}}'
            if not shaped or font_family:
                archive.add(face.path.read_bytes(), 'chosen.ttf')
                css += ('@font-face {font-family:chosen; src:url(chosen.ttf)} '
                        '* {font-family:chosen,sans-serif}')
            for area in self._layout_areas(page, rect, rotation, right, insert_only, exact_size):
                if shaped:
                    if self._insert_shaped_text(page, area, text, fontsize, color, rotation, align_right, scale_low,
                                                css, archive):
                        break
                    continue
                content = html.escape(text).replace('\n', '<br>')
                alignment = ' text-align: right;' if align_right else ''
                layout = f'body, p {{ margin: 0; padding: 0; line-height: 1;{alignment} }}'
                spare, _ = page.insert_htmlbox(area, content, css=css + layout, archive=archive,
                                               scale_low=scale_low, rotate=rotation)
                if spare >= 0:
                    break
            else:
                raise ValueError('The replacement text does not fit in the selected area.')
        if not shaped:
            self._fix_shared_glyphs(page, first_new_object, font or pymupdf.Font(fontfile=str(face.path)))
        boxes = self._new_text_bounds(page, previous, obstacles) if exact_size else []
        if exact_size and text.strip() and not boxes:
            raise ValueError('The replacement text does not fit in the selected area.')
        if fallback:
            rendered = ''.join(page.get_textbox(pymupdf.Rect(box)) for box in boxes or [rect])
            if normalize('NFC', ''.join(text.split())) != normalize('NFC', ''.join(rendered.split())):
                raise ValueError('Some characters in the replacement text cannot be rendered.')
        return boxes

    @staticmethod
    def _fix_shared_glyphs(page, first_new_object, font):
        # Several Windows fonts share a glyph between space and NBSP, or
        # hyphen and soft hyphen. MuPDF emits the last Unicode alias. Prefer
        # plain searchable characters only in our newly generated maps.
        document = page.parent
        for xref, *_rest in page.get_fonts(full=True):
            if xref < first_new_object:
                continue
            kind, value = document.xref_get_key(xref, 'ToUnicode')
            if kind != 'xref':
                continue
            mapping = int(value.split()[0])
            if mapping < first_new_object:
                continue
            data = document.xref_stream(mapping)
            if not data:
                continue
            fixed = data
            for char, aliases in ((32, (160,)), (45, (173, 8208))):
                glyph = font.has_glyph(char)
                for alias in aliases:
                    if glyph and glyph == font.has_glyph(alias):
                        source = f'<{glyph:04x}> <{alias:04x}>'.encode()
                        target = f'<{glyph:04x}> <{char:04x}>'.encode()
                        fixed = re.sub(b'^' + source + b'$', target, fixed, flags=re.MULTILINE)
            if fixed != data:
                document.update_stream(mapping, fixed)

    @staticmethod
    def _rtl(text):
        return next((d != 'L' for d in map(bidirectional, text) if d in ('R', 'AL', 'L')), False)

    @staticmethod
    def _insert_shaped_text(page, rect, text, fontsize, color, rotation, align_right, scale_low, css, archive):
        # Validate the input before shaping. A ligature's glyph ID need not
        # correspond to any one Unicode character in the font.
        font = pymupdf.Font('helv')
        missing = {c for c in text if not c.isspace() and c not in '\u200c\u200d\u200e\u200f'
                   and not font.has_glyph(ord(c), fallback=True)}
        words, paragraphs = [], []
        for line in text.split('\n'):
            direction = 'rtl' if PdfDocument._rtl(line) else 'ltr'
            spans = []
            for word in line.split():
                spans.append(f'<span id="{len(words)}">{html.escape(word)}</span>')
                words.append(word)
            paragraphs.append(f'<p dir="{direction}">{" ".join(spans) or "<br>"}</p>')
        if not words:
            return True
        align = 'p[dir=ltr] {text-align:right}' if align_right else ''
        css += 'body,p {margin:0; padding:0; line-height:1.35} ' + align
        story = pymupdf.Story(''.join(paragraphs), user_css=css, archive=archive)
        area = rect * pymupdf.Matrix(rotation)
        with pymupdf.open() as document:
            layer = document.new_page(width=area.width, height=area.height)
            spare, scale = layer.insert_htmlbox(layer.rect, story, scale_low=scale_low)
            if spare < 0:
                return False
            # Arabic vowel marks have the Unicode script "Inherited". They
            # can be available in the chosen font but absent in generic lookup.
            if missing:
                for xref, *_ in layer.get_fonts(full=True):
                    data = document.extract_font(xref)[-1]
                    if data:
                        chosen = pymupdf.Font(fontbuffer=data)
                        missing = {c for c in missing if not chosen.has_glyph(ord(c))}
                if missing:
                    raise ValueError('Some characters in the replacement text cannot be rendered.')
            # Preserve HarfBuzz's vector glyphs, but expose the original Unicode
            # for selection. Shaping can reorder marks or collapse many letters
            # into one glyph. Follow Story's actual line breaks and advances.
            story.reset()
            story.place(layer.rect * (1 / scale))
            lines = {}

            def record(position):
                box = pymupdf.Rect(position.rect) * scale
                if position.id is not None and not box.is_empty:
                    bounds, indices = lines.setdefault(box.y0, (pymupdf.Rect(box), {}))
                    bounds.include_rect(box)
                    indices[int(position.id)] = None

            story.element_positions(record)
            if sum(len(indices) for _, indices in lines.values()) != len(words):
                raise ValueError('Some characters in the replacement text cannot be rendered.')
            stream = layer.get_contents()[-1]
            glyphs = document.xref_stream(stream)
            layer.insert_font(fontname='cour')
            size = fontsize * scale
            rgb = ' '.join(f'{((color >> shift) & 255) / 255:.6f}' for shift in (16, 8, 0))
            logical = [f'q {rgb} rg BT /cour {size:.6f} Tf']
            for box, indices in lines.values():
                line = ' '.join(words[i] for i in sorted(indices))
                y = layer.rect.height - box.y0 - 0.8 * size
                logical.extend(PdfDocument._logical_line(line, box, size, y))
            logical.append('ET Q')
            document.update_stream(stream, b'/Span <</ActualText ()>> BDC\n' + glyphs
                                   + b'\nEMC\n' + '\n'.join(logical).encode('ascii'))
            page.show_pdf_page(rect, document, 0, rotate=rotation)
            return True

    @staticmethod
    def _logical_line(line, box, size, y):
        rtl = PdfDocument._rtl(line)
        # Zero-ink spaces on a Form boundary are clipped in MuPDF.
        x = box.x1 - 0.01 if rtl else box.x0 + 0.01
        # Keep non-spacing marks with their base, including at the
        # end of a word. Each Courier space advances 0.6 em.
        clusters = []
        for char in line:
            if clusters and category(char) in ('Mn', 'Me'):
                clusters[-1] += char
            else:
                clusters.append(char)
        width = (box.width - 0.02) / (0.6 * size * len(clusters)) * (-100 if rtl else 100)
        yield f'{width:.6f} Tz 1 0 0 1 {x:.6f} {y:.6f} Tm'
        for cluster in clusters:
            code = cluster.encode('utf-16-be').hex()
            yield f'/Span <</ActualText <FEFF{code}>>> BDC ( ) Tj EMC'

    def undo(self):
        if not self._undo:
            return False
        self._redo.append(self._capture())
        self._last_replace = None
        self._restore_state(self._undo.pop())
        self._trim_history(self._redo)
        return True

    def redo(self):
        if not self._redo:
            return False
        self._undo.append(self._capture())
        self._last_replace = None
        self._restore_state(self._redo.pop())
        self._trim_history(self._undo)
        return True

    @staticmethod
    def _file_stamp(path):
        stat = path.stat()
        return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns

    def _add_searchable_text(self, document):
        font = pymupdf.Font('helv')
        for index, version in enumerate(self.page_versions):
            if not version.ocr:
                continue
            page = document[index]
            rotation = page.rotation
            # TextWriter places text in unrotated page coordinates.
            page.set_rotation(0)
            try:
                self._write_searchable_page(page, version.ocr, font)
            finally:
                page.set_rotation(rotation)

    @staticmethod
    def _write_searchable_page(page, lines, font):
        bounds = page.rect
        before = page.get_textpage()
        writers = {}
        added = []
        for line in lines:
            rect = pymupdf.Rect(line['bbox']) & bounds
            content = ' '.join(line['text'].split())
            if rect.is_empty or not content:
                continue
            expected = normalize('NFC', ''.join(content.split()))
            if expected in normalize('NFC', ''.join(page.get_textbox(rect, textpage=before).split())):
                continue
            angle = line.get('rotation', 0)
            if _needs_shaping(content):
                # The scan already contains the ink. Keep just a searchable
                # Unicode line, without adding a full font for every OCR box.
                area = rect * pymupdf.Matrix(angle)
                size = min(line['size'], area.height / 1.35)
                with pymupdf.open() as document:
                    layer = document.new_page(width=area.width, height=area.height)
                    layer.insert_font(fontname='cour')
                    commands = [f'BT 3 Tr /cour {size:.6f} Tf']
                    commands.extend(PdfDocument._logical_line(content, layer.rect, size, area.height - size))
                    commands.append('ET')
                    stream = document.get_new_xref()
                    document.update_object(stream, '<<>>')
                    document.update_stream(stream, '\n'.join(commands).encode('ascii'))
                    layer.set_contents(stream)
                    page.show_pdf_page(rect, document, 0, rotate=angle)
            else:
                if angle not in writers:
                    writers[angle] = pymupdf.TextWriter(bounds)
                box = rect * pymupdf.Matrix(angle)
                padding = min(0.15, box.width / 4, box.height / 4)
                width = font.text_length(content, fontsize=1)
                size = min(line['size'], (box.width - 2 * padding) / max(width, 1),
                           (box.height - 2 * padding) / (font.ascender - font.descender))
                writers[angle].append((box.x0 + padding, box.y0 + padding + font.ascender * size),
                                      content, font=font, fontsize=size)
            added.append((rect, expected))
        for angle, writer in writers.items():
            writer.write_text(page, morph=(pymupdf.Point(0, 0), pymupdf.Matrix(angle)), opacity=0, render_mode=3)
        after = page.get_textpage()
        for rect, expected in added:
            if expected not in normalize('NFC', ''.join(page.get_textbox(rect, textpage=after).split())):
                raise ValueError('Some recognized text could not be saved as searchable text.')

    def save_copy(self, path, *, replace_source=False, searchable=False):
        if not self.page_count:
            raise ValueError('The document has no pages.')
        target = Path(path).resolve()
        same_path = target == self.source
        replacing = replace_source and same_path and self.source.suffix.casefold() == '.pdf'
        searchable = searchable or (replacing and self.searchable_source)
        if not replacing and (same_path or (target.exists() and self.source.exists() and os.path.samefile(target, self.source))):
            raise ValueError('The original file cannot be overwritten.')
        if target.exists() and not replacing:
            raise FileExistsError('Choose a new output file; existing files cannot be overwritten.')
        fd, temp = tempfile.mkstemp(prefix='.pdf-editor-', suffix='.pdf', dir=target.parent)
        os.close(fd)
        try:
            with (pymupdf.open('pdf', self._snapshot()) if searchable else nullcontext(self.document)) as output:
                if searchable:
                    self._add_searchable_text(output)
                output.save(temp, garbage=3, deflate=True)
            with pymupdf.open(temp) as check:
                if check.is_repaired or check.page_count != self.page_count:
                    raise ValueError('The saved PDF could not be verified.')
                for page in check:
                    page.get_text()
            if replacing:
                # MuPDF can hold the original open on Windows. Keep the live document in memory before the swap.
                if self.document.name:
                    self._restore(self._snapshot())
                with open(temp, 'r+b') as staged:
                    os.fsync(staged.fileno())
                if not target.exists() or self._file_stamp(target) != self._source_stamp:
                    raise ValueError('The original PDF changed on disk. Save a copy or reopen the file.')
                os.replace(temp, target)
                self._source_stamp = self._file_stamp(target)
                self._source_revision = self._revision
                self.searchable_source = searchable
            elif os.name == 'nt':
                os.rename(temp, target)
            else:
                os.link(temp, target)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
        self._saved_revision = self._revision

    def close(self):
        self.document.close()
