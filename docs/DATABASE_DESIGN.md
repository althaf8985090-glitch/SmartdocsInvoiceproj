# Database design

Status: 29 November 2026. MongoDB is the system of record. The collections below follow the same names and fields as the earlier design. Indexes are created by the application.

Engine: MongoDB. Identifiers are UUID version 7 strings generated in the application. Money is Decimal128 built from `decimal.Decimal`, with at most 19 digits and 4 decimal places. Timestamps are UTC datetimes. Booleans are booleans. Status values are checked by the application before insert. A partial unique index named `uq_invoices_approved_identity` rejects a second approved supplier and invoice number. Self-approval, an immutable uploader, immutable extraction JSON, and append-only audit are repository rules (assumption A-36). MongoDB will not raise if a privileged client bypasses the application.

The application connects with its own MongoDB user in production. The MVP does not create a user that is forbidden from updating `audit_logs`. Append-only audit is an application rule. A database owner can still change documents.

## 1. Entity relationships

```mermaid
erDiagram
  users ||--o{ sessions : has
  users ||--o{ invoices : uploads
  users ||--o{ approval_records : decides
  users ||--o{ audit_logs : performs
  suppliers ||--o{ supplier_aliases : known_as
  suppliers ||--o{ purchase_orders : authorises
  suppliers ||--o{ invoices : matched_to
  purchase_orders ||--o{ invoices : referenced_by
  invoices ||--|| invoice_documents : stores
  invoices ||--o{ invoice_line_items : contains
  invoices ||--o{ extraction_results : extracted_by
  invoices ||--o{ validation_results : checked_by
  invoices ||--o{ approval_records : decided_by
  invoices ||--o{ duplicate_matches : compared_as
  invoices ||--o{ processing_jobs : processed_by
  invoices ||--o{ audit_logs : concerns
```

`duplicate_matches.matched_invoice_id` also references `invoices`. The diagram shows one association so it stays readable.

## 2. Tables

### users

| Column | Type | Notes |
| --- | --- | --- |
| id | uuid | Primary key |
| full_name | text | Empty until the person completes the one-time setup |
| email | citext | Unique, stored lowercase |
| password_hash | text | Argon2id string. Never selected into API schemas |
| role | text | `clerk` or `admin` |
| is_active | boolean | Default true |
| must_change_password | boolean | Set for admin-created and reset passwords |
| account_setup_required | boolean | True only for a newly generated account, then false |
| phone | text | Stored as typed after setup. Null before that |
| date_of_birth | text | `YYYY-MM-DD`. Null before setup. Not a future date |
| created_by | uuid | Nullable self-reference for the bootstrap admin |
| created_at, updated_at | timestamptz | |

Deactivation does not delete the user, because audit and `uploaded_by` reference them.

### sessions

Exists so a login can be revoked without Redis.

| Column | Type | Notes |
| --- | --- | --- |
| id | uuid | Primary key |
| user_id | uuid | Foreign key |
| token_hash | text | SHA-256 of the cookie token. Unique |
| expires_at | timestamptz | Absolute expiry |
| idle_expires_at | timestamptz | Sliding idle expiry |
| revoked_at | timestamptz | Nullable |
| created_at | timestamptz | |

The raw session token is not stored.

### login_attempts

| Column | Type | Notes |
| --- | --- | --- |
| id | uuid | Primary key |
| email | citext | Account identifier supplied at login |
| source_hash | text | Hash of the client address, so raw addresses are not kept longer than needed |
| succeeded | boolean | |
| attempted_at | timestamptz | |

Rate limiting counts recent failures. This is an operational security table, not a financial audit entry. Failed-login audit events still omit passwords.

### suppliers

| Column | Type | Notes |
| --- | --- | --- |
| id | uuid | Primary key |
| registered_name | text | Unique |
| normalised_name | text | Unique. Used for exact match |
| tax_registration_number | text | Nullable. Partial unique index where not null |
| address | text | Nullable |
| state | text | State copied onto an invoice. Not used for matching. Assumption A-69. |
| phone | text | Business phone. Empty is allowed on the master. |
| email | text | Business email. Empty is allowed on the master. |
| po_required | boolean | Supplier-specific PO rule. An administrator turns it on. Assumption A-65. |
| approval_threshold | Decimal128 | Supplier approval limit. An invoice above it cannot be approved. Assumption A-64. |
| threshold_currency | char(3) | Currency of that limit. It is never compared with another currency. |
| is_active | boolean | Inactive suppliers stay on old invoices and cannot be newly matched |
| created_at, updated_at | timestamptz | |

### customers

A customer is the buyer. An administrator creates and edits the row. A referenced customer is deactivated, not deleted. Assumption A-69.

