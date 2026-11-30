# Testing

Backend tests live in `backend/tests` and use MongoDB database `smartdocs_test`. They refuse to drop any other database name.

On 29 November 2026, from `backend`:

- `ruff check` passed.
- `pytest -q` reported 64 passed in 8.24 seconds.

That run includes the arithmetic boundary, future and old dates, blank tax, unknown suppliers, purchase orders, duplicate privacy, self-approval, a stale version, an approved record that cannot be edited, a formula-safe CSV, and a rejected safeguard setting.

From `frontend`, `tsc -b`, `oxlint`, and `prettier --check` passed after the review screen was added.

A browser session signed in as the synthetic clerk, opened a mock extraction labelled as demonstration data, saved the tax treatment, acknowledged the old date, and submitted. A separate administrator request then approved that invoice. That browser run used the mock provider. A later synthetic PDF was sent to Gemini and is recorded in `docs/VERIFICATION_LOG.md`.
