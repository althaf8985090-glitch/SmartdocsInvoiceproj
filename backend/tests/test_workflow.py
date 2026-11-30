"""Workflow, privacy, approval, and report edge cases."""

from __future__ import annotations

from decimal import Decimal

from app.core.money import money_to_bson
from app.services.extraction.jobs import process_next_job
from app.services.extraction.providers import MockExtractionProvider
from app.services.invoices.workflow import currency_groups
from fastapi.testclient import TestClient

from tests.test_invoice_intake import _limits, _png, _sign_in, _upload


def test_line_summary_sums_each_column() -> None:
    from app.services.invoices.fields import _line_summary

    lines = [
        {
            "cells": {
                "quantity": {"value": "2"},
                "rate": {"value": "10.00"},
                "discount": {"value": "1.00"},
                "gst": {"value": "3.60"},
                "total": {"value": "22.60"},
            }
        },
        {
            "cells": {
                "quantity": {"value": "1"},
                "rate": {"value": "5.50"},
                "discount": {"value": "0.00"},
                "gst": {"value": "0.99"},
                "total": {"value": "6.49"},
            }
        },
    ]
    summary = _line_summary(lines, "30.00")
    assert summary["quantity"] == "3"
    assert summary["rate"] == "15.50"
    assert summary["discount"] == "1.00"
    assert summary["gst"] == "4.59"
    assert summary["line_total"] == "29.09"
    lines[1]["cells"]["rate"]["value"] = ""
    assert _line_summary(lines, "30.00")["rate"] is None


def test_field_badge_follows_the_stored_checks() -> None:
    from app.services.invoices.fields import field_badge, field_reasons

    assert field_badge("INV-1", "medium", False) == "verified"
    assert field_badge("INV-1", "low", False) == "needs_verification"
    assert field_badge("", "high", False) == "needs_verification"
    assert field_badge("INV-1", None, True) == "needs_verification"
    assert field_badge("Harbour", None, False) == "verified"
    assert field_badge(None, "unknown", False, True) == "verified"
    assert field_reasons(None, None, [], flagged=False) == ["Not extracted."]


def test_review_fields_badge_the_extracted_invoice(client: TestClient, mongo_database) -> None:
    _limits(mongo_database)
    _supplier(mongo_database)
    clerk = _sign_in(client, role="clerk")
    created = _upload(client, clerk, "invoice.png", _png())
    invoice_id = created.json()["id"]
    assert process_next_job(mongo_database, _settings(), MockExtractionProvider()) is True
    fields = client.get(f"/api/v1/invoices/{invoice_id}/fields")
    assert fields.status_code == 200
    body = fields.json()
    assert body["ready"] is True
    assert body["editable"] is True
    names = {item["name"] for item in body["items"]}
    badges = {item["name"]: item["badge"] for item in body["items"]}
    assert "due_date" in names
    subtotal = next(item for item in body["items"] if item["name"] == "subtotal")
    assert subtotal["label"] == "Subtotal (without GST)"
    assert "line_hsn" not in names
    assert body["lines"][0]["cells"]["description"]["value"] == "Paper"
    assert body["line_summary"]["count"] == 1
    assert body["supplier_approval"] == {"amount": "5000.00", "currency": "GBP"}
    assert "supplier_tax_number_reviewed" in names
    assert "tax_treatment" not in names
    assert badges["invoice_number_raw"] == "verified"
    assert badges["currency"] == "verified"
    assert badges["po_reference_raw"] == "verified"
    reasons = {item["name"]: item["reasons"] for item in body["items"]}
    assert reasons["invoice_number_raw"] == []
    with TestClient(client.app) as other_client:
        _sign_in(other_client, role="clerk")
        hidden = other_client.get(f"/api/v1/invoices/{invoice_id}/fields")
        assert hidden.status_code == 404


