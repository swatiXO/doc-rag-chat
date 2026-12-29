"""Text from PDF, Word and plain-text files, as (page number, text) pairs.

PDF pages with almost no text layer are rendered and read with Tesseract.
"""
import io
import logging

from django.conf import settings

logger = logging.getLogger(__name__)
MIN_TEXT_CHARS = 30


class ExtractionError(Exception):
    """A message that is safe to show to the user."""


def extract(data: bytes, extension: str):
    reader = {".pdf": _pdf, ".docx": _docx, ".txt": _txt}.get(extension)
    if reader is None:
        raise ExtractionError("Only PDF, DOCX and TXT files are supported.")
    try:
        pages = reader(data)
    except ExtractionError:
        raise
    except Exception as exc:
        logger.warning("Could not read %s file: %s", extension, exc)
        raise ExtractionError("This file could not be read. It may be damaged or password-protected.") from exc
    pages = [(n, text.strip()) for n, text in pages if text.strip()]
    if not pages:
        raise ExtractionError("No readable text was found in this file.")
    return pages


def _pdf(data):
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    if len(reader.pages) > settings.MAX_PAGES:
        raise ExtractionError(f"PDFs can have at most {settings.MAX_PAGES} pages.")
    pages, scanned = [], []
    for number, page in enumerate(reader.pages, 1):
        text = page.extract_text() or ""
        if len(text.strip()) < MIN_TEXT_CHARS:
            scanned.append(number)
        pages.append([number, text])
    if len(scanned) > settings.MAX_OCR_PAGES:
        raise ExtractionError(f"At most {settings.MAX_OCR_PAGES} scanned pages can be read per file.")
    for number in scanned:
        ocr = _ocr(data, number)
        if len(ocr.strip()) > len(pages[number - 1][1].strip()):
            pages[number - 1][1] = ocr
    return pages


def _ocr(data, number):
    import pypdfium2
    import pytesseract

    document = pypdfium2.PdfDocument(data)
    try:
        image = document[number - 1].render(scale=300 / 72).to_pil()
        return pytesseract.image_to_string(image, lang=settings.OCR_LANGS)
    except (pytesseract.TesseractNotFoundError, pytesseract.TesseractError) as exc:
        logger.warning("OCR skipped on page %s: %s", number, exc)
        return ""
    finally:
        document.close()


def _docx(data):
    from docx import Document
    from docx.table import Table

    document = Document(io.BytesIO(data))
    lines = []
    for block in document.iter_inner_content():   # paragraphs and tables, in reading order
        if isinstance(block, Table):
            lines += [" | ".join(cell.text.strip() for cell in row.cells) for row in block.rows]
        else:
            lines.append(block.text)
    return [(None, "\n".join(lines))]   # Word files store no fixed page numbers


def _txt(data):
    return [(None, data.decode("utf-8-sig"))]
