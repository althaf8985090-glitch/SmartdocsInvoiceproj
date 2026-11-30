# SmartDocs

SmartDocs is a web application being built for a city council accounts team. It reads supplier invoices, checks them with deterministic rules, and sends them through human correction and human approval.

An invoice was paid twice because invoice data was retyped by hand. SmartDocs exists to reduce that retyping, surface duplicates and inconsistent figures, and keep a record of who changed or approved each invoice. It does not pay suppliers, and it does not approve an invoice by itself.

**Status: review and approval are in the API and the browser.** A clerk can sign in, upload, correct a field, and submit. A different administrator can approve. Extraction uses the Gemini API. One synthetic PDF is recorded in [docs/VERIFICATION_LOG.md](docs/VERIFICATION_LOG.md). Tesseract has not been run, so a scan stops before Gemini. See [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md).

## Read these first

| Document | Contents |
| --- | --- |
| [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) | Confirmed behaviour, scope, and acceptance criteria |
| [docs/QUESTIONS_AND_ASSUMPTIONS.md](docs/QUESTIONS_AND_ASSUMPTIONS.md) | Open customer questions and provisional decisions |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Stack, processing pipeline, workflow, and trade-offs |
| [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) | Document design, money types, and concurrency |
| [docs/SECURITY_AND_PRIVACY.md](docs/SECURITY_AND_PRIVACY.md) | Auth, document privacy, and AI data flow |
| [docs/DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md) | Phased delivery plan |
| [docs/DEVELOPMENT_LOG.md](docs/DEVELOPMENT_LOG.md) | What has actually been done |
| [docs/AI_USAGE.md](docs/AI_USAGE.md) | How AI tools contributed |
| [docs/FUTURE_UPDATES.md](docs/FUTURE_UPDATES.md) | Later options, including an on-machine model |

## Intended shape

- React and TypeScript client for clerks and administrators.
- FastAPI service for authentication, invoices, validation, and reports.
- MongoDB for financial records and audit. Money is Decimal128.
- Private file storage for original documents.
- Local page text, and local OCR when the Tesseract program is installed.
- Gemini is the only extraction model, and only when external processing is explicitly authorised.
- A mock extractor for automated tests, labelled as demonstration data if it is ever shown in the interface.

The design target is hundreds of invoices a week for one council. Measured performance will be published only after it is measured.

## Roles

| Clerk | Admin |
| --- | --- |
| Dashboard for upload, checking, and requesting approval | Invoices, with a filter for approved and waiting, and a CSV report |
| My invoices lists the approved invoices they uploaded | Suppliers, purchase orders, and the team |
| Purchase orders for a supplier an administrator has marked as requiring one | Turns that purchase-order requirement on, and sets each supplier's approval limit |
| Search a supplier or customer while reviewing an invoice, and ask for a new supplier | Customers, in the same way as suppliers |
| Each invoice has a log of upload and approval | Audit log, refreshed from stored events |
| My profile edits name, phone number, and date of birth | Settings edits the same profile fields |
| Cannot approve, administer users, or edit audit history | Cannot approve an invoice they uploaded |

Deleting a staff account requires `STAFF_DELETE_PIN` in the environment. The pin is not shown in the interface. An account that has uploaded an invoice is disabled instead of deleted, so the invoice history stays attached.

## Workflow

Upload, then asynchronous extraction, then clerk review, then submission, then a different person's approval or rejection. Extraction copies the Indian invoice fields. A missing required field can be typed by the clerk, copied from the supplier or customer master, calculated, or confirmed absent where that is allowed. The check screen shows the original document beside details, line items, validation, and history. A field that still needs a look names that problem. Line items are one table. An empty extraction says Not extracted. The clerk can edit one line or the selected lines. Each of those saves is audited. Request approval stays closed until those fields are present and the checks are clear. A total above that supplier's approval limit cannot be approved. A future or unusually old invoice date is marked suspicious. An unreadable, corrupt, or non-invoice file shows that error and cannot be submitted. Until an invoice is approved, a person who can open it can delete it after confirming. Approved financial fields become read-only and cannot be deleted. A provider outage can be retried. It is not an automatic rejection.

## Verified on 29 November 2026

From `backend`, using Python 3.15.2:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\python -m ruff check .
.\.venv\Scripts\python -m ruff format --check .
.\.venv\Scripts\python -m pytest -q tests/test_passwords.py tests/test_normalise.py tests/test_ids.py
```

That pytest command reported `8 passed`. It covers the password policy, supplier and invoice-number normalisation, and UUID version 7. It was run before the database change and does not by itself cover MongoDB.

Later the same day, from `backend`:

```powershell
.\.venv\Scripts\python -m pytest -q tests/test_auth_policy.py tests/test_passwords.py tests/test_normalise.py tests/test_ids.py tests/test_auth_api.py tests/test_schema.py tests/test_health.py
```

That command reported `16 passed, 5 skipped`. It was run before the account API tests were connected to MongoDB. The skipped tests were the account API, schema, and health tests.

From `frontend`, using Node 26.13.0:

```powershell
npm install
npm run typecheck
npm run lint
npm run format:check
npm run build
```

The production build completed after Windows allowed the Vite native binding. The first attempt was blocked by Application Control.

## MongoDB, 29 November 2026

The owner chose MongoDB. PyMongo 4.20.2 was installed in `backend\.venv`. The Windows service `MongoDB` was already running from `C:\Program Files\MongoDB\Server\9.0\bin\mongod.exe`. It is a standalone server, so related writes run in order and a warning is logged.

From `backend`:

```powershell
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\python -m ruff check .
.\.venv\Scripts\python -m ruff format --check .
.\.venv\Scripts\python -m pytest -q
```

`ruff check` passed. `pytest -q` reported `28 passed` in 2.93 seconds. That includes lockout, a deactivated session, a clerk denied on an administrator route, ignored role fields, the last administrator, password reset, Decimal128 money, and the approved-invoice identity index. The tests use the database name `smartdocs_test` and drop that database.

## Not run yet

- The worker and the seed script.
- Any invoice extraction. There is no accuracy figure.

The API was started once from `backend` with `MONGODB_URI=mongodb://localhost:27017`, `MONGODB_DATABASE=smartdocs`, and `STORAGE_PATH` under the Windows temporary directory. `GET /api/v1/health` returned `{"status":"ok","service":"smartdocs-api"}`. `GET /api/v1/ready` returned `{"status":"ok","database":"ok"}`.

`docs/VERIFICATION_LOG.md` will be created when a real extraction run exists.

## Local setup

A gitignored `.env` is already at the repository root. Paste the Gemini API key on the `GEMINI_API_KEY=` line in that file, with no quotes. Do not paste it into `.env.example`. `STORAGE_PATH` points at `C:/Users/altha/AppData/Local/smartdocs/documents`, outside OneDrive. MongoDB must be reachable at `MONGODB_URI`. From `backend`:

```powershell
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

The seed script was run on 30 November 2026 with `.\.venv\Scripts\python -m scripts.seed` after `SEED_ADMIN_PASSWORD` and `SEED_DEMO_PASSWORD` were set. It created `ada.okonkwo@northwind.example` as an administrator and `cara.bennett@northwind.example` as a clerk. `ben.shah@northwind.example` already existed, so that password was left unchanged. A new seed account must change its password at the first sign-in. The script refuses a missing or placeholder password and does not print the password.

The frontend dev server was started with `npm run dev`. It proxies `/api` to `http://localhost:8000`. The status page then showed the API as reachable and MongoDB as ready.

## Demonstration

There is no live deployment.

## Licence

A licence has not been chosen. See question Q-12 in the assumptions document.
