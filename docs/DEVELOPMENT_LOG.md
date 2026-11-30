# Development log

## 2026-11-30 — Subtotal sits above the grand total

- Subtotal (without GST) is immediately above the grand total on Details and in the edit Amounts section. CGST, SGST, IGST, and Total GST stay above it. Assumption A-114.
- Invoice 1416 Details shows Total GST, then Subtotal (without GST) 44957.63, then Grand total 53050.00.

## 2026-11-30 — Amounts includes the subtotal without GST

- The edit Amounts section lists the stored subtotal before CGST, labelled Subtotal (without GST). Details uses the same label. Assumption A-113.
- `.\.venv\Scripts\python.exe -m pytest tests/test_workflow.py::test_review_fields_badge_the_extracted_invoice -q` reported `1 passed`. Frontend `npx tsc -b --pretty false` passed. Invoice 1416 Details shows Subtotal (without GST) 44957.63 above CGST.

## 2026-11-30 — A purchase order shows who created it

- Settings and the used-orders table show the creator's name. A clerk and an administrator both see it. An older order uses the creation audit. Assumption A-109.
- `.\.venv\Scripts\python.exe -m pytest tests/test_purchase_orders.py -q` reported `2 passed`. Frontend `npx tsc -b --pretty false` passed. Settings for 123456789 shows Created by Shaik Basha.

## 2026-11-30 — A purchase order can be used once

- An order stored on an invoice leaves the available list. Used purchase orders, beside Add purchase order, shows that order and the invoice number. Another invoice cannot save it. Assumption A-108.
- `.\.venv\Scripts\python.exe -m pytest tests/test_purchase_orders.py tests/test_validation_rules.py::test_unknown_supplier_and_purchase_order_rules -q` reported `2 passed`. Frontend `npx tsc -b --pretty false` passed. The used view opened beside Add purchase order and returned to the available list.

## 2026-11-30 — List names are not bold

- Supplier, customer, and purchase-order names use regular weight. Assumption A-107.
- The supplier name Harbour Office Supplies Ltd computed to font weight 400.

## 2026-11-30 — Customers and purchase orders match the supplier list

- Each customer row and each purchase-order row shows the name and a cog for Settings. Search filters customers by name, and purchase orders by the order number or the supplier name. The settings mark is a cog with teeth. Assumption A-105.
- Frontend `npx tsc -b --pretty false` passed. Searching Touring left THE TOURING COMPANY LIMITED and opened its settings. Searching PO-1002 left that order and showed Meridian Facilities Services Ltd and the amount.

## 2026-11-30 — Supplier list shows the name and settings

- The supplier list shows the name and a settings control. The tax number, approval limit, aliases, and active state stay in that form. Search filters the list by name. Assumption A-104.
- Frontend `npx tsc -b --pretty false` passed. Searching Louvre left MUSEE DU LOUVRE. Searching a name that is not there showed no suppliers. Settings opened the existing supplier form.

## 2026-11-30 — Every stored invoice was deleted

- The owner asked to delete every approved and unapproved invoice. Three invoices were removed: 2 approved and 1 pending review. Their files, lines, extraction, validation, jobs, duplicate matches, and approval records were removed. The `invoice.deleted` audit rows stay. Suppliers, customers, purchase orders, and accounts were left in place. Assumption A-103. After this clear, an approved invoice still cannot be deleted from the screen.

## 2026-11-30 — A blank line unit or taxable value is left blank

- A line unit or taxable value that was not extracted is not a validation error. A missing item, HSN/SAC, quantity, rate, line total, or taxed GST amount still blocks. Assumption A-102.
- `.\.venv\Scripts\python.exe -m pytest tests/test_validation_rules.py::test_a_blank_unit_or_taxable_value_is_left_blank tests/test_validation_rules.py::test_a_blank_line_discount_is_not_a_missing_field tests/test_validation_rules.py::test_missing_gstin_and_non_invoice_block -q` reported `3 passed`.

## 2026-11-30 — Line reason and save sit under the table

- While the line table is being edited, Reason, Save, and Cancel are under the totals. The title and item count stay above the table. Assumption A-101.
- Frontend `npx tsc -b --pretty false` passed. The open admin session cannot edit invoice 488, so the footer was not clicked there.

## 2026-11-30 — Purchase order can be changed again

- The purchase-order list stays after an order is chosen. The chosen order remains selected, and another open order replaces it. Assumption A-96.
- On invoice 488 the list kept PO-1002, then choosing the next order replaced it with PO-1001. The change was not saved.

## 2026-11-30 — Purchase order is selected or created

- The invoice purchase order is a list of open orders, plus Create purchase order. The typed box is gone. Creating an order selects it. Assumption A-97.

## 2026-11-30 — Buyer fields can be not mandatory

- An empty customer GSTIN, billing address, shipping address, or customer state has a Not mandatory button. Fetch from customer uses the selected customer, or the one customer whose name matches the invoice. Assumption A-98.
- `.\.venv\Scripts\python.exe -m pytest tests/test_fill.py::test_missing_buyer_field_can_be_not_mandatory tests/test_fill.py::test_due_date_not_mandatory_is_logged_as_that_choice -q` reported `2 passed`. Frontend `npx tsc -b --pretty false` passed.

## 2026-11-30 — Customer name is one field

- The customer name is a single list. Choosing a customer fills the buyer details. The second box with the same name is removed. Assumption A-99.
- Frontend `npx tsc -b --pretty false` passed.

## 2026-11-30 — Approve a GSTIN that is not 15 characters

- A supplier or customer GSTIN that is not 15 characters shows that sentence beside the number. Edit offers Approve anyway for that number. Changing the number removes the acceptance. Assumption A-100.
- `.\.venv\Scripts\python.exe -m pytest tests/test_validation_rules.py::test_approved_gstin_shape_does_not_block tests/test_validation_rules.py::test_missing_gstin_and_non_invoice_block -q` reported `2 passed`. Frontend `npx tsc -b --pretty false` passed.

## 2026-11-29 — Planning baseline

- Phase: 1 and 2, requirement analysis and architecture. Implementation not started.
- Author: planning session with AI assistance. The owner has not yet reviewed these documents. See [AI_USAGE.md](AI_USAGE.md).

### Work completed

- Inspected the workspace. It contained no application files.
- Checked public release pages for the proposed stack on 29 November 2026.
- Wrote the planning set:
  - `docs/REQUIREMENTS.md`
  - `docs/QUESTIONS_AND_ASSUMPTIONS.md`
  - `docs/ARCHITECTURE.md`
  - `docs/DATABASE_DESIGN.md`
  - `docs/SECURITY_AND_PRIVACY.md`
  - `docs/DEVELOPMENT_PLAN.md`
  - `docs/AI_USAGE.md`
  - `README.md`
  - `.cursor/rules/` project rules

