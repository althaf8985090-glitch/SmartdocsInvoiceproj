import { useQuery } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState, type ReactElement } from "react";
import { useSearchParams } from "react-router";

import { dashboard, downloadInvoiceReport, type Invoice, type InvoiceScope } from "../../api";
import { InvoiceLog } from "../../components/InvoiceLog";
import { PagedInvoices } from "../../components/PagedInvoices";
import { UploadDialog } from "../../components/UploadDialog";

const FILTERS: { id: string; scope: InvoiceScope; label: string; empty: string }[] = [
  { id: "all", scope: "all", label: "All invoices", empty: "No invoices yet." },
  {
    id: "approved",
    scope: "approved",
    label: "Approved",
    empty: "No invoices have been approved yet.",
  },
  {
    id: "pending",
    scope: "pending_approval",
    label: "Pending approval",
    empty: "Nothing is waiting for approval.",
  },
];

/**
 * One organisation invoice list. The filter asks the server for every invoice,
 * only approved ones, or only those waiting.
 */
export function AllInvoicesPage(): ReactElement {
  const [params, setParams] = useSearchParams();
  const selectedId = params.get("show");
  const filter = FILTERS.find((item) => item.id === selectedId) ?? FILTERS[0];
  const totals = useQuery({ queryKey: ["dashboard"], queryFn: dashboard });
  const waiting = totals.data?.counts.PENDING_APPROVAL ?? 0;
  const [selected, setSelected] = useState<Invoice | null>(null);
  const [uploading, setUploading] = useState(false);
  const [reportError, setReportError] = useState("");
  const [downloading, setDownloading] = useState(false);
  async function onDownload(): Promise<void> {
    setDownloading(true);
    setReportError("");
    try {
      await downloadInvoiceReport();
    } catch (caught) {
      setReportError(
        caught instanceof Error ? caught.message : "The report could not be downloaded.",
      );
    } finally {
      setDownloading(false);
    }
  }
  return (
    <>
      <div className="ledger-heading">
        <div className="ledger-actions">
          <button className="ledger-button-quiet" type="button" onClick={() => setUploading(true)}>
            Upload
          </button>
          <button
            className="ledger-button"
            type="button"
            disabled={downloading}
            onClick={() => void onDownload()}
          >
            {downloading ? "Preparing report" : "Download report"}
          </button>
        </div>
      </div>
      {reportError ? <p className="ledger-alert">{reportError}</p> : null}
      <PagedInvoices
        scope={filter.scope}
        search
        showUploader
        empty={filter.empty}
        onLog={setSelected}
        toolbar={
          <ShowFilter
            filterId={filter.id}
            waiting={waiting}
            onChange={(id) => {
              const next = new URLSearchParams(params);
              if (id === "all") {
                next.delete("show");
              } else {
                next.set("show", id);
              }
              setParams(next, { replace: true });
            }}
          />
        }
      />
      {selected ? (
        <InvoiceLog
          invoiceId={selected.id}
          title={selected.invoice_number || selected.original_filename}
          onClose={() => setSelected(null)}
        />
      ) : null}
      <UploadDialog open={uploading} onClose={() => setUploading(false)} />
    </>
  );
}

/** Invoice filter. The open list uses the page card. */
function ShowFilter({
  filterId,
  waiting,
  onChange,
}: {
  filterId: string;
  waiting: number;
  onChange: (id: string) => void;
}): ReactElement {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const listId = useId();
  const current = FILTERS.find((item) => item.id === filterId) ?? FILTERS[0];
  useEffect(() => {
    if (!open) {
      return;
    }
    function onPointer(event: MouseEvent): void {
      if (rootRef.current && !rootRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    }
    function onKey(event: KeyboardEvent): void {
      if (event.key === "Escape") {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);
  return (
    <div className="ledger-search ledger-menu" ref={rootRef}>
      <span className="ledger-search-label" id={`${listId}-label`}>
        Show
      </span>
      <button
        className="ledger-menu-button"
        type="button"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={listId}
        onClick={() => setOpen((value) => !value)}
      >
        {optionLabel(current, waiting)}
      </button>
      {open ? (
        <div
          className="ledger-menu-list"
          id={listId}
          role="listbox"
          aria-labelledby={`${listId}-label`}
        >
          {FILTERS.map((item) => (
            <button
              key={item.id}
              type="button"
              role="option"
              aria-selected={item.id === filterId}
              onClick={() => {
                onChange(item.id);
                setOpen(false);
              }}
            >
              {optionLabel(item, waiting)}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}

function optionLabel(item: (typeof FILTERS)[number], waiting: number): string {
  return item.id === "pending" && waiting > 0 ? `${item.label} (${waiting})` : item.label;
}
