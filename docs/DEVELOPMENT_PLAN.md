# Development plan

Status: 29 November 2026. Phases 1 and 2 are documented. Phase 3 and Phase 4 are in the tree and use MongoDB. The backend suite reported 28 passed against the local MongoDB 9.0 service.

Each phase inspects the repository first, implements one slice, runs the tests that exist for that slice, and updates [DEVELOPMENT_LOG.md](DEVELOPMENT_LOG.md). Commands are added to the root README only after they have been run successfully.

## Phase 1. Requirements

Exit criteria: requirements, confirmed items, and assumptions are written, and open questions are marked as open.

Status: complete, pending owner review. Deliverables are [REQUIREMENTS.md](REQUIREMENTS.md) and [QUESTIONS_AND_ASSUMPTIONS.md](QUESTIONS_AND_ASSUMPTIONS.md).

## Phase 2. Architecture

Exit criteria: stack, module boundaries, extraction interface, validation severities, state machine, security boundaries, and database design are documented, including trade-offs.

Status: complete, pending owner review. Deliverables are [ARCHITECTURE.md](ARCHITECTURE.md), [DATABASE_DESIGN.md](DATABASE_DESIGN.md), [SECURITY_AND_PRIVACY.md](SECURITY_AND_PRIVACY.md), this plan, the development log, the root README, and the Cursor rules.

## Phase 3. Project initialisation

- Create `backend` and `frontend` projects with the pinned stack from the architecture document, after a fresh compatibility check.
- Add Ruff, ESLint, Prettier, and strict TypeScript.
- Add `.env.example` and `.gitignore`. Exclude `.env`, storage, virtual environments, and model caches.
- Run the API, worker, and frontend on the host, with MongoDB on localhost. Document files stay in a private directory outside OneDrive.
- Create MongoDB indexes from the application on first connection. There is no migration tool.
- Add a pytest setup that uses MongoDB for database tests. GitHub Actions should use a MongoDB service container.
- Add the CI workflow skeleton once a test can run.
- Seed script skeleton that refuses missing or placeholder passwords.

Status: code written for MongoDB. Backend lint passed. `pytest -q` reported 28 passed against MongoDB 9.0 on this PC. The frontend typecheck, lint, format check, and production build passed earlier the same day, before the status-screen wording changed to MongoDB. Details are in the development log.

Exit criteria: a clean machine can start an empty authenticated shell only if we actually do that in this phase. Phase 3 does not include sign-in. The status screen is not an accounts workflow.

## Phase 4. Authentication and authorisation

- Users, sessions, login, logout, current user, password change.
- Admin user creation, role change, activation, and last-admin protection.
- Audit events for those actions.
- Tests for lockout behaviour at the service level, deactivated sessions, clerk denial on an admin route, and ignored client role fields.

Status: code written. The account API tests passed against the local MongoDB service. Details are in the development log.

Exit criteria: the Phase 4 tests have been executed and the results are in the development log. That exit criterion is met for the tests that exist. The API process answered health and readiness. Sign-in has not yet been exercised from a browser.

## Phase 5. Invoice intake

- Local document store, upload validation, hashing, invoice and document rows, authorised download.
- List endpoint with server-side pagination and clerk scoping.
- Tests for bad types, oversize files, path-like names, cross-clerk reads, and hash stability.

Status: implemented. `pytest -q` reported 38 passed, including the intake tests. The upload response is `UPLOADED` with a queued job. The worker does not claim jobs yet. Details are in the development log.

## Phase 6. Extraction

- Shared Pydantic extraction schema and provider interface.
- Mock provider for tests.
- Page classifier, pdfplumber text, pypdfium2 raster, Tesseract OCR.
- Gemini provider behind the authorisation flag, with schema validation, timeout, and a retryable failure.
- Worker loop, stuck-job recovery, and preservation of extraction JSON.
- Processing-status API.

Exit criteria: mock-provider tests pass in CI. A Gemini run is marked verified only after it is written into `docs/VERIFICATION_LOG.md`. If Gemini cannot be run, the log records the blocker and the pipeline is still complete for the mock provider and for text extraction unit tests.

Priority if time is short: one working local path, not three half-connected providers. Gemini can remain a complete, uncalled adapter until credentials and permission exist.

Status: Gemini is the only model. The mock provider remains for tests. One synthetic Gemini call is in `docs/VERIFICATION_LOG.md`. Tesseract is not installed on this PC.

## Phase 7. Validation and duplicates

- Rule functions and severity mapping from the architecture document.
- Supplier normalisation and exact matching.
- Purchase-order checks.
- Date rules, including ambiguous numeric dates.
- Currency-specific thresholds.
- Four duplicate layers, including the approval-time identity rule at service level.
- Warning acknowledgement and duplicate resolution.
- Unit tests for each rule boundary. Decimal tests use values that binary floats would distort.

Status: implemented. Boundary tests passed in the suite of 64.

## Phase 8. Workflow

- Submit, return, reject, approve.
- Version conflicts.
- Separation of duties.
- Transactional revalidation.
- Concurrent approval test against MongoDB.
- Approved-record immutability.
- Audit coverage for the transitions.

Status: implemented. The suite covers self-approval, a stale version, a confirmed duplicate, and an approved record.

## Phase 9. Frontend

- Sign-in, role-based shell, dashboards from live counts.
- Upload with progress and polling.
- Invoice list.
- Two-pane review, corrections, validation panel, original values beside edits.
- Approval actions with confirmation and mandatory reasons.
- Supplier, purchase-order, user, audit, report, and settings screens.
- Loading, empty, and error states.
- Vitest coverage for form behaviour, role navigation, and error display.

The UI is verified in a browser before this phase is called complete: sign in as both roles, upload, correct, submit, and decide an invoice.

Status: the clerk path was used in the browser on 29 November 2026: sign in, open a mock extraction, correct tax treatment, acknowledge the old date, and submit. The administrator approval of that invoice was completed through the API because a second password entry in the browser was not completed. Vitest is not installed.

## Phase 10. Reporting and settings

- CSV exports with formula neutralisation and audit.
- Admin edits for the configurable settings only.
- Tests that a clerk cannot export and that a safeguard key is rejected if someone posts it.

Status: implemented and included in the 64 passed tests.

## Phase 11. Verification

- At least ten synthetic invoice scenarios, including the messy cases in the brief, generated into `sample-invoices/`.
- Ground-truth JSON used only by tests and the verification log.
- Automated security tests from the security document.
- One Playwright path: clerk login, upload of a fixture, mocked or local extraction, correction, submit, second-user approval.
- `docs/VERIFICATION_LOG.md` filled only with runs that happened.
- `docs/KNOWN_LIMITATIONS.md` updated from those runs.

## Phase 12. Installation and delivery

- Follow the README from an empty checkout and fix the README where it drifts.
- Run migrations, seed, backend tests, frontend checks, and the production frontend build.
- Confirm CI on a non-paid mock configuration.
- Deploy only if the owner authorises a specific host. Otherwise write a local demonstration script.
- Finish `docs/API_DOCUMENTATION.md`, `docs/AI_USAGE.md`, and `docs/TESTING.md` so they match the code.

## Working agreements

- Do not regenerate the repository to escape a bug.
- Do not reset the database destructively unless the owner asks.
- Do not push, publish, or send a document to an external model unless the owner asks.
- Keep commits logical once the owner asks for commits. Planning files may be committed only on request.
- If a session is running out of context, update this plan and the development log before stopping.

## Immediate next step after review

Phase 3, starting with a compatibility recheck and the backend project skeleton. No invoice feature work is bundled into that step.
