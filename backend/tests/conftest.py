"""Pytest setup.

Environment variables are set before the application is imported so settings
can load without a developer .env file. MongoDB is optional for unit tests
and required for the schema and account tests.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

os.environ["APP_ENV"] = "test"
os.environ["AI_PROVIDER"] = "mock"
os.environ["AI_EXTERNAL_PROCESSING_AUTHORIZED"] = "false"
os.environ.setdefault("STAFF_DELETE_PIN", "9980")
os.environ.setdefault("MONGODB_URI", "mongodb://localhost:27017")
os.environ.setdefault("MONGODB_DATABASE", "smartdocs_test")
os.environ.setdefault("CORS_ORIGINS", "http://localhost:5173")
os.environ.setdefault(
    "STORAGE_PATH",
    str(Path(os.environ.get("TEMP", "/tmp")) / "smartdocs-test-documents"),
)

import pytest  # noqa: E402
from app.core.config import get_settings  # noqa: E402


@pytest.fixture
def client() -> Iterator[object]:
    """Return a client for the FastAPI app."""
    from app.core.database import reset_client
    from app.main import app
    from fastapi.testclient import TestClient

    get_settings.cache_clear()
    reset_client()
    with TestClient(app) as test_client:
        yield test_client
    reset_client()


@pytest.fixture
def mongo_database():
    """Return the test database, or skip when MongoDB is not running."""
    from app.core.database import get_client, get_database, reset_client
    from pymongo.errors import PyMongoError

    get_settings.cache_clear()
    reset_client()
    if get_settings().mongodb_database != "smartdocs_test":
        pytest.skip("Refusing to touch a database that is not smartdocs_test.")
    try:
        get_client().admin.command("ping")
    except PyMongoError:
        pytest.skip("MongoDB is not reachable.")
    get_client().drop_database("smartdocs_test")
    reset_client()
    database = get_database()
    yield database
    reset_client()
