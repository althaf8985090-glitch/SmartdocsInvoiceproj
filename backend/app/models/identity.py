"""Employees, sessions, and login-attempt documents."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass
class User:
    """A council employee who can sign in.

    Deactivation keeps the document. Invoices and audit entries refer to it.
    The string form lists identity fields and leaves the password hash out.
    """

    id: UUID
    full_name: str
    email: str
    password_hash: str
    role: str
    is_active: bool
    must_change_password: bool
    account_setup_required: bool = False
    phone: str | None = None
    date_of_birth: str | None = None
    created_by: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def __repr__(self) -> str:
        """Show identity fields and leave the password hash out of logs."""
        return (
            f"User(id={self.id!r}, email={self.email!r}, role={self.role!r}, "
            f"is_active={self.is_active!r})"
        )


@dataclass
class UserSession:
    """A server-side login.

    The cookie holds a random token. Only the SHA-256 hash of that token is
    stored, so a database read does not reveal a usable session.
    """

    id: UUID
    user_id: UUID
    token_hash: str
    expires_at: datetime
    idle_expires_at: datetime
    revoked_at: datetime | None = None
    created_at: datetime | None = None


@dataclass
class LoginAttempt:
    """One sign-in try, used to slow password guessing."""

    id: UUID
    email: str
    source_hash: str
    succeeded: bool
    attempted_at: datetime


def user_document(user: User) -> dict[str, object]:
    """Return the MongoDB document for an employee.

    Args:
        user: Account to store.

    Returns:
        A document whose `_id` is the string form of the UUID.
    """
    return {
        "_id": str(user.id),
        "full_name": user.full_name,
        "email": user.email,
        "password_hash": user.password_hash,
        "role": user.role,
        "is_active": user.is_active,
        "must_change_password": user.must_change_password,
        "account_setup_required": user.account_setup_required,
        "phone": user.phone,
        "date_of_birth": user.date_of_birth,
        "created_by": None if user.created_by is None else str(user.created_by),
        "created_at": user.created_at,
        "updated_at": user.updated_at,
    }


def user_from_document(document: dict[str, object]) -> User:
    """Build an employee from a stored document.

    Args:
        document: Row from the users collection.

    Returns:
        The account, including the password hash for verification.
    """
    created_by = document.get("created_by")
    return User(
        id=UUID(str(document["_id"])),
        full_name=str(document["full_name"]),
        email=str(document["email"]),
        password_hash=str(document["password_hash"]),
        role=str(document["role"]),
        is_active=bool(document["is_active"]),
        must_change_password=bool(document["must_change_password"]),
        account_setup_required=bool(document.get("account_setup_required", False)),
        phone=None if document.get("phone") in {None, ""} else str(document.get("phone")),
        date_of_birth=None
        if document.get("date_of_birth") in {None, ""}
        else str(document.get("date_of_birth")),
        created_by=None if created_by is None else UUID(str(created_by)),
        created_at=document.get("created_at"),  # type: ignore[arg-type]
        updated_at=document.get("updated_at"),  # type: ignore[arg-type]
    )


def session_document(row: UserSession) -> dict[str, object]:
    """Return the MongoDB document for a session.

    Args:
        row: Session to store.

    Returns:
        A document. The raw token is not included.
    """
    return {
        "_id": str(row.id),
        "user_id": str(row.user_id),
        "token_hash": row.token_hash,
        "expires_at": row.expires_at,
        "idle_expires_at": row.idle_expires_at,
        "revoked_at": row.revoked_at,
        "created_at": row.created_at,
    }


def session_from_document(document: dict[str, object]) -> UserSession:
    """Build a session from a stored document.

    Args:
        document: Row from the sessions collection.

    Returns:
        The session row.
    """
    revoked = document.get("revoked_at")
    return UserSession(
        id=UUID(str(document["_id"])),
        user_id=UUID(str(document["user_id"])),
        token_hash=str(document["token_hash"]),
        expires_at=document["expires_at"],  # type: ignore[arg-type]
        idle_expires_at=document["idle_expires_at"],  # type: ignore[arg-type]
        revoked_at=revoked,  # type: ignore[arg-type]
        created_at=document.get("created_at"),  # type: ignore[arg-type]
    )
