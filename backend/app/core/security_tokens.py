"""Session and CSRF tokens.

The session cookie is HttpOnly. The database stores only a SHA-256 hash of
that token. The CSRF cookie is readable by the browser so a script can copy
it into the X-CSRF-Token header. A state-changing request is accepted only
when those two values match. The CSRF value is not stored on the server.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

SESSION_COOKIE = "smartdocs_session"
CSRF_COOKIE = "smartdocs_csrf"
CSRF_HEADER = "X-CSRF-Token"


def new_token() -> str:
    """Return a random URL-safe token.

    Returns:
        A token suitable for a cookie. It is not a password.
    """
    return secrets.token_urlsafe(32)


def secret_matches(supplied: str, expected: str) -> bool:
    """Return whether two secrets match, without revealing which is longer.

    Both values are hashed before comparison. An empty expected secret never
    matches, so an unconfigured pin cannot be guessed as a blank field.

    Args:
        supplied: Value typed by the person. It must not be logged.
        expected: Value loaded from the environment. It must not be logged.

    Returns:
        True when the hashes are equal.
    """
    if not expected:
        return False
    return hmac.compare_digest(hash_token(supplied), hash_token(expected))


def hash_token(token: str) -> str:
    """Return the SHA-256 hex digest of a session token.

    Args:
        token: Raw cookie value. Callers must not log it.

    Returns:
        Hex digest stored in sessions.token_hash.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def source_hash(host: str | None) -> str:
    """Hash a client address so login attempts do not keep the raw address.

    Args:
        host: request.client.host, or None when the server has no peer address.

    Returns:
        Hex digest used as login_attempts.source_hash.
    """
    value = (host or "unknown").strip() or "unknown"
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def tokens_match(cookie_value: str | None, header_value: str | None) -> bool:
    """Return whether the CSRF cookie and header are the same non-empty token.

    Args:
        cookie_value: Value of the CSRF cookie.
        header_value: Value of X-CSRF-Token.

    Returns:
        True only when both are present and equal.
    """
    if not cookie_value or not header_value:
        return False
    return hmac.compare_digest(cookie_value, header_value)
