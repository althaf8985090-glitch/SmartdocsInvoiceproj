"""Corrections, checks, and approval decisions.

The route reads the session and calls the workflow service. It does not
trust a validation status sent by the browser.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.deps import Csrf, Db, Ready
from app.services.invoices.fields import list_review_fields
from app.services.invoices.workflow import (
    acknowledge_warning,
    correct_invoice,
    decide_invoice,
    proceed_despite_duplicate,
    resolve_duplicate,
    submit_invoice,
    visible_duplicates,
)
from app.services.validation.engine import list_findings, refresh_review_checks

router = APIRouter(prefix="/invoices", tags=["review"])


class CorrectionBody(BaseModel):
    """Reviewed fields changed by the uploader."""

    version: int = Field(ge=1)
    reason: str
    fields: dict[str, str]


class ReasonBody(BaseModel):
    """A version and the reason for a review action."""

    version: int = Field(ge=1)
    reason: str = ""
    rule_code: str = ""
    resolution: str = ""


class DecisionBody(BaseModel):
    """An approval decision. The role in this body is ignored."""

    version: int = Field(ge=1)
    decision: str
    reason: str = ""
    role: str | None = None


@router.get("/{invoice_id}/fields")
def read_fields(invoice_id: UUID, db: Db, principal: Ready) -> dict[str, object]:
    """Return reviewed fields and the badge each stored check produced.

    Args:
        invoice_id: Invoice identifier.
        db: MongoDB database.
        principal: Signed-in account.

    Returns:
        Field rows. A verified badge is not an approval.
    """
    return list_review_fields(db, principal.user, invoice_id)


@router.get("/{invoice_id}/findings")
def read_findings(invoice_id: UUID, db: Db, principal: Ready) -> dict[str, object]:
    """Return the open checks for an invoice the caller may see.

    Args:
        invoice_id: Invoice identifier.
        db: MongoDB database.
        principal: Signed-in account.

    Returns:
        Findings. They do not include another clerk's invoice contents.
    """
    from app.services.invoices.workflow import _scoped_invoice

    _scoped_invoice(db, principal.user, invoice_id)
    refresh_review_checks(db, invoice_id)
    rows = list_findings(db, invoice_id)
    return {
        "items": [
            {
                "rule_code": row.get("rule_code"),
                "severity": row.get("severity"),
                "field_name": row.get("field_name"),
                "message": row.get("message"),
                "expected_value": row.get("expected_value"),
                "actual_value": row.get("actual_value"),
                "resolution_status": row.get("resolution_status"),
            }
            for row in rows
        ]
    }


@router.get("/{invoice_id}/duplicates")
def read_duplicates(invoice_id: UUID, db: Db, principal: Ready) -> dict[str, object]:
    """Return duplicate hints inside the caller's privacy scope.

    Args:
        invoice_id: Invoice identifier.
        db: MongoDB database.
        principal: Signed-in account.

    Returns:
        Match hints. A clerk does not see another employee's invoice.
    """
    return {"items": visible_duplicates(db, principal.user, invoice_id)}


@router.post("/{invoice_id}/corrections")
def correct(
    invoice_id: UUID, body: CorrectionBody, db: Db, principal: Ready, _: Csrf
) -> dict[str, object]:
    """Correct reviewed fields and run the rules again.

    Args:
        invoice_id: Invoice identifier.
        body: Version, reason, and fields. A role is not accepted.
        db: MongoDB database.
        principal: Signed-in uploader.
        _: CSRF check.

    Returns:
        The new version and validation status.
    """
    return correct_invoice(
        db,
        principal.user,
        invoice_id,
        version=body.version,
        reason=body.reason,
        fields=body.fields,
    )


@router.post("/{invoice_id}/acknowledgements")
def acknowledge(
    invoice_id: UUID, body: ReasonBody, db: Db, principal: Ready, _: Csrf
) -> dict[str, str]:
    """Acknowledge one warning.

    Args:
        invoice_id: Invoice identifier.
        body: Version, rule code, and reason.
        db: MongoDB database.
        principal: Signed-in uploader.
        _: CSRF check.

    Returns:
        The validation status.
    """
    status = acknowledge_warning(
        db,
        principal.user,
        invoice_id,
        version=body.version,
        rule_code=body.rule_code,
        reason=body.reason,
    )
    return {"validation_status": status}


@router.post("/{invoice_id}/duplicates/{match_id}")
def resolve(
    invoice_id: UUID,
    match_id: UUID,
    body: ReasonBody,
    db: Db,
    principal: Ready,
    _: Csrf,
) -> dict[str, str]:
    """Resolve one duplicate hint.

    Args:
        invoice_id: Invoice identifier.
        match_id: Duplicate match identifier.
        body: Version, resolution, and reason.
        db: MongoDB database.
        principal: Signed-in uploader.
        _: CSRF check.

    Returns:
        The validation status.
    """
    status = resolve_duplicate(
        db,
        principal.user,
        invoice_id,
        version=body.version,
        match_id=match_id,
        resolution=body.resolution,
        reason=body.reason,
    )
    return {"validation_status": status}


@router.post("/{invoice_id}/duplicates/{match_id}/proceed")
def proceed(
    invoice_id: UUID,
    match_id: UUID,
    body: ReasonBody,
    db: Db,
    principal: Ready,
    _: Csrf,
) -> dict[str, str]:
    """Record Proceed anyway for one visible duplicate.

    Args:
        invoice_id: Invoice identifier.
        match_id: Duplicate match identifier.
        body: Version the caller reviewed. The reason is set by the service.
        db: MongoDB database.
        principal: Uploader, or an administrator who can open the invoice.
        _: CSRF check.

    Returns:
        The validation status.
    """
    status = proceed_despite_duplicate(
        db,
        principal.user,
        invoice_id,
        version=body.version,
        match_id=match_id,
    )
    return {"validation_status": status}


@router.post("/{invoice_id}/submit")
def submit(invoice_id: UUID, body: ReasonBody, db: Db, principal: Ready, _: Csrf) -> dict[str, str]:
    """Submit an invoice whose checks are clear.

    Args:
        invoice_id: Invoice identifier.
        body: Version the caller reviewed.
        db: MongoDB database.
        principal: Signed-in uploader.
        _: CSRF check.

    Returns:
        The workflow status.
    """
    status = submit_invoice(db, principal.user, invoice_id, version=body.version)
    return {"workflow_status": status}


@router.post("/{invoice_id}/decision")
def decide(
    invoice_id: UUID, body: DecisionBody, db: Db, principal: Ready, _: Csrf
) -> dict[str, str]:
    """Approve, reject, or return an invoice.

    The role field on the body is ignored. The session decides the role.

    Args:
        invoice_id: Invoice identifier.
        body: Version, decision, and reason.
        db: MongoDB database.
        principal: Signed-in administrator.
        _: CSRF check.

    Returns:
        The workflow status.
    """
    del body.role
    status = decide_invoice(
        db,
        principal.user,
        invoice_id,
        version=body.version,
        decision=body.decision,
        reason=body.reason,
    )
    return {"workflow_status": status}
