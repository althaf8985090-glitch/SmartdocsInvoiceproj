"""Reviewed-invoice transitions.

The uploader cannot approve, reject, or return the invoice. Approval reloads
the row, checks the version, runs the rules again, and only then commits.
Client-supplied validation status is ignored.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from uuid import UUID

from bson.decimal128 import Decimal128
from pymongo.errors import DuplicateKeyError

from app.core.config import Settings
from app.core.database import AppDatabase, unit_of_work
from app.core.ids import uuid7
from app.core.money import money_from_bson
from app.core.normalise import normalise_invoice_number
from app.models.identity import User
from app.services.audit import record_audit
from app.services.documents.store import (
    DocumentStoreError,
    assert_private_storage,
    delete_document,
)
from app.services.errors import (
    InvoiceLocked,
    InvoiceNotFound,
    PermissionDenied,
    StaleVersion,
    TransitionRejected,
    UploadNotConfigured,
)
from app.services.invoices.fill import _LINE_COLUMNS, _line_parts, resolve_clerk_actions
from app.services.purchase_orders import normalised_reference, purchase_order_uses
from app.services.safeguards import SafeguardError, reject_self_approval
from app.services.validation.engine import amount_or_none, write_validation
from app.services.validation.rules import parse_invoice_date

_EDITABLE = {
    "PENDING_REVIEW",
    "RETURNED_FOR_CORRECTION",
}
_AMOUNT_FIELDS = {
    "subtotal",
    "discount_amount",
    "additional_charges",
    "taxable_amount",
    "cgst_amount",
    "sgst_amount",
    "igst_amount",
    "tax_total",
    "grand_total",
}
_TEXT_FIELDS = {
    "supplier_name_reviewed",
    "supplier_tax_number_reviewed",
    "supplier_address",
    "supplier_state",
    "supplier_phone",
    "supplier_email",
    "customer_name",
    "customer_billing_address",
    "customer_shipping_address",
    "customer_gstin",
    "customer_state",
    "invoice_number_raw",
    "invoice_date_raw",
    "invoice_type",
    "due_date",
    "place_of_supply",
    "reverse_charge",
    "currency",
    "po_reference_raw",
    "tax_treatment",
    "amount_in_words",
    "payment_terms",
    "payment_status",
    "payment_method",
}
_CONFIRM_FIELDS = {
    "supplier_name_reviewed": "supplier_name",
    "supplier_tax_number_reviewed": "supplier_tax_number",
    "invoice_number_raw": "invoice_number_raw",
    "invoice_date_raw": "invoice_date_raw",
    "currency": "currency",
    "subtotal": "subtotal",
    "tax_total": "tax_total",
    "cgst_amount": "tax_total",
    "sgst_amount": "tax_total",
    "igst_amount": "tax_total",
    "grand_total": "grand_total",
}
_LINE_AMOUNT_SUFFIXES = frozenset(
    {"quantity", "rate", "discount", "taxable", "gst_rate", "gst", "cgst", "sgst", "igst", "total"}
)


def correct_invoice(
    database: AppDatabase,
    user: User,
    invoice_id: UUID,
    *,
    version: int,
    reason: str,
    fields: dict[str, str],
) -> dict[str, object]:
    """Apply a clerk correction and revalidate.

    Args:
        database: MongoDB database.
        user: Signed-in uploader.
        invoice_id: Invoice being corrected.
        version: Version the caller reviewed.
        reason: Why the values changed.
        fields: Reviewed fields and their new text values.

    Returns:
        The new version and validation status.

    Raises:
        InvoiceNotFound: The invoice is outside the caller's scope.
        InvoiceLocked: The invoice is approved.
        StaleVersion: The version does not match.
        TransitionRejected: The state or the reason does not allow the edit.
    """
    if not reason.strip():
        raise TransitionRejected("A correction needs a reason.")
    with unit_of_work(database):
        row = _editable_row(database, user, invoice_id, version)
        line_rows = list(
            database.invoice_line_items.find({"invoice_id": str(invoice_id), "removed_at": None})
        )
        fields, labels, absences = resolve_clerk_actions(row, line_rows, fields)
        updates, audits = _changes(row, fields)
        _reject_reused_purchase_order(database, invoice_id, updates)
        _replace_lines(database, invoice_id, fields, audits)
        audits = [
            (name, old, labels.get(name, new or ""))
            for name, old, new in audits
            if not _same_value(old, labels.get(name, new or ""))
        ]
        updates["accepted_absences"] = absences
        _confirm_fields(row, fields, updates)
        new_version = int(row.get("version", 1)) + 1
        now = datetime.now(UTC)
        updates["version"] = new_version
        updates["updated_at"] = now
        if "invoice_number_raw" in updates:
            updates["invoice_number_normalised"] = normalise_invoice_number(
                str(updates["invoice_number_raw"])
            )
        database.invoices.update_one({"_id": str(invoice_id)}, {"$set": updates})
        saved_at = datetime.now(UTC)
        for index, (field_name, old_value, new_value) in enumerate(audits):
            record_audit(
                database,
                actor_user_id=user.id,
                actor_type="user",
                entity_type="invoice",
                entity_id=invoice_id,
                action="invoice.corrected",
                field_name=field_name,
                old_value=old_value,
                new_value=new_value,
                reason=reason.strip(),
                invoice_id=invoice_id,
                created_at=saved_at + timedelta(milliseconds=index),
            )
        status = write_validation(database, invoice_id)
    return {"version": new_version, "validation_status": status}


def acknowledge_warning(
    database: AppDatabase,
    user: User,
    invoice_id: UUID,
    *,
    version: int,
    rule_code: str,
    reason: str,
) -> str:
    """Acknowledge one warning. A blocking rule cannot be acknowledged.

    Args:
        database: MongoDB database.
        user: Signed-in uploader.
        invoice_id: Invoice being reviewed.
        version: Version the caller reviewed.
        rule_code: Finding to acknowledge.
        reason: Why the warning can remain.

    Returns:
        The validation status after the acknowledgement.

    Raises:
        TransitionRejected: The finding is missing, blocking, or the reason is empty.
    """
    if not reason.strip():
        raise TransitionRejected("An acknowledgement needs a reason.")
    with unit_of_work(database):
        _editable_row(database, user, invoice_id, version)
        finding = database.validation_results.find_one(
            {
                "invoice_id": str(invoice_id),
                "rule_code": rule_code,
                "resolution_status": "open",
            }
        )
        if finding is None:
            raise TransitionRejected("That warning is not open.")
        if finding.get("severity") == "BLOCKING":
            raise TransitionRejected("A blocking check cannot be acknowledged.")
        database.validation_results.update_one(
            {"_id": finding["_id"]},
            {
                "$set": {
                    "resolution_status": "acknowledged",
                    "acknowledgement_reason": reason.strip(),
                    "acknowledged_by": str(user.id),
                }
            },
        )
        record_audit(
            database,
            actor_user_id=user.id,
            actor_type="user",
            entity_type="invoice",
            entity_id=invoice_id,
            action="validation.acknowledged",
            field_name=rule_code,
            reason=reason.strip(),
            invoice_id=invoice_id,
        )
        return _status_from_open(database, invoice_id)


def resolve_duplicate(
    database: AppDatabase,
    user: User,
    invoice_id: UUID,
    *,
    version: int,
    match_id: UUID,
    resolution: str,
    reason: str,
) -> str:
    """Mark a potential duplicate distinct or confirmed.

    An exact or identity match that is already approved, or waiting for
    approval, cannot be waved through as distinct.

    Args:
        database: MongoDB database.
        user: Signed-in reviewer. A clerk cannot receive the other invoice.
        invoice_id: Invoice under review.
        version: Version the caller reviewed.
        match_id: Duplicate match document.
        resolution: confirmed_distinct or confirmed_duplicate.
        reason: Why that decision was made.

    Returns:
        The validation status after the rules run again.
    """
    if resolution not in {"confirmed_distinct", "confirmed_duplicate"} or not reason.strip():
        raise TransitionRejected("Choose distinct or duplicate, and give a reason.")
    with unit_of_work(database):
        _editable_row(database, user, invoice_id, version)
        match = database.duplicate_matches.find_one(
            {"_id": str(match_id), "invoice_id": str(invoice_id)}
        )
        if match is None:
            raise InvoiceNotFound()
        if resolution == "confirmed_distinct" and match.get("blocking") is True:
            raise TransitionRejected("That match cannot be approved as a different invoice.")
        database.duplicate_matches.update_one(
            {"_id": str(match_id)},
            {
                "$set": {
                    "resolution_status": resolution,
                    "resolution_reason": reason.strip(),
                    "resolved_by": str(user.id),
                }
            },
        )
        record_audit(
            database,
            actor_user_id=user.id,
            actor_type="user",
            entity_type="duplicate_match",
            entity_id=match_id,
            action="duplicate.resolved",
            new_value=resolution,
            reason=reason.strip(),
            invoice_id=invoice_id,
        )
        return write_validation(database, invoice_id)


def proceed_despite_duplicate(
    database: AppDatabase,
    user: User,
    invoice_id: UUID,
    *,
    version: int,
    match_id: UUID,
) -> str:
    """Record Proceed anyway for one duplicate the caller can see.

    The reason is fixed so the browser cannot supply a clearance. A match
    that is already approved, or waiting for approval, stays blocked.


    Args:
        database: MongoDB database.
        user: The uploader, or an administrator who can open the invoice.
        invoice_id: Invoice under review.
        version: Version the caller reviewed.
        match_id: Duplicate match document.

    Returns:
        The validation status after the rules run again.

    Raises:
        InvoiceNotFound: The invoice or match is outside the caller's scope.
        InvoiceLocked: The invoice is approved.
        StaleVersion: The invoice changed after the page was opened.
        TransitionRejected: The match cannot be treated as a different invoice.
    """
    with unit_of_work(database):
        row = _scoped_invoice(database, user, invoice_id)
        if str(row.get("workflow_status")) == "APPROVED":
            raise InvoiceLocked()
        if int(row.get("version", 1)) != version:
            raise StaleVersion()
        match = database.duplicate_matches.find_one(
            {"_id": str(match_id), "invoice_id": str(invoice_id)}
        )
        if match is None:
            raise InvoiceNotFound()
        if match.get("blocking") is True or match.get("resolution_status") == "confirmed_duplicate":
            raise TransitionRejected("That match cannot be approved as a different invoice.")
        if match.get("resolution_status") != "confirmed_distinct":
            database.duplicate_matches.update_one(
                {"_id": str(match_id)},
                {
                    "$set": {
                        "resolution_status": "confirmed_distinct",
                        "resolution_reason": "Proceed anyway",
                        "resolved_by": str(user.id),
                    }
                },
            )
            record_audit(
                database,
                actor_user_id=user.id,
                actor_type="user",
                entity_type="duplicate_match",
                entity_id=match_id,
                action="duplicate.proceeded",
                new_value="confirmed_distinct",
                reason="Proceed anyway",
                invoice_id=invoice_id,
            )
        return write_validation(database, invoice_id)


def submit_invoice(database: AppDatabase, user: User, invoice_id: UUID, *, version: int) -> str:
    """Send an eligible invoice for approval.

    Args:
        database: MongoDB database.
        user: The uploader.
        invoice_id: Invoice to submit.
        version: Version the caller reviewed.

    Returns:
        The workflow status, which is PENDING_APPROVAL.
    """
    with unit_of_work(database):
        row = _editable_row(database, user, invoice_id, version)
        status = write_validation(database, invoice_id)
        if status != "SAFE_TO_APPROVE":
            raise TransitionRejected("Resolve the open checks before submitting.")
        _require_open_warnings_cleared(database, invoice_id)
        now = datetime.now(UTC)
        database.invoices.update_one(
            {"_id": str(invoice_id), "version": int(row["version"])},
            {"$set": {"workflow_status": "PENDING_APPROVAL", "updated_at": now}},
        )
        record_audit(
            database,
            actor_user_id=user.id,
            actor_type="user",
            entity_type="invoice",
            entity_id=invoice_id,
            action="invoice.submitted",
            invoice_id=invoice_id,
        )
    return "PENDING_APPROVAL"


def decide_invoice(
    database: AppDatabase,
    user: User,
    invoice_id: UUID,
    *,
    version: int,
    decision: str,
    reason: str,
) -> str:
    """Approve, reject, or return an invoice the caller did not upload.

    Args:
        database: MongoDB database.
        user: An administrator.
        invoice_id: Invoice being decided.
        version: Version the caller reviewed.
        decision: approved, rejected, or returned.
        reason: Required for rejection and return. An approval does not need one.


    Returns:
        The new workflow status.
    """
    if user.role != "admin":
        raise PermissionDenied()
    if decision not in {"approved", "rejected", "returned"}:
        raise TransitionRejected("Choose approve, reject, or return.")
    with unit_of_work(database):
        row = database.invoices.find_one({"_id": str(invoice_id)})
        if row is None:
            raise InvoiceNotFound()
        if int(row.get("version", 1)) != version:
            raise StaleVersion()
        if str(row.get("workflow_status")) != "PENDING_APPROVAL":
            raise TransitionRejected("Only an invoice waiting for approval can be decided.")
        try:
            reject_self_approval(user.id, UUID(str(row["uploaded_by"])))
        except SafeguardError as exc:
            raise PermissionDenied() from exc
        if decision == "approved":
            return _approve(database, user, invoice_id, row, reason)
        if not reason.strip():
            raise TransitionRejected("A rejection or return needs a reason.")
        status = "REJECTED" if decision == "rejected" else "RETURNED_FOR_CORRECTION"
        _record_decision(database, user, invoice_id, version, decision, reason, status)
        return status


def delete_invoice(
    database: AppDatabase,
    settings: Settings,
    user: User,
    invoice_id: UUID,
) -> None:
    """Delete an invoice that has not been approved.

    A clerk can delete only an invoice they uploaded. An administrator can
    delete any unapproved invoice.
    The audit row is written and kept.

    Args:
        database: MongoDB database.
        settings: Private storage location for the original file.
        user: Signed-in clerk or administrator.
        invoice_id: Invoice to remove.

    Raises:
        InvoiceNotFound: The invoice is missing or outside the caller's scope.
        InvoiceLocked: The invoice is approved.
        UploadNotConfigured: Private storage is not available.
    """
    try:
        root = assert_private_storage(settings.storage_path)
    except DocumentStoreError as exc:
        raise UploadNotConfigured() from exc
    storage_key = ""
    with unit_of_work(database):
        row = _scoped_invoice(database, user, invoice_id)
        if str(row.get("workflow_status")) == "APPROVED":
            raise InvoiceLocked()
        document = database.invoice_documents.find_one({"invoice_id": str(invoice_id)})
        if document is not None:
            storage_key = str(document.get("storage_key") or "")
        removed = database.invoices.delete_one(
            {"_id": str(invoice_id), "workflow_status": {"$ne": "APPROVED"}}
        )
        if removed.deleted_count != 1:
            current = database.invoices.find_one({"_id": str(invoice_id)})
            if current is not None and str(current.get("workflow_status")) == "APPROVED":
                raise InvoiceLocked()
            raise InvoiceNotFound()
        _delete_invoice_children(database, invoice_id)
        record_audit(
            database,
            actor_user_id=user.id,
            actor_type="user",
            entity_type="invoice",
            entity_id=invoice_id,
            action="invoice.deleted",
            field_name="workflow_status",
            old_value=str(row.get("workflow_status")),
            new_value=_deletion_label(row, document),
            invoice_id=invoice_id,
        )
    if storage_key:
        delete_document(root, storage_key)


def visible_duplicates(
    database: AppDatabase, user: User, invoice_id: UUID
) -> list[dict[str, object | None]]:
    """Return duplicate hints the caller is allowed to see.

    A clerk does not receive another employee's invoice id or contents.

    Args:
        database: MongoDB database.
        user: Signed-in account.
        invoice_id: Invoice under review.

    Returns:
        Match rows. Clerk rows for another uploader omit the other invoice.
    """
    row = _scoped_invoice(database, user, invoice_id)
    matches = list(database.duplicate_matches.find({"invoice_id": str(invoice_id)}))
    visible = []
    for match in matches:
        other = database.invoices.find_one({"_id": match.get("matched_invoice_id")})
        own = other is not None and str(other.get("uploaded_by")) == str(user.id)
        reveal = user.role == "admin" or own
        visible.append(
            {
                "id": str(match["_id"]),
                "method": match.get("method"),
                "resolution_status": match.get("resolution_status"),
                "blocking": bool(match.get("blocking")),
                "matched_invoice_id": str(match.get("matched_invoice_id")) if reveal else None,
                "matched_invoice_number": other.get("invoice_number_raw") if reveal else None,
            }
        )
    del row
    return visible


def _approve(
    database: AppDatabase,
    user: User,
    invoice_id: UUID,
    row: dict[str, object],
    reason: str,
) -> str:
    """Revalidate inside the decision and refuse an approval the checks do not allow."""
    status = write_validation(database, invoice_id)
    if status != "SAFE_TO_APPROVE":
        raise TransitionRejected("Approval was refused because the checks are not clear.")
    now = datetime.now(UTC)
    try:
        result = database.invoices.update_one(
            {"_id": str(invoice_id), "version": int(row["version"])},
            {"$set": {"workflow_status": "APPROVED", "updated_at": now}},
        )
    except DuplicateKeyError as exc:
        raise TransitionRejected("This supplier invoice number is already approved.") from exc
    if result.modified_count != 1:
        raise StaleVersion()
    _record_decision(
        database, user, invoice_id, int(row["version"]), "approved", reason, "APPROVED"
    )
    return "APPROVED"


def _record_decision(
    database: AppDatabase,
    user: User,
    invoice_id: UUID,
    version: int,
    decision: str,
    reason: str,
    workflow_status: str,
) -> None:
    """Store the decision, update the invoice status, and write the audit row."""
    now = datetime.now(UTC)
    database.invoices.update_one(
        {"_id": str(invoice_id)},
        {"$set": {"workflow_status": workflow_status, "updated_at": now}},
    )
    database.approval_records.insert_one(
        {
            "_id": str(uuid7()),
            "invoice_id": str(invoice_id),
            "invoice_version": version,
            "actor_id": str(user.id),
            "decision": decision,
            "reason": reason.strip() or None,
            "high_value_acknowledged": bool(reason.strip()),
            "decided_at": now,
        }
    )
    record_audit(
        database,
        actor_user_id=user.id,
        actor_type="user",
        entity_type="invoice",
        entity_id=invoice_id,
        action=f"invoice.{decision}",
        reason=reason.strip() or None,
        invoice_id=invoice_id,
    )


def _status_from_open(database: AppDatabase, invoice_id: UUID) -> str:
    """Set the validation status from the invoice's open findings."""
    open_rows = list(
        database.validation_results.find(
            {"invoice_id": str(invoice_id), "resolution_status": "open"}
        )
    )
    if any(item.get("severity") == "BLOCKING" for item in open_rows):
        status = "BLOCKED"
    elif open_rows:
        status = "NEEDS_REVIEW"
    else:
        status = "SAFE_TO_APPROVE"
    database.invoices.update_one(
        {"_id": str(invoice_id)},
        {"$set": {"validation_status": status, "updated_at": datetime.now(UTC)}},
    )
    return status


