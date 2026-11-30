"""Extraction schema, page text, provider gates, and the job runner."""

from __future__ import annotations

import urllib.error
from datetime import UTC, datetime, timedelta

import pytest
from app.core.config import Settings
from app.services.extraction.confidence import cap_confidence
from app.services.extraction.jobs import process_next_job, recover_stuck_jobs
from app.services.extraction.pages import (
    PageContent,
    read_pages,
    render_page_image,
    render_page_png,
    usable_embedded_text,
)
from app.services.extraction.providers import (
    ExtractionFailure,
    GeminiExtractionProvider,
    MockExtractionProvider,
    gemini_request_body,
)
from app.services.extraction.schema import LineExtraction, StructuredExtractionResult
from fastapi.testclient import TestClient
from pydantic import ValidationError

from tests.test_invoice_intake import _limits, _png, _sign_in, _upload


def test_one_bad_amount_does_not_discard_the_document() -> None:
    result = StructuredExtractionResult.model_validate(
        {
            "supplier_name": "ZAUB THINK DEVOPS LLP",
            "invoice_number_raw": "ZTDL-26-27-00102",
            "grand_total": 1.25,
            "subtotal": "not-an-amount",
            "currency": "Rs",
            "lines": [
                {
                    "description": "Zoho Software",
                    "unit_price": "3,00,000.00",
                    "line_total": "10800.00",
                }
            ],
            "field_confidence": {"supplier_name": "certain"},
        }
    )
    assert result.supplier_name == "ZAUB THINK DEVOPS LLP"
    assert result.invoice_number_raw == "ZTDL-26-27-00102"
    assert result.grand_total == "1.25"
    assert result.subtotal is None
    assert result.currency is None
    assert result.lines[0].unit_price == "300000.00"
    assert result.lines[0].line_total == "10800.00"
    assert result.field_confidence["supplier_name"] == "unknown"
    long_fraction = StructuredExtractionResult.model_validate({"grand_total": 1.23456789})
    assert long_fraction.grand_total is None


def test_short_page_needs_more_text() -> None:
    assert usable_embedded_text("INV-1") is False
    assert usable_embedded_text("Invoice INV-1001 from Harbour Office Supplies") is True


def test_high_confidence_requires_the_source_text() -> None:
    pages = [PageContent(number=1, text="Total 10.00", source="ocr")]
    result = StructuredExtractionResult(
        grand_total="10.00",
        field_confidence={"grand_total": "high"},
    )
    capped = cap_confidence(result, pages)
    assert capped.field_confidence["grand_total"] == "medium"


def test_embedded_pdf_text_is_read() -> None:
    text = "Invoice INV-1001 from Harbour Office Supplies"
    pages = read_pages(_text_pdf(text), "application/pdf")
    assert pages[0].source == "embedded"
    assert "INV-1001" in pages[0].text


def test_sparse_pdf_page_needs_ocr() -> None:
    pages = read_pages(_text_pdf("INV"), "application/pdf")
    assert pages[0].source == "needs_ocr"


def test_page_preview_is_a_png() -> None:
    png = render_page_png(_text_pdf("Invoice INV-1001 from Harbour Office Supplies"), 1)
    assert png.startswith(b"\x89PNG")


def test_page_image_renders() -> None:
    image = render_page_image(_text_pdf("Invoice INV-1001 from Harbour Office Supplies"), 1)
    assert image.size[0] > 0


def test_gemini_is_rejected_without_authorisation() -> None:
    with pytest.raises(ValidationError):
        _settings(ai_provider="gemini")


def test_mock_provider_is_rejected_in_production() -> None:
    with pytest.raises(ValidationError):
        _settings(ai_provider="mock", app_env="production")


def test_gemini_request_has_no_tools() -> None:
    body = gemini_request_body([PageContent(number=1, text="INV-1001", source="embedded")])
    assert "tools" not in body
    instruction = body["contents"][0]["parts"][0]["text"]
    assert "<<<INVOICE_TEXT>>>" in instruction
    assert "supplier_name" in instruction
    assert "supplier_tax_number" in instruction
    assert "due_date" in instruction
    assert "invoice_number_raw" in instruction


def test_removed_provider_name_is_rejected() -> None:
    with pytest.raises(ValidationError):
        _settings(ai_provider="local")


def test_gemini_outage_stays_on_gemini() -> None:
    called: list[str] = []

    def opener(request, timeout):  # noqa: ANN001
        del timeout
        called.append(request.full_url)
        raise urllib.error.URLError("down")

    provider = GeminiExtractionProvider(
        _settings(
            ai_provider="gemini",
            ai_external_processing_authorized=True,
            gemini_model="fixture",
            gemini_api_key="synthetic-key-not-real",
        ),
        opener=opener,
    )
    text = "Invoice INV-1001 from Harbour Office Supplies"
    with pytest.raises(ExtractionFailure) as caught:
        provider.extract(_text_pdf(text), "application/pdf")
    assert caught.value.code == "gemini_unavailable"
    assert caught.value.retryable is True
    assert called
    assert all(url.startswith("https://generativelanguage.googleapis.com/") for url in called)