def test_absent_amounts_are_stored_as_zero(client: TestClient, mongo_database) -> None:
    _limits(mongo_database)
    _supplier(mongo_database)
    clerk = _sign_in(client, role="clerk")
    created = _upload(client, clerk, "invoice.png", _png())
    invoice_id = created.json()["id"]
    assert process_next_job(mongo_database, _settings(), MockExtractionProvider()) is True
    mongo_database.invoices.update_one(
        {"_id": invoice_id},
        {
            "$set": {
                "discount_amount": None,
                "additional_charges": None,
                "tax_total": None,
                "cgst_amount": None,
                "sgst_amount": None,
                "igst_amount": None,
                "field_confidence.tax_total": "unknown",
            }
        },
    )
    mongo_database.extraction_results.update_one(
        {"invoice_id": invoice_id, "is_current": True},
        {
            "$set": {
                "extraction_json.discount_amount": None,
                "extraction_json.additional_charges": None,
                "extraction_json.tax_total": None,
            }
        },
    )
    fields = client.get(f"/api/v1/invoices/{invoice_id}/fields")
    assert fields.status_code == 200
    values = {item["name"]: item["value"] for item in fields.json()["items"]}
    badges = {item["name"]: item["badge"] for item in fields.json()["items"]}
    assert values["discount_amount"] == "0.00"
    assert values["additional_charges"] == "0.00"
    assert values["tax_total"] is None
    assert values["cgst_amount"] == "0.00"
    assert values["sgst_amount"] == "0.00"
    assert values["igst_amount"] == "0.00"
    reasons = {item["name"]: item["reasons"] for item in fields.json()["items"]}
    assert "Tax was not scored confidently." in reasons["tax_total"]
    assert "Tax was not scored confidently." not in reasons["invoice_number_raw"]
    assert badges["discount_amount"] == "verified"
    assert badges["additional_charges"] == "verified"
    assert badges["tax_total"] == "needs_verification"
    findings = client.get(f"/api/v1/invoices/{invoice_id}/findings").json()["items"]
    codes = {item["rule_code"] for item in findings}
    assert "missing_field" in codes
    assert "low_confidence" in codes
    stored = mongo_database.extraction_results.find_one(
        {"invoice_id": invoice_id, "is_current": True}
    )
    assert stored["extraction_json"]["tax_total"] is None


def test_an_edit_records_the_initial_value_and_the_new_one(
    client: TestClient, mongo_database
) -> None:
    """Each saved field keeps what it was and what it became."""
    _limits(mongo_database)
    _supplier(mongo_database)
    clerk = _sign_in(client, role="clerk")
    created = _upload(client, clerk, "invoice.png", _png())
    invoice_id = created.json()["id"]
    assert process_next_job(mongo_database, _settings(), MockExtractionProvider()) is True
    corrected = client.post(
        f"/api/v1/invoices/{invoice_id}/corrections",
        json={
            "version": 1,
            "reason": "The printed item is Folders.",
            "fields": {"invoice_number_raw": "INV-1002", "line_description": "Folders"},
        },
        headers={"X-CSRF-Token": clerk},
    )
    assert corrected.status_code == 200
    history = client.get(f"/api/v1/invoices/{invoice_id}/history")
    assert history.status_code == 200
    corrected_items = [
        item for item in history.json()["items"] if item["action"] == "invoice.corrected"
    ]
    assert len(corrected_items) == 1
    changes = {
        item["field_name"]: (item["old_value"], item["new_value"])
        for item in corrected_items[0]["changes"]
    }
    assert list(changes) == ["invoice_number_raw", "line_1_description"]
    assert changes["invoice_number_raw"] == ("INV-1001", "INV-1002")
    assert changes["line_1_description"] == ("Paper", "Folders")