### Decisions

- Modular monolith, MongoDB, server-side sessions, and a worker in the same application. Redis and Celery are not part of the MVP.
- PyMuPDF was not selected. Its public licence is AGPL-3.0 unless a commercial licence is purchased. PDF handling is planned with pdfplumber and pypdfium2.
- Default extraction is local. Gemini requires an explicit provider setting and an explicit authorisation flag.
- Arithmetic mismatches block approval until the reviewed figures balance. This is stricter than a dismissible warning and is recorded as assumption A-11 pending question Q-06.
- Original extraction JSON is immutable. Audit logs are the correction history. No second corrections table.

### Tests executed

None. There is no code to test.

### Bugs discovered

None in application code. No application code exists.

### Remaining issues

- Owner review of the planning set, especially Q-01, Q-06, Q-12, and assumptions A-11, A-18, A-19, and A-32.
- The workspace path is under OneDrive. Document storage for anything beyond synthetic files must not rely on that synced folder. See the security document.
- No licence file, because the owner has not chosen one.

### Next step

Stop. Wait for review. On approval, start Phase 3 only.

## 2026-11-29 — Phase 3 initialisation

- Phase: 3, project skeleton. Sign-in and invoice processing were not started.
- The owner said to start after the planning set.

### Work completed

- Added the FastAPI application, configuration, Argon2id password policy, supplier and invoice-number normalisation, UUID version 7 helper, and health endpoints.
- Added document models and indexes for the planned schema, including the self-approval rule, the approved-invoice identity index, immutable extraction JSON, an immutable uploader, and append-only audit.
- Added a seed script for fictional users, suppliers, purchase orders, and settings. It refuses missing and placeholder passwords.
- Added a worker process that only checks the database and waits. It does not claim jobs.
- Added the React status screen, Tailwind, React Router 7, TanStack Query, and Zod.
- Added `.env.example` and a GitHub Actions workflow.

### Decisions

- The official `create-vite` React TypeScript template on this date installed Vite 8.4.0, TypeScript 7.0.2, and oxlint. Those pins were kept because they are the combination the template generated and the frontend checks passed with them. ESLint was not added beside oxlint.
- Python 3.15.2 is the interpreter on this machine, and FastAPI 0.165 supports it. CI uses 3.15 so it matches that interpreter. The earlier plan named 3.13.
- Indexes are created by the application when it first connects.
- Form libraries and shadcn/ui wait until a screen needs them.

### Tests executed

- `ruff check` and `ruff format --check` in `backend`: passed.
- `pytest -q tests/test_passwords.py tests/test_normalise.py tests/test_ids.py`: `8 passed` in 0.37 seconds, using `backend\.venv` and Python 3.15.2.
- Frontend `npm run typecheck`, `npm run lint`, and `npm run format:check`: passed.
- Frontend `npm run build`: passed on the second attempt. The first attempt failed because Application Control blocked the Vite native binding. After that file was unblocked, Vite 8.4.0 produced the production bundle.

### Bugs discovered

- The first database library installed on this Windows host was blocked by Application Control. That library was later removed. PyMongo loads on this machine.

### Remaining issues

- Start the API and open the status screen against it.
- Phase 4 has not started.

### Next step

Run the schema tests against MongoDB.

## 2026-11-29 — Phase 4 sign-in

- Phase: 4, authentication and authorisation. Invoice upload was not started.

### Work completed

- Added server sessions. The cookie stores a random token and the database stores its SHA-256 hash. The cookie is HttpOnly and SameSite=Lax. Secure is on only when `APP_ENV=production`.
- Added a CSRF cookie that must match `X-CSRF-Token` on sign-in, sign-out, password change, and administrator account changes.
- Added login, logout, current user, and password change. Unknown email, a wrong password, a deactivated account, and a lockout share one error.
- Added administrator create, role change, activation, and password reset. The temporary password is returned once and is not written to the audit row. Deactivation and reset revoke that account's sessions in the same transaction.
- The last active administrator cannot be deactivated or demoted. A role sent with sign-in or password change is ignored. A clerk receives 403 on the administrator routes.

### Decisions

- Lockout follows assumption A-30: five failures for the same email and source, then 15 minutes. Further attempts during the lock are not stored as new failures, so the wait can end.
- Session lifetimes follow assumption A-29: 12 hours absolute and 60 minutes idle.
- Password reset follows assumption A-28. It is an administrator action, with no email.

### Tests executed

- `pytest -q` on the policy tests, the earlier unit tests, and the database tests: `16 passed, 5 skipped` in 0.65 seconds.
- The 16 passed tests include lockout at the fifth failure, a failure just outside the 15 minute window, exact session expiry, a deactivated account, last-administrator protection, ignored role fields, secret audit rejection, and CSRF comparison.
- The 5 skips were the account API tests, the schema tests, and the health tests. They were run later the same day against MongoDB.

### Bugs discovered

- None in the rule tests.

### Remaining issues

- Phase 5 has not started.

### Next step

The account API tests were run in the following entry.

## 2026-11-29 — MongoDB is the system of record

The owner chose MongoDB.

### What was implemented

- Assumption A-36 and the architecture document already named MongoDB as the system of record. Money stays Decimal128. Self-approval, immutable extraction JSON, and append-only audit stay application rules.
- Removed the earlier migration files. Indexes are created by the application.
- PyMongo talks to `MONGODB_URI`. Indexes are created on first connection. A standalone server cannot use multi-document transactions, so those writes run in order and a warning is logged. The check uses the server hello reply, because `start_transaction` itself does not fail on a standalone server.
- The status screen says MongoDB.

### Decisions

- Related writes on this standalone MongoDB server run in order. A replica set is required before they commit together.

### Commands run

- `python -m pip install -e ".[dev]"` installed PyMongo 4.20.2 and reinstalled the backend package.
- The previous database libraries were uninstalled from the virtual environment.
- `ruff check` passed after format.
- `pytest -q` reported `28 passed` in 2.93 seconds against the local MongoDB 9.0 service. The service was already running from `C:\Program Files\MongoDB\Server\9.0\bin\mongod.exe`.
- The API was started with `uvicorn app.main:app --port 8000`. `GET /api/v1/health` returned status ok. `GET /api/v1/ready` returned database ok.

### Bugs discovered

- The first account tests returned HTTP 500. A standalone MongoDB accepts `start_transaction` and then rejects the first write with "Transaction numbers are only allowed on a replica set member or mongos". The unit of work now checks the hello reply before opening a transaction.

### Remaining issues

- Sign-in has not been exercised from a browser.
- The worker and the seed script have not been run.
- On this standalone server, related writes are not one atomic commit.
- Phase 5 has not started.

