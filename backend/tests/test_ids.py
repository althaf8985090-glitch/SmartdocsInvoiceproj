"""UUID version 7 layout tests."""

from __future__ import annotations

import time

from app.core.ids import uuid7


def test_uuid7_sets_version_and_variant() -> None:
    value = uuid7()
    assert value.version == 7
    assert value.variant == "specified in RFC 4122"
    timestamp_ms = value.int >> 80
    assert abs(timestamp_ms - int(time.time() * 1000)) < 5_000