def _require_open_warnings_cleared(database: AppDatabase, invoice_id: UUID) -> None:
    """Refuse submission while a warning is still open."""
    open_warning = database.validation_results.find_one(
        {"invoice_id": str(invoice_id), "resolution_status": "open", "severity": "WARNING"}
    )
    if open_warning is not None:
        raise TransitionRejected("Acknowledge the open warnings before submitting.")


def _editable_row(
    database: AppDatabase, user: User, invoice_id: UUID, version: int
) -> dict[str, object]:
    """Load an invoice the uploader can still correct."""
    row = _scoped_invoice(database, user, invoice_id)
    if str(row.get("uploaded_by")) != str(user.id):
        raise PermissionDenied()
    if str(row.get("workflow_status")) == "APPROVED":
        raise InvoiceLocked()
    if str(row.get("workflow_status")) not in _EDITABLE:
        raise TransitionRejected("This invoice cannot be edited in its current state.")
    if int(row.get("version", 1)) != version:
        raise StaleVersion()
    return row


def _delete_invoice_children(database: AppDatabase, invoice_id: UUID) -> None:
    """Remove working records for one invoice. Audit rows are left in place."""
    key = str(invoice_id)
    for name in (
        "invoice_documents",
        "invoice_line_items",
        "extraction_results",
        "validation_results",
        "approval_records",
        "processing_jobs",
    ):
        getattr(database, name).delete_many({"invoice_id": key})
    database.duplicate_matches.delete_many(
        {"$or": [{"invoice_id": key}, {"matched_invoice_id": key}]}
    )


