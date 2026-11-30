"""Audit pages of 25 and a local-day filter."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.core.database import AppDatabase, get_database
from app.core.ids import uuid7
from fastapi.testclient import TestClient

from tests.test_invoice_intake import _sign_in


def test_audit_feed_pages_and_matches_one_day(
    client: TestClient,
    mongo_database: object,
) -> None:
    moment = datetime(2026, 11, 29, 14, 18, 31, tzinfo=UTC)
    database = get_database()
    _event(database, action="invoice.uploaded", when=moment)
    _event(database, action="invoice.deleted", when=moment - timedelta(minutes=5))
    _event(database, action="auth.login_succeeded", when=moment)
    for index in range(26):
        _event(database, action="auth.logout", when=moment - timedelta(hours=1, seconds=index))
    _sign_in(client, role="admin")

    page = client.get("/api/v1/admin/audit")
    assert page.status_code == 200
    body = page.json()
    assert body["limit"] == 25
    assert body["offset"] == 0
    assert body["total"] == 30
    assert len(body["items"]) == 25
    assert body["counts"]["upload"] == 1
    assert body["counts"]["deletion"] == 1
    assert body["counts"]["operations"] == 28
    assert body["counts"]["changes"] == 0

    next_page = client.get("/api/v1/admin/audit?offset=25")
    assert next_page.status_code == 200
    assert len(next_page.json()["items"]) == 5

    exact = client.get(
        "/api/v1/admin/audit",
        params={
            "at": "2026-11-29T00:00:00+00:00",
            "until": "2026-11-30T00:00:00+00:00",
            "group": "upload",
        },
    )
    assert exact.status_code == 200
    found = exact.json()
    assert found["total"] == 1
    assert found["items"][0]["action"] == "invoice.uploaded"
    assert found["counts"]["operations"] == 27

    missed = client.get(
        "/api/v1/admin/audit",
        params={
            "at": "2026-11-28T00:00:00+00:00",
            "until": "2026-11-29T00:00:00+00:00",
            "group": "upload",
        },
    )
    assert missed.status_code == 200
    assert missed.json()["total"] == 0
    assert missed.json()["items"] == []

    rejected = client.get("/api/v1/admin/audit", params={"at": "not-a-time"})
    assert rejected.status_code == 422
    del mongo_database


def _event(database: AppDatabase, *, action: str, when: datetime) -> None:
    """Insert one stored audit row at a known time."""
    database.audit_logs.insert_one(
        {
            "_id": str(uuid7()),
            "actor_user_id": None,
            "actor_type": "system",
            "entity_type": "invoice",
            "entity_id": str(uuid7()),
            "action": action,
            "created_at": when,
        }
    )
