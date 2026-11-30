# API

Base path: `/api/v1`. Errors are `{"error": {"code", "message"}}`. Amounts are decimal strings. A state-changing request sends `X-CSRF-Token` matching the `smartdocs_csrf` cookie.

| Method | Path | Who |
| --- | --- | --- |
| POST | `/auth/login` | Anyone with the CSRF cookie |
| POST | `/auth/logout` | Signed in |
| GET | `/auth/me` | Signed in |
| PATCH | `/auth/profile` | Signed in, after setup. Name, phone, and date of birth. Email and role are rejected. |
| POST | `/invoices` | Clerk or admin. Multipart field `file`. Returns 202. |
| GET | `/invoices` | Own invoices for a clerk, all for an admin. `scope` is `all`, `approved`, `pending_approval`, or `open`. `limit` defaults to 20. `offset` skips that many. `number` matches the invoice number. `duplicate_found` is true when another visible invoice uses the same number. |
| GET | `/invoices/{id}` | Same scope. Another clerk receives 404. |
| DELETE | `/invoices/{id}` | Same scope, while the invoice is not approved. Returns 204. An approved invoice returns 409 `invoice_locked`. |
| GET | `/invoices/{id}/history` | Same scope. Plain-language events for that invoice. |
| GET | `/invoices/{id}/document` | Same scope |
| GET | `/invoices/{id}/processing` | Same scope. Includes `demonstration_data` and `reused_file`. |
| GET | `/invoices/{id}/fields` | Same scope. Each reviewed field has `verified` or `needs_verification`. Verified means the stored checks did not flag that field. `reused_file` is true when the fields were copied from an earlier upload of the same file. |
| GET | `/invoices/{id}/findings` | Same scope |
| GET | `/invoices/{id}/duplicates` | A clerk does not receive another employee's invoice id |
| POST | `/invoices/{id}/corrections` | Uploader, while the invoice can be edited |
| POST | `/invoices/{id}/acknowledgements` | Uploader. A blocking rule is refused. |
| POST | `/invoices/{id}/duplicates/{match_id}` | Uploader |
| POST | `/invoices/{id}/duplicates/{match_id}/proceed` | Uploader, or an administrator who can open the invoice, while it is not approved. Records Proceed anyway. A blocking match returns 409. |
| POST | `/invoices/{id}/submit` | Uploader, when validation is safe |
| POST | `/invoices/{id}/decision` | Admin who did not upload it |
| GET | `/dashboard` | Scoped counts and one total per currency |
| GET | `/admin/reports/invoices.csv` | Admin. Formula-looking cells are prefixed. |
| PATCH | `/admin/settings` | Admin. A safeguard key is refused. |
| GET | `/admin/users` | Admin. No password hashes. |
| PATCH | `/admin/users/{id}` | Admin. Role or activation. |
| DELETE | `/admin/users/{id}` | Admin. Body `{pin}`. The pin is the `STAFF_DELETE_PIN` environment value and is not audited. |
| GET | `/admin/audit` | Admin. Newest stored events, 25 at a time. `offset` skips that many. `group` is `operations`, `upload`, `changes`, or `deletion`. `at` keeps events from that exact second. Reading it does not insert a row. |
| GET | `/admin/suppliers` | Admin |
| POST | `/admin/suppliers` | Admin |
| PATCH | `/admin/suppliers/{id}` | Admin. Deactivation replaces deletion. |

The role field on a decision body is ignored.
