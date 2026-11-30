# AI usage

This file records how AI tools were used to produce SmartDocs. It will be updated when later sessions generate or change code.

## 2026-11-29 — Planning

Tool: Cursor agent, model Grok 4.7.

| Area | What the tool did | What was checked |
| --- | --- | --- |
| Requirements analysis | Turned the project brief into requirement ids, acceptance criteria, and an out-of-scope list. | Compared back to the brief. No extra customer promises were added. Open points went to the questions file. |
| Architecture | Proposed the modular monolith, provider split, state machine, and technology pins. | Release pages for FastAPI, PyMongo, MongoDB, React, Vite, Tailwind, shadcn/ui, React Router, TanStack Query, Zod, google-genai, PyMuPDF, and argon2-cffi were looked up on 29 November 2026. Versions will be rechecked before installation. |
| Database design | Drafted tables, keys, and concurrency controls. | Design review only. No migration has been executed. |
| Security | Drafted the threat list and the role matrix. | Design review only. No security test has been run. |
| Documentation | Wrote the planning documents and Cursor rules. | The owner has not reviewed them yet. |

The agent did not extract any invoice, did not call Gemini, and did not run the application.

## 2026-11-29 — Phase 3 skeleton

The same tool wrote the backend skeleton, the frontend status screen, tests, and the GitHub Actions workflow. Ruff, eight unit tests, and the frontend production build were run by the tool and the results above are from those commands. The owner has not reviewed the generated code.

## 2026-11-29 — MongoDB

The owner chose MongoDB. The same tool rewrote the database access, installed PyMongo 4.20.2, and ran `ruff check` and `pytest -q`. The suite reported 28 passed against the local MongoDB 9.0 service. The API health and readiness requests were then run against that service. The owner has not reviewed the change.

## 2026-11-29 — Gemini environment file

The same tool added a gitignored `.env` with an empty `GEMINI_API_KEY` and selected `gemini-3.5-flash-lite`. It did not call Gemini and did not receive a key.

## 2026-11-29 — Validation and review

The same tool added the validation rules, approval workflow, CSV export, and the sign-in and review screens. It ran `ruff check`, `pytest -q` (64 passed), the frontend typecheck and lint, and a browser session with the mock provider. It did not call Gemini or Tesseract in that session.

## 2026-11-29 — Sign-in screen

The same tool replaced the plain sign-in form with a centered card. It ran the frontend typecheck and lint, and measured the layout in a headless browser. It did not call Gemini.

## 2026-11-29 — Gemini check

The same tool called `gemini-3.5-flash-lite` twice with one synthetic PDF after the owner added a key. It recorded the fields in `docs/VERIFICATION_LOG.md`. It did not print the key and did not send a scanned page.

## 2026-11-29 — Role workspaces

The same tool added the administrator and clerk screens, the profile and supplier edits, staff deletion behind the environment pin, and the invoice history sentences. It ran Ruff, the workspace and account API tests, and the frontend typecheck and lint. It did not call Gemini.

## 2026-11-29 — Shared page styling

The same tool aligned the signed-in screens, sign-in notices, and the status screen to one card, heading, and button treatment. It ran the frontend format, lint, and typecheck, and checked the clerk dashboard, My invoices, and My profile in the browser. The open session was a clerk, so the administrator screens were not opened. It did not call Gemini.

## 2026-11-29 — No supplier purchase-order requirement

The same tool removed the purchase-order requirement from the supplier form and from the invoice checks. It ran Ruff, the validation and supplier tests (12 passed), and the frontend typecheck and lint. It did not call Gemini.

## 2026-11-29 — No invoice age limit

The same tool stopped flagging an old invoice date. A future date still blocks approval. It ran Ruff and the validation and workflow tests (21 passed). It did not call Gemini.

## 2026-11-29 — Audit pages of 25

The same tool paged the administrator audit log at 25 events and added an exact-second time filter. It ran Ruff, the new audit test (1 passed), and the frontend typecheck and lint. It did not call Gemini.

## 2026-11-29 — One invoices page

The same tool replaced the separate administrator invoice screens with one Invoices page and a filter for all, approved, and waiting. It ran the frontend typecheck and lint. It did not call Gemini.

## 2026-11-29 — Approved invoices page

The same tool added an administrator page for approved invoices, using the existing approved list. It ran the frontend typecheck and lint. It did not call Gemini.

## 2026-11-29 — Approval without a reason

The same tool stopped asking for a reason when an invoice is approved. Return and rejection still require one. It ran Ruff and the backend suite (85 passed). It did not call Gemini.

## 2026-11-29 — Activity timeline and separated audit logs

