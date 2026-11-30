"""Check an invoice and return its findings.

Money comparisons use decimal values. Two currencies are never added together.
A blocking arithmetic mismatch stays blocking.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from app.core.normalise import normalise_invoice_number

_EXPONENTS = {"JPY": 0, "BHD": 3, "KWD": 3, "GBP": 2, "USD": 2, "EUR": 2}
_MONTHS = {
    "january": 1,
    "jan": 1,
    "february": 2,
    "feb": 2,
    "march": 3,
    "mar": 3,
    "april": 4,
    "apr": 4,
    "may": 5,
    "june": 6,
    "jun": 6,
    "july": 7,
    "jul": 7,
    "august": 8,
    "aug": 8,
    "september": 9,
    "sep": 9,
    "sept": 9,
    "october": 10,
    "oct": 10,
    "november": 11,
    "nov": 11,
    "december": 12,
    "dec": 12,
}
ABSENT_AS_ZERO = frozenset({"discount_amount", "additional_charges"})
_GSTIN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
_TAX_INVOICE_NUMBER = re.compile(r"^[A-Za-z0-9/-]{1,16}$")
_NOT_A_PURCHASE_ORDER = frozenset({"na", "n/a", "n.a", "n.a.", "none", "nil"})
_INVOICE_TYPES = frozenset({"tax_invoice", "bill_of_supply", "proforma", "non_gst"})
_UNTAXED_TYPES = frozenset({"bill_of_supply", "non_gst"})
_PAYMENT_STATUS = frozenset({"paid", "partial", "unpaid", "unknown"})
_PAYMENT_METHOD = frozenset({"cash", "bank_transfer", "upi", "cheque", "card", "unknown"})


@dataclass(frozen=True)
class Finding:
    """One validation result before it is stored.

    Attributes:
        code: Stable rule identifier.
        severity: INFORMATION, WARNING, or BLOCKING.
        message: Sentence a clerk can read.
        field_name: Reviewed field, when the rule points at one.
        expected_value: What the rule calculated, when it differs.
        actual_value: The reviewed value. It must not contain another clerk's invoice.
    """

    code: str
    severity: str
    message: str
    field_name: str | None = None
    expected_value: str | None = None
    actual_value: str | None = None


@dataclass(frozen=True)
class ReviewedLine:
    """One reviewed line. Amounts are decimals, never binary floats."""

    description: str | None
    line_total: Decimal | None
    hsn_sac: str | None = None
    quantity: Decimal | None = None
    unit: str | None = None
    unit_price: Decimal | None = None
    discount: Decimal | None = None
    taxable_value: Decimal | None = None
    gst_rate: Decimal | None = None
    gst_amount: Decimal | None = None
    cgst: Decimal | None = None
    sgst: Decimal | None = None
    igst: Decimal | None = None


@dataclass(frozen=True)
class ReviewedInvoice:
    """The reviewed copy the rules see. Extraction JSON is not an input."""

    supplier_matched: bool
    po_required: bool | None
    po_valid: bool | None
    invoice_number_raw: str | None
    invoice_date: date | None
    invoice_date_raw: str | None
    due_date: date | None
    currency: str | None
    uk_context: bool
    po_reference: str | None
    subtotal: Decimal | None
    discount_amount: Decimal | None
    additional_charges: Decimal | None
    tax_total: Decimal | None
    tax_explicitly_confirmed: bool
    grand_total: Decimal | None
    tax_treatment: str
    lines: tuple[ReviewedLine, ...]
    document_assessment: str
    low_confidence: bool
    threshold: Decimal | None
    duplicate_exact_blocking: bool
    duplicate_identity_blocking: bool
    duplicate_potential: bool
    duplicate_confirmed: bool
    low_confidence_fields: tuple[str, ...] = ()
    invoice_type: str | None = None
    place_of_supply: str | None = None
    reverse_charge: str | None = None
    supplier_address: str | None = None
    supplier_state: str | None = None
    supplier_phone: str | None = None
    supplier_email: str | None = None
    supplier_gstin: str | None = None
    customer_name: str | None = None
    customer_billing_address: str | None = None
    customer_shipping_address: str | None = None
    customer_gstin: str | None = None
    customer_state: str | None = None
    taxable_amount: Decimal | None = None
    cgst_amount: Decimal | None = None
    sgst_amount: Decimal | None = None
    igst_amount: Decimal | None = None
    amount_in_words: str | None = None
    payment_terms: str | None = None
    payment_status: str | None = None
    payment_method: str | None = None
    supplier_threshold: Decimal | None = None
    supplier_threshold_currency: str | None = None
    supplier_limit_configured: bool = True
    accepted_absences: tuple[str, ...] = ()
    invoice_date_confirmed: bool = False
    tax_total_approved: bool = False
    grand_total_approved: bool = False
    supplier_gstin_approved: bool = False
    customer_gstin_approved: bool = False
    po_already_used: bool = False


def evaluate_invoice(
    invoice: ReviewedInvoice,
    *,
    today: date,
    future_tolerance_days: int,
    tolerance_minor_units: int,
    max_invoice_age_days: int = 90,
) -> list[Finding]:
    """Run every rule and return the findings.

    Args:
        invoice: Reviewed values and match flags.
        today: Date the check uses. Tests pass a fixed day.
        future_tolerance_days: How many days after today are still accepted.
        tolerance_minor_units: Arithmetic slack, in minor currency units.
        max_invoice_age_days: Dates older than this are suspicious.

    Returns:
        Findings in a stable order. An empty list means nothing was flagged.
    """
    findings: list[Finding] = []
    findings.extend(_document(invoice))
    findings.extend(_required(invoice))
    findings.extend(_identity(invoice))
    findings.extend(_dates(invoice, today, future_tolerance_days, max_invoice_age_days))
    findings.extend(_money(invoice, tolerance_minor_units))
    findings.extend(_supplier_and_po(invoice))
    findings.extend(_duplicates(invoice))
    findings.extend(_confidence_findings(invoice.low_confidence_fields))
    return findings


def gstin_shape(value: str | None) -> bool:
    """Return whether the text is a 15-character GSTIN shape.

    The check is the published pattern only. It does not call the GST portal.


    Args:
        value: Printed GSTIN, or None when the document has none.

    Returns:
        True when the shape matches. A blank value is not a GSTIN.
    """
    if value is None:
        return False
    compact = value.replace(" ", "").upper()
    return _GSTIN.fullmatch(compact) is not None


_CONFIDENCE_FIELD = {
    "Supplier": "supplier_name_reviewed",
    "Tax number": "supplier_tax_number_reviewed",
    "Invoice number": "invoice_number_raw",
    "Invoice date": "invoice_date_raw",
    "Currency": "currency",
    "Subtotal": "subtotal",
    "Tax": "tax_total",
    "Total": "grand_total",
    "Line total": "line_total",
}


def _confidence_findings(fields: tuple[str, ...]) -> list[Finding]:
    """Return one check for each field whose score is low or unknown.

    The sentence names that field. The clerk clears it by saving the field.

    """
    if not fields:
        return []
    return [
        Finding(
            "low_confidence",
            "BLOCKING",
            f"{label} was not scored confidently.",
            _CONFIDENCE_FIELD.get(label, label),
        )
        for label in fields
    ]


def zero_when_absent(name: str, amount: Decimal | None) -> Decimal | None:
    """Return 0 when discount, additional charges, or tax is not on the document.

    A present amount, including an explicit zero, is unchanged.

    Args:
        name: Reviewed amount field.
        amount: Stored decimal, or None when the document has no amount.

    Returns:
        The amount the rules and the review screen use.
    """
    if name in ABSENT_AS_ZERO and amount is None:
        return Decimal("0.00")
    return amount


def derive_status(findings: list[Finding], open_codes: set[str]) -> str:
    """Derive validation status from findings that are still open.

    Args:
        findings: The latest run.
        open_codes: Codes that have not been acknowledged or superseded.

    Returns:
        BLOCKED, NEEDS_REVIEW, or SAFE_TO_APPROVE.
    """
    open_findings = [item for item in findings if item.code in open_codes]
    if any(item.severity == "BLOCKING" for item in open_findings):
        return "BLOCKED"
    if any(item.severity == "WARNING" for item in open_findings):
        return "NEEDS_REVIEW"
    return "SAFE_TO_APPROVE"


def parse_invoice_date(raw: str | None, *, uk_context: bool) -> tuple[date | None, bool]:
    """Parse a reviewed date without guessing an ambiguous numeric date.

    A day greater than 12, such as 17-11-2026, is read as day/month/year
    without UK context. When both numbers are 12 or less, day/month/year is
    used only with UK context. An English month name, such as 02 November 2026,
    is read directly.

    Args:
        raw: Text from the document or a clerk.
        uk_context: True when the invoice shows GBP, a UK address, or VAT.

    Returns:
        The date, and whether both numeric parts were 12 or less.
    """
    if raw is None or raw.strip() == "":
        return None, False
    text = raw.strip()
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        try:
            return date.fromisoformat(text), False
        except ValueError:
            return None, False
    named = _named_month_date(text)
    if named is not None:
        return named, False
    parts = text.replace("-", "/").replace(".", "/").split("/")
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        return None, False
    first, second = int(parts[0]), int(parts[1])
    year_text = parts[2]
    ambiguous = first <= 12 and second <= 12
    if len(year_text) != 4:
        return None, ambiguous
    # 17-11-2026 can only be 17 November. That reading does not need UK context.
    if first > 12 and 1 <= second <= 12:
        try:
            return date(int(year_text), second, first), False
        except ValueError:
            return None, False
    if not uk_context:
        return None, ambiguous
    try:
        return date(int(year_text), second, first), ambiguous
    except ValueError:
        return None, ambiguous


def _named_month_date(text: str) -> date | None:
    """Read a date that names an English month, such as 02 November 2026."""
    tokens = [token.strip(".") for token in text.replace(",", " ").replace("-", " ").split()]
    if len(tokens) != 3:
        return None
    day_first = _day_token(tokens[0])
    day_second = _day_token(tokens[1])
    month_first = _MONTHS.get(tokens[0].casefold())
    month_second = _MONTHS.get(tokens[1].casefold())
    if day_first is not None and month_second is not None and _year_token(tokens[2]):
        return _calendar_date(int(tokens[2]), month_second, day_first)
    if month_first is not None and day_second is not None and _year_token(tokens[2]):
        return _calendar_date(int(tokens[2]), month_first, day_second)
    return None


def _day_token(token: str) -> int | None:
    """Return a day number, allowing a trailing st, nd, rd, or th."""
    text = token.casefold()
    for suffix in ("st", "nd", "rd", "th"):
        if text.endswith(suffix) and text[:-2].isdigit():
            text = text[:-2]
            break
    if not text.isdigit():
        return None
    return int(text)


def _year_token(token: str) -> bool:
    """Return whether the token is a four-digit year."""
    return len(token) == 4 and token.isdigit()


def _calendar_date(year: int, month: int, day: int) -> date | None:
    """Return the date, or None when the day does not exist in that month."""
    try:
        return date(year, month, day)
    except ValueError:
        return None


def normalise_number(raw: str | None) -> str:
    """Return the stored invoice-number key, or an empty string."""
    if raw is None:
        return ""
    return normalise_invoice_number(raw)


def minor_tolerance(currency: str | None, minor_units: int) -> Decimal:
    """Return the arithmetic slack for one currency.

    Args:
        currency: ISO code. An unknown code uses two decimal places.
        minor_units: Count of minor units from settings.

    Returns:
        The tolerance as a Decimal. It is never a binary float.
    """
    exponent = _EXPONENTS.get(currency or "", 2)
    return Decimal(minor_units) / (Decimal(10) ** exponent)


def _document(invoice: ReviewedInvoice) -> list[Finding]:
    """Report a file that is not an invoice or cannot be read."""
    if invoice.document_assessment == "not_invoice":
        return [Finding("document_not_invoice", "BLOCKING", "This document is not an invoice.")]
    if invoice.document_assessment == "unreadable":
        return [
            Finding(
                "unreadable_document",
                "BLOCKING",
                "This document is unreadable or corrupt. Upload a clearer copy of the invoice.",
            )
        ]
    return []


def _required(invoice: ReviewedInvoice) -> list[Finding]:
    """Name each required Indian invoice field that is still empty.

    Buyer GSTIN is not in this list. A blank buyer GSTIN means the buyer is
    unregistered.
    """
    missing: list[tuple[str, str]] = []
    if not invoice.supplier_matched:
        missing.append(("supplier", "supplier"))
    checks: tuple[tuple[str, str, str], ...] = (
        ("invoice_number_raw", "invoice number", "invoice_number"),
        ("invoice_type", "invoice type", "invoice_type"),
        ("place_of_supply", "place of supply", "place_of_supply"),
        ("reverse_charge", "reverse charge", "reverse_charge"),
        ("supplier_address", "supplier address", "supplier_address"),
        ("supplier_state", "supplier state", "supplier_state"),
        ("supplier_phone", "supplier phone", "supplier_phone"),
        ("supplier_email", "supplier email", "supplier_email"),
        ("supplier_gstin", "supplier GSTIN", "supplier_gstin"),
        ("customer_name", "customer name", "customer_name"),
        ("customer_billing_address", "billing address", "customer_billing_address"),
        ("customer_shipping_address", "shipping address", "customer_shipping_address"),
        ("customer_state", "customer state", "customer_state"),
        ("currency", "currency", "currency"),
        ("amount_in_words", "amount in words", "amount_in_words"),
        ("payment_terms", "payment terms", "payment_terms"),
        ("payment_status", "payment status", "payment_status"),
        ("payment_method", "payment method", "payment_method"),
    )
    for attr, label, field_name in checks:
        if not _present(getattr(invoice, attr)) and not _excused(invoice, field_name):
            missing.append((label, field_name))
    if invoice.invoice_date is None and not _unparsed_numeric(invoice):
        missing.append(("invoice date", "invoice_date"))
    if invoice.due_date is None and not _excused(invoice, "due_date"):
        missing.append(("due date", "due_date"))
    if invoice.subtotal is None:
        missing.append(("subtotal", "subtotal"))
    if invoice.taxable_amount is None:
        missing.append(("total taxable amount", "taxable_amount"))
    if invoice.grand_total is None:
        missing.append(("grand total", "grand_total"))
    if invoice.invoice_type not in _UNTAXED_TYPES and invoice.tax_total is None:
        missing.append(("total GST", "tax_total"))
    missing.extend(_missing_lines(invoice))
    return [
        Finding("missing_field", "BLOCKING", _missing_sentence(label), field_name)
        for label, field_name in missing
    ]


def _missing_sentence(label: str) -> str:
    """Return a readable sentence for one empty required field."""
    if label == "payment terms":
        return "Payment terms are missing."
    return f"The {label} is missing."


def _present(value: object) -> bool:
    """Return whether a reviewed text value was entered."""
    return value is not None and str(value).strip() != ""


def _excused(invoice: ReviewedInvoice, key: str) -> bool:
    """Return whether the clerk confirmed this absence.

    A tax invoice or proforma still needs a supplier GSTIN. Unregistered is
    accepted only for a bill of supply or a non-GST invoice.
    """
    if key not in invoice.accepted_absences:
        return False
    if key == "supplier_gstin" and invoice.invoice_type not in _UNTAXED_TYPES:
        return False
    return True


def _missing_lines(invoice: ReviewedInvoice) -> list[tuple[str, str]]:
    """Return the line parts a clerk still has to enter.

    A blank unit or taxable value is left as it was extracted. It is not an
    error.
    """
    if not invoice.lines:
        return [("line", "line")]
    missing: list[tuple[str, str]] = []
    untaxed = invoice.invoice_type in _UNTAXED_TYPES
    for index, line in enumerate(invoice.lines, start=1):
        parts: tuple[tuple[bool, str, str], ...] = (
            (not _present(line.description), "description", "description"),
            (not _present(line.hsn_sac), "HSN/SAC code", "hsn"),
            (line.quantity is None, "quantity", "quantity"),
            (line.unit_price is None, "rate", "rate"),
            (line.gst_rate is None and not untaxed, "GST rate", "gst_rate"),
            (line.gst_amount is None and not untaxed, "GST amount", "gst"),
            (line.line_total is None, "total", "total"),
        )
        missing.extend(
            (f"line {index} {label}", "line")
            for blank, label, suffix in parts
            if blank and not _excused(invoice, f"line_{index}_{suffix}")
        )
    return missing


def _identity(invoice: ReviewedInvoice) -> list[Finding]:
    """Check GSTIN shape, invoice number, and the closed lists of choices."""
    findings: list[Finding] = []
    if invoice.invoice_type and invoice.invoice_type not in _INVOICE_TYPES:
        findings.append(
            Finding(
                "invalid_invoice_type",
                "BLOCKING",
                "Invoice type must be Tax invoice, Bill of supply, Non-GST invoice, or Proforma.",
                "invoice_type",
            )
        )
    if (
        invoice.invoice_type == "tax_invoice"
        and invoice.invoice_number_raw
        and _TAX_INVOICE_NUMBER.fullmatch(invoice.invoice_number_raw.strip()) is None
    ):
        findings.append(
            Finding(
                "invalid_invoice_number",
                "BLOCKING",
                "A tax invoice number must be 1 to 16 letters, digits, hyphens, or slashes.",
                "invoice_number",
                actual_value=invoice.invoice_number_raw,
            )
        )
    if (
        invoice.supplier_gstin
        and not gstin_shape(invoice.supplier_gstin)
        and not invoice.supplier_gstin_approved
    ):
        findings.append(
            Finding(
                "invalid_supplier_gstin",
                "BLOCKING",
                "The supplier GSTIN is not a 15-character GSTIN.",
                "supplier_gstin",
                actual_value=invoice.supplier_gstin,
            )
        )
    if (
        invoice.customer_gstin
        and not gstin_shape(invoice.customer_gstin)
        and not invoice.customer_gstin_approved
    ):
        findings.append(
            Finding(
                "invalid_customer_gstin",
                "BLOCKING",
                "The customer GSTIN is not a 15-character GSTIN.",
                "customer_gstin",
                actual_value=invoice.customer_gstin,
            )
        )
    if invoice.supplier_phone and _digit_count(invoice.supplier_phone) < 8:
        findings.append(
            Finding(
                "invalid_supplier_phone",
                "BLOCKING",
                "The supplier phone number needs at least 8 digits.",
                "supplier_phone",
            )
        )
    if invoice.supplier_email and not _email_shape(invoice.supplier_email):
        findings.append(
            Finding(
                "invalid_supplier_email",
                "BLOCKING",
                "The supplier email is not an email address.",
                "supplier_email",
            )
        )
    if invoice.reverse_charge and invoice.reverse_charge not in {"yes", "no"}:
        findings.append(
            Finding(
                "invalid_reverse_charge",
                "BLOCKING",
                "Reverse charge must be Yes or No.",
                "reverse_charge",
            )
        )
    if invoice.payment_status and invoice.payment_status not in _PAYMENT_STATUS:
        findings.append(
            Finding(
                "invalid_payment_status",
                "BLOCKING",
                "Payment status must be Paid, Partially paid, Unpaid, or Unknown.",
                "payment_status",
            )
        )
    if invoice.payment_method and invoice.payment_method not in _PAYMENT_METHOD:
        findings.append(
            Finding(
                "invalid_payment_method",
                "BLOCKING",
                "Payment method must be Cash, Bank transfer, UPI, Cheque, Card, or Unknown.",
                "payment_method",
            )
        )
    return findings


def _digit_count(value: str) -> int:
    """Count digits in a phone number, ignoring spaces and punctuation."""
    return sum(1 for char in value if char.isdigit())


def _email_shape(value: str) -> bool:
    """Return whether the text has one @ and a dot in the domain."""
    local, separator, domain = value.partition("@")
    return bool(separator and local and "." in domain and " " not in value)


def _unparsed_numeric(invoice: ReviewedInvoice) -> bool:
    """Return whether the invoice date text is present but not a date."""
    parsed, _ambiguous = parse_invoice_date(invoice.invoice_date_raw, uk_context=invoice.uk_context)
    return invoice.invoice_date is None and invoice.invoice_date_raw is not None and parsed is None


def _dates(
    invoice: ReviewedInvoice,
    today: date,
    future_tolerance_days: int,
    max_invoice_age_days: int,
) -> list[Finding]:
    """Check the invoice date and the due date."""
    findings: list[Finding] = []
    parsed, ambiguous = parse_invoice_date(invoice.invoice_date_raw, uk_context=invoice.uk_context)
    if invoice.invoice_date_raw and parsed is None:
        findings.append(
            Finding(
                "unparsed_date",
                "BLOCKING",
                "The invoice date could not be read as a day/month/year date.",
                "invoice_date",
                actual_value=invoice.invoice_date_raw,
            )
        )
    if ambiguous and parsed is not None and not invoice.invoice_date_confirmed:
        findings.append(
            Finding(
                "ambiguous_date",
                "WARNING",
                "The numeric date could be read two ways. Confirm the day and month.",
                "invoice_date",
                actual_value=invoice.invoice_date_raw,
            )
        )
    if invoice.invoice_date is not None:
        if invoice.invoice_date > today + timedelta(days=future_tolerance_days):
            findings.append(
                Finding(
                    "future_date",
                    "BLOCKING",
                    "The invoice date is suspicious. It is in the future.",
                    "invoice_date",
                    actual_value=invoice.invoice_date.isoformat(),
                )
            )
        oldest = today - timedelta(days=max_invoice_age_days)
        if invoice.invoice_date < oldest:
            findings.append(
                Finding(
                    "suspicious_date",
                    "BLOCKING",
                    "The invoice date is suspicious. It is older than the allowed age.",
                    "invoice_date",
                    actual_value=invoice.invoice_date.isoformat(),
                )
            )
    if (
        invoice.due_date is not None
        and invoice.invoice_date is not None
        and invoice.due_date < invoice.invoice_date
    ):
        findings.append(
            Finding(
                "due_before_invoice",
                "BLOCKING",
                "The due date is before the invoice date.",
                "due_date",
            )
        )
    return findings


def _money(invoice: ReviewedInvoice, minor_units: int) -> list[Finding]:
    """Check totals, tax, and the supplier approval limit."""
    findings: list[Finding] = []
    if invoice.grand_total is not None and invoice.grand_total < 0:
        findings.append(
            Finding(
                "negative_total",
                "BLOCKING",
                "A negative total is outside the invoices this version can approve.",
                "grand_total",
                actual_value=format(invoice.grand_total, "f"),
            )
        )
    if (
        invoice.threshold is not None
        and invoice.grand_total is not None
        and invoice.grand_total >= invoice.threshold
    ):
        findings.append(
            Finding(
                "high_value",
                "INFORMATION",
                "The total is at or above the approval threshold.",
                "grand_total",
                expected_value=format(invoice.threshold, "f"),
                actual_value=format(invoice.grand_total, "f"),
            )
        )
    slack = minor_tolerance(invoice.currency, minor_units)
    expected = _expected_total(invoice)
    header_matches = True
    if expected is not None and invoice.grand_total is not None:
        header_matches = abs(expected - invoice.grand_total) <= slack
        if not header_matches and not invoice.grand_total_approved:
            findings.append(
                Finding(
                    "arithmetic_mismatch",
                    "BLOCKING",
                    (
                        f"The amount should be {format(expected, 'f')}, "
                        f"but it is showing {format(invoice.grand_total, 'f')}."
                    ),
                    "grand_total",
                    expected_value=format(expected, "f"),
                    actual_value=format(invoice.grand_total, "f"),
                )
            )
    line_expected = _line_plus_tax(invoice, slack)
    if (
        header_matches
        and line_expected is not None
        and invoice.grand_total is not None
        and abs(line_expected - invoice.grand_total) > slack
    ):
        findings.append(
            Finding(
                "arithmetic_mismatch",
                "BLOCKING",
                "The line items plus tax do not equal the invoice total.",
                "grand_total",
                expected_value=format(line_expected, "f"),
                actual_value=format(invoice.grand_total, "f"),
            )
        )
    split = _gst_split(invoice)
    tax = invoice.tax_total
    if (
        not invoice.tax_total_approved
        and split is not None
        and tax is not None
        and abs(split - tax) > slack
    ):
        findings.append(
            Finding(
                "gst_split_mismatch",
                "BLOCKING",
                f"The amount should be {format(split, 'f')}, but it is showing {format(tax, 'f')}.",
                "tax_total",
                expected_value=format(split, "f"),
                actual_value=format(tax, "f"),
            )
        )
    if invoice.supplier_matched:
        findings.extend(_supplier_limit(invoice))
    return findings


def _gst_split(invoice: ReviewedInvoice) -> Decimal | None:
    """Return CGST + SGST + IGST when the invoice itemises a split.

    A missing component is zero and does not raise this check on its own.
    The sum is compared with the total GST only when at least one component
    is present and not zero.
    """
    parts = (invoice.cgst_amount, invoice.sgst_amount, invoice.igst_amount)
    if all(part is None or part == 0 for part in parts):
        return None
    return sum((part or Decimal("0") for part in parts), Decimal("0"))


def _line_plus_tax(invoice: ReviewedInvoice, slack: Decimal) -> Decimal | None:
    """Return the grand total implied by the line totals.

    When the line totals already match the grand total, within tolerance, the
    lines are treated as tax-inclusive. Otherwise the result is the line totals
    plus tax.
    """
    if (
        invoice.grand_total is None
        or not invoice.lines
        or any(line.line_total is None for line in invoice.lines)
    ):
        return None
    line_sum = sum(
        (line.line_total for line in invoice.lines if line.line_total is not None),
        Decimal("0"),
    )
    if abs(line_sum - invoice.grand_total) <= slack:
        return invoice.grand_total
    tax = _present_or_zero(zero_when_absent("tax_total", invoice.tax_total))
    discount = _present_or_zero(zero_when_absent("discount_amount", invoice.discount_amount))
    charges = _present_or_zero(zero_when_absent("additional_charges", invoice.additional_charges))
    return line_sum - discount + charges + tax


def _supplier_limit(invoice: ReviewedInvoice) -> list[Finding]:
    """Block a total above the supplier's own approval limit.

    Equal to the limit is allowed. A missing limit is blocked. A limit in
    another currency is not compared and does not block.
    """
    if not invoice.supplier_limit_configured or invoice.supplier_threshold is None:
        return [
            Finding(
                "supplier_limit_missing",
                "BLOCKING",
                "This supplier has no approval limit.",
                "grand_total",
            )
        ]
    if invoice.currency != invoice.supplier_threshold_currency:
        return []
    if invoice.grand_total is not None and invoice.grand_total > invoice.supplier_threshold:
        return [
            Finding(
                "supplier_limit_exceeded",
                "BLOCKING",
                "The total is above this supplier's approval limit and cannot be approved.",
                "grand_total",
                expected_value=format(invoice.supplier_threshold, "f"),
                actual_value=format(invoice.grand_total, "f"),
            )
        ]
    return []


def _present_or_zero(amount: Decimal | None) -> Decimal:
    """Return the decimal, using zero only when the amount is absent."""
    if amount is None:
        return Decimal("0.00")
    return amount


def _expected_total(invoice: ReviewedInvoice) -> Decimal | None:
    """Return subtotal minus discount, plus charges, plus GST unless tax is inclusive.

    An unknown treatment uses the same sum as exclusive.
    """
    if invoice.subtotal is None or invoice.tax_treatment not in {
        "exclusive",
        "inclusive",
        "unknown",
    }:
        return None
    discount = _present_or_zero(zero_when_absent("discount_amount", invoice.discount_amount))
    charges = _present_or_zero(zero_when_absent("additional_charges", invoice.additional_charges))
    tax = _present_or_zero(zero_when_absent("tax_total", invoice.tax_total))
    net = invoice.subtotal - discount + charges
    if invoice.tax_treatment == "inclusive":
        return net
    return net + tax


def _supplier_and_po(invoice: ReviewedInvoice) -> list[Finding]:
    """Check the supplier match and a required purchase order."""
    findings: list[Finding] = []
    if not invoice.supplier_matched:
        findings.append(
            Finding(
                "unknown_supplier",
                "BLOCKING",
                "No exact supplier match was found. An administrator can add the supplier.",
                "supplier",
            )
        )
    if invoice.po_required:
        reference = (invoice.po_reference or "").strip()
        if not reference or reference.casefold() in _NOT_A_PURCHASE_ORDER:
            findings.append(
                Finding(
                    "purchase_order_required",
                    "BLOCKING",
                    "This supplier requires a purchase order, and the invoice does not have one.",
                    "po_reference",
                )
            )
        elif invoice.po_already_used:
            findings.append(
                Finding(
                    "purchase_order_used",
                    "BLOCKING",
                    "This purchase order is already used.",
                    "po_reference",
                    actual_value=reference,
                )
            )
        elif invoice.po_valid is False:
            findings.append(
                Finding(
                    "purchase_order_invalid",
                    "BLOCKING",
                    "The purchase order is not an open order for this supplier.",
                    "po_reference",
                    actual_value=reference,
                )
            )
    return findings


def _duplicates(invoice: ReviewedInvoice) -> list[Finding]:
    """Report a confirmed or potential duplicate."""
    findings: list[Finding] = []
    if invoice.duplicate_confirmed:
        findings.append(
            Finding(
                "duplicate_confirmed",
                "BLOCKING",
                "A duplicate was confirmed, so this invoice cannot be approved.",
                "duplicate",
            )
        )
    if invoice.duplicate_exact_blocking:
        findings.append(
            Finding(
                "duplicate_exact_file",
                "BLOCKING",
                "The same file is already approved or waiting for approval.",
                "duplicate",
            )
        )
    if invoice.duplicate_identity_blocking:
        findings.append(
            Finding(
                "duplicate_invoice_identity",
                "BLOCKING",
                "This supplier and invoice number are already approved or waiting for approval.",
                "invoice_number",
            )
        )
    if invoice.duplicate_potential:
        findings.append(
            Finding(
                "duplicate_potential",
                "WARNING",
                "A possible duplicate needs a decision before approval.",
                "duplicate",
            )
        )
    return findings
