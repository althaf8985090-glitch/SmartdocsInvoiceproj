"""Invoice upload, list, detail, and authorised download.

The route reads the session and the file, then calls the intake service.
It does not decide the file type from the filename.
"""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, File, Query, UploadFile
from fastapi.responses import Response

from app.api.deps import Csrf, CurrentSettings, Db, Ready
from app.schemas.invoices import (
    InvoiceAccepted,
    InvoiceListResponse,
    InvoicePublic,
    ProcessingStatusResponse,
)
from app.services.errors import RetryNotAllowed
from app.services.extraction.jobs import RetryRejected, processing_status, requeue_invoice
from app.services.history import invoice_history
from app.services.invoices.intake import (
    download_invoice,
    get_invoice,
    list_invoices,
    preview_invoice_page,
    receive_invoice,
)
from app.services.invoices.workflow import delete_invoice

router = APIRouter(prefix="/invoices", tags=["invoices"])


@router.post("", status_code=202, response_model=InvoiceAccepted)
def upload_invoice(
    db: Db,
    settings: CurrentSettings,
    principal: Ready,
    _: Csrf,
    file: Annotated[UploadFile, File()],
) -> InvoiceAccepted:
    """Store one invoice file and queue extraction.

    A workflow status or role sent with the form is ignored. The stored
    status is always `UPLOADED` until a worker claims the job.

    Args:
        db: MongoDB database.
        settings: Private storage location.
        principal: Signed-in clerk or administrator.
        _: CSRF check.
        file: Multipart upload. The browser type is not trusted.

    Returns:
        The new invoice id, its status, and the file hash.
    """
    stored = receive_invoice(db, settings, principal.user, file.filename, file.file)
    return InvoiceAccepted(
        id=stored.id,
        workflow_status="UPLOADED",
        job_status="queued",
        sha256=stored.sha256,
    )


@router.get("", response_model=InvoiceListResponse)
def list_visible_invoices(
    db: Db,
    principal: Ready,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    scope: Annotated[Literal["all", "approved", "pending_approval", "open"], Query()] = "all",
    number: Annotated[str, Query(max_length=80)] = "",
) -> InvoiceListResponse:
    """List invoices inside the caller's scope.

    Args:
        db: MongoDB database.
        principal: Signed-in clerk or administrator.
        limit: Page size. The server rejects a size above 100.
        offset: Number of visible invoices to skip.
        scope: `approved` is the clerk archive. `pending_approval` is the
            approver queue. `open` hides approved invoices. A clerk is still
            limited to invoices they uploaded.
        number: Invoice-number text. Blank returns the whole scope.

    Returns:
        One page and the total visible to this account.
    """
    page = list_invoices(
        db,
        principal.user,
        limit=limit,
        offset=offset,
        scope=scope,
        number=number,
    )
    return InvoiceListResponse(
        items=[InvoicePublic.model_validate(item) for item in page.items],
        limit=page.limit,
        offset=page.offset,
        total=page.total,
    )


@router.get("/{invoice_id}/history")
def read_history(invoice_id: UUID, db: Db, principal: Ready) -> dict[str, object]:
    """Return the stored history for one visible invoice.

    Args:
        invoice_id: Invoice identifier from the client.
        db: MongoDB database.
        principal: Signed-in clerk or administrator.

    Returns:
        Chronological sentences. A clerk cannot read another clerk's invoice.
    """
    return invoice_history(db, principal.user, invoice_id)


@router.get("/{invoice_id}", response_model=InvoicePublic)
def read_invoice(invoice_id: UUID, db: Db, principal: Ready) -> InvoicePublic:
    """Return one invoice the caller is allowed to see.

    Args:
        invoice_id: Invoice identifier from the client.
        db: MongoDB database.
        principal: Signed-in clerk or administrator.

    Returns:
        The public invoice. Another clerk's invoice is not found.
    """
    return InvoicePublic.model_validate(get_invoice(db, principal.user, invoice_id))


@router.delete("/{invoice_id}", status_code=204)
def remove_invoice(
    invoice_id: UUID,
    db: Db,
    settings: CurrentSettings,
    principal: Ready,
    _: Csrf,
) -> Response:
    """Delete an invoice the caller can open, unless it is approved.

    Args:
        invoice_id: Invoice identifier from the client.
        db: MongoDB database.
        settings: Private storage location.
        principal: Signed-in clerk or administrator.
        _: CSRF check.

    Returns:
        An empty 204 response. An approved invoice is refused.
    """
    delete_invoice(db, settings, principal.user, invoice_id)
    return Response(status_code=204)


@router.get("/{invoice_id}/document")
def download_original(
    invoice_id: UUID, db: Db, settings: CurrentSettings, principal: Ready
) -> Response:
    """Return the original file so the review page can show it.

    Args:
        invoice_id: Invoice identifier from the client.
        db: MongoDB database.
        settings: Private storage location.
        principal: Signed-in clerk or administrator.

    Returns:
        The stored bytes with the detected content type.
    """
    document = download_invoice(db, settings, principal.user, invoice_id)
    filename = document.filename.replace('"', "")
    return Response(
        content=document.content,
        media_type=document.mime_type,
        headers={
            "Content-Disposition": f'inline; filename="{filename}"',
        },
    )


@router.get("/{invoice_id}/pages/{page_number}")
def read_invoice_page(
    invoice_id: UUID,
    page_number: int,
    db: Db,
    settings: CurrentSettings,
    principal: Ready,
) -> Response:
    """Return one invoice page as an image.

    Args:
        invoice_id: Invoice identifier from the client.
        page_number: Page number starting at 1.
        db: MongoDB database.
        settings: Private storage location.
        principal: Signed-in clerk or administrator.

    Returns:
        A PNG of a PDF page, or the original image.
    """
    content, media_type = preview_invoice_page(
        db, settings, principal.user, invoice_id, page_number
    )
    return Response(content=content, media_type=media_type)


@router.get("/{invoice_id}/processing", response_model=ProcessingStatusResponse)
def read_processing(invoice_id: UUID, db: Db, principal: Ready) -> ProcessingStatusResponse:
    """Return the extraction status for an invoice the caller may see.

    Args:
        invoice_id: Invoice identifier from the client.
        db: MongoDB database.
        principal: Signed-in clerk or administrator.

    Returns:
        The job status. A mock result has demonstration_data set.
    """
    return ProcessingStatusResponse.model_validate(
        processing_status(db, principal.user, invoice_id)
    )


@router.post("/{invoice_id}/processing/retry", response_model=ProcessingStatusResponse)
def retry_processing(
    invoice_id: UUID,
    db: Db,
    principal: Ready,
    _: Csrf,
) -> ProcessingStatusResponse:
    """Queue another extraction attempt.

    Args:
        invoice_id: Invoice identifier from the client.
        db: MongoDB database.
        principal: Signed-in clerk or administrator.
        _: CSRF check.

    Returns:
        The status after the job is queued.
    """
    try:
        status = requeue_invoice(db, principal.user, invoice_id)
    except RetryRejected as exc:
        raise RetryNotAllowed() from exc
    return ProcessingStatusResponse.model_validate(status)
