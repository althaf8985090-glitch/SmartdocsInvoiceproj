"""Password policy and Argon2id hashing.

The hasher parameters are the argon2-cffi defaults: Argon2id, 64 MiB, 3
iterations, parallelism 4. That is above the OWASP minimum of 19 MiB, 2
iterations and parallelism 1. The hash string records the parameters, so a
later login can rehash if the recommendation changes.
"""

from __future__ import annotations

import os
import secrets
from collections.abc import Mapping

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, VerifyMismatchError
from argon2.low_level import Type

# Compact, lowercase, alphanumeric forms of passwords that must not be used.
# Matching is exact on that compact form so that "change-me" is refused without
# rejecting every password that merely contains a common word.
_PLACEHOLDERS = frozenset(
    {
        "changeme",
        "changemenow",
        "changemeplease",
        "changemeplease1",
        "password",
        "password1",
        "password123",
        "admin123",
        "secret123",
        "smartdocs",
        "smartdocs123",
        "letmein123",
        "qwerty12345",
        "123456789012",
        "northwind",
        "northwind123",
    }
)

_hasher = PasswordHasher(type=Type.ID)


class PasswordPolicyError(ValueError):
    """Raised when a password must not be stored.

    The message names the setting or field that failed. ``public_message`` is
    the sentence shown on the form. Neither includes the password itself.

    Attributes:
        public_message: What the person can be told. It names each missing rule.
    """

    def __init__(self, message: str, *, public_message: str) -> None:
        """Store the internal message and the form sentence.

        Args:
            message: Detail for logs and the seed script. It names the field.
            public_message: Sentence for the account form. It names the gap.
        """
        super().__init__(message)
        self.public_message = public_message


def compact_password(password: str) -> str:
    """Return the lowercase alphanumeric characters of a password.

    Args:
        password: Candidate password.

    Returns:
        Letters and digits only, lower-cased. Used for placeholder checks.
    """
    return "".join(character for character in password.casefold() if character.isalnum())


def validate_password(password: str, *, field_name: str = "password") -> None:
    """Reject a password that misses a stated rule.

    A password needs 8 to 128 characters, one capital letter, one digit, one
    symbol, and four different letters or digits. Placeholder values are
    refused. The error names every rule the password misses.

    Args:
        password: Candidate password.
        field_name: Name used in the error so a seed variable can be identified.

    Raises:
        PasswordPolicyError: The password must not be hashed or stored.
    """
    if not password:
        raise PasswordPolicyError(
            f"{field_name} is required.",
            public_message="Enter a password.",
        )
    problems: list[str] = []
    if len(password) < 8:
        problems.append("Use at least 8 characters.")
    if len(password) > 128:
        problems.append("Use at most 128 characters.")
    if not any(character.isupper() for character in password):
        problems.append("Include a capital letter.")
    if not any(character.isdigit() for character in password):
        problems.append("Include a digit.")
    if not any(not character.isalnum() for character in password):
        problems.append("Include a symbol, such as ! or -.")
    compact = compact_password(password)
    if len(set(compact)) < 4:
        problems.append("Use at least four different letters or digits.")
    if compact in _PLACEHOLDERS:
        problems.append("Choose a password that is not a common placeholder.")
    if problems:
        public_message = " ".join(problems)
        raise PasswordPolicyError(
            f"{field_name} does not meet the password policy. {public_message}",
            public_message=public_message,
        )


def hash_password(password: str) -> str:
    """Hash a password after it passes the policy.

    Args:
        password: Plain password. It is not logged.

    Returns:
        An Argon2id hash string suitable for the users.password_hash column.
    """
    validate_password(password)
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Return whether a password matches a stored Argon2id hash.

    A malformed hash returns False. Callers that tell the user why a login
    failed must not distinguish a bad password from a bad hash.

    Args:
        password: Plain password from the login form.
        password_hash: Value stored for the account.

    Returns:
        True when the password matches.
    """
    if not password or not password_hash:
        return False
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, VerifyMismatchError):
        return False


def rehash_password(password: str) -> str:
    """Hash a password that has already been verified.

    The policy is not applied again. A password stored under an older rule can
    still be rewritten so the hash parameters stay current.

    Args:
        password: Plain password that matched the stored hash.

    Returns:
        A new Argon2id hash string.
    """
    return _hasher.hash(password)


def password_needs_rehash(password_hash: str) -> bool:
    """Return whether a stored hash should be rewritten after a successful login.

    Args:
        password_hash: Value stored for the account.

    Returns:
        True when the hash parameters are weaker than the current hasher.
    """
    try:
        return _hasher.check_needs_rehash(password_hash)
    except VerificationError:
        return False


def generate_temporary_password() -> str:
    """Return a random password that passes the policy.

    The caller shows this value once and does not write it to the audit log.

    Returns:
        A password of at least 8 characters with a capital, a digit, and a symbol.
    """
    for _ in range(10):
        candidate = f"A{secrets.token_urlsafe(10)}-7"
        try:
            validate_password(candidate)
        except PasswordPolicyError:
            continue
        return candidate
    raise PasswordPolicyError(
        "password does not meet the password policy.",
        public_message="A temporary password could not be generated.",
    )


def hasher_meets_minimum() -> bool:
    """Return whether the process hasher meets the OWASP Argon2id floor.

    Returns:
        True when memory, time, parallelism and the Argon2id variant qualify.
    """
    return (
        _hasher.memory_cost >= 19456
        and _hasher.time_cost >= 2
        and _hasher.parallelism >= 1
        and _hasher.type is Type.ID
    )


def load_seed_passwords(environment: Mapping[str, str] | None = None) -> tuple[str, str]:
    """Read and check the two passwords required by the seed script.

    Args:
        environment: Mapping to read. The process environment is used when omitted.

    Returns:
        The bootstrap admin password and the shared demo password.

    Raises:
        PasswordPolicyError: A variable is missing or fails the password policy.
    """
    source = environment if environment is not None else os.environ
    admin_password = source.get("SEED_ADMIN_PASSWORD", "")
    demo_password = source.get("SEED_DEMO_PASSWORD", "")
    validate_password(admin_password, field_name="SEED_ADMIN_PASSWORD")
    validate_password(demo_password, field_name="SEED_DEMO_PASSWORD")
    return admin_password, demo_password
