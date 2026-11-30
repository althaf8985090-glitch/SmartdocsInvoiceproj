"""Allowed values stored in status columns."""

from __future__ import annotations

WORKFLOW_STATUSES = (
    "UPLOADED",
    "PROCESSING",
    "PROCESSING_FAILED",
    "PENDING_REVIEW",
    "PENDING_APPROVAL",
    "RETURNED_FOR_CORRECTION",
    "APPROVED",
    "REJECTED",
)

VALIDATION_STATUSES = (
    "NOT_VALIDATED",
    "BLOCKED",
    "NEEDS_REVIEW",
    "SAFE_TO_APPROVE",
)

USER_ROLES = ("clerk", "admin")

PURCHASE_ORDER_STATUSES = ("open", "closed", "cancelled")

DOCUMENT_ASSESSMENTS = ("unknown", "invoice", "not_invoice", "unreadable")

TAX_TREATMENTS = ("unknown", "exclusive", "inclusive")

EXTRACTION_PROVIDERS = ("local", "gemini", "mock")

EXTRACTION_STATUSES = ("succeeded", "failed")

VALIDATION_SEVERITIES = ("INFORMATION", "WARNING", "BLOCKING")

RESOLUTION_STATUSES = ("open", "acknowledged", "resolved", "superseded")

APPROVAL_DECISIONS = ("approved", "rejected", "returned")

DUPLICATE_METHODS = ("exact_file", "invoice_identity", "potential_composite")

DUPLICATE_RESOLUTIONS = ("potential", "confirmed_duplicate", "confirmed_distinct")

JOB_STATUSES = ("queued", "running", "succeeded", "failed")

ACTOR_TYPES = ("user", "system")
