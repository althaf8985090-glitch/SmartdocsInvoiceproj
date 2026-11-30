"""Administrator account management."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter

from app.api.deps import Admin, Csrf, CurrentSettings, Db
from app.schemas.auth import (
    AccountCreatedResponse,
    PasswordResetResponse,
    StaffDeleteRequest,
    UserCreateRequest,
    UserPublic,
    UserUpdateRequest,
)
from app.services.accounts import create_user, delete_user, list_users, reset_password, update_user

router = APIRouter(prefix="/admin/users", tags=["users"])


@router.post("", response_model=AccountCreatedResponse)
def create(body: UserCreateRequest, db: Db, principal: Admin, _: Csrf) -> AccountCreatedResponse:
    """Create an employee and return the generated password once.

    Args:
        body: Email and role. A password in the body is rejected.
        db: Database session.
        principal: Administrator.
        _: CSRF check.

    Returns:
        The public account and the password the administrator can copy.
    """
    created = create_user(db, principal.user, email=body.email, role=body.role)
    return AccountCreatedResponse(
        user=UserPublic.model_validate(created.user),
        temporary_password=created.temporary_password,
    )


@router.get("", response_model=list[UserPublic])
def read_users(db: Db, principal: Admin) -> list[UserPublic]:
    """List staff accounts. Password hashes are not copied onto the response.

    Args:
        db: Database session.
        principal: Administrator.

    Returns:
        Every account the administrator can enable, disable, or delete.
    """
    del principal
    return [UserPublic.model_validate(account) for account in list_users(db)]


@router.delete("/{user_id}")
def remove(
    user_id: UUID,
    body: StaffDeleteRequest,
    db: Db,
    settings: CurrentSettings,
    principal: Admin,
    _: Csrf,
) -> dict[str, str]:
    """Delete a staff account when the environment pin matches.

    Args:
        user_id: Account to delete.
        body: Security pin. It is not written to the audit log.
        db: Database session.
        settings: Configured pin.
        principal: Administrator.
        _: CSRF check.

    Returns:
        A short confirmation. The deleted account is not described.
    """
    delete_user(db, settings, principal.user, user_id, pin=body.pin)
    return {"status": "deleted"}


@router.patch("/{user_id}", response_model=UserPublic)
def update(
    user_id: UUID,
    body: UserUpdateRequest,
    db: Db,
    principal: Admin,
    _: Csrf,
) -> UserPublic:
    """Change an account's role or activation.

    Args:
        user_id: Account to change.
        body: Role, activation, or both. Other fields are rejected.
        db: Database session.
        principal: Administrator.
        _: CSRF check.

    Returns:
        The public account after the change.
    """
    account = update_user(
        db,
        principal.user,
        user_id,
        role=body.role,
        is_active=body.is_active,
    )
    return UserPublic.model_validate(account)


@router.post("/{user_id}/password-reset", response_model=PasswordResetResponse)
def reset(user_id: UUID, db: Db, principal: Admin, _: Csrf) -> PasswordResetResponse:
    """Set a temporary password and revoke that account's sessions.

    Args:
        user_id: Account to reset.
        db: Database session.
        principal: Administrator.
        _: CSRF check.

    Returns:
        The public account and the temporary password, shown this once.
    """
    result = reset_password(db, principal.user, user_id)
    return PasswordResetResponse(
        user=UserPublic.model_validate(result.user),
        temporary_password=result.temporary_password,
    )
