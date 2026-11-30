"""Insert audit documents.

The writer refuses secret field names and very long values. It also refuses
to update or delete. Passwords, session tokens, and document bodies do not
belong in this collection.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from app.core.database import AppDatabase
from app.core.ids import uuid7
from app.core.request_context import request_id_var
from app.models.audit import AuditLog, audit_document
from app.services.auth_policy import reject_secret_audit
from app.services.safeguards import reject_audit_mutation


def record_audit(
    database: AppDatabase,
    *,
    actor_user_id: UUID | None,
    actor_type: str,
    entity_type: str,
    entity_id: UUID,
    action: str,
    field_name: str | None = None,
    old_value: str | None = None,
    new_value: str | None = None,
    reason: str | None = None,
    invoice_id: UUID | None = None,
    created_at: datetime | None = None,
) -> None:
    """Insert one audit document.

    Args:
        database: MongoDB database.
        actor_user_id: Signed-in person, or None for a system row.
        actor_type: `user` or `system`.
        entity_type: Kind of record the event concerns.
        entity_id: Identifier of that record.
        action: Controlled event name.
        field_name: Changed field, when the event is a field change.
        old_value: Previous stored text. Secrets are rejected.
        new_value: New stored text. Secrets are rejected.
        reason: Why the person made the change.
        invoice_id: Related invoice, when the event is about one.
        created_at: Stored time. A save passes later milliseconds so the
            changes stay in the order they were saved. MongoDB stores
            milliseconds, so a smaller step would collapse.

    Raises:
        ValueError: The values must not be stored.
    """
    reject_secret_audit(
        field_name=field_name,
        old_value=old_value,
        new_value=new_value,
        reason=reason,
    )
    if action.startswith("audit.") and action.endswith(("updated", "deleted")):
        reject_audit_mutation()
    row = AuditLog(
        id=uuid7(),
        actor_user_id=actor_user_id,
        actor_type=actor_type,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        field_name=field_name,
        old_value=old_value,
        new_value=new_value,
        reason=reason,
        request_id=request_id_var.get("") or None,
        invoice_id=invoice_id,
        created_at=created_at or datetime.now(UTC),
    )
    database.audit_logs.insert_one(audit_document(row))
