"""Customer registration and edits.

A customer is the buyer on an invoice. Referenced customers are deactivated
rather than deleted, the same way as suppliers.
"""

from __future__ import annotations

from uuid import UUID

from pymongo.errors import DuplicateKeyError

from app.core.database import AppDatabase, unit_of_work
from app.core.ids import uuid7
from app.core.normalise import normalise_supplier_name
from app.models.identity import User
from app.services.audit import record_audit
from app.services.errors import CustomerNotFound, CustomerRejected


def register_customer(
    database: AppDatabase,
    actor: User,
    *,
    registered_name: str,
    tax_registration_number: str | None,
    billing_address: str,
    shipping_address: str,
    state: str,
) -> str:
    """Store a customer.

    Args:
        database: MongoDB database.
        actor: Administrator registering the customer.
        registered_name: Legal or trading name.
        tax_registration_number: GSTIN, or None when the customer is unregistered.
        billing_address: Billing address copied onto an invoice.
        shipping_address: Delivery address. Empty is allowed.
        state: Customer state.

    Returns:
        The new customer id.

    Raises:
        CustomerRejected: The name is empty or already used.
    """
    name, tax_number = _checked(registered_name, tax_registration_number)
    customer_id = uuid7()
    try:
        with unit_of_work(database):
            database.customers.insert_one(
                {
                    "_id": str(customer_id),
                    "registered_name": name,
                    "normalised_name": normalise_supplier_name(name),
                    "tax_registration_number": tax_number,
                    "billing_address": billing_address.strip(),
                    "shipping_address": shipping_address.strip(),
                    "state": state.strip(),
                    "is_active": True,
                }
            )
            record_audit(
                database,
                actor_user_id=actor.id,
                actor_type="user",
                entity_type="customer",
                entity_id=customer_id,
                action="customer.created",
                new_value=name,
            )
    except DuplicateKeyError as exc:
        raise CustomerRejected("A customer with that name is already registered.") from exc
    return str(customer_id)


def list_customers(database: AppDatabase) -> list[dict[str, object]]:
    """Return every customer for the administrator screen.

    Args:
        database: MongoDB database.

    Returns:
        Active and inactive customers, ordered by name.
    """
    rows = database.customers.find().sort("registered_name", 1)
    return [_row(row) for row in rows]


def list_active_customers(database: AppDatabase) -> list[dict[str, object]]:
    """Return active customers a clerk can copy onto an invoice.

    Args:
        database: MongoDB database.

    Returns:
        Name, GSTIN, addresses, and state, ordered by name.
    """
    rows = database.customers.find({"is_active": True}).sort("registered_name", 1)
    return [_row(row) for row in rows]


def update_customer(
    database: AppDatabase,
    actor: User,
    customer_id: UUID,
    *,
    registered_name: str,
    tax_registration_number: str | None,
    billing_address: str,
    shipping_address: str,
    state: str,
    is_active: bool,
) -> None:
    """Replace the editable customer fields.

    Args:
        database: MongoDB database.
        actor: Administrator making the change.
        customer_id: Customer to update.
        registered_name: Replacement name.
        tax_registration_number: Replacement GSTIN.
        billing_address: Replacement billing address.
        shipping_address: Replacement shipping address.
        state: Replacement state.
        is_active: Whether the customer can still be selected.

    Raises:
        CustomerNotFound: No customer has that id.
        CustomerRejected: The name is empty or already used.
    """
    current = database.customers.find_one({"_id": str(customer_id)})
    if current is None:
        raise CustomerNotFound()
    name, tax_number = _checked(registered_name, tax_registration_number)
    try:
        with unit_of_work(database):
            database.customers.update_one(
                {"_id": str(customer_id)},
                {
                    "$set": {
                        "registered_name": name,
                        "normalised_name": normalise_supplier_name(name),
                        "tax_registration_number": tax_number,
                        "billing_address": billing_address.strip(),
                        "shipping_address": shipping_address.strip(),
                        "state": state.strip(),
                        "is_active": is_active,
                    }
                },
            )
            record_audit(
                database,
                actor_user_id=actor.id,
                actor_type="user",
                entity_type="customer",
                entity_id=customer_id,
                action="customer.updated",
                field_name="registered_name",
                old_value=_text(current.get("registered_name")),
                new_value=name,
            )
            if bool(current.get("is_active", True)) != is_active:
                record_audit(
                    database,
                    actor_user_id=actor.id,
                    actor_type="user",
                    entity_type="customer",
                    entity_id=customer_id,
                    action="customer.activated" if is_active else "customer.deactivated",
                    field_name="is_active",
                    old_value=str(bool(current.get("is_active", True))).lower(),
                    new_value=str(is_active).lower(),
                )
    except DuplicateKeyError as exc:
        raise CustomerRejected("A customer with that name is already registered.") from exc


def _row(row: dict[str, object]) -> dict[str, object]:
    """Return one customer for the API."""
    return {
        "id": str(row["_id"]),
        "registered_name": row.get("registered_name") or "",
        "tax_registration_number": row.get("tax_registration_number"),
        "billing_address": row.get("billing_address") or "",
        "shipping_address": row.get("shipping_address") or "",
        "state": row.get("state") or "",
        "is_active": bool(row.get("is_active", True)),
    }


def _text(value: object) -> str | None:
    """Return a stored customer value as text."""
    if value is None:
        return None
    return str(value)


def _checked(registered_name: str, tax_registration_number: str | None) -> tuple[str, str | None]:
    """Return a trimmed name and GSTIN.

    Raises:
        CustomerRejected: The registered name is empty.
    """
    name = registered_name.strip()
    if not name:
        raise CustomerRejected("Enter the customer name.")
    tax_number = None if tax_registration_number is None else tax_registration_number.strip()
    return name, tax_number or None