def _deletion_label(row: dict[str, object], document: dict[str, object] | None) -> str | None:
    """Return the invoice number, or the filename, for the deletion audit."""
    number = row.get("invoice_number_raw")
    if isinstance(number, str) and number.strip():
        return number.strip()
    if document is None:
        return None
    filename = document.get("original_filename")
    if isinstance(filename, str) and filename.strip():
        return filename.strip()
    return None


def _scoped_invoice(database: AppDatabase, user: User, invoice_id: UUID) -> dict[str, object]:
    """Load one invoice, limited to the clerk's own uploads."""
    query: dict[str, str] = {"_id": str(invoice_id)}
    if user.role != "admin":
        query["uploaded_by"] = str(user.id)
    row = database.invoices.find_one(query)
    if row is None:
        raise InvoiceNotFound()
    return row


def _reject_reused_purchase_order(
    database: AppDatabase, invoice_id: UUID, updates: dict[str, object]
) -> None:
    """Refuse a purchase order that an earlier invoice already stores.

    Clearing the reference is allowed. The invoice that already stores it can
    save it again.
    """
    if "po_reference_raw" not in updates:
        return
    reference = normalised_reference(updates.get("po_reference_raw"))
    holder = purchase_order_uses(database).get(reference)
    if holder is not None and holder[0] != str(invoice_id):
        raise TransitionRejected("That purchase order is already used.")


