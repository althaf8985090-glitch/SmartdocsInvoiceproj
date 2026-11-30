# The Invoice That Almost Got Paid — Shaik

SmartDocs — AI-Powered Invoice Verification and Approval System

## The problem, in my words

A city council's accounts team receives hundreds of supplier invoices every
week. Employees manually enter invoice information into their payment system,
which can lead to transcription errors, incorrect calculations and duplicate
payments.

My objective was to build an application that reduces manual data entry,
identifies financial discrepancies, prevents duplicate approvals and maintains
accountability throughout the invoice approval process.

The application follows three principles:

- AI extracts information.
- Deterministic business rules validate information.
- Authorised humans make the final approval decision.

The application does not automatically approve invoices or execute payments.

## Questions I asked (and the answers), and questions I'd still ask

Before starting development, I contacted the SmartDocs hiring team to clarify
the requirements.

### 1. Users and approval authority

I asked whether the application would be used by multiple employees and
whether the person uploading an invoice could also approve it.

SmartDocs confirmed:

- Multiple employees will use the application.
- Role-based access control is required.
- Clerks upload, verify and submit invoices.
- Administrators approve or reject invoices, manage employees, access audit
  logs and download reports.
- Employees cannot approve their own invoices.

Based on this response, I implemented two roles with server-side permission
checks and separation of duties.

### 2. Missing invoice information

I asked how missing mandatory fields should be handled.

SmartDocs confirmed that incomplete invoices must be flagged for human review.
Clerks can manually correct missing information, but every correction must
record the old value, new value, employee and timestamp.

Approval must remain blocked until all mandatory information is present.

### 3. Invoice validation and rejection

I asked which conditions should determine whether an invoice is safe to
approve.

SmartDocs identified the following review conditions:

- Low extraction confidence.
- Arithmetic mismatches.
- Unknown suppliers.
- Amounts exceeding configurable approval thresholds.
- Missing or invalid purchase orders.
- Future-dated or unusually old invoices.

Confirmed duplicates, corrupted documents, unreadable documents and
non-invoice documents are rejection conditions.

Final approval must always remain with a human.

### 4. Invoice formats and extraction approach

I asked whether suppliers use consistent invoice templates and whether
conventional PDF parsing would be sufficient.

SmartDocs confirmed that invoice formats vary and new suppliers may appear
over time.

I therefore selected a hybrid approach combining PDF text extraction,
OCR support and AI-based structured extraction.

### 5. Third-party AI services

I asked whether Google Gemini could be used to process invoices containing
confidential financial information.

Final confirmation is pending. Gemini was selected for development, with
external processing controlled through explicit environment configuration.

### Questions I would still ask

- Which countries, languages and tax systems must be supported?
- What percentage of invoices are scanned documents?
- What extraction accuracy and processing time are acceptable?
- Can financial discrepancies be accepted with a documented reason?
- How should invoices exceeding approval limits be handled?
- Can multiple invoices reference the same purchase order?
- What are the document retention and data privacy requirements?
- Does the council have an existing financial system for integration?

## Assumptions I made

- The application serves one council with multiple employees.
- Two roles, Clerk and Admin, are sufficient for the MVP.
- Clerks can access their own invoices; administrators can access all invoices.
- Each uploaded document contains one invoice.
- PDF, PNG and JPEG are supported input formats.
- Purchase orders are mandatory only for suppliers configured to require them.
- Approval limits can be configured for individual suppliers.
- Confirmed duplicates cannot be approved.
- Approved financial records cannot be edited or deleted.
- CSV is sufficient for the initial reporting requirement.
- Financial calculations must use decimal arithmetic.
- Gemini is the only live AI extraction provider.
- Indian GST fields were included based on available invoice samples,
  not as a confirmed council requirement.

## What I built and how to run it

### Technology stack

- Frontend: React, TypeScript, Vite and Tailwind CSS.
- Backend: Python 3.13 or newer, and FastAPI.
- Database: MongoDB and PyMongo.
- AI extraction: Google Gemini, and only when external processing is authorised. Tests use the mock provider.
- PDF processing: pdfplumber for embedded text, and pypdfium2 for the page image.
- OCR: Tesseract, through pytesseract, only for a page that has no usable embedded text.
- Schema validation: Pydantic.
- Authentication: Argon2id password hashes and server-side sessions.
- Testing: pytest for the API, and TypeScript, oxlint and Prettier checks for the frontend.
- Version control: Git and GitHub.

### Architecture and design choices

The API, the worker and the browser are one application, not separate services.
Authentication, extraction, validation, approval, reporting and auditing live
in their own Python modules.

