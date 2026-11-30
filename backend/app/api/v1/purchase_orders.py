"""Purchase-order routes for clerks and administrators.

Creating an order is allowed for both roles. Changing the supplier switch
stays on the supplier route, which is administrator-only.
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from app.api.deps import Csrf, Db, Ready
from app.services.purchase_orders import create_purchase_order, list_purchase_orders

router = APIRouter(prefix="/purchase-orders", tags=["purchase-orders"])


class PurchaseOrderBody(BaseModel):
    """One open purchase order."""

    po_reference: str
    supplier_id: str
    authorised_amount: str
    currency: str
    issued_on: str
    expires_on: str


@router.get("")
def read_purchase_orders(db: Db, principal: Ready) -> dict[str, object]:
    """Return purchase orders and the suppliers that can receive one.

    Args:
        db: MongoDB database.
        principal: Signed-in clerk or administrator.

    Returns:
        Order rows and supplier choices. Invoice contents are not included.
    """
    del principal
    return list_purchase_orders(db)


@router.post("")
def add_purchase_order(
    body: PurchaseOrderBody, db: Db, principal: Ready, _: Csrf
) -> dict[str, str]:
    """Create an open purchase order for a supplier that requires one.

    Args:
        body: Reference, supplier, amount, currency, and dates.
        db: MongoDB database.
        principal: Signed-in clerk or administrator.
        _: CSRF check.

    Returns:
        The new purchase-order id.
    """
    order_id = create_purchase_order(
        db,
        principal.user,
        po_reference=body.po_reference,
        supplier_id=body.supplier_id,
        authorised_amount=body.authorised_amount,
        currency=body.currency,
        issued_on=body.issued_on,
        expires_on=body.expires_on,
    )
    return {"id": order_id}