| Column | Type | Notes |
| --- | --- | --- |
| id | uuid | Primary key |
| registered_name | text | Unique after normalisation |
| normalised_name | text | Unique |
| tax_registration_number | text | Nullable GSTIN |
| billing_address | text | |
| shipping_address | text | |
| state | text | |
| is_active | boolean | Inactive customers stay on old invoices and cannot be newly selected |

### supplier_requests

A clerk's ask for a supplier that is not in the master. Creating the request does not create the supplier.

| Column | Type | Notes |
| --- | --- | --- |
| id | uuid | Primary key |
| registered_name | text | |
| tax_registration_number | text | Nullable |
| note | text | |
| requested_by | uuid | The clerk or administrator |
| status | text | `open`, `accepted`, or `dismissed`. Accepted means the supplier was created from the request. Dismissed means the request was rejected. |
| created_at | timestamptz | |

### supplier_aliases

| Column | Type | Notes |
| --- | --- | --- |
| id | uuid | Primary key |
| supplier_id | uuid | Foreign key, cascade delete only because an alias has no meaning without the supplier |
| alias | text | Display form |
| normalised_alias | text | Unique |

### purchase_orders

| Column | Type | Notes |
| --- | --- | --- |
| id | uuid | Primary key |
| po_reference | text | Unique |
| supplier_id | uuid | Foreign key |
| authorised_amount | numeric(19,4) | Non-negative |
| currency | char(3) | ISO code |
| status | text | `open`, `closed`, or `cancelled`. An order used by an invoice stays `open`. The used list is the invoice that stores its reference. Assumption A-108. |
| issued_on | date | |
| expires_on | date | Nullable |
| created_by | uuid | Person who created the order. Nullable on older rows; the creation audit supplies the name. Assumption A-109. |
| created_at, updated_at | timestamptz | |

Historical purchase orders are not deleted after an invoice references them. An order that an invoice stores stays `open` and is listed as used. Assumption A-108.

### invoices

Reviewed working copy. It is not the extraction archive.

| Column | Type | Notes |
| --- | --- | --- |
| id | uuid | Primary key |
| uploaded_by | uuid | Foreign key to users. Immutable after insert |
| supplier_id | uuid | Nullable until a verified match exists |
| supplier_name_reviewed | text | Nullable |
| supplier_tax_number_reviewed | text | Nullable |
| invoice_number_raw | text | Original characters |
| invoice_number_normalised | text | Conservative normalisation, nullable |
| invoice_date_raw | text | Nullable |
| invoice_date | date | Nullable when ambiguous or missing |
| due_date_raw | text | Nullable |
| due_date | date | Nullable |
| currency | char(3) | Nullable until known |
| po_reference_raw | text | Nullable |
| purchase_order_id | uuid | Nullable verified link |
| payment_terms | text | Nullable |
| document_language | text | Nullable |
| document_assessment | text | `unknown`, `invoice`, `not_invoice`, `unreadable` |
| customer_name | text | Nullable |
| billing_address | text | Nullable |
| subtotal | numeric(19,4) | Nullable |
| discount_amount | numeric(19,4) | Nullable, non-negative when present |
| additional_charges | numeric(19,4) | Nullable, non-negative when present |
| tax_total | numeric(19,4) | Nullable |
| tax_explicitly_confirmed | boolean | True only when the document or a clerk confirmed a value, including zero |
| invoice_date_confirmed | boolean | True when the clerk confirmed the day and month of a numeric invoice date |
| tax_total_approved | boolean | True when the clerk approved a total GST that is not the sum of CGST, SGST, and IGST |
| grand_total_approved | boolean | True when the clerk approved a grand total that is not subtotal minus discount plus GST and additional charges |
| supplier_gstin_approved | boolean | True when the clerk accepted a supplier GSTIN that is not 15 characters |
| customer_gstin_approved | boolean | True when the clerk accepted a customer GSTIN that is not 15 characters |
| grand_total | numeric(19,4) | Nullable |
| tax_treatment | text | `unknown`, `exclusive`, or `inclusive` |
| workflow_status | text | See state list in the architecture document |
| validation_status | text | `NOT_VALIDATED`, `BLOCKED`, `NEEDS_REVIEW`, `SAFE_TO_APPROVE` |
| version | integer | Starts at 1. Incremented on reviewed-data changes |
| processing_error_code | text | Nullable machine code, not a stack trace |
| created_at, updated_at | timestamptz | |

`uploaded_by` has no update path in the repository.

Normalised invoice numbers are trimmed, upper-cased, and collapsed for internal whitespace. Hyphens and leading zeros stay, so two different supplier numbers are not merged by an aggressive cleaner.

### invoice_documents

