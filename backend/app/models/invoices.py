"""Invoice collection names.

Upload stores an invoice, its document record, and a queued job. Approval
and extraction are not implemented here. The indexes for approved identity,
current extraction, and document storage are created with the database
connection.
"""

INVOICE_COLLECTIONS = (
    "invoices",
    "invoice_documents",
    "invoice_line_items",
    "extraction_results",
    "validation_results",
    "approval_records",
    "duplicate_matches",
    "processing_jobs",
)
