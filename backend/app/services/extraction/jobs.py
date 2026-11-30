"""Claim one queued extraction job and store an immutable result.

The reviewed invoice is a copy of the extraction. Later corrections must not
change `extraction_json`. A clerk sees only their own invoice. The worker
does not approve anything.
"""

from __future__ import annotations

import os
import socket
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from bson.decimal128 import Decimal128
from pydantic import ValidationError
from pymongo import ReturnDocument

from app.core.config import Settings
from app.core.database import AppDatabase, unit_of_work
from app.core.ids import uuid7
from app.core.money import money_from_bson, money_to_bson
from app.core.normalise import normalise_invoice_number
from app.models.identity import User
from app.services.audit import record_audit
from app.services.documents.store import DocumentStoreError, assert_private_storage, read_document
from app.services.errors import AccountSetupRequired, InvoiceNotFound, PasswordChangeRequired
from app.services.extraction.providers import (
    ExtractionFailure,
    InvoiceExtractionProvider,
    build_provider,
)
from app.services.extraction.schema import StructuredExtractionResult
from app.services.validation.engine import write_validation


@dataclass(frozen=True)
class ProcessingStatus:
    """The processing state a caller is allowed to see.

    Attributes:
        invoice_id: Invoice identifier.
        workflow_status: Invoice lifecycle status.
        job_status: Queue status, when a job exists.
        error_code: Machine code for the latest failure. No stack trace.
        attempt_count: How many times a worker has claimed the job.
        retryable: Whether a person may queue the job again.
        provider: Provider name on the current extraction, if one exists.
        demonstration_data: True when the current extraction is mock data.
        reused_file: True when the fields were copied from an earlier upload of the same file.
        invoice_number_raw: Reviewed copy of the extracted number.
        currency: Reviewed currency.
        grand_total: Reviewed total as a decimal string.
    """

    invoice_id: UUID
    workflow_status: str
    job_status: str | None
    error_code: str | None
    attempt_count: int
    retryable: bool
    provider: str | None
    demonstration_data: bool
    reused_file: bool
    invoice_number_raw: str | None
    currency: str | None
    grand_total: str | None


def process_next_job(
    database: AppDatabase,
    settings: Settings,
    provider: InvoiceExtractionProvider | None = None,
    worker_id: str | None = None,
) -> bool:
    """Claim and finish at most one job.

    Args:
        database: MongoDB database.
        settings: Storage and provider settings.
        provider: Extractor to use. The default comes from the environment.
        worker_id: Name stored on the lock. The default is host and process id.

    Returns:
        True when a job was claimed.
    """
    recover_stuck_jobs(database, settings)
    selected = provider or build_provider(settings)
    now = datetime.now(UTC)
    job = database.processing_jobs.find_one_and_update(
        {"status": "queued", "available_at": {"$lte": now}},
        {
            "$set": {
                "status": "running",
                "locked_at": now,
                "locked_by": worker_id or _worker_id(),
                "error_code": None,
                "updated_at": now,
            },
            "$inc": {"attempt_count": 1},
        },
        sort=[("created_at", 1)],
        return_document=ReturnDocument.AFTER,
    )
    if job is None:
        return False
    invoice_id = UUID(str(job["invoice_id"]))
    if not _invoice_exists(database, invoice_id):
        database.processing_jobs.delete_one({"_id": job["_id"]})
        return True
    if not job.get("force_reread") and reuse_same_file(database, invoice_id):
        return True
    database.invoices.update_one(
        {"_id": str(invoice_id)},
        {"$set": {"workflow_status": "PROCESSING", "updated_at": now}},
    )
    record_audit(
        database,
        actor_user_id=None,
        actor_type="system",
        entity_type="invoice",
        entity_id=invoice_id,
        action="extraction.started",
        new_value=selected.name,
        invoice_id=invoice_id,
    )
    try:
        data, mime_type = _read_invoice_file(database, settings, invoice_id)
        result = selected.extract(data, mime_type)
    except ExtractionFailure as exc:
        _fail(database, job, invoice_id, exc.code, exc.retryable)
        return True
    except Exception:
        _fail(database, job, invoice_id, "extraction_failed", True)
        raise
    _succeed(database, job, invoice_id, selected.name, selected.model_identifier, result)
    return True


