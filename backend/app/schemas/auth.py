"""Public account payloads.

Password hashes and session tokens are not fields on these models. A role
sent to sign-in or password change is ignored by using a model that has no
role field and forbids nothing extra on those two requests.
"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class UserPublic(BaseModel):
    """An employee as shown to the browser."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    email: str
    role: str
    is_active: bool
    must_change_password: bool
    account_setup_required: bool = False
    phone: str | None = None
    date_of_birth: str | None = None


class LoginRequest(BaseModel):
    """Sign-in body. Any role field in the JSON is ignored."""

    model_config = ConfigDict(extra="ignore")

    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)


class LoginResponse(BaseModel):
    """Signed-in account and the CSRF token that matches the new cookie."""

    user: UserPublic
    csrf_token: str


class CsrfResponse(BaseModel):
    """CSRF token issued before sign-in."""

    csrf_token: str


class PasswordChangeRequest(BaseModel):
    """Password replacement. A role in the JSON does not change the account."""

    model_config = ConfigDict(extra="ignore")

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class UserCreateRequest(BaseModel):
    """Administrator creation body. The password is generated and not accepted here."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)
    role: str = Field(pattern="^(clerk|admin)$")


class AccountCreatedResponse(BaseModel):
    """New account and the one-time password. The password is not stored in the audit log."""

    user: UserPublic
    temporary_password: str


class AccountSetupRequest(BaseModel):
    """Details collected the first time a generated account signs in."""

    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=1, max_length=200)
    phone: str = Field(min_length=8, max_length=30)
    date_of_birth: str = Field(min_length=10, max_length=10)
    password: str = Field(min_length=1, max_length=128)
    confirm_password: str = Field(min_length=1, max_length=128)


class ProfileUpdateRequest(BaseModel):
    """Name, phone, and date of birth. The email and role are not accepted."""

    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=1, max_length=200)
    phone: str = Field(min_length=8, max_length=30)
    date_of_birth: str = Field(min_length=10, max_length=10)


class StaffDeleteRequest(BaseModel):
    """Pin for deleting a staff account. The pin is not returned or audited."""

    model_config = ConfigDict(extra="forbid")

    pin: str = Field(min_length=1, max_length=32)


class UserUpdateRequest(BaseModel):
    """Role or activation change. Other fields, including a password, are rejected."""

    model_config = ConfigDict(extra="forbid")

    role: str | None = Field(default=None, pattern="^(clerk|admin)$")
    is_active: bool | None = None


class PasswordResetResponse(BaseModel):
    """Reset result. temporary_password is shown once and is not audited."""

    user: UserPublic
    temporary_password: str
