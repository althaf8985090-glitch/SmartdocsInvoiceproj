import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState, type ReactElement, type ReactNode } from "react";

import {
  INVOICE_PAGE_SIZE,
  listInvoices,
  retryProcessing,
  type Invoice,
  type InvoiceScope,
} from "../api";
import { InvoiceNumberFilter, InvoiceTable } from "./Chrome";

/**
 * One page of invoices the caller can already open.
 * The server returns 20 rows and the total. A failed read that can be tried
 * again offers Read again.
 */
export function PagedInvoices({
  scope,
  empty,
  filteredEmpty = "No invoice with that number.",
  showUploader = false,
  search = false,
  toolbar,
  onLog,
}: {
  scope: InvoiceScope;
  empty: string;
  filteredEmpty?: string;
  showUploader?: boolean;
  search?: boolean;
  toolbar?: ReactNode;
  onLog: (invoice: Invoice) => void;
}): ReactElement {
  const [offset, setOffset] = useState(0);
  const [numberQuery, setNumberQuery] = useState("");
  const [seenScope, setSeenScope] = useState(scope);
  const [readingId, setReadingId] = useState<string | null>(null);
  const [readError, setReadError] = useState("");
  if (scope !== seenScope) {
    setSeenScope(scope);
    setOffset(0);
  }
  const number = numberQuery.trim();
  const invoices = useQuery({
    queryKey: ["invoices", scope, offset, number],
    queryFn: () => listInvoices(scope, { offset, number }),
    placeholderData: keepPreviousData,
    refetchInterval: (query) => {
      const rows = query.state.data?.items ?? [];
      const reading = rows.some(
        (item) => item.workflow_status === "UPLOADED" || item.workflow_status === "PROCESSING",
      );
      return reading ? 2000 : false;
    },
  });
  async function readAgain(invoice: Invoice): Promise<void> {
    setReadError("");
    setReadingId(invoice.id);
    try {
      await retryProcessing(invoice.id);
      await invoices.refetch();
    } catch (caught) {
      setReadError(caught instanceof Error ? caught.message : "The document was not queued.");
    } finally {
      setReadingId(null);
    }
  }
  const total = invoices.data?.total ?? 0;
  const pageStart = total === 0 ? 0 : offset + 1;
  const pageEnd = Math.min(offset + INVOICE_PAGE_SIZE, total);
  return (
    <>
      {search || toolbar ? (
        <div className="ledger-list-tools">
          {toolbar}
          {search ? (
            <InvoiceNumberFilter
              value={numberQuery}
              onChange={(value) => {
                setNumberQuery(value);
                setOffset(0);
              }}
            />
          ) : null}
        </div>
      ) : null}
      {invoices.isPending ? <p className="ledger-empty">Loading invoices.</p> : null}
      {invoices.isError ? (
        <p className="ledger-alert">The invoice list could not be loaded.</p>
      ) : null}
      {readError ? <p className="ledger-alert">{readError}</p> : null}
      {invoices.data ? (
        <InvoiceTable
          items={invoices.data.items}
          empty={number ? filteredEmpty : empty}
          showUploader={showUploader}
          onLog={onLog}
          onReadAgain={(invoice) => void readAgain(invoice)}
          readingId={readingId}
        />
      ) : null}
      {total > 0 ? (
        <nav className="ledger-pager" aria-label="Invoice pages">
          <button
            className="ledger-button-quiet"
            type="button"
            disabled={offset === 0}
            onClick={() => setOffset(Math.max(0, offset - INVOICE_PAGE_SIZE))}
          >
            Previous
          </button>
          <span>
            Showing {pageStart}–{pageEnd} of {total}
          </span>
          <button
            className="ledger-button-quiet"
            type="button"
            disabled={offset + INVOICE_PAGE_SIZE >= total}
            onClick={() => setOffset(offset + INVOICE_PAGE_SIZE)}
          >
            Next
          </button>
        </nav>
      ) : null}
    </>
  );
}
