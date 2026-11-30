"""Money values for MongoDB.

Decimal128 is the BSON decimal type. Binary floats are rejected so a currency
amount cannot be stored as an IEEE value. The API still sends decimal strings.
"""

from __future__ import annotations

from decimal import Decimal

from bson.decimal128 import Decimal128

MONEY_FIELDS = (
    ("invoices", "subtotal"),
    ("invoices", "discount_amount"),
    ("invoices", "additional_charges"),
    ("invoices", "taxable_amount"),
    ("invoices", "cgst_amount"),
    ("invoices", "sgst_amount"),
    ("invoices", "igst_amount"),
    ("invoices", "tax_total"),
    ("invoices", "grand_total"),
    ("invoice_line_items", "quantity"),
    ("invoice_line_items", "unit_price"),
    ("invoice_line_items", "discount"),
    ("invoice_line_items", "taxable_value"),
    ("invoice_line_items", "gst_rate"),
    ("invoice_line_items", "gst_amount"),
    ("invoice_line_items", "cgst"),
    ("invoice_line_items", "sgst"),
    ("invoice_line_items", "igst"),
    ("invoice_line_items", "line_total"),
    ("purchase_orders", "authorised_amount"),
    ("suppliers", "approval_threshold"),
)


def money_to_bson(amount: Decimal) -> Decimal128:
    """Convert a Decimal to Decimal128.

    Args:
        amount: Currency or quantity amount. A float is not accepted.

    Returns:
        The BSON decimal value.

    Raises:
        TypeError: The amount is not a Decimal.
    """
    if not isinstance(amount, Decimal):
        raise TypeError("Money must be decimal.Decimal.")
    return Decimal128(amount)


def money_from_bson(amount: Decimal128) -> Decimal:
    """Convert a stored Decimal128 back to Decimal.

    Args:
        amount: Value read from MongoDB.

    Returns:
        The exact decimal value.
    """
    return amount.to_decimal()
