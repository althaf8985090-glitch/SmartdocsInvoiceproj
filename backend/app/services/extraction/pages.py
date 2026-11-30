"""Read embedded PDF text and rasterise pages that need OCR.

pdfplumber reads embedded text. PDFium renders a page image. Tesseract is
used only when the program is installed. A missing program is a retryable
failure, not a switch to a cloud model. sets the text minimum.
"""

from __future__ import annotations

import io
import shutil
from dataclasses import dataclass

import pdfplumber
import pypdfium2 as pdfium
from pypdfium2 import PdfiumError

from app.services.documents.pdf_lock import pdfium_call
from app.services.errors import UnreadableDocument

_TEXT_MINIMUM = 20


@dataclass(frozen=True)
class PageContent:
    """Text from one page and where it came from.

    Attributes:
        number: Page number starting at 1.
        text: Embedded text, OCR text, or an empty string.
        source: `embedded` or `ocr`. `needs_ocr` means the page is not ready.
    """

    number: int
    text: str
    source: str


def usable_embedded_text(text: str) -> bool:
    """Return whether a page has enough real characters to skip OCR.

    Args:
        text: Text returned by the PDF reader.

    Returns:
        True when the page contains at least 20 letters or digits.
    """
    return sum(character.isalnum() for character in text) >= _TEXT_MINIMUM


def read_pages(data: bytes, mime_type: str) -> list[PageContent]:
    """Return one entry per page. Images and sparse PDF pages need OCR.

    Args:
        data: Stored invoice bytes.
        mime_type: Detected type from intake.

    Returns:
        Page text in order.

    Raises:
        UnreadableDocument: A PDF page cannot be opened.
    """
    if mime_type == "application/pdf":
        return _pdf_pages(data)
    return [PageContent(number=1, text="", source="needs_ocr")]


def render_page_image(data: bytes, page_number: int):
    """Rasterise one PDF page for OCR.

    Args:
        data: PDF bytes.
        page_number: Page number starting at 1.

    Returns:
        A Pillow image.

    Raises:
        UnreadableDocument: The page cannot be rendered.
    """
    try:
        with pdfium_call():
            document = pdfium.PdfDocument(data)
            try:
                bitmap = document[page_number - 1].render(scale=2)
                return bitmap.to_pil()
            finally:
                document.close()
    except (PdfiumError, IndexError) as exc:
        raise UnreadableDocument() from exc


def render_page_png(data: bytes, page_number: int) -> bytes:
    """Return one PDF page as a PNG, without a viewer toolbar.

    Args:
        data: PDF bytes.
        page_number: Page number starting at 1.

    Returns:
        PNG bytes of that page.

    Raises:
        UnreadableDocument: The page cannot be rendered.
    """
    buffer = io.BytesIO()
    render_page_image(data, page_number).save(buffer, format="PNG")
    return buffer.getvalue()


def ocr_program_available() -> bool:
    """Return whether the Tesseract program is on PATH."""
    return shutil.which("tesseract") is not None


def recognise_image(image: object) -> str:
    """Read one page image with the local Tesseract program.

    Args:
        image: Pillow image from `render_page_image` or an uploaded image.

    Returns:
        Recognised text, which may be empty.

    Raises:
        RuntimeError: The Tesseract program is not installed.
    """
    if not ocr_program_available():
        raise RuntimeError("tesseract is not installed")
    import pytesseract

    return str(pytesseract.image_to_string(image, lang="eng"))


def _pdf_pages(data: bytes) -> list[PageContent]:
    """Read embedded text from each PDF page."""
    try:
        with pdfplumber.open(io.BytesIO(data)) as document:
            pages = []
            for number, page in enumerate(document.pages, start=1):
                text = page.extract_text() or ""
                source = "embedded" if usable_embedded_text(text) else "needs_ocr"
                pages.append(PageContent(number=number, text=text, source=source))
    except Exception as exc:
        raise UnreadableDocument() from exc
    if not pages:
        raise UnreadableDocument()
    return pages