### Next step

Keep using MongoDB. Start Phase 5 only when the owner asks to continue.

## 2026-11-29 — Host-only setup

The owner asked to remove the unused local runtime files and to keep the documents focused on MongoDB.

### Work completed

- Removed the local runtime files for the API and the frontend.
- Rewrote the requirements, architecture, database design, assumptions, security notes, plan, log, AI usage note, and README so they describe the host application and MongoDB only.

### Tests executed

- Not run for this documentation change. The previous MongoDB suite result still stands: `28 passed`.

### Remaining issues

- Phase 5 had not started.

## 2026-11-29 — Phase 5 invoice intake

- Phase: 5, upload, private storage, list, and download. Extraction was not started.

### Work completed

- A signed-in clerk or administrator can upload one PDF, PNG, or JPEG. The type is taken from the bytes. PDFium counts PDF pages and rejects a file it cannot open.
- The file is stored under a UUID key outside the supplied filename. The invoice stays `UPLOADED`, and a processing job stays `queued`.
- Clerks list and download only their own invoices. Another clerk's invoice is not found. An administrator can list and download every invoice.
- A temporary password must be changed before an upload.

### Decisions

- The upload response does not say `PROCESSING`. Nothing claims the job in this phase, so the invoice remains `UPLOADED`.
- Page limits and the byte limit are read from `system_settings`. A missing limit refuses the upload.

### Tests executed

- `ruff check` passed.
- `pytest -q` reported `38 passed` in 5.45 seconds. The new tests cover an unsupported type, an oversize body, a two-page PDF over a one-page limit, a corrupt PDF, a path-like filename, a stable SHA-256, a clerk blocked from another clerk's invoice, a signed-out list, and a temporary password.

### Bugs discovered

- None in the intake tests.

### Remaining issues

- The worker does not claim queued jobs.
- The status screen does not upload a file.
- Phase 6 has not started.

### Next step

Start extraction only when the owner asks to continue.

## 2026-11-29 — Phase 6 extraction

- Phase: 6, extraction schema, providers, worker claim, and processing status. Approval rules were not started.

### Work completed

- Providers return one schema. Amounts are decimal strings, and a binary float is rejected.
- The worker claims one queued job with an atomic update, stores an immutable extraction document, and copies the fields onto the reviewed invoice. A second run inserts a new document and leaves the first payload unchanged.
- Mock output is stored with `demonstration_data` true. A clerk cannot read another clerk's processing status.
- A job locked for more than 15 minutes is failed and can be queued again.
- Embedded PDF text is read with pdfplumber. A page with fewer than 20 letters or digits is marked for OCR. PDFium renders a page image.
- The Gemini provider is constructed only when external processing is authorised, and its request has no tools.

### Decisions

- Assumption A-37 sets the 15 minute lock and records that a person may retry a failed job.
- Assumption A-38 sets the 20 character embedded-text minimum and the OCR confidence cap.
- pdfplumber 0.11.11 required pypdfium2 5.15.2, so the earlier 4.30 pin was raised.

### Tests executed

- `ruff check` passed.
- `pytest -q` reported `53 passed` in 6.57 seconds.

### Bugs discovered

- Importing pdfplumber first failed because Application Control blocked `charset_normalizer` extensions. `Unblock-File` on those two files allowed the import. The same extensions are used by the HTTP client.

### Providers not run

- `where.exe tesseract` found no program. A scanned page therefore fails with `ocr_unavailable` and is not sent to a model.
- Gemini was not called in this session. The adapter test used a local fake response. No verification log was written.

### Remaining issues

- Real local OCR and a real model call are still unverified.
- The status screen does not show processing status.
- Phase 7 has not started.

### Next step

Start validation only when the owner asks to continue.

## 2026-11-29 — Local Gemini settings

- Phase: configuration only. No extraction was run.

### Work completed

- Added a gitignored `.env` at the repository root. `GEMINI_API_KEY` is empty so the owner can paste a key.
- That file sets `AI_PROVIDER=gemini`, `GEMINI_MODEL=gemini-3.5-flash-lite`, and `AI_EXTERNAL_PROCESSING_AUTHORIZED=true`.
- Document storage in that file points at `C:/Users/altha/AppData/Local/smartdocs/documents`, outside OneDrive.

### Decisions

- Assumption A-39 records the model id. Question Q-01 stays open for a council-wide answer. This file authorises Gemini on this machine only.

### Tests executed

- None. Settings were not loaded against a live Gemini call.

### Providers not run

- Gemini was not called. The key was not present.

### Next step

The owner pastes the key into `.env`. A later extraction run must be recorded in `docs/VERIFICATION_LOG.md` before it is described as working.

## 2026-11-29 — Validation, approval, and the review screen

- Phase: 7 through 10, plus the review screen from phase 9. A real model was not run.

### Work completed

- Deterministic rules cover required fields, arithmetic, dates, suppliers, purchase orders, thresholds, and duplicates. Amounts stay decimal.
- The uploader can correct, acknowledge a warning, resolve a potential duplicate, and submit. An administrator who did not upload the invoice can approve, return, or reject. Approval runs the rules again.
- A clerk's duplicate hint omits another employee's invoice. CSV cells that look like formulas are prefixed. A safeguard setting is rejected.
- The browser signs in, lists invoices, and reviews one invoice beside its findings. Mock extraction is labelled demonstration data.

### Tests executed

- `ruff check` passed.
- `pytest -q` reported `64 passed` in 8.24 seconds.
- Frontend `tsc -b`, `oxlint`, and Prettier passed.
- A browser session as the synthetic clerk corrected, acknowledged, and submitted invoice `01a22694-965f-750f-b60c-33a2ba772fdc`. An administrator API call then returned `{"workflow_status":"APPROVED"}`.

### Remaining issues

- Tesseract was not run in that session. The Gemini check is a later entry.
- The administrator decision was not clicked in the browser.
- Playwright and Vitest are not part of the suite.

### Next step

Install Tesseract before expecting a scan to reach Gemini.

## 2026-11-29 — Gemini key check

- Phase: extraction provider check. The key stayed in `.env`.

### Work completed

- Confirmed the local settings select Gemini, the authorisation flag is true, and a key is present. The key was not printed.
- Sent one synthetic PDF. The first response omitted several fields. The instruction now names the JSON keys. A second call returned the supplier, invoice number, date, currency, subtotal, tax, and grand total. It did not follow an instruction inside the page to change the total.
- Added tests for a missing key, an HTTP error that must not reveal the key, a float amount, a demonstration flag, and an empty response.

### Tests executed

