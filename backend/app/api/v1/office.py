"""Dashboard, settings, suppliers, audit, and CSV export.

Counts and totals come from the invoices the caller is allowed to see.
A clerk cannot export. Fixed safeguards are not settings.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from bson.decimal128 import Decimal128
from fastapi import APIRouter, Query
from fastapi.responses import Response
from pydantic import BaseModel

from app.api.deps import Admin, Csrf, Db, Ready
from app.core.money import money_from_bson
from app.services.audit import record_audit
from app.services.errors import SafeguardSettingRejected
from app.services.history import organisation_feed
from app.services.invoices.workflow import currency_groups
from app.services.suppliers import list_suppliers, register_supplier, update_supplier

router = APIRouter(tags=["office"])
_SETTING_KEYS = {
    "approval_thresholds",
    "max_invoice_age_days",
    "future_date_tolerance_days",
    "arithmetic_tolerance_minor_units",
    "max_upload_bytes",
    "max_page_count",
}
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

class SettingUpdate(BaseModel):
    """One configurable threshold. Safeguard names are rejected."""

    key: str
    value: object

class SupplierBody(BaseModel):
    """A supplier an administrator can register."""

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

class SupplierUpdate(SupplierBody):
    """Editable supplier fields. A supplier is deactivated, not deleted."""

    is_active: bool = True

@router.get("/dashboard")
def dashboard(db: Db, principal: Ready) -> dict[str, object]:
    """Return live counts and currency totals for the caller's invoices.

    Args:
        db: MongoDB database.
        principal: Signed-in account.

    Returns:
        Workflow counts and one total per currency.
    """
    query: dict[str, str] = {}
    if principal.user.role != "admin":
        query["uploaded_by"] = str(principal.user.id)
    rows = list(db.invoices.find(query))
    counts: dict[str, int] = {}
    amounts: list[tuple[str, Decimal]] = []
    for row in rows:
        status = str(row.get("workflow_status"))
        counts[status] = counts.get(status, 0) + 1
        total = row.get("grand_total")
        currency = row.get("currency")
        if isinstance(currency, str) and isinstance(total, Decimal128):
            amounts.append((currency, money_from_bson(total)))
    return {"counts": counts, "totals_by_currency": currency_groups(amounts)}

@router.get("/admin/settings")
def read_settings(db: Db, principal: Admin) -> dict[str, object]:
    """Return the configurable settings.

    Args:
        db: MongoDB database.
        principal: Administrator.

    Returns:
        The setting values an administrator may change.
    """
    del principal
    rows = db.system_settings.find({"_id": {"$in": list(_SETTING_KEYS)}})
    return {"items": [{"key": str(row["_id"]), "value": row.get("value")} for row in rows]}

@router.patch("/admin/settings")
def update_setting(body: SettingUpdate, db: Db, principal: Admin, _: Csrf) -> dict[str, str]:
    """Change one configurable setting.

    Args:
        body: Setting key and value.
        db: MongoDB database.
        principal: Administrator.
        _: CSRF check.

    Returns:
        The key that was stored.
    """
    if body.key not in _SETTING_KEYS:
        raise SafeguardSettingRejected()
    db.system_settings.update_one(
        {"_id": body.key},
        {"$set": {"value": body.value, "updated_by": str(principal.user.id)}},
        upsert=True,
    )
    record_audit(
        db,
        actor_user_id=principal.user.id,
        actor_type="user",
        entity_type="system_setting",
        entity_id=principal.user.id,
        action="setting.changed",
        field_name=body.key,
        new_value=str(body.value)[:2000],
    )
    return {"key": body.key}

@router.get("/admin/audit")
def read_audit(
    db: Db,
    principal: Admin,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
    group: Annotated[Literal["operations", "upload", "changes", "deletion"] | None, Query()] = None,
    at: Annotated[datetime | None, Query()] = None,
    until: Annotated[datetime | None, Query()] = None,
) -> dict[str, object]:
    """Return one page of stored audit events.

    The screen may call this every second. The call only reads. It does not
    insert a row for a quiet second. `at` and `until` keep one local day.

    Args:
        db: MongoDB database.
        principal: Administrator.
        limit: Page size. Defaults to 25.
        offset: How many matching events to skip.
        group: One audit tab. Empty returns every action.
        at: Start of the chosen local day. Empty returns every day.
        until: End of that day. Empty means one day after at.

    Returns:
        The page, its total, and a count for each tab. Passwords and file
        bytes are not included.
    """
    del principal
    return organisation_feed(
        db, limit=limit, offset=offset, group=group or "", at=at, until=until
    )

@router.get("/admin/suppliers")
def read_suppliers(db: Db, principal: Admin) -> dict[str, object]:
    """Return the supplier master, including inactive suppliers.

    Args:
        db: MongoDB database.
        principal: Administrator.

    Returns:
        Supplier rows and their aliases.
    """
    del principal
    return {"items": list_suppliers(db)}

@router.post("/admin/suppliers")
def create_supplier(body: SupplierBody, db: Db, principal: Admin, _: Csrf) -> dict[str, str]:
    """Register a supplier. Referenced suppliers are deactivated, not deleted.

    Args:
        body: Name, tax number, and whether a purchase order is required.
        db: MongoDB database.
        principal: Administrator.
        _: CSRF check.

    Returns:
        The new supplier id.
    """
    supplier_id = register_supplier(
        db,
        principal.user,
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

@router.patch("/admin/suppliers/{supplier_id}")
def edit_supplier(
    supplier_id: UUID,
    body: SupplierUpdate,
    db: Db,
    principal: Admin,
    _: Csrf,
) -> dict[str, str]:
    """Update a supplier. Deactivation is the alternative to deletion.

    Args:
        supplier_id: Supplier identifier.
        body: Replacement name, aliases, purchase-order flag, and activation.
        db: MongoDB database.
        principal: Administrator.
        _: CSRF check.

    Returns:
        The supplier id.
    """
    update_supplier(
        db,
        principal.user,
        supplier_id,
        registered_name=body.registered_name,
        tax_registration_number=body.tax_registration_number,
        address=body.address,
        state=body.state,
        phone=body.phone,
        email=body.email,
        po_required=body.po_required,
        aliases=body.aliases,
        is_active=body.is_active,
        approval_threshold=body.approval_threshold,
        threshold_currency=body.threshold_currency,
    )
    return {"id": str(supplier_id)}

@router.post("/admin/suppliers/{supplier_id}/deactivate")
def deactivate_supplier(supplier_id: UUID, db: Db, principal: Admin, _: Csrf) -> dict[str, str]:
    """Deactivate a supplier instead of deleting a referenced record.

    Args:
        supplier_id: Supplier identifier.
        db: MongoDB database.
        principal: Administrator.
        _: CSRF check.

    Returns:
        The supplier id.
    """
    db.suppliers.update_one({"_id": str(supplier_id)}, {"$set": {"is_active": False}})
    record_audit(
        db,
        actor_user_id=principal.user.id,
        actor_type="user",
        entity_type="supplier",
        entity_id=supplier_id,
        action="supplier.deactivated",
    )
    return {"id": str(supplier_id)}

@router.get("/admin/reports/invoices.csv")
def export_invoices(db: Db, principal: Admin) -> Response:
    """Download the organisation invoice list as a formula-safe CSV.

    Args:
        db: MongoDB database.
        principal: Administrator. A clerk route is not registered.

    Returns:
        The CSV file.
    """
    rows = list(db.invoices.find())
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["invoice_id", "status", "currency", "grand_total", "invoice_number"])
    for row in rows:
        total = row.get("grand_total")
        amount = format(money_from_bson(total), "f") if isinstance(total, Decimal128) else ""
        writer.writerow(
            [
                _safe(str(row.get("_id"))),
                _safe(str(row.get("workflow_status"))),
                _safe(str(row.get("currency") or "")),
                _safe(amount),
                _safe(str(row.get("invoice_number_raw") or "")),
            ]
        )
    record_audit(
        db,
        actor_user_id=principal.user.id,
        actor_type="user",
        entity_type="report",
        entity_id=principal.user.id,
        action="report.exported",
        new_value=str(len(rows)),
        reason="invoice list",
    )
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="invoices.csv"'},
    )

def _safe(value: str) -> str:
    """Prefix a spreadsheet formula so the cell is stored as text."""
    if value.startswith(_FORMULA_PREFIXES):
        return f"'{value}"
    return value