def recover_stuck_jobs(database: AppDatabase, settings: Settings) -> int:
    """Fail jobs whose lock is older than the configured limit.

    Args:
        database: MongoDB database.
        settings: Lock age.

    Returns:
        How many jobs were failed.
    """
    cutoff = datetime.now(UTC) - timedelta(minutes=settings.job_lock_minutes)
    stuck = list(database.processing_jobs.find({"status": "running", "locked_at": {"$lt": cutoff}}))
    for job in stuck:
        _fail(database, job, UUID(str(job["invoice_id"])), "job_lock_expired", True)
    return len(stuck)


def processing_status(
    database: AppDatabase,
    user: User,
    invoice_id: UUID,
    *,
    copy_same_file: bool = True,
) -> ProcessingStatus:
    """Return processing details for an invoice inside the caller's scope.

    Args:
        database: MongoDB database.
        user: Signed-in account.
        invoice_id: Invoice requested by the client.
        copy_same_file: Copy a stored extraction of the same file before reading. A
            retry passes false so opening the status does not change the job.

    Returns:
        The visible status. Mock output is labelled demonstration data.

    Raises:
        PasswordChangeRequired: The account must replace a temporary password.
        InvoiceNotFound: The invoice is missing or belongs to another clerk.
    """
    if user.account_setup_required:
        raise AccountSetupRequired()
    if user.must_change_password:
        raise PasswordChangeRequired()
    query: dict[str, str] = {"_id": str(invoice_id)}
    if user.role != "admin":
        query["uploaded_by"] = str(user.id)
    row = database.invoices.find_one(query)
    if row is None:
        raise InvoiceNotFound()
    if copy_same_file:
        reuse_same_file(database, invoice_id)
    row = database.invoices.find_one(query)
    if row is None:
        raise InvoiceNotFound()
    job = database.processing_jobs.find_one({"invoice_id": str(invoice_id)})
    current = database.extraction_results.find_one(
        {"invoice_id": str(invoice_id), "is_current": True}
    )
    payload = {} if current is None else current.get("extraction_json", {})
    return ProcessingStatus(
        invoice_id=invoice_id,
        workflow_status=str(row["workflow_status"]),
        job_status=None if job is None else str(job["status"]),
        error_code=None if job is None else job.get("error_code"),
        attempt_count=0 if job is None else int(job.get("attempt_count", 0)),
        retryable=bool(job and job.get("retryable")),
        provider=None if current is None else str(current.get("provider")),
        demonstration_data=bool(isinstance(payload, dict) and payload.get("demonstration_data")),
        reused_file=bool(isinstance(payload, dict) and payload.get("reused_from_same_file")),
        invoice_number_raw=_optional_text(row.get("invoice_number_raw")),
        currency=_optional_text(row.get("currency")),
        grand_total=_money_text(row.get("grand_total")),
    )


def requeue_invoice(database: AppDatabase, user: User, invoice_id: UUID) -> ProcessingStatus:
    """Queue another extraction when the person is allowed to retry.

    A reviewed invoice whose version is no longer 1 has a manual correction,
    so a retry would discard that work. Those retries are refused.

    Args:
        database: MongoDB database.
        user: Signed-in account.
        invoice_id: Invoice to queue again.

    Returns:
        The status after the job is queued.

    Raises:
        PasswordChangeRequired: The account must replace a temporary password.
        InvoiceNotFound: The invoice is outside the caller's scope.
        ExtractionFailure: The invoice cannot be queued from its current state.
    """
    status = processing_status(database, user, invoice_id, copy_same_file=False)
    row = database.invoices.find_one({"_id": str(invoice_id)})
    if row is None or status.workflow_status not in {"PROCESSING_FAILED", "PENDING_REVIEW"}:
        raise RetryRejected("retry_not_allowed", retryable=False)
    if int(row.get("version", 1)) != 1:
        raise RetryRejected("retry_not_allowed", retryable=False)
    now = datetime.now(UTC)
    database.processing_jobs.update_one(
        {"invoice_id": str(invoice_id)},
        {
            "$set": {
                "status": "queued",
                "available_at": now,
                "locked_at": None,
                "locked_by": None,
                "error_code": None,
                "retryable": False,
                "force_reread": True,
                "updated_at": now,
            }
        },
    )
    database.invoices.update_one(
        {"_id": str(invoice_id)},
        {"$set": {"workflow_status": "UPLOADED", "processing_error_code": None, "updated_at": now}},
    )
    record_audit(
        database,
        actor_user_id=user.id,
        actor_type="user",
        entity_type="invoice",
        entity_id=invoice_id,
        action="extraction.requeued",
        invoice_id=invoice_id,
    )
    return processing_status(database, user, invoice_id)


