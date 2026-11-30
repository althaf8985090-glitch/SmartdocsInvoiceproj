"""Decide whether uploaded bytes are one acceptable invoice file.

The filename and the browser-supplied type are not evidence. PDF page counts
come from PDFium so a truncated or corrupt PDF is rejected before it is stored.
PNG and JPEG files are one page each
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass

import pypdfium2 as pdfium
from pypdfium2 import PdfiumError

from app.services.documents.pdf_lock import pdfium_call
from app.services.errors import TooManyPages, UnreadableDocument, UnsupportedFileType

logger = logging.getLogger(__name__)

_PNG = b"\x89PNG\r\n\x1a\n"
_JPEG = b"\xff\xd8\xff"
_PDF = b"%PDF-"


@dataclass(frozen=True)
class InspectedFile:
    """A file that passed the type, parse, and page checks.

    Attributes:
        mime_type: Detected content type.
        page_count: PDF page count, or 1 for an image.
        sha256: Lower-case hex digest of the exact bytes that will be stored.
        size_bytes: Length of those bytes.
    """

    mime_type: str
    page_count: int
    sha256: str
    size_bytes: int


def inspect_invoice_bytes(data: bytes, *, max_pages: int) -> InspectedFile:
    """Accept one PDF, PNG, or JPEG within the page limit.

    Args:
        data: The complete upload. The caller already enforced the byte limit.
        max_pages: Configured page limit from system settings.

    Returns:
        The detected type, page count, and hash.

    Raises:
        UnsupportedFileType: The leading bytes are not a supported invoice type.
        UnreadableDocument: The type is recognised but the file does not parse.
        TooManyPages: A readable PDF exceeds the page limit.
    """
    mime_type, page_count = _detect(data, max_pages=max_pages)
    return InspectedFile(
        mime_type=mime_type,
        page_count=page_count,
        sha256=hashlib.sha256(data).hexdigest(),
        size_bytes=len(data),
    )


def display_filename(raw: str | None) -> str:
    """Return a display name that cannot be used as a path.

    The stored file uses a generated key. This text is only shown to the
    person who is allowed to see the invoice.

    Args:
        raw: The filename supplied with the upload, which may contain directories.

    Returns:
        A single path segment with no parent-directory reference.
    """
    text = (raw or "").replace("\\", "/").split("/")[-1]
    cleaned = [char if char.isprintable() and char not in '<>:"|?*' else "_" for char in text]
    name = "".join(cleaned).strip(" .")
    if not name or name in {".", ".."} or ".." in name:
        return "invoice"
    return name[:180]


def _detect(data: bytes, *, max_pages: int) -> tuple[str, int]:
    """Return the mime type and page count for supported bytes."""
    if data.startswith(_PDF):
        return "application/pdf", _pdf_pages(data, max_pages=max_pages)
    if data.startswith(_PNG):
        _require_png(data)
        return "image/png", 1
    if data.startswith(_JPEG):
        _require_jpeg(data)
        return "image/jpeg", 1
    raise UnsupportedFileType()


def _pdf_pages(data: bytes, *, max_pages: int) -> int:
    """Count PDF pages with PDFium and refuse a document over the limit."""
    try:
        with pdfium_call():
            document = pdfium.PdfDocument(data)
            try:
                count = len(document)
            finally:
                document.close()
    except PdfiumError as exc:
        logger.warning("A PDF did not open: %s", exc)
        raise UnreadableDocument() from exc
    if count < 1:
        raise UnreadableDocument()
    if count > max_pages:
        raise TooManyPages()
    return count


def _require_png(data: bytes) -> None:
    """Reject a PNG that does not contain a complete image header and ending."""
    if len(data) < 24 or data[12:16] != b"IHDR" or int.from_bytes(data[8:12], "big") != 13:
        raise UnreadableDocument()
    if not data.endswith(b"IEND\xaeB`\x82") and b"IEND" not in data:
        raise UnreadableDocument()


def _require_jpeg(data: bytes) -> None:
    """Reject a JPEG that has no end-of-image marker."""
    if b"\xff\xd9" not in data[2:]:
        raise UnreadableDocument()