def _changes(
    row: dict[str, object], fields: dict[str, str]
) -> tuple[dict[str, object], list[tuple[str, str | None, str]]]:
    """Turn edited header fields into stored updates and audit rows."""
    updates: dict[str, object] = {}
    audits: list[tuple[str, str | None, str]] = []
    for name, value in fields.items():
        if _line_parts(name) is not None:
            continue
        if name == "tax_explicitly_confirmed":
            updates[name] = value == "true"
            audits.append((name, str(bool(row.get(name))).lower(), value))
            continue
        if name == "invoice_date_confirmed":
            if value not in {"true", "false"}:
                raise TransitionRejected("That action is not available for this field.")
            confirmed = value == "true"
            if confirmed:
                raw = str(fields.get("invoice_date_raw") or row.get("invoice_date_raw") or "")
                parsed, _ambiguous = parse_invoice_date(raw, uk_context=True)
                if parsed is None:
                    raise TransitionRejected(
                        "The invoice date could not be confirmed. Enter a day, month, and year."
                    )
            previous = bool(row.get(name))
            if previous != confirmed:
                updates[name] = confirmed
                audits.append(
                    (
                        name,
                        "confirmed" if previous else "not confirmed",
                        "confirmed" if confirmed else "not confirmed",
                    )
                )
            continue
        if name in {
            "tax_total_approved",
            "grand_total_approved",
            "supplier_gstin_approved",
            "customer_gstin_approved",
        }:
            if value not in {"true", "false"}:
                raise TransitionRejected("That action is not available for this field.")
            approved = value == "true"
            previous = bool(row.get(name))
            if previous != approved:
                updates[name] = approved
                audits.append(
                    (
                        name,
                        "approved" if previous else "not approved",
                        "approved" if approved else "not approved",
                    )
                )
            continue
        if name in _AMOUNT_FIELDS:
            try:
                Decimal(value)
            except InvalidOperation as exc:
                raise TransitionRejected("Enter the amount as a decimal number.") from exc
            updates[name] = amount_or_none(value)
        elif name in _TEXT_FIELDS:
            updates[name] = value.strip() or None
        else:
            raise TransitionRejected("That field cannot be corrected.")
        previous = _audit_text(row.get(name))
        if _same_value(previous, value, money=name in _AMOUNT_FIELDS):
            continue
        audits.append((name, previous, value))
    _clear_date_confirmation(row, updates, audits)
    _drop_amount_approval(
        row,
        updates,
        audits,
        "tax_total_approved",
        ("tax_total", "cgst_amount", "sgst_amount", "igst_amount"),
    )
    _drop_amount_approval(
        row,
        updates,
        audits,
        "grand_total_approved",
        ("grand_total", "subtotal", "discount_amount", "additional_charges", "tax_total"),
    )
    _clear_gstin_approval(row, updates, audits)
    if not updates and not any(_line_parts(name) is not None for name in fields):
        raise TransitionRejected("Choose a field to correct.")
    return updates, audits


