"""Boundary tests for invoice rules. No model and no database."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.services.validation.rules import (
    ReviewedInvoice,
    ReviewedLine,
    derive_status,
    evaluate_invoice,
    minor_tolerance,
    parse_invoice_date,
)


def test_decimal_sum_matches_and_float_boundary_does_not() -> None:
    balanced = _invoice(
        subtotal=Decimal("0.10"),
        tax_total=Decimal("0.20"),
        grand_total=Decimal("0.30"),
    )
    assert _codes(balanced).isdisjoint({"arithmetic_mismatch"})
    over = _invoice(
        subtotal=Decimal("0.10"),
        tax_total=Decimal("0.20"),
        grand_total=Decimal("0.32"),
    )
    assert "arithmetic_mismatch" in _codes(over)
    edge = _invoice(
        subtotal=Decimal("1.00"),
        tax_total=Decimal("0.10"),
        grand_total=Decimal("1.11"),
    )
    assert "arithmetic_mismatch" not in _codes(edge)
    past_edge = _invoice(
        subtotal=Decimal("1.00"),
        tax_total=Decimal("0.10"),
        grand_total=Decimal("1.12"),
    )
    assert "arithmetic_mismatch" in _codes(past_edge)
    assert minor_tolerance("JPY", 1) == Decimal("1")
    assert minor_tolerance("BHD", 1) == Decimal("0.001")


def test_future_and_old_dates_are_suspicious() -> None:
    today = date(2026, 6, 1)
    future = _invoice(invoice_date=date(2026, 6, 2), invoice_date_raw="2026-06-02")
    assert "future_date" in _codes(future, today=today)
    old = _invoice(invoice_date=date(2020, 1, 1), invoice_date_raw="2020-01-01")
    assert "suspicious_date" in _codes(old, today=today)


def test_ambiguous_uk_date_warns_and_unscoped_date_blocks() -> None:
    parsed, ambiguous = parse_invoice_date("01/02/2026", uk_context=True)
    assert parsed == date(2026, 2, 1)
    assert ambiguous is True
    missing, still_ambiguous = parse_invoice_date("01/02/2026", uk_context=False)
    assert missing is None
    assert still_ambiguous is True
    day_first, not_ambiguous = parse_invoice_date("17-11-2026", uk_context=False)
    assert day_first == date(2026, 11, 17)
    assert not_ambiguous is False
    named, named_ambiguous = parse_invoice_date("02 November 2026", uk_context=False)
    assert named == date(2026, 11, 2)
    assert named_ambiguous is False
    short_named, _ = parse_invoice_date("2 Nov 2026", uk_context=False)
    assert short_named == date(2026, 11, 2)
    month_first, _ = parse_invoice_date("November 2, 2026", uk_context=False)
    assert month_first == date(2026, 11, 2)
    written = _invoice(
        invoice_date=named,
        invoice_date_raw="02 November 2026",
        uk_context=False,
        currency="INR",
        threshold=None,
    )
    assert "unparsed_date" not in _codes(written, today=date(2026, 11, 29))
    solved = _invoice(
        invoice_date=day_first,
        invoice_date_raw="17-11-2026",
        uk_context=False,
        currency="INR",
        threshold=None,
    )
    assert "unparsed_date" not in _codes(solved, today=date(2026, 11, 29))
    assert "currency_threshold_missing" not in _codes(solved, today=date(2026, 11, 29))
    warned = _invoice(invoice_date=date(2026, 2, 1), invoice_date_raw="01/02/2026")
    assert "ambiguous_date" in _codes(warned, today=date(2026, 3, 1))
    confirmed = _invoice(
        invoice_date=date(2026, 11, 5),
        invoice_date_raw="05-11-2026",
        uk_context=True,
        currency="INR",
        invoice_date_confirmed=True,
        threshold=None,
    )
    assert "ambiguous_date" not in _codes(confirmed, today=date(2026, 11, 30))
    blocked = _invoice(invoice_date=None, invoice_date_raw="01/02/2026", uk_context=False)
    assert "unparsed_date" in _codes(blocked, today=date(2026, 3, 1))


def test_absent_discount_tax_and_charges_are_zero() -> None:
    blank = _invoice(
        tax_total=None,
        discount_amount=None,
        additional_charges=None,
        tax_explicitly_confirmed=False,
        grand_total=Decimal("100"),
    )
    assert "missing_tax" not in _codes(blank)
    assert "arithmetic_mismatch" not in _codes(blank)
    present = _invoice(tax_total=Decimal("20"), grand_total=Decimal("100"))
    assert "arithmetic_mismatch" in _codes(present)


def test_unknown_supplier_and_purchase_order_rules() -> None:
    unknown = _invoice(supplier_matched=False)
    assert "unknown_supplier" in _codes(unknown)
    required = _invoice(po_required=True, po_reference=None, po_valid=None)
    assert "purchase_order_required" in _codes(required)
    invalid = _invoice(po_required=True, po_reference="PO-9", po_valid=False)
    assert "purchase_order_invalid" in _codes(invalid)
    blank = _invoice(po_required=True, po_reference="NA", po_valid=None)
    assert "purchase_order_required" in _codes(blank)
    optional = _invoice(po_required=False, po_reference=None, po_valid=None)
    assert "purchase_order_required" not in _codes(optional)
    accepted = _invoice(po_required=True, po_reference="PO-9", po_valid=True)
    assert "purchase_order_invalid" not in _codes(accepted)
    used = _invoice(
        po_required=True,
        po_reference="PO-9",
        po_valid=False,
        po_already_used=True,
    )
    assert "purchase_order_used" in _codes(used)
    assert "This purchase order is already used." in [item.message for item in _findings(used)]
    assert "purchase_order_required" not in _codes(accepted)


def test_threshold_and_negative_total() -> None:
    high = _invoice(grand_total=Decimal("5000.00"), threshold=Decimal("5000.00"))
    assert "high_value" in _codes(high)
    flagged = evaluate_invoice(
        high,
        today=date(2026, 4, 1),
        future_tolerance_days=0,
        tolerance_minor_units=1,
    )
    assert next(item.severity for item in flagged if item.code == "high_value") == "INFORMATION"
    below = _invoice(grand_total=Decimal("4999.99"), threshold=Decimal("5000.00"))
    assert "high_value" not in _codes(below)
    equal_limit = _invoice(grand_total=Decimal("5000.00"), supplier_threshold=Decimal("5000.00"))
    assert "supplier_limit_exceeded" not in _codes(equal_limit)
    over_limit = _invoice(grand_total=Decimal("5000.01"), supplier_threshold=Decimal("5000.00"))
    assert "supplier_limit_exceeded" in _codes(over_limit)
    no_limit = _invoice(supplier_limit_configured=False, supplier_threshold=None)
    assert "supplier_limit_missing" in _codes(no_limit)
    other_currency = _invoice(
        currency="INR",
        supplier_threshold_currency="EUR",
        grand_total=Decimal("70800.00"),
        supplier_threshold=Decimal("8000000"),
    )
    assert "supplier_limit_currency" not in _codes(other_currency)
    assert "supplier_limit_exceeded" not in _codes(other_currency)
    missing = _invoice(currency="USD", threshold=None, grand_total=Decimal("10"))
    assert "currency_threshold_missing" not in _codes(missing)
    negative = _invoice(
        grand_total=Decimal("-1.00"), subtotal=Decimal("-1.00"), tax_total=Decimal("0")
    )
    assert "negative_total" in _codes(negative)


def test_a_missing_gst_split_is_zero_and_not_an_alert() -> None:
    """A blank CGST, SGST, or IGST is zero."""
    blank = _invoice(cgst_amount=None, sgst_amount=None, igst_amount=None)
    assert "gst_split_mismatch" not in _codes(blank)
    zeros = _invoice(
        cgst_amount=Decimal("0"),
        sgst_amount=Decimal("0"),
        igst_amount=Decimal("0"),
    )
    assert "gst_split_mismatch" not in _codes(zeros)
    matched = _invoice(
        cgst_amount=Decimal("10"),
        sgst_amount=None,
        igst_amount=None,
        tax_total=Decimal("10"),
        grand_total=Decimal("110"),
    )
    assert "gst_split_mismatch" not in _codes(matched)
    mismatch = _invoice(
        cgst_amount=Decimal("10"),
        sgst_amount=Decimal("10"),
        igst_amount=Decimal("0"),
        tax_total=Decimal("30"),
    )
    assert "gst_split_mismatch" in _codes(mismatch)
    printed = _invoice(
        cgst_amount=Decimal("4046.20"),
        sgst_amount=Decimal("4046.20"),
        igst_amount=Decimal("0"),
        tax_total=Decimal("8092.38"),
        grand_total=Decimal("53050.00"),
    )
    message = next(
        item.message
        for item in evaluate_invoice(
            printed,
            today=date(2026, 4, 1),
            future_tolerance_days=0,
            tolerance_minor_units=1,
        )
        if item.code == "gst_split_mismatch"
    )
    assert message == "The amount should be 8092.40, but it is showing 8092.38."
    approved = _invoice(
        cgst_amount=Decimal("10"),
        sgst_amount=Decimal("10"),
        igst_amount=Decimal("0"),
        tax_total=Decimal("30"),
        tax_total_approved=True,
    )
    assert "gst_split_mismatch" not in _codes(approved)


def test_grand_total_mismatch_names_both_amounts() -> None:
    """A grand total that is not the GST sum names both amounts."""
    printed = _invoice(
        tax_treatment="unknown",
        subtotal=Decimal("100.00"),
        discount_amount=Decimal("0"),
        additional_charges=Decimal("0"),
        tax_total=Decimal("18.00"),
        grand_total=Decimal("118.02"),
        currency="INR",
    )
    message = next(
        item.message
        for item in evaluate_invoice(
            printed,
            today=date(2026, 4, 1),
            future_tolerance_days=0,
            tolerance_minor_units=1,
        )
        if item.code == "arithmetic_mismatch"
    )
    assert message == "The amount should be 118.00, but it is showing 118.02."
    close = _invoice(
        tax_treatment="unknown",
        subtotal=Decimal("100.00"),
        tax_total=Decimal("18.00"),
        grand_total=Decimal("118.01"),
        currency="INR",
    )
    assert "arithmetic_mismatch" not in _codes(close)
    approved = _invoice(
        tax_treatment="unknown",
        subtotal=Decimal("100.00"),
        tax_total=Decimal("18.00"),
        grand_total=Decimal("118.02"),
        currency="INR",
        grand_total_approved=True,
    )
    assert "arithmetic_mismatch" not in _codes(approved)


def test_a_blank_unit_or_taxable_value_is_left_blank() -> None:
    """A missing unit or taxable value is not an error."""
    line = ReviewedLine(
        "Petit Groupe PT",
        Decimal("28"),
        hsn_sac="0123",
        quantity=Decimal("1"),
        unit=None,
        unit_price=Decimal("28"),
        discount=Decimal("0"),
        taxable_value=None,
        gst_rate=None,
        gst_amount=None,
    )
    invoice = _invoice(invoice_type="bill_of_supply", lines=(line,))
    messages = [item.message for item in _findings(invoice)]
    assert not any("unit" in message.casefold() for message in messages)
    assert not any("taxable value" in message.casefold() for message in messages)
    missing_quantity = _invoice(
        invoice_type="bill_of_supply",
        lines=(
            ReviewedLine(
                "Petit Groupe PT",
                Decimal("28"),
                hsn_sac="0123",
                quantity=None,
                unit_price=Decimal("28"),
            ),
        ),
    )
    quantity_messages = [item.message for item in _findings(missing_quantity)]
    assert "The line 1 quantity is missing." in quantity_messages


def test_a_blank_line_discount_is_not_a_missing_field() -> None:
    """A discount the extractor left empty is zero."""
    line = ReviewedLine(
        "Paper",
        Decimal("10"),
        hsn_sac="4802",
        quantity=Decimal("1"),
        unit="NOS",
        unit_price=Decimal("10"),
        discount=None,
        taxable_value=Decimal("10"),
        gst_rate=Decimal("0"),
        gst_amount=Decimal("0"),
    )
    invoice = _invoice(lines=(line,))
    messages = [item.message for item in _findings(invoice)]
    assert not any("discount" in message.casefold() for message in messages)


def test_approved_gstin_shape_does_not_block() -> None:
    """Approve anyway accepts a GSTIN that is not 15 characters."""
    blocked = _invoice(supplier_gstin="180046237 00012", customer_gstin="123456789")
    assert "invalid_supplier_gstin" in _codes(blocked)
    assert "invalid_customer_gstin" in _codes(blocked)
    allowed = _invoice(
        supplier_gstin="180046237 00012",
        customer_gstin="123456789",
        supplier_gstin_approved=True,
        customer_gstin_approved=True,
    )
    assert "invalid_supplier_gstin" not in _codes(allowed)
    assert "invalid_customer_gstin" not in _codes(allowed)


def test_missing_gstin_and_non_invoice_block() -> None:
    blank = _invoice(supplier_gstin=None, due_date=None)
    assert "missing_field" in _codes(blank)
    shaped = _invoice(supplier_gstin="GB145778812")
    assert "invalid_supplier_gstin" in _codes(shaped)
    document = _invoice(document_assessment="not_invoice")
    assert "document_not_invoice" in _codes(document)


def test_confirmed_absence_clears_only_the_fields_the_clerk_may_leave() -> None:
    """A blank phone can be confirmed. A tax invoice still needs a GSTIN."""
    blank_phone = _invoice(supplier_phone=None, accepted_absences=("supplier_phone",))
    assert "supplier_phone" not in {item.field_name for item in _findings(blank_phone)}
    unregistered_tax = _invoice(supplier_gstin=None, accepted_absences=("supplier_gstin",))
    assert "supplier_gstin" in {item.field_name for item in _findings(unregistered_tax)}
    unregistered_bill = _invoice(
        invoice_type="bill_of_supply",
        supplier_gstin=None,
        accepted_absences=("supplier_gstin",),
    )
    assert "supplier_gstin" not in {item.field_name for item in _findings(unregistered_bill)}
    unknown = _invoice(payment_status="unknown", payment_method="cheque")
    assert _codes(unknown).isdisjoint({"invalid_payment_status", "invalid_payment_method"})


def _findings(invoice: ReviewedInvoice):
    return evaluate_invoice(
        invoice,
        today=date(2026, 4, 1),
        future_tolerance_days=0,
        tolerance_minor_units=1,
    )


def test_confirmed_duplicate_blocks_and_acknowledgement_cannot_clear_it() -> None:
    invoice = _invoice(duplicate_confirmed=True)
    findings = evaluate_invoice(
        invoice,
        today=date(2026, 4, 1),
        future_tolerance_days=0,
        tolerance_minor_units=1,
    )
    assert derive_status(findings, {item.code for item in findings}) == "BLOCKED"
    warning = _invoice(low_confidence=True, low_confidence_fields=("Tax",))
    warned = evaluate_invoice(
        warning,
        today=date(2026, 4, 1),
        future_tolerance_days=0,
        tolerance_minor_units=1,
    )
    confidence = [item for item in warned if item.code == "low_confidence"]
    assert len(confidence) == 1
    assert confidence[0].severity == "BLOCKING"
    assert confidence[0].field_name == "tax_total"
    assert confidence[0].message == "Tax was not scored confidently."
    both = _invoice(low_confidence=True, low_confidence_fields=("Tax", "Invoice number"))
    named = [item.message for item in _findings(both) if item.code == "low_confidence"]
    assert named == [
        "Tax was not scored confidently.",
        "Invoice number was not scored confidently.",
    ]
    assert derive_status(warned, {item.code for item in warned}) == "BLOCKED"


def _codes(invoice: ReviewedInvoice, *, today: date = date(2026, 4, 1)) -> set[str]:
    return {
        item.code
        for item in evaluate_invoice(
            invoice,
            today=today,
            future_tolerance_days=0,
            tolerance_minor_units=1,
        )
    }


def _invoice(**overrides: object) -> ReviewedInvoice:
    values: dict[str, object] = {
        "supplier_matched": True,
        "po_required": False,
        "po_valid": True,
        "invoice_number_raw": "INV-1",
        "invoice_date": date(2026, 4, 1),
        "invoice_date_raw": "2026-04-01",
        "due_date": date(2026, 4, 30),
        "currency": "GBP",
        "uk_context": True,
        "po_reference": None,
        "subtotal": Decimal("100"),
        "discount_amount": Decimal("0"),
        "additional_charges": Decimal("0"),
        "tax_total": Decimal("20"),
        "tax_explicitly_confirmed": True,
        "grand_total": Decimal("120"),
        "tax_treatment": "exclusive",
        "lines": (ReviewedLine("Paper", Decimal("100")),),
        "document_assessment": "invoice",
        "low_confidence": False,
        "threshold": Decimal("5000"),
        "duplicate_exact_blocking": False,
        "duplicate_identity_blocking": False,
        "duplicate_potential": False,
        "duplicate_confirmed": False,
        "invoice_type": "tax_invoice",
        "place_of_supply": "Karnataka 29",
        "reverse_charge": "no",
        "supplier_address": "14 Quay Street",
        "supplier_state": "Karnataka 29",
        "supplier_phone": "08012345678",
        "supplier_email": "accounts@harbour.example",
        "supplier_gstin": "29AABCU9603R1ZM",
        "customer_name": "Northwind Borough Council",
        "customer_billing_address": "1 Council House",
        "customer_shipping_address": "Same as billing",
        "customer_state": "Karnataka 29",
        "taxable_amount": Decimal("100"),
        "cgst_amount": Decimal("10"),
        "sgst_amount": Decimal("10"),
        "igst_amount": Decimal("0"),
        "amount_in_words": "One hundred and twenty pounds",
        "payment_terms": "Due in 15 days",
        "payment_status": "unpaid",
        "payment_method": "bank_transfer",
        "supplier_threshold": Decimal("5000"),
        "supplier_threshold_currency": "GBP",
        "supplier_limit_configured": True,
    }
    values.update(overrides)
    if "lines" not in overrides:
        subtotal = values["subtotal"]
        amount = subtotal if isinstance(subtotal, Decimal) else Decimal("100")
        values["lines"] = (
            ReviewedLine(
                "Paper",
                amount,
                hsn_sac="4802",
                quantity=Decimal("1"),
                unit="NOS",
                unit_price=amount,
                discount=Decimal("0"),
                taxable_value=amount,
                gst_rate=Decimal("20"),
                gst_amount=Decimal("0"),
            ),
        )
    if "currency" in overrides and "supplier_threshold_currency" not in overrides:
        values["supplier_threshold_currency"] = overrides["currency"]
    if "tax_total" in overrides and "cgst_amount" not in overrides:
        values["cgst_amount"] = None
        values["sgst_amount"] = None
        values["igst_amount"] = None
    return ReviewedInvoice(**values)  # type: ignore[arg-type]
