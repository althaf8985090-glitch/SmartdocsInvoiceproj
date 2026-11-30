"""Decisions for sign-in, sessions, and the last administrator.

These functions do not touch the database. The account service loads the
facts and applies the result, so the boundaries can be tested on their own.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta
from uuid import UUID, uuid5

LOGIN_NAMESPACE = UUID("6f0c2a1e-7b14-4e0a-9c3d-1a2b3c4d5e6f")
_SECRET_FIELDS = frozenset(
    {
        "password",
        "password_hash",
        "token",
        "token_hash",
        "temporary_password",
        "csrf_token",
        "pin",
        "staff_delete_pin",
    }
)
_MAX_AUDIT_TEXT = 2000


def normalise_email(value: str) -> str:
    """Return a stored form of an email address.

    Args:
        value: Address typed by a person.

    Returns:
        The stripped, lower-case address.

    Raises:
        ValueError: The address has no local part or domain.
    """
    email = value.strip().casefold()
    local, separator, domain = email.partition("@")
    if separator != "@" or not local or not domain or " " in email:
        raise ValueError("email is not usable")
    return email


def login_failure_entity_id(email: str) -> UUID:
    """Return a stable id for a failed sign-in that has no user row.

    Args:
        email: Normalised email. It is not written into the audit text.

    Returns:
        A UUID derived from the email, used only as audit_logs.entity_id.
    """
    return uuid5(LOGIN_NAMESPACE, email)


def login_is_locked(
    failure_times: Sequence[datetime],
    *,
    now: datetime,
    limit: int,
    window: timedelta,
) -> bool:
    """Return whether this email and source must wait before another attempt.

    A further failure is not added while the lock holds, so the window can
    end. five failures, then a 15 minute wait.

    Args:
        failure_times: Timestamps of failed attempts for one email and source.
        now: Clock reading for this attempt.
        limit: Number of failures that starts the lock.
        window: How far back, and how long the lock lasts.

    Returns:
        True when the recent failures have reached the limit.
    """
    threshold = now - window
    recent = sum(1 for stamp in failure_times if stamp >= threshold)
    return recent >= limit


def session_rejection_reason(
    *,
    revoked_at: datetime | None,
    expires_at: datetime,
    idle_expires_at: datetime,
    user_is_active: bool,
    now: datetime,
) -> str | None:
    """Return why a session cannot be used, or None when it can.

    The exact expiry instant is rejected. A deactivated account fails even
    when the cookie has not reached its expiry.

    Args:
        revoked_at: When logout or deactivation revoked the row.
        expires_at: Absolute end of the session.
        idle_expires_at: End of the idle window.
        user_is_active: Current users.is_active value.
        now: Clock reading for this request.

    Returns:
        A short reason, or None when the session may proceed.
    """
    if revoked_at is not None:
        return "revoked"
    if not user_is_active:
        return "inactive"
    if now >= expires_at:
        return "expired"
    if now >= idle_expires_at:
        return "idle"
    return None


def removes_last_active_admin(
    *,
    target_is_active_admin: bool,
    active_admin_count: int,
    will_be_active_admin: bool,
) -> bool:
    """Return whether a user change would leave no active administrator.

    The count includes the target. Demotion and deactivation are both covered.
    A person who is not an active admin cannot be the last one.

    Args:
        target_is_active_admin: The account is currently an active admin.
        active_admin_count: Active admin rows, including the target.
        will_be_active_admin: The account would still be an active admin.

    Returns:
        True when the change must be refused.
    """
    if not target_is_active_admin or will_be_active_admin:
        return False
    return active_admin_count <= 1


def reject_secret_audit(
    *,
    field_name: str | None,
    old_value: str | None,
    new_value: str | None,
    reason: str | None,
) -> None:
    """Refuse audit text that would store a secret or a document.

    Args:
        field_name: Column or attribute name, when the event is a field change.
        old_value: Previous value.
        new_value: New value.
        reason: Free-text reason.

    Raises:
        ValueError: The audit row must not be inserted.
    """
    if field_name in _SECRET_FIELDS:
        raise ValueError("Audit cannot store a secret field.")
    for value in (old_value, new_value, reason):
        if value is not None and len(value) > _MAX_AUDIT_TEXT:
            raise ValueError("Audit value is too long.")