def _clear_date_confirmation(
    row: dict[str, object],
    updates: dict[str, object],
    audits: list[tuple[str, str | None, str]],
) -> None:
    """Clear an earlier date confirmation when the invoice date changes."""
    if "invoice_date_raw" not in updates or updates.get("invoice_date_confirmed") is True:
        return
    if "invoice_date_confirmed" in updates or not row.get("invoice_date_confirmed"):
        return
    stored = str(row.get("invoice_date_raw") or "")
    if str(updates.get("invoice_date_raw") or "") == stored:
        return
    updates["invoice_date_confirmed"] = False
    audits.append(("invoice_date_confirmed", "confirmed", "not confirmed"))


def _drop_amount_approval(
    row: dict[str, object],
    updates: dict[str, object],
    audits: list[tuple[str, str | None, str]],
    flag: str,
    fields: tuple[str, ...],
) -> None:
    """Clear an earlier amount approval when one of its amounts changes."""
    if updates.get(flag) is True or not row.get(flag):
        return
    if not any(name in updates for name in fields):
        return
    updates[flag] = False
    audits.append((flag, "approved", "not approved"))


def _clear_gstin_approval(
    row: dict[str, object],
    updates: dict[str, object],
    audits: list[tuple[str, str | None, str]],
) -> None:
    """Clear an earlier GSTIN acceptance when that GSTIN changes."""
    pairs = (
        ("supplier_tax_number_reviewed", "supplier_gstin_approved"),
        ("customer_gstin", "customer_gstin_approved"),
    )
    for field, flag in pairs:
        if updates.get(flag) is True or not row.get(flag):
            continue
        if field not in updates:
            continue
        if str(updates.get(field) or "") == str(row.get(field) or ""):
            continue
        updates[flag] = False
        audits.append((flag, "approved", "not approved"))


