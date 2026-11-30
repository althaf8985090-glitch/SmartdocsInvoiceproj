"""Account API tests against MongoDB.

Each test is skipped when MongoDB is not reachable.
"""

from __future__ import annotations

from uuid import uuid4

from app.core.ids import uuid7
from app.core.passwords import hash_password
from app.models.audit import audit_from_document
from app.models.identity import User, user_document
from fastapi.testclient import TestClient
from pymongo.collection import Collection

PASSWORD = "Correct-Horse-4"
REPLACEMENT = "Correct-Horse-5"


def test_lockout_stops_recording_after_five_failures(client: TestClient, mongo_database) -> None:
    email = _email()
    _insert_user(mongo_database, email=email, role="clerk")
    for _ in range(5):
        response = _login(client, email, "wrong-password-1")
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "login_rejected"
    assert _failure_count(mongo_database, email) == 5
    sixth = _login(client, email, "wrong-password-1")
    assert sixth.status_code == 401
    assert _failure_count(mongo_database, email) == 5
    correct = _login(client, email, PASSWORD)
    assert correct.status_code == 401
    assert "password_hash" not in correct.text


def test_deactivated_session_is_rejected(client: TestClient, mongo_database) -> None:
    admin_email = _email()
    clerk_email = _email()
    _insert_user(mongo_database, email=admin_email, role="admin")
    clerk_id = _insert_user(mongo_database, email=clerk_email, role="clerk")
    admin = _login(client, admin_email, PASSWORD)
    assert admin.status_code == 200
    with TestClient(client.app) as clerk_client:
        clerk = _login(clerk_client, clerk_email, PASSWORD)
        assert clerk.status_code == 200
        response = client.patch(
            f"/api/v1/admin/users/{clerk_id}",
            json={"is_active": False},
            headers={"X-CSRF-Token": admin.json()["csrf_token"]},
        )
        assert response.status_code == 200
        assert clerk_client.get("/api/v1/auth/me").status_code == 401


