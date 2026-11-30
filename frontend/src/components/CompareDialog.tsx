import { useQuery } from "@tanstack/react-query";
import { useState, type ReactElement } from "react";

import {
  proceedAnyway,
  readDuplicates,
  readFields,
  readInvoice,
  type Invoice,
  type ReviewField,
} from "../api";
import { workflowLabel } from "../format";

/**
 * Shows two original documents, their approval status, and their fields.
 *
 * Proceed anyway records a non-blocking duplicate as distinct. A match that
 * is already approved or waiting stays blocked.
 */
export function CompareDialog({
  invoiceId,
  version,
  title,
  onClose,
  onProceeded,
}: {
  invoiceId: string;
  version: number;
  title: string;
  onClose: () => void;
  onProceeded: () => Promise<void>;
}): ReactElement {
  const duplicates = useQuery({
    queryKey: ["duplicates", invoiceId],
    queryFn: () => readDuplicates(invoiceId),
  });
  const matches = (duplicates.data?.items ?? []).filter((item) => item.matched_invoice_id);
  const [chosen, setChosen] = useState<string | null>(null);
  const otherId = chosen ?? matches[0]?.matched_invoice_id ?? "";
  const match = matches.find((item) => item.matched_invoice_id === otherId);
  const leftInvoice = useQuery({
    queryKey: ["invoice", invoiceId],
    queryFn: () => readInvoice(invoiceId),
  });
  const rightInvoice = useQuery({
    queryKey: ["invoice", otherId],
    queryFn: () => readInvoice(otherId),
    enabled: otherId !== "",
  });
  const left = useQuery({
    queryKey: ["fields", invoiceId, "compare"],
    queryFn: () => readFields(invoiceId),
  });
  const right = useQuery({
    queryKey: ["fields", otherId, "compare"],
    queryFn: () => readFields(otherId),
    enabled: otherId !== "",
  });
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const rows = align(left.data?.items ?? [], right.data?.items ?? []);
  const proceeded = match?.resolution_status === "confirmed_distinct";
  const blocked = match?.blocking === true || match?.resolution_status === "confirmed_duplicate";
  async function proceed(): Promise<void> {
    if (!match || blocked || proceeded) {
      return;
    }
    setBusy(true);
    setNote("");
    try {
      await proceedAnyway(invoiceId, match.id, version);
      setNote("Proceed anyway was recorded.");
      await onProceeded();
    } catch (caught) {
      setNote(caught instanceof Error ? caught.message : "The duplicate was not cleared.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <button className="ledger-dialog-scrim" type="button" aria-label="Close" onClick={onClose} />
      <div
        className="ledger-dialog ledger-dialog-wide"
        role="dialog"
        aria-modal="true"
        aria-labelledby="compare-title"
      >
        <div className="ledger-compare-heading">
          <h2 id="compare-title">Compare documents</h2>
          {matches.length > 1 ? (
            <label className="ledger-field">
              Other invoice
              <select
                className="ledger-select"
                value={otherId}
                onChange={(event) => setChosen(event.target.value)}
              >
                {matches.map((item) => (
                  <option key={item.id} value={item.matched_invoice_id ?? ""}>
                    {item.matched_invoice_number || "Matched invoice"}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
        </div>
        <div className="ledger-compare-scroll">
          <div className="ledger-compare-docs">
            <DocumentColumn invoice={leftInvoice.data} fallback={title} />
            <DocumentColumn
              invoice={rightInvoice.data}
              fallback={match?.matched_invoice_number || "Other invoice"}
            />
          </div>
          <div className="ledger-compare">
            <div className="ledger-compare-head">
              <span>Field</span>
              <span>{title}</span>
              <span>
                {rightInvoice.data?.invoice_number || match?.matched_invoice_number || "Other"}
              </span>
            </div>
            {rows.map((row) => (
              <div
                className={row.different ? "ledger-compare-row is-different" : "ledger-compare-row"}
                key={row.name}
              >
                <span>{row.label}</span>
                <strong>{row.left}</strong>
                <strong>{row.right}</strong>
              </div>
            ))}
          </div>
        </div>
        <div className="ledger-compare-footer">
          {blocked ? (
            <p className="ledger-note">
              The other invoice is already approved or waiting for approval, so Proceed anyway stays
              unavailable.
            </p>
          ) : null}
          {proceeded || note === "Proceed anyway was recorded." ? (
            <p className="ledger-note">Proceed anyway was recorded.</p>
          ) : null}
          {note && note !== "Proceed anyway was recorded." ? (
            <p className="ledger-alert">{note}</p>
          ) : null}
          <div className="ledger-actions">
            {match ? (
              <button
                className="ledger-button"
                type="button"
                onClick={() => void proceed()}
                disabled={busy || blocked || proceeded}
              >
                Proceed anyway
              </button>
            ) : null}
            <button className="ledger-button-quiet" type="button" onClick={onClose}>
              Close
            </button>
          </div>
        </div>
      </div>
    </>
  );
}

function DocumentColumn({
  invoice,
  fallback,
}: {
  invoice: Invoice | undefined;
  fallback: string;
}): ReactElement {
  const count = !invoice
    ? 0
    : invoice.mime_type.startsWith("image/")
      ? 1
      : Math.max(invoice.page_count, 1);
  return (
    <section className="ledger-compare-doc">
      <div className="ledger-compare-doc-head">
        <strong>{invoice?.invoice_number || invoice?.original_filename || fallback}</strong>
        {invoice ? (
          <span className="ledger-pill" data-status={invoice.workflow_status}>
            {workflowLabel(invoice.workflow_status)}
          </span>
        ) : null}
      </div>
      {invoice ? (
        <div className="ledger-pages">
          {Array.from({ length: count }, (_, index) => {
            const page = index + 1;
            return (
              <img
                key={page}
                src={`/api/v1/invoices/${invoice.id}/pages/${page}`}
                alt={count === 1 ? "Invoice document" : `Invoice page ${page}`}
              />
            );
          })}
        </div>
      ) : (
        <p className="ledger-empty">Loading the document.</p>
      )}
    </section>
  );
}

function align(
  left: ReviewField[],
  right: ReviewField[],
): { name: string; label: string; left: string; right: string; different: boolean }[] {
  const rightByName = new Map(right.map((item) => [item.name, item]));
  const names = left.map((item) => item.name);
  for (const item of right) {
    if (!names.includes(item.name)) {
      names.push(item.name);
    }
  }
  return names.map((name) => {
    const leftItem = left.find((item) => item.name === name);
    const rightItem = rightByName.get(name);
    const leftValue = display(leftItem);
    const rightValue = display(rightItem);
    return {
      name,
      label: leftItem?.label || rightItem?.label || name,
      left: leftValue,
      right: rightValue,
      different: leftValue !== rightValue,
    };
  });
}

function display(item: ReviewField | undefined): string {
  if (!item?.value) {
    return "Not extracted";
  }
  return item.value;
}
