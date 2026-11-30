"""Shared extraction result.

Amounts are decimal strings. A binary float is rejected so a model response
cannot become an IEEE currency value before it is reviewed.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Confidence = Literal["high", "medium", "low", "unknown"]


def _short_text(value: object, limit: int) -> str | None:
    """Return a single-line reference, or None when it is empty or too long."""
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    if not text or len(text) > limit:
        return None
    return text


def _choice(value: object, allowed: dict[str, str]) -> str | None:
    """Return the canonical label, or None when the model used another word."""
    if value is None:
        return None
    if not isinstance(value, str):
        return None
    return allowed.get(" ".join(value.split()).casefold())


def parse_amount(value: object) -> str | None:
    """Read one amount without discarding the rest of the extraction.

    Thousands separators are removed. A JSON number is taken from its shortest
    decimal text and kept only with at most four decimal places. Anything else
    is left empty.

    Args:
        value: Model output for one amount. None means the value was absent.

    Returns:
        A plain decimal string, or None when the value cannot be kept.
    """
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, float):
        text = str(value)
    elif isinstance(value, int):
        text = str(value)
    elif isinstance(value, str):
        text = value.strip().replace(",", "").replace(" ", "")
        if text.startswith(("₹", "$", "£")):
            text = text[1:].strip()
        if text.endswith("%"):
            text = text[:-1].strip()
    else:
        return None
    try:
        amount = Decimal(text)
    except InvalidOperation:
        return None
    if amount.as_tuple().exponent < -4:
        return None
    return format(amount, "f")


class LineExtraction(BaseModel):
    """One extracted invoice line. Totals stay strings until review."""

    model_config = ConfigDict(extra="ignore")

    description: str | None = None
    hsn_sac: str | None = None
    quantity: str | None = None
    unit: str | None = None
    unit_price: str | None = None
    discount: str | None = None
    taxable_value: str | None = None
    gst_rate: str | None = None
    gst_amount: str | None = None
    cgst: str | None = None
    sgst: str | None = None
    igst: str | None = None
    line_total: str | None = None
    confidence: Confidence = "unknown"

    @field_validator("confidence", mode="before")
    @classmethod
    def known_confidence(cls, value: object) -> str:
        """Keep a known score and treat any other score as unknown."""
        if isinstance(value, str):
            text = value.strip().lower()
            if text in {"high", "medium", "low", "unknown"}:
                return text
        return "unknown"

    @field_validator("description", "unit", mode="before")
    @classmethod
    def line_text(cls, value: object) -> str | None:
        """Keep a short line label and drop a paragraph."""
        return _short_text(value, 240)

    @field_validator("hsn_sac", mode="before")
    @classmethod
    def classification_code(cls, value: object) -> str | None:
        """Keep an HSN or SAC code and drop surrounding words."""
        return _short_text(value, 12)

    @field_validator(
        "quantity",
        "unit_price",
        "discount",
        "taxable_value",
        "gst_rate",
        "gst_amount",
        "cgst",
        "sgst",
        "igst",
        "line_total",
        mode="before",
    )
    @classmethod
    def amounts_are_decimal_strings(cls, value: object) -> str | None:
        """Reject a float before it can be stored as money."""
        if isinstance(value, str):
            value = value.replace("%", "")
        return parse_amount(value)


class StructuredExtractionResult(BaseModel):
    """The only shape a provider may return.

    `demonstration_data` is true only for the mock provider. Callers must
    show that label and must not describe the row as a model extraction.
    """

    model_config = ConfigDict(extra="ignore")

    supplier_name: str | None = None
    supplier_tax_number: str | None = None
    supplier_address: str | None = None
    supplier_state: str | None = None
    supplier_phone: str | None = None
    supplier_email: str | None = None
    customer_name: str | None = None
    customer_billing_address: str | None = None
    customer_shipping_address: str | None = None
    customer_gstin: str | None = None
    customer_state: str | None = None
    invoice_number_raw: str | None = None
    invoice_date_raw: str | None = None
    invoice_type: str | None = None
    due_date: str | None = None
    place_of_supply: str | None = None
    reverse_charge: str | None = None
    currency: str | None = None
    po_reference_raw: str | None = None
    subtotal: str | None = None
    discount_amount: str | None = None
    additional_charges: str | None = None
    taxable_amount: str | None = None
    cgst_amount: str | None = None
    sgst_amount: str | None = None
    igst_amount: str | None = None
    tax_total: str | None = None
    grand_total: str | None = None
    amount_in_words: str | None = None
    payment_terms: str | None = None
    payment_status: str | None = None
    payment_method: str | None = None
    document_kind: str = "invoice"
    lines: list[LineExtraction] = Field(default_factory=list)
    field_confidence: dict[str, Confidence] = Field(default_factory=dict)
    demonstration_data: bool = False

    @field_validator("lines", mode="before")
    @classmethod
    def lines_are_objects(cls, value: object) -> list[object]:
        """Drop a line that is not an object instead of rejecting the document."""
        if not isinstance(value, list):
            return []
        return [item for item in value if isinstance(item, dict)]

    @field_validator("field_confidence", mode="before")
    @classmethod
    def confidence_scores(cls, value: object) -> dict[str, str]:
        """Keep known scores and mark any other score unknown."""
        if not isinstance(value, dict):
            return {}
        allowed = {"high", "medium", "low", "unknown"}
        cleaned: dict[str, str] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                continue
            text = item.strip().lower() if isinstance(item, str) else ""
            cleaned[key] = text if text in allowed else "unknown"
        return cleaned

    @field_validator(
        "subtotal",
        "discount_amount",
        "additional_charges",
        "taxable_amount",
        "cgst_amount",
        "sgst_amount",
        "igst_amount",
        "tax_total",
        "grand_total",
        mode="before",
    )
    @classmethod
    def amounts_are_decimal_strings(cls, value: object) -> str | None:
        """Reject a float before it can be stored as money."""
        return parse_amount(value)

    @field_validator("supplier_tax_number", "customer_gstin", "po_reference_raw", mode="before")
    @classmethod
    def short_reference(cls, value: object) -> str | None:
        """Keep a printed reference and drop a paragraph the model invented."""
        return _short_text(value, 80)

    @field_validator(
        "supplier_address",
        "supplier_state",
        "customer_name",
        "customer_billing_address",
        "customer_shipping_address",
        "customer_state",
        "place_of_supply",
        "amount_in_words",
        "payment_terms",
        mode="before",
    )
    @classmethod
    def party_text(cls, value: object) -> str | None:
        """Keep a printed party or payment sentence and drop a long paragraph."""
        return _short_text(value, 300)

    @field_validator("supplier_phone", mode="before")
    @classmethod
    def phone_text(cls, value: object) -> str | None:
        """Keep a printed phone number."""
        return _short_text(value, 40)

    @field_validator("supplier_email", mode="before")
    @classmethod
    def email_text(cls, value: object) -> str | None:
        """Keep a printed email address."""
        return _short_text(value, 120)

    @field_validator("invoice_type", mode="before")
    @classmethod
    def invoice_type_value(cls, value: object) -> str | None:
        """Store tax invoice, bill of supply, or proforma, and leave the rest empty."""
        return _choice(
            value,
            {
                "tax invoice": "tax_invoice",
                "tax_invoice": "tax_invoice",
                "bill of supply": "bill_of_supply",
                "bill_of_supply": "bill_of_supply",
                "proforma": "proforma",
                "proforma invoice": "proforma",
                "proforma_invoice": "proforma",
                "non-gst invoice": "non_gst",
                "non gst invoice": "non_gst",
                "non_gst": "non_gst",
            },
        )

    @field_validator("reverse_charge", mode="before")
    @classmethod
    def reverse_charge_value(cls, value: object) -> str | None:
        """Store yes or no. Any other wording is left empty for the clerk."""
        return _choice(
            value,
            {"yes": "yes", "y": "yes", "true": "yes", "no": "no", "n": "no", "false": "no"},
        )

    @field_validator("payment_status", mode="before")
    @classmethod
    def payment_status_value(cls, value: object) -> str | None:
        """Store paid, partial, or unpaid."""
        return _choice(
            value,
            {
                "paid": "paid",
                "partial": "partial",
                "partially paid": "partial",
                "partially_paid": "partial",
                "unpaid": "unpaid",
                "unknown": "unknown",
            },
        )

    @field_validator("payment_method", mode="before")
    @classmethod
    def payment_method_value(cls, value: object) -> str | None:
        """Store cash, bank transfer, or UPI. NEFT, RTGS, and IMPS are bank transfers."""
        return _choice(
            value,
            {
                "cash": "cash",
                "bank transfer": "bank_transfer",
                "bank_transfer": "bank_transfer",
                "neft": "bank_transfer",
                "rtgs": "bank_transfer",
                "imps": "bank_transfer",
                "upi": "upi",
                "cheque": "cheque",
                "check": "cheque",
                "card": "card",
                "unknown": "unknown",
            },
        )

    @field_validator("document_kind", mode="before")
    @classmethod
    def document_kind_value(cls, value: object) -> str:
        """Mark a non-invoice and treat every other label as an invoice.

        A missing label stays an invoice so an older model response is not
        rejected as the wrong document.
        """
        if not isinstance(value, str) or not value.strip():
            return "invoice"
        text = " ".join(value.split()).casefold().replace("-", " ").replace("_", " ")
        if text in {"not invoice", "not an invoice", "receipt", "other", "unrelated"}:
            return "not_invoice"
        return "invoice"

    @field_validator("due_date", mode="before")
    @classmethod
    def due_date_is_iso(cls, value: object) -> str | None:
        """Store a due date only when it is a calendar date.

        A date the model cannot put in YYYY-MM-DD is left empty so the rest
        of the extraction can still be reviewed.
        """
        if not isinstance(value, str) or not value.strip():
            return None
        text = value.strip()
        try:
            date.fromisoformat(text)
        except ValueError:
            return None
        return text

    @field_validator("currency", mode="before")
    @classmethod
    def currency_is_iso(cls, value: object) -> str | None:
        """Keep a three-letter code and leave any other currency empty."""
        if not isinstance(value, str) or not value.strip():
            return None
        code = value.strip().upper()
        if len(code) != 3 or not code.isalpha():
            return None
        return code
