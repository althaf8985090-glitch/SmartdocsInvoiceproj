import { useQuery } from "@tanstack/react-query";
import { useEffect, type ReactElement } from "react";

import { invoiceHistory } from "../api";
import { HistoryList } from "./Chrome";

/**
 * Detailed log for one invoice. The server only returns events for an invoice
 * the signed-in person is allowed to open.
 */
export function InvoiceLog({
  invoiceId,
  title,
  onClose,
}: {
  invoiceId: string;
  title: string;
  detailed?: boolean;
  onClose: () => void;
}): ReactElement {
  const history = useQuery({
    queryKey: ["history", invoiceId],
    queryFn: () => invoiceHistory(invoiceId),
  });
  useEffect(() => {
    function onKey(event: KeyboardEvent): void {
      if (event.key === "Escape") {
        onClose();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <>
      <button
        className="ledger-dialog-scrim"
        type="button"
        aria-label="Close the log"
        onClick={onClose}
      />
      <div
        className="ledger-dialog ledger-dialog-log"
        role="dialog"
        aria-modal="true"
        aria-labelledby="invoice-log-title"
      >
        <div className="ledger-log-head">
          <h2 id="invoice-log-title">Activity log — {title}</h2>
          <button className="ledger-log-close" type="button" aria-label="Close" onClick={onClose}>
            ×
          </button>
        </div>
        <div className="ledger-timeline-scroll">
          {history.isPending ? <p className="ledger-empty">Loading the log.</p> : null}
          {history.isError ? <p className="ledger-alert">The log could not be loaded.</p> : null}
          {history.data ? <HistoryList items={history.data.items} /> : null}
        </div>
      </div>
    </>
  );
}