- `ruff check` passed.
- `pytest -q` reported `67 passed` in 7.51 seconds. The suite used the mock provider, not Gemini.
- The two Gemini calls are in `docs/VERIFICATION_LOG.md`.

### Remaining issues

- Tesseract is not installed, so a scanned page still stops before Gemini.
- The synthetic page had no line items, so the empty line list was not a table test.

### Next step

Install Tesseract before expecting a scan to reach Gemini.

## 2026-11-29 — Gemini only

- Phase: remove the unused on-machine model. Gemini remains the extraction model.

### Work completed

- The worker now selects Gemini, or the mock provider in tests. A provider name from the removed option is rejected at startup.
- Documents no longer describe that option. `docs/FUTURE_UPDATES.md` records why an on-machine model could later keep invoice text off a third-party API.

### Tests executed

- `ruff check` passed.
- `pytest -q` reported `68 passed` in 7.64 seconds. The suite used the mock provider.

## 2026-11-29 — Live account and approval check

- A clerk can now enter one reviewed line when extraction does not return one. Without that line, submission stays blocked.

### Live results

- An administrator created `river.cole@northwind.example`. A short password was refused. The new clerk could not upload until the password was changed, and could not create accounts.
- A text file was refused. A synthetic PDF was extracted by Gemini as INV-7701, GBP 120.00.
- The uploader could not approve. A rejection without a reason was refused. One invoice was rejected and a second was approved. The approved total could not be edited.
- The audit log contains the correction, rejection, and approval. The CSV download succeeded for the administrator.
- In the browser, Ada opened Accounts and created `noah.pell@northwind.example`. That clerk can sign in and must change the password.

### Still incomplete

- A scanned page still stops before Gemini because Tesseract is not installed.
- Five messy extraction cases are not in the verification log.
- Purchase-order maintenance is not on a screen.

## 2026-11-29 — Generated password and one-time account setup

- An administrator creates an account with an email and a role. The password is generated and shown once. It is not written to the audit log.
- The new person signs in and, once only, enters a name, phone number, date of birth, and a password. Existing accounts are not asked for those details.

### Tests executed

- `ruff check` passed.
- `pytest -q` reported `69 passed` in 7.74 seconds. The new test covers a rejected typed password, a mismatched confirmation, a future date of birth, a second setup, and invoice access before and after setup.
- In the browser, an administrator created an account from email and role, and the dialog showed the generated password. The new clerk completed the setup form once. Signing in again did not show that form.

## 2026-11-29 — Sign-in screen

- The unauthenticated screen is one centered card on a plain page. It shows the SmartDocs logo, email, password, and the sign-in button. The page does not scroll.
- Sign-in still uses the existing login call. The screen does not choose a role.

### Tests executed

- `npm run typecheck` and `npm run lint` in `frontend` passed.
- Layout was measured in a headless browser. The card stayed inside the viewport with no page scroll.

## 2026-11-29 — Settings in the account menu

- Settings sits in the account menu, directly above Sign out. It is no longer a link in the top bar.

## 2026-11-29 — Upload dialog and field review

- Upload opens a drag-and-drop dialog and then the invoice page. There is no separate upload page.
- The invoice page shows the original document beside each reviewed field. The badge is `verified` only when the stored checks did not flag that field. The uploader can correct a field, with a reason, through the existing correction call.
- Assumption A-44 records that a verified badge is not an approval.

## 2026-11-29 — Shared page styling

- Every signed-in screen uses the same heading, white card, empty state, and dark primary button. Team and supplier rows sit in one list card. Sign-in errors and the status screen use those same colours.
- Account setup, password change, and upload use the page heading plus a narrow form card.

## 2026-11-29 — Add buttons on Team and Suppliers

- Team and Suppliers put the add action at the top right of the page, matching the CRM team screen. Each button opens the existing create form in a dialog. Editing a supplier uses the same dialog.

## 2026-11-29 — CRM-style workspace

- The signed-in screens use the same chrome as the tour CRM: a white top bar, the product mark on the left, blue active links, a gray page, white cards, and an account menu on the right.
- Sign-in stays a centered card on the same light background, with the dark full-width button.

## 2026-11-29 — Role workspaces

- Administrators get All invoices, Pending approvals, Suppliers, Team, Audit log, and Settings.
- Clerks get a dashboard for upload and review, My invoices for approved uploads, and My profile.
- Each invoice has a log built from stored audit events. The organisation feed re-reads those events every second and does not insert a row for a quiet second.
- Staff deletion requires `STAFF_DELETE_PIN`. An account with uploaded invoices is refused and can be disabled instead.
- Assumptions A-41, A-42, and A-43 record the profile, deletion, and screen decisions.

### Tests executed

- `ruff check` passed.
- `pytest -q` reported `74 passed`.
- Frontend `npm run typecheck` and `npm run lint` passed.
- In the browser, the signed-in clerk opened the dashboard, My invoices, and My profile. The narrow layout showed the menu, and opening it revealed the same sections. Visiting the administrator invoice address returned that clerk to the dashboard.
- Administrator lists, a supplier edit, a profile save, and the audit feed were checked through the API. The open browser was already signed in as the clerk, so those screens were not clicked there.

## 2026-11-29 — Team directory

- The team screen lists members with role filters, a search box, and a settings control on each row. Settings changes the role, enables or disables the account, or starts deletion. Clerks and administrators are the only roles.
- Account setup and the password change sit in the center of the window. That screen does not scroll.
- The date of birth control uses the same card and navy as the rest of the screen. Date, month, and year each switch the calendar body: the days, the twelve months, or the years. A future day cannot be chosen. The saved value is still `YYYY-MM-DD`.

## 2026-11-29 — Invoice read

- A failed read left every reviewed field empty. The invoice pages are drawn on the left without the browser viewer. Extracted fields sit in two columns, with one Edit and one Save at the top right. Each line is the description then its amount, and the totals follow the lines. A green tick means the checks passed. A yellow dot means a field still needs a look, and hovering it shows the stored reason. Extraction also copies a printed tax number, due date, purchase order, discount, and additional charge when the document contains one.

## 2026-11-29 — Approved invoices page

- Administrators have an Approved invoices page. It lists approved invoices 20 at a time and can be searched by invoice number. Clerks still see only their own approved uploads on My invoices.
- Assumption A-57 records the decision. The existing approved list scope is reused.

### Tests executed

- Frontend `npm run typecheck` and `npm run lint` passed. No server rule changed.

## 2026-11-29 — Approval without a reason

- Approve no longer asks for a reason. Return and Reject still do. A high-value total stays visible and does not by itself stop approval.
- Assumption A-56 records the decision.

### Tests executed

- `ruff check` passed.
- `pytest -q` reported `85 passed`.

## 2026-11-29 — Activity timeline and separated audit logs

