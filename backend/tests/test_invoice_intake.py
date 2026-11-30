"""Invoice upload, list scope, and authorised download."""

from __future__ import annotations

import io
import struct
import zlib
from pathlib import Path
from uuid import UUID, uuid4

import pypdfium2 as pdfium
import pytest
from app.core.config import get_settings
from app.core.ids import uuid7
from app.core.passwords import hash_password
from app.models.identity import User, user_document
from app.services.documents.store import DocumentStoreError, assert_private_storage
from fastapi.testclient import TestClient
from pymongo.collection import Collection

PASSWORD = "Correct-Horse-4"


def test_synced_storage_is_refused() -> None:
    with pytest.raises(DocumentStoreError):
        assert_private_storage(Path(r"C:\Users\someone\OneDrive\invoices"))


def test_bad_type_is_rejected(client: TestClient, mongo_database) -> None:
    _limits(mongo_database)
    token = _sign_in(client, role="clerk")
    response = _upload(client, token, "notes.txt", b"this is not an invoice")
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "unsupported_file_type"
    assert _stored_files() == []


def test_oversize_file_is_rejected(client: TestClient, mongo_database) -> None:
    _limits(mongo_database, max_bytes=32)
    token = _sign_in(client, role="clerk")
    response = _upload(client, token, "invoice.png", b"x" * 33)
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "file_too_large"
    assert _stored_files() == []


def test_too_many_pages_is_rejected(client: TestClient, mongo_database) -> None:
    _limits(mongo_database, max_pages=1)
    token = _sign_in(client, role="clerk")
    response = _upload(client, token, "invoice.pdf", _pdf(pages=2))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "too_many_pages"
    assert _stored_files() == []


def test_overlapping_pdf_reads_still_accept_the_file() -> None:
    """Two threads may inspect a PDF. PDFium is locked so neither call fails."""
    from concurrent.futures import ThreadPoolExecutor

    from app.services.documents.inspect import inspect_invoice_bytes

    payload = _pdf(pages=2)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: inspect_invoice_bytes(payload, max_pages=5), range(8)))
    assert {item.page_count for item in results} == {2}


def test_corrupt_pdf_is_rejected(client: TestClient, mongo_database) -> None:
    _limits(mongo_database)
    token = _sign_in(client, role="clerk")
    response = _upload(client, token, "invoice.pdf", b"%PDF-1.7\nnot a real pdf")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unreadable_document"
    assert _stored_files() == []


def test_path_like_name_stays_inside_storage(client: TestClient, mongo_database) -> None:
    _limits(mongo_database)
    token = _sign_in(client, role="clerk")
    payload = _png()
    response = _upload(
        client,
        token,
        "..\\..\\secret.pdf",
        payload,
        extra={"workflow_status": "APPROVED"},
    )
    assert response.status_code == 202
    assert response.json()["workflow_status"] == "UPLOADED"
    invoice_id = response.json()["id"]
    detail = client.get(f"/api/v1/invoices/{invoice_id}")
    assert detail.status_code == 200
    name = detail.json()["original_filename"]
    assert "/" not in name
    assert "\\" not in name
    assert ".." not in name
    stored = _stored_files()
    assert len(stored) == 1
    assert stored[0].parent == get_settings().storage_path.resolve()
    UUID(stored[0].name)
    assert stored[0].name != "secret.pdf"
    assert stored[0].read_bytes() == payload


def test_same_bytes_keep_the_same_hash(client: TestClient, mongo_database) -> None:
    _limits(mongo_database)
    token = _sign_in(client, role="admin")
    payload = _png()
    first = _upload(client, token, "one.png", payload)
    second = _upload(client, token, "two.png", payload)
    assert first.status_code == 202
    assert second.status_code == 202
    assert first.json()["sha256"] == second.json()["sha256"]
    assert first.json()["id"] != second.json()["id"]
    listed = client.get("/api/v1/invoices")
    assert listed.status_code == 200
    assert listed.json()["total"] == 2
    assert {item["sha256"] for item in listed.json()["items"]} == {first.json()["sha256"]}


