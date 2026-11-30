"""Role workspace API tests.

Covers staff deletion, supplier edits, profile changes, invoice history, and
list scopes. The pin is the test environment value and is asserted absent
from the audit text.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from app.core.ids import uuid7
from app.core.passwords import hash_password
from app.models.identity import User, user_document
from app.services.audit import record_audit
from app.services.history import invoice_sentence
from fastapi.testclient import TestClient
from pymongo.collection import Collection

PASSWORD = "Correct-Horse-4"
PIN = "9980"


def test_invoice_sentence_names_the_viewer() -> None:
    """A person reading their own upload is addressed directly."""
    assert (
        invoice_sentence("invoice.uploaded", "Ada", viewer_is_actor=True)
        == "You uploaded this invoice."
    )
    assert (
        invoice_sentence("invoice.approved", "Ada", viewer_is_actor=False)
        == "Ada approved this invoice."
    )


def test_staff_pin_gates_deletion(client: TestClient, mongo_database) -> None:
    """A wrong pin does nothing, and a correct pin removes an unused account."""
    admin_email = _email()
    clerk_email = _email()
    _insert_user(mongo_database, email=admin_email, role="admin", full_name="Ada North")
    clerk_id = _insert_user(mongo_database, email=clerk_email, role="clerk", full_name="River Cole")
    admin = _login(client, admin_email, PASSWORD)
    token = admin.json()["csrf_token"]
    listed = client.get("/api/v1/admin/users")
    assert listed.status_code == 200
    assert clerk_email in {item["email"] for item in listed.json()}
    assert "password_hash" not in listed.text
    refused = client.request(
        "DELETE",
        f"/api/v1/admin/users/{clerk_id}",
        json={"pin": "0000"},
        headers={"X-CSRF-Token": token},
    )
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "staff_pin_rejected"
    assert PIN not in refused.text
    assert mongo_database.users.find_one({"_id": str(clerk_id)}) is not None
    removed = client.request(
        "DELETE",
        f"/api/v1/admin/users/{clerk_id}",
        json={"pin": PIN},
        headers={"X-CSRF-Token": token},
    )
    assert removed.status_code == 200
    assert mongo_database.users.find_one({"_id": str(clerk_id)}) is None
    audit = mongo_database.audit_logs.find_one({"action": "user.deleted"})
    assert audit is not None
    stored = " ".join(str(audit.get(key) or "") for key in ("old_value", "new_value", "reason"))
    assert PIN not in stored
    assert _login(client, clerk_email, PASSWORD).status_code == 401


def test_uploaded_history_blocks_deletion(client: TestClient, mongo_database) -> None:
    """An account that uploaded an invoice is disabled by policy, not deleted."""
    admin_email = _email()
    clerk_email = _email()
    _insert_user(mongo_database, email=admin_email, role="admin", full_name="Ada North")
    clerk_id = _insert_user(mongo_database, email=clerk_email, role="clerk", full_name="River Cole")
    _insert_invoice(mongo_database, clerk_id, workflow_status="PENDING_REVIEW")
    admin = _login(client, admin_email, PASSWORD)
    response = client.request(
        "DELETE",
        f"/api/v1/admin/users/{clerk_id}",
        json={"pin": PIN},
        headers={"X-CSRF-Token": admin.json()["csrf_token"]},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "staff_delete_rejected"
    assert mongo_database.users.find_one({"_id": str(clerk_id)}) is not None


def test_last_admin_cannot_be_deleted(client: TestClient, mongo_database) -> None:
    """Deleting the only active administrator is refused."""
    existing = [
        document["_id"]
        for document in mongo_database.users.find({"role": "admin", "is_active": True})
    ]
    if existing:
        mongo_database.users.update_many({"_id": {"$in": existing}}, {"$set": {"is_active": False}})
    email = _email()
    admin_id = _insert_user(mongo_database, email=email, role="admin", full_name="Ada North")
    admin = _login(client, email, PASSWORD)
    response = client.request(
        "DELETE",
        f"/api/v1/admin/users/{admin_id}",
        json={"pin": PIN},
        headers={"X-CSRF-Token": admin.json()["csrf_token"]},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "last_admin"


def test_profile_supplier_and_invoice_history(client: TestClient, mongo_database) -> None:
    """Profile edits, supplier edits, and invoice sentences stay in scope."""
    admin_email = _email()
    clerk_email = _email()
    other_email = _email()
    admin_id = _insert_user(mongo_database, email=admin_email, role="admin", full_name="Ada North")
    clerk_id = _insert_user(mongo_database, email=clerk_email, role="clerk", full_name="River Cole")
    _insert_user(mongo_database, email=other_email, role="clerk", full_name="Noah Pell")
    invoice_id = _insert_invoice(mongo_database, clerk_id, workflow_status="APPROVED")
    record_audit(
        mongo_database,
        actor_user_id=clerk_id,
        actor_type="user",
        entity_type="invoice",
        entity_id=invoice_id,
        action="invoice.uploaded",
        invoice_id=invoice_id,
    )
    record_audit(
        mongo_database,
        actor_user_id=admin_id,
        actor_type="user",
        entity_type="invoice",
        entity_id=invoice_id,
        action="invoice.approved",
        invoice_id=invoice_id,
    )
    admin = _login(client, admin_email, PASSWORD)
    admin_token = admin.json()["csrf_token"]
    created = client.post(
        "/api/v1/admin/suppliers",
        json={
            "registered_name": "Harbour Paper",
            "aliases": ["Harbour"],
            "po_required": True,
            "approval_threshold": "2500.00",
            "threshold_currency": "INR",
        },
        headers={"X-CSRF-Token": admin_token},
    )
    assert created.status_code == 200
    supplier_id = created.json()["id"]
    created_row = next(
        item
        for item in client.get("/api/v1/admin/suppliers").json()["items"]
        if item["id"] == supplier_id
    )
    assert created_row["po_required"] is True
    assert created_row["approval_threshold"] == "2500.00"
    assert created_row["threshold_currency"] == "INR"
    edited = client.patch(
        f"/api/v1/admin/suppliers/{supplier_id}",
        json={
            "registered_name": "Harbour Paper Ltd",
            "aliases": ["Harbour Paper"],
            "po_required": False,
            "is_active": True,
            "address": "1 Quay Lane",
            "approval_threshold": "2500.00",
            "threshold_currency": "INR",
        },
        headers={"X-CSRF-Token": admin_token},
    )
    assert edited.status_code == 200
    suppliers = client.get("/api/v1/admin/suppliers").json()["items"]
    match = next(item for item in suppliers if item["id"] == supplier_id)
    assert match["registered_name"] == "Harbour Paper Ltd"
    assert match["aliases"] == ["Harbour Paper"]
    assert match["po_required"] is False
    profile = client.patch(
        "/api/v1/auth/profile",
        json={"full_name": "Ada Northwind", "phone": "07700900111", "date_of_birth": "1984-02-02"},
        headers={"X-CSRF-Token": admin_token},
    )
    assert profile.status_code == 200
    assert profile.json()["full_name"] == "Ada Northwind"
    assert client.get("/api/v1/auth/me").json()["phone"] == "07700900111"
    with TestClient(client.app) as clerk_client:
        clerk = _login(clerk_client, clerk_email, PASSWORD)
        assert clerk.status_code == 200
        history = clerk_client.get(f"/api/v1/invoices/{invoice_id}/history")
        assert history.status_code == 200
        summaries = [item["summary"] for item in history.json()["items"]]
        assert "You uploaded this invoice." in summaries
        assert "Ada Northwind approved this invoice." in summaries
        denied = clerk_client.get("/api/v1/admin/audit")
        assert denied.status_code == 403
    with TestClient(client.app) as other_client:
        other = _login(other_client, other_email, PASSWORD)
        assert other.status_code == 200
        hidden = other_client.get(f"/api/v1/invoices/{invoice_id}/history")
        assert hidden.status_code == 404
    approved = client.get("/api/v1/invoices?scope=approved&limit=100")
    assert approved.status_code == 200
    assert str(invoice_id) in {item["id"] for item in approved.json()["items"]}
    waiting = client.get("/api/v1/invoices?scope=pending_approval&limit=100")
    assert str(invoice_id) not in {item["id"] for item in waiting.json()["items"]}


def test_customers_follow_suppliers_and_clerks_can_request_one(
    client: TestClient, mongo_database
) -> None:
    """An administrator registers a customer. A clerk can ask for a supplier."""
    admin_email = _email()
    clerk_email = _email()
    _insert_user(mongo_database, email=admin_email, role="admin", full_name="Ada")
    _insert_user(mongo_database, email=clerk_email, role="clerk", full_name="River Cole")
    admin = _login(client, admin_email, PASSWORD)
    token = admin.json()["csrf_token"]
    created = client.post(
        "/api/v1/admin/customers",
        json={
            "registered_name": "Northwind Borough Council",
            "billing_address": "1 Council House",
            "shipping_address": "2 Depot Lane",
            "state": "Karnataka",
            "tax_registration_number": "29AABCU9603R1ZM",
        },
        headers={"X-CSRF-Token": token},
    )
    assert created.status_code == 200
    customers = client.get("/api/v1/admin/customers").json()["items"]
    assert customers[0]["billing_address"] == "1 Council House"
    assert customers[0]["state"] == "Karnataka"
    with TestClient(client.app) as clerk_client:
        clerk = _login(clerk_client, clerk_email, PASSWORD)
        clerk_token = clerk.json()["csrf_token"]
        denied = clerk_client.post(
            "/api/v1/admin/customers",
            json={"registered_name": "Someone else"},
            headers={"X-CSRF-Token": clerk_token},
        )
        assert denied.status_code == 403
        visible = clerk_client.get("/api/v1/parties/customers")
        assert visible.status_code == 200
        assert visible.json()["items"][0]["registered_name"] == "Northwind Borough Council"
        requested = clerk_client.post(
            "/api/v1/parties/supplier-requests",
            json={"registered_name": "New Paper Co", "note": "Not in the master"},
            headers={"X-CSRF-Token": clerk_token},
        )
        assert requested.status_code == 200
    requests = client.get("/api/v1/admin/supplier-requests").json()["items"]
    assert requests[0]["registered_name"] == "New Paper Co"


def test_accepting_a_supplier_request_creates_the_supplier(
    client: TestClient, mongo_database
) -> None:
    """Accept stores the supplier and closes the request. A clerk cannot accept it."""
    admin_email = _email()
    clerk_email = _email()
    _insert_user(mongo_database, email=admin_email, role="admin", full_name="Ada")
    _insert_user(mongo_database, email=clerk_email, role="clerk", full_name="River")
    admin = _login(client, admin_email, PASSWORD)
    token = admin.json()["csrf_token"]
    with TestClient(client.app) as clerk_client:
        clerk = _login(clerk_client, clerk_email, PASSWORD)
        clerk_token = clerk.json()["csrf_token"]
        requested = clerk_client.post(
            "/api/v1/parties/supplier-requests",
            json={
                "registered_name": "New computers",
                "tax_registration_number": "36AAYFN5418K1ZJ",
            },
            headers={"X-CSRF-Token": clerk_token},
        )
        assert requested.status_code == 200
        request_id = requested.json()["id"]
        denied = clerk_client.post(
            f"/api/v1/admin/supplier-requests/{request_id}/accept",
            json={
                "registered_name": "New computers",
                "tax_registration_number": "36AAYFN5418K1ZJ",
                "approval_threshold": "50000.00",
                "threshold_currency": "INR",
            },
            headers={"X-CSRF-Token": clerk_token},
        )
        assert denied.status_code == 403
    accepted = client.post(
        f"/api/v1/admin/supplier-requests/{request_id}/accept",
        json={
            "registered_name": "New computers",
            "tax_registration_number": "36AAYFN5418K1ZJ",
            "address": "Hyderabad",
            "state": "Telangana",
            "approval_threshold": "50000.00",
            "threshold_currency": "INR",
        },
        headers={"X-CSRF-Token": token},
    )
    assert accepted.status_code == 200
    open_requests = client.get("/api/v1/admin/supplier-requests").json()["items"]
    assert open_requests == []
    suppliers = client.get("/api/v1/admin/suppliers").json()["items"]
    added = next(item for item in suppliers if item["registered_name"] == "New computers")
    assert added["tax_registration_number"] == "36AAYFN5418K1ZJ"
    assert added["approval_threshold"] == "50000.00"
    again = client.post(
        f"/api/v1/admin/supplier-requests/{request_id}/accept",
        json={
            "registered_name": "New computers",
            "approval_threshold": "1.00",
            "threshold_currency": "INR",
        },
        headers={"X-CSRF-Token": token},
    )
    assert again.status_code == 404


def _email() -> str:
    return f"user-{uuid4()}@northwind.example"


def _insert_user(database: object, *, email: str, role: str, full_name: str) -> object:
    user = User(
        id=uuid7(),
        full_name=full_name,
        email=email,
        password_hash=hash_password(PASSWORD),
        role=role,
        is_active=True,
        must_change_password=False,
        phone="07700900000",
        date_of_birth="1990-01-01",
    )
    users: Collection = database.users  # type: ignore[attr-defined]
    users.insert_one(user_document(user))
    return user.id


def _insert_invoice(database: object, uploader_id: object, *, workflow_status: str) -> object:
    invoice_id = uuid7()
    invoices: Collection = database.invoices  # type: ignore[attr-defined]
    documents: Collection = database.invoice_documents  # type: ignore[attr-defined]
    invoices.insert_one(
        {
            "_id": str(invoice_id),
            "uploaded_by": str(uploader_id),
            "workflow_status": workflow_status,
            "validation_status": "SAFE_TO_APPROVE",
            "version": 1,
            "created_at": datetime.now(UTC),
            "supplier_name_reviewed": "Harbour Paper",
            "invoice_number_raw": "INV-1",
            "currency": "GBP",
        }
    )
    documents.insert_one(
        {
            "_id": str(uuid7()),
            "invoice_id": str(invoice_id),
            "original_filename": "harbour.pdf",
            "mime_type": "application/pdf",
            "size_bytes": 12,
            "sha256": "abc",
            "page_count": 1,
            "storage_key": "not-a-real-file",
        }
    )
    return invoice_id


def _login(client: TestClient, email: str, password: str):
    issued = client.get("/api/v1/auth/csrf")
    assert issued.status_code == 200
    return client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
        headers={"X-CSRF-Token": issued.json()["csrf_token"]},
    )