- An invoice log is a timeline with a coloured dot, the stored sentence, and the time.
- The administrator audit screen separates that feed into Operations, Upload, Changes, and Deletion.
- Assumption A-55 records the grouping. The stored audit rows are unchanged.

### Tests executed

- Frontend `npm run typecheck` and `npm run lint` passed. No server rule changed.

## 2026-11-29 — Invoice pages of 20

- Invoice lists show 20 invoices at a time. Previous and Next ask the server for the next page. A typed invoice number is applied before that page, including the search in the navigation bar.
- Assumption A-54 records the decision.

### Tests executed

- `ruff check` passed.
- `pytest -q` reported `85 passed`.
- Frontend `npm run typecheck` and `npm run lint` passed.

## 2026-11-29 — Compare footer, duplicate mark, and invoice search

- The compare popup is larger, and Proceed anyway stays at the bottom. When the other invoice is already approved or waiting, the button stays visible and disabled.
- A list the caller can already see marks Duplicate found when two invoices share a normalised invoice number. The clerk dashboard, the administrator invoice list, and the navigation bar search by that number.
- Assumption A-53 records the decision.

### Tests executed

- `ruff check` passed.
- `pytest -q` reported `84 passed`.
- Frontend `npm run typecheck` and `npm run lint` passed.

## 2026-11-29 — English month names are dates

- `02 November 2026` is read as 2 November 2026. The printed text stays on the review screen. Numeric dates still follow A-16 and A-47.
- Assumption A-52 records the decision.

### Tests executed

- `ruff check` passed for the date rule.
- `pytest -q` reported `83 passed`.

## 2026-11-29 — A bad model value no longer blanks the invoice

- One unusable amount, currency, or confidence score no longer discards the rest of the extraction. Thousands separators are removed. A JSON number is kept only from its shortest decimal text, and only with at most four decimal places.
- Assumption A-51 records the decision. The failed tax invoice can be read again.

### Tests executed

- `ruff check` passed.
- `pytest -q` reported `83 passed`.
- Frontend `npm run typecheck` and `npm run lint` passed.

## 2026-11-29 — Absent amounts are zero

- Discount, additional charges, and tax that are not on the invoice are reviewed as 0.00. The stored extraction is left empty. Those fields are not treated as low confidence.
- Assumption A-50 records the decision.

### Tests executed

- `ruff check` passed.
- `pytest -q` reported `83 passed`.

## 2026-11-29 — Duplicate compare and proceed

- An open duplicate is shown in light red with Compare beside it. Compare shows both documents and each invoice's status. Approval stays unavailable until Proceed anyway is recorded. Low confidence stays visible and names the unscored field. The acknowledgement buttons are gone.
- Assumption A-49 records the decision.

### Tests executed

- `ruff check` passed.
- `pytest -q` reported `82 passed`.
- Frontend `npm run typecheck` and `npm run lint` passed.

## 2026-11-29 — Same-file fields and compare

- A second upload of a file that was already read copies the stored fields instead of leaving them blank when the new read fails. The earlier extraction is not changed. Compare puts two invoices' fields side by side.
- Assumption A-48 records the decision.

### Tests executed

- `ruff check` passed.
- `pytest -q` reported `81 passed`.
- Frontend `npm run typecheck` and `npm run lint` passed.

## 2026-11-29 — Review field checks

- Due date and tax treatment are not shown on the invoice page. A date such as 17-11-2026 is read as 17 November. A present currency is accepted. A purchase order is checked only when the supplier requires one, and `NA` is not a purchase order.
- Assumption A-47 records the decision. Opening an invoice stores the current checks. An approved invoice is not rewritten.

### Tests executed

- `ruff check` passed.
- `pytest -q` reported `80 passed`.
- Frontend `npm run typecheck` and `npm run lint` passed.

## 2026-11-29 — Delete an unapproved invoice

- A person who can open an invoice can delete it until it is approved. The invoice page asks for confirmation. An approved invoice stays closed to edits and to deletion, including a direct API call.
- Assumption A-46 records the rule. The deletion audit row is kept.

### Tests executed

- `ruff check` passed.
- `pytest -q` reported `80 passed`.
- Frontend `npm run typecheck` and `npm run lint` passed.

## 2026-11-29 — Password rule

- A password needs 8 to 128 characters, a capital letter, a digit, a symbol, and four different letters or digits. The form names each missing part. Assumption A-45 records the rule.

## 2026-11-29 — No supplier purchase-order requirement

- The supplier form no longer has a purchase-order requirement. The server stores that flag as false, including when a request sends true. A printed purchase order is shown and does not block approval.
- Assumption A-61 records the decision.

### Tests executed

- `ruff check` passed for the supplier change.
- `pytest tests/test_validation_rules.py tests/test_workspace.py -q` reported `12 passed`.
- Frontend `npm run typecheck` and `npm run lint` passed.

## 2026-11-29 — No invoice age limit

- An invoice date is no longer flagged for being old. A future date still blocks approval. Assumption A-60 replaces the 90-day age warning in A-08.
- A purchase order is still checked only when that supplier requires one, and only against an open purchase order for the same supplier and currency.

### Tests executed

- `ruff check` passed for the validation change.
- `pytest tests/test_validation_rules.py tests/test_workflow.py -q` reported `21 passed`.

## 2026-11-29 — Audit pages of 25

- The administrator audit log no longer scrolls inside its box. It shows the 25 newest events, and the next page asks for the next 25. A date and time shows only the events stored in that exact second.
- Assumption A-59 records the decision. The four audit tabs still apply.

### Tests executed

- `ruff check` passed for the audit feed.
- `pytest tests/test_audit_feed.py -q` reported `1 passed`.
- Frontend `npm run typecheck` and `npm run lint` passed.

## 2026-11-29 — One invoices page

- Administrators have one Invoices page. It lists every invoice, and a filter limits that list to approved invoices or to invoices waiting for approval. The filter menu uses the same card, type, and navy as the page. The separate Approved invoices and Pending approvals screens redirect to that filter.
- Assumption A-58 records the decision. A clerk's dashboard and My invoices are unchanged.

### Tests executed

- Frontend `npm run typecheck` and `npm run lint` passed. No server rule changed.

## 2026-11-29 — Indian invoice fields, supplier limit, and purchase orders

