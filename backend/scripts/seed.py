"""Load synthetic reference data.

The people, suppliers and purchase orders in this script are fictional. They
exist so a demonstration can exercise matching and approval rules. The script
refuses missing or placeholder passwords and never prints a password.

Re-running the script does not reset a password that is already stored.
"""

from __future__ import annotations

import sys
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

from app.core.database import get_database
from app.core.ids import uuid7
from app.core.money import money_to_bson
from app.core.normalise import normalise_supplier_name
from app.core.passwords import PasswordPolicyError, hash_password, load_seed_passwords
from app.models.identity import User, user_document
from pymongo.errors import PyMongoError

_ADMIN_EMAIL = "ada.okonkwo@northwind.example"
_SECOND_ADMIN_EMAIL = "ben.shah@northwind.example"
_CLERK_EMAIL = "cara.bennett@northwind.example"

_SETTINGS: dict[str, object] = {
    "approval_thresholds": {"GBP": "5000.00"},
    "max_invoice_age_days": 90,
    "future_date_tolerance_days": 0,
    "arithmetic_tolerance_minor_units": 1,
    "max_upload_bytes": 10 * 1024 * 1024,
    "max_page_count": 20,
}


def seed_reference_data(admin_password: str, demo_password: str) -> None:
    """Insert sample users, suppliers, purchase orders and settings.

    Args:
        admin_password: Password for the bootstrap administrator.
        demo_password: Password for the second administrator and the clerk.
    """
    database = get_database()
    admin_id = _ensure_user(
        database,
        email=_ADMIN_EMAIL,
        full_name="Ada Okonkwo",
        role="admin",
        password=admin_password,
        created_by=None,
    )
    _ensure_user(
        database,
        email=_SECOND_ADMIN_EMAIL,
        full_name="Ben Shah",
        role="admin",
        password=demo_password,
        created_by=admin_id,
    )
    _ensure_user(
        database,
        email=_CLERK_EMAIL,
        full_name="Cara Bennett",
        role="clerk",
        password=demo_password,
        created_by=admin_id,
    )
    harbour = _ensure_supplier(
        database,
        registered_name="Harbour Office Supplies Ltd",
        tax_registration_number="GB145778812",
        address="14 Quay Street, Bristol, BS1 4AN",
        po_required=False,
        aliases=("Harbour Office Supplies",),
    )
    meridian = _ensure_supplier(
        database,
        registered_name="Meridian Facilities Services Ltd",
        tax_registration_number="GB220198334",
        address="8 Canal Road, Leeds, LS1 4AG",
        po_required=False,
        aliases=("Meridian Facilities",),
    )
    _ensure_supplier(
        database,
        registered_name="Pennine Print Co-operative",
        tax_registration_number="GB308811276",
        address="2 Mill Lane, Halifax, HX1 1TH",
        po_required=False,
        aliases=(),
    )
    _ensure_purchase_order(
        database,
        po_reference="PO-1001",
        supplier_id=harbour,
        authorised_amount=Decimal("2500.0000"),
        currency="GBP",
        status="open",
        issued_on=date(2026, 1, 15),
        expires_on=date(2026, 12, 31),
    )
    _ensure_purchase_order(
        database,
        po_reference="PO-1002",
        supplier_id=meridian,
        authorised_amount=Decimal("12000.0000"),
        currency="GBP",
        status="open",
        issued_on=date(2026, 2, 1),
        expires_on=date(2026, 12, 31),
    )
    _ensure_purchase_order(
        database,
        po_reference="PO-1003",
        supplier_id=harbour,
        authorised_amount=Decimal("400.0000"),
        currency="GBP",
        status="closed",
        issued_on=date(2025, 11, 1),
        expires_on=date(2026, 3, 31),
    )
    for key, value in _SETTINGS.items():
        database.system_settings.update_one(
            {"_id": key},
            {"$setOnInsert": {"value": value, "updated_by": str(admin_id)}},
            upsert=True,
        )


