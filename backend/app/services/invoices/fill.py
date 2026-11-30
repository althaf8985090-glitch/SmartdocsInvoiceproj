"""Turn a clerk's missing-field action into a reviewed value.

The extraction JSON is not changed. Calculations use decimal.Decimal.

"""

from __future__ import annotations

import re
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from bson.decimal128 import Decimal128

from app.core.money import money_from_bson
from app.services.errors import TransitionRejected
from app.services.validation.rules import parse_invoice_date

LEAVE_BLANK = "__leave_blank__"
UNREGISTERED = "__unregistered__"
NOT_APPLICABLE = "__not_applicable__"
NO_DISCOUNT = "__no_discount__"
CALCULATE = "__calculate__"
FROM_TERMS = "__from_payment_terms__"
GENERATE = "__generate__"

_LEAVE_BLANK = frozenset(
    {
        "supplier_phone",
        "supplier_email",
        "due_date",
        "amount_in_words",
        "payment_terms",
        "customer_gstin",
        "customer_billing_address",
        "customer_shipping_address",
        "customer_state",
    }
)
_NOT_MANDATORY = frozenset(
    {
        "due_date",
        "customer_gstin",
        "customer_billing_address",
        "customer_shipping_address",
        "customer_state",
    }
)
_NOT_APPLICABLE = frozenset({"customer_shipping_address", "customer_gstin"})
_HEADER_ROLLUP = frozenset(
    {
        "subtotal",
        "discount_amount",
        "taxable_amount",
        "cgst_amount",
        "sgst_amount",
        "igst_amount",
        "tax_total",
    }
)
_LINE_COLUMNS = {
    "description": "description",
    "hsn": "hsn_sac",
    "quantity": "quantity",
    "unit": "unit",
    "rate": "unit_price",
    "discount": "discount",
    "taxable": "taxable_value",
    "gst_rate": "gst_rate",
    "gst": "gst_amount",
    "cgst": "cgst",
    "sgst": "sgst",
    "igst": "igst",
    "total": "line_total",
}
_MONEY = Decimal("0.01")
_DAY_COUNT = re.compile(r"(\d+)\s*days?", re.IGNORECASE)
_BELOW_TWENTY = (
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
)
_TENS = (
    "",
    "",
    "twenty",
    "thirty",
    "forty",
    "fifty",
    "sixty",
    "seventy",
    "eighty",
    "ninety",
)


def resolve_clerk_actions(
    row: dict[str, object],
    lines: list[dict[str, object]],
    fields: dict[str, str],
) -> tuple[dict[str, str], dict[str, str], list[str]]:
    """Replace action tokens with values the correction path can store.

    Args:
        row: Reviewed invoice. Used when a calculation needs a stored value.
        lines: Current line documents, including amounts already on the invoice.
        fields: The clerk's correction. Tokens are replaced in the returned copy.

    Returns:
        Concrete field values, audit labels for a confirmed absence, and the
        full absence list to store.

    Raises:
        TransitionRejected: The action does not apply, or a calculation is
            missing an amount it needs.
    """
    resolved = dict(fields)
    labels: dict[str, str] = {}
    absences = {str(item) for item in row.get("accepted_absences") or [] if item}
    for name, value in fields.items():
        token = value.strip()
        key = _absence_key(name)
        if token in {LEAVE_BLANK, UNREGISTERED, NOT_APPLICABLE}:
            _accept_absence(name, token)
            resolved[name] = ""
            label = _absence_label(token)
            # The button beside these fields is Not mandatory.
            if token == LEAVE_BLANK and name in _NOT_MANDATORY:
                label = "Not mandatory"
            labels[name] = label
            labels[key] = label
            absences.add(key)
            continue
        if token == NO_DISCOUNT:
            if not _is_discount(name):
                raise TransitionRejected("That action is not available for this field.")
            resolved[name] = "0.00"
            absences.discard(key)
            continue
        if token == FROM_TERMS:
            if name != "due_date":
                raise TransitionRejected("That action is not available for this field.")
            resolved[name] = _due_from_terms(row, resolved)
            absences.discard(key)
            continue
        if token == GENERATE:
            if name != "amount_in_words":
                raise TransitionRejected("That action is not available for this field.")
            resolved[name] = _words_for(row, resolved)
            absences.discard(key)
            continue
        if token == CALCULATE:
            absences.discard(key)
            continue
        if token.startswith("__"):
            raise TransitionRejected("That action is not available for this field.")
        absences.discard(key)
    _calculate(row, lines, resolved)
    return resolved, labels, sorted(absences)