def test_one_save_lists_only_the_fields_that_changed(client: TestClient, mongo_database) -> None:
    """An unchanged amount is left out, and the changes stay in one entry."""
    _limits(mongo_database)
    _supplier(mongo_database)
    clerk = _sign_in(client, role="clerk")
    created = _upload(client, clerk, "invoice.png", _png())
    invoice_id = created.json()["id"]
    assert process_next_job(mongo_database, _settings(), MockExtractionProvider()) is True
    corrected = client.post(
        f"/api/v1/invoices/{invoice_id}/corrections",
        json={
            "version": 1,
            "reason": "The buyer and the number were wrong.",
            "fields": {
                "invoice_number_raw": "INV-1002",
                "grand_total": "120.00",
                "customer_name": "Northwind",
            },
        },
        headers={"X-CSRF-Token": clerk},
    )
    assert corrected.status_code == 200
    history = client.get(f"/api/v1/invoices/{invoice_id}/history")
    saved = [item for item in history.json()["items"] if item["action"] == "invoice.corrected"]
    assert len(saved) == 1
    names = [change["field_name"] for change in saved[0]["changes"]]
    assert names == ["invoice_number_raw", "customer_name"]


def test_a_changed_confirmed_date_must_be_confirmed_again(
    client: TestClient, mongo_database
) -> None:
    """A new invoice date drops the earlier confirmation."""
    _limits(mongo_database)
    _supplier(mongo_database)
    clerk = _sign_in(client, role="clerk")
    created = _upload(client, clerk, "invoice.png", _png())
    invoice_id = created.json()["id"]
    assert process_next_job(mongo_database, _settings(), MockExtractionProvider()) is True
    confirmed = client.post(
        f"/api/v1/invoices/{invoice_id}/corrections",
        json={
            "version": 1,
            "reason": "The printed date is 4 November 2026.",
            "fields": {"invoice_date_raw": "04-11-2026", "invoice_date_confirmed": "true"},
        },
        headers={"X-CSRF-Token": clerk},
    )
    assert confirmed.status_code == 200
    stored = mongo_database.invoices.find_one({"_id": invoice_id})
    assert stored["invoice_date_confirmed"] is True
    changed = client.post(
        f"/api/v1/invoices/{invoice_id}/corrections",
        json={
            "version": 2,
            "reason": "The printed date is 6 November 2026.",
            "fields": {"invoice_date_raw": "06-11-2026"},
        },
        headers={"X-CSRF-Token": clerk},
    )
    assert changed.status_code == 200
    stored = mongo_database.invoices.find_one({"_id": invoice_id})
    assert stored["invoice_date_confirmed"] is False
    again = client.post(
        f"/api/v1/invoices/{invoice_id}/corrections",
        json={
            "version": 3,
            "reason": "The day and month are confirmed.",
            "fields": {"invoice_date_raw": "06-11-2026", "invoice_date_confirmed": "true"},
        },
        headers={"X-CSRF-Token": clerk},
    )
    assert again.status_code == 200
    history = client.get(f"/api/v1/invoices/{invoice_id}/history")
    pairs = [
        (change["field_name"], change["old_value"], change["new_value"])
        for item in history.json()["items"]
        if item["action"] == "invoice.corrected"
        for change in item["changes"]
    ]
    assert ("invoice_date_raw", "2026-11-01", "04-11-2026") in pairs
    assert ("invoice_date_confirmed", "not confirmed", "confirmed") in pairs
    assert ("invoice_date_raw", "04-11-2026", "06-11-2026") in pairs
    assert ("invoice_date_confirmed", "confirmed", "not confirmed") in pairs
    assert pairs.count(("invoice_date_confirmed", "not confirmed", "confirmed")) == 2


def test_currency_totals_are_not_added_across_currencies() -> None:
    totals = currency_groups(
        [("GBP", Decimal("0.10")), ("GBP", Decimal("0.20")), ("USD", Decimal("1"))]
    )
    assert totals == {"GBP": "0.30", "USD": "1"}


