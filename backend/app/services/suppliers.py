"""Supplier registration and edits.

Referenced suppliers are deactivated rather than deleted. Alias matching stays
exact after normalisation, which is why an alias is stored beside its
normalised form.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID

from app.core.database import AppDatabase, unit_of_work
from app.core.ids import uuid7
from app.core.money import money_from_bson, money_to_bson
from app.core.normalise import normalise_supplier_name
from app.models.identity import User
from app.services.audit import record_audit
from app.services.errors import SupplierNotFound, SupplierRejected


def register_supplier(
    database: AppDatabase,
    actor: User,
    *,
    registered_name: str,
    tax_registration_number: str | None,
    address: str,
    po_required: bool,
    aliases: list[str],
    approval_threshold: str,
    threshold_currency: str,
    state: str = "",
    phone: str = "",
    email: str = "",
) -> str:
    """Store a supplier, its approval limit, and its aliases.

    Args:
        database: MongoDB database.
        actor: Administrator registering the supplier.
        registered_name: Legal or trading name.
        tax_registration_number: Tax number, or None when the document has none.
        address: Address text. It is not used for matching.
        po_required: Whether invoices from this supplier need a purchase order.
        aliases: Other names that match this supplier exactly.
        approval_threshold: Decimal string. A total above it cannot be approved.
        threshold_currency: ISO currency of that limit.
        state: State name. It is copied onto an invoice. It is not used for matching.
        phone: Business phone. Empty is allowed on the master.
        email: Business email. Empty is allowed on the master.

    Returns:
        The new supplier id.

    Raises:
        SupplierRejected: The name, an alias, or the approval limit cannot be stored.
    """
    name, tax_number, alias_rows = _checked_supplier(
        registered_name, tax_registration_number, aliases
    )
    limit, currency = _approval_limit(approval_threshold, threshold_currency)
    with unit_of_work(database):
        supplier_id = _store_supplier(
            database,
            actor,
            name=name,
            tax_number=tax_number,
            address=address,
            state=state,
            phone=phone,
            email=email,
            po_required=po_required,
            alias_rows=alias_rows,
            limit=limit,
            currency=currency,
        )
    return str(supplier_id)


def list_suppliers(database: AppDatabase) -> list[dict[str, object]]:
    """Return suppliers and their aliases for the administrator screen.

    Args:
        database: MongoDB database.

    Returns:
        Active and inactive suppliers, ordered by name. Inactive rows stay
        visible so they can be corrected or activated again.
    """
    rows = list(database.suppliers.find().sort("registered_name", 1))
    aliases = list(database.supplier_aliases.find())
    by_supplier: dict[str, list[str]] = {}
    for alias in aliases:
        by_supplier.setdefault(str(alias.get("supplier_id")), []).append(str(alias.get("alias")))
    return [
        {
            "id": str(row["_id"]),
            "registered_name": row.get("registered_name"),
            "tax_registration_number": row.get("tax_registration_number"),
            "address": row.get("address") or "",
            "state": row.get("state") or "",
            "phone": row.get("phone") or "",
            "email": row.get("email") or "",
            "po_required": bool(row.get("po_required")),
            "approval_threshold": _threshold_text(row.get("approval_threshold")),
            "threshold_currency": row.get("threshold_currency") or "",
            "is_active": bool(row.get("is_active", True)),
            "aliases": sorted(by_supplier.get(str(row["_id"]), [])),
        }
        for row in rows
    ]


def update_supplier(
    database: AppDatabase,
    actor: User,
    supplier_id: UUID,
    *,
    registered_name: str,
    tax_registration_number: str | None,
    address: str,
    po_required: bool,
    aliases: list[str],
    is_active: bool,
    approval_threshold: str,
    threshold_currency: str,
    state: str = "",
    phone: str = "",
    email: str = "",
) -> None:
    """Replace the editable supplier fields.

    A supplier is not deleted. Clearing `is_active` deactivates it, which is
    the path required for a supplier that invoices already reference.

    Args:
        database: MongoDB database.
        actor: Administrator making the change.
        supplier_id: Supplier to update.
        registered_name: Replacement name.
        tax_registration_number: Replacement tax number.
        address: Replacement address.
        po_required: Whether invoices from this supplier need a purchase order.
        aliases: Replacement alias list. The previous aliases are removed.
        is_active: Whether the supplier can still be matched.
        approval_threshold: Replacement approval limit.
        threshold_currency: Currency of that limit.
        state: Replacement state.
        phone: Replacement phone.
        email: Replacement email.

    Raises:
        SupplierNotFound: No supplier has that id.
        SupplierRejected: The name, an alias, or the approval limit cannot be stored.
    """
    current = database.suppliers.find_one({"_id": str(supplier_id)})
    if current is None:
        raise SupplierNotFound()
    name, tax_number, alias_rows = _checked_supplier(
        registered_name, tax_registration_number, aliases
    )
    limit, currency = _approval_limit(approval_threshold, threshold_currency)
    with unit_of_work(database):
        database.suppliers.update_one(
            {"_id": str(supplier_id)},
            {
                "$set": {
                    "registered_name": name,
                    "normalised_name": normalise_supplier_name(name),
                    "tax_registration_number": tax_number,
                    "address": address.strip(),
                    "state": state.strip(),
                    "phone": phone.strip(),
                    "email": email.strip(),
                    "po_required": po_required,
                    "approval_threshold": money_to_bson(limit),
                    "threshold_currency": currency,
                    "is_active": is_active,
                }
            },
        )
        _replace_aliases(database, supplier_id, alias_rows)
        record_audit(
            database,
            actor_user_id=actor.id,
            actor_type="user",
            entity_type="supplier",
            entity_id=supplier_id,
            action="supplier.updated",
            field_name="registered_name",
            old_value=_stored_text(current.get("registered_name")),
            new_value=name,
        )
        if bool(current.get("po_required")) != po_required:
            record_audit(
                database,
                actor_user_id=actor.id,
                actor_type="user",
                entity_type="supplier",
                entity_id=supplier_id,
                action="supplier.updated",
                field_name="po_required",
                old_value=str(bool(current.get("po_required"))).lower(),
                new_value=str(po_required).lower(),
            )
        if _threshold_text(current.get("approval_threshold")) != format(limit, "f"):
            record_audit(
                database,
                actor_user_id=actor.id,
                actor_type="user",
                entity_type="supplier",
                entity_id=supplier_id,
                action="supplier.updated",
                field_name="approval_threshold",
                old_value=_threshold_text(current.get("approval_threshold")),
                new_value=format(limit, "f"),
            )
        for field_name, old, new in (
            ("state", current.get("state"), state.strip()),
            ("phone", current.get("phone"), phone.strip()),
            ("email", current.get("email"), email.strip()),
        ):
            if (old or "") != new:
                record_audit(
                    database,
                    actor_user_id=actor.id,
                    actor_type="user",
                    entity_type="supplier",
                    entity_id=supplier_id,
                    action="supplier.updated",
                    field_name=field_name,
                    old_value=_stored_text(old),
                    new_value=new,
                )
        if bool(current.get("is_active", True)) != is_active:
            record_audit(
                database,
                actor_user_id=actor.id,
                actor_type="user",
                entity_type="supplier",
                entity_id=supplier_id,
                action="supplier.activated" if is_active else "supplier.deactivated",
                field_name="is_active",
                old_value=str(bool(current.get("is_active", True))).lower(),
                new_value=str(is_active).lower(),
            )


def list_active_suppliers(database: AppDatabase) -> list[dict[str, object]]:
    """Return active suppliers a clerk can copy onto an invoice.

    The approval limit stays off this list. Matching and the limit check
    still use the stored supplier.

    Args:
        database: MongoDB database.

    Returns:
        Name, GSTIN, address, state, phone, and email, ordered by name.
    """
    rows = database.suppliers.find({"is_active": True}).sort("registered_name", 1)
    return [_party_fields(row) for row in rows]


def request_supplier(
    database: AppDatabase,
    actor: User,
    *,
    registered_name: str,
    tax_registration_number: str | None,
    note: str,
) -> str:
    """Store a request for an administrator to add a supplier.

    The request does not create the supplier.

    Args:
        database: MongoDB database.
        actor: Clerk or administrator asking for the supplier.
        registered_name: Name printed on the invoice.
        tax_registration_number: GSTIN, when the clerk has one.
        note: Optional note for the administrator.

    Returns:
        The request id.

    Raises:
        SupplierRejected: The name is empty.
    """
    name = registered_name.strip()
    if not name:
        raise SupplierRejected("Enter the supplier name.")
    tax = None if tax_registration_number is None else tax_registration_number.strip() or None
    request_id = uuid7()
    with unit_of_work(database):
        database.supplier_requests.insert_one(
            {
                "_id": str(request_id),
                "registered_name": name,
                "tax_registration_number": tax,
                "note": note.strip(),
                "requested_by": str(actor.id),
                "status": "open",
                "created_at": datetime.now(UTC),
            }
        )
        record_audit(
            database,
            actor_user_id=actor.id,
            actor_type="user",
            entity_type="supplier_request",
            entity_id=request_id,
            action="supplier_request.created",
            new_value=name,
        )
    return str(request_id)


def list_supplier_requests(database: AppDatabase) -> list[dict[str, object]]:
    """Return open supplier requests for the administrator.

    Args:
        database: MongoDB database.

    Returns:
        Open requests, newest first.
    """
    rows = database.supplier_requests.find({"status": "open"}).sort("created_at", -1)
    return [
        {
            "id": str(row["_id"]),
            "registered_name": row.get("registered_name") or "",
            "tax_registration_number": row.get("tax_registration_number"),
            "note": row.get("note") or "",
        }
        for row in rows
    ]


def accept_supplier_request(
    database: AppDatabase,
    actor: User,
    request_id: UUID,
    *,
    registered_name: str,
    tax_registration_number: str | None,
    address: str,
    po_required: bool,
    aliases: list[str],
    approval_threshold: str,
    threshold_currency: str,
    state: str = "",
    phone: str = "",
    email: str = "",
) -> str:
    """Create the supplier from an open request and close that request.

    The name and GSTIN start from the request. The administrator supplies the
    remaining supplier details in the same call.

    Args:
        database: MongoDB database.
        actor: Administrator accepting the request.
        request_id: Open request.
        registered_name: Supplier name, usually the requested name.
        tax_registration_number: GSTIN, usually the requested number.
        address: Address text.
        po_required: Whether invoices from this supplier need a purchase order.
        aliases: Other names that match this supplier exactly.
        approval_threshold: Decimal string. A total above it cannot be approved.
        threshold_currency: ISO currency of that limit.
        state: State name copied onto an invoice.
        phone: Business phone. Empty is allowed.
        email: Business email. Empty is allowed.

    Returns:
        The new supplier id.

    Raises:
        SupplierNotFound: The request is missing or already closed.
        SupplierRejected: The name or the approval limit cannot be stored.
    """
    current = database.supplier_requests.find_one({"_id": str(request_id), "status": "open"})
    if current is None:
        raise SupplierNotFound()
    name, tax_number, alias_rows = _checked_supplier(
        registered_name, tax_registration_number, aliases
    )
    limit, currency = _approval_limit(approval_threshold, threshold_currency)
    with unit_of_work(database):
        supplier_id = _store_supplier(
            database,
            actor,
            name=name,
            tax_number=tax_number,
            address=address,
            state=state,
            phone=phone,
            email=email,
            po_required=po_required,
            alias_rows=alias_rows,
            limit=limit,
            currency=currency,
        )
        database.supplier_requests.update_one(
            {"_id": str(request_id)},
            {"$set": {"status": "accepted", "supplier_id": str(supplier_id)}},
        )
        record_audit(
            database,
            actor_user_id=actor.id,
            actor_type="user",
            entity_type="supplier_request",
            entity_id=request_id,
            action="supplier_request.accepted",
            old_value="open",
            new_value=name,
        )
    return str(supplier_id)


def dismiss_supplier_request(database: AppDatabase, actor: User, request_id: UUID) -> None:
    """Reject a supplier request without creating the supplier.

    Args:
        database: MongoDB database.
        actor: Administrator closing the request.
        request_id: Request to close.

    Raises:
        SupplierNotFound: The request is missing or already closed.
    """
    current = database.supplier_requests.find_one({"_id": str(request_id), "status": "open"})
    if current is None:
        raise SupplierNotFound()
    with unit_of_work(database):
        database.supplier_requests.update_one(
            {"_id": str(request_id)}, {"$set": {"status": "dismissed"}}
        )
        record_audit(
            database,
            actor_user_id=actor.id,
            actor_type="user",
            entity_type="supplier_request",
            entity_id=request_id,
            action="supplier_request.dismissed",
            old_value=str(current.get("registered_name") or ""),
            new_value="dismissed",
        )


def _store_supplier(
    database: AppDatabase,
    actor: User,
    *,
    name: str,
    tax_number: str | None,
    address: str,
    state: str,
    phone: str,
    email: str,
    po_required: bool,
    alias_rows: list[str],
    limit: Decimal,
    currency: str,
) -> UUID:
    """Insert one supplier. The caller holds the unit of work."""
    supplier_id = uuid7()
    database.suppliers.insert_one(
        {
            "_id": str(supplier_id),
            "registered_name": name,
            "normalised_name": normalise_supplier_name(name),
            "tax_registration_number": tax_number,
            "address": address.strip(),
            "state": state.strip(),
            "phone": phone.strip(),
            "email": email.strip(),
            "po_required": po_required,
            "approval_threshold": money_to_bson(limit),
            "threshold_currency": currency,
            "is_active": True,
        }
    )
    _replace_aliases(database, supplier_id, alias_rows)
    record_audit(
        database,
        actor_user_id=actor.id,
        actor_type="user",
        entity_type="supplier",
        entity_id=supplier_id,
        action="supplier.created",
        new_value=name,
    )
    return supplier_id


def _party_fields(row: dict[str, object]) -> dict[str, object]:
    """Return the supplier fields a clerk may copy."""
    return {
        "id": str(row["_id"]),
        "registered_name": row.get("registered_name") or "",
        "tax_registration_number": row.get("tax_registration_number"),
        "address": row.get("address") or "",
        "state": row.get("state") or "",
        "phone": row.get("phone") or "",
        "email": row.get("email") or "",
    }


def _approval_limit(amount: str, currency: str) -> tuple[Decimal, str]:
    """Return a non-negative approval limit and its ISO currency.

    Args:
        amount: Decimal string from the administrator. Commas are removed.
        currency: Three-letter currency code.

    Returns:
        The limit and the upper-case currency.

    Raises:
        SupplierRejected: The amount or the currency cannot be stored.
    """
    text = amount.strip().replace(",", "").replace(" ", "")
    try:
        limit = Decimal(text)
    except InvalidOperation as exc:
        raise SupplierRejected("Enter the approval limit as a decimal number.") from exc
    if limit < 0 or limit.as_tuple().exponent < -4:
        raise SupplierRejected("Enter the approval limit as a decimal number.")
    code = currency.strip().upper()
    if len(code) != 3 or not code.isalpha():
        raise SupplierRejected("Enter the approval limit currency as a three-letter code.")
    return limit, code


def _threshold_text(value: object) -> str | None:
    """Return a stored approval limit as a decimal string."""
    if value is None:
        return None
    try:
        return format(money_from_bson(value), "f")  # type: ignore[arg-type]
    except (AttributeError, TypeError, ValueError):
        return str(value)


def _stored_text(value: object) -> str | None:
    """Return a stored supplier value as text."""
    if value is None:
        return None
    return str(value)


def _checked_supplier(
    registered_name: str,
    tax_registration_number: str | None,
    aliases: list[str],
) -> tuple[str, str | None, list[str]]:
    """Return a trimmed name, tax number, and alias list.

    Blank aliases are dropped. A blank registered name is refused.

    Raises:
        SupplierRejected: The registered name is empty.
    """
    name = registered_name.strip()
    if not name:
        raise SupplierRejected("Enter the supplier name.")
    cleaned = [alias.strip() for alias in aliases if alias.strip()]
    tax_number = None if tax_registration_number is None else tax_registration_number.strip()
    return name, tax_number or None, cleaned


def _replace_aliases(database: AppDatabase, supplier_id: UUID, aliases: list[str]) -> None:
    """Replace every alias for one supplier."""
    database.supplier_aliases.delete_many({"supplier_id": str(supplier_id)})
    for alias in aliases:
        database.supplier_aliases.insert_one(
            {
                "_id": str(uuid7()),
                "supplier_id": str(supplier_id),
                "alias": alias,
                "normalised_alias": normalise_supplier_name(alias),
            }
        )