def test_clerk_cannot_read_another_clerks_invoice(client: TestClient, mongo_database) -> None:
    _limits(mongo_database)
    owner_token = _sign_in(client, role="clerk")
    created = _upload(client, owner_token, "invoice.png", _png())
    assert created.status_code == 202
    invoice_id = created.json()["id"]
    with TestClient(client.app) as other:
        _sign_in(other, role="clerk")
        assert other.get("/api/v1/invoices").json()["total"] == 0
        assert other.get(f"/api/v1/invoices/{invoice_id}").status_code == 404
        download = other.get(f"/api/v1/invoices/{invoice_id}/document")
        assert download.status_code == 404
        assert download.json()["error"]["code"] == "invoice_not_found"
    with TestClient(client.app) as admin:
        _sign_in(admin, role="admin")
        assert admin.get("/api/v1/invoices").json()["total"] == 1
        document = admin.get(f"/api/v1/invoices/{invoice_id}/document")
        assert document.status_code == 200
        assert document.content == _png()
        assert "storage" not in document.text.casefold()


def test_signed_out_list_is_rejected(client: TestClient, mongo_database) -> None:
    response = client.get("/api/v1/invoices")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_required"


def test_temporary_password_cannot_upload(client: TestClient, mongo_database) -> None:
    email = _email()
    _insert_user(mongo_database, email=email, role="clerk", must_change_password=True)
    _limits(mongo_database)
    signed_in = _login(client, email)
    assert signed_in.status_code == 200
    response = _upload(client, signed_in.json()["csrf_token"], "invoice.png", _png())
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "password_change_required"
    assert _stored_files() == []


def _limits(database: object, *, max_bytes: int = 10 * 1024 * 1024, max_pages: int = 20) -> None:
    settings: Collection = database.system_settings  # type: ignore[attr-defined]
    settings.insert_many(
        [
            {"_id": "max_upload_bytes", "value": max_bytes},
            {"_id": "max_page_count", "value": max_pages},
        ]
    )
    _clear_storage()


def _sign_in(client: TestClient, *, role: str) -> str:
    email = _email()
    _insert_user_from_client(client, email, role)
    signed_in = _login(client, email)
    assert signed_in.status_code == 200
    return str(signed_in.json()["csrf_token"])


def _insert_user_from_client(client: TestClient, email: str, role: str) -> None:
    """Insert through the app database after the test client has connected."""
    from app.core.database import get_database

    _insert_user(get_database(), email=email, role=role)


def _insert_user(
    database: object,
    *,
    email: str,
    role: str,
    must_change_password: bool = False,
) -> None:
    user = User(
        id=uuid7(),
        full_name="Northwind Test",
        email=email,
        password_hash=hash_password(PASSWORD),
        role=role,
        is_active=True,
        must_change_password=must_change_password,
    )
    users: Collection = database.users  # type: ignore[attr-defined]
    users.insert_one(user_document(user))


def _login(client: TestClient, email: str):
    issued = client.get("/api/v1/auth/csrf")
    assert issued.status_code == 200
    token = issued.json()["csrf_token"]
    return client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": PASSWORD},
        headers={"X-CSRF-Token": token},
    )


def _upload(
    client: TestClient,
    token: str,
    filename: str,
    payload: bytes,
    extra: dict[str, str] | None = None,
):
    return client.post(
        "/api/v1/invoices",
        files={"file": (filename, io.BytesIO(payload), "application/octet-stream")},
        data=extra or {},
        headers={"X-CSRF-Token": token},
    )


def _email() -> str:
    return f"user-{uuid4()}@northwind.example"


def _clear_storage() -> None:
    root = get_settings().storage_path
    root.mkdir(parents=True, exist_ok=True)
    for path in root.iterdir():
        if path.is_file():
            path.unlink()


def _stored_files() -> list[Path]:
    root = get_settings().storage_path
    if not root.exists():
        return []
    return [path for path in root.iterdir() if path.is_file() and not path.name.startswith(".")]


def _png() -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    header = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00"))
        + chunk(b"IEND", b"")
    )


def _pdf(*, pages: int) -> bytes:
    document = pdfium.PdfDocument.new()
    for _ in range(pages):
        document.new_page(200, 200)
    buffer = io.BytesIO()
    document.save(buffer)
    document.close()
    return buffer.getvalue()
