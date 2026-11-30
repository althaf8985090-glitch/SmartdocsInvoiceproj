"""Plain-language history built from stored audit events.

This module only reads stored audit rows.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from uuid import UUID

from app.core.database import AppDatabase
from app.models.identity import User
from app.services.invoices.intake import get_invoice

_INVOICE_VERBS = {
    "invoice.uploaded": "uploaded this invoice",
    "invoice.submitted": "submitted this invoice for approval",
    "invoice.approved": "approved this invoice",
    "invoice.rejected": "rejected this invoice",
    "invoice.returned": "returned this invoice for correction",
    "invoice.corrected": "corrected this invoice",
    "invoice.deleted": "deleted this invoice",
    "extraction.started": "started reading this invoice",
    "extraction.succeeded": "finished reading this invoice",
    "extraction.failed": "could not finish reading this invoice",
    "extraction.requeued": "queued this invoice to be read again",
    "extraction.reused": "copied the fields from an earlier upload of this file",
    "validation.acknowledged": "acknowledged a warning on this invoice",
    "duplicate.resolved": "resolved a duplicate warning on this invoice",
    "duplicate.proceeded": "chose to proceed despite a duplicate",
}
_FIELD_LABELS = {
    "full_name": "name",
    "phone": "phone number",
    "date_of_birth": "date of birth",
    "role": "role",
    "is_active": "activation",
    "email": "email",
    "registered_name": "supplier name",
}


def invoice_history(database: AppDatabase, user: User, invoice_id: UUID) -> dict[str, object]:
    """Return the stored events for one invoice the caller may open.

    A clerk who cannot open the invoice receives the same not-found result as
    a missing invoice. The sentences name the caller as "you" when they
    performed the action.

    Args:
        database: MongoDB database.
        user: Signed-in account.
        invoice_id: Invoice being reviewed.

    Returns:
        Chronological events. The oldest event is first.
    """
    get_invoice(database, user, invoice_id)
    rows = list(
        database.audit_logs.find(
            {
                "$or": [
                    {"invoice_id": str(invoice_id)},
                    {"entity_type": "invoice", "entity_id": str(invoice_id)},
                ]
            }
        )
        .sort([("created_at", 1), ("_id", 1)])
        .limit(200)
    )
    return {"items": _present(database, _collapse_saves(rows), viewer=user, voice="invoice")}


_UPLOAD_ACTIONS = frozenset({"invoice.uploaded"})
_DELETION_ACTIONS = frozenset({"invoice.deleted", "user.deleted"})
_CHANGE_ACTIONS = frozenset(
    {
        "invoice.corrected",
        "user.profile_updated",
        "user.role_changed",
        "supplier.updated",
        "supplier.created",
        "supplier_request.created",
        "customer.created",
        "customer.updated",
        "purchase_order.created",
        "setting.changed",
    }
)
_AUDIT_GROUPS = ("operations", "upload", "changes", "deletion")


def organisation_feed(
    database: AppDatabase,
    *,
    limit: int = 25,
    offset: int = 0,
    group: str = "",
    at: datetime | None = None,
    until: datetime | None = None,
) -> dict[str, object]:
    """Return one page of organisation events for an administrator.

    Args:
        database: MongoDB database.
        limit: Page size. The route bounds this. The newest rows come first.
        offset: How many matching rows to skip.
        group: Empty, or operations, upload, changes, or deletion.
        at: Start of a local day, inclusive.
        until: End of that local day, exclusive. Empty means one day after at.

    Returns:
        The page, the matching total, and a count for each group.
        Passwords and file bytes are not selected.
    """
    time_query = _time_query(at, until)
    query = {**time_query, **_group_query(group)}
    total = database.audit_logs.count_documents(query)
    rows = list(
        database.audit_logs.find(query)
        .sort([("created_at", -1), ("_id", -1)])
        .skip(offset)
        .limit(limit)
    )
    return {
        "items": _present(database, rows, viewer=None, voice="organisation"),
        "total": total,
        "limit": limit,
        "offset": offset,
        "counts": _group_counts(database, time_query),
    }


def invoice_sentence(action: str, actor_name: str, *, viewer_is_actor: bool) -> str:
    """Return one invoice-history sentence.

    Args:
        action: Stored audit action.
        actor_name: Display name of the actor.
        viewer_is_actor: Whether the signed-in person performed the action.

    Returns:
        A sentence such as "You uploaded this invoice."
    """
    verb = _INVOICE_VERBS.get(action)
    if verb is None:
        if viewer_is_actor:
            return "You updated this invoice."
        return f"{actor_name} updated this invoice."
    if action.startswith("extraction."):
        return f"SmartDocs {verb}."
    if viewer_is_actor:
        return f"You {verb}."
    return f"{actor_name} {verb}."


def organisation_sentence(
    action: str,
    actor_name: str,
    *,
    field_name: str | None,
    old_value: str | None,
    new_value: str | None,
) -> str:
    """Return one organisation-feed sentence.

    Args:
        action: Stored audit action.
        actor_name: Display name of the actor.
        field_name: Changed field, when the event is a field change.
        old_value: Previous stored text.
        new_value: New stored text.

    Returns:
        A sentence such as "Ada approved an invoice."
    """
    label = _FIELD_LABELS.get(field_name or "", field_name or "a field")
    phrases = {
        "auth.login_succeeded": f"{actor_name} signed in.",
        "auth.logout": f"{actor_name} signed out.",
        "auth.login_failed": f"{actor_name} tried to sign in and was refused.",
        "user.created": f"{actor_name} created a staff account.",
        "user.deactivated": f"{actor_name} disabled a staff account.",
        "user.activated": f"{actor_name} enabled a staff account.",
        "user.deleted": f"{actor_name} deleted a staff account.",
        "user.role_changed": (
            f"{actor_name} changed a staff role from {old_value or 'unknown'} "
            f"to {new_value or 'unknown'}."
        ),
        "user.password_changed": f"{actor_name} changed their password.",
        "user.password_reset": f"{actor_name} reset a staff password.",
        "user.account_setup": f"{actor_name} finished setting up their account.",
        "user.profile_updated": f"{actor_name} updated their {label}.",
        "invoice.uploaded": f"{actor_name} uploaded an invoice.",
        "invoice.submitted": f"{actor_name} submitted an invoice for approval.",
        "invoice.approved": f"{actor_name} approved an invoice.",
        "invoice.rejected": f"{actor_name} rejected an invoice.",
        "invoice.returned": f"{actor_name} returned an invoice for correction.",
        "invoice.corrected": f"{actor_name} corrected an invoice.",
        "invoice.deleted": (
            f"{actor_name} deleted an invoice ({new_value})."
            if new_value
            else f"{actor_name} deleted an invoice."
        ),
        "supplier.created": f"{actor_name} registered the supplier {new_value or ''}.",
        "supplier_request.created": f"{actor_name} asked for supplier {new_value or ''}.",
        "supplier_request.accepted": (
            f"{actor_name} accepted the supplier request for {new_value or ''}."
        ),
        "supplier_request.dismissed": f"{actor_name} rejected a supplier request.",
        "customer.created": f"{actor_name} registered the customer {new_value or ''}.",
        "customer.updated": f"{actor_name} updated the customer {new_value or ''}.",
        "customer.deactivated": f"{actor_name} deactivated a customer.",
        "customer.activated": f"{actor_name} activated a customer.",
        "purchase_order.created": f"{actor_name} created purchase order {new_value or ''}.",
        "supplier.updated": f"{actor_name} updated the supplier {new_value or ''}.",
        "supplier.deactivated": f"{actor_name} deactivated a supplier.",
        "supplier.activated": f"{actor_name} activated a supplier.",
        "report.exported": f"{actor_name} downloaded the invoice report.",
        "setting.changed": f"{actor_name} changed a setting.",
        "extraction.started": "SmartDocs started reading an invoice.",
        "extraction.succeeded": "SmartDocs finished reading an invoice.",
        "extraction.failed": "SmartDocs could not finish reading an invoice.",
        "extraction.requeued": f"{actor_name} asked for an invoice to be read again.",
        "extraction.reused": "SmartDocs copied the fields from an earlier upload of the same file.",
        "validation.acknowledged": f"{actor_name} acknowledged a warning.",
        "duplicate.resolved": f"{actor_name} resolved a duplicate warning.",
        "duplicate.proceeded": f"{actor_name} chose to proceed despite a duplicate.",
    }
    sentence = phrases.get(action)
    if sentence is not None:
        return " ".join(sentence.split())
    return f"{actor_name} recorded {action.replace('.', ' ')}."


def _present(
    database: AppDatabase,
    rows: list[dict[str, object]],
    *,
    viewer: User | None,
    voice: str,
) -> list[dict[str, object | None]]:
    """Attach actor names and a sentence to each stored event."""
    actor_ids = {
        str(row.get("actor_user_id")) for row in rows if row.get("actor_user_id") not in {None, ""}
    }
    names = _actor_names(database, actor_ids)
    items: list[dict[str, object | None]] = []
    for row in rows:
        actor_id = row.get("actor_user_id")
        if actor_id in {None, ""}:
            actor_name = "SmartDocs"
        else:
            actor_name = names.get(str(actor_id), "A former staff member")
        viewer_is_actor = viewer is not None and str(actor_id) == str(viewer.id)
        action = str(row.get("action") or "")
        field_name = _text(row.get("field_name"))
        old_value = _text(row.get("old_value"))
        new_value = _text(row.get("new_value"))
        changes = _correction_changes(row)
        if voice == "invoice" and action == "invoice.corrected":
            if not changes:
                continue
            field_name = changes[0]["field_name"]
            old_value = changes[0]["old_value"]
            new_value = changes[0]["new_value"]
        if voice == "invoice":
            summary = invoice_sentence(action, actor_name, viewer_is_actor=viewer_is_actor)
        else:
            summary = organisation_sentence(
                action,
                actor_name,
                field_name=field_name,
                old_value=old_value,
                new_value=new_value,
            )
        items.append(
            {
                "id": str(row.get("_id")),
                "action": action,
                "summary": summary,
                "actor_name": actor_name,
                "field_name": field_name,
                "old_value": old_value,
                "new_value": new_value,
                "changes": (
                    changes if action == "invoice.corrected" and voice == "invoice" else None
                ),
                "reason": _text(row.get("reason")),
                "invoice_id": _text(row.get("invoice_id")),
                "created_at": _iso(row.get("created_at")),
            }
        )
    return items


def _collapse_saves(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    """Join the field rows from one save into one history event."""
    collapsed: list[dict[str, object]] = []
    index = 0
    while index < len(rows):
        row = rows[index]
        key = _save_key(row)
        if key is None:
            collapsed.append(row)
            index += 1
            continue
        group = [row]
        index += 1
        while index < len(rows) and _save_key(rows[index]) == key:
            group.append(rows[index])
            index += 1
        if len(group) == 1:
            collapsed.append(row)
            continue
        merged = dict(group[0])
        merged["_changes"] = group
        collapsed.append(merged)
    return collapsed


def _save_key(row: dict[str, object]) -> tuple[str, ...] | None:
    """Return the key that ties field rows from one Save click."""
    if str(row.get("action") or "") != "invoice.corrected":
        return None
    request = row.get("request_id")
    if request:
        return ("request", str(request))
    created = row.get("created_at")
    second = ""
    if isinstance(created, datetime):
        moment = created if created.tzinfo is not None else created.replace(tzinfo=UTC)
        second = moment.astimezone(UTC).replace(microsecond=0).isoformat()
    return ("second", str(row.get("actor_user_id")), _text(row.get("reason")) or "", second)


def _correction_changes(row: dict[str, object]) -> list[dict[str, str | None]]:
    """Return the changed fields for one save, in the order they were stored."""
    sources = row.get("_changes")
    rows = sources if isinstance(sources, list) else [row]
    changes: list[dict[str, str | None]] = []
    for source in rows:
        if not isinstance(source, dict):
            continue
        old_value = _text(source.get("old_value"))
        new_value = _text(source.get("new_value"))
        if _display_same(old_value, new_value):
            continue
        changes.append(
            {
                "field_name": _text(source.get("field_name")),
                "old_value": old_value,
                "new_value": new_value,
            }
        )
    return changes


def _display_same(old: str | None, new: str | None) -> bool:
    """Return whether a stored history row repeats the same value."""
    left = (old or "").strip()
    right = (new or "").strip()
    if left == right:
        return True
    if left == "" or right == "":
        return False
    try:
        return Decimal(left) == Decimal(right)
    except InvalidOperation:
        return False


def _time_query(at: datetime | None, until: datetime | None = None) -> dict[str, object]:
    """Match one local day, or every stored event when no day is chosen."""
    if at is None:
        return {}
    start = _utc(at)
    end = _utc(until) if until is not None else start + timedelta(days=1)
    return {"created_at": {"$gte": start, "$lt": end}}


def _utc(moment: datetime) -> datetime:
    """Return one instant in UTC."""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC)


def _group_query(group: str) -> dict[str, object]:
    """Limit a page to one audit tab. An empty group keeps every action."""
    if group == "upload":
        return {"action": {"$in": sorted(_UPLOAD_ACTIONS)}}
    if group == "deletion":
        return {"action": {"$in": sorted(_DELETION_ACTIONS)}}
    if group == "changes":
        return {"action": {"$in": sorted(_CHANGE_ACTIONS)}}
    if group == "operations":
        known = _UPLOAD_ACTIONS | _DELETION_ACTIONS | _CHANGE_ACTIONS
        return {"action": {"$nin": sorted(known)}}
    return {}


def _group_counts(database: AppDatabase, time_query: dict[str, object]) -> dict[str, int]:
    """Count each tab. A chosen second limits every count to that second."""
    pipeline: list[dict[str, object]] = []
    if time_query:
        pipeline.append({"$match": time_query})
    pipeline.append({"$group": {"_id": "$action", "count": {"$sum": 1}}})
    counts = {name: 0 for name in _AUDIT_GROUPS}
    for row in database.audit_logs.aggregate(pipeline):
        counts[_bucket(str(row.get("_id") or ""))] += int(row.get("count") or 0)
    return counts


def _bucket(action: str) -> str:
    """Place one stored action in the same tab as the audit screen."""
    if action in _UPLOAD_ACTIONS:
        return "upload"
    if action in _DELETION_ACTIONS:
        return "deletion"
    if action in _CHANGE_ACTIONS:
        return "changes"
    return "operations"


def _actor_names(database: AppDatabase, actor_ids: set[str]) -> dict[str, str]:
    """Load display names for the actors on one page of events."""
    if not actor_ids:
        return {}
    found = database.users.find(
        {"_id": {"$in": list(actor_ids)}},
        {"full_name": 1, "email": 1},
    )
    names: dict[str, str] = {}
    for row in found:
        full_name = str(row.get("full_name") or "").strip()
        email = str(row.get("email") or "").strip()
        names[str(row["_id"])] = full_name or email or "A staff member"
    return names


def _text(value: object) -> str | None:
    """Return stored audit text, or None when the field was empty."""
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _iso(value: object) -> str | None:
    """Return an ISO timestamp for a stored clock value."""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value.isoformat()
    if value is None:
        return None
    return str(value)
