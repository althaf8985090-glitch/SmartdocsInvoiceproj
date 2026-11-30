# Known limitations

Written 29 November 2026 from the runs in the development log. A row is a limitation only when the check that would remove it has not been run.

| Item | What is true now |
| --- | --- |
| Real extraction | One synthetic PDF was sent to `gemini-3.5-flash-lite` on 29 November 2026. The result is in `docs/VERIFICATION_LOG.md`. The automated suite uses the mock provider and does not call Google. |
| Scanned documents | A page without usable embedded text stops with `ocr_unavailable` until the Tesseract program is installed. That page is not sent to Gemini. |
| Acceptance items 3, 4, and 24 | Item 3 has one synthetic Gemini run. A scanned document has not passed the pipeline, and five extraction cases have not been recorded. |
| Standalone MongoDB | This PC's MongoDB service is not a replica set. Multi-document writes run in order. A second process can still observe a partial write. Approval of the same identity is also protected by the unique index. |
| Playwright | The clerk path was exercised in the browser on this PC. An automated Playwright script has not been added. |
| Payments and multi-step approval | Out of scope. One administrator approves. Nothing is paid. |
