import type { ReactElement, ReactNode } from "react";
import { Link } from "react-router";

import type { HistoryEvent, Invoice } from "../api";
import { fieldLabel, formatMoney, formatWhen, readFailure, workflowLabel } from "../format";

/**
 * Page title used by every role screen. The actions slot holds the primary
 * control, such as a report download or an upload.
 */
export function PageHeading({
  kicker,
  title,
  lead,
  actions,
}: {
  kicker?: string;
  title: string;
  lead?: string;
  actions?: ReactNode;
}): ReactElement {
  return (
    <header className="ledger-heading">
      <div>
        {kicker ? <p className="ledger-kicker">{kicker}</p> : null}
        <h1>{title}</h1>
        {lead ? <p>{lead}</p> : null}
      </div>
      {actions ? <div className="ledger-actions">{actions}</div> : null}
    </header>
  );
}

/**
 * Invoice list shared by the admin and clerk screens.
 * Amounts are shown as the decimal strings returned by the API.
 */
export function InvoiceTable({
  items,
  empty,
  showUploader = false,
  onLog,
  onReadAgain,
  readingId = null,
}: {
  items: Invoice[];
  empty: string;
  showUploader?: boolean;
  onLog: (invoice: Invoice) => void;
  onReadAgain?: (invoice: Invoice) => void;
  readingId?: string | null;
}): ReactElement {
  if (items.length === 0) {
    return <p className="ledger-empty">{empty}</p>;
  }
  return (
    <>
      <div className="ledger-table-wrap">
        <table className="ledger-table">
          <thead>
            <tr>
              <th>Invoice</th>
              {showUploader ? <th>Uploaded by</th> : null}
              <th>Status</th>
              <th>Amount</th>
              <th>Uploaded</th>
              <th>Log</th>
            </tr>
          </thead>
          <tbody>
            {items.map((invoice) => (
              <tr key={invoice.id}>
                <td>
                  <Link to={`/invoices/${invoice.id}`}>{invoiceTitle(invoice)}</Link>
                  <div className="ledger-meta">{invoice.original_filename}</div>
                </td>
                {showUploader ? <td>{invoice.uploader_name || "Staff member"}</td> : null}
                <td>
                  <span className="ledger-status-row">
                    <span className="ledger-pill" data-status={invoice.workflow_status}>
                      {workflowLabel(invoice.workflow_status)}
                    </span>
                    {invoice.duplicate_found ? (
                      <span className="ledger-duplicate-pill">Duplicate found</span>
                    ) : null}
                  </span>
                  {readFailure(invoice.error_code) ? (
                    <span className="ledger-failure">{readFailure(invoice.error_code)}</span>
                  ) : null}
                </td>
                <td>{formatMoney(invoice.currency, invoice.grand_total)}</td>
                <td>{formatWhen(invoice.created_at)}</td>
                <td>
                  <div className="ledger-row-actions">
                    {invoice.can_reread && onReadAgain ? (
                      <button
                        className="ledger-button-quiet"
                        type="button"
                        disabled={readingId === invoice.id}
                        onClick={() => onReadAgain(invoice)}
                      >
                        Read again
                      </button>
                    ) : null}
                    <button
                      className="ledger-button-quiet"
                      type="button"
                      onClick={() => onLog(invoice)}
                    >
                      Log
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="ledger-cards">
        {items.map((invoice) => (
          <article key={invoice.id}>
            <Link to={`/invoices/${invoice.id}`}>{invoiceTitle(invoice)}</Link>
            <span className="ledger-status-row">
              <span className="ledger-pill" data-status={invoice.workflow_status}>
                {workflowLabel(invoice.workflow_status)}
              </span>
              {invoice.duplicate_found ? (
                <span className="ledger-duplicate-pill">Duplicate found</span>
              ) : null}
            </span>
            <p className="ledger-note">
              {formatMoney(invoice.currency, invoice.grand_total)}
              {showUploader ? ` · ${invoice.uploader_name || "Staff member"}` : ""}
            </p>
            <p className="ledger-note">{formatWhen(invoice.created_at)}</p>
            {readFailure(invoice.error_code) ? (
              <p className="ledger-failure">{readFailure(invoice.error_code)}</p>
            ) : null}
            <div className="ledger-row-actions">
              {invoice.can_reread && onReadAgain ? (
                <button
                  className="ledger-button-quiet"
                  type="button"
                  disabled={readingId === invoice.id}
                  onClick={() => onReadAgain(invoice)}
                >
                  Read again
                </button>
              ) : null}
              <button className="ledger-button-quiet" type="button" onClick={() => onLog(invoice)}>
                Log
              </button>
            </div>
          </article>
        ))}
      </div>
    </>
  );
}

/**
 * Timeline of stored audit sentences, matching the tour CRM activity log.
 * A quiet second adds nothing.
 */
export function HistoryList({
  items,
  empty = "No events have been recorded yet.",
}: {
  items: HistoryEvent[];
  empty?: string;
  detailed?: boolean;
}): ReactElement {
  if (items.length === 0) {
    return <p className="ledger-empty">{empty}</p>;
  }
  return (
    <ol className="ledger-timeline">
      {items.map((item) => (
        <li key={item.id} className="ledger-timeline-item">
          <span className="ledger-timeline-dot" data-tone={eventTone(item.action)} />
          <div className="ledger-timeline-card">
            <strong>{item.summary}</strong>
            <time dateTime={item.created_at ?? undefined}>{formatWhen(item.created_at)}</time>
            {item.changes && item.changes.length > 0 ? (
              item.changes.map((change, index) => (
                <p key={`${change.field_name ?? "field"}-${index}`}>
                  {fieldLabel(change.field_name)} was initially {shownChange(change.old_value)} and
                  then changed to {shownChange(change.new_value)}.
                </p>
              ))
            ) : item.field_name && showsFieldChange(item.action) ? (
              <p>
                {fieldLabel(item.field_name)} was initially {shownChange(item.old_value)} and then
                changed to {shownChange(item.new_value)}.
              </p>
            ) : null}
            {item.reason ? (
              <p>
                <span>Reason:</span> {item.reason}
              </p>
            ) : null}
          </div>
        </li>
      ))}
    </ol>
  );
}

function shownChange(value: string | null): string {
  const text = value?.trim();
  return text ? text : "blank";
}

function showsFieldChange(action: string): boolean {
  return (
    action === "invoice.corrected" ||
    action === "user.profile_updated" ||
    action === "user.role_changed" ||
    action === "supplier.updated" ||
    action === "setting.changed"
  );
}

function eventTone(action: string): string {
  if (
    action === "invoice.uploaded" ||
    action === "invoice.approved" ||
    action === "extraction.succeeded" ||
    action === "user.created" ||
    action === "user.activated" ||
    action === "supplier.activated"
  ) {
    return "green";
  }
  if (
    action === "invoice.rejected" ||
    action === "invoice.deleted" ||
    action === "user.deleted" ||
    action === "extraction.failed" ||
    action === "auth.login_failed"
  ) {
    return "red";
  }
  if (
    action === "invoice.returned" ||
    action === "user.deactivated" ||
    action === "supplier.deactivated"
  ) {
    return "amber";
  }
  if (
    action === "invoice.corrected" ||
    action === "user.profile_updated" ||
    action === "user.role_changed" ||
    action === "supplier.updated" ||
    action === "setting.changed"
  ) {
    return "sky";
  }
  if (action.startsWith("duplicate.") || action === "extraction.reused") {
    return "violet";
  }
  if (action === "invoice.submitted" || action === "auth.login_succeeded") {
    return "blue";
  }
  return "slate";
}

/**
 * Invoice-number filter for a list the caller can already see.
 *
 */
export function InvoiceNumberFilter({
  value,
  onChange,
}: {
  value: string;
  onChange: (value: string) => void;
}): ReactElement {
  return (
    <label className="ledger-search">
      <span className="ledger-search-label">Search invoice number</span>
      <input
        className="ledger-input"
        type="search"
        placeholder="Invoice number"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </label>
  );
}

function invoiceTitle(invoice: Invoice): string {
  if (invoice.supplier_name && invoice.invoice_number) {
    return `${invoice.supplier_name} · ${invoice.invoice_number}`;
  }
  return invoice.invoice_number || invoice.supplier_name || invoice.original_filename;
}
