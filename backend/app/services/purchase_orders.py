"""Internal purchase orders.

An administrator turns the requirement on for a supplier. A clerk or an
administrator can then create an open order for that supplier. An invoice is
accepted when its reference matches an open order for the same supplier and
currency, and no earlier invoice already stores that reference.

"""

from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation

from pymongo.errors import DuplicateKeyError

from app.core.database import AppDatabase, unit_of_work
from app.core.ids import uuid7
from app.core.money import money_from_bson, money_to_bson
from app.models.identity import User
from app.services.audit import record_audit
from app.services.errors import PurchaseOrderRejected

_NOT_A_REFERENCE = frozenset({"na", "n/a", "n.a", "n.a.", "none", "nil"})


def normalised_reference(value: object) -> str:
    """Return a purchase-order reference without extra spaces."""
    return " ".join(str(value or "").split())


def first_purchase_order_use(rows: list[dict[str, object]]) -> dict[str, tuple[str, str]]:
    """Return the earliest invoice that stores each purchase-order reference.

    A blank value, or NA, N/A, none, or nil, does not use an order. The first
    invoice by creation time keeps the order.

    Args:
        rows: Invoice documents with the reference, number, id, and time.

    Returns:
        Reference to the invoice id and invoice number.
    """
    ordered = sorted(rows, key=lambda row: (str(row.get("created_at") or "~"), str(row.get("_id"))))
    uses: dict[str, tuple[str, str]] = {}
    for row in ordered:
        reference = normalised_reference(row.get("po_reference_raw"))
        if not reference or reference.casefold() in _NOT_A_REFERENCE:
            continue
        uses.setdefault(
            reference,
            (str(row.get("_id")), str(row.get("invoice_number_raw") or "")),
        )
    return uses


def purchase_order_uses(database: AppDatabase) -> dict[str, tuple[str, str]]:
    """Return the invoice that currently stores each purchase-order reference."""
    rows = list(
        database.invoices.find(
            {},
            {"po_reference_raw": 1, "invoice_number_raw": 1, "created_at": 1},
        )
    )
    return first_purchase_order_use(rows)


def creator_names(
    orders: list[dict[str, object]],
    audits: list[dict[str, object]],
    users: list[dict[str, object]],
) -> dict[str, str]:
    """Return each purchase order's creator name.

    The stored person wins. An older order uses the creation audit.

    Args:
        orders: Purchase-order documents.
        audits: Creation events, with the order id and the actor.
        users: Accounts, with id and full name.

    Returns:
        Order id to the creator's name. An unknown person is an empty string.
    """
    names = {
        str(user.get("_id")): str(user.get("full_name") or "").strip()
        for user in users
        if user.get("_id") is not None
    }
    audited = {
        str(event.get("entity_id")): str(event.get("actor_user_id") or "")
        for event in audits
        if event.get("entity_id") is not None
    }
    result: dict[str, str] = {}
    for order in orders:
        order_id = str(order.get("_id"))
        person = str(order.get("created_by") or "") or audited.get(order_id, "")
        result[order_id] = names.get(person, "")
    return result


def list_purchase_orders(database: AppDatabase) -> dict[str, object]:
    """Return purchase orders and the suppliers that can receive a new one.

    Args:
        database: MongoDB database.

    Returns:
        Order rows, newest first, and active suppliers whose purchase-order
        switch is on. Supplier rows are id and name only.
    """
    suppliers = {
        str(row["_id"]): str(row.get("registered_name") or "")
        for row in database.suppliers.find({"is_active": True, "po_required": True})
    }
    uses = purchase_order_uses(database)
    rows = list(database.purchase_orders.find().sort("issued_on", -1))
    creators = _creator_names_for(database, rows)
    orders = []
    for row in rows:
        supplier_id = str(row.get("supplier_id"))
        reference = normalised_reference(row.get("po_reference"))
        holder = uses.get(reference)
        orders.append(
            {
                "id": str(row["_id"]),
                "po_reference": row.get("po_reference"),
                "supplier_id": supplier_id,
                "supplier_name": _supplier_name(database, supplier_id),
                "authorised_amount": _amount_text(row.get("authorised_amount")),
                "currency": row.get("currency"),
                "status": row.get("status"),
                "issued_on": _date_text(row.get("issued_on")),
                "expires_on": _date_text(row.get("expires_on")),
                "used_by_invoice_id": None if holder is None else holder[0],
                "used_by_invoice_number": None if holder is None else holder[1],
                "created_by_name": creators.get(str(row["_id"]), ""),
            }
        )
    choices = [
        {"id": supplier_id, "registered_name": name}
        for supplier_id, name in sorted(suppliers.items(), key=lambda item: item[1])
    ]
    return {"items": orders, "suppliers": choices}


