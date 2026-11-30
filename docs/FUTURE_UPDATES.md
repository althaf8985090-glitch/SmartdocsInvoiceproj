# Future updates

These are not part of the current application. Gemini is the only extraction model.

## An on-machine extraction model

A later version could run the extraction model on a machine the council controls. That would replace the Gemini call. It would not run beside it, and a Gemini failure would still not be sent to a second model unless the owner changes that rule.

The security gain is that the invoice text would stay on the council machine:

- Page text and any page image used for extraction would not be sent to a third-party API.
- The council would not depend on that vendor's retention, logging, or subprocessors for the document content.
- There would be no extraction API key to store, rotate, or leak.
- A vendor outage or a change in the vendor's terms would not block extraction.
- The network path for the document would stop at the council host, which is easier to place inside the council network boundary.

The costs, which are why this is not the current build, are the machine, the model weights, and the operating work to keep that model patched. OCR with Tesseract can remain on the same machine either way. Human review and approval would still be required.
