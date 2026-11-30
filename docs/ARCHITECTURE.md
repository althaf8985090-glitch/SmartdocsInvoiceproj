# SmartDocs architecture

Status: 29 November 2026. The Phase 3 skeleton matches this design. The API answered health and readiness on this machine against MongoDB 9.0. Version numbers below were checked before installation and then confirmed by the packages that actually installed, except where the template chose a newer pin.

## 1. Decision

SmartDocs is a modular monolith:

- A React client talks to a versioned FastAPI application.
- One MongoDB database holds the application documents.
- One private file store holds original documents.
- A worker process in the same codebase performs extraction and validation.
- The model is replaceable. Financial rules are not inside the model.

This fits a few hundred invoices a week, a small accounts team, and a single council. It keeps one transaction boundary for approval, audit, and duplicate protection. Splitting services now would add network failure modes without a current scale requirement.

The repository root is the existing `InvoiceChecker` workspace. The product name is SmartDocs. The user's folder is not renamed.

## 2. Context

```mermaid
flowchart LR
  clerk[Clerk]
  admin[Admin]
  web[React application]
  api[FastAPI application]
  worker[Extraction worker]
  db[(MongoDB)]
  files[Private document store]
  ocr[Local page text and OCR]
  gemini[Gemini API]

  clerk --> web
  admin --> web
  web -->|HTTPS cookie session| api
  api --> db
  api --> files
  worker --> db
  worker --> files
  worker --> ocr
  worker -->|authorised external processing| gemini
```

Page text is prepared on this machine. The only model is Gemini, and a failed call is not sent anywhere else.

## 3. Technology choices

Checked 29 November 2026. The owner chose MongoDB. PyMongo 4.20.2 is the installed driver.

| Layer | Choice | Why this one |
| --- | --- | --- |
| Language, API | Python 3.15, FastAPI 0.165.0, Pydantic 2.14 | The development machine has CPython 3.15.2. FastAPI 0.165 requires Python 3.11 or newer and installed on that interpreter. |
| Documents | PyMongo 4.20.2. This PC runs MongoDB 9.0. The test workflow uses MongoDB 8. | The owner chose MongoDB. Money uses Decimal128. A partial unique index is the duplicate-approval backstop. |
| Passwords | argon2-cffi 25.x, Argon2id | Password Hashing Competition winner. Parameters will follow the current OWASP Argon2id recommendation at implementation and be documented. |
| UI | React 19.3.1, TypeScript 7.0.2, Vite 8.4.0 | The official Vite React TypeScript template installed these versions together. The production build completed with them. |
| Styling, components | Tailwind CSS 4.3.5. shadcn/ui when the first real screen needs it | Tailwind is installed. Component copies wait so the repository does not contain unused controls. |
| Routing, data, forms | React Router 7.18.7, TanStack Query 5.108.4, Zod 4.6.7 | Installed and used by the status screen. React Hook Form arrives with the first form. |
| PDF text and tables | pdfplumber 0.11.11 | Permissive licence. Embedded page text uses it. Table extraction waits for the validation phase. |
| PDF validate and raster | pypdfium2 5.15.2 | Permissive PDFium binding. Page count, corruption checks, and page images use it. pdfplumber 0.11 requires this major version. |
| OCR | Tesseract, English, via pytesseract 0.3.13 | Used when the Tesseract program is installed. It was not on this PC on 29 November 2026, so scanned pages fail as retryable until it is installed. See assumption A-33. |
| PDF library not used | PyMuPDF 2.2 | Capable, and it bundles OCR helpers, but the public licence is AGPL-3.0 or a commercial Artifex licence. See A-32. |
| Extraction model | Gemini API, `gemini-3.5-flash-lite` | The only model. The call is plain HTTPS with the key in a header. The response is checked again with Pydantic. |
| Frontend money | decimal.js, API decimal strings | JavaScript `number` is binary floating point and is not used for stored money. |
| Tests | pytest, Vitest, Testing Library, Playwright when the workflow exists | Backend financial tests do not need a browser. One end-to-end path is planned after the API exists. |
| Lint | Ruff, ESLint, Prettier | Enforced in CI once the projects exist. |

The template also uses oxlint rather than a separate ESLint stack. oxlint is the linter that shipped with the scaffold, and `npm run lint` passed. Prettier checks formatting. React Hook Form is still a later dependency, not a change of direction.

## 4. Backend modules

Planned layout:

```text
backend/app/
  main.py                 application factory, middleware, routers
  api/v1/                 HTTP adapters only
  schemas/                request and response models
  models/                 document shapes, not a SQL mapper
  repositories/           queries and persistence
  services/invoices/      workflow and corrections
  services/validation/    one module per rule family
  services/extraction/    provider interface and implementations
  services/documents/     storage, type checks, hashing
  services/audit/         append-only audit writer
  services/reporting/     CSV exports
  core/                   config, errors, security, logging
  worker.py               job loop
```

