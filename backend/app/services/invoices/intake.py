"""Accept an invoice file and list the invoices one person may see.

Clerks are limited to invoices they uploaded. An administrator sees the
organisation. A missing invoice and an invoice outside that scope return the
same not-found result, so a clerk cannot learn that another invoice exists.
The upload does not start extraction. It stores the file and a queued job.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO
from uuid import UUID

from bson.decimal128 import Decimal128

from app.core.config import Settings
from app.core.database import AppDatabase, unit_of_work
from app.core.ids import uuid7
from app.core.money import money_from_bson
from app.models.identity import User
from app.services.audit import record_audit
from app.services.documents.inspect import display_filename, inspect_invoice_bytes
from app.services.documents.store import (
    DocumentStoreError,
    assert_private_storage,
    delete_document,
    read_document,
    write_document,
)
from app.services.errors import (
    AccountSetupRequired,
    FileTooLarge,
    InvoiceNotFound,
    PasswordChangeRequired,
    UnreadableDocument,
    UnsupportedFileType,
    UploadNotConfigured,
)
from app.services.extraction.pages import render_page_png

logger = logging.getLogger(__name__)
_READ_SIZE = 64 * 1024


@dataclass(frozen=True)
class StoredInvoice:
    """Public invoice fields. The storage key and directory are absent.

    Attributes:
        id: Invoice identifier.
        uploaded_by: Account that uploaded the file. This value is immutable.
        workflow_status: Lifecycle status. A new upload is `UPLOADED`.
        validation_status: Rule status. A new upload is `NOT_VALIDATED`.
        version: Reviewed-copy version. Uploads start at 1.
        original_filename: Sanitised display name.
        mime_type: Detected content type.
        size_bytes: Stored byte length.
        sha256: Hex digest of the stored bytes.
        page_count: Detected page count.
        created_at: Upload time in UTC.
        job_status: Queue status when the caller just created the invoice.
        supplier_name: Reviewed supplier name, when extraction has stored one.
        invoice_number: Reviewed invoice number.
        currency: ISO currency code.
        grand_total: Reviewed total as a decimal string.
        uploader_name: Display name of the account that uploaded the file.
        duplicate_found: Another visible invoice uses the same normalised number.
        error_code: Failure code when the read did not finish. Absent after a success.
        can_reread: Whether this caller may queue the same file again.
    """

    id: UUID
    uploaded_by: UUID
    workflow_status: str
    validation_status: str
    version: int
    original_filename: str
    mime_type: str
    size_bytes: int
    sha256: str
    page_count: int
    created_at: datetime
    job_status: str | None = None
    supplier_name: str | None = None
    invoice_number: str | None = None
    currency: str | None = None
    grand_total: str | None = None
    uploader_name: str | None = None
    duplicate_found: bool = False
    error_code: str | None = None
    can_reread: bool = False


@dataclass(frozen=True)
class InvoicePage:
    """One page of an authorised invoice list.

    Attributes:
        items: Invoices visible to the caller, newest first.
        limit: Page size that was applied.
        offset: Number of newer invoices skipped.
        total: Invoices visible to the caller, before this page.
    """

    items: list[StoredInvoice]
    limit: int
    offset: int
    total: int


@dataclass(frozen=True)
class DownloadableInvoice:
    """Bytes and the display name for an authorised download.

    Attributes:
        filename: Sanitised display name.
        mime_type: Detected content type.
        content: Stored bytes.
    """

    filename: str
    mime_type: str
    content: bytes


def receive_invoice(
    database: AppDatabase,
    settings: Settings,
    user: User,
    filename: str | None,
    stream: BinaryIO,
) -> StoredInvoice:
    """Store one invoice and queue it for later extraction.

    Args:
        database: MongoDB database.
        settings: Storage location.
        user: Signed-in uploader. The role in a form field is ignored.
        filename: Client filename, used only after it is sanitised.
        stream: Upload body. Reading stops once the size limit is exceeded.

    Returns:
        The new invoice. Its workflow status is `UPLOADED`.

    Raises:
        PasswordChangeRequired: The account must replace a temporary password.
        UploadNotConfigured: Limits or private storage are unavailable.
        FileTooLarge: The body exceeds `max_upload_bytes`.
        UnsupportedFileType: The bytes are not a PDF, PNG, or JPEG.
        UnreadableDocument: The file does not parse.
        TooManyPages: The PDF exceeds `max_page_count`.
    """
    _require_ready_account(user)
    root = _storage_root(settings)
    max_bytes = _setting_int(database, "max_upload_bytes")
    max_pages = _setting_int(database, "max_page_count")
    data = _read_limited(stream, max_bytes)
    inspected = inspect_invoice_bytes(data, max_pages=max_pages)
    invoice_id = uuid7()
    document_id = uuid7()
    job_id = uuid7()
    now = datetime.now(UTC)
    key = str(invoice_id)
    try:
        write_document(root, key, data)
    except DocumentStoreError as exc:
        raise UploadNotConfigured() from exc
    try:
        with unit_of_work(database):
            database.invoices.insert_one(
                {
                    "_id": str(invoice_id),
                    "uploaded_by": str(user.id),
                    "supplier_id": None,
                    "workflow_status": "UPLOADED",
                    "validation_status": "NOT_VALIDATED",
                    "document_assessment": "unknown",
                    "tax_treatment": "unknown",
                    "tax_explicitly_confirmed": False,
                    "version": 1,
                    "processing_error_code": None,
                    "created_at": now,
                    "updated_at": now,
                }
            )
            database.invoice_documents.insert_one(
                {
                    "_id": str(document_id),
                    "invoice_id": str(invoice_id),
                    "original_filename": display_filename(filename),
                    "storage_key": key,
                    "mime_type": inspected.mime_type,
                    "size_bytes": inspected.size_bytes,
                    "sha256": inspected.sha256,
                    "page_count": inspected.page_count,
                    "uploaded_at": now,
                }
            )
            database.processing_jobs.insert_one(
                {
                    "_id": str(job_id),
                    "invoice_id": str(invoice_id),
                    "status": "queued",
                    "attempt_count": 0,
                    "locked_at": None,
                    "locked_by": None,
                    "available_at": now,
                    "error_code": None,
                    "created_at": now,
                    "updated_at": now,
                }
            )
            record_audit(
                database,
                actor_user_id=user.id,
                actor_type="user",
                entity_type="invoice",
                entity_id=invoice_id,
                action="invoice.uploaded",
                field_name="sha256",
                new_value=inspected.sha256,
                invoice_id=invoice_id,
            )
    except Exception:
        delete_document(root, key)
        raise
    return _view_from_parts(
        invoice_id=invoice_id,
        uploaded_by=user.id,
        filename=display_filename(filename),
        inspected_mime=inspected.mime_type,
        size_bytes=inspected.size_bytes,
        sha256=inspected.sha256,
        page_count=inspected.page_count,
        created_at=now,
        job_status="queued",
    )


def list_invoices(
    database: AppDatabase,
    user: User,
    *,
    limit: int,
    offset: int,
    scope: str = "all",
    number: str = "",
) -> InvoicePage:
    """Return one page of invoices the caller is allowed to see.

    Args:
        database: MongoDB database.
        user: Signed-in account.
        limit: Page size, already bounded by the route.
        offset: Number of matching invoices to skip.
        scope: `all`, `approved`, `pending_approval`, or `open`. A clerk is
            still limited to invoices they uploaded.
        number: Optional invoice-number text. A blank value does not filter.


    Returns:
        The page and the total visible to this account.

    Raises:
        PasswordChangeRequired: The account must replace a temporary password.
    """
    _require_ready_account(user)
    query = _visible_query(user)
    query.update(_scope_filter(scope))
    query.update(_number_filter(number))
    total = int(database.invoices.count_documents(query))
    rows = list(
        database.invoices.find(query)
        .sort([("created_at", -1), ("_id", -1)])
        .skip(offset)
        .limit(limit)
    )
    identifiers = [str(row["_id"]) for row in rows]
    documents = _documents_for(database, identifiers)
    names = _uploader_names(database, {str(row.get("uploaded_by")) for row in rows})
    jobs = _jobs_for(database, identifiers)
    repeated = _repeated_invoice_numbers(database, user)
    items = []
    for row in rows:
        document = documents.get(str(row["_id"]))
        if document is None:
            continue
        number = str(row.get("invoice_number_normalised") or "")
        error_code, can_reread = _reread(row, jobs.get(str(row["_id"])))
        items.append(
            _combine(
                row,
                document,
                uploader_name=names.get(str(row.get("uploaded_by"))),
                duplicate_found=number in repeated,
                error_code=error_code,
                can_reread=can_reread,
            )
        )
    return InvoicePage(items=items, limit=limit, offset=offset, total=total)


def get_invoice(database: AppDatabase, user: User, invoice_id: UUID) -> StoredInvoice:
    """Return one invoice when it is inside the caller's scope.

    Args:
        database: MongoDB database.
        user: Signed-in account.
        invoice_id: Invoice requested by the client.

    Returns:
        The visible invoice.

    Raises:
        PasswordChangeRequired: The account must replace a temporary password.
        InvoiceNotFound: The invoice is missing or belongs to another clerk.
    """
    _require_ready_account(user)
    row, document = _load_visible(database, user, invoice_id)
    names = _uploader_names(database, {str(row.get("uploaded_by"))})
    return _combine(row, document, uploader_name=names.get(str(row.get("uploaded_by"))))


def download_invoice(
    database: AppDatabase,
    settings: Settings,
    user: User,
    invoice_id: UUID,
) -> DownloadableInvoice:
    """Return the original bytes for an invoice the caller may see.

    Args:
        database: MongoDB database.
        settings: Storage location.
        user: Signed-in account.
        invoice_id: Invoice requested by the client.

    Returns:
        The stored bytes and the display name.

    Raises:
        PasswordChangeRequired: The account must replace a temporary password.
        InvoiceNotFound: The invoice, its record, or its file is not available
            to this caller.
        UploadNotConfigured: Storage is inside a synced folder.
    """
    _require_ready_account(user)
    _row, document = _load_visible(database, user, invoice_id)
    try:
        content = read_document(_storage_root(settings), str(document["storage_key"]))
    except DocumentStoreError as exc:
        raise InvoiceNotFound() from exc
    return DownloadableInvoice(
        filename=str(document["original_filename"]),
        mime_type=str(document["mime_type"]),
        content=content,
    )


def preview_invoice_page(
    database: AppDatabase,
    settings: Settings,
    user: User,
    invoice_id: UUID,
    page_number: int,
) -> tuple[bytes, str]:
    """Return one page as an image the review screen can show.

    A PDF page is drawn to PNG so the browser does not open its own viewer.
    An uploaded image is the first page only.

    Args:
        database: MongoDB database.
        settings: Storage location.
        user: Signed-in account.
        invoice_id: Invoice requested by the client.
        page_number: Page number starting at 1.

    Returns:
        Image bytes and the content type.

    Raises:
        PasswordChangeRequired: The account must replace a temporary password.
        InvoiceNotFound: The page is outside this invoice or this caller.
        UploadNotConfigured: Storage is inside a synced folder.
    """
    stored = download_invoice(database, settings, user, invoice_id)
    document = database.invoice_documents.find_one({"invoice_id": str(invoice_id)})
    page_count = 1 if document is None else int(document.get("page_count") or 1)
    if page_number < 1 or page_number > page_count:
        raise InvoiceNotFound()
    if stored.mime_type.startswith("image/"):
        return stored.content, stored.mime_type
    try:
        return render_page_png(stored.content, page_number), "image/png"
    except UnreadableDocument as exc:
        raise InvoiceNotFound() from exc


def _require_ready_account(user: User) -> None:
    """Block invoice work until a temporary password has been replaced."""
    if user.account_setup_required:
        raise AccountSetupRequired()
    if user.must_change_password:
        raise PasswordChangeRequired()


def _storage_root(settings: Settings) -> Path:
    """Return the private directory, or refuse a synced location."""
    try:
        return assert_private_storage(settings.storage_path)
    except DocumentStoreError as exc:
        raise UploadNotConfigured() from exc


def _setting_int(database: AppDatabase, key: str) -> int:
    """Read one positive integer setting. A missing value closes upload."""
    document = database.system_settings.find_one({"_id": key})
    value = None if document is None else document.get("value")
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        logger.warning("upload setting is missing", extra={"setting": key})
        raise UploadNotConfigured()
    return value


def _read_limited(stream: BinaryIO, limit: int) -> bytes:
    """Read the body and stop once it passes the configured size."""
    chunks: list[bytes] = []
    total = 0
    while total <= limit:
        block = stream.read(_READ_SIZE)
        if not block:
            break
        total += len(block)
        if total > limit:
            raise FileTooLarge()
        chunks.append(block)
    if total == 0:
        raise UnsupportedFileType()
    return b"".join(chunks)


def _visible_query(user: User) -> dict[str, object]:
    """Limit a clerk to their own uploads. An administrator is not limited."""
    if user.role == "admin":
        return {}
    return {"uploaded_by": str(user.id)}


def _number_filter(number: str) -> dict[str, object]:
    """Match a typed invoice number without treating it as a pattern.

    The caller's scope is applied separately. An empty search does not hide
    invoices that have no number yet.
    """
    cleaned = number.strip()
    if not cleaned:
        return {}
    return {"invoice_number_raw": {"$regex": re.escape(cleaned), "$options": "i"}}


def _scope_filter(scope: str) -> dict[str, object]:
    """Return the workflow filter for a named list. Unknown scopes show all."""
    if scope == "approved":
        return {"workflow_status": "APPROVED"}
    if scope == "pending_approval":
        return {"workflow_status": "PENDING_APPROVAL"}
    if scope == "open":
        return {"workflow_status": {"$ne": "APPROVED"}}
    return {}


def _uploader_names(database: AppDatabase, user_ids: set[str]) -> dict[str, str]:
    """Load display names for the uploaders on one invoice page."""
    identifiers = [item for item in user_ids if item and item != "None"]
    if not identifiers:
        return {}
    found = database.users.find({"_id": {"$in": identifiers}}, {"full_name": 1, "email": 1})
    names: dict[str, str] = {}
    for row in found:
        full_name = str(row.get("full_name") or "").strip()
        email = str(row.get("email") or "").strip()
        names[str(row["_id"])] = full_name or email or "A staff member"
    return names


def _jobs_for(database: AppDatabase, invoice_ids: list[str]) -> dict[str, dict[str, object]]:
    """Load the processing job for each invoice on this page.

    Args:
        database: MongoDB database.
        invoice_ids: Invoice identifiers already loaded for the page.

    Returns:
        Jobs keyed by invoice id. A missing job means the read cannot be queued.
    """
    if not invoice_ids:
        return {}
    found = database.processing_jobs.find(
        {"invoice_id": {"$in": invoice_ids}},
        {"invoice_id": 1, "retryable": 1, "error_code": 1},
    )
    return {str(item["invoice_id"]): item for item in found}


def _reread(
    row: dict[str, object],
    job: dict[str, object] | None,
) -> tuple[str | None, bool]:
    """Return the failure code and whether Read again is offered.

    A successful invoice has neither. A failed job that is marked retryable,
    and has not been corrected, can be queued again. A corrupt file cannot.


    Args:
        row: Invoice document.
        job: Processing job for that invoice, when one is stored.

    Returns:
        The failure code, and whether the list may offer Read again.
    """
    if str(row.get("workflow_status")) != "PROCESSING_FAILED":
        return None, False
    code = row.get("processing_error_code")
    if code in {None, ""} and job is not None:
        code = job.get("error_code")
    text = None if code in {None, ""} else str(code)
    allowed = bool(job and job.get("retryable")) and int(row.get("version") or 1) == 1
    return text, allowed


def _documents_for(database: AppDatabase, invoice_ids: list[str]) -> dict[str, dict[str, object]]:
    """Load document records for one page of invoices."""
    if not invoice_ids:
        return {}
    found = database.invoice_documents.find({"invoice_id": {"$in": invoice_ids}})
    return {str(item["invoice_id"]): item for item in found}


def _load_visible(
    database: AppDatabase,
    user: User,
    invoice_id: UUID,
) -> tuple[dict[str, object], dict[str, object]]:
    """Load an invoice and its file record inside the caller's scope."""
    query: dict[str, str] = {"_id": str(invoice_id)}
    query.update(_visible_query(user))
    row = database.invoices.find_one(query)
    if row is None:
        raise InvoiceNotFound()
    document = database.invoice_documents.find_one({"invoice_id": str(invoice_id)})
    if document is None:
        raise InvoiceNotFound()
    return row, document


