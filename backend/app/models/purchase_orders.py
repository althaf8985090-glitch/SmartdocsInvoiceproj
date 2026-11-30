"""Purchase-order documents.

authorised_amount is stored with money_to_bson, never as a binary float.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID


@dataclass
class PurchaseOrder:
    """An internal purchase order used for matching."""

    id: UUID
    po_reference: str
    supplier_id: UUID
    authorised_amount: Decimal
    currency: str
    status: str
    issued_on: date
    expires_on: date