def test_image_does_not_call_a_model_when_ocr_is_missing() -> None:
    def opener(request, timeout):  # noqa: ANN001
        del request, timeout
        raise AssertionError("A model must not be called when OCR is unavailable.")

    provider = GeminiExtractionProvider(
        _settings(
            ai_provider="gemini",
            ai_external_processing_authorized=True,
            gemini_model="fixture",
            gemini_api_key="synthetic-key-not-real",
        ),
        opener=opener,
    )
    with pytest.raises(ExtractionFailure) as caught:
        provider.extract(_png(), "image/png")
    assert caught.value.code == "ocr_unavailable"


def test_mock_job_is_labelled_and_can_be_replaced(client: TestClient, mongo_database) -> None:
    _limits(mongo_database)
    token = _sign_in(client, role="clerk")
    created = _upload(client, token, "invoice.png", _png())
    invoice_id = created.json()["id"]
    assert process_next_job(mongo_database, _settings(), MockExtractionProvider()) is True
    status = client.get(f"/api/v1/invoices/{invoice_id}/processing")
    assert status.status_code == 200
    body = status.json()
    assert body["workflow_status"] == "PENDING_REVIEW"
    assert body["demonstration_data"] is True
    assert body["provider"] == "mock"
    assert body["grand_total"] == "120.00"
    first = mongo_database.extraction_results.find_one({"is_current": True})
    original = dict(first["extraction_json"])
    retry = client.post(
        f"/api/v1/invoices/{invoice_id}/processing/retry",
        headers={"X-CSRF-Token": token},
    )
    assert retry.status_code == 200
    assert process_next_job(mongo_database, _settings(), MockExtractionProvider()) is True
    stored = list(mongo_database.extraction_results.find({"invoice_id": invoice_id}))
    assert len(stored) == 2
    previous = next(row for row in stored if row["_id"] == first["_id"])
    assert previous["extraction_json"] == original
    assert previous["is_current"] is False
    assert sum(row["is_current"] for row in stored) == 1


def test_other_clerk_cannot_read_processing_status(client: TestClient, mongo_database) -> None:
    _limits(mongo_database)
    token = _sign_in(client, role="clerk")
    created = _upload(client, token, "invoice.png", _png())
    invoice_id = created.json()["id"]
    with TestClient(client.app) as other:
        _sign_in(other, role="clerk")
        response = other.get(f"/api/v1/invoices/{invoice_id}/processing")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "invoice_not_found"


def test_stuck_job_is_failed(client: TestClient, mongo_database) -> None:
    _limits(mongo_database)
    token = _sign_in(client, role="admin")
    created = _upload(client, token, "invoice.png", _png())
    invoice_id = created.json()["id"]
    old = datetime.now(UTC) - timedelta(minutes=20)
    mongo_database.processing_jobs.update_one(
        {"invoice_id": invoice_id},
        {"$set": {"status": "running", "locked_at": old}},
    )
    assert recover_stuck_jobs(mongo_database, _settings()) == 1
    status = client.get(f"/api/v1/invoices/{invoice_id}/processing")
    assert status.json()["workflow_status"] == "PROCESSING_FAILED"
    assert status.json()["error_code"] == "job_lock_expired"
    assert status.json()["retryable"] is True
    listed = client.get("/api/v1/invoices?scope=all")
    item = next(row for row in listed.json()["items"] if row["id"] == invoice_id)
    assert item["error_code"] == "job_lock_expired"
    assert item["can_reread"] is True
    mongo_database.processing_jobs.update_one(
        {"invoice_id": invoice_id},
        {"$set": {"retryable": False, "error_code": "unreadable_document"}},
    )
    mongo_database.invoices.update_one(
        {"_id": invoice_id},
        {"$set": {"processing_error_code": "unreadable_document"}},
    )
    blocked = client.get("/api/v1/invoices?scope=all")
    closed = next(row for row in blocked.json()["items"] if row["id"] == invoice_id)
    assert closed["error_code"] == "unreadable_document"
    assert closed["can_reread"] is False


def test_missing_gemini_key_does_not_call_google() -> None:
    called: list[str] = []

    def opener(request, timeout):  # noqa: ANN001
        del timeout
        called.append(request.full_url)
        raise AssertionError("Google was called")

    provider = GeminiExtractionProvider(
        _settings(
            ai_provider="gemini",
            ai_external_processing_authorized=True,
            gemini_model="fixture",
            gemini_api_key="",
        ),
        opener=opener,
    )
    with pytest.raises(ExtractionFailure) as caught:
        provider.extract(_text_pdf("Invoice INV-1"), "application/pdf")
    assert caught.value.code == "gemini_not_configured"
    assert caught.value.retryable is False
    assert called == []


