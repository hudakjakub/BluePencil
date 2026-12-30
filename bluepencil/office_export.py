"""Local exports from the open PDF, including any unsaved edits."""

import re
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from unicodedata import bidirectional

import pymupdf

from .pdf_document import TEXT_DICT


def _set_properties(output):
    # Neither the template author's identity nor the original PDF metadata
    # belongs in a new export.
    props = output.core_properties
    props.author = props.comments = props.last_modified_by = ''
    props.created = props.modified = datetime.now(timezone.utc)


def _render(page, rect):
    # Keep unusually large engineering drawings and posters bounded in memory.
    scale = min(3, 3072 / max(rect.width, rect.height))
    image = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=rect, alpha=False)
    return BytesIO(image.tobytes('png'))


def _fit(rect, width, height):
    scale = min(width / rect.width, height / rect.height)
    return max(1, round(rect.width * scale)), max(1, round(rect.height * scale))


def export_slides(document: pymupdf.Document, destination: Path):
    """Keep the rendered appearance of each page on one PowerPoint slide."""
    from pptx import Presentation
    from pptx.util import Pt

    if not document.page_count:
        raise ValueError('The document has no pages.')
    deck = Presentation()
    _set_properties(deck)
    first = document[0].rect
    # PowerPoint accepts slide dimensions between 1 and 56 inches.
    scale = min(56 * 72 / max(first.width, first.height), max(1, 72 / min(first.width, first.height)))
    deck.slide_width = Pt(max(72, first.width * scale))
    deck.slide_height = Pt(max(72, first.height * scale))
    blank = deck.slide_layouts[6]
    for page in document:
        slide = deck.slides.add_slide(blank)
        width, height = _fit(page.rect, deck.slide_width, deck.slide_height)
        left, top = (deck.slide_width - width) // 2, (deck.slide_height - height) // 2
        slide.shapes.add_picture(_render(page, page.rect), left, top, width, height)
    deck.save(destination)


def _overpainted_text(page):
    # Word reflows pictures and text separately. If a later fill obscures
    # earlier text, rendering the page avoids revealing it during reflow.
    covers = []
    for kind, box in reversed(page.get_bboxlog()):
        if kind in ('fill-image', 'fill-path', 'fill-shade'):
            covers.append(pymupdf.Rect(box))
        elif kind in ('fill-text', 'stroke-text') and any(c.intersects(box) for c in covers):
            return True
    return False


def _word_blocks(page):
    """Read visible text blocks and image regions in page order, respecting rotation."""
    blocks = []
    flags = TEXT_DICT & ~pymupdf.TEXT_PRESERVE_LIGATURES
    for block in page.get_text('dict', flags=flags)['blocks']:
        lines = []
        for line in block.get('lines', ()):
            spans = [s for s in line['spans'] if s.get('alpha', 255)]
            if any(s['text'].strip() for s in spans):
                lines.append(spans)
        if lines:
            blocks.append((pymupdf.Rect(block['bbox']) * page.rotation_matrix, lines))
    if not blocks or _overpainted_text(page):
        # A scan, drawing or blank page still needs a page of its own.
        return [(page.rect, None)]
    seen = set()
    for image in page.get_image_info():
        rect = pymupdf.Rect(image['bbox']) * page.rotation_matrix & page.rect
        if not rect.is_empty and tuple(rect) not in seen:
            seen.add(tuple(rect))
            blocks.append((rect, None))
    return sorted(blocks, key=lambda item: (item[0].y0, item[0].x0))


def _word_text(paragraph, spans):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt, RGBColor

    for span in spans:
        # PDF strings can contain control characters forbidden in XML.
        text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]', '', span['text'])
        run = paragraph.add_run(text)
        flags = span['flags']
        run.bold = bool(flags & pymupdf.TEXT_FONT_BOLD)
        run.italic = bool(flags & pymupdf.TEXT_FONT_ITALIC)
        run.font.superscript = bool(flags & pymupdf.TEXT_FONT_SUPERSCRIPT)
        run.font.size = Pt(min(1638, max(1, span['size'])))
        if flags & pymupdf.TEXT_FONT_MONOSPACED:
            run.font.name = 'Consolas'
        elif flags & pymupdf.TEXT_FONT_SERIFED:
            run.font.name = 'Times New Roman'
        else:
            run.font.name = 'Arial'
        if any(bidirectional(char) in ('R', 'AL') for char in text):
            run.font.rtl = True
            paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        color = span['color'].to_bytes(3, 'big')
        # The source background is absent in Word. Keep pale titles readable.
        if min(color) < 210:
            run.font.color.rgb = RGBColor(*color)


def export_word(document: pymupdf.Document, destination: Path):
    """Create editable Word paragraphs and inline pictures, in page order."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt

    if not document.page_count:
        raise ValueError('The document has no pages.')
    word = Document()
    _set_properties(word)
    section = word.sections[0]
    if document[0].rect.width > document[0].rect.height:
        section.page_width, section.page_height = section.page_height, section.page_width
    section.left_margin = section.right_margin = Pt(24)
    section.top_margin = section.bottom_margin = Pt(24)
    content_width = section.page_width - section.left_margin - section.right_margin
    content_height = section.page_height - section.top_margin - section.bottom_margin - Pt(12)
    for page in document:
        for index, (rect, lines) in enumerate(_word_blocks(page)):
            paragraph = word.add_paragraph()
            fmt = paragraph.paragraph_format
            fmt.page_break_before = page.number > 0 and index == 0
            fmt.line_spacing = 1
            fmt.space_after = Pt(2)
            if lines is not None:
                for number, spans in enumerate(lines):
                    if number:
                        paragraph.add_run().add_break()
                    _word_text(paragraph, spans)
            else:
                # Render the visible crop, so masked or cropped pixels from the
                # original compressed image are not embedded in the DOCX.
                width, height = _fit(rect, min(content_width, Pt(rect.width)), content_height)
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                paragraph.add_run().add_picture(_render(page, rect), width, height)
    word.save(destination)
