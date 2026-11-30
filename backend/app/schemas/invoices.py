"""Public invoice payloads.

Storage keys and filesystem paths are not fields. A client cannot supply
workflow status, validation status, or a role on these responses.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class InvoicePublic(BaseModel):
    """One invoice the caller is allowed to see."""

    model_config = ConfigDict(from_attributes=True)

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


class InvoiceListResponse(BaseModel):
    """A server-paged list. The total counts only invoices in the caller's scope."""

    items: list[InvoicePublic]
    limit: int
    offset: int
    total: int


class ProcessingStatusResponse(BaseModel):
    """Processing state. Demonstration data is labelled and is not a model result."""

    model_config = ConfigDict(from_attributes=True)

    invoice_id: UUID
    workflow_status: str
    job_status: str | None
    error_code: str | None
    attempt_count: int
    retryable: bool
    provider: str | None
    demonstration_data: bool
    reused_file: bool = False
    invoice_number_raw: str | None
    currency: str | None
    grand_total: str | None


class InvoiceAccepted(BaseModel):
    """The result of a stored upload. Extraction has not started."""

    id: UUID
    workflow_status: Literal["UPLOADED"]
    job_status: Literal["queued"]
    sha256: str = Field(description="Hex digest of the stored bytes.")