def _accept_absence(name: str, token: str) -> None:
    """Refuse an absence token on a field that does not offer it."""
    if token == LEAVE_BLANK and name in _LEAVE_BLANK:
        return
    if token == UNREGISTERED and name == "supplier_tax_number_reviewed":
        return
    parsed = _line_parts(name)
    if token == NOT_APPLICABLE and (
        name in _NOT_APPLICABLE or (parsed is not None and parsed[1] in {"hsn", "unit", "quantity"})
    ):
        return
    raise TransitionRejected("That action is not available for this field.")


def _absence_label(token: str) -> str:
    """Return the audit sentence for one confirmed absence."""
    if token == LEAVE_BLANK:
        return "Left blank"
    if token == UNREGISTERED:
        return "Unregistered"
    return "Not applicable"


def _absence_key(name: str) -> str:
    """Return the key the rules use for one correction field."""
    if name == "supplier_tax_number_reviewed":
        return "supplier_gstin"
    parsed = _line_parts(name)
    if parsed is None:
        return name
    number, suffix = parsed
    return f"line_{number}_{suffix}"


def _is_discount(name: str) -> bool:
    """Return whether the field is a header or line discount."""
    if name == "discount_amount":
        return True
    parsed = _line_parts(name)
    return parsed is not None and parsed[1] == "discount"


def _calculate(
    row: dict[str, object], lines: list[dict[str, object]], fields: dict[str, str]
) -> None:
    """Fill every calculate token from the lines and the header."""
    pending = {name for name, value in fields.items() if value.strip() == CALCULATE}
    line_order = {"taxable": 0, "cgst": 1, "sgst": 1, "igst": 1, "gst": 1, "total": 2}
    line_names = sorted(
        (name for name in pending if _line_parts(name) is not None),
        key=lambda name: line_order.get(_line_parts(name)[1], 9),  # type: ignore[index]
    )
    for name in line_names:
        parsed = _line_parts(name)
        if parsed is None or fields.get(name, "").strip() != CALCULATE:
            continue
        number, suffix = parsed
        if suffix == "taxable":
            fields[_field_name(number, "taxable")] = _money(_line_taxable(lines, fields, number))
            pending.discard(name)
        elif suffix in {"cgst", "sgst", "igst", "gst"}:
            cgst, sgst, igst, gst, split = _line_gst(row, lines, fields, number)
            gst_key = _field_name(number, "gst")
            fields[gst_key] = _money(gst)
            pending.discard(gst_key)
            if split:
                for part, amount in (("cgst", cgst), ("sgst", sgst), ("igst", igst)):
                    key = _field_name(number, part)
                    fields[key] = _money(amount)
                    pending.discard(key)
            else:
                for part in ("cgst", "sgst", "igst"):
                    pending.discard(_field_name(number, part))
        elif suffix == "total":
            fields[_field_name(number, "total")] = _money(_line_total(lines, fields, number))
            pending.discard(name)
        else:
            raise TransitionRejected("That action is not available for this field.")
    if pending & _HEADER_ROLLUP:
        rolled = _header_totals(lines, fields)
        for key, amount in rolled.items():
            fields[key] = _money(amount)
        pending -= _HEADER_ROLLUP
    if "grand_total" in pending:
        fields["grand_total"] = _money(_grand_total(row, fields))
        pending.discard("grand_total")
    if pending:
        raise TransitionRejected("That action is not available for this field.")