Route functions authenticate, parse, call a service, and map a domain error to an HTTP response. They do not calculate totals, match suppliers, or decide approval.

Domain errors use stable codes (`invoice_not_found`, `self_approval_forbidden`, `stale_version`, `blocking_validation`). The client shows the message for that code. Unexpected exceptions become a generic 500 with a correlation id.

## 5. Request lifecycle

```mermaid
sequenceDiagram
  participant Browser
  participant API
  participant DB
  participant Store
  participant Worker
  participant Model

  Browser->>API: POST /api/v1/invoices multipart
  API->>API: auth, size, magic bytes, hash, parse
  API->>Store: write uuid storage key
  API->>DB: invoice, document, audit, queued job
  API-->>Browser: 202 invoice id, UPLOADED, queued job
  Worker->>DB: claim job SKIP LOCKED
  Worker->>Store: read bytes
  Worker->>Worker: embedded text or OCR per page
  Worker->>Model: delimited document text and images if needed
  Model-->>Worker: schema JSON
  Worker->>Worker: Pydantic validation, then business rules
  Worker->>DB: immutable extraction, reviewed copy, validation, audit
  Browser->>API: poll status
  API-->>Browser: PENDING_REVIEW plus findings
```

The upload request returns as soon as the file and the job are committed. The invoice stays `UPLOADED` and the job stays `queued` until a worker claims it. The worker then sets `PROCESSING`. A job left running for longer than the lock timeout is marked `PROCESSING_FAILED` and can be queued again. The document remains stored. Mock extraction is labelled demonstration data. A Gemini run is not described as verified until `docs/VERIFICATION_LOG.md` records it.

Retry is allowed from `PROCESSING_FAILED`, and from `PENDING_REVIEW` only when the reviewed record has no manual corrections. A retry inserts a new extraction row and refreshes reviewed fields that the clerk has not edited. It does not update an extraction row in place.

## 6. Extraction providers

```text
InvoiceExtractionProvider.extract(document, metadata) -> StructuredExtractionResult
```

| Provider | When it runs | Contract |
| --- | --- | --- |
| `GeminiExtractionProvider` | `AI_PROVIDER=gemini` and `AI_EXTERNAL_PROCESSING_AUTHORIZED=true` | Gemini API. JSON is checked against the shared schema. A timeout or HTTP failure is retryable. |
| `MockExtractionProvider` | Tests, or an explicitly labelled demo environment | Returns fixture JSON. The UI says the result is demonstration data. |

Both return one Pydantic model. The worker rejects a response that does not validate. A schema failure is a processing failure, not a silently patched invoice.

The model is instructed to act only as an extractor: copy what is visible, return null when it is absent, keep raw invoice numbers and raw dates, and treat page text as data. Document text is wrapped in delimiters. The provider is given no tools, so a sentence on an invoice cannot approve a record, change a user, or select a provider.

Confidence is `high`, `medium`, `low`, or `unknown`. Those words are evidence categories. They are not calibrated probabilities. `high` requires unambiguous source text. Model self-scores may lower a category and may not raise one to `high` by themselves. OCR pages are capped at `medium` unless the field is also confirmed by a later consistency check that the human still reviews when the rule says so.

Important fields for the confidence rules are invoice number, supplier name, invoice date, currency, each line total, tax total, and grand total.

Gemini's model id is `GEMINI_MODEL`. The value in use is `gemini-3.5-flash-lite` (assumption A-39). One synthetic call is recorded in `docs/VERIFICATION_LOG.md`. An on-machine model is not part of this build. `docs/FUTURE_UPDATES.md` records why that could later keep invoice text off a third-party API.

Hybrid page handling:

1. Validate type, size, and that the file parses.
2. Hash the bytes.
3. For each PDF page, decide that embedded text is usable when it contains a minimum of real characters rather than only whitespace or a broken encoding.
4. Send embedded text, with page numbers, for usable pages.
5. Rasterise and OCR the other pages. Keep OCR text beside the page number.
6. A mixed PDF therefore produces one bundle with a source per page.
7. Images are single-page OCR, plus the image itself when the configured model supports vision.

The worker does not OCR a page that already has usable embedded text.

## 7. Validation

The model does not decide whether an invoice can be approved. After extraction, and after every correction, the validation engine runs every rule and writes a new set of results for that invoice version.

Each result contains rule code, name, severity (`INFORMATION`, `WARNING`, `BLOCKING`), field, explanation, expected value, actual value, and resolution status.

