"""Financial safeguards stored in MongoDB.

Money rejects binary floats. Duty rules refuse self-approval, uploader
changes, extraction rewrites, and audit mutation. The approved-identity
index is checked when MongoDB is reachable.
"""

from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

import pytest
from app.core.money import MONEY_FIELDS, money_from_bson, money_to_bson
from app.services.safeguards import (
    SafeguardError,
    reject_audit_mutation,
    reject_extraction_rewrite,
    reject_self_approval,
    reject_uploader_change,
)
from bson.decimal128 import Decimal128
from pymongo.errors import DuplicateKeyError


def test_money_fields_round_trip_as_decimal128() -> None:
    stored = money_to_bson(Decimal("5000.0000"))
    assert isinstance(stored, Decimal128)
    assert money_from_bson(stored) == Decimal("5000.0000")
    with pytest.raises(TypeError):
        money_to_bson(1.25)  # type: ignore[arg-type]
    assert ("purchase_orders", "authorised_amount") in MONEY_FIELDS


def test_duty_rules_refuse_the_forbidden_writes() -> None:
    person = uuid4()
    other = uuid4()
    with pytest.raises(SafeguardError, match="self_approval_forbidden"):
        reject_self_approval(person, person)
    reject_self_approval(other, person)
    with pytest.raises(SafeguardError, match="uploader_immutable"):
        reject_uploader_change(person, other)
    with pytest.raises(SafeguardError, match="extraction_result_immutable"):
        reject_extraction_rewrite({"invoice_number": "A"}, {"invoice_number": "B"})
    reject_extraction_rewrite({"invoice_number": "A"}, {"invoice_number": "A"})
    with pytest.raises(SafeguardError, match="audit_log_append_only"):
        reject_audit_mutation()


def test_second_approved_identity_is_rejected(mongo_database) -> None:
    first = {
        "_id": "invoice-1",
        "supplier_id": "supplier-1",
        "invoice_number_normalised": "INV-1",
        "workflow_status": "APPROVED",
    }
    mongo_database.invoices.insert_one(first)
    with pytest.raises(DuplicateKeyError):
        mongo_database.invoices.insert_one({**first, "_id": "invoice-2"})
    mongo_database.invoices.insert_one({**first, "_id": "invoice-3", "workflow_status": "REJECTED"})