def _line_taxable(lines: list[dict[str, object]], fields: dict[str, str], number: int) -> Decimal:
    """Return quantity times rate, minus discount."""
    quantity = _line_decimal(lines, fields, number, "quantity")
    rate = _line_decimal(lines, fields, number, "rate")
    discount = _line_decimal(lines, fields, number, "discount") or Decimal("0")
    if quantity is None or rate is None:
        raise TransitionRejected("Enter the quantity and the rate before calculating.")
    return _paise(quantity * rate - discount)


def _line_gst(
    row: dict[str, object],
    lines: list[dict[str, object]],
    fields: dict[str, str],
    number: int,
) -> tuple[Decimal, Decimal, Decimal, Decimal, bool]:
    """Return CGST, SGST, IGST, the GST amount, and whether the split applies.

    The GST amount is the taxable value times the rate. CGST and SGST apply
    when the supplier state and the place of supply match. IGST applies when
    they differ. Either state missing leaves the split unset.
    """
    taxable = _line_decimal(lines, fields, number, "taxable")
    rate = _line_decimal(lines, fields, number, "gst_rate")
    if taxable is None or rate is None:
        raise TransitionRejected("Enter the taxable value and the GST rate before calculating.")
    tax = _paise(taxable * rate / Decimal("100"))
    supplier_state = _chosen(row, fields, "supplier_state")
    place = _chosen(row, fields, "place_of_supply")
    if not supplier_state or not place:
        return Decimal("0.00"), Decimal("0.00"), Decimal("0.00"), tax, False
    if supplier_state.casefold() == place.casefold():
        half = _paise(tax / Decimal("2"))
        return half, tax - half, Decimal("0.00"), tax, True
    return Decimal("0.00"), Decimal("0.00"), tax, tax, True


def _line_total(lines: list[dict[str, object]], fields: dict[str, str], number: int) -> Decimal:
    """Return the taxable value plus the line GST amounts."""
    taxable = _line_decimal(lines, fields, number, "taxable")
    if taxable is None:
        raise TransitionRejected("Enter the taxable value before calculating the line total.")
    split = Decimal("0")
    for suffix in ("cgst", "sgst", "igst"):
        split += _line_decimal(lines, fields, number, suffix) or Decimal("0")
    gst = _line_decimal(lines, fields, number, "gst") or Decimal("0")
    return _paise(taxable + (split if split else gst))


def _header_totals(lines: list[dict[str, object]], fields: dict[str, str]) -> dict[str, Decimal]:
    """Sum the lines into the header amounts. Currencies are not mixed here."""
    subtotal = Decimal("0")
    discount = Decimal("0")
    taxable = Decimal("0")
    cgst = Decimal("0")
    sgst = Decimal("0")
    igst = Decimal("0")
    tax = Decimal("0")
    numbers = _line_numbers(lines, fields)
    if not numbers:
        raise TransitionRejected("Add a line before calculating the totals.")
    for number in numbers:
        quantity = _line_decimal(lines, fields, number, "quantity")
        rate = _line_decimal(lines, fields, number, "rate")
        line_discount = _line_decimal(lines, fields, number, "discount") or Decimal("0")
        line_taxable = _line_decimal(lines, fields, number, "taxable")
        if quantity is not None and rate is not None:
            subtotal += quantity * rate
        elif line_taxable is not None:
            subtotal += line_taxable + line_discount
        else:
            raise TransitionRejected("Enter the line quantity and rate before calculating.")
        discount += line_discount
        taxable += line_taxable or Decimal("0")
        line_cgst = _line_decimal(lines, fields, number, "cgst") or Decimal("0")
        line_sgst = _line_decimal(lines, fields, number, "sgst") or Decimal("0")
        line_igst = _line_decimal(lines, fields, number, "igst") or Decimal("0")
        line_split = line_cgst + line_sgst + line_igst
        line_gst = _line_decimal(lines, fields, number, "gst") or Decimal("0")
        cgst += line_cgst
        sgst += line_sgst
        igst += line_igst
        tax += line_split if line_split else line_gst
    return {
        "subtotal": _paise(subtotal),
        "discount_amount": _paise(discount),
        "taxable_amount": _paise(taxable),
        "cgst_amount": _paise(cgst),
        "sgst_amount": _paise(sgst),
        "igst_amount": _paise(igst),
        "tax_total": _paise(tax),
    }


