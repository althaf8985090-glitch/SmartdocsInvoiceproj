"""API shell tests that do not require a live database."""

from __future__ import annotations


def test_health_is_ok(client) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "smartdocs-api"}
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Request-ID"]


def test_ready_hides_database_errors(client) -> None:
    response = client.get("/api/v1/ready")
    assert response.status_code in {200, 503}
    body = response.json()
    assert body["database"] in {"ok", "unavailable"}
    if response.status_code == 503:
        assert body["status"] == "unavailable"
    lowered = response.text.casefold()
    assert set(body) == {"status", "database"}
    assert "traceback" not in lowered
    assert "password" not in lowered
    assert "mongodb://" not in lowered


def test_unknown_route_is_not_an_internal_error(client) -> None:
    response = client.get("/api/v1/missing")
    assert response.status_code == 404
    assert "traceback" not in response.text.casefold()
