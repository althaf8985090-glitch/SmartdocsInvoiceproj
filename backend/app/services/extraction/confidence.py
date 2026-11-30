"""Apply the confidence caps from the architecture.

`high` requires the value to appear in the page text. Text that came from OCR
cannot stay at `high`. A model self-score cannot raise a value to `high`.
"""

from __future__ import annotations

from app.services.extraction.pages import PageContent
from app.services.extraction.schema import StructuredExtractionResult

_IMPORTANT = (
    "supplier_name",
    "supplier_tax_number",
    "invoice_number_raw",
    "invoice_date_raw",
    "due_date",
    "currency",
    "po_reference_raw",
    "tax_total",
    "grand_total",
)


def cap_confidence(
    result: StructuredExtractionResult,
    pages: list[PageContent],
) -> StructuredExtractionResult:
    """Lower confidence that the page text does not support.

    Args:
        result: Provider output before the cap.
        pages: Text actually read from the document.

    Returns:
        A copy with capped field and line confidence.
    """
    confidence = dict(result.field_confidence)
    for name in _IMPORTANT:
        value = getattr(result, name)
        stated = confidence.get(name, "unknown")
        confidence[name] = _cap(stated, None if value is None else str(value), pages)
    lines = [
        line.model_copy(update={"confidence": _cap(line.confidence, line.line_total, pages)})
        for line in result.lines
    ]
    return result.model_copy(update={"field_confidence": confidence, "lines": lines})


def _cap(stated: str, value: str | None, pages: list[PageContent]) -> str:
    """Return the stored confidence for one value."""
    if stated != "high":
        return stated
    if not value:
        return "medium"
    needle = value.casefold()
    holders = [
        page for page in pages if needle in page.text.casefold() and page.source != "needs_ocr"
    ]
    if not holders:
        return "medium"
    if all(page.source == "ocr" for page in holders):
        return "medium"
    return "high"
