"""Customers, the supplier list a clerk can copy, and supplier requests.

An administrator creates customers. A clerk can read active customers and
suppliers in order to fill an invoice, and can ask for a new supplier.

"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel

from app.api.deps import Admin, Csrf, Db, Ready
from app.services.customers import (
    list_active_customers,
    list_customers,
    register_customer,
    update_customer,
)
from app.services.suppliers import (
    accept_supplier_request,
    dismiss_supplier_request,
    list_active_suppliers,
    list_supplier_requests,
    request_supplier,
)

router = APIRouter(tags=["parties"])


class CustomerBody(BaseModel):
    """A customer an administrator can register."""

    registered_name: str
    tax_registration_number: str | None = None
    billing_address: str = ""
    shipping_address: str = ""
    state: str = ""


class CustomerUpdate(CustomerBody):
    """Editable customer fields. A customer is deactivated, not deleted."""

    is_active: bool = True


class SupplierRequestBody(BaseModel):
    """A clerk's ask for a supplier that is not in the master yet."""

    registered_name: str
    tax_registration_number: str | None = None
    note: str = ""


class SupplierAcceptance(BaseModel):
    """Supplier details an administrator enters when accepting a request."""

    registered_name: str
    tax_registration_number: str | None = None
    address: str = ""
    state: str = ""
    phone: str = ""
    email: str = ""
    po_required: bool = False
    aliases: list[str] = []
    approval_threshold: str
    threshold_currency: str


@router.get("/parties/suppliers")
def read_active_suppliers(db: Db, principal: Ready) -> dict[str, object]:
    """Return active suppliers for the invoice review screen.

    Args:
        db: MongoDB database.
        principal: Signed-in clerk or administrator.

    Returns:
        The fields that can be copied onto an invoice.
    """
    del principal
    return {"items": list_active_suppliers(db)}


@router.get("/parties/customers")
def read_active_customers(db: Db, principal: Ready) -> dict[str, object]:
    """Return active customers for the invoice review screen.

    Args:
        db: MongoDB database.
        principal: Signed-in clerk or administrator.

    Returns:
        The fields that can be copied onto an invoice.
    """
    del principal
    return {"items": list_active_customers(db)}


@router.post("/parties/supplier-requests")
def create_supplier_request(
    body: SupplierRequestBody, db: Db, principal: Ready, _: Csrf
) -> dict[str, str]:
    """Ask an administrator to add a supplier. This does not create one.

    Args:
        body: Name, optional GSTIN, and a note.
        db: MongoDB database.
        principal: Signed-in clerk or administrator.
        _: CSRF check.

    Returns:
        The request id.
    """
    request_id = request_supplier(
        db,
        principal.user,
        registered_name=body.registered_name,
        tax_registration_number=body.tax_registration_number,
        note=body.note,
    )
    return {"id": request_id}


@router.get("/admin/customers")
def read_customers(db: Db, principal: Admin) -> dict[str, object]:
    """Return the customer master, including inactive customers.

    Args:
        db: MongoDB database.
        principal: Administrator.

    Returns:
        Customer rows.
    """
    del principal
    return {"items": list_customers(db)}


@router.post("/admin/customers")
def create_customer(body: CustomerBody, db: Db, principal: Admin, _: Csrf) -> dict[str, str]:
    """Register a customer.

    Args:
        body: Name, GSTIN, addresses, and state.
        db: MongoDB database.
        principal: Administrator.
        _: CSRF check.

    Returns:
        The new customer id.
    """
    customer_id = register_customer(
        db,
        principal.user,
        registered_name=body.registered_name,
        tax_registration_number=body.tax_registration_number,
        billing_address=body.billing_address,
        shipping_address=body.shipping_address,
        state=body.state,
    )
    return {"id": customer_id}


@router.patch("/admin/customers/{customer_id}")
def edit_customer(
    customer_id: UUID,
    body: CustomerUpdate,
    db: Db,
    principal: Admin,
    _: Csrf,
) -> dict[str, str]:
    """Update a customer. Deactivation is the alternative to deletion.

    Args:
        customer_id: Customer identifier.
        body: Replacement details and activation.
        db: MongoDB database.
        principal: Administrator.
        _: CSRF check.

    Returns:
        The customer id.
    """
    update_customer(
        db,
        principal.user,
        customer_id,
        registered_name=body.registered_name,
        tax_registration_number=body.tax_registration_number,
        billing_address=body.billing_address,
        shipping_address=body.shipping_address,
        state=body.state,
        is_active=body.is_active,
    )
    return {"id": str(customer_id)}


@router.get("/admin/supplier-requests")
def read_supplier_requests(db: Db, principal: Admin) -> dict[str, object]:
    """Return open requests for a supplier that is not in the master.

    Args:
        db: MongoDB database.
        principal: Administrator.

    Returns:
        Open requests.
    """
    del principal
    return {"items": list_supplier_requests(db)}


@router.post("/admin/supplier-requests/{request_id}/accept")
def accept_request(
    request_id: UUID,
    body: SupplierAcceptance,
    db: Db,
    principal: Admin,
    _: Csrf,
) -> dict[str, str]:
    """Create the supplier from an open request and close that request.

    Args:
        request_id: Request identifier.
        body: Supplier details, with the requested name and GSTIN filled in.
        db: MongoDB database.
        principal: Administrator.
        _: CSRF check.

    Returns:
        The new supplier id.
    """
    supplier_id = accept_supplier_request(
        db,
        principal.user,
        request_id,
        registered_name=body.registered_name,
        tax_registration_number=body.tax_registration_number,
        address=body.address,
        state=body.state,
        phone=body.phone,
        email=body.email,
        po_required=body.po_required,
        aliases=body.aliases,
        approval_threshold=body.approval_threshold,
        threshold_currency=body.threshold_currency,
    )
    return {"id": supplier_id}


@router.post("/admin/supplier-requests/{request_id}/dismiss")
def close_supplier_request(request_id: UUID, db: Db, principal: Admin, _: Csrf) -> dict[str, str]:
    """Reject a supplier request without creating the supplier.

    Args:
        request_id: Request identifier.
        db: MongoDB database.
        principal: Administrator.
        _: CSRF check.

    Returns:
        The request id.
    """
    dismiss_supplier_request(db, principal.user, request_id)
    return {"id": str(request_id)}