| Severity | Approval effect |
| --- | --- |
| INFORMATION | Does not stop approval. |
| WARNING | Stops submission and approval until acknowledged with a reason, or resolved where the rule demands a decision. |
| BLOCKING | Cannot be acknowledged away. The data must change, or the invoice is rejected or left unapproved. |

Provisional severity, matching [QUESTIONS_AND_ASSUMPTIONS.md](QUESTIONS_AND_ASSUMPTIONS.md):

| Condition | Severity |
| --- | --- |
| Missing required Indian invoice field, invalid GSTIN or tax-invoice number, unknown supplier, supplier approval limit missing, exceeded, or in another currency, future or unusually old date, due date before invoice date, arithmetic outside tolerance, missing or invalid purchase order where that supplier requires one, low or unknown confidence on a key field, confirmed duplicate, unreadable or non-invoice or corrupted document, negative total | BLOCKING |
| Ambiguous but context-backed numeric date, potential duplicate | WARNING |
| Organisation currency threshold, extraction notes | INFORMATION |

Discount and additional charges that are not on the document are reviewed as zero. Total GST that is absent blocks a tax invoice or a proforma. A bill of supply or a non-GST invoice treats absent tax as zero. The stored extraction is left unchanged. Assumptions A-50 and A-62. A supplier approval limit above the invoice total blocks approval. Assumption A-64. A clerk can confirm that a listed field is blank or not applicable. That confirmation is audited and is no longer a missing field, except a supplier GSTIN on a tax invoice or proforma. Assumption A-69.

A high-value total stays visible and does not by itself stop approval. An approval does not need a reason. Assumption A-56. The review screen does not offer an acknowledgement button. Low confidence stays visible and does not by itself stop approval. A potential duplicate stays a warning until Proceed anyway records it as distinct. Exact-file and invoice-identity matches against an approved or pending invoice stay blocking until the identity is changed or the duplicate is confirmed. Assumption A-49. The compare popup keeps Proceed anyway on screen; a blocking match leaves that button visible and disabled. The invoice list sets `duplicate_found` when two visible invoices share a normalised invoice number, and the navigation search uses that same scoped list. Assumption A-53. Each invoice list requests 20 rows. A typed invoice number is applied on the server before that page is chosen. Assumption A-54. Administrators have one Invoices page. A filter on that page asks for every invoice, only approved invoices, or only invoices waiting for approval. Assumption A-58. An invoice log is a timeline of the stored sentences. The administrator audit screen groups those sentences into operations, uploads, changes, and deletions. Assumption A-55. That screen shows 25 events at a time and can show one exact second. Assumption A-59.

Rules are plain functions over a reviewed-invoice value object and reference data. Unit tests call them without FastAPI or a model. The engine records calculated totals beside extracted totals and does not overwrite the extracted numbers.

Required reviewed fields before approval:

- Verified supplier.
- Invoice number.
- Invoice date.
- Currency.
- At least one line with a description and a line total.
- Subtotal, explicit tax total, and grand total.
- Purchase-order reference when that supplier requires one.

## 8. Workflow

Workflow status and validation status are different columns.

Validation status is derived:

| Status | Meaning |
| --- | --- |
| `NOT_VALIDATED` | Uploaded or failed before rules ran. |
| `BLOCKED` | One or more blocking results are open. |
| `NEEDS_REVIEW` | No blocking result, and a warning still needs acknowledgement or resolution. |
| `SAFE_TO_APPROVE` | No open blocking result and no unacknowledged warning. |

```mermaid
stateDiagram-v2
  [*] --> UPLOADED
  UPLOADED --> PROCESSING
  PROCESSING --> PROCESSING_FAILED
  PROCESSING --> PENDING_REVIEW
  PROCESSING_FAILED --> PROCESSING: retry
  PENDING_REVIEW --> PENDING_REVIEW: save and revalidate
  PENDING_REVIEW --> PENDING_APPROVAL: submit
  PENDING_APPROVAL --> APPROVED: approve
  PENDING_APPROVAL --> REJECTED: reject
  PENDING_APPROVAL --> RETURNED_FOR_CORRECTION: return
  RETURNED_FOR_CORRECTION --> PENDING_REVIEW: save
  RETURNED_FOR_CORRECTION --> PENDING_APPROVAL: resubmit
  APPROVED --> [*]
  REJECTED --> [*]
```

There is no generic status-update endpoint. Each transition is its own operation.

A clerk or administrator who can open an invoice may delete it while it is not `APPROVED`. The delete removes the working records and the stored file, and it writes `invoice.deleted`. Audit rows are not removed. `APPROVED` has no delete transition. Approved financial fields stay read-only.