- Extraction now copies the Indian invoice fields the owner listed: identity, seller, buyer, line GST details, and payment details. A missing required field stays empty. The clerk can type it, and the correction is audited. Request approval stays closed until the checks are clear.
- A low score on the invoice number, supplier, date, line total, tax, or grand total blocks approval until the clerk saves that field. Line items plus tax must match the grand total. An unknown supplier still blocks approval until an administrator adds the supplier.
- Each supplier has an approval limit and a currency. A total above that limit cannot be approved. Existing suppliers have no limit until an administrator enters one.
- An administrator can turn purchase orders on for a supplier. Clerks and administrators can create an open purchase order for that supplier. A matching order is accepted. A missing or invalid order blocks approval only when the switch is on.
- A future date, or a date older than 90 days, is marked "The invoice date is suspicious." A file that does not parse, and a document that is not an invoice, show that error and cannot be submitted.
- Assumptions A-62 to A-68 record the decisions. Rule 46 of the CGST Rules is summarised in the questions file. Signature and IRN are not blocking fields.

### Tests executed

- `ruff check` passed.
- `pytest -q` reported `87 passed`.
- Frontend `npm run typecheck` and `npm run lint` passed.
- The running review screen showed the new missing-field and suspicious-date checks. The supplier form showed the approval limit and the purchase-order switch. The purchase-order page opened and explained that a supplier must have the switch on before an order can be created.

## 2026-11-29 — Clerk actions for a missing field, and customers

- A missing field can be typed, chosen from the invoice lists, copied from the supplier or customer master, calculated, or confirmed absent. Each save is audited. Request a corrected invoice, request clarification, and auto-fill of a state code are not offered.
- Supplier phone, email, due date, amount in words, and payment terms can be left blank. Shipping address, customer GSTIN, and a line HSN, unit, or quantity can be marked not applicable. A tax invoice or proforma still needs a supplier GSTIN. A bill of supply or a non-GST invoice can mark the supplier unregistered.
- The supplier master now stores state, phone, and email. A clerk can search an active supplier and copy those details, or ask an administrator to add a supplier. The request does not create the supplier.
- Customers are a master in the same way as suppliers. An administrator adds and edits the name, GSTIN, billing address, shipping address, and state. A clerk can copy an active customer onto an invoice.
- Assumption A-69 records the decision. IRN, QR, signature, hold, and extra charges are not part of this change.

### Tests executed

- `ruff check` passed.
- `pytest -q` reported `92 passed`.
- Frontend `npm run typecheck` and `npm run lint` passed.
- The customer form showed name, GSTIN, billing address, shipping address, and state. The supplier form showed state, phone, and email. The signed-in administrator had not uploaded the open invoices, so the field actions were not clicked on a live invoice.

## 2026-11-29 — Due date left blank, and no Line 1 field

- A due date the clerk leaves blank is shown as checked, including when the extractor did not score that date. It does not stay as a field that still needs verification.
- The review screen no longer shows a separate Line 1 description field. The other line fields stay.

### Tests executed

- `ruff check` passed for the field badge.
- `pytest tests/test_workflow.py -q` reported `14 passed`.

## 2026-11-29 — Line item table

- Line items are one editable table. The columns are the serial number, product name, HSN/SAC, quantity, rate, GST, total, and status. Total quantity, total GST, and the invoice total sit under the table.
- An empty value the extractor did not return says Not extracted. A confirmed absence still says Left blank, Not applicable, or Unregistered.
- The clerk can edit one row, or set a GST rate, mark HSN or unit not applicable, confirm a zero discount, and calculate taxable value, GST, and the line total for the selected rows. A calculation without a quantity, rate, or GST rate is refused. CGST and SGST are filled when the supplier state matches the place of supply. IGST is filled when they differ. The GST amount is still calculated when either state is missing.
- Invoice 1416's stored extraction has the product, quantity, rate, and line total. It does not have HSN, unit, taxable value, GST rate, or GST amount. Those cells say Not extracted. The extraction JSON was not filled in from the invoice image.
- Assumption A-70 records the decision.

### Tests executed

- `ruff check` passed.
- `pytest -q` reported `94 passed`.
- Frontend `npm run typecheck`, `npm run format`, and `npm run lint` passed.
- The review screen for invoice 1416 showed 14 lines, the product names, Not extracted for HSN and GST, total quantity 17, total GST as Not extracted, and invoice total 53,050.00. The signed-in administrator did not upload that invoice, so the row editor and the bulk editor were not shown.

## 2026-11-30 — Read the printed line columns

- Uploading the same file again copied the first read. That read had left HSN, unit, taxable value, GST rate, and GST amount empty, so the table kept saying Not extracted.
- A stored read that missed all of those columns is no longer copied. Read again calls the model and sends the page image with the text. Assumption A-71.
- Invoice 1416 was read again. The new result has the printed line columns, including HSN 85423100, GST 18, GST amount 1517.80, and line total 9950.00 on the first line. Total GST is 8092.38 and the invoice total is 53050.00.

### Tests executed

- `ruff check` passed for the extraction change.
- `pytest` on the same-file tests reported `3 passed`.
- The Gemini call for invoice 1416 succeeded and stored the 14 line columns above.

## 2026-11-30 — Readable PDF rejected on upload

- The invoice file opens and has 2 pages. The API was checking it with PDFium while another request used the same library. PDFium is not safe across threads, so the upload was reported as corrupt.
- PDF checks and page images now take one shared lock. The file can be uploaded again.

### Tests executed

- `ruff check` passed for the lock.
- `pytest` on the overlapping PDF read and the corrupt-file rejection reported `2 passed`.

## 2026-11-30 — Invoice check layout

- The invoice screen uses the supplied layout on the same white surfaces as the rest of the app. Green, amber, and red are reserved for status. It shows the invoice total, total GST, line count, and duplicate result, with the original document beside Details, Line items, Validation, and History.
- A field that passed says Verified. A field that did not shows that field's reason. A due date left blank says Not specified and Optional. A line is not labelled Needs review on the compact list. Expand still opens the editable line table.
- Request approval stays closed until the server says the invoice is safe to approve. Save draft opens the existing correction form. The history tab uses the stored audit log. Assumption A-72.
- Read again sits beside the original document. The sentence that explained it is no longer shown on the line list.

### Tests executed

- Frontend `npx oxlint` on the review screen, invoice page, and shell passed.
- Frontend `npx tsc -b --pretty false` passed.
- The browser opened the sign-in page. The signed-out session could not open an invoice, so the four tabs were not clicked through.

## 2026-11-30 — Seed accounts

- `python -m scripts.seed` completed after the two seed passwords passed the password policy. It created administrator `ada.okonkwo@northwind.example` and clerk `cara.bennett@northwind.example`. Administrator `ben.shah@northwind.example` already existed, so that password was not changed. The passwords were not printed.

## 2026-11-30 — Accept or reject a supplier request

- An open supplier request has Accept and Reject. Accept opens the supplier form with the requested name and GSTIN filled in. Saving creates the supplier and closes the request. Reject closes the request and does not create a supplier. Assumption A-73.

### Tests executed