def test_gemini_http_error_hides_the_key_and_can_be_retried() -> None:
    secret = "synthetic-key-not-real"

    def opener(request, timeout):  # noqa: ANN001
        del timeout
        raise urllib.error.HTTPError(request.full_url, 401, "unauthorized", hdrs=None, fp=None)

    provider = GeminiExtractionProvider(
        _settings(
            ai_provider="gemini",
            ai_external_processing_authorized=True,
            gemini_model="fixture",
            gemini_api_key=secret,
        ),
        opener=opener,
    )
    with pytest.raises(ExtractionFailure) as caught:
        provider.extract(
            _text_pdf("Invoice INV-1001 from Harbour Office Supplies"),
            "application/pdf",
        )
    assert caught.value.code == "gemini_unavailable"
    assert caught.value.retryable is True
    assert secret not in str(caught.value)


def test_gemini_keeps_a_short_json_number_and_rejects_a_bad_response() -> None:
    accepted = (
        b'{"candidates":[{"content":{"parts":[{"text":'
        b'"{\\"supplier_name\\":\\"ZAUB\\",\\"grand_total\\": 1.5,\\"currency\\":\\"Rs\\"}"'
        b"}]}}]}"
    )
    rejected = [
        b'{"candidates":[{"content":{"parts":[{"text":"{\\"demonstration_data\\": true}"}]}}]}',
        b'{"candidates":[]}',
    ]

    def opener_for(body: bytes):
        class _Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):  # noqa: ANN002
                return False

            def read(self) -> bytes:
                return body

        def opener(request, timeout):  # noqa: ANN001
            del request, timeout
            return _Response()

        return opener

    provider_settings = _settings(
        ai_provider="gemini",
        ai_external_processing_authorized=True,
        gemini_model="fixture",
        gemini_api_key="synthetic-key-not-real",
    )
    provider = GeminiExtractionProvider(provider_settings, opener=opener_for(accepted))
    result = provider.extract(_text_pdf("Invoice INV-1 total 10.00"), "application/pdf")
    assert result.supplier_name == "ZAUB"
    assert result.grand_total == "1.5"
    assert result.currency is None
    for body in rejected:
        provider = GeminiExtractionProvider(provider_settings, opener=opener_for(body))
        with pytest.raises(ExtractionFailure) as caught:
            provider.extract(_text_pdf("Invoice INV-1 total 10.00"), "application/pdf")
        assert caught.value.code == "extraction_schema_rejected"
        assert caught.value.retryable is True


def test_gemini_adapter_parses_a_fake_response_and_is_not_the_default() -> None:
    seen: list[str] = []

    class _Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):  # noqa: ANN002
            return False

        def read(self) -> bytes:
            return (
                b'{"candidates":[{"content":{"parts":[{"text":'
                b'"{\\"invoice_number_raw\\":\\"INV-9\\",\\"grand_total\\":\\"5.00\\"}"}]}}]}'
            )

    def opener(request, timeout):  # noqa: ANN001
        del timeout
        seen.append(request.full_url)
        return _Response()

    provider = GeminiExtractionProvider(
        _settings(
            ai_provider="gemini",
            ai_external_processing_authorized=True,
            gemini_model="fixture",
            gemini_api_key="test-key",
        ),
        opener=opener,
    )
    sample = "Invoice INV-9 from Harbour Office Supplies Ltd"
    result = provider.extract(_text_pdf(sample), "application/pdf")
    assert result.invoice_number_raw == "INV-9"
    assert seen[0].startswith("https://generativelanguage.googleapis.com/")
    assert Settings.model_fields["ai_provider"].default == "gemini"


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "mongodb_uri": "mongodb://localhost:27017",
        "app_env": "test",
        "ai_provider": "mock",
        "ai_external_processing_authorized": False,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def test_line_keeps_a_printed_gst_amount_and_a_dash_unit() -> None:
    """A GST rate may include a percent sign. A dash is a real unit."""
    line = LineExtraction.model_validate(
        {
            "description": "CPU AMD RYZON 5 5500",
            "hsn_sac": "85423100",
            "unit": "-",
            "gst_rate": "18%",
            "gst_amount": "₹1,517.80",
        }
    )
    assert line.unit == "-"
    assert line.gst_rate == "18"
    assert line.gst_amount == "1517.80"


def _text_pdf(text: str) -> bytes:
    stream = f"BT /F1 24 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    parts = [b"%PDF-1.4\n"]
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(sum(len(part) for part in parts))
        parts.append(f"{number} 0 obj\n".encode() + body + b"\nendobj\n")
    xref_at = sum(len(part) for part in parts)
    xref = [b"xref\n0 6\n", b"0000000000 65535 f \n"]
    xref.extend(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    trailer = f"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n".encode()
    return b"".join(parts + xref + [trailer])