def reuse_same_file(database: AppDatabase, invoice_id: UUID) -> bool:
    """Copy a stored extraction of the same file onto this invoice.

    The model is not called. The earlier extraction document is left as it
    was.

    Args:
        database: MongoDB database.
        invoice_id: Invoice whose file matches an earlier upload.

    Returns:
        True when reviewed fields were copied.
    """
    row = database.invoices.find_one({"_id": str(invoice_id)})
    if row is None or str(row.get("workflow_status")) == "APPROVED":
        return False
    current = database.extraction_results.find_one(
        {"invoice_id": str(invoice_id), "is_current": True, "status": "succeeded"}
    )
    if current is not None:
        return False
    source = _same_file_extraction(database, invoice_id)
    if source is None:
        return False
    result, provider_name, model_identifier = source
    job = database.processing_jobs.find_one({"invoice_id": str(invoice_id)}) or {}
    _succeed(
        database,
        job,
        invoice_id,
        provider_name,
        model_identifier,
        result,
        reused=True,
    )
    return True


def _succeed(
    database: AppDatabase,
    job: dict[str, object],
    invoice_id: UUID,
    provider_name: str,
    model_identifier: str,
    result: StructuredExtractionResult,
    *,
    reused: bool = False,
) -> None:
    """Insert a new current extraction and copy it onto the reviewed invoice."""
    if not _invoice_exists(database, invoice_id):
        if job.get("_id") is not None:
            database.processing_jobs.delete_one({"_id": job["_id"]})
        return
    if reused and _current_succeeded(database, invoice_id):
        return
    now = datetime.now(UTC)
    payload = result.model_dump(mode="json")
    if reused:
        payload["reused_from_same_file"] = True
    with unit_of_work(database):
        if not _invoice_exists(database, invoice_id):
            if job.get("_id") is not None:
                database.processing_jobs.delete_one({"_id": job["_id"]})
            return
        if reused and _current_succeeded(database, invoice_id):
            return
        database.extraction_results.update_many(
            {"invoice_id": str(invoice_id), "is_current": True},
            {"$set": {"is_current": False}},
        )
        database.extraction_results.insert_one(
            {
                "_id": str(uuid7()),
                "invoice_id": str(invoice_id),
                "provider": provider_name,
                "model_identifier": model_identifier,
                "extraction_json": payload,
                "status": "succeeded",
                "is_current": True,
                "created_at": now,
            }
        )
        database.invoices.update_one(
            {"_id": str(invoice_id)},
            {
                "$set": {
                    "workflow_status": "PENDING_REVIEW",
                    "validation_status": "NOT_VALIDATED",
                    "processing_error_code": None,
                    "supplier_name_reviewed": result.supplier_name,
                    "supplier_tax_number_reviewed": result.supplier_tax_number,
                    "supplier_address": result.supplier_address,
                    "supplier_state": result.supplier_state,
                    "supplier_phone": result.supplier_phone,
                    "supplier_email": result.supplier_email,
                    "customer_name": result.customer_name,
                    "customer_billing_address": result.customer_billing_address,
                    "customer_shipping_address": result.customer_shipping_address,
                    "customer_gstin": result.customer_gstin,
                    "customer_state": result.customer_state,
                    "invoice_number_raw": result.invoice_number_raw,
                    "invoice_date_raw": result.invoice_date_raw,
                    "invoice_type": result.invoice_type,
                    "due_date": result.due_date,
                    "place_of_supply": result.place_of_supply,
                    "reverse_charge": result.reverse_charge,
                    "currency": result.currency,
                    "po_reference_raw": result.po_reference_raw,
                    "subtotal": _bson_amount(result.subtotal),
                    "discount_amount": _bson_amount(result.discount_amount),
                    "additional_charges": _bson_amount(result.additional_charges),
                    "taxable_amount": _bson_amount(result.taxable_amount),
                    "cgst_amount": _bson_amount(result.cgst_amount),
                    "sgst_amount": _bson_amount(result.sgst_amount),
                    "igst_amount": _bson_amount(result.igst_amount),
                    "tax_total": _bson_amount(result.tax_total),
                    "grand_total": _bson_amount(result.grand_total),
                    "amount_in_words": result.amount_in_words,
                    "payment_terms": result.payment_terms,
                    "payment_status": result.payment_status,
                    "payment_method": result.payment_method,
                    "invoice_number_normalised": normalise_invoice_number(
                        result.invoice_number_raw or ""
                    ),
                    "field_confidence": result.field_confidence,
                    "document_assessment": (
                        "not_invoice" if result.document_kind == "not_invoice" else "invoice"
                    ),
                    "updated_at": now,
                }
            },
        )
        database.invoice_line_items.update_many(
            {"invoice_id": str(invoice_id), "removed_at": None},
            {"$set": {"removed_at": now}},
        )
        for number, line in enumerate(result.lines, start=1):
            database.invoice_line_items.insert_one(
                {
                    "_id": str(uuid7()),
                    "invoice_id": str(invoice_id),
                    "line_number": number,
                    "description": line.description,
                    "hsn_sac": line.hsn_sac,
                    "quantity": _bson_amount(line.quantity),
                    "unit": line.unit,
                    "unit_price": _bson_amount(line.unit_price),
                    "discount": _bson_amount(line.discount),
                    "taxable_value": _bson_amount(line.taxable_value),
                    "gst_rate": _bson_amount(line.gst_rate),
                    "gst_amount": _bson_amount(line.gst_amount),
                    "cgst": _bson_amount(line.cgst),
                    "sgst": _bson_amount(line.sgst),
                    "igst": _bson_amount(line.igst),
                    "line_total": _bson_amount(line.line_total),
                    "confidence": line.confidence,
                    "removed_at": None,
                }
            )
        if job.get("_id") is not None:
            database.processing_jobs.update_one(
                {"_id": job["_id"]},
                {
                    "$set": {
                        "status": "succeeded",
                        "error_code": None,
                        "retryable": False,
                        "locked_at": None,
                        "updated_at": now,
                    }
                },
            )
        record_audit(
            database,
            actor_user_id=None,
            actor_type="system",
            entity_type="invoice",
            entity_id=invoice_id,
            action="extraction.reused" if reused else "extraction.succeeded",
            new_value="same-file" if reused else provider_name,
            invoice_id=invoice_id,
        )
        write_validation(database, invoice_id)


