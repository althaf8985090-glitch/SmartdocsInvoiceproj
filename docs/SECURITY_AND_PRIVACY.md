# Security and privacy

Status: planning baseline, 29 November 2026. Controls described here are design commitments. They are not implemented yet, and this document does not claim certification against any regulation.

## 1. Assets

| Asset | Sensitivity |
| --- | --- |
| Invoice documents and extracted financial data | Confidential supplier and council financial information |
| Supplier master and purchase orders | Internal commercial data |
| Password hashes and session token hashes | Authentication secrets |
| Gemini API key, when one exists | Credential. Server only |
| Audit log | Integrity matters as much as confidentiality |

Public demonstration deployments, if they are ever authorised, use synthetic documents only.

## 2. Threats considered

| Threat | What we will do |
| --- | --- |
| Stolen password | Argon2id, no hash in API responses, login throttling, session revocation |
| Session theft by script | HttpOnly session cookie, no long-lived token in local or session storage |
| Cross-site request on a cookie session | `SameSite=Lax` plus a CSRF header on every state-changing request |
| Forged role or validation status in JSON | Server loads the user and recomputes validation. Client fields of that kind are not trusted |
| Insecure object reference | Invoice and document queries include the caller's scope predicate |
| Self-approval | Service check and a database backstop |
| Duplicate payment race | Identity locks and a partial unique index inside the approval transaction |
| Malicious upload | Size cap, page cap, magic-byte and parser checks, stored under a generated key, never executed, `X-Content-Type-Options: nosniff` |
| Path traversal in filenames | Display name is a sanitised basename. The storage key is a UUID path segment |
| Query injection | PyMongo sends structured documents. Invoice text is not concatenated into a query |
| Prompt injection on a document | Model has no tools. Document text is delimited data. Output must match the schema. Strings from the model are not executed and are not turned into system instructions |
| Silent cloud transfer | Default provider is local. Gemini requires two explicit settings. Provider failure does not fall over |
| CSV formula injection | Export prefixes formula-leading cells |
| Audit tampering through the app | No update or delete audit route. Business change and audit insert share a transaction |
| Error leakage | Stable error codes to the client. Stack traces, SQL, storage paths, and key material stay in server logs |
| Account lockout of the last admin | Demotion and deactivation of the final active admin are refused |
| Cross-clerk invoice disclosure via duplicate hints | Unauthorised matches return method and a restricted summary, not the other document's contents |

## 3. Authentication

- Passwords are hashed with Argon2id. The installed argon2-cffi 25.1.0 default is 64 MiB, 3 iterations, and parallelism 4, which is above the OWASP floor of 19 MiB, 2 iterations, and parallelism 1. `hasher_meets_minimum` locks that floor into a unit test. The hash string records its parameters so a later login can rehash if the recommendation changes.
- A password must be 8 to 128 characters, contain a capital letter, a digit, and a symbol, use at least four different letters or digits, and must not be one of the placeholder values in `app/core/passwords.py`. The refusal names each missing part and does not repeat the password. The seed script uses that rule and does not print the password.
- New and reset passwords set `must_change_password`. The temporary password is displayed once to the admin and is not written to the audit log.
- Login errors use one message for unknown email, bad password, and inactive account.
- After five failures for the same email and source within the window, further attempts wait 15 minutes.
- Logout revokes the server session.
- Deactivation revokes all sessions for that user in the same transaction as the status change.
- Absolute session lifetime is 12 hours. Idle lifetime is 60 minutes. Both are environment settings (assumption A-29).

## 4. Authorisation

Every invoice, document, report, user, supplier, purchase-order, setting, and audit route depends on a server-side principal.

| Action | Clerk | Admin |
| --- | --- | --- |
| Read own invoice and its document | Yes | Yes |
| Read another person's invoice | No | Yes |
| Correct and submit own invoice | Yes | Only if they uploaded it, and they still cannot approve it |
| Approve, reject, return | No | Yes, except their own upload |
| Manage users, suppliers, and settings | No | Yes |
| Create a purchase order for a supplier that requires one | Yes | Yes |
| Read active suppliers and customers in order to fill an invoice | Yes | Yes |
| Ask for a new supplier | Yes | Yes |
| Create or edit a customer, or accept or reject a supplier request | No | Yes |
| Read audit and export reports | No | Yes |

Frontend route guards mirror this table so people do not see impossible actions. Tests call the API without the UI.

## 5. Document privacy

- Bytes live outside the web root.
- `GET /api/v1/invoices/{id}/document` checks the same scope as invoice detail and streams the file.
- Logs record invoice id, storage key, size, and mime type. They do not record the file body or the full extraction JSON at info level.
- Bank-account values are not part of the stored schema. If a provider returns them, the mapper drops those keys before persistence (assumption A-27).

Development storage is a private directory named by `STORAGE_PATH`. It must sit outside OneDrive. Deleting that directory deletes the files. Production retention needs a private object store with backups. The application will not describe the local directory as durable production storage.

## 6. AI privacy

| Mode | Data leaves the council machine |
| --- | --- |
| `gemini` | Yes. Page text and the extraction prompt are sent to Google. Allowed only when `AI_EXTERNAL_PROCESSING_AUTHORIZED=true`. |
| `mock` | No model call. Used by tests and a labelled demonstration. |

Users cannot override the provider from the browser. The settings screen can display the active provider and the external-processing flag as read-only facts.

Synthetic invoices are the only acceptable input for cloud experiments until Q-01 is answered. The verification log must name the provider actually used.

## 7. Audit

Application events written to `audit_logs`:

- Login success, login failure without secrets, logout.
- User create, role change, activate, deactivate, password reset initiated, profile update, and staff deletion. The deletion pin is not stored.
- Upload, extraction start, extraction success, extraction failure.
- Field correction, line-item change, supplier match.
- Duplicate detection and duplicate resolution.
- Validation run, warning acknowledgement, and proceeding despite a duplicate.
- Submit, return, approve, reject, and deletion of an invoice that is not approved. The audit row is kept.
- Supplier, alias, and purchase-order changes.
- Setting changes.
- Report export, including filter summary and row count, not the whole file body.

Diagnostic logs are separate. They carry the correlation id and error code. They are for operators. They are not the financial history, and they are not presented as immutable.

The application will not claim that audit rows are hash-chained or tamper-evident. That control is not in this design.

## 8. Security testing planned

The test phase will cover, with MongoDB where the database is the control:

- Clerk approval is forbidden.
- Clerk access to admin routes and to another clerk's invoice and document is forbidden.
- Admin self-approval is forbidden.
- A deactivated user's cookie fails.
- A body field that claims `role=admin` does not change the principal.
- Invalid transitions fail.
- Missing fields and confirmed duplicates fail approval.
- Approved invoices reject financial edits.
- Two concurrent approvals of one invoice identity cannot both succeed.
- Hostile filenames and oversized or mislabelled files are rejected.
- A CSV cell beginning with `=` is neutralised.

## 9. Production hardening still outside the MVP implementation

- TLS termination and a real cookie `Secure` flag.
- Managed MongoDB backups and a private bucket with server-side encryption.
- Database privileges that prevent the runtime role from altering audit rows.
- Secret injection from a hosting provider rather than a shared `.env` file.
- A reviewed data-processing agreement before any live invoice is sent to Gemini.
- Dependency update policy and a vulnerability scan in CI.
- Rate limits on upload volume per user, beyond the global file-size cap, if a public demo is exposed.

## 10. Known security limits of this design

- A person who can modify the database or the document volume can alter history. Application audit is not a hardware-backed log.
- CSRF protection is wired for sign-in and the other account changes: the CSRF cookie must match the X-CSRF-Token header. A person who can run script on the SmartDocs origin can still act as the signed-in user.
- Page text for a real extraction is sent to Google. That is the privacy cost of the current provider. `docs/FUTURE_UPDATES.md` describes an on-machine model as the later way to keep that text on the council machine.
- A developer machine that syncs the storage directory through a personal cloud folder would copy the files as well. `STORAGE_PATH` must sit outside folder sync if real invoices are ever used. This workspace currently lives under OneDrive, so demonstration work must keep using synthetic files.
- Tesseract reads scanned pages on this machine before any model call. A missing program stops the job. It does not send the scan to Google.