def _grand_total(row: dict[str, object], fields: dict[str, str]) -> Decimal:
    """Return taxable value plus tax plus additional charges."""
    taxable = _header_decimal(row, fields, "taxable_amount")
    tax = _header_decimal(row, fields, "tax_total") or Decimal("0")
    charges = _header_decimal(row, fields, "additional_charges") or Decimal("0")
    if taxable is None:
        subtotal = _header_decimal(row, fields, "subtotal")
        discount = _header_decimal(row, fields, "discount_amount") or Decimal("0")
        if subtotal is None:
            raise TransitionRejected("Enter the taxable amount before calculating the total.")
        taxable = subtotal - discount
    return _paise(taxable + tax + charges)


def _due_from_terms(row: dict[str, object], fields: dict[str, str]) -> str:
    """Return the invoice date plus the number of days named in the terms."""
    terms = _chosen(row, fields, "payment_terms")
    found = _DAY_COUNT.search(terms or "")
    if found is None:
        raise TransitionRejected("Payment terms do not name a number of days.")
    raw_date = _chosen(row, fields, "invoice_date_raw")
    parsed, _ambiguous = parse_invoice_date(raw_date, uk_context=_uk_context(row, fields))
    if parsed is None:
        raise TransitionRejected("Enter the invoice date before calculating the due date.")
    return (parsed + timedelta(days=int(found.group(1)))).isoformat()


def _words_for(row: dict[str, object], fields: dict[str, str]) -> str:
    """Return the grand total in words for its currency."""
    amount = _header_decimal(row, fields, "grand_total")
    if amount is None:
        raise TransitionRejected("Enter the grand total before writing the amount in words.")
    currency = (_chosen(row, fields, "currency") or "").upper()
    return amount_in_words(amount, currency)


def amount_in_words(amount: Decimal, currency: str) -> str:
    """Return a short words form of one money amount.

    INR uses lakh and crore. Other currencies use thousand and million.
    The minor unit is paise, pence, or cents.
    """
    rounded = _paise(amount)
    major = int(rounded)
    minor = int((rounded - Decimal(major)) * 100)
    words = _indian(major) if currency == "INR" else _international(major)
    if currency == "INR":
        sentence = f"Rupees {words}"
        if minor:
            sentence = f"{sentence} and {_indian(minor)} paise"
        return f"{sentence} only"
    unit, minor_name = _CURRENCY_WORDS.get(currency, (currency or "units", "cents"))
    sentence = f"{words.capitalize()} {unit}"
    if minor:
        sentence = f"{sentence} and {_international(minor)} {minor_name}"
    return sentence


_CURRENCY_WORDS = {
    "GBP": ("pounds", "pence"),
    "USD": ("dollars", "cents"),
    "EUR": ("euros", "cents"),
}


def _indian(number: int) -> str:
    """Return an Indian grouping of a whole number."""
    if number < 1000:
        return _under_thousand(number)
    parts: list[str] = []
    crore, rest = divmod(number, 10_000_000)
    lakh, rest = divmod(rest, 100_000)
    thousand, rest = divmod(rest, 1000)
    if crore:
        parts.append(f"{_under_thousand(crore)} crore")
    if lakh:
        parts.append(f"{_under_thousand(lakh)} lakh")
    if thousand:
        parts.append(f"{_under_thousand(thousand)} thousand")
    if rest:
        parts.append(_under_thousand(rest))
    return " ".join(parts)


def _international(number: int) -> str:
    """Return a thousand-grouped whole number."""
    if number < 1000:
        return _under_thousand(number)
    millions, rest = divmod(number, 1_000_000)
    thousands, rest = divmod(rest, 1000)
    parts: list[str] = []
    if millions:
        parts.append(f"{_under_thousand(millions)} million")
    if thousands:
        parts.append(f"{_under_thousand(thousands)} thousand")
    if rest:
        parts.append(_under_thousand(rest))
    return " ".join(parts)