def _fail(
    database: AppDatabase,
    job: dict[str, object],
    invoice_id: UUID,
    code: str,
    retryable: bool,
) -> None:
    """Record a processing failure without writing an extraction payload."""
    if not _invoice_exists(database, invoice_id):
        database.processing_jobs.delete_one({"_id": job["_id"]})
        return
    now = datetime.now(UTC)
    database.processing_jobs.update_one(
        {"_id": job["_id"]},
        {
            "$set": {
                "status": "failed",
                "error_code": code,
                "retryable": retryable,
                "locked_at": None,
                "updated_at": now,
            }
        },
    )
    database.invoices.update_one(
        {"_id": str(invoice_id)},
        {
            "$set": {
                "workflow_status": "PROCESSING_FAILED",
                "processing_error_code": code,
                "updated_at": now,
            }
        },
    )
    record_audit(
        database,
        actor_user_id=None,
        actor_type="system",
        entity_type="invoice",
        entity_id=invoice_id,
        action="extraction.failed",
        new_value=code,
        invoice_id=invoice_id,
    )


def _same_file_extraction(
    database: AppDatabase, invoice_id: UUID
) -> tuple[StructuredExtractionResult, str, str] | None:
    """Return a successful extraction of the same stored bytes, when one exists."""
    document = database.invoice_documents.find_one({"invoice_id": str(invoice_id)})
    if document is None:
        return None
    digest = document.get("sha256")
    if not isinstance(digest, str) or not digest:
        return None
    best: tuple[object, dict[str, object], str, str] | None = None
    others = database.invoice_documents.find(
        {"sha256": digest, "invoice_id": {"$ne": str(invoice_id)}}
    )
    for other in others:
        current = database.extraction_results.find_one(
            {
                "invoice_id": other.get("invoice_id"),
                "is_current": True,
                "status": "succeeded",
            }
        )
        payload = None if current is None else current.get("extraction_json")
        if not isinstance(payload, dict) or not _extraction_has_values(payload):
            continue
        if not _line_columns_present(payload):
            continue
        created = None if current is None else current.get("created_at")
        provider_name = "stored" if current is None else str(current.get("provider") or "stored")
        model_identifier = "" if current is None else str(current.get("model_identifier") or "")
        if best is None or (created is not None and (best[0] is None or created > best[0])):
            best = (created, payload, provider_name, model_identifier)
    if best is None:
        return None
    try:
        result = StructuredExtractionResult.model_validate(best[1])
    except ValidationError:
        return None
    return result, best[2], best[3]