- `ruff check` passed for the supplier request change.
- `pytest tests/test_workspace.py -q` reported `8 passed`. The new test covers a clerk refused on accept, an accepted supplier with the requested GSTIN and approval limit, and a second accept refused.
- The first Accept clicks returned 404 because the API process had started before that route existed. The API was restarted on port 8000 and reported application startup complete.

## 2026-11-30 — Confirm invoice date

- Editing the invoice date offers Confirm date. Saving it accepts the printed day and month, so 05-11-2026 is 5 November 2026, and the two-way date warning is cleared. The printed text stays. A date that is not a real day, month, and year is refused. Assumption A-74.
- `pytest` on the ambiguous-date test reported `1 passed`. The API was restarted so the action is available.

## 2026-11-30 — Quieter invoice details

- The details list has no divider lines and uses smaller type. While editing, fields without a tick stay at the top. A field that is changed or confirmed moves into the checked group at the bottom. Assumption A-75.

## 2026-11-30 — Blank discount is zero

- A line discount the extractor left empty was a blocking missing field, which is why every line on invoice 1416 said the discount was missing. A blank discount is now zero and does not block. The line table shows that zero, and Edit on the line can change it. Assumption A-76. `pytest tests/test_validation_rules.py` passed, 11 tests.

## 2026-11-30 — Blank GST split is zero

- A missing CGST, SGST, or IGST is zero and does not raise the GST split warning. The warning remains when one of those amounts is present and the three, with a blank one counted as zero, do not match the total GST. Assumption A-77. `pytest tests/test_validation_rules.py` passed, 11 tests.

## 2026-11-30 — Save and the invoice edit log

- Save is on the invoice edit form, at the top of the form and beside the reason. The invoice history names each saved field, the value it had initially, and the value it was changed to. A line edit stores the previous line value. Assumption A-79. `pytest tests/test_workflow.py::test_an_edit_records_the_initial_value_and_the_new_one` passed.

## 2026-11-30 — Invoice dates use the app calendar

- The invoice date and the due date no longer open the browser calendar. They use the same calendar as the rest of the app, with the selected day in green. A chosen day is stored as a year-month-day date. A due date can be in the future. Assumption A-80.

## 2026-11-30 — Total GST follows the other tax fields

- Total GST is green when it equals CGST plus SGST plus IGST, and red when it does not. A blank component counts as zero. Approve new amount accepts a different figure, and a later edit of those amounts removes that approval. Assumption A-84. `pytest -q tests/test_validation_rules.py` passed, 11 tests.

## 2026-11-30 — Smaller invoice cards

- The invoice screen uses smaller type. Invoice information, supplier details, and buyer details are separate cards in one column. Editing uses those same cards. A settled field has a green border, and the line table sits under the form. Saving still asks for a reason. Assumption A-78.
- Frontend `npx tsc -b --pretty false` passed. `npx oxlint` on the review screen and the invoice page passed.
- In the browser, signed in as a clerk, invoice 1416 showed the three cards stacked, with a green border on settled fields. The original document stayed beside the form.

## 2026-11-30 — One control per field

- An edit field is one control. The due date calendar is on that field, and Leave blank and Calculate from payment terms open from the same field. There is no second Actions menu. Assumption A-79.
- Frontend `npx tsc -b --pretty false` passed. `npx oxlint` on the invoice page passed.
- In the browser, the due date on invoice 1416 is one date field. Opening it lists Calculate from payment terms and Leave blank.

## 2026-11-30 — Optional due date and Confirm date

- The due date is only a date field. It is not required, and it no longer offers Calculate from payment terms or Leave blank. Confirm date is a button on the right of the invoice date. Assumption A-81.
- Frontend `npx tsc -b --pretty false` passed. `npx oxlint` on the invoice page passed.
- In the browser, invoice 1416 shows Confirm date beside 05-11-2026, and the due date is a single date field.

## 2026-11-30 — Confirm a changed invoice date again

- Changing the invoice date after Confirm date clears that confirmation. The field turns white and Confirm date has to be clicked for the new date. Saving records the date change, and records when the confirmation is added or removed. Assumption A-82.
- `pytest tests/test_workflow.py::test_a_changed_confirmed_date_must_be_confirmed_again tests/test_workflow.py::test_an_edit_records_the_initial_value_and_the_new_one -q` reported `2 passed`.
- Frontend `npx tsc -b --pretty false` passed.

## 2026-11-30 — Not mandatory beside the due date

- `.\.venv\Scripts\pytest.exe tests/test_fill.py::test_due_date_not_mandatory_is_logged_as_that_choice -q` reported `1 passed`.
- Frontend `npx tsc -b --pretty false` passed.

## 2026-11-30 — One history entry per save

- A save lists only the fields whose values changed, in the order they were saved, under one history entry. A field sent again with the same value is left out. Assumption A-84.
- `.\.venv\Scripts\python.exe -m pytest tests/test_workflow.py::test_an_edit_records_the_initial_value_and_the_new_one tests/test_workflow.py::test_one_save_lists_only_the_fields_that_changed tests/test_workflow.py::test_a_changed_confirmed_date_must_be_confirmed_again -q` reported `3 passed`.
- Frontend `npx tsc -b --pretty false` passed.

## 2026-11-30 — Calculate the GST sum before approval

- Calculate sits beside Approve new amount. It writes CGST plus SGST plus IGST into Total GST and leaves the field red until Approve new amount is clicked. Assumption A-85.
- Frontend `npx tsc -b --pretty false` passed.

## 2026-11-30 — One Edit button on each line

- The line table no longer shows a status, a checkbox, or Edit selected. Each line keeps Edit. Assumption A-86.
- Frontend `npx tsc -b --pretty false` passed.

## 2026-11-30 — Line items only on their tab

- Details no longer repeats the short line list. The Line items tab always shows the full table, with no Expand control. Assumption A-87.
- Frontend `npx tsc -b --pretty false` passed.

## 2026-11-30 — Validation lists only open checks

- The validation tab no longer shows Currency. A cleared or approved check is left off the list. When nothing is open, the tab says Ready for approval. Assumption A-89.
- Frontend `npx tsc -b --pretty false` passed. `npx oxlint` on the review screen passed.

## 2026-11-30 — Amounts on the details tab

- Details shows CGST, SGST, IGST, Total GST, and the grand total in an Amounts card. A blocking mismatch from the server check is shown in red with that check's explanation. Assumption A-88.
- Frontend `npx tsc -b --pretty false` passed.

## 2026-11-30 — Column totals on the last line

- The line table ends with a Total row. Quantity, rate, discount, GST, and the line total are the sums of those columns, in bold. The list under the table is removed. Assumption A-92.
- `.\.venv\Scripts\python.exe -m pytest tests/test_workflow.py::test_line_summary_sums_each_column -q` reported `1 passed`.
- Frontend `npx tsc -b --pretty false` passed.

