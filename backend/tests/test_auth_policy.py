"""Authentication rules that do not need MongoDB."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from app.core.passwords import generate_temporary_password, validate_password
from app.core.security_tokens import tokens_match
from app.schemas.auth import LoginRequest, PasswordChangeRequest, UserUpdateRequest
from app.services.auth_policy import (
    login_is_locked,
    normalise_email,
    reject_secret_audit,
    removes_last_active_admin,
    session_rejection_reason,
)
from pydantic import ValidationError

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
WINDOW = timedelta(minutes=15)


def test_four_failures_do_not_lock_and_five_do() -> None:
    recent = [NOW - timedelta(minutes=1)] * 4
    assert not login_is_locked(recent, now=NOW, limit=5, window=WINDOW)
    assert login_is_locked([*recent, NOW], now=NOW, limit=5, window=WINDOW)


def test_a_failure_outside_the_window_does_not_count() -> None:
    times = [NOW - WINDOW - timedelta(seconds=1), NOW, NOW, NOW, NOW]
    assert not login_is_locked(times, now=NOW, limit=5, window=WINDOW)
    times[0] = NOW - WINDOW
    assert login_is_locked(times, now=NOW, limit=5, window=WINDOW)


def test_session_rejects_the_exact_expiry_and_a_deactivated_account() -> None:
    assert (
        session_rejection_reason(
            revoked_at=None,
            expires_at=NOW,
            idle_expires_at=NOW + timedelta(minutes=1),
            user_is_active=True,
            now=NOW,
        )
        == "expired"
    )
    assert (
        session_rejection_reason(
            revoked_at=None,
            expires_at=NOW + timedelta(hours=1),
            idle_expires_at=NOW,
            user_is_active=True,
            now=NOW,
        )
        == "idle"
    )
    assert (
        session_rejection_reason(
            revoked_at=NOW,
            expires_at=NOW + timedelta(hours=1),
            idle_expires_at=NOW + timedelta(minutes=1),
            user_is_active=True,
            now=NOW,
        )
        == "revoked"
    )
    assert (
        session_rejection_reason(
            revoked_at=None,
            expires_at=NOW + timedelta(hours=1),
            idle_expires_at=NOW + timedelta(minutes=1),
            user_is_active=False,
            now=NOW,
        )
        == "inactive"
    )
    assert (
        session_rejection_reason(
            revoked_at=None,
            expires_at=NOW + timedelta(seconds=1),
            idle_expires_at=NOW + timedelta(seconds=1),
            user_is_active=True,
            now=NOW,
        )
        is None
    )


def test_last_active_admin_cannot_be_removed() -> None:
    assert removes_last_active_admin(
        target_is_active_admin=True,
        active_admin_count=1,
        will_be_active_admin=False,
    )
    assert not removes_last_active_admin(
        target_is_active_admin=True,
        active_admin_count=2,
        will_be_active_admin=False,
    )
    assert not removes_last_active_admin(
        target_is_active_admin=False,
        active_admin_count=1,
        will_be_active_admin=False,
    )


def test_sign_in_ignores_a_client_role_and_admin_update_rejects_a_password() -> None:
    login = LoginRequest.model_validate(
        {"email": "ada@northwind.example", "password": "Correct-Horse-4", "role": "admin"}
    )
    assert login.email == "ada@northwind.example"
    assert not hasattr(login, "role")
    change = PasswordChangeRequest.model_validate(
        {
            "current_password": "Correct-Horse-4",
            "new_password": "Correct-Horse-5",
            "role": "admin",
        }
    )
    assert not hasattr(change, "role")
    with pytest.raises(ValidationError):
        UserUpdateRequest.model_validate({"role": "admin", "password_hash": "secret"})
    assert UserUpdateRequest.model_validate({}).role is None


def test_audit_rejects_secrets_and_long_values() -> None:
    with pytest.raises(ValueError, match="secret"):
        reject_secret_audit(
            field_name="password",
            old_value=None,
            new_value=None,
            reason=None,
        )
    with pytest.raises(ValueError, match="too long"):
        reject_secret_audit(
            field_name="role",
            old_value=None,
            new_value="x" * 2001,
            reason=None,
        )
    reject_secret_audit(field_name="role", old_value="clerk", new_value="admin", reason=None)


def test_email_normalisation_and_temporary_passwords() -> None:
    assert normalise_email("  Ada@Northwind.Example ") == "ada@northwind.example"
    with pytest.raises(ValueError):
        normalise_email("not-an-email")
    first = generate_temporary_password()
    second = generate_temporary_password()
    validate_password(first)
    validate_password(second)
    assert first != second


def test_csrf_header_must_match_the_cookie() -> None:
    assert tokens_match("token-value", "token-value")
    assert not tokens_match("token-value", "other-value")
    assert not tokens_match(None, "token-value")
    assert not tokens_match("", "")
