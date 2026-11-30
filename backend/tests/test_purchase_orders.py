"""Purchase-order use is the earliest invoice that stores the reference."""

from datetime import UTC, datetime

from app.services.purchase_orders import first_purchase_order_use


def test_the_earliest_invoice_keeps_the_purchase_order() -> None:
    """A later invoice does not take a purchase order."""
    first = datetime(2026, 11, 1, tzinfo=UTC)
    later = datetime(2026, 11, 2, tzinfo=UTC)
    uses = first_purchase_order_use(
        [
            {
                "_id": "later",
                "po_reference_raw": "PO-1002",
                "invoice_number_raw": "200",
                "created_at": later,
            },
            {
                "_id": "first",
                "po_reference_raw": " PO-1002 ",
                "invoice_number_raw": "100",
                "created_at": first,
            },
            {
                "_id": "blank",
                "po_reference_raw": "NA",
                "invoice_number_raw": "300",
                "created_at": first,
            },
        ]
    )
    assert uses["PO-1002"] == ("first", "100")
    assert "NA" not in uses


def test_created_by_uses_the_stored_person_then_the_audit() -> None:
    """The stored creator wins. An older order uses the creation audit."""
    from app.services.purchase_orders import creator_names

    orders = [
        {"_id": "new", "created_by": "ada"},
        {"_id": "old"},
    ]
    audits = [{"entity_id": "old", "actor_user_id": "ben"}]
    users = [
        {"_id": "ada", "full_name": "Ada Okonkwo"},
        {"_id": "ben", "full_name": "Ben Shah"},
    ]
    names = creator_names(orders, audits, users)
    assert names["new"] == "Ada Okonkwo"
    assert names["old"] == "Ben Shah"
