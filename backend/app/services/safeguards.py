"""Repository rules for writes MongoDB does not enforce by itself.

MongoDB does not raise on these changes by itself. The application refuses
them before it writes. A client that talks to the database directly can
bypass this module.
"""

from __future__ import annotations

from uuid import UUID


class SafeguardError(Exception):
    """A financial or duty rule refused a write."""

    def __init__(self, code: str) -> None:
        """Store the stable rule code.

        Args:
            code: Short name recorded by the caller. It is not a password.
        """
        super().__init__(code)
        self.code = code


def reject_self_approval(actor_id: UUID, uploaded_by: UUID) -> None:
    """Refuse an approval by the person who uploaded the invoice.

    Args:
        actor_id: Person attempting the decision.
        uploaded_by: Person who uploaded the invoice.

    Raises:
        SafeguardError: The actor is the uploader.
    """
    if actor_id == uploaded_by:
        raise SafeguardError("self_approval_forbidden")


def reject_uploader_change(current: UUID, proposed: UUID) -> None:
    """Refuse a change to the stored uploader.

    Args:
        current: Uploader already stored.
        proposed: Uploader in the incoming write.

    Raises:
        SafeguardError: The uploader would change.
    """
    if current != proposed:
        raise SafeguardError("uploader_immutable")


def reject_extraction_rewrite(current_json: object, proposed_json: object) -> None:
    """Refuse a change to stored extraction JSON.

    `is_current` may change. The extracted payload may not.

    Args:
        current_json: Payload already stored.
        proposed_json: Payload in the incoming write.

    Raises:
        SafeguardError: The payload would change.
    """
    if current_json != proposed_json:
        raise SafeguardError("extraction_result_immutable")


def reject_audit_mutation() -> None:
    """Refuse an update or delete of an audit document.

    Raises:
        SafeguardError: Audit history is append-only in the application.
    """
    raise SafeguardError("audit_log_append_only")