def _confirm_fields(
    row: dict[str, object], fields: dict[str, str], updates: dict[str, object]
) -> None:
    """Mark saved key fields as confirmed."""
    confirmed = [str(item) for item in row.get("confirmed_fields") or [] if item]
    scores = dict(row.get("field_confidence") or {})
    changed = False
    for name in fields:
        key = _CONFIRM_FIELDS.get(name)
        if _line_parts(name) is not None:
            key = "lines"
        if key is None:
            continue
        if key not in confirmed:
            confirmed.append(key)
        scores[key] = "high"
        changed = True
    if changed:
        updates["confirmed_fields"] = confirmed
        updates["field_confidence"] = scores


def _replace_lines(
    database: AppDatabase,
    invoice_id: UUID,
    fields: dict[str, str],
    audits: list[tuple[str, str | None, str]],
) -> None:
    """Update the reviewed lines the clerk edited. Other lines stay.

    Args:
        database: MongoDB database.
        invoice_id: Invoice being corrected.
        fields: Correction body. Ignored when no line key is present.
        audits: Audit rows for the same correction.
    """
    grouped: dict[int, dict[str, str]] = {}
    for name, value in fields.items():
        parsed = _line_parts(name)
        if parsed is None:
            continue
        number, suffix = parsed
        grouped.setdefault(number, {})[suffix] = value
    for number, changes in grouped.items():
        _write_line(database, invoice_id, number, changes, audits)