def _under_thousand(number: int) -> str:
    """Return the words for a number below one thousand."""
    hundreds, rest = divmod(number, 100)
    if hundreds and rest:
        return f"{_BELOW_TWENTY[hundreds]} hundred and {_under_hundred(rest)}"
    if hundreds:
        return f"{_BELOW_TWENTY[hundreds]} hundred"
    return _under_hundred(rest)


def _under_hundred(number: int) -> str:
    """Return the words for a number below one hundred."""
    if number < 20:
        return _BELOW_TWENTY[number]
    tens, ones = divmod(number, 10)
    if ones:
        return f"{_TENS[tens]}-{_BELOW_TWENTY[ones]}"
    return _TENS[tens]


def _line_numbers(lines: list[dict[str, object]], fields: dict[str, str]) -> list[int]:
    """Return every line number already stored or named in this correction."""
    numbers = {int(str(line.get("line_number") or 0)) for line in lines}
    numbers.discard(0)
    for name in fields:
        parsed = _line_parts(name)
        if parsed is not None:
            numbers.add(parsed[0])
    return sorted(numbers)


def _line_decimal(
    lines: list[dict[str, object]],
    fields: dict[str, str],
    number: int,
    suffix: str,
) -> Decimal | None:
    """Return a line amount from the correction, then from the stored line."""
    name = _field_name(number, suffix)
    if name in fields and fields[name].strip() and not fields[name].strip().startswith("__"):
        return _parse_decimal(fields[name])
    column = _LINE_COLUMNS[suffix]
    for line in lines:
        if int(str(line.get("line_number") or 0)) == number:
            return _stored_decimal(line.get(column))
    return None


def _header_decimal(row: dict[str, object], fields: dict[str, str], name: str) -> Decimal | None:
    """Return a header amount from the correction, then from the invoice."""
    if name in fields and fields[name].strip() and not fields[name].strip().startswith("__"):
        return _parse_decimal(fields[name])
    return _stored_decimal(row.get(name))


def _chosen(row: dict[str, object], fields: dict[str, str], name: str) -> str | None:
    """Return a text value from the correction, then from the invoice."""
    if name in fields and fields[name].strip() and not fields[name].strip().startswith("__"):
        return fields[name].strip()
    value = row.get(name)
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _uk_context(row: dict[str, object], fields: dict[str, str]) -> bool:
    """Use day-first dates for INR, GBP, or a GSTIN-shaped seller number."""
    currency = (_chosen(row, fields, "currency") or "").upper()
    tax = _chosen(row, fields, "supplier_tax_number_reviewed") or ""
    return currency in {"GBP", "INR"} or tax.startswith("GB") or len(tax) == 15


def _field_name(number: int, suffix: str) -> str:
    """Return the correction key the review screen uses for one line part."""
    if number == 1:
        return f"line_{suffix}"
    return f"line_{number}_{suffix}"


def _line_parts(name: str) -> tuple[int, str] | None:
    """Return the line number and suffix for a correction key, or None."""
    if not name.startswith("line_"):
        return None
    rest = name[len("line_") :]
    number = 1
    if rest[:1].isdigit():
        digits, _, tail = rest.partition("_")
        if digits.isdigit() and tail:
            number = int(digits)
            rest = tail
    if rest not in _LINE_COLUMNS or number < 1:
        return None
    return number, rest


def _parse_decimal(value: str) -> Decimal:
    """Read a decimal string. A token or a word is refused."""
    try:
        amount = Decimal(value.strip())
    except Exception as exc:
        raise TransitionRejected("Enter the amount as a decimal number.") from exc
    return amount


def _stored_decimal(value: object) -> Decimal | None:
    """Read a stored money value without using a binary float."""
    if value is None or value == "":
        return None
    if isinstance(value, Decimal128):
        return money_from_bson(value)
    if isinstance(value, Decimal):
        return value
    if isinstance(value, str):
        return Decimal(value)
    return None


def _paise(amount: Decimal) -> Decimal:
    """Round a calculated amount to the minor unit."""
    return amount.quantize(_MONEY, rounding=ROUND_HALF_UP)


def _money(amount: Decimal) -> str:
    """Return a calculated amount as a decimal string."""
    return format(_paise(amount), "f")