def _line_columns_present(payload: dict[str, object]) -> bool:
    """Return whether a stored line read kept a tax column.

    A read that has lines but no HSN, taxable value, GST rate, or GST amount
    missed columns the clerk has to review. That read is not copied onto a
    later upload of the same file.
    """
    lines = payload.get("lines")
    if not isinstance(lines, list) or not lines:
        return True
    columns = ("hsn_sac", "taxable_value", "gst_rate", "gst_amount", "cgst", "sgst", "igst")
    for line in lines:
        if not isinstance(line, dict):
            continue
        if any(line.get(name) not in (None, "") for name in columns):
            return True
    return False


def _extraction_has_values(payload: dict[str, object]) -> bool:
    """Return whether a stored extraction has a supplier, number, total, or line."""
    if payload.get("supplier_name") or payload.get("invoice_number_raw"):
        return True
    if payload.get("grand_total"):
        return True
    lines = payload.get("lines")
    return isinstance(lines, list) and len(lines) > 0


def _current_succeeded(database: AppDatabase, invoice_id: UUID) -> bool:
    """Return whether this invoice already has a current successful extraction."""
    return (
        database.extraction_results.find_one(
            {"invoice_id": str(invoice_id), "is_current": True, "status": "succeeded"},
            {"_id": 1},
        )
        is not None
    )


def _invoice_exists(database: AppDatabase, invoice_id: UUID) -> bool:
    """Return whether the invoice row is still stored.

    A delete can land while a worker holds the job. The worker must not
    write a new extraction for an invoice that has gone.
    """
    return database.invoices.find_one({"_id": str(invoice_id)}, {"_id": 1}) is not None


def _read_invoice_file(
    database: AppDatabase, settings: Settings, invoice_id: UUID
) -> tuple[bytes, str]:
    """Read the stored bytes for one invoice."""
    document = database.invoice_documents.find_one({"invoice_id": str(invoice_id)})
    if document is None:
        raise ExtractionFailure("document_missing", retryable=False)
    try:
        root = assert_private_storage(settings.storage_path)
        data = read_document(root, str(document["storage_key"]))
    except DocumentStoreError as exc:
        raise ExtractionFailure("document_missing", retryable=True) from exc
    return data, str(document["mime_type"])


def _bson_amount(value: str | None) -> Decimal128 | None:
    """Convert an extracted decimal string to Decimal128."""
    if value is None:
        return None
    return money_to_bson(Decimal(value))


def _money_text(value: object) -> str | None:
    """Return a stored total as a decimal string."""
    if isinstance(value, Decimal128):
        return format(money_from_bson(value), "f")
    return None


def _optional_text(value: object) -> str | None:
    """Return a stored string, or None when the field is empty."""
    if value is None:
        return None
    return str(value)


def _worker_id() -> str:
    """Identify the process that holds a job lock."""
    return f"{socket.gethostname()}:{os.getpid()}"


class RetryRejected(ExtractionFailure):
    """A person asked to queue an invoice that cannot be extracted again."""
