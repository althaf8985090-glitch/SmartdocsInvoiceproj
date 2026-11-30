"""Normalisation tests for exact supplier and invoice matching."""

from __future__ import annotations

from app.core.normalise import normalise_invoice_number, normalise_supplier_name


def test_supplier_normalisation_keeps_legal_suffix() -> None:
    assert (
        normalise_supplier_name("  Harbour Office Supplies Ltd ") == "harbour office supplies ltd"
    )
    assert normalise_supplier_name("Meridian & Co.") == "meridian and co"


def test_invoice_number_normalisation_keeps_hyphens_and_zeros() -> None:
    assert normalise_invoice_number("  inv-001 ") == "INV-001"
    assert normalise_invoice_number("INV  100") == "INV 100"
    assert normalise_invoice_number("INV-001") != normalise_invoice_number("INV001")
    assert normalise_invoice_number("INV-001") != normalise_invoice_number("INV-0001")