def test_clerk_is_denied_on_an_admin_route(client: TestClient, mongo_database) -> None:
    email = _email()
    _insert_user(mongo_database, email=email, role="clerk")
    signed_in = _login(client, email, PASSWORD)
    assert signed_in.status_code == 200
    response = client.post(
        "/api/v1/admin/users",
        json={"email": _email(), "role": "admin"},
        headers={"X-CSRF-Token": signed_in.json()["csrf_token"]},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"


def test_client_role_field_does_not_change_the_account(client: TestClient, mongo_database) -> None:
    email = _email()
    _insert_user(mongo_database, email=email, role="clerk")
    signed_in = _login(client, email, PASSWORD, role="admin")
    assert signed_in.status_code == 200
    assert signed_in.json()["user"]["role"] == "clerk"
    changed = client.post(
        "/api/v1/auth/password",
        json={
            "current_password": PASSWORD,
            "new_password": REPLACEMENT,
            "role": "admin",
        },
        headers={"X-CSRF-Token": signed_in.json()["csrf_token"]},
    )
    assert changed.status_code == 200
    assert changed.json()["role"] == "clerk"
    assert client.get("/api/v1/auth/me").json()["role"] == "clerk"


def test_last_active_admin_cannot_be_deactivated(client: TestClient, mongo_database) -> None:
    existing = [
        document["_id"]
        for document in mongo_database.users.find({"role": "admin", "is_active": True})
    ]
    if existing:
        mongo_database.users.update_many(
            {"_id": {"$in": existing}},
            {"$set": {"is_active": False}},
        )
    email = _email()
    admin_id = _insert_user(mongo_database, email=email, role="admin")
    try:
        signed_in = _login(client, email, PASSWORD)
        assert signed_in.status_code == 200
        response = client.patch(
            f"/api/v1/admin/users/{admin_id}",
            json={"is_active": False},
            headers={"X-CSRF-Token": signed_in.json()["csrf_token"]},
        )
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "last_admin"
    finally:
        if existing:
            mongo_database.users.update_many(
                {"_id": {"$in": existing}},
                {"$set": {"is_active": True}},
            )


def test_password_reset_is_shown_once_and_omitted_from_audit(
    client: TestClient, mongo_database
) -> None:
    admin_email = _email()
    clerk_email = _email()
    _insert_user(mongo_database, email=admin_email, role="admin")
    clerk_id = _insert_user(mongo_database, email=clerk_email, role="clerk")
    with TestClient(client.app) as clerk_client:
        clerk = _login(clerk_client, clerk_email, PASSWORD)
        assert clerk.status_code == 200
        admin = _login(client, admin_email, PASSWORD)
        assert admin.status_code == 200
        reset = client.post(
            f"/api/v1/admin/users/{clerk_id}/password-reset",
            headers={"X-CSRF-Token": admin.json()["csrf_token"]},
        )
        assert reset.status_code == 200
        temporary = reset.json()["temporary_password"]
        assert reset.json()["user"]["must_change_password"] is True
        assert clerk_client.get("/api/v1/auth/me").status_code == 401
    document = mongo_database.audit_logs.find_one(
        {"entity_id": str(clerk_id), "action": "user.password_reset"}
    )
    assert document is not None
    row = audit_from_document(document)
    stored = " ".join(value or "" for value in (row.old_value, row.new_value, row.reason))
    assert temporary not in stored


def test_generated_account_is_set_up_once(client: TestClient, mongo_database) -> None:
    admin_email = _email()
    clerk_email = _email()
    _insert_user(mongo_database, email=admin_email, role="admin")
    admin = _login(client, admin_email, PASSWORD)
    assert admin.status_code == 200
    rejected = client.post(
        "/api/v1/admin/users",
        json={"email": clerk_email, "role": "clerk", "password": PASSWORD},
        headers={"X-CSRF-Token": admin.json()["csrf_token"]},
    )
    assert rejected.status_code == 422
    created = client.post(
        "/api/v1/admin/users",
        json={"email": clerk_email, "role": "clerk"},
        headers={"X-CSRF-Token": admin.json()["csrf_token"]},
    )
    assert created.status_code == 200
    temporary = created.json()["temporary_password"]
    user_id = created.json()["user"]["id"]
    assert created.json()["user"]["account_setup_required"] is True
    assert created.json()["user"]["full_name"] == ""
    created_audit = mongo_database.audit_logs.find_one(
        {"entity_id": user_id, "action": "user.created"}
    )
    assert created_audit is not None
    created_row = audit_from_document(created_audit)
    created_text = " ".join(
        value or "" for value in (created_row.old_value, created_row.new_value, created_row.reason)
    )
    assert temporary not in created_text

    with TestClient(client.app) as clerk_client:
        signed_in = _login(clerk_client, clerk_email, temporary)
        assert signed_in.status_code == 200
        token = signed_in.json()["csrf_token"]
        blocked = clerk_client.get("/api/v1/invoices")
        assert blocked.status_code == 403
        assert blocked.json()["error"]["code"] == "account_setup_required"
        mismatch = clerk_client.post(
            "/api/v1/auth/setup",
            json={
                "full_name": "River Cole",
                "phone": "07700900123",
                "date_of_birth": "1990-04-12",
                "password": REPLACEMENT,
                "confirm_password": PASSWORD,
            },
            headers={"X-CSRF-Token": token},
        )
        assert mismatch.status_code == 422
        assert mismatch.json()["error"]["code"] == "password_mismatch"
        future = clerk_client.post(
            "/api/v1/auth/setup",
            json={
                "full_name": "River Cole",
                "phone": "07700900123",
                "date_of_birth": "2099-01-01",
                "password": REPLACEMENT,
                "confirm_password": REPLACEMENT,
            },
            headers={"X-CSRF-Token": token},
        )
        assert future.status_code == 422
        assert future.json()["error"]["code"] == "profile_rejected"
        setup = clerk_client.post(
            "/api/v1/auth/setup",
            json={
                "full_name": "River Cole",
                "phone": "+44 7700 900123",
                "date_of_birth": "1990-04-12",
                "password": REPLACEMENT,
                "confirm_password": REPLACEMENT,
            },
            headers={"X-CSRF-Token": token},
        )
        assert setup.status_code == 200
        assert setup.json()["account_setup_required"] is False
        assert setup.json()["full_name"] == "River Cole"
        assert setup.json()["must_change_password"] is False
        again = clerk_client.post(
            "/api/v1/auth/setup",
            json={
                "full_name": "River Cole",
                "phone": "+44 7700 900123",
                "date_of_birth": "1990-04-12",
                "password": REPLACEMENT,
                "confirm_password": REPLACEMENT,
            },
            headers={"X-CSRF-Token": token},
        )
        assert again.status_code == 409
        assert again.json()["error"]["code"] == "account_already_set_up"
        assert clerk_client.get("/api/v1/invoices").status_code == 200
        assert REPLACEMENT not in clerk_client.get("/api/v1/auth/me").text
    setup_audit = mongo_database.audit_logs.find_one(
        {"entity_id": user_id, "action": "user.account_setup"}
    )
    assert setup_audit is not None
    setup_row = audit_from_document(setup_audit)
    setup_text = " ".join(
        value or "" for value in (setup_row.old_value, setup_row.new_value, setup_row.reason)
    )
    assert temporary not in setup_text
    assert REPLACEMENT not in setup_text


def _email() -> str:
    return f"user-{uuid4()}@northwind.example"


def _insert_user(database: object, *, email: str, role: str) -> object:
    user = User(
        id=uuid7(),
        full_name="Northwind Test",
        email=email,
        password_hash=hash_password(PASSWORD),
        role=role,
        is_active=True,
        must_change_password=False,
    )
    users: Collection = database.users  # type: ignore[attr-defined]
    users.insert_one(user_document(user))
    return user.id


def _login(client: TestClient, email: str, password: str, **extra: str):
    issued = client.get("/api/v1/auth/csrf")
    assert issued.status_code == 200
    token = issued.json()["csrf_token"]
    return client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password, **extra},
        headers={"X-CSRF-Token": token},
    )


def _failure_count(database: object, email: str) -> int:
    attempts: Collection = database.login_attempts  # type: ignore[attr-defined]
    return int(attempts.count_documents({"email": email, "succeeded": False}))
