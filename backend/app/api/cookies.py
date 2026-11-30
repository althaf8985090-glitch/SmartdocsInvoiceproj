"""Session and CSRF cookies.

The session cookie is HttpOnly. The CSRF cookie is not. Both are SameSite=Lax.
Secure is set only when APP_ENV is production.
"""

from __future__ import annotations

from fastapi import Response

from app.core.config import Settings
from app.core.security_tokens import CSRF_COOKIE, SESSION_COOKIE


def write_csrf_cookie(response: Response, settings: Settings, token: str) -> None:
    """Set the CSRF cookie.

    Args:
        response: Response that will be sent to the browser.
        settings: Used for the Secure flag and the lifetime.
        token: Raw CSRF value. The same value is returned in JSON.
    """
    response.set_cookie(
        CSRF_COOKIE,
        token,
        max_age=_max_age(settings),
        httponly=False,
        secure=_secure(settings),
        samesite="lax",
        path="/",
    )


def write_session_cookies(
    response: Response,
    settings: Settings,
    *,
    session_token: str,
    csrf_token: str,
) -> None:
    """Set the session cookie and a fresh CSRF cookie.

    Args:
        response: Response that will be sent to the browser.
        settings: Used for the Secure flag and the lifetime.
        session_token: Raw session token. It is not included in the JSON body.
        csrf_token: Raw CSRF token.
    """
    lifetime = _max_age(settings)
    secure = _secure(settings)
    response.set_cookie(
        SESSION_COOKIE,
        session_token,
        max_age=lifetime,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf_token,
        max_age=lifetime,
        httponly=False,
        secure=secure,
        samesite="lax",
        path="/",
    )


def clear_auth_cookies(response: Response, settings: Settings) -> None:
    """Remove the session and CSRF cookies.

    Args:
        response: Response that will be sent to the browser.
        settings: Used so the Secure flag matches the cookie that was set.
    """
    secure = _secure(settings)
    response.delete_cookie(SESSION_COOKIE, path="/", secure=secure, samesite="lax")
    response.delete_cookie(CSRF_COOKIE, path="/", secure=secure, samesite="lax")


def _secure(settings: Settings) -> bool:
    """Return whether cookies should be marked Secure."""
    return settings.app_env == "production"


def _max_age(settings: Settings) -> int:
    """Return the cookie lifetime in seconds, matching the absolute session."""
    return settings.session_absolute_hours * 3600
