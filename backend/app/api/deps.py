"""Request dependencies for database access and the signed-in account.

Role names in the request body are not read here. The principal comes from
the session cookie and the users document.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, Request

from app.core.config import Settings, get_settings
from app.core.database import AppDatabase, get_database
from app.core.security_tokens import CSRF_COOKIE, CSRF_HEADER, SESSION_COOKIE, tokens_match
from app.models.identity import User, UserSession, user_from_document
from app.services.accounts import find_login_session
from app.services.auth_policy import session_rejection_reason
from app.services.errors import (
    AccountSetupRequired,
    AuthenticationRequired,
    CsrfRejected,
    PasswordChangeRequired,
    PermissionDenied,
)


@dataclass(frozen=True)
class Principal:
    """The account and session established by the cookie.

    Attributes:
        user: Active employee.
        login_session: Server session. Logout revokes this document.
    """

    user: User
    login_session: UserSession


def get_db() -> AppDatabase:
    """Return the MongoDB database for this request.

    Writes are committed by the service. There is no SQL session to close.
    """
    return get_database()


def require_csrf(request: Request) -> None:
    """Reject a state-changing request whose CSRF header does not match.

    Args:
        request: Current HTTP request.

    Raises:
        CsrfRejected: The cookie and header are missing or different.
    """
    if not tokens_match(request.cookies.get(CSRF_COOKIE), request.headers.get(CSRF_HEADER)):
        raise CsrfRejected()


def require_user(
    request: Request,
    db: Annotated[AppDatabase, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Principal:
    """Load the account for the session cookie and extend the idle window.

    Args:
        request: Current HTTP request.
        db: MongoDB database.
        settings: Idle lifetime.

    Returns:
        The signed-in principal.

    Raises:
        AuthenticationRequired: The cookie is missing, expired, revoked, or
            belongs to a deactivated account.
    """
    row = find_login_session(db, request.cookies.get(SESSION_COOKIE))
    if row is None:
        raise AuthenticationRequired()
    document = db.users.find_one({"_id": str(row.user_id)})
    user = None if document is None else user_from_document(document)
    now = datetime.now(UTC)
    if user is None or session_rejection_reason(
        revoked_at=row.revoked_at,
        expires_at=row.expires_at,
        idle_expires_at=row.idle_expires_at,
        user_is_active=user.is_active,
        now=now,
    ):
        raise AuthenticationRequired()
    idle_until = now + timedelta(minutes=settings.session_idle_minutes)
    db.sessions.update_one(
        {"_id": str(row.id)},
        {"$set": {"idle_expires_at": min(row.expires_at, idle_until)}},
    )
    row.idle_expires_at = min(row.expires_at, idle_until)
    return Principal(user=user, login_session=row)


def require_ready(principal: Annotated[Principal, Depends(require_user)]) -> Principal:
    """Allow invoice work only after one-time setup and any temporary password.

    Sign-in, sign-out, the current account, password change, and setup stay on
    `require_user` so a new account can finish the form.

    Args:
        principal: Signed-in account.

    Returns:
        The same principal when the account can work on invoices.

    Raises:
        AccountSetupRequired: The one-time setup form is still waiting.
        PasswordChangeRequired: A temporary password has not been replaced.
    """
    if principal.user.account_setup_required:
        raise AccountSetupRequired()
    if principal.user.must_change_password:
        raise PasswordChangeRequired()
    return principal


def require_admin(principal: Annotated[Principal, Depends(require_user)]) -> Principal:
    """Allow an active administrator who is not holding a temporary password.

    Args:
        principal: Signed-in account.

    Returns:
        The same principal when the role is admin.

    Raises:
        PasswordChangeRequired: The administrator must replace a temporary password.
        PermissionDenied: The account is not an administrator.
    """
    if principal.user.account_setup_required:
        raise AccountSetupRequired()
    if principal.user.must_change_password:
        raise PasswordChangeRequired()
    if principal.user.role != "admin":
        raise PermissionDenied()
    return principal


Db = Annotated[AppDatabase, Depends(get_db)]
SignedIn = Annotated[Principal, Depends(require_user)]
Ready = Annotated[Principal, Depends(require_ready)]
Admin = Annotated[Principal, Depends(require_admin)]
Csrf = Annotated[None, Depends(require_csrf)]
CurrentSettings = Annotated[Settings, Depends(get_settings)]