The same tool restyled the invoice log as a timeline and split the administrator audit feed into operations, uploads, changes, and deletions. It ran the frontend typecheck and lint. It did not call Gemini and did not change stored audit rows.

## 2026-11-29 — Invoice pages of 20

The same tool paged every invoice list at 20 rows and applied an invoice-number search on the server before choosing the page. It ran Ruff, the full backend suite (85 passed), and the frontend typecheck and lint. It did not call Gemini.

## 2026-11-29 — Compare footer, duplicate mark, and invoice search

The same tool kept Proceed anyway visible in a larger compare popup, marked repeated invoice numbers on the lists the caller can already see, and added an invoice-number search on the dashboard and in the navigation bar. It ran Ruff, the full backend suite (84 passed), and the frontend typecheck and lint. It did not call Gemini.

## 2026-11-29 — English month names are dates

The same tool taught the date check to read an English month name such as 02 November 2026. It ran Ruff and the validation-rule tests (7 passed). It did not call Gemini.

## 2026-11-29 — A bad model value no longer blanks the invoice

The same tool stopped one rejected model value from discarding the whole extraction. It ran Ruff, the full backend suite (83 passed), and the frontend typecheck and lint. A later read of the uploaded tax invoice uses the existing Gemini setting.

## 2026-11-29 — Absent amounts are zero

The same tool recorded assumption A-50 and reviewed an absent discount, tax, or additional charge as zero. It ran Ruff and the full backend suite (83 passed). It did not call Gemini.

## 2026-11-29 — Duplicate compare and proceed

The same tool added the duplicate comparison and the Proceed anyway record. It ran Ruff, the full backend suite (82 passed), and the frontend typecheck and lint. It did not call Gemini.

## 2026-11-29 — Same-file fields and compare

The same tool copied a stored extraction onto a repeated upload and added the side-by-side field comparison. It ran Ruff, the full backend suite (81 passed), and the frontend typecheck and lint. It did not call Gemini.

## 2026-11-29 — Review field checks

The same tool changed the date, currency, purchase-order, due-date, and tax-treatment checks on the invoice page. It ran Ruff, the full backend suite (80 passed), and the frontend typecheck and lint. It did not call Gemini.

## 2026-11-29 — Unapproved invoice deletion

The same tool added deletion for an invoice that is not approved, with a confirmation dialog. It ran Ruff, the full backend suite (80 passed), and the frontend typecheck and lint. It did not call Gemini.

## 2026-11-29 — Upload dialog and field review

The same tool added the drag-and-drop upload dialog and the reviewed-field badges. It ran Ruff, the new workflow tests, and the frontend typecheck and lint. It did not call Gemini.

## 2026-11-29 — Indian invoice checks

The same tool compared the owner's field list with Rule 46 of the CGST Rules, then added those fields to extraction, review, and the blocking checks. It also added the supplier approval limit and the purchase-order page. It ran Ruff, the full backend suite (87 passed), and the frontend typecheck and lint. It opened the review, supplier, and purchase-order screens in the browser. It did not call Gemini.

## 2026-11-29 — Clerk field actions and customers

The same tool added the clerk's missing-field actions, the customer master, and the extra supplier contact fields. It ran Ruff, the full backend suite (92 passed), and the frontend typecheck and lint. It opened the customer form and the supplier form in the browser. It did not call Gemini.

## 2026-11-29 — Blank due date and Line 1

The same tool made a left-blank due date show as checked, and removed the separate Line 1 description field. It ran Ruff and the workflow tests. It did not call Gemini.

## 2026-11-29 — Line item table

The same tool replaced the per-field line cards with one editable table and changed an empty extraction to Not extracted. It ran Ruff, the full backend suite (94 passed), and the frontend typecheck, format, and lint. It opened invoice 1416 in the browser. It did not call Gemini, and it did not copy HSN or GST from the invoice image into the stored extraction.

## 2026-11-30 — Fresh read of invoice 1416

The same tool stopped a repeated upload from copying a line read that had missed HSN and GST. It sent the page image with the text on a fresh Gemini read of invoice 1416. That call succeeded. The stored lines include the printed HSN, unit, taxable value, GST rate, and GST amount. Ruff passed, and the same-file tests reported 3 passed.

## Owner review checklist

- [ ] Owner has read `docs/REQUIREMENTS.md`.
- [ ] Owner has accepted or corrected the assumptions in `docs/QUESTIONS_AND_ASSUMPTIONS.md`.
- [ ] Owner has accepted the licence-driven rejection of PyMuPDF.
- [ ] Owner has decided whether Gemini may be used with synthetic documents.
- [ ] Later: owner review of generated application code, test results, and verification-log rows.

Do not treat this checklist as complete until the owner marks it. AI assistance is not a substitute for that review.