def create_purchase_order(
    database: AppDatabase,
    actor: User,
    *,
    po_reference: str,
    supplier_id: str,
    authorised_amount: str,
    currency: str,
    issued_on: str,
    expires_on: str,
) -> str:
    """Store an open purchase order for a supplier that requires one.

    Args:
        database: MongoDB database.
        actor: Clerk or administrator creating the order.
        po_reference: Order number printed on a later invoice.
        supplier_id: Supplier the order belongs to.
        authorised_amount: Decimal string. It is not a binary float.
        currency: ISO currency of that amount.
        issued_on: ISO date.
        expires_on: ISO date.

    Returns:
        The new purchase-order id.

    Raises:
        PurchaseOrderRejected: The supplier, reference, amount, or dates cannot
            be stored, or the reference is already used.
    """
    reference = " ".join(po_reference.split())
    if not reference or reference.casefold() in _NOT_A_REFERENCE:
        raise PurchaseOrderRejected("Enter a purchase order number.")
    supplier = database.suppliers.find_one({"_id": supplier_id, "is_active": True})
    if supplier is None:
        raise PurchaseOrderRejected("Choose a supplier.")
    if not supplier.get("po_required"):
        raise PurchaseOrderRejected("Turn on purchase orders for this supplier first.")
    amount = _amount(authorised_amount)
    code = currency.strip().upper()
    if len(code) != 3 or not code.isalpha():
        raise PurchaseOrderRejected("Enter the currency as a three-letter code.")
    issued = _iso_date(issued_on, "Enter the issue date.")
    expires = _iso_date(expires_on, "Enter the expiry date.")
    if expires < issued:
        raise PurchaseOrderRejected("The expiry date is before the issue date.")
    order_id = uuid7()
    try:
        with unit_of_work(database):
            database.purchase_orders.insert_one(
                {
                    "_id": str(order_id),
                    "po_reference": reference,
                    "supplier_id": supplier_id,
                    "authorised_amount": money_to_bson(amount),
                    "currency": code,
                    "status": "open",
                    "issued_on": issued.isoformat(),
                    "expires_on": expires.isoformat(),
                    "created_by": str(actor.id),
                }
            )
            record_audit(
                database,
                actor_user_id=actor.id,
                actor_type="user",
                entity_type="purchase_order",
                entity_id=order_id,
                action="purchase_order.created",
                new_value=reference,
            )
    except DuplicateKeyError as exc:
        raise PurchaseOrderRejected("That purchase order number is already used.") from exc
    return str(order_id)


def _creator_names_for(database: AppDatabase, orders: list[dict[str, object]]) -> dict[str, str]:
    """Resolve creator names from the order and, for older orders, the audit."""
    stored = {str(order.get("created_by")) for order in orders if order.get("created_by")}
    missing = [str(order["_id"]) for order in orders if not order.get("created_by")]
    audits: list[dict[str, object]] = []
    if missing:
        audits = list(
            database.audit_logs.find(
                {
                    "entity_type": "purchase_order",
                    "action": "purchase_order.created",
                    "entity_id": {"$in": missing},
                },
                {"entity_id": 1, "actor_user_id": 1},
            )
        )
        stored.update(
            str(event.get("actor_user_id")) for event in audits if event.get("actor_user_id")
        )
    users = []
    if stored:
        users = list(database.users.find({"_id": {"$in": list(stored)}}, {"full_name": 1}))
    return creator_names(orders, audits, users)


def _supplier_name(database: AppDatabase, supplier_id: str) -> str:
    """Return the supplier name, including an inactive supplier on an old order."""
    row = database.suppliers.find_one({"_id": supplier_id}, {"registered_name": 1})
    if row is None:
        return ""
    return str(row.get("registered_name") or "")


def _amount(value: str) -> Decimal:
    """Return a non-negative decimal amount."""
    text = value.strip().replace(",", "").replace(" ", "")
    try:
        amount = Decimal(text)
    except InvalidOperation as exc:
        raise PurchaseOrderRejected("Enter the amount as a decimal number.") from exc
    if amount < 0 or amount.as_tuple().exponent < -4:
        raise PurchaseOrderRejected("Enter the amount as a decimal number.")
    return amount


def _iso_date(value: str, message: str) -> date:
    """Return a calendar date, or reject the field."""
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise PurchaseOrderRejected(message) from exc


def _amount_text(value: object) -> str | None:
    """Return a stored amount as a decimal string."""
    if value is None:
        return None
    try:
        return format(money_from_bson(value), "f")  # type: ignore[arg-type]
    except (AttributeError, TypeError, ValueError):
        return str(value)


def _date_text(value: object) -> str | None:
    """Return a stored date as text."""
    if value is None:
        return None
    if isinstance(value, date):
        return value.isoformat()
    return str(value)