def test_review_submit_and_separation_of_duties(client: TestClient, mongo_database) -> None:
    _limits(mongo_database)
    _supplier(mongo_database)
    clerk = _sign_in(client, role="clerk")
    created = _upload(client, clerk, "invoice.png", _png())
    invoice_id = created.json()["id"]
    assert process_next_job(mongo_database, _settings(), MockExtractionProvider()) is True
    findings = client.get(f"/api/v1/invoices/{invoice_id}/findings").json()["items"]
    codes = {item["rule_code"] for item in findings}
    assert "unknown_supplier" not in codes
    assert "ambiguous_tax_treatment" not in codes
    corrected = client.post(
        f"/api/v1/invoices/{invoice_id}/corrections",
        json={
            "version": 1,
            "reason": "The document adds tax to the subtotal.",
            "fields": {"tax_treatment": "exclusive"},
        },
        headers={"X-CSRF-Token": clerk},
    )
    assert corrected.status_code == 200
    assert corrected.json()["version"] == 2
    stale = client.post(
        f"/api/v1/invoices/{invoice_id}/corrections",
        json={"version": 1, "reason": "Again", "fields": {"currency": "GBP"}},
        headers={"X-CSRF-Token": clerk},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "stale_version"
    assert "suspicious_date" not in codes
    assert "old_invoice_date" not in codes
    warning = client.post(
        f"/api/v1/invoices/{invoice_id}/acknowledgements",
        json={"version": 2, "rule_code": "old_invoice_date", "reason": "The invoice is genuine."},
        headers={"X-CSRF-Token": clerk},
    )
    assert warning.status_code == 409
    blocking = client.post(
        f"/api/v1/invoices/{invoice_id}/acknowledgements",
        json={"version": 2, "rule_code": "arithmetic_mismatch", "reason": "Ignore"},
        headers={"X-CSRF-Token": clerk},
    )
    assert blocking.status_code == 409
    submitted = client.post(
        f"/api/v1/invoices/{invoice_id}/submit",
        json={"version": 2},
        headers={"X-CSRF-Token": clerk},
    )
    assert submitted.status_code == 200
    assert submitted.json()["workflow_status"] == "PENDING_APPROVAL"
    own = client.post(
        f"/api/v1/invoices/{invoice_id}/decision",
        json={"version": 2, "decision": "approved", "role": "admin"},
        headers={"X-CSRF-Token": clerk},
    )
    assert own.status_code == 403
    with TestClient(client.app) as admin_client:
        admin = _sign_in(admin_client, role="admin")
        approved = admin_client.post(
            f"/api/v1/invoices/{invoice_id}/decision",
            json={"version": 2, "decision": "approved"},
            headers={"X-CSRF-Token": admin},
        )
        assert approved.status_code == 200
    locked = client.post(
        f"/api/v1/invoices/{invoice_id}/corrections",
        json={"version": 2, "reason": "Change", "fields": {"grand_total": "1.00"}},
        headers={"X-CSRF-Token": clerk},
    )
    assert locked.status_code == 409
    assert locked.json()["error"]["code"] == "invoice_locked"
    second = _upload(client, clerk, "invoice.png", _png())
    second_id = second.json()["id"]
    assert process_next_job(mongo_database, _settings(), MockExtractionProvider()) is True
    duplicate = client.get(f"/api/v1/invoices/{second_id}/duplicates")
    assert duplicate.status_code == 200
    assert duplicate.json()["items"]
    refused = client.post(
        f"/api/v1/invoices/{second_id}/submit",
        json={"version": 1},
        headers={"X-CSRF-Token": clerk},
    )
    assert refused.status_code == 409


def test_duplicate_hint_hides_another_clerks_invoice(client: TestClient, mongo_database) -> None:
    _limits(mongo_database)
    _supplier(mongo_database)
    first = _sign_in(client, role="clerk")
    created = _upload(client, first, "invoice.png", _png())
    assert process_next_job(mongo_database, _settings(), MockExtractionProvider()) is True
    with TestClient(client.app) as other_client:
        second = _sign_in(other_client, role="clerk")
        other = _upload(other_client, second, "invoice.png", _png())
        assert process_next_job(mongo_database, _settings(), MockExtractionProvider()) is True
        hints = other_client.get(f"/api/v1/invoices/{other.json()['id']}/duplicates")
        assert hints.status_code == 200
        item = hints.json()["items"][0]
        assert item["matched_invoice_id"] is None
        assert item["matched_invoice_number"] is None
        assert created.json()["id"] not in hints.text


def test_report_is_formula_safe_and_clerk_cannot_export(client: TestClient, mongo_database) -> None:
    _limits(mongo_database)
    mongo_database.invoices.insert_one(
        {
            "_id": "formula-invoice",
            "uploaded_by": "someone",
            "workflow_status": "UPLOADED",
            "currency": "GBP",
            "grand_total": money_to_bson(Decimal("10")),
            "invoice_number_raw": "=1+1",
            "version": 1,
        }
    )
    _sign_in(client, role="clerk")
    denied = client.get("/api/v1/admin/reports/invoices.csv")
    assert denied.status_code == 403
    with TestClient(client.app) as admin_client:
        _sign_in(admin_client, role="admin")
        admin = _sign_in(admin_client, role="admin")
        exported = admin_client.get("/api/v1/admin/reports/invoices.csv")
        assert exported.status_code == 200
        assert "'=1+1" in exported.text
        setting = admin_client.patch(
            "/api/v1/admin/settings",
            json={"key": "separation_of_duties", "value": False},
            headers={"X-CSRF-Token": admin},
        )
        assert setting.status_code == 422
        assert setting.json()["error"]["code"] == "safeguard_fixed"


def test_same_file_copies_the_stored_extraction(client: TestClient, mongo_database) -> None:
    from app.services.extraction.providers import ExtractionFailure

    class _Rejected:
        name = "mock"
        model_identifier = "rejected"

        def extract(self, data: bytes, mime_type: str) -> None:
            del data, mime_type
            raise ExtractionFailure("extraction_schema_rejected", retryable=True)

    _limits(mongo_database)
    _supplier(mongo_database)
    clerk = _sign_in(client, role="clerk")
    first = _upload(client, clerk, "invoice.png", _png())
    assert process_next_job(mongo_database, _settings(), MockExtractionProvider()) is True
    second = _upload(client, clerk, "invoice.png", _png())
    second_id = second.json()["id"]
    assert process_next_job(mongo_database, _settings(), _Rejected()) is True
    fields = client.get(f"/api/v1/invoices/{second_id}/fields")
    assert fields.status_code == 200
    values = {item["name"]: item["value"] for item in fields.json()["items"]}
    assert values["supplier_name_reviewed"] == "Harbour Office Supplies Ltd"
    assert values["invoice_number_raw"] == "INV-1001"
    assert fields.json()["reused_file"] is True
    processing = client.get(f"/api/v1/invoices/{second_id}/processing")
    assert processing.json()["reused_file"] is True
    assert first.json()["id"] != second_id


def test_same_file_does_not_copy_a_read_that_missed_the_line_columns(
    client: TestClient, mongo_database
) -> None:
    """A read with no line HSN or GST is not copied."""
    from app.services.extraction.providers import ExtractionFailure

    class _Rejected:
        name = "mock"
        model_identifier = "rejected"

        def extract(self, data: bytes, mime_type: str) -> None:
            del data, mime_type
            raise ExtractionFailure("extraction_schema_rejected", retryable=True)

    _limits(mongo_database)
    _supplier(mongo_database)
    clerk = _sign_in(client, role="clerk")
    first = _upload(client, clerk, "invoice.png", _png())
    first_id = first.json()["id"]
    assert process_next_job(mongo_database, _settings(), MockExtractionProvider()) is True
    stored = mongo_database.extraction_results.find_one(
        {"invoice_id": first_id, "is_current": True}
    )
    for line in stored["extraction_json"]["lines"]:
        for name in ("hsn_sac", "taxable_value", "gst_rate", "gst_amount", "cgst", "sgst", "igst"):
            line[name] = None
    mongo_database.extraction_results.update_one(
        {"_id": stored["_id"]},
        {"$set": {"extraction_json": stored["extraction_json"]}},
    )
    second = _upload(client, clerk, "invoice.png", _png())
    second_id = second.json()["id"]
    assert process_next_job(mongo_database, _settings(), _Rejected()) is True
    processing = client.get(f"/api/v1/invoices/{second_id}/processing")
    assert processing.json()["reused_file"] is False
    assert processing.json()["error_code"] == "extraction_schema_rejected"


def test_proceed_anyway_clears_a_potential_duplicate(client: TestClient, mongo_database) -> None:
    _limits(mongo_database)
    _supplier(mongo_database)
    clerk = _sign_in(client, role="clerk")
    _upload(client, clerk, "invoice.png", _png())
    assert process_next_job(mongo_database, _settings(), MockExtractionProvider()) is True
    second = _upload(client, clerk, "invoice.png", _png())
    second_id = second.json()["id"]
    assert process_next_job(mongo_database, _settings(), MockExtractionProvider()) is True
    matches = client.get(f"/api/v1/invoices/{second_id}/duplicates")
    assert matches.status_code == 200
    match_id = matches.json()["items"][0]["id"]
    blocked = client.post(
        f"/api/v1/invoices/{second_id}/duplicates/{match_id}/proceed",
        json={"version": 1},
        headers={"X-CSRF-Token": clerk},
    )
    assert blocked.status_code == 200
    findings = client.get(f"/api/v1/invoices/{second_id}/findings").json()["items"]
    assert "duplicate_potential" not in {item["rule_code"] for item in findings}
    mongo_database.duplicate_matches.update_one(
        {"_id": match_id},
        {"$set": {"resolution_status": "potential", "blocking": True}},
    )
    refused = client.post(
        f"/api/v1/invoices/{second_id}/duplicates/{match_id}/proceed",
        json={"version": 1},
        headers={"X-CSRF-Token": clerk},
    )
    assert refused.status_code == 409


def test_invoice_list_pages_and_filters_by_number(client: TestClient, mongo_database) -> None:
    _limits(mongo_database)
    clerk = _sign_in(client, role="clerk")
    created = []
    for index in range(3):
        uploaded = _upload(client, clerk, f"page-{index}.png", _png())
        created.append(uploaded.json()["id"])
    for index, invoice_id in enumerate(created, start=1):
        mongo_database.invoices.update_one(
            {"_id": invoice_id},
            {"$set": {"invoice_number_raw": f"PAGE-{index}"}},
        )
    first = client.get("/api/v1/invoices?scope=all")
    assert first.status_code == 200
    assert first.json()["limit"] == 20
    assert first.json()["total"] == 3
    page = client.get("/api/v1/invoices?scope=all&limit=2&offset=2")
    assert page.status_code == 200
    assert page.json()["total"] == 3
    assert len(page.json()["items"]) == 1
    found = client.get("/api/v1/invoices?scope=all&number=PAGE-2")
    assert found.status_code == 200
    assert found.json()["total"] == 1
    assert found.json()["items"][0]["invoice_number"] == "PAGE-2"
    literal = client.get("/api/v1/invoices?scope=all&number=PAGE-2.")
    assert literal.status_code == 200
    assert literal.json()["total"] == 0


def test_repeated_invoice_number_is_marked_on_the_list(client: TestClient, mongo_database) -> None:
    _limits(mongo_database)
    _supplier(mongo_database)
    clerk = _sign_in(client, role="clerk")
    _upload(client, clerk, "invoice.png", _png())
    assert process_next_job(mongo_database, _settings(), MockExtractionProvider()) is True
    _upload(client, clerk, "copy.png", _png())
    assert process_next_job(mongo_database, _settings(), MockExtractionProvider()) is True
    listed = client.get("/api/v1/invoices?scope=all")
    assert listed.status_code == 200
    items = listed.json()["items"]
    assert len(items) == 2
    assert all(item["duplicate_found"] is True for item in items)


def test_staff_can_delete_an_unapproved_invoice(client: TestClient, mongo_database) -> None:
    from app.core.config import get_settings
    from app.services.history import organisation_sentence

    _limits(mongo_database)
    clerk = _sign_in(client, role="clerk")
    created = _upload(client, clerk, "ticket.png", _png())
    invoice_id = created.json()["id"]
    mongo_database.invoices.update_one(
        {"_id": invoice_id},
        {"$set": {"workflow_status": "PENDING_APPROVAL", "invoice_number_raw": "INV-44"}},
    )
    with TestClient(client.app) as other_client:
        other = _sign_in(other_client, role="clerk")
        hidden = other_client.delete(
            f"/api/v1/invoices/{invoice_id}",
            headers={"X-CSRF-Token": other},
        )
        assert hidden.status_code == 404
    removed = client.delete(
        f"/api/v1/invoices/{invoice_id}",
        headers={"X-CSRF-Token": clerk},
    )
    assert removed.status_code == 204
    assert client.get(f"/api/v1/invoices/{invoice_id}").status_code == 404
    assert mongo_database.invoices.find_one({"_id": invoice_id}) is None
    assert mongo_database.invoice_documents.find_one({"invoice_id": invoice_id}) is None
    assert mongo_database.processing_jobs.find_one({"invoice_id": invoice_id}) is None
    audit = mongo_database.audit_logs.find_one(
        {"action": "invoice.deleted", "invoice_id": invoice_id}
    )
    assert audit is not None
    assert audit["old_value"] == "PENDING_APPROVAL"
    assert audit["new_value"] == "INV-44"
    assert not (get_settings().storage_path / invoice_id).exists()
    sentence = organisation_sentence(
        "invoice.deleted",
        "Ada",
        field_name="workflow_status",
        old_value="PENDING_APPROVAL",
        new_value="INV-44",
    )
    assert sentence == "Ada deleted an invoice (INV-44)."


def test_admin_can_delete_another_persons_unapproved_invoice(
    client: TestClient, mongo_database
) -> None:
    _limits(mongo_database)
    clerk = _sign_in(client, role="clerk")
    created = _upload(client, clerk, "ticket.png", _png())
    invoice_id = created.json()["id"]
    with TestClient(client.app) as admin_client:
        admin = _sign_in(admin_client, role="admin")
        removed = admin_client.delete(
            f"/api/v1/invoices/{invoice_id}",
            headers={"X-CSRF-Token": admin},
        )
        assert removed.status_code == 204
    assert client.get(f"/api/v1/invoices/{invoice_id}").status_code == 404


def test_approved_invoice_cannot_be_deleted(client: TestClient, mongo_database) -> None:
    from app.core.config import get_settings

    _limits(mongo_database)
    clerk = _sign_in(client, role="clerk")
    created = _upload(client, clerk, "ticket.png", _png())
    invoice_id = created.json()["id"]
    mongo_database.invoices.update_one(
        {"_id": invoice_id},
        {"$set": {"workflow_status": "APPROVED"}},
    )
    locked = client.delete(
        f"/api/v1/invoices/{invoice_id}",
        headers={"X-CSRF-Token": clerk},
    )
    assert locked.status_code == 409
    assert locked.json()["error"]["code"] == "invoice_locked"
    assert locked.json()["error"]["message"] == "An approved invoice cannot be changed or deleted."
    edited = client.post(
        f"/api/v1/invoices/{invoice_id}/corrections",
        json={"version": 1, "reason": "Change", "fields": {"grand_total": "1.00"}},
        headers={"X-CSRF-Token": clerk},
    )
    assert edited.status_code == 409
    assert edited.json()["error"]["code"] == "invoice_locked"
    assert mongo_database.invoices.find_one({"_id": invoice_id}) is not None
    assert (get_settings().storage_path / invoice_id).is_file()
    with TestClient(client.app) as admin_client:
        admin = _sign_in(admin_client, role="admin")
        refused = admin_client.delete(
            f"/api/v1/invoices/{invoice_id}",
            headers={"X-CSRF-Token": admin},
        )
        assert refused.status_code == 409


def _supplier(database: object) -> None:
    database.suppliers.insert_one(  # type: ignore[attr-defined]
        {
            "_id": "supplier-harbour",
            "registered_name": "Harbour Office Supplies Ltd",
            "normalised_name": "harbour office supplies ltd",
            "tax_registration_number": "GB145778812",
            "address": "Bristol",
            "po_required": False,
            "approval_threshold": money_to_bson(Decimal("5000.00")),
            "threshold_currency": "GBP",
            "is_active": True,
        }
    )


def _settings():
    from app.core.config import Settings

    return Settings(mongodb_uri="mongodb://localhost:27017", app_env="test", ai_provider="mock")
