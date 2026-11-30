import { useState, type ReactElement } from "react";

import type { Invoice } from "../../api";
import { InvoiceLog } from "../../components/InvoiceLog";
import { PagedInvoices } from "../../components/PagedInvoices";
import { UploadDialog } from "../../components/UploadDialog";

/**
 * Clerk home. Upload, then open an invoice to check it and request approval.
 * Approved invoices stay on My invoices.
 */
export function ClerkDashboard(): ReactElement {
  const [selected, setSelected] = useState<Invoice | null>(null);
  const [uploading, setUploading] = useState(false);
  return (
    <>
      <div className="ledger-heading">
        <div className="ledger-actions">
          <button className="ledger-button" type="button" onClick={() => setUploading(true)}>
            Upload
          </button>
        </div>
      </div>
      <section>
        <PagedInvoices
          scope="open"
          search
          empty="Nothing is waiting. Upload an invoice to begin."
          onLog={setSelected}
        />
      </section>
      <UploadDialog open={uploading} onClose={() => setUploading(false)} />
      {selected ? (
        <InvoiceLog
          invoiceId={selected.id}
          title={selected.invoice_number || selected.original_filename}
          onClose={() => setSelected(null)}
        />
      ) : null}
    </>
  );
}

/**
 * Approved invoices uploaded by the signed-in clerk, each with its own log.
 */
export function MyInvoicesPage(): ReactElement {
  const [selected, setSelected] = useState<Invoice | null>(null);
  return (
    <>
      <PagedInvoices
        scope="approved"
        empty="None of your invoices have been approved yet."
        onLog={setSelected}
      />
      {selected ? (
        <InvoiceLog
          invoiceId={selected.id}
          title={selected.invoice_number || selected.original_filename}
          onClose={() => setSelected(null)}
        />
      ) : null}
    </>
  );
}