def _same_value(old: str | None, new: str, *, money: bool = False) -> bool:
    """Return whether the history would show the same value twice.

    A blank amount and zero are different.
    """
    left = (old or "").strip()
    right = (new or "").strip()
    if left == right:
        return True
    if not money or left == "" or right == "":
        return False
    try:
        return Decimal(left) == Decimal(right)
    except InvalidOperation:
        return False


def _audit_text(value: object) -> str | None:
    """Return one stored field as text for the invoice log.

    A blank value stays blank. A decimal amount is the exact stored string,
    so the history can show what the field was before the edit.
    """
    if value is None or value == "":
        return None
    if isinstance(value, Decimal128):
        return format(money_from_bson(value), "f")
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


def _write_line(
    database: AppDatabase,
    invoice_id: UUID,
    number: int,
    changes: dict[str, str],
    audits: list[tuple[str, str | None, str]],
) -> None:
    """Patch one line, or insert it when the clerk is filling a blank line."""
    current = database.invoice_line_items.find_one(
        {"invoice_id": str(invoice_id), "line_number": number, "removed_at": None}
    )
    stored: dict[str, object] = {}
    for suffix, value in changes.items():
        column = _LINE_COLUMNS[suffix]
        if suffix in _LINE_AMOUNT_SUFFIXES:
            text = value.strip()
            if text:
                try:
                    Decimal(text)
                except InvalidOperation as exc:
                    raise TransitionRejected("Enter the amount as a decimal number.") from exc
            stored[column] = amount_or_none(text)
        else:
            stored[column] = value.strip() or None
        previous = None if current is None else _audit_text(current.get(column))
        if _same_value(previous, value.strip(), money=suffix in _LINE_AMOUNT_SUFFIXES):
            continue
        audits.append((f"line_{number}_{suffix}", previous, value.strip()))
    if current is None:
        database.invoice_line_items.insert_one(
            {
                "_id": str(uuid7()),
                "invoice_id": str(invoice_id),
                "line_number": number,
                "description": None,
                "quantity": None,
                "unit_price": None,
                "line_total": None,
                "removed_at": None,
                **stored,
            }
        )
        return
    database.invoice_line_items.update_one({"_id": current["_id"]}, {"$set": stored})


def currency_groups(amounts: list[tuple[str, Decimal]]) -> dict[str, str]:
    """Sum totals inside each currency and never across currencies.

    Args:
        amounts: Currency code and decimal total pairs.

    Returns:
        One decimal string per currency.
    """
    totals: dict[str, Decimal] = {}
    for currency, amount in amounts:
        totals[currency] = totals.get(currency, Decimal("0")) + amount
    return {currency: format(total, "f") for currency, total in sorted(totals.items())}