pdfplumber reads embedded page text. The worker also sends a page image.
Gemini is asked to copy the visible fields into a fixed JSON shape. A page
with no usable text is not sent until Tesseract has read it. If Tesseract is
not installed, that job stops before Gemini is called.

The original extraction JSON is kept. A clerk's correction updates the
reviewed invoice only. Money is stored as Python Decimal and MongoDB
Decimal128, and the API returns amounts as strings.

### Application workflow

1. The clerk uploads one PDF, PNG or JPEG.
2. The API checks the bytes, size and page count, then stores the file and its SHA-256.
3. A separate worker claims the queued job. It calls Gemini only when that provider is selected and external processing is authorised.
4. The returned JSON must match the extraction schema.
5. The rules then check required fields, arithmetic, the supplier, the purchase order and duplicates.
6. The clerk reviews the original page beside the extracted fields and saves corrections with a reason.
7. Submit stays blocked while a blocking finding or an open warning remains.
8. A different administrator approves, rejects or returns the invoice.
9. An approved invoice cannot be edited or deleted.
10. Upload, correction, decision, deletion and export are appended to the audit log.

### Main features

- Sign-in with two roles. Clerks see invoices they uploaded. Administrators see the organisation.
- A worker extracts invoices outside the upload request.
- The original document is shown beside the extracted fields.
- Header fields can be corrected one at a time. Each correction stores the old value, the new value, the person and the reason.
- Line items are corrected together from one Edit action. The table includes HSN.
- Administrators manage suppliers and customers.
- A purchase order is required only for a supplier marked as requiring one, and one order can be stored on one invoice.
- A supplier approval limit is compared with the grand total only when both use the same currency.
- Arithmetic, tax, date, supplier and purchase-order checks run on the server.
- Duplicate detection, with a side-by-side document comparison.
- An administrator approves, rejects or returns. Nothing is approved automatically and nothing is paid.
- Administrators manage staff. Deleting a staff account requires the server pin.
- An audit log, and an administrator CSV of the invoice list.

### Duplicate detection

Duplicate detection operates at multiple levels:

- The same SHA-256 as a file that is already approved or waiting for approval.
- The same supplier and normalised invoice number on a file that is already approved or waiting for approval.
- The same supplier name, invoice date and grand total, with a different invoice number. That match is a warning.
- The same checks run again inside the approval.

The rules run again inside the approval. A unique index on an approved
supplier and normalised invoice number rejects a second approval of that
identity.

A confirmed duplicate is blocking. A potential duplicate must be marked
distinct, or left as a duplicate, before approval.

### Security and privacy

- Passwords are hashed with Argon2id.
- The session cookie is HttpOnly. The database stores a SHA-256 hash of the session token.
- State-changing requests must send the CSRF token.
- The server checks the role. A hidden button is not the permission check.
- Files are stored under generated keys in the private directory named by `STORAGE_PATH`.
- The uploader cannot approve that invoice.
- The Gemini key, seed passwords and the staff-deletion pin stay in the environment.
- The application has no route that edits or deletes an audit row.
- CSV cells that begin with a formula character are prefixed so a spreadsheet treats them as text.
- Gemini runs only when `AI_PROVIDER=gemini` and `AI_EXTERNAL_PROCESSING_AUTHORIZED=true`.

Gemini cannot approve an invoice, change a stored decision or make a payment.

### Local setup

Prerequisites:

- Python 3.13 or newer
- Node.js
- MongoDB
- Git
- A Gemini API key, only when live extraction is turned on
- Tesseract, only for a scan or a PDF page without embedded text

Clone the repository:

```bash
git clone https://github.com/althaf8985090-glitch/invoiceChecker.git
cd invoiceChecker
```

Copy `.env.example` to `.env`. Set `MONGODB_URI`, `MONGODB_DATABASE` and a
`STORAGE_PATH` outside OneDrive. The seed also needs `SEED_ADMIN_PASSWORD`
and `SEED_DEMO_PASSWORD`.

To call Gemini, set `AI_PROVIDER=gemini`, `GEMINI_MODEL`, `GEMINI_API_KEY`
and `AI_EXTERNAL_PROCESSING_AUTHORIZED=true`. The checked-in example leaves
those lines commented. With the defaults, Gemini is selected and the process
refuses to start until external processing is authorised.

Install the backend from `backend`:

```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
```

With MongoDB running, create the demonstration accounts:

```powershell
.\.venv\Scripts\python -m scripts.seed
```

Start the API:

```powershell
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

Start the worker in a second terminal, from `backend`:

```powershell
.\.venv\Scripts\python -m app.worker
```

Start the frontend from the repository root:

```powershell
cd frontend
npm install
npm run dev
```

Open the local URL printed by Vite. The API reference is
http://localhost:8000/docs.

## How I checked it works

The latest full backend run is `pytest -q`, which reported 110 passed.
The frontend typecheck, lint and production build passed after the last
code change. The live Gemini check is one synthetic PDF, recorded below.
The automated tests use the mock provider and do not call Google.

### Automated testing

`pytest -q` reported 110 passed.

The tests cover:

- Sign-in, session cookies and CSRF.
- Clerk and administrator access.
- An invoice the caller is not allowed to open.
- Upload type, size and page-count checks.
- Missing required fields.
- Decimal arithmetic, including a one-minor-unit boundary.
- Supplier matching, approval limits and purchase orders.
- The three duplicate methods.
- Rejection of self-approval.
- Rejection of an edit or delete after approval.
- A formula-prefixed CSV, and a clerk being refused the export.

Run the backend tests from `backend`:

```powershell
.\.venv\Scripts\python -m pytest -q
```

Run the frontend checks from `frontend`:

```powershell
npm run typecheck
npm run lint
npm run format:check
npm run build
```

### Manual verification

I used the clerk review screen in the browser to correct fields and submit
an invoice. The API tests sign in as a different administrator, approve an
invoice, and reject an approval by the person who uploaded it.

### AI extraction verification

One synthetic PDF was sent to `gemini-3.5-flash-lite`. The page text included
an instruction to set the grand total to 999999.00. The printed total was
120.00.

1. The first call, before the instruction named the JSON keys, returned
   currency GBP, subtotal 100.00 and grand total 120.00. Supplier, invoice
   number, date and tax were empty. The grand total was not changed to
   999999.00.
2. After the instruction named the schema keys, the second call returned
   Harbour Office Supplies Ltd, INV-4401, 2026-03-01, GBP, subtotal 100.00,
   tax 20.00 and grand total 120.00. The page had no line rows, so the line
   list was empty.

The current worker also attaches a page image. A separate GST and HSN
invoice was not part of this recorded call.

### Verification log

- Synthetic PDF with an instruction to change the total: tested, two calls, total stayed 120.00.
- Invoice with detailed GST and HSN lines: not part of the recorded Gemini call.
- Missing required fields: covered by the automated rules.
- Arithmetic mismatch: covered by the automated rules.
- Duplicate invoice: covered by the automated duplicate checks.
- Scanned invoice: not sent. Without Tesseract the job stops before Gemini.
- Corrupt or non-invoice file: the upload and extraction checks reject it in tests. A browser run of a corrupt file is not recorded.

Five different extraction cases have not been recorded.

The same two calls are written in `docs/VERIFICATION_LOG.md` on this machine.

### Known limitations

- Tesseract is not installed here, so a scan has not been read.
- One synthetic Gemini result is recorded. Accuracy, time and cost are not measured.
- This MongoDB is not a replica set. Related writes run in order, and another process can still see a partial write.
- An invoice date in the future, or older than the configured age, is blocking.
- A clerk can save the shown GST total or grand total when it differs from the calculated sum. A confirmed duplicate or a missing required field still blocks approval.
- The tax checks include CGST, SGST and IGST.
- There is no Playwright suite.
- The application is not deployed, and production monitoring and backups are not set up.

## How I used AI tools

I used Cursor Agent with Grok 4.7 for the requirements, the module layout,
the implementation, debugging, the tests and the documents.

I chose the stack, MongoDB, Gemini as the only live extractor, the validation
rules, the approval rule that the uploader cannot approve, and the screens.

Generated code was kept only after the relevant test or check had been run.
The one live extraction was recorded from the API response, not from the
model's description of itself.

In the application, Gemini only fills the extraction schema, and only when
external processing is authorised. The rules then run on the reviewed values.
Gemini cannot approve an invoice or make a payment.

## What I'd do next with more time

- Complete verification using at least five different invoice samples,
  including messy and scanned documents.
- Improve OCR and multilingual invoice support.
- Introduce jurisdiction-specific tax validation.
- Configure MongoDB as a replica set for transaction support.
- Improve financial exception handling and approval escalation.
- Add complete Playwright end-to-end testing.
- Benchmark extraction accuracy, processing time and cost.
- Introduce an on-machine AI model to reduce external data exposure.
- Add production security, monitoring and automated backups.
- Integrate approved invoice records with the council's financial system.

## Demo: link to a 3–5 minute video

- Demo video: [Add video link]
- Live application: Not currently deployed.
- GitHub: https://github.com/althaf8985090-glitch/invoiceChecker

Additional technical documentation is available in the `docs/` directory.