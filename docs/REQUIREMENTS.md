# SmartDocs requirements

Status: planning baseline, 29 November 2026. Implementation has not started.

This document separates confirmed customer requirements from later design choices. Design choices and unverified customer points live in [QUESTIONS_AND_ASSUMPTIONS.md](QUESTIONS_AND_ASSUMPTIONS.md). If those documents disagree, the confirmed section of this file wins.

## 1. Problem

A city council accounts team receives hundreds of supplier invoices each week as machine-readable PDFs, scanned PDFs, and image files. Staff retype them into the payment system. Retyping causes delay, transcription errors, and duplicate payment. One invoice has already been paid twice.

SmartDocs is a small web application that reads supplier invoices into structured data, checks that data with deterministic rules, and routes it through human review and human approval. The system does not pay suppliers and does not approve invoices by itself.

## 2. Users

Two roles are confirmed.

| Role | Purpose |
| --- | --- |
| Clerk | Accounts payable user. Uploads and corrects invoices, then submits them for approval. |
| Admin | Approver and administrator. Reviews the whole invoice population, decides approval, and manages users, suppliers, purchase orders, settings, audit, and reports. |

One person may hold only one role. An admin who uploads an invoice is still the uploader of that invoice and cannot approve it.

## 3. Confirmed behaviour

### 3.1 Clerk

A clerk can:

- Log in securely.
- Upload invoices.
- See invoices they uploaded.
- Read AI-extracted data and the original document.
- See missing or incorrect fields and validation warnings.
- Correct or complete fields, with a reason where the workflow requires one.
- Resolve or acknowledge warnings that the rules allow them to close.
- Submit an eligible invoice for approval.
- Track workflow and validation status.
- Read the history of their own invoices.

A clerk cannot:

- Approve an invoice.
- Make the final rejection decision.
- Manage employee accounts.
- Change system-wide business rules.
- Change or delete audit logs.
- Read invoice records they are not allowed to see.
- Bypass validation or approval rules, including by calling the API directly.

### 3.2 Admin

An admin can:

- Log in securely.
- View all invoices, original documents, extracted data, corrections, and warnings.
- Approve an eligible invoice.
- Reject an invoice with a mandatory reason.
- Return an invoice to a clerk for correction.
- Create employees, activate or deactivate them, and change roles.
- Manage suppliers and internal purchase-order records.
- Configure the validation thresholds that are defined as configurable.
- View audit logs.
- Generate and download reports.

### 3.3 Separation of duties

The user who uploaded an invoice cannot approve that same invoice. The API and the approval transaction enforce this. Hiding a button is not the control.

The application must also refuse an administrative change that would leave it with no active administrator.

### 3.4 Incomplete invoices

Missing required fields keep an invoice incomplete. Each missing field is identified. The invoice goes to human review. A clerk can fill or correct the field. The correction is checked against the original document or authorised supplementary evidence. All validation rules run again after the change. Approval stays closed until the required information is present.

Every manual correction records an audit entry with invoice id, field name, previous value, new value, user id, timestamp, and the reason where a reason applies.

The original AI extraction result is preserved. Reviewed values are stored separately and never overwrite that result.

### 3.5 Review flags

The system flags an invoice for human review when any of these apply:

- Low extraction confidence on an important field.
- Uncertainty about the invoice number, supplier, invoice date, line totals, tax, or grand total.
- Arithmetic that does not balance.
- Unknown or unmatched supplier.
- Amount above the configurable approval threshold for that currency.
- Missing required purchase-order reference, or an invalid one.
- Invoice date in the future, or older than the configured maximum age.
- A potential duplicate.
- Important information that is ambiguous or contradictory.

Each warning has a plain-language explanation. A warning cannot disappear without a recorded resolution or acknowledgement.

### 3.6 Rejection and blocking

Clear rejection conditions are:

- A duplicate that an authorised person has confirmed.
- A corrupted document.
- A document that remains unreadable after reasonable extraction attempts.
- A document confirmed to be something other than an invoice.

A temporary failure, including an unavailable AI provider, is a retryable processing error. It is not an automatic rejection.

A potential duplicate is investigated before anyone classifies it as confirmed.

Approval is refused while a blocking condition is unresolved.

### 3.7 Human approval

An invoice that passes the checks can be presented as safe to approve. Safe to approve is not an approval.

A person with the admin role, who did not upload that invoice, performs the approval. The model cannot approve. The system cannot execute a payment.

The approval operation revalidates the invoice before it commits. After approval, the financial record is read-only. Exceptional correction of an approved invoice is outside this MVP, so the application provides no path that silently changes an approved record.

### 3.8 Document diversity

Suppliers do not share one template. New suppliers appear over time. Extraction cannot depend only on fixed templates or supplier-specific regular expressions. The pipeline must accept different layouts, tables, date formats, and number formats, and it must be able to grow to other languages. A PDF cannot be assumed to contain embedded text.

## 4. Scope

### In scope

- Authenticated, role-based web application for clerks and admins.
- Upload and private storage of PDF, PNG, and JPEG invoices.
- Provider-independent extraction. Gemini is the only model. Tests use a mock provider and do not need a paid key.
- Deterministic financial and business validation.
- Duplicate detection at file, invoice-identity, and potential-match levels, repeated inside the approval transaction.
- Human correction, submission, return, rejection, and approval.
- Append-only audit through the application.
- CSV reports.
- Synthetic demonstration data and automated tests.

### Out of scope

- Bank payments, payment files, and supplier bank-detail storage.
- ERP or council finance-system integration.
- Email inbox monitoring and public self-registration.
- Multi-council tenancy.
- Multi-level approval chains.
- Native mobile applications.
- Credit notes as a supported document type.
- More than one invoice inside a single uploaded file.
- Custom model training.
- Redis, Celery, Kubernetes, or a microservice split.
- Cryptographic audit immutability or a claim of regulatory certification.

## 5. Functional requirements

| ID | Requirement |
| --- | --- |
| FR-01 | A user with valid credentials and an active account can log in. A deactivated account cannot continue an existing session. |
| FR-02 | Passwords are stored only as Argon2id hashes. |
| FR-03 | An admin can create a user, assign clerk or admin, and activate or deactivate the account. |
| FR-04 | The last active admin cannot be deactivated or demoted. |
| FR-05 | A clerk or admin can upload one PDF, PNG, or JPEG within the configured size and page limits. |
| FR-06 | The server checks file content, not only the filename or the browser-supplied type. |
| FR-07 | Each stored file has a SHA-256 hash and a generated storage key. |
| FR-08 | Document preview and download require an authorised session. |
| FR-09 | Processing runs outside the upload request. The interface stays usable and shows status. |
| FR-10 | A provider outage or timeout ends in a retryable failure state. |
| FR-11 | Extraction returns the standard schema. Missing values stay null. The model is instructed not to invent values. |
| FR-12 | The original extraction payload is immutable. Corrections update the reviewed invoice only. |
| FR-13 | Validation is deterministic, versioned with the invoice, and independent of the model. |
| FR-14 | Required fields, arithmetic, supplier match, purchase order, dates, currency thresholds, and duplicates are separate rules. |
| FR-15 | Monetary values use decimal arithmetic. Amounts in different currencies are never added or compared as if they were the same currency. |
| FR-16 | A currency with no configured threshold produces a review flag. |
| FR-17 | Exact file matches, supplier-plus-invoice-number matches, and weaker composite matches are distinguished. |
| FR-18 | Duplicate responses do not reveal another employee's invoice contents to a user who cannot open that invoice. |
| FR-19 | Workflow status and validation status are separate and change only through defined transitions. |
| FR-20 | Submit, return, approve, and reject check role, ownership, state, version, and current validation. |
| FR-21 | Approval locks the invoice, revalidates it, and rechecks duplicates in the same database transaction. |
| FR-22 | Two approvals of the same supplier invoice identity cannot both commit. |
| FR-23 | A stale invoice version cannot be approved after someone else has changed it. |
| FR-24 | Manual corrections bump the version, revalidate, and retire acknowledgements made against the previous version. |
| FR-25 | Approved financial fields and line items cannot be edited through the application. |
| FR-26 | Admins can maintain suppliers, aliases, and internal purchase orders. Referenced suppliers are deactivated rather than deleted. |
| FR-27 | Admins can change the configurable thresholds listed in the assumptions document. They cannot switch off separation of duties, duplicate blocking, required-field blocking, audit append-only behaviour, or approval revalidation. |
| FR-28 | Dashboard counts and currency totals come from the database and respect the caller's visibility. |
| FR-29 | CSV exports are filtered, authorised, formula-injection safe, and audited. |
| FR-30 | Audit entries for the events listed in the security document are written with the business change where a single transaction is appropriate. |

## 6. Non-functional requirements

| ID | Requirement |
| --- | --- |
| NFR-01 | The design target is hundreds of invoices a week, with interactive list and review screens. Measured timings will be recorded only after they are measured. |
| NFR-02 | Lists are paginated and filtered on the server. |
| NFR-03 | Financial validation is unit-tested without a model present. |
| NFR-04 | API integration tests that depend on MongoDB indexes run against MongoDB. |
| NFR-05 | Continuous integration uses the mock extraction provider and does not require a paid model key. |
| NFR-06 | Secrets stay in environment variables or a secret store. They are not written into the repository. |
| NFR-07 | The default deployment path does not transmit invoice bytes to a third-party model. |
| NFR-08 | User-facing errors explain what the person can do next and omit stack traces, paths, and secrets. |
| NFR-09 | The review screen is usable from the keyboard, uses text as well as colour for warnings, and is laid out for side-by-side desktop review. |
| NFR-10 | Developer-authored functions carry documentation that explains purpose and, where relevant, the business rule. |
| NFR-11 | Demonstration data is synthetic. Real supplier invoices are not committed. |

## 7. Acceptance criteria

The product is functionally complete only when every item below has been demonstrated or explicitly marked incomplete, with the reason.

1. An admin can create a clerk, and that clerk can log in.
2. A clerk can upload a supported invoice.
3. At least one real extraction provider returns structured invoice data.
4. A readable PDF and a scanned document both pass through the implemented pipeline.
5. Extracted fields appear beside the original document.
6. Missing and uncertain fields are visible.
7. A clerk can correct a field, and the audit log records the correction.
8. An arithmetic mismatch is detected and explained.
9. An unknown supplier is flagged.
10. A required or invalid purchase order is identified.
11. Future and unusually old dates are flagged.
12. A high-value invoice is flagged, and approval of it requires an approver reason.
13. An exact file duplicate and a supplier-plus-invoice-number duplicate are detected.
14. A potential duplicate can be investigated.
15. A confirmed duplicate cannot be approved.
16. Missing required data blocks approval.
17. A clerk can submit an eligible invoice.
18. A different admin can approve or reject it.
19. The uploader cannot approve it, including by a direct API call.
20. An approved financial record cannot be silently edited.
21. An admin can read the audit log and download a CSV report.
22. Data is still present after a restart.
23. The important business rules have automated tests that have actually been run.
24. At least five invoice cases, including messy documents, are recorded in the verification log from real runs.
25. A new developer can follow the README on a clean machine.
26. Assumptions, limitations, and AI assistance are documented.
27. No secret or confidential invoice is in the repository.
28. A local demonstration procedure is real. A live URL is published only after the deployment has been opened and checked.

## 8. Traceability

Later phases should keep requirement ids stable. Tests and verification-log rows should name the FR or acceptance item they cover. A requirement that cannot be implemented stays in this file and is repeated in the known-limitations document once that document exists.
