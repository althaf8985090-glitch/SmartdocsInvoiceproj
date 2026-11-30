"""Canonical forms used for exact matching.

These helpers are shared by the seed data and, later, by supplier and duplicate
matching. They are deliberately conservative: a match that drops a meaningful
character would merge two different invoices or suppliers.
"""

from __future__ import annotations


def normalise_supplier_name(value: str) -> str:
    """Return the exact-match form of a supplier name.

    The result is case-folded, uses the word "and" for "&", and collapses
    punctuation into spaces. Legal suffixes such as "Ltd" are kept. Removing
    them would make two registered names look identical.

    Args:
        value: Supplier name or alias as a person typed it.

    Returns:
        The normalised name. An empty input returns an empty string.
    """
    folded = value.casefold().replace("&", " and ")
    cleaned = "".join(
        character if character.isalnum() or character.isspace() else " " for character in folded
    )
    return " ".join(cleaned.split())


def normalise_invoice_number(value: str) -> str:
    """Return the exact-match form of an invoice number.

    Whitespace at the ends is removed, internal whitespace is collapsed, and
    letters are upper-cased. Hyphens and leading zeros are preserved so that
    "INV-001" and "INV001" stay different invoices.

    Args:
        value: Invoice number copied from the document.

    Returns:
        The normalised invoice number.
    """
    return " ".join(value.upper().split())