| Column | Type | Notes |
| --- | --- | --- |
| id | uuid | Primary key |
| invoice_id | uuid | Unique foreign key. One document in this MVP |
| original_filename | text | Sanitised display name only |
| storage_key | text | Unique generated key. Not a user path |
| mime_type | text | Detected type |
| size_bytes | bigint | |
| sha256 | char(64) | Hex digest. Indexed, not globally unique, so a duplicate can be stored and investigated |
| page_count | integer | |
| uploaded_at | timestamptz | |

### invoice_line_items

Current reviewed lines.

| Column | Type | Notes |
| --- | --- | --- |
| id | uuid | Primary key |
| invoice_id | uuid | Foreign key |
| line_number | integer | |
| description | text | Nullable until corrected |
| quantity | numeric(19,4) | Nullable |
| unit | text | Nullable |
| unit_price | numeric(19,4) | Nullable |
| discount_amount | numeric(19,4) | Nullable |
| tax_rate | numeric(9,6) | Nullable fraction, for example 0.200000 for 20 percent. Null is not zero |
| tax_amount | numeric(19,4) | Nullable |
| line_total | numeric(19,4) | Nullable |
| removed_at | timestamptz | Soft removal so audit can still point at the row |

A line also stores `hsn_sac`, `taxable_value`, `gst_rate`, `cgst`, `sgst`, `igst`, and `gst_amount`. `gst_amount` is the single GST figure when the invoice prints one GST column. The split columns are filled when those amounts are printed or calculated. Assumption A-70.

### extraction_results

Immutable archive of model output.

| Column | Type | Notes |
| --- | --- | --- |
| id | uuid | Primary key |
| invoice_id | uuid | Foreign key |
| provider | text | `local`, `gemini`, or `mock` |
| model_identifier | text | |
| extraction_json | jsonb | Full schema result, including evidence and field confidence |
| processing_ms | integer | |
| status | text | `succeeded` or `failed` |
| is_current | boolean | Partial unique index so one current row exists per invoice |
| created_at | timestamptz | |

The application inserts a new row when extraction runs again and clears `is_current` on the previous row. It does not rewrite `extraction_json`.

### validation_results

| Column | Type | Notes |
| --- | --- | --- |
| id | uuid | Primary key |
| invoice_id | uuid | Foreign key |
| invoice_version | integer | The reviewed version these findings describe |
| rule_code | text | Stable identifier |
| severity | text | `INFORMATION`, `WARNING`, `BLOCKING` |
| field_name | text | Nullable |
| message | text | Human explanation |
| expected_value | text | Nullable |
| actual_value | text | Nullable |
| resolution_status | text | `open`, `acknowledged`, `resolved`, `superseded` |
| acknowledgement_reason | text | Nullable. Required by the service when status becomes `acknowledged` |
| acknowledged_by | uuid | Nullable |
| created_at | timestamptz | |

A new validation run supersedes open rows for the previous version in the same transaction as the edit. Acknowledgements do not carry forward.

### approval_records

| Column | Type | Notes |
| --- | --- | --- |
| id | uuid | Primary key |
| invoice_id | uuid | Foreign key |
| invoice_version | integer | Version that was decided |
| actor_id | uuid | Foreign key to users |
| decision | text | `approved`, `rejected`, or `returned` |
| reason | text | Required for rejection, return, and high-value approval |
| high_value_acknowledged | boolean | |
| decided_at | timestamptz | |

The repository refuses an approval whose actor is the invoice uploader. MongoDB does not enforce that rule. A direct database client can still insert the document.

### duplicate_matches

| Column | Type | Notes |
| --- | --- | --- |
| id | uuid | Primary key |
| invoice_id | uuid | The invoice under review |
| matched_invoice_id | uuid | The earlier or other invoice |
| method | text | `exact_file`, `invoice_identity`, or `potential_composite` |
| resolution_status | text | `potential`, `confirmed_duplicate`, `confirmed_distinct` |
| resolved_by | uuid | Nullable |
| resolution_reason | text | Nullable until resolved |
| created_at, resolved_at | timestamptz | |

Unique on `(invoice_id, matched_invoice_id, method)`.

### processing_jobs

| Column | Type | Notes |
| --- | --- | --- |
| id | uuid | Primary key |
| invoice_id | uuid | Foreign key |
| status | text | `queued`, `running`, `succeeded`, `failed` |
| attempt_count | integer | |
| locked_at | timestamptz | Nullable |
| locked_by | text | Worker identifier |
| available_at | timestamptz | Retry delay |
| error_code | text | Nullable |
| created_at, updated_at | timestamptz | |

### audit_logs

| Column | Type | Notes |
| --- | --- | --- |
| id | uuid | Primary key |
| actor_user_id | uuid | Nullable only for a system worker. System rows set `actor_type` |
| actor_type | text | `user` or `system` |
| invoice_id | uuid | Nullable |
| entity_type | text | |
| entity_id | uuid | |
| action | text | Controlled vocabulary in the architecture and security docs |
| field_name | text | Nullable |
| old_value | text | Nullable. Secrets are never written |
| new_value | text | Nullable |
| reason | text | Nullable |
| request_id | text | Correlation id |
| created_at | timestamptz | Default `now()`, no update column |