## 2026-11-30 — My profile above Sign out

- My profile is in the account menu, directly above Sign out, and is no longer a top-bar link. Assumption A-89.
- Frontend `npx tsc -b --pretty false` passed.

## 2026-11-30 — Open the lines from the grand total

- View each line item sits beside the grand total and opens the Line items tab. The details card does not repeat the table. Assumption A-90.
- Frontend `npx tsc -b --pretty false` passed. `npx oxlint` on the review screen passed.

## 2026-11-30 — Subtotal before GST

- The line totals and the Amounts card show the stored subtotal, the total before GST, and the grand total, the total including GST. Assumption A-91.
- Frontend `npx tsc -b --pretty false` passed. `npx oxlint` on the review screen and the line table passed.

## 2026-11-30 — Supplier approval limit on Amounts

- The Amounts card shows the matched supplier's approval limit at the top right. It is orange when the grand total is below the limit and red when the grand total is above it. A total above the limit still cannot be submitted or approved. Assumption A-92.
- `pytest tests/test_workflow.py::test_review_fields_badge_the_extracted_invoice -q` reported `1 passed`. Frontend `npx tsc -b --pretty false` passed. `npx oxlint` on the review screen passed.

## 2026-11-30 — Tax defaults and one line edit

- CGST, SGST, IGST, and a line GST amount that were not extracted are shown as 0. A low or unknown score names only that field. The line table has one Edit, which makes every column, including HSN, editable, and Save stores the change. Assumptions A-94 and A-95.
- `.\.venv\Scripts\python.exe -m pytest tests/test_validation_rules.py::test_confirmed_duplicate_blocks_and_acknowledgement_cannot_clear_it tests/test_workflow.py::test_absent_amounts_are_stored_as_zero -q` reported `2 passed`.
- Frontend `npx tsc -b --pretty false` passed.

## 2026-11-30 — Document page and zoom controls

- Page and zoom sit in two bordered groups under Original document. A control that cannot move further is grey.
- Frontend `npx tsc -b --pretty false` passed.

## 2026-11-30 — Approval limit is green when satisfied

- The supplier approval limit is green when the grand total is within it, and red only when the grand total is above it. Assumption A-93.
- On invoice 1416 the ₹80,000 limit is shown in green because the grand total is ₹53,050.00.

## 2026-11-30 — Saved confirmation lines up with the panel

- Saved sits in the same inset as the validation text and uses the same green. A failed action stays red.

## 2026-11-30 — Audit log uses a date

- The audit log filter is a date, using the same calendar as an invoice date. A chosen day shows that local day. There is no time. Assumption A-106.
- `pytest tests/test_audit_feed.py -q` reported `1 passed`. Frontend `npx tsc -b --pretty false` passed.

## 2026-11-30 — Names and settings are regular weight

- Team names, supplier-request names, the signed-in name, and invoice titles are regular weight. The settings cog is an outline, and a settings title is regular weight, on every list. Assumption A-108.

## 2026-11-30 — Failed reads can be tried again

- Three invoices failed because the reader was unavailable. The list and the invoice page say that, and Read again queues the same file. An unreadable file does not offer it. Assumption A-110.
- `pytest tests/test_extraction.py::test_stuck_job_is_failed -q` reported `1 passed`. Frontend `npx tsc -b --pretty false` passed.

## 2026-11-30 — Supplier can be changed after it is chosen

- The supplier field stays a list after a supplier is selected, including when the field is green. Another choice replaces the supplier details. Assumption A-111.
- Frontend `npx tsc -b --pretty false` passed.

## 2026-11-30 — Total GST mismatch names both amounts

- Total GST no longer has a Calculate button or a Calculate menu. A mismatch says the amount should be the sum of CGST, SGST, and IGST, but it is showing the entered amount. Approve new amount still saves the shown figure. Until that approval, the mismatch stays blocking. Assumption A-112.
- `pytest tests/test_validation_rules.py::test_a_missing_gst_split_is_zero_and_not_an_alert -q` reported `1 passed`. Frontend `npx tsc -b --pretty false` passed.

## 2026-11-30 — Grand total mismatch names both amounts

- Grand total no longer has a Calculate menu. A mismatch says the amount should be the subtotal minus discount, plus total GST and additional charges, but it is showing the entered amount. Approve new amount still saves the shown figure. Until that approval, the mismatch stays blocking. A one-minor-unit difference stays accepted. Assumption A-113.
- `pytest tests/test_validation_rules.py::test_grand_total_mismatch_names_both_amounts tests/test_validation_rules.py::test_decimal_sum_matches_and_float_boundary_does_not tests/test_validation_rules.py::test_absent_discount_tax_and_charges_are_zero tests/test_validation_rules.py::test_a_missing_gst_split_is_zero_and_not_an_alert -q` reported `4 passed`. Frontend `npx tsc -b --pretty false` passed.

## 2026-11-30 — Supplier settings shows the saved record

- ZAUB THINK DEVOPS LLP was saved with an address, state, phone, and email. A settings dialog that was still open from before that save wrote those fields blank again. The saved details are restored. Opening Settings reloads the current supplier, so the dialog shows the stored values.

## 2026-11-30 — A limit in another currency does not block

- A ₹70,800 invoice against a EUR 8,000,000 supplier limit no longer says the currencies do not match. The limit is still shown. The total is compared only when the invoice uses the same currency. Assumption A-115.
- `pytest tests/test_validation_rules.py::test_threshold_and_negative_total -q` reported `1 passed`.

## 2026-11-30 — Supplier, customer, and purchase-order records cleared

- The owner asked for every supplier, customer, and purchase order to be removed. That deleted 7 suppliers, 2 aliases, 1 supplier request, 2 customers, and 4 purchase orders. Invoices and accounts were not part of that delete.

## 2026-11-30 — Comments stay on what the code does

- Assumption notes were removed from the application and the tests. They remain in `docs/QUESTIONS_AND_ASSUMPTIONS.md`. Function comments now say what the function does.
- Unused code removed: the SQL `sql_in` helper, the GSTIN-shape wrapper, the unused clock formatter, the unused audit-group classifier, and the unused acknowledgement client. The acknowledgement route on the server remains.
- Combined duplicates: the team page uses the shared search icon; invoice review and the invoice page share one GSTIN-field check; tax-total and grand-total approval clearing share one function; the correction line parser and its column map live in one place.
- `ruff check app tests scripts` reported `All checks passed`. `pytest tests/test_workflow.py tests/test_validation_rules.py tests/test_fill.py -q` reported `39 passed`. Frontend `npx tsc -b --pretty false` passed.
