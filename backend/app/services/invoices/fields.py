"""Reviewed fields for the invoice page.

The badge is derived from the stored value, the stored confidence, and open
findings. It is not a human approval and it does not change the workflow.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from bson.decimal128 import Decimal128

from app.core.database import AppDatabase
from app.core.money import money_from_bson
from app.models.identity import User
from app.services.extraction.jobs import reuse_same_file
from app.services.invoices.workflow import _scoped_invoice
from app.services.validation.engine import omitted_extracted_amounts, refresh_review_checks
from app.services.validation.rules import ABSENT_AS_ZERO

_CONFIDENCE_KEYS = {
    "supplier_name_reviewed": "supplier_name",
    "supplier_tax_number_reviewed": "supplier_tax_number",
    "invoice_number_raw": "invoice_number_raw",
    "invoice_date_raw": "invoice_date_raw",
    "due_date": "due_date",
    "currency": "currency",
    "po_reference_raw": "po_reference_raw",
    "subtotal": "subtotal",
    "tax_total": "tax_total",
    "grand_total": "grand_total",
}
_FINDING_TARGETS = {
    "supplier": ("supplier_name_reviewed",),
    "invoice_number": ("invoice_number_raw",),
    "invoice_date": ("invoice_date_raw",),
    "invoice_type": ("invoice_type",),
    "due_date": ("due_date",),
    "place_of_supply": ("place_of_supply",),
    "reverse_charge": ("reverse_charge",),
    "currency": ("currency",),
    "po_reference": ("po_reference_raw",),
    "supplier_address": ("supplier_address",),
    "supplier_state": ("supplier_state",),
    "supplier_phone": ("supplier_phone",),
    "supplier_email": ("supplier_email",),
    "supplier_gstin": ("supplier_tax_number_reviewed",),
    "customer_name": ("customer_name",),
    "customer_billing_address": ("customer_billing_address",),
    "customer_shipping_address": ("customer_shipping_address",),
    "customer_gstin": ("customer_gstin",),
    "customer_state": ("customer_state",),
    "tax_treatment": ("tax_treatment",),
    "subtotal": ("subtotal",),
    "taxable_amount": ("taxable_amount",),
    "tax_total": ("tax_total",),
    "grand_total": ("grand_total",),
    "amount_in_words": ("amount_in_words",),
    "payment_terms": ("payment_terms",),
    "payment_status": ("payment_status",),
    "payment_method": ("payment_method",),
    "line_total": ("line_total",),
    "line": ("line_description", "line_hsn", "line_total"),
}
_ZERO_WHEN_BLANK = frozenset({"cgst_amount", "sgst_amount", "igst_amount"})
_IDENTITY_FIELDS = (
    ("invoice_number_raw", "Invoice number"),
    ("invoice_date_raw", "Invoice date"),
    ("invoice_type", "Invoice type"),
    ("due_date", "Due date"),
    ("place_of_supply", "Place of supply"),
    ("reverse_charge", "Reverse charge"),
    ("supplier_name_reviewed", "Supplier"),
    ("supplier_tax_number_reviewed", "Supplier GSTIN"),
    ("supplier_address", "Supplier address"),
    ("supplier_state", "Supplier state"),
    ("supplier_phone", "Supplier phone"),
    ("supplier_email", "Supplier email"),
    ("customer_name", "Customer name"),
    ("customer_gstin", "Customer GSTIN"),
    ("customer_billing_address", "Billing address"),
    ("customer_shipping_address", "Shipping address"),
    ("customer_state", "Customer state"),
    ("currency", "Currency"),
    ("po_reference_raw", "Purchase order"),
)
_TOTAL_FIELDS = (
    ("subtotal", "Subtotal (without GST)"),
    ("discount_amount", "Total discount"),
    ("taxable_amount", "Total taxable amount"),
    ("cgst_amount", "CGST"),
    ("sgst_amount", "SGST"),
    ("igst_amount", "IGST"),
    ("tax_total", "Total GST"),
    ("additional_charges", "Additional charges"),
    ("grand_total", "Grand total"),
    ("amount_in_words", "Amount in words"),
    ("payment_terms", "Payment terms"),
    ("payment_status", "Payment status"),
    ("payment_method", "Payment method"),
)
_LINE_PARTS = (
    ("description", "description", "Line {index} item"),
    ("hsn", "hsn_sac", "Line {index} HSN/SAC"),
    ("quantity", "quantity", "Line {index} quantity"),
    ("unit", "unit", "Line {index} unit"),
    ("rate", "unit_price", "Line {index} rate"),
    ("discount", "discount", "Line {index} discount"),
    ("taxable", "taxable_value", "Line {index} taxable value"),
    ("gst_rate", "gst_rate", "Line {index} GST rate"),
    ("gst", "gst_amount", "Line {index} GST amount"),
    ("cgst", "cgst", "Line {index} CGST"),
    ("sgst", "sgst", "Line {index} SGST"),
    ("igst", "igst", "Line {index} IGST"),
    ("total", "line_total", "Line {index} total"),
)
_ROW_PARTS = ("description", "hsn", "quantity", "unit", "rate", "discount", "taxable", "total")
_TAX_PARTS = ("gst_rate", "gst")


def field_reasons(
    value: str | None,
    confidence: str | None,
    findings: list[str],
    *,
    flagged: bool,
    excused: bool = False,
) -> list[str]:
    """Return the sentences that make a field need another look.

    An open check uses its stored sentence. A low score and a blank value are
    named only when no check already explains the field.

    Args:
        value: Reviewed text.
        confidence: Stored extraction confidence, when this field is scored.
        findings: Open blocking or warning sentences that name this field.
        flagged: True when one of those checks names the field.
        excused: True when the clerk confirmed that this value is absent.

    Returns:
        The reasons, in the order a person should read them. Empty means the
        stored checks did not flag the field.
    """
    if excused and not flagged:
        return []
    reasons = [sentence for sentence in findings if sentence]
    if not reasons and confidence == "low":
        reasons.append("The extraction confidence is low.")
    elif not reasons and confidence == "unknown":
        reasons.append("The extraction did not score this field.")
    if not reasons and (value is None or value == ""):
        reasons.append("Not extracted.")
    if not reasons and flagged:
        reasons.append("An open check still names this field.")
    return reasons


def field_badge(
    value: str | None,
    confidence: str | None,
    flagged: bool,
    excused: bool = False,
) -> str:
    """Return the review badge for one stored field.

    Args:
        value: Reviewed text. An empty string is treated as missing.
        confidence: Stored extraction confidence, when this field is scored.
        flagged: True when an open blocking or warning finding names the field.
        excused: True when the clerk confirmed that this value is absent.

    Returns:
        `needs_verification` or `verified`. Verified means the checks above
        did not flag the field. It is not an approval.
    """
    if excused and not flagged:
        return "verified"
    if flagged or confidence in {"low", "unknown"}:
        return "needs_verification"
    if value is None or value == "":
        return "needs_verification"
    return "verified"


def list_review_fields(database: AppDatabase, user: User, invoice_id: UUID) -> dict[str, object]:
    """Return the reviewed fields and their badges for one visible invoice.

    Args:
        database: MongoDB database.
        user: Signed-in account.
        invoice_id: Invoice being reviewed.

    Returns:
        Whether extraction has finished, whether this person may edit, whether
        the fields were copied from an earlier upload of the same file, and
        one row per reviewed field. Amounts are decimal strings.

    Raises:
        InvoiceNotFound: The invoice is missing or outside the caller's scope.
    """
    row = _scoped_invoice(database, user, invoice_id)
    status = str(row.get("workflow_status"))
    ready = status not in {"UPLOADED", "PROCESSING"}
    editable = str(row.get("uploaded_by")) == str(user.id) and status in {
        "PENDING_REVIEW",
        "RETURNED_FOR_CORRECTION",
    }
    if not ready:
        return {
            "ready": False,
            "editable": False,
            "reused_file": False,
            "items": [],
            "lines": [],
            "line_summary": None,
        }
    reuse_same_file(database, invoice_id)
    refresh_review_checks(database, invoice_id)
    row = _scoped_invoice(database, user, invoice_id)
    status = str(row.get("workflow_status"))
    editable = str(row.get("uploaded_by")) == str(user.id) and status in {
        "PENDING_REVIEW",
        "RETURNED_FOR_CORRECTION",
    }
    findings = _open_findings(database, invoice_id)
    absences = _absences(row)
    confidence = row.get("field_confidence")
    scores = confidence if isinstance(confidence, dict) else {}
    omitted = omitted_extracted_amounts(database, invoice_id)
    items = [
        _header_field(row, scores, findings, name, label, omitted, absences)
        for name, label in _IDENTITY_FIELDS
    ]
    lines = _line_table(database, invoice_id, row, findings, absences)
    items.extend(
        _header_field(row, scores, findings, name, label, omitted, absences)
        for name, label in _TOTAL_FIELDS
    )
    return {
        "ready": True,
        "editable": editable,
        "reused_file": _copied_from_same_file(database, invoice_id),
        "tax_total_approved": bool(row.get("tax_total_approved")),
        "grand_total_approved": bool(row.get("grand_total_approved")),
        "supplier_gstin_approved": bool(row.get("supplier_gstin_approved")),
        "customer_gstin_approved": bool(row.get("customer_gstin_approved")),
        "items": items,
        "lines": lines,
        "line_summary": _line_summary(lines, _text(row.get("grand_total"))),
        "supplier_approval": _supplier_approval(database, row),
    }


def _copied_from_same_file(database: AppDatabase, invoice_id: UUID) -> bool:
    """Return whether the current extraction was copied from an earlier upload."""
    current = database.extraction_results.find_one(
        {"invoice_id": str(invoice_id), "is_current": True, "status": "succeeded"},
        {"extraction_json.reused_from_same_file": 1},
    )
    payload = {} if current is None else current.get("extraction_json", {})
    return bool(isinstance(payload, dict) and payload.get("reused_from_same_file"))


def _open_findings(database: AppDatabase, invoice_id: UUID) -> dict[str, list[str]]:
    """Map each reviewed field to the open check sentences that name it."""
    grouped: dict[str, list[str]] = {}
    rows = database.validation_results.find(
        {"invoice_id": str(invoice_id), "resolution_status": "open"}
    )
    for item in rows:
        if item.get("severity") not in {"BLOCKING", "WARNING"}:
            continue
        sentence = str(item.get("message") or "").strip()
        for name in _FINDING_TARGETS.get(str(item.get("field_name") or ""), ()):
            messages = grouped.setdefault(name, [])
            if sentence and sentence not in messages:
                messages.append(sentence)
    return grouped


def _header_field(
    row: dict[str, object],
    scores: dict[str, object],
    findings: dict[str, list[str]],
    name: str,
    label: str,
    omitted: frozenset[str],
    absences: set[str],
) -> dict[str, object]:
    """Build one header field from the reviewed invoice."""
    value = _text(row.get(name))
    confidence = scores.get(_CONFIDENCE_KEYS.get(name, ""))
    if name in ABSENT_AS_ZERO and name in omitted:
        value = "0.00" if value is None else value
        confidence = None
    if name in _ZERO_WHEN_BLANK and not value:
        value = "0.00"
        confidence = None
    return _field(
        name,
        label,
        value,
        confidence,
        name in findings,
        findings.get(name, []),
        absences,
    )


def _line_table(
    database: AppDatabase,
    invoice_id: UUID,
    invoice: dict[str, object],
    findings: dict[str, list[str]],
    absences: set[str],
) -> list[dict[str, object]]:
    """Return one row per line for the editable table.

    Header cards stay separate. A GST amount printed only as CGST, SGST, and
    IGST is shown as their sum. A blank discount is shown as zero. Neither
    display writes the extraction.
    """
    rows = list(
        database.invoice_line_items.find({"invoice_id": str(invoice_id), "removed_at": None}).sort(
            "line_number", 1
        )
    )
    split = _tax_split(invoice)
    untaxed = str(invoice.get("invoice_type") or "") in {"bill_of_supply", "non_gst"}
    table: list[dict[str, object]] = []
    for index, line in enumerate(rows, start=1):
        score = line.get("confidence") if isinstance(line.get("confidence"), str) else None
        cells: dict[str, object] = {}
        for suffix, column, label in _LINE_PARTS:
            name = f"line_{suffix}" if index == 1 else f"line_{index}_{suffix}"
            value = _gst_text(line) if suffix == "gst" else _text(line.get(column))
            if suffix in {"discount", "gst"} and not value:
                value = "0.00"
            reasons = list(findings.get(name, []))
            flagged = name in findings or (index == 1 and f"line_{suffix}" in findings)
            if suffix == "total" and "line_total" in findings:
                flagged = True
                reasons.extend(findings.get("line_total", []))
            cells[suffix] = _field(
                name,
                label.format(index=index),
                value,
                score if suffix == "total" else None,
                flagged,
                reasons,
                absences,
            )
        watched = list(_ROW_PARTS)
        if not untaxed:
            watched.extend(_TAX_PARTS)
            if split == "cgst_sgst":
                watched.extend(("cgst", "sgst"))
            elif split == "igst":
                watched.append("igst")
        status = "verified"
        for suffix in watched:
            cell = cells[suffix]
            if isinstance(cell, dict) and cell.get("badge") != "verified":
                status = "needs_verification"
                break
        table.append({"number": index, "status": status, "tax_split": split, "cells": cells})
    return table


def _tax_split(invoice: dict[str, object]) -> str:
    """Return which GST split the two states select."""
    supplier = _text(invoice.get("supplier_state"))
    place = _text(invoice.get("place_of_supply"))
    if not supplier or not place:
        return "unsplit"
    if supplier.casefold() == place.casefold():
        return "cgst_sgst"
    return "igst"


def _gst_text(line: dict[str, object]) -> str | None:
    """Return the GST amount, or the sum of a stored split."""
    stored = _text(line.get("gst_amount"))
    if stored:
        return stored
    parts: list[Decimal] = []
    for name in ("cgst", "sgst", "igst"):
        text = _text(line.get(name))
        if text:
            parts.append(Decimal(text))
    if not parts:
        return None
    return format(sum(parts, Decimal("0")), "f")


def _supplier_approval(database: AppDatabase, row: dict[str, object]) -> dict[str, str | None]:
    """Return the matched supplier's approval limit for this invoice.

    The supplier picker still omits the limit. Only the supplier already
    matched to this invoice is shown.
    """
    supplier_id = row.get("supplier_id")
    empty = {"amount": None, "currency": None}
    if not isinstance(supplier_id, str) or not supplier_id:
        return empty
    supplier = database.suppliers.find_one({"_id": supplier_id})
    if supplier is None:
        return empty
    amount = supplier.get("approval_threshold")
    currency = supplier.get("threshold_currency")
    if not isinstance(amount, Decimal128) or not isinstance(currency, str) or not currency:
        return empty
    return {"amount": format(money_from_bson(amount), "f"), "currency": currency}


def _line_summary(lines: list[dict[str, object]], grand_total: str | None) -> dict[str, object]:
    """Sum each line column only when every line has that value."""
    return {
        "count": len(lines),
        "quantity": _sum_cell(lines, "quantity"),
        "rate": _sum_cell(lines, "rate"),
        "discount": _sum_cell(lines, "discount"),
        "gst": _sum_cell(lines, "gst"),
        "line_total": _sum_cell(lines, "total"),
        "invoice_total": grand_total,
    }


def _sum_cell(lines: list[dict[str, object]], suffix: str) -> str | None:
    """Add one column. A blank cell leaves the total unstated."""
    if not lines:
        return None
    total = Decimal("0")
    for line in lines:
        cells = line.get("cells")
        if not isinstance(cells, dict):
            return None
        cell = cells.get(suffix)
        value = cell.get("value") if isinstance(cell, dict) else None
        if not isinstance(value, str) or not value:
            return None
        total += Decimal(value)
    return format(total, "f")


def _field(
    name: str,
    label: str,
    value: str | None,
    confidence: object,
    flagged: bool,
    findings: list[str],
    absences: set[str] | None = None,
    *,
    editable_name: bool = True,
) -> dict[str, object]:
    """Build one public field row. Extra lines are shown but not editable names.

    A purchase order that no check names is shown as checked. When the
    supplier requires one, the open check names the field.
    """
    score = confidence if isinstance(confidence, str) else None
    excused = _excused(name, absences or set())
    if name == "po_reference_raw" and not flagged:
        return {
            "name": name,
            "label": label,
            "value": value,
            "badge": "verified",
            "reasons": [],
            "correctable": editable_name and name in _correctable_names(),
            "absence": None,
        }
    return {
        "name": name,
        "label": label,
        "value": value,
        "badge": field_badge(value, score, flagged, excused),
        "reasons": field_reasons(value, score, findings, flagged=flagged, excused=excused),
        "correctable": editable_name and name in _correctable_names(),
        "absence": _absence_kind(name) if excused else None,
    }


def _correctable_names() -> frozenset[str]:
    """Names the correction endpoint already accepts."""
    header = {name for name, _label in (*_IDENTITY_FIELDS, *_TOTAL_FIELDS)}
    lines = {f"line_{suffix}" for suffix, _column, _label in _LINE_PARTS}
    lines.update(
        f"line_{index}_{suffix}"
        for index in range(2, 21)
        for suffix, _column, _label in _LINE_PARTS
    )
    return frozenset(header | lines)


def _absences(row: dict[str, object]) -> set[str]:
    """Return the confirmed absences stored on the invoice."""
    raw = row.get("accepted_absences")
    if not isinstance(raw, list):
        return set()
    return {str(item) for item in raw if item}


def _stored_absence(name: str) -> str:
    """Return the stored absence key for a review field name."""
    if name == "supplier_tax_number_reviewed":
        return "supplier_gstin"
    if name.startswith("line_") and not name[5:6].isdigit():
        return f"line_1_{name[5:]}"
    return name


def _excused(name: str, absences: set[str]) -> bool:
    """Return whether this field was confirmed absent."""
    return _stored_absence(name) in absences


def _absence_kind(name: str) -> str:
    """Return how the clerk confirmed the absence, for the review screen."""
    key = _stored_absence(name)
    if key == "supplier_gstin":
        return "unregistered"
    if key in {
        "supplier_phone",
        "supplier_email",
        "due_date",
        "amount_in_words",
        "payment_terms",
        "customer_gstin",
        "customer_billing_address",
        "customer_shipping_address",
        "customer_state",
    }:
        return "left_blank"
    return "not_applicable"


def _text(value: object) -> str | None:
    """Render a stored value as text. Money stays a decimal string."""
    if value is None:
        return None
    if isinstance(value, Decimal128):
        return format(money_from_bson(value), "f")
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    return text or None
