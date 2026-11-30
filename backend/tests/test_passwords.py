"""Password policy tests. These do not connect to a database."""

from __future__ import annotations

import pytest
from app.core.passwords import (
    PasswordPolicyError,
    hash_password,
    hasher_meets_minimum,
    load_seed_passwords,
    verify_password,
)


def test_hasher_meets_owasp_floor() -> None:
    assert hasher_meets_minimum()


def test_valid_password_round_trips() -> None:
    hash_password("Horse-42")
    stored = hash_password("Correct-Horse-4")
    assert stored.startswith("$argon2id$")
    assert verify_password("Correct-Horse-4", stored)
    assert not verify_password("Correct-Horse-5", stored)


def test_password_errors_name_each_missing_rule() -> None:
    with pytest.raises(PasswordPolicyError, match="at least 8 characters") as short:
        hash_password("Ab1!")
    assert "Ab1!" not in short.value.public_message
    with pytest.raises(PasswordPolicyError, match="capital letter"):
        hash_password("correct-horse-4")
    with pytest.raises(PasswordPolicyError, match="symbol"):
        hash_password("CorrectHorse4")
    with pytest.raises(PasswordPolicyError, match="digit"):
        hash_password("Correct-Horse")
    with pytest.raises(PasswordPolicyError, match="placeholder"):
        hash_password("change-me-please1")
    with pytest.raises(PasswordPolicyError, match="four different"):
        hash_password("Aaaaaaa1!")


def test_seed_requires_both_passwords() -> None:
    with pytest.raises(PasswordPolicyError, match="SEED_ADMIN_PASSWORD"):
        load_seed_passwords({})
    with pytest.raises(PasswordPolicyError, match="SEED_DEMO_PASSWORD"):
        load_seed_passwords({"SEED_ADMIN_PASSWORD": "Correct-Horse-4"})


def test_seed_refuses_placeholder_demo_password() -> None:
    with pytest.raises(PasswordPolicyError, match="SEED_DEMO_PASSWORD"):
        load_seed_passwords(
            {
                "SEED_ADMIN_PASSWORD": "Correct-Horse-4",
                "SEED_DEMO_PASSWORD": "smartdocs123",
            }
        )
