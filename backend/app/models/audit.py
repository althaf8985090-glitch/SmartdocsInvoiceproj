"""Audit documents and business settings.

Audit inserts are the only application write. Updates and deletes are refused
by reject_audit_mutation before a caller could persist them.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID


@dataclass
class AuditLog:
    """One business or security event."""

    id: UUID
    actor_user_id: UUID | None
    actor_type: str
    entity_type: str
    entity_id: UUID
    action: str
    field_name: str | None = None
    old_value: str | None = None
    new_value: str | None = None
    reason: str | None = None
    request_id: str | None = None
    invoice_id: UUID | None = None
    created_at: datetime | None = None


@dataclass
class SystemSetting:
    """One configurable business value."""

    key: str
    value: Any
    updated_by: UUID
    updated_at: datetime | None = None


def audit_document(row: AuditLog) -> dict[str, object]:
    """Return the MongoDB document for an audit event.

    Args:
        row: Event to insert.

    Returns:
        A document with no password and no session token.
    """
    return {
        "_id": str(row.id),
        "actor_user_id": None if row.actor_user_id is None else str(row.actor_user_id),
        "actor_type": row.actor_type,
        "invoice_id": None if row.invoice_id is None else str(row.invoice_id),
        "entity_type": row.entity_type,
        "entity_id": str(row.entity_id),
        "action": row.action,
        "field_name": row.field_name,
        "old_value": row.old_value,
        "new_value": row.new_value,
        "reason": row.reason,
        "request_id": row.request_id,
        "created_at": row.created_at,
    }


def audit_from_document(document: dict[str, object]) -> AuditLog:
    """Build an audit event from a stored document.

    Args:
        document: Row from the audit_logs collection.

    Returns:
        The event.
    """
    actor = document.get("actor_user_id")
    invoice = document.get("invoice_id")
    return AuditLog(
        id=UUID(str(document["_id"])),
        actor_user_id=None if actor is None else UUID(str(actor)),
        actor_type=str(document["actor_type"]),
        entity_type=str(document["entity_type"]),
        entity_id=UUID(str(document["entity_id"])),
        action=str(document["action"]),
        field_name=document.get("field_name"),  # type: ignore[arg-type]
        old_value=document.get("old_value"),  # type: ignore[arg-type]
        new_value=document.get("new_value"),  # type: ignore[arg-type]
        reason=document.get("reason"),  # type: ignore[arg-type]
        request_id=document.get("request_id"),  # type: ignore[arg-type]
        invoice_id=None if invoice is None else UUID(str(invoice)),
        created_at=document.get("created_at"),  # type: ignore[arg-type]
    )