Approval transaction:

1. Begin a transaction.
2. Lock the invoice row.
3. Refuse the call unless the caller is an active admin, the caller is not `uploaded_by`, the status is `PENDING_APPROVAL`, and the submitted version matches.
4. Run the full validation engine again.
5. Refuse when the derived status is not `SAFE_TO_APPROVE`, or when a high-value invoice has no approver reason.
6. Lock other rows with the same supplier and normalised invoice number.
7. Refuse when one of those rows is already `APPROVED`.
8. Set `APPROVED`, insert the approval record, insert the audit row.
9. Commit. The partial unique index `uq_invoices_approved_identity` is the backstop if two requests pass the read. On a replica set this commit is a multi-document transaction. On a standalone server the writes are sequential.

A version mismatch returns a conflict response. The approver reloads the invoice.

## 9. Authentication and authorisation

Sessions are server-side. The cookie stores a random token. The database stores only a hash of that token. The cookie is `HttpOnly`, `SameSite=Lax`, and `Secure` outside local HTTP. A matching CSRF header is required on state-changing requests.

This is preferred to a long-lived token in `localStorage` because script exfiltration is a common browser failure, and a server session can be revoked the moment an account is deactivated.

The frontend and API are served as one site in development through the Vite proxy, and the production target is the same registrable site. That lets `SameSite=Lax` work. CORS allows only configured origins and does not use a wildcard with credentials.

Authorisation checks, in order: active session, role, object scope, transition, version, business rule. Role names sent by the browser are ignored.

Object scope: clerk queries include `uploaded_by = current user`. Admin queries do not. Document routes use the same predicate.

## 10. Frontend

The client is a desktop-first accounts workspace.

- Session bootstrap calls `/api/v1/auth/me`. Unknown users see the sign-in page. There is no public registration.
- Navigation is role-based. Hidden links are not the access control.
- The review page uses the same white surfaces as the rest of the app: summary figures, the original document, and tabs for details, line items, validation, and history. Details includes an Amounts card. A field status names the specific problem, and a blocking amount is shown in red. Line items stay one editable table on the Line items tab, showing every row. An empty extraction says Not extracted. Assumptions A-70, A-72, A-87, and A-88.
- PDF.js renders PDFs from an authorised blob. Images render from the same kind of authorised response. The browser does not receive a public file URL.
- Colour is paired with text and an icon for every warning.
- Money is formatted for display and submitted back as decimal strings.

Feature folders follow the screens in the brief: auth, dashboard, invoices, suppliers, purchase orders, users, audit, reports, settings. Shared UI lives in `components`. API calls live in `services` and are used through TanStack Query.

## 11. Configuration boundary

| Concern | Where it lives |
| --- | --- |
| Provider, model, external-processing flag, database URL, storage path, cookie security, session lifetimes, CORS | Environment |
| Approval thresholds, invoice age, future-date tolerance, arithmetic tolerance, upload size, page limit | `system_settings`, admin screen |
| Self-approval ban, duplicate identity ban, required-field ban, revalidation, audit append-only API, no payment execution | Code and database constraints |

## 12. Trade-offs

| Topic | Chosen | Given up |
| --- | --- | --- |
| Modular monolith and a MongoDB job claim | One deployable service and an atomic job update | A relational transaction around every invoice change. Related writes are one transaction only on a replica set. |
| Tesseract first | Reproducible local OCR | Higher accuracy that PaddleOCR or RapidOCR might show on poor scans. The verification log decides whether a second engine is justified. |
| Permissive PDF libraries | No AGPL obligation from the PDF layer | Some PyMuPDF convenience APIs. |
| Exact supplier auto-match | Fewer wrong merges | More manual supplier confirmations. |
| Arithmetic cannot be waived | An approved total balances | Extra correction work when a supplier's own invoice is internally inconsistent. Those invoices can still be rejected. |
| Server sessions in MongoDB | Immediate revocation, no Redis | A session read on authenticated requests. The collection is small and indexed. |
| Single approver plus a high-value reason | Matches the brief's MVP limit | A second pair of eyes on large invoices, if the council later requires one. |

## 13. Infrastructure expectation

These are planning estimates, not measurements.

| Environment | Expectation |
| --- | --- |
| Local application | MongoDB on localhost. Extraction calls the Gemini API when external processing is authorised. |
| Target workload | A few hundred invoices a week is well inside one API process and one worker if extraction is allowed to take seconds to around a minute. The worker, not the list API, is the bottleneck. |
| Production shape, when hosting exists | TLS, one API, one worker, MongoDB as a replica set, private object storage, synthetic data only on any public demo. Temporary disk is not the document store. |

No hosting account has been selected. No live URL exists.