def _ensure_user(
    database: object,
    *,
    email: str,
    full_name: str,
    role: str,
    password: str,
    created_by: UUID | None,
) -> UUID:
    """Insert a synthetic user when the email is new.

    An existing document is left unchanged so a second run does not rotate the
    password or revive a deactivated account.
    """
    existing = database.users.find_one({"email": email})  # type: ignore[attr-defined]
    if existing is not None:
        print(f"Left existing synthetic account unchanged: {email}")
        return UUID(str(existing["_id"]))
    now = datetime.now(UTC)
    user = User(
        id=uuid7(),
        full_name=full_name,
        email=email,
        password_hash=hash_password(password),
        role=role,
        is_active=True,
        must_change_password=True,
        created_by=created_by,
        created_at=now,
        updated_at=now,
    )
    database.users.insert_one(user_document(user))  # type: ignore[attr-defined]
    print(f"Created synthetic account: {email} ({role})")
    return user.id


def _ensure_supplier(
    database: object,
    *,
    registered_name: str,
    tax_registration_number: str,
    address: str,
    po_required: bool,
    aliases: tuple[str, ...],
    approval_threshold: Decimal = Decimal("5000.00"),
    threshold_currency: str = "GBP",
) -> UUID:
    """Insert a fictional supplier and its aliases when they are missing."""
    normalised = normalise_supplier_name(registered_name)
    existing = database.suppliers.find_one({"normalised_name": normalised})  # type: ignore[attr-defined]
    if existing is None:
        supplier_id = uuid7()
        database.suppliers.insert_one(  # type: ignore[attr-defined]
            {
                "_id": str(supplier_id),
                "registered_name": registered_name,
                "normalised_name": normalised,
                "tax_registration_number": tax_registration_number,
                "address": address,
                "po_required": po_required,
                "approval_threshold": money_to_bson(approval_threshold),
                "threshold_currency": threshold_currency,
                "is_active": True,
            }
        )
    else:
        supplier_id = UUID(str(existing["_id"]))
        if existing.get("approval_threshold") is None:
            database.suppliers.update_one(  # type: ignore[attr-defined]
                {"_id": str(supplier_id)},
                {
                    "$set": {
                        "approval_threshold": money_to_bson(approval_threshold),
                        "threshold_currency": threshold_currency,
                    }
                },
            )
    for alias in aliases:
        normalised_alias = normalise_supplier_name(alias)
        found = database.supplier_aliases.find_one(  # type: ignore[attr-defined]
            {"normalised_alias": normalised_alias}
        )
        if found is None:
            database.supplier_aliases.insert_one(  # type: ignore[attr-defined]
                {
                    "_id": str(uuid7()),
                    "supplier_id": str(supplier_id),
                    "alias": alias,
                    "normalised_alias": normalised_alias,
                }
            )
    return supplier_id


def _ensure_purchase_order(
    database: object,
    *,
    po_reference: str,
    supplier_id: UUID,
    authorised_amount: Decimal,
    currency: str,
    status: str,
    issued_on: date,
    expires_on: date,
) -> None:
    """Insert a fictional purchase order when its reference is new."""
    existing = database.purchase_orders.find_one({"po_reference": po_reference})  # type: ignore[attr-defined]
    if existing is not None:
        return
    database.purchase_orders.insert_one(  # type: ignore[attr-defined]
        {
            "_id": str(uuid7()),
            "po_reference": po_reference,
            "supplier_id": str(supplier_id),
            "authorised_amount": money_to_bson(authorised_amount),
            "currency": currency,
            "status": status,
            "issued_on": issued_on.isoformat(),
            "expires_on": expires_on.isoformat(),
        }
    )


def main() -> None:
    """Validate passwords, then write the synthetic reference data."""
    try:
        admin_password, demo_password = load_seed_passwords()
    except PasswordPolicyError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from None
    try:
        seed_reference_data(admin_password, demo_password)
    except PyMongoError:
        print("Could not connect to MongoDB. Check MONGODB_URI.", file=sys.stderr)
        raise SystemExit(1) from None
    print("Seed completed. Passwords were not written to a file.")


if __name__ == "__main__":
    main()
