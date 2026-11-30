"""Sign-in, sign-out, the current account, and password change."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response

from app.api.cookies import clear_auth_cookies, write_csrf_cookie, write_session_cookies
from app.api.deps import Csrf, CurrentSettings, Db, SignedIn
from app.core.security_tokens import new_token, source_hash
from app.schemas.auth import (
    AccountSetupRequest,
    CsrfResponse,
    LoginRequest,
    LoginResponse,
    PasswordChangeRequest,
    ProfileUpdateRequest,
    UserPublic,
)
from app.services.accounts import (
    change_password,
    login_user,
    logout_user,
    setup_account,
    update_profile,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/csrf", response_model=CsrfResponse)
def issue_csrf(response: Response, settings: CurrentSettings) -> CsrfResponse:
    """Issue a CSRF token for the sign-in request that follows.

    Args:
        response: Response that receives the CSRF cookie.
        settings: Cookie flags.

    Returns:
        The same token the browser must send back in X-CSRF-Token.
    """
    token = new_token()
    write_csrf_cookie(response, settings, token)
    return CsrfResponse(csrf_token=token)


@router.post("/login", response_model=LoginResponse)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: Db,
    settings: CurrentSettings,
    _: Csrf,
) -> LoginResponse:
    """Open a server session when the email and password are accepted.

    A role in the body is ignored. The session token is only in the cookie.

    Args:
        body: Email and password.
        request: Used for the client address hash.
        response: Receives the session and CSRF cookies.
        db: Database session.
        settings: Lockout and cookie settings.
        _: CSRF check.

    Returns:
        The public account and a new CSRF token.
    """
    host = request.client.host if request.client is not None else None
    issued = login_user(
        db,
        settings,
        email=body.email,
        password=body.password,
        source=source_hash(host),
    )
    csrf_token = new_token()
    write_session_cookies(
        response,
        settings,
        session_token=issued.session_token,
        csrf_token=csrf_token,
    )
    return LoginResponse(user=UserPublic.model_validate(issued.user), csrf_token=csrf_token)


@router.post("/logout")
def logout(
    response: Response, db: Db, settings: CurrentSettings, principal: SignedIn, _: Csrf
) -> dict[str, str]:
    """Revoke the current session and clear its cookies.

    Args:
        response: Response that clears the cookies.
        db: Database session.
        settings: Cookie flags.
        principal: Signed-in account.
        _: CSRF check.

    Returns:
        A short confirmation with no account details.
    """
    logout_user(db, principal.login_session, principal.user)
    clear_auth_cookies(response, settings)
    return {"status": "signed_out"}


@router.get("/me", response_model=UserPublic)
def me(principal: SignedIn) -> UserPublic:
    """Return the signed-in account.

    Args:
        principal: Account loaded from the session cookie.

    Returns:
        Public account fields. The password hash is not included.
    """
    return UserPublic.model_validate(principal.user)


@router.post("/password", response_model=UserPublic)
def password(
    body: PasswordChangeRequest,
    db: Db,
    principal: SignedIn,
    _: Csrf,
) -> UserPublic:
    """Replace the signed-in person's password.

    A role in the body is ignored. This route stays available when the account
    must change a temporary password.

    Args:
        body: Current password and the replacement.
        db: Database session.
        principal: Signed-in account.
        _: CSRF check.

    Returns:
        The public account after the password change.
    """
    change_password(
        db,
        principal.user,
        current_password=body.current_password,
        new_password=body.new_password,
    )
    return UserPublic.model_validate(principal.user)


@router.patch("/profile", response_model=UserPublic)
def profile(
    body: ProfileUpdateRequest,
    db: Db,
    principal: SignedIn,
    _: Csrf,
) -> UserPublic:
    """Change the signed-in person's name, phone number, and date of birth.

    A role in the body is rejected by the schema. The email is unchanged.

    Args:
        body: Replacement profile details.
        db: Database session.
        principal: Signed-in account.
        _: CSRF check.

    Returns:
        The public account after the change.
    """
    account = update_profile(
        db,
        principal.user,
        full_name=body.full_name,
        phone=body.phone,
        date_of_birth=body.date_of_birth,
    )
    return UserPublic.model_validate(account)


@router.post("/setup", response_model=UserPublic)
def setup(
    body: AccountSetupRequest,
    db: Db,
    principal: SignedIn,
    _: Csrf,
) -> UserPublic:
    """Store the name, phone, date of birth, and password for a new account.

    This route stays available while setup is required. It can succeed only once.

    Args:
        body: Details the person typed on the first sign-in.
        db: Database session.
        principal: Signed-in account.
        _: CSRF check.

    Returns:
        The public account after setup. The password is not returned.
    """
    account = setup_account(
        db,
        principal.user,
        full_name=body.full_name,
        phone=body.phone,
        date_of_birth=body.date_of_birth,
        password=body.password,
        confirm_password=body.confirm_password,
    )
    return UserPublic.model_validate(account)
