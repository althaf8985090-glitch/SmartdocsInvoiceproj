"""Identifier helpers.

UUID version 7 keeps primary keys roughly time-ordered. The application generates
them in the application. MongoDB does not generate UUID version 7 keys.
"""

from __future__ import annotations

import secrets
import time
from uuid import UUID


def uuid7() -> UUID:
    """Return a UUID version 7.

    The first 48 bits are the Unix time in milliseconds. The remaining bits are
    random, with the version and variant set as required by RFC 9562. Time
    ordering is a storage convenience, not a security property.

    Returns:
        A new UUID whose version nibble is 7.
    """
    unix_ms = int(time.time() * 1000) & ((1 << 48) - 1)
    value = unix_ms << 80
    value |= 0x7 << 76
    value |= secrets.randbits(12) << 64
    value |= 0b10 << 62
    value |= secrets.randbits(62)
    return UUID(int=value)