Field corrections use action `invoice.field_corrected` and fill `field_name`, `old_value`, `new_value`, and `reason`. A second corrections table would duplicate this required record, so the audit table is the system of record. Line-item changes use `invoice.line_item_changed` and store the line id in `entity_id`.

Values that could contain a full document or a password are rejected by the audit writer.

### system_settings

| Column | Type | Notes |
| --- | --- | --- |
| key | text | Primary key |
| value | jsonb | Schema checked in the service |
| updated_by | uuid | |
| updated_at | timestamptz | |

Initial keys: `approval_thresholds`, `max_invoice_age_days`, `future_date_tolerance_days`, `arithmetic_tolerance_minor_units`, `max_upload_bytes`, `max_page_count`.

`approval_thresholds` is an object of currency code to decimal string, initially `{ "GBP": "5000.00" }`.

## 3. Constraints that protect money and duty

- Partial unique index `uq_invoices_approved_identity` on `(supplier_id, invoice_number_normalised)` where `workflow_status = 'APPROVED'`, both identity columns are not null, and the normalised number is not empty.
- Self-approval is refused by the repository before an approval document is inserted. MongoDB has no row trigger for this.
- Status values and non-negative discounts, additional charges, and purchase-order amounts are checked by the application before insert.
- `tax_rate` either null or between 0 and 1 inclusive. A rate above 1 is rejected rather than interpreted as a percent that the parser forgot to scale. The extractor prompt asks for a fraction, and the worker flags values that look like percents (for example 20) as blocking field errors instead of dividing them silently.
- MongoDB does not enforce foreign keys. The application deactivates a referenced user, supplier, or purchase order instead of deleting it.
- `invoice_documents.storage_key` is unique.
- `extraction_results` partial unique index on `invoice_id` where `is_current`.

## 4. Indexes for the planned queries

- `invoices (uploaded_by, created_at desc)` for the clerk list.
- `invoices (workflow_status, created_at desc)` and `invoices (validation_status, created_at desc)` for admin queues.
- `invoices (supplier_id, invoice_number_normalised)` for identity lookup, in addition to the partial unique index.
- `invoices (currency, invoice_date)` for reports.
- `invoice_documents (sha256)` for exact-file detection.
- `validation_results (invoice_id, invoice_version)`.
- `audit_logs (created_at desc)` and `audit_logs (invoice_id, created_at desc)`.
- `processing_jobs (status, available_at)` for the claim query.
- `sessions (token_hash)` unique.

List endpoints page in the application with a fixed upper page size of 100. They do not load the full collection into the API process. Dashboard totals are grouped by currency in the application.

## 5. Concurrency

| Risk | Control |
| --- | --- |
| Two workers take one job | One atomic find-and-update on `processing_jobs` (assumption A-34). |
| Approver submits a stale review | `version` predicate. Zero documents updated means HTTP 409. |
| Two eligible admins approve the same invoice | On a replica set the second transaction sees `APPROVED` and stops. On a standalone server the writes are sequential. |
| Two different invoices for one supplier invoice are approved together | The partial unique index `uq_invoices_approved_identity` rejects the second approved identity. |
| Clerk edits while an approver approves | The edit increments `version`. The approval's version predicate fails. |
| Last admin removed | The unit of work counts active administrators, including the account being changed. |

Duplicate detection used for display may run outside the approval transaction. The decision path runs it again inside the transaction. The outside query is a hint, not the control.

## 6. Indexes and seed approach

- The application creates indexes on first connection. There is no migration tool.
- Hand edits in a running demo database are not part of setup.
- The seed script inserts fictional suppliers, aliases, purchase orders, settings, one bootstrap admin from `SEED_ADMIN_PASSWORD`, a second admin, and one clerk from `SEED_DEMO_PASSWORD`.
- The seed script refuses placeholder passwords such as `change-me` and refuses to run when either variable is missing.
- Passwords are hashed by the application hasher before insert. The script prints a one-time confirmation and does not write the password into a file.
- Synthetic invoices and documents are a later verification-phase seed, kept separate from login credentials.

## 7. Storage beside the database

MongoDB does not store the PDF or image bytes. `storage_key` points at a private directory in development (`STORAGE_PATH`) and at a private object bucket in a future production configuration. The storage interface has one implementation in the MVP, `LocalDocumentStore`. An object-store implementation is added when a real bucket exists, without changing invoice documents.

Temporary upload files are removed in a `finally` block after the permanent write or after a rejected upload.