def _repeated_invoice_numbers(database: AppDatabase, user: User) -> set[str]:
    """Return invoice numbers that appear on more than one visible invoice.

    The caller already sees these invoices. Rejected rows are left out, and an
    empty number is not a match.
    """
    query = _visible_query(user)
    query["workflow_status"] = {"$ne": "REJECTED"}
    query["invoice_number_normalised"] = {"$gt": ""}
    counts: dict[str, int] = {}
    for row in database.invoices.find(query, {"invoice_number_normalised": 1}):
        number = str(row.get("invoice_number_normalised") or "")
        if number:
            counts[number] = counts.get(number, 0) + 1
    return {number for number, count in counts.items() if count > 1}


def _combine(
    row: dict[str, object],
    document: dict[str, object],
    *,
    uploader_name: str | None = None,
    duplicate_found: bool = False,
    error_code: str | None = None,
    can_reread: bool = False,
) -> StoredInvoice:
    """Build the public view from the invoice and its file record."""
    total = row.get("grand_total")
    amount = format(money_from_bson(total), "f") if isinstance(total, Decimal128) else None
    supplier = row.get("supplier_name_reviewed")
    number = row.get("invoice_number_raw")
    return StoredInvoice(
        id=UUID(str(row["_id"])),
        uploaded_by=UUID(str(row["uploaded_by"])),
        workflow_status=str(row["workflow_status"]),
        validation_status=str(row["validation_status"]),
        version=int(row["version"]),  # type: ignore[arg-type]
        original_filename=str(document["original_filename"]),
        mime_type=str(document["mime_type"]),
        size_bytes=int(document["size_bytes"]),  # type: ignore[arg-type]
        sha256=str(document["sha256"]),
        page_count=int(document["page_count"]),  # type: ignore[arg-type]
        created_at=row["created_at"],  # type: ignore[arg-type]
        supplier_name=None if supplier in {None, ""} else str(supplier),
        invoice_number=None if number in {None, ""} else str(number),
        currency=None if row.get("currency") in {None, ""} else str(row.get("currency")),
        grand_total=amount,
        uploader_name=uploader_name,
        duplicate_found=duplicate_found,
        error_code=error_code,
        can_reread=can_reread,
    )


def _view_from_parts(
    *,
    invoice_id: UUID,
    uploaded_by: UUID,
    filename: str,
    inspected_mime: str,
    size_bytes: int,
    sha256: str,
    page_count: int,
    created_at: datetime,
    job_status: str,
) -> StoredInvoice:
    """Build the response for an upload without reading the new documents back."""
    return StoredInvoice(
        id=invoice_id,
        uploaded_by=uploaded_by,
        workflow_status="UPLOADED",
        validation_status="NOT_VALIDATED",
        version=1,
        original_filename=filename,
        mime_type=inspected_mime,
        size_bytes=size_bytes,
        sha256=sha256,
        page_count=page_count,
        created_at=created_at,
        job_status=job_status,
    )
