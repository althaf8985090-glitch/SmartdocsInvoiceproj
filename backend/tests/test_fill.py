"""Clerk calculations stay on decimal values."""

from __future__ import annotations

from decimal import Decimal

import pytest
from app.services.errors import TransitionRejected
from app.services.invoices.fill import (
    CALCULATE,
    FROM_TERMS,
    LEAVE_BLANK,
    amount_in_words,
    resolve_clerk_actions,
)


def test_line_taxable_and_same_state_gst_use_decimal() -> None:
    """Quantity times rate, then a half-and-half GST split."""
    row = {"supplier_state": "Karnataka", "place_of_supply": "Karnataka"}
    lines = [
        {
            "line_number": 1,
            "quantity": Decimal("2"),
            "unit_price": Decimal("1000"),
            "discount": Decimal("0"),
            "gst_rate": Decimal("18"),
        }
    ]
    fields, _labels, _absences = resolve_clerk_actions(
        row,
        lines,
        {"line_taxable": CALCULATE, "line_cgst": CALCULATE},
    )
    assert fields["line_taxable"] == "2000.00"
    assert fields["line_gst"] == "360.00"
    assert fields["line_cgst"] == "180.00"
    assert fields["line_sgst"] == "180.00"
    assert fields["line_igst"] == "0.00"


def test_different_state_uses_igst_and_due_date_uses_the_terms() -> None:
    """A different place of supply is IGST. Due date adds the named days."""
    row = {
        "supplier_state": "Karnataka",
        "place_of_supply": "Maharashtra",
        "invoice_date_raw": "2026-11-01",
        "payment_terms": "Due in 15 days",
        "currency": "INR",
    }
    lines = [
        {
            "line_number": 1,
            "taxable_value": Decimal("100"),
            "gst_rate": Decimal("18"),
        }
    ]
    fields, _labels, absences = resolve_clerk_actions(
        row,
        lines,
        {
            "line_igst": CALCULATE,
            "due_date": FROM_TERMS,
            "supplier_phone": LEAVE_BLANK,
        },
    )
    assert fields["line_igst"] == "18.00"
    assert fields["line_gst"] == "18.00"
    assert fields["line_cgst"] == "0.00"
    assert fields["due_date"] == "2026-11-16"
    assert "supplier_phone" in absences
    assert fields["supplier_phone"] == ""


def test_due_date_not_mandatory_is_logged_as_that_choice() -> None:
    """Not mandatory clears the due date and names that choice."""
    fields, labels, absences = resolve_clerk_actions(
        {"due_date": "2026-11-30"},
        [],
        {"due_date": LEAVE_BLANK},
    )
    assert fields["due_date"] == ""
    assert "due_date" in absences
    assert labels["due_date"] == "Not mandatory"


def test_missing_buyer_field_can_be_not_mandatory() -> None:
    """An empty buyer field can be marked not mandatory."""
    fields, labels, absences = resolve_clerk_actions(
        {"customer_gstin": None},
        [],
        {"customer_gstin": LEAVE_BLANK, "customer_state": LEAVE_BLANK},
    )
    assert fields["customer_gstin"] == ""
    assert fields["customer_state"] == ""
    assert "customer_gstin" in absences
    assert "customer_state" in absences
    assert labels["customer_gstin"] == "Not mandatory"
    assert labels["customer_state"] == "Not mandatory"


def test_gst_amount_is_calculated_when_the_states_are_missing() -> None:
    """A single GST amount does not need the state split."""
    lines = [{"line_number": 1, "taxable_value": Decimal("100"), "gst_rate": Decimal("18")}]
    fields, _labels, _absences = resolve_clerk_actions({}, lines, {"line_gst": CALCULATE})
    assert fields["line_gst"] == "18.00"
    assert "line_cgst" not in fields


def test_amount_in_words_uses_rupees_and_refuses_a_missing_total() -> None:
    """INR uses the rupee sentence. A missing total is refused."""
    assert amount_in_words(Decimal("120.50"), "INR") == (
        "Rupees one hundred and twenty and fifty paise only"
    )
    with pytest.raises(TransitionRejected):
        resolve_clerk_actions({}, [], {"amount_in_words": "__generate__"})
