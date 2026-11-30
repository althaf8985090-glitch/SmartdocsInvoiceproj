"""Supplier documents."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID


@dataclass
class Supplier:
    """A fictional or registered supplier."""

    id: UUID
    registered_name: str
    normalised_name: str
    tax_registration_number: str | None
    address: str
    po_required: bool
    is_active: bool


@dataclass
class SupplierAlias:
    """Another name that matches a supplier exactly after normalisation."""

    id: UUID
    supplier_id: UUID
    alias: str
    normalised_alias: str
