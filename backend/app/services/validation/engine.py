"""Load one invoice, run the rules, and store the new findings.

Acknowledgements do not carry forward. A new run marks older open findings
superseded. Duplicate rows keep the other invoice id for an administrator.
A clerk response must not copy that id into the message.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

from bson.decimal128 import Decimal128

from app.core.database import AppDatabase
from app.core.ids import uuid7
from app.core.money import money_from_bson, money_to_bson
from app.core.normalise import normalise_supplier_name
from app.services.validation.rules import (
    Finding,
    ReviewedInvoice,
    ReviewedLine,
    derive_status,
    evaluate_invoice,
    gstin_shape,
    normalise_number,
    parse_invoice_date,
    zero_when_absent,
)

_BLOCKING_WORKFLOWS = {"APPROVED", "PENDING_APPROVAL"}
_IGNORED_WORKFLOWS = {"REJECTED"}
_SCORED_FIELDS = (
    "supplier_name",
    "supplier_tax_number",
    "invoice_number_raw",
    "invoice_date_raw",
    "currency",
    "subtotal",
    "tax_total",
    "grand_total",
    "lines",
)
_CONFIDENCE_LABELS = {
    "supplier_name": "Supplier",
    "supplier_tax_number": "Tax number",
    "invoice_number_raw": "Invoice number",
    "invoice_date_raw": "Invoice date",
    "currency": "Currency",
    "subtotal": "Subtotal",
    "tax_total": "Tax",
    "grand_total": "Total",
    "lines": "Line total",
}
_LEAVE_STORED = {"APPROVED", "UPLOADED", "PROCESSING"}


def write_validation(database: AppDatabase, invoice_id: UUID, *, today: date | None = None) -> str:
    """Revalidate one invoice and return the derived status.

    Args:
        database: MongoDB database. Uses the current transaction when one is open.
        invoice_id: Invoice to check.
        today: Fixed day for tests. The default is the current UTC date.

    Returns:
        BLOCKED, NEEDS_REVIEW, or SAFE_TO_APPROVE.
    """
    row = database.invoices.find_one({"_id": str(invoice_id)})
    if row is None:
        return "BLOCKED"
    settings = _settings(database)
    supplier = _match_supplier(database, row)
    purchase_order, po_already_used = _match_purchase_order(database, row, supplier)
    flags = _duplicate_flags(database, invoice_id, row, supplier)
    reviewed = _reviewed(
        row,
        database,
        supplier,
        purchase_order,
        flags,
        settings,
        po_already_used=po_already_used,
    )
    findings = evaluate_invoice(
        reviewed,
        today=today or datetime.now(UTC).date(),
        future_tolerance_days=int(settings["future_date_tolerance_days"]),
        tolerance_minor_units=int(settings["arithmetic_tolerance_minor_units"]),
        max_invoice_age_days=int(settings["max_invoice_age_days"]),
    )
    version = int(row.get("version", 1))
    kept = _acknowledged_codes(database, invoice_id, version)
    _store_findings(database, invoice_id, version, findings, kept)
    status = derive_status(
        findings,
        {item.code for item in findings if item.code not in kept or item.severity == "BLOCKING"},
    )
    parsed, _ambiguous = parse_invoice_date(
        _text(row.get("invoice_date_raw")), uk_context=reviewed.uk_context
    )
    now = datetime.now(UTC)
    database.invoices.update_one(
        {"_id": str(invoice_id)},
        {
            "$set": {
                "validation_status": status,
                "supplier_id": None if supplier is None else str(supplier["_id"]),
                "purchase_order_id": None if purchase_order is None else str(purchase_order["_id"]),
                "invoice_number_normalised": normalise_number(_text(row.get("invoice_number_raw"))),
                "invoice_date": None if parsed is None else parsed.isoformat(),
                "updated_at": now,
                **_absent_amount_zeros(row),
            }
        },
    )
    return status


def refresh_review_checks(database: AppDatabase, invoice_id: UUID) -> None:
    """Store a fresh validation run for an invoice that is still being checked.

    The review page reads stored findings. Opening it applies the current
    rules, including a date such as 17-11-2026 that can now be read. An
    approved invoice is not rewritten.

    Args:
        database: MongoDB database.
        invoice_id: Invoice being opened.
    """
    row = database.invoices.find_one({"_id": str(invoice_id)}, {"workflow_status": 1})
    if row is None or str(row.get("workflow_status")) in _LEAVE_STORED:
        return
    write_validation(database, invoice_id)


def list_findings(database: AppDatabase, invoice_id: UUID) -> list[dict[str, object]]:
    """Return the current open findings for one invoice.

    Args:
        database: MongoDB database.
        invoice_id: Invoice whose latest run should be read.

    Returns:
        Finding documents that are still open or acknowledged.
    """
    return list(
        database.validation_results.find(
            {
                "invoice_id": str(invoice_id),
                "resolution_status": {"$in": ["open", "acknowledged"]},
            }
        )
    )


def _settings(database: AppDatabase) -> dict[str, object]:
    """Read the configurable thresholds, using the documented defaults."""
    found = {
        str(item["_id"]): item.get("value")
        for item in database.system_settings.find(
            {
                "_id": {
                    "$in": [
                        "approval_thresholds",
                        "max_invoice_age_days",
                        "future_date_tolerance_days",
                        "arithmetic_tolerance_minor_units",
                    ]
                }
            }
        )
    }
    return {
        "approval_thresholds": found.get("approval_thresholds") or {"GBP": "5000.00"},
        "max_invoice_age_days": found.get("max_invoice_age_days") or 90,
        "future_date_tolerance_days": found.get("future_date_tolerance_days") or 0,
        "arithmetic_tolerance_minor_units": found.get("arithmetic_tolerance_minor_units") or 1,
    }


def _match_supplier(database: AppDatabase, row: dict[str, object]) -> dict[str, object] | None:
    """Match a supplier by tax number, registered name, or alias."""
    tax = _text(row.get("supplier_tax_number_reviewed"))
    if tax:
        found = database.suppliers.find_one({"tax_registration_number": tax, "is_active": True})
        if found is not None:
            return found
    name = normalise_supplier_name(_text(row.get("supplier_name_reviewed")) or "")
    if not name:
        return None
    found = database.suppliers.find_one({"normalised_name": name, "is_active": True})
    if found is not None:
        return found
    alias = database.supplier_aliases.find_one({"normalised_alias": name})
    if alias is None:
        return None
    return database.suppliers.find_one({"_id": alias["supplier_id"], "is_active": True})


def _match_purchase_order(
    database: AppDatabase,
    row: dict[str, object],
    supplier: dict[str, object] | None,
) -> tuple[dict[str, object] | None, bool]:
    """Return an open purchase order this invoice may use.

    A reference already stored on an earlier invoice is not available. The
    invoice that stored it still matches.
    """
    from app.services.purchase_orders import normalised_reference, purchase_order_uses

    reference = normalised_reference(row.get("po_reference_raw"))
    if not reference or supplier is None:
        return None, False
    order = database.purchase_orders.find_one({"po_reference": reference})
    if order is None:
        return None, False
    if str(order.get("supplier_id")) != str(supplier["_id"]):
        return None, False
    if order.get("status") != "open":
        return None, False
    if _text(order.get("currency")) != _text(row.get("currency")):
        return None, False
    holder = purchase_order_uses(database).get(reference)
    if holder is not None and holder[0] != str(row.get("_id")):
        return None, True
    return order, False


def _duplicate_flags(
    database: AppDatabase,
    invoice_id: UUID,
    row: dict[str, object],
    supplier: dict[str, object] | None,
) -> dict[str, bool]:
    """Record duplicate matches and return the flags the rules read."""
    document = database.invoice_documents.find_one({"invoice_id": str(invoice_id)})
    digest = None if document is None else document.get("sha256")
    flags = {
        "exact": False,
        "identity": False,
        "potential": False,
        "confirmed": False,
    }
    others = _other_invoices(database, invoice_id)
    number = normalise_number(_text(row.get("invoice_number_raw")))
    for other in others:
        if str(other.get("workflow_status")) in _IGNORED_WORKFLOWS:
            continue
        method = _method(database, other, digest, number, supplier, row)
        if method is None:
            continue
        blocking = (
            str(other.get("workflow_status")) in _BLOCKING_WORKFLOWS
            and method != "potential_composite"
        )
        _save_match(database, invoice_id, other, method, blocking)
        if _resolved(database, invoice_id, other, method) == "confirmed_duplicate":
            flags["confirmed"] = True
        elif (
            _resolved(database, invoice_id, other, method) == "confirmed_distinct" and not blocking
        ):
            continue
        elif blocking and method == "exact_file":
            flags["exact"] = True
        elif blocking and method == "invoice_identity":
            flags["identity"] = True
        else:
            flags["potential"] = True
    return flags


def _method(
    database: AppDatabase,
    other: dict[str, object],
    digest: object,
    number: str,
    supplier: dict[str, object] | None,
    row: dict[str, object],
) -> str | None:
    """Choose the strongest duplicate method for one other invoice."""
    other_document = database.invoice_documents.find_one({"invoice_id": str(other["_id"])})
    if digest and other_document is not None and other_document.get("sha256") == digest:
        return "exact_file"
    if (
        supplier is not None
        and str(other.get("supplier_id")) == str(supplier["_id"])
        and number
        and other.get("invoice_number_normalised") == number
    ):
        return "invoice_identity"
    if _same_composite(other, row):
        return "potential_composite"
    return None


def _same_composite(other: dict[str, object], row: dict[str, object]) -> bool:
    """Return whether two invoices share a name, date, and total but not a number."""
    same_name = normalise_supplier_name(_text(other.get("supplier_name_reviewed")) or "") == (
        normalise_supplier_name(_text(row.get("supplier_name_reviewed")) or "")
    )
    same_date = other.get("invoice_date") == row.get("invoice_date") and row.get("invoice_date")
    same_total = other.get("grand_total") == row.get("grand_total") and row.get("grand_total")
    different_number = other.get("invoice_number_normalised") != normalise_number(
        _text(row.get("invoice_number_raw"))
    )
    return bool(same_name and same_date and same_total and different_number)


def _other_invoices(database: AppDatabase, invoice_id: UUID) -> list[dict[str, object]]:
    """Return every invoice except the one being checked."""
    return list(database.invoices.find({"_id": {"$ne": str(invoice_id)}}))


def _save_match(
    database: AppDatabase,
    invoice_id: UUID,
    other: dict[str, object],
    method: str,
    blocking: bool,
) -> None:
    """Insert a match once. An existing resolution is left unchanged."""
    existing = database.duplicate_matches.find_one(
        {
            "invoice_id": str(invoice_id),
            "matched_invoice_id": str(other["_id"]),
            "method": method,
        }
    )
    if existing is not None:
        return
    database.duplicate_matches.insert_one(
        {
            "_id": str(uuid7()),
            "invoice_id": str(invoice_id),
            "matched_invoice_id": str(other["_id"]),
            "method": method,
            "blocking": blocking,
            "resolution_status": "potential",
            "resolution_reason": None,
            "created_at": datetime.now(UTC),
        }
    )


def _resolved(
    database: AppDatabase, invoice_id: UUID, other: dict[str, object], method: str
) -> str | None:
    """Return the stored resolution for this match, or None when it is new."""
    existing = database.duplicate_matches.find_one(
        {
            "invoice_id": str(invoice_id),
            "matched_invoice_id": str(other["_id"]),
            "method": method,
        }
    )
    if existing is None:
        return None
    return str(existing.get("resolution_status"))


def _reviewed(
    row: dict[str, object],
    database: AppDatabase,
    supplier: dict[str, object] | None,
    purchase_order: dict[str, object] | None,
    flags: dict[str, bool],
    settings: dict[str, object],
    *,
    po_already_used: bool = False,
) -> ReviewedInvoice:
    """Build the value object the pure rules accept."""
    currency = _text(row.get("currency"))
    thresholds = settings["approval_thresholds"]
    threshold = None
    if isinstance(thresholds, dict) and currency in thresholds:
        threshold = Decimal(str(thresholds[currency]))
    line_rows = list(
        database.invoice_line_items.find({"invoice_id": str(row["_id"]), "removed_at": None})
    )
    lines = tuple(_reviewed_line(item) for item in line_rows)
    seller_tax = _text(row.get("supplier_tax_number_reviewed")) or ""
    uk_context = (
        currency in {"GBP", "INR"} or seller_tax.startswith("GB") or gstin_shape(seller_tax)
    )
    parsed, _ambiguous = parse_invoice_date(
        _text(row.get("invoice_date_raw")), uk_context=uk_context
    )
    confidence = row.get("field_confidence")
    scores = confidence if isinstance(confidence, dict) else {}
    confirmed = {str(item) for item in row.get("confirmed_fields") or [] if item}
    omitted = omitted_extracted_amounts(database, UUID(str(row["_id"])))
    weak = tuple(
        _CONFIDENCE_LABELS[key]
        for key in _SCORED_FIELDS
        if key not in omitted
        and key not in confirmed
        and key in _CONFIDENCE_LABELS
        and scores.get(key) in {"low", "unknown"}
    )
    if "lines" not in confirmed and _lines_unscored(line_rows):
        weak = tuple(dict.fromkeys((*weak, "Line total")))
    low_confidence = len(weak) > 0
    po_required = None if supplier is None else bool(supplier.get("po_required"))
    reference = _text(row.get("po_reference_raw"))
    po_valid = None
    if reference:
        po_valid = purchase_order is not None
    limit_amount, limit_currency, limit_configured = _supplier_limit(supplier)
    due = parse_invoice_date(_text(row.get("due_date")), uk_context=uk_context)[0]
    if due is None:
        due = _date(row.get("due_date"))
    return ReviewedInvoice(
        supplier_matched=supplier is not None,
        po_required=po_required,
        po_valid=po_valid,
        po_already_used=po_already_used,
        invoice_number_raw=_text(row.get("invoice_number_raw")),
        invoice_date=parsed,
        invoice_date_raw=_text(row.get("invoice_date_raw")),
        due_date=due,
        currency=currency,
        uk_context=uk_context,
        po_reference=reference,
        subtotal=_decimal(row.get("subtotal")),
        discount_amount=zero_when_absent("discount_amount", _decimal(row.get("discount_amount"))),
        additional_charges=zero_when_absent(
            "additional_charges", _decimal(row.get("additional_charges"))
        ),
        tax_total=_reviewed_tax(row),
        tax_explicitly_confirmed=bool(row.get("tax_explicitly_confirmed")),
        grand_total=_decimal(row.get("grand_total")),
        tax_treatment=_text(row.get("tax_treatment")) or "unknown",
        lines=lines,
        document_assessment=_text(row.get("document_assessment")) or "unknown",
        low_confidence=low_confidence,
        low_confidence_fields=weak,
        threshold=threshold,
        duplicate_exact_blocking=flags["exact"],
        duplicate_identity_blocking=flags["identity"],
        duplicate_potential=flags["potential"],
        duplicate_confirmed=flags["confirmed"],
        invoice_date_confirmed=bool(row.get("invoice_date_confirmed")),
        tax_total_approved=bool(row.get("tax_total_approved")),
        grand_total_approved=bool(row.get("grand_total_approved")),
        supplier_gstin_approved=bool(row.get("supplier_gstin_approved")),
        customer_gstin_approved=bool(row.get("customer_gstin_approved")),
        invoice_type=_text(row.get("invoice_type")),
        place_of_supply=_text(row.get("place_of_supply")),
        reverse_charge=_text(row.get("reverse_charge")),
        supplier_address=_text(row.get("supplier_address")),
        supplier_state=_text(row.get("supplier_state")),
        supplier_phone=_text(row.get("supplier_phone")),
        supplier_email=_text(row.get("supplier_email")),
        supplier_gstin=seller_tax or None,
        customer_name=_text(row.get("customer_name")),
        customer_billing_address=_text(row.get("customer_billing_address")),
        customer_shipping_address=_text(row.get("customer_shipping_address")),
        customer_gstin=_text(row.get("customer_gstin")),
        customer_state=_text(row.get("customer_state")),
        taxable_amount=_decimal(row.get("taxable_amount")),
        cgst_amount=_decimal(row.get("cgst_amount")),
        sgst_amount=_decimal(row.get("sgst_amount")),
        igst_amount=_decimal(row.get("igst_amount")),
        amount_in_words=_text(row.get("amount_in_words")),
        payment_terms=_text(row.get("payment_terms")),
        payment_status=_text(row.get("payment_status")),
        payment_method=_text(row.get("payment_method")),
        supplier_threshold=limit_amount,
        supplier_threshold_currency=limit_currency,
        supplier_limit_configured=limit_configured,
        accepted_absences=_absences(row),
    )


def _acknowledged_codes(database: AppDatabase, invoice_id: UUID, version: int) -> set[str]:
    """Return warning codes already acknowledged for this reviewed version."""
    return {
        str(item.get("rule_code"))
        for item in database.validation_results.find(
            {
                "invoice_id": str(invoice_id),
                "invoice_version": version,
                "resolution_status": "acknowledged",
            }
        )
    }


def _store_findings(
    database: AppDatabase,
    invoice_id: UUID,
    version: int,
    findings: list[Finding],
    kept: set[str],
) -> None:
    """Replace open findings. Acknowledgements for this version are kept."""
    now = datetime.now(UTC)
    database.validation_results.update_many(
        {"invoice_id": str(invoice_id), "resolution_status": {"$in": ["open", "acknowledged"]}},
        {"$set": {"resolution_status": "superseded"}},
    )
    for item in findings:
        database.validation_results.insert_one(
            {
                "_id": str(uuid7()),
                "invoice_id": str(invoice_id),
                "invoice_version": version,
                "rule_code": item.code,
                "severity": item.severity,
                "field_name": item.field_name,
                "message": item.message,
                "expected_value": item.expected_value,
                "actual_value": item.actual_value,
                "resolution_status": "acknowledged"
                if item.code in kept and item.severity != "BLOCKING"
                else "open",
                "acknowledgement_reason": None,
                "created_at": now,
            }
        )


def _reviewed_line(item: dict[str, object]) -> ReviewedLine:
    """Copy one stored line into the value object the rules accept."""
    return ReviewedLine(
        _text(item.get("description")),
        _decimal(item.get("line_total")),
        hsn_sac=_text(item.get("hsn_sac")),
        quantity=_decimal(item.get("quantity")),
        unit=_text(item.get("unit")),
        unit_price=_decimal(item.get("unit_price")),
        discount=_decimal(item.get("discount")) or Decimal("0"),
        taxable_value=_decimal(item.get("taxable_value")),
        gst_rate=_decimal(item.get("gst_rate")),
        gst_amount=_line_gst_amount(item),
        cgst=_decimal(item.get("cgst")),
        sgst=_decimal(item.get("sgst")),
        igst=_decimal(item.get("igst")),
    )


def _line_gst_amount(item: dict[str, object]) -> Decimal | None:
    """Return the stored GST amount, or the sum of a printed split.

    A line that only has CGST, SGST, or IGST still has a GST amount. The
    extraction JSON is not changed.
    """
    stored = _decimal(item.get("gst_amount"))
    if stored is not None:
        return stored
    parts = [_decimal(item.get(name)) for name in ("cgst", "sgst", "igst")]
    known = [part for part in parts if part is not None]
    if not known:
        return None
    return sum(known, Decimal("0"))


def _reviewed_tax(row: dict[str, object]) -> Decimal | None:
    """Return the tax total. A bill of supply or non-GST invoice with no tax is zero.

    A tax invoice or proforma keeps a blank tax empty so the clerk must enter
    it, including an explicit zero.
    """
    amount = _decimal(row.get("tax_total"))
    if amount is None and _text(row.get("invoice_type")) in {"bill_of_supply", "non_gst"}:
        return Decimal("0.00")
    return amount


def _absences(row: dict[str, object]) -> tuple[str, ...]:
    """Return the absences the clerk has confirmed."""
    raw = row.get("accepted_absences")
    if not isinstance(raw, list):
        return ()
    return tuple(str(item) for item in raw if item)


def _supplier_limit(
    supplier: dict[str, object] | None,
) -> tuple[Decimal | None, str | None, bool]:
    """Return the supplier approval limit, its currency, and whether it is set."""
    if supplier is None:
        return None, None, True
    amount = _decimal(supplier.get("approval_threshold"))
    currency = _text(supplier.get("threshold_currency"))
    return amount, currency, amount is not None and currency is not None


def _lines_unscored(rows: list[dict[str, object]]) -> bool:
    """Return whether a line total was not scored, or was scored low or unknown."""
    if not rows:
        return False
    for item in rows:
        score = item.get("confidence")
        if score in {None, "", "low", "unknown"}:
            return True
    return False


def omitted_extracted_amounts(database: AppDatabase, invoice_id: UUID) -> frozenset[str]:
    """Return discount, charges, or tax keys the stored extraction left empty.

    The reviewed copy may already show zero. The extraction JSON stays empty,
    which is what keeps that absence from being called low confidence.
    """
    current = database.extraction_results.find_one(
        {"invoice_id": str(invoice_id), "is_current": True, "status": "succeeded"}
    )
    payload = None if current is None else current.get("extraction_json")
    if not isinstance(payload, dict):
        return frozenset()
    return frozenset(
        name
        for name in ("discount_amount", "additional_charges")
        if payload.get(name) is None or payload.get(name) == ""
    )


def _absent_amount_zeros(row: dict[str, object]) -> dict[str, Decimal128]:
    """Store zero for an absent discount, charge, or GST component.

    Total GST stays blank on a tax invoice. A bill of supply stores absent
    tax as zero.
    """
    if str(row.get("workflow_status")) == "APPROVED":
        return {}
    stored: dict[str, Decimal128] = {}
    for name in (
        "discount_amount",
        "additional_charges",
        "cgst_amount",
        "sgst_amount",
        "igst_amount",
    ):
        if _decimal(row.get(name)) is None:
            stored[name] = money_to_bson(Decimal("0.00"))
    untaxed = _text(row.get("invoice_type")) in {"bill_of_supply", "non_gst"}
    if untaxed and _decimal(row.get("tax_total")) is None:
        stored["tax_total"] = money_to_bson(Decimal("0.00"))
    return stored


def _decimal(value: object) -> Decimal | None:
    """Read a stored amount as a decimal, or None when it is empty."""
    if isinstance(value, Decimal128):
        return money_from_bson(value)
    if isinstance(value, Decimal):
        return value
    if isinstance(value, str) and value:
        return Decimal(value)
    return None


def _text(value: object) -> str | None:
    """Return stored text, or None when the value is empty."""
    if value is None or value == "":
        return None
    return str(value)


def _date(value: object) -> date | None:
    """Read a stored calendar date, or None when it is missing or invalid."""
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None
    return None


def amount_or_none(value: str | None) -> Decimal128 | None:
    """Store a correction amount, rejecting a float by accepting only a string.

    Args:
        value: Decimal string from the clerk.

    Returns:
        Decimal128, or None when the clerk cleared the field.
    """
    if value is None or value == "":
        return None
    return money_to_bson(Decimal(value))
