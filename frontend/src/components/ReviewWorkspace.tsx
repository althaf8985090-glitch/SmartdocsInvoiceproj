import { useQuery } from "@tanstack/react-query";
import { useState, type ReactElement, type ReactNode } from "react";
import { Link } from "react-router";

import {
  invoiceHistory,
  retryProcessing,
  type Finding,
  type HistoryEvent,
  type LineSummary,
  type ReviewField,
  type ReviewLine,
} from "../api";
import { isGstinField } from "../format";
import { HistoryList } from "./Chrome";
import { LineItemsTable } from "./LineItemsTable";

type Tab = "details" | "lines" | "validation" | "history";

/**
 * Invoice check screen. Summary figures, the original document, and the four
 * tabs come from the stored invoice. Details are the invoice, supplier, buyer,
 * and amounts cards. A blocking amount is red. The supplier approval limit sits
 * at the top of Amounts.
 */
export function ReviewWorkspace({
  invoiceId,
  back,
  number,
  supplierName,
  invoiceDate,
  currency,
  grandTotal,
  taxTotal,
  lineCount,
  status,
  checksClear,
  editable,
  canDelete,
  waiting,
  documentError,
  fields,
  lines,
  summary,
  findings,
  grandTotalApproved = false,
  supplierApproval,
  duplicateOpen,
  editing,
  editor,
  message,
  saved,
  mimeType,
  pageCount,
  version,
  allowReread = false,
  onRun,
  onStartEdit,
  onCancelEdit,
  onCheck,
  onSubmit,
  onDelete,
  onCompare,
  decision,
}: {
  invoiceId: string;
  back: string;
  number: string;
  supplierName: string;
  invoiceDate: string;
  currency: string | null;
  grandTotal: string | null;
  taxTotal: string | null;
  lineCount: number | null;
  status: string;
  checksClear: boolean;
  editable: boolean;
  canDelete: boolean;
  waiting: boolean;
  documentError: string | null;
  fields: ReviewField[];
  lines: ReviewLine[];
  summary: LineSummary | null;
  findings: Finding[];
  grandTotalApproved?: boolean;
  supplierApproval: { amount: string | null; currency: string | null } | null;
  duplicateOpen: boolean;
  editing: boolean;
  editor: ReactNode;
  message: string;
  saved: boolean;
  mimeType: string;
  pageCount: number;
  version: number;
  allowReread?: boolean;
  onRun: (action: () => Promise<unknown>) => Promise<void>;
  onStartEdit: () => void;
  onCancelEdit: () => void;
  onCheck: () => void;
  onSubmit: () => void;
  onDelete: () => void;
  onCompare: () => void;
  decision: ReactNode;
}): ReactElement {
  const [tab, setTab] = useState<Tab>("details");
  const [issuesOnly, setIssuesOnly] = useState(false);
  const openFindings = findings.filter((item) => item.resolution_status === "open");
  const tone = statusTone(status, checksClear);
  return (
    <div className="review-screen">
      <header className="review-head">
        <div>
          <p className="review-crumb">
            <Link to={back}>My invoices</Link>
            <span aria-hidden="true">/</span>
            <span>{number}</span>
          </p>
          <h1>
            Invoice #{number}
            <span className={`review-pill review-pill-${tone.kind}`}>{tone.label}</span>
            {editing ? <span className="review-pill review-pill-muted">Editing</span> : null}
          </h1>
          <p className="review-sub">
            {[supplierName, displayDate(invoiceDate)].filter(Boolean).join(" · ")}
          </p>
        </div>
        <div className="review-head-actions">
          {editable && editing ? (
            <button className="review-button" type="button" onClick={onCancelEdit}>
              Cancel
            </button>
          ) : null}
          {editable ? (
            <button
              className={editing ? "review-button review-button-primary" : "review-button"}
              type={editing ? "submit" : "button"}
              form={editing ? "invoice-fields" : undefined}
              onClick={
                editing
                  ? undefined
                  : () => {
                      setTab("details");
                      onStartEdit();
                    }
              }
            >
              {editing ? "Save changes" : "Edit"}
            </button>
          ) : null}
          <button
            className="review-button"
            type="button"
            onClick={() => {
              setTab("validation");
              onCheck();
            }}
          >
            Checks
          </button>
          {canDelete ? (
            <button className="review-button review-button-danger" type="button" onClick={onDelete}>
              Delete
            </button>
          ) : null}
        </div>
      </header>
      <div className="review-cards">
        <article>
          <span>Invoice total</span>
          <strong>{money(grandTotal, currency)}</strong>
        </article>
        <article>
          <span>Total GST</span>
          <strong>{money(taxTotal, currency)}</strong>
        </article>
        <article>
          <span>Line items</span>
          <strong>{lineCount ?? "—"}</strong>
        </article>
        <article>
          <span>Duplicate check</span>
          <strong className={duplicateOpen ? "review-warn" : "review-ok"}>
            {duplicateOpen ? "Review needed" : "Clear"}
          </strong>
        </article>
      </div>
      <div className="review-split">
        <DocumentPane
          invoiceId={invoiceId}
          mimeType={mimeType}
          pageCount={pageCount}
          onReadAgain={
            version === 1 && (editable || allowReread)
              ? () => void onRun(() => retryProcessing(invoiceId))
              : undefined
          }
        />
        <section className="review-main">
          <div className="review-tabs" role="tablist">
            {(
              [
                ["details", "Details"],
                ["lines", "Line items"],
                ["validation", "Validation"],
                ["history", "History"],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                className={tab === id ? "is-active" : undefined}
                type="button"
                role="tab"
                aria-selected={tab === id}
                onClick={() => setTab(id)}
              >
                {label}
              </button>
            ))}
          </div>
          {editing && tab === "details" ? (
            <>
              <div className="review-editor">{editor}</div>
              <div className="review-pane review-edit-lines">
                <LineItemsTable
                  lines={lines}
                  summary={summary}
                  editable={editable}
                  invoiceId={invoiceId}
                  version={version}
                  onRun={onRun}
                />
              </div>
            </>
          ) : null}
          {tab === "details" && !editing ? (
            <DetailPane
              fields={fields}
              findings={openFindings}
              grandTotalApproved={grandTotalApproved}
              issuesOnly={issuesOnly}
              waiting={waiting}
              documentError={documentError}
              currency={currency}
              grandTotal={grandTotal}
              supplierApproval={supplierApproval}
              onIssues={setIssuesOnly}
              onViewLines={() => setTab("lines")}
            />
          ) : null}
          {tab === "lines" ? (
            <div className="review-pane">
              <LineItemsTable
                lines={lines}
                summary={summary}
                editable={editable}
                invoiceId={invoiceId}
                version={version}
                onRun={onRun}
              />
            </div>
          ) : null}
          {tab === "validation" ? (
            <ValidationPane findings={openFindings} onCompare={onCompare} />
          ) : null}
          {tab === "history" ? <HistoryPane invoiceId={invoiceId} /> : null}
          {message ? (
            <p className={saved ? "review-banner review-ok" : "review-banner review-bad"}>
              {message}
            </p>
          ) : null}
        </section>
      </div>
      <footer className="review-foot">
        <div>
          <strong className={checksClear ? "review-ok" : "review-bad"}>{tone.foot}</strong>
          <p>{tone.detail}</p>
        </div>
        <div className="review-foot-actions">
          <button className="review-button" type="button" onClick={() => setTab("validation")}>
            Review issues
          </button>
          {editable ? (
            <button
              className="review-button review-button-primary"
              type="button"
              disabled={!checksClear}
              onClick={onSubmit}
            >
              Request approval
            </button>
          ) : null}
          {decision}
        </div>
      </footer>
    </div>
  );
}

function statusTone(
  status: string,
  checksClear: boolean,
): { kind: "ok" | "warn" | "bad" | "muted"; label: string; foot: string; detail: string } {
  if (status === "APPROVED") {
    return {
      kind: "ok",
      label: "Approved",
      foot: "Approved",
      detail: "This invoice has been approved.",
    };
  }
  if (status === "REJECTED") {
    return {
      kind: "bad",
      label: "Rejected",
      foot: "Rejected",
      detail: "This invoice was rejected.",
    };
  }
  if (status === "PENDING_APPROVAL") {
    return {
      kind: "warn",
      label: "Waiting for approval",
      foot: "Waiting for approval",
      detail: "An administrator still has to decide.",
    };
  }
  if (checksClear) {
    return {
      kind: "ok",
      label: "Ready",
      foot: "Ready for approval",
      detail: "The required fields are present and the checks are clear.",
    };
  }
  return {
    kind: "warn",
    label: "Needs review",
    foot: "Approval blocked",
    detail: "Resolve outstanding validation issues.",
  };
}

const INVOICE_NAMES = [
  "invoice_number_raw",
  "invoice_date_raw",
  "invoice_type",
  "due_date",
  "place_of_supply",
  "currency",
];
const SUPPLIER_NAMES = [
  "supplier_name_reviewed",
  "supplier_tax_number_reviewed",
  "supplier_address",
  "supplier_state",
];
const BUYER_NAMES = [
  "customer_name",
  "customer_gstin",
  "customer_billing_address",
  "customer_state",
];
const AMOUNT_NAMES = [
  "cgst_amount",
  "sgst_amount",
  "igst_amount",
  "tax_total",
  "subtotal",
  "grand_total",
];

function DetailPane({
  fields,
  findings,
  grandTotalApproved,
  issuesOnly,
  waiting,
  documentError,
  currency,
  grandTotal,
  supplierApproval,
  onIssues,
  onViewLines,
}: {
  fields: ReviewField[];
  findings: Finding[];
  grandTotalApproved: boolean;
  issuesOnly: boolean;
  waiting: boolean;
  documentError: string | null;
  currency: string | null;
  grandTotal: string | null;
  supplierApproval: { amount: string | null; currency: string | null } | null;
  onIssues: (value: boolean) => void;
  onViewLines: () => void;
}): ReactElement {
  const byName = new Map(fields.map((item) => [item.name, item]));
  return (
    <div className="review-pane">
      {waiting ? (
        <p className="review-note">Extraction is queued. This page checks again automatically.</p>
      ) : null}
      {documentError ? <p className="review-note">{documentError}</p> : null}
      <div className="review-pane-head">
        <h2>Details</h2>
        <label className="review-check">
          <input
            type="checkbox"
            checked={issuesOnly}
            onChange={(event) => onIssues(event.target.checked)}
          />
          Issues only
        </label>
      </div>
      <div className="review-sections">
        <section className="review-section">
          <h2>Invoice information</h2>
          <FieldRows
            names={INVOICE_NAMES}
            byName={byName}
            findings={findings}
            issuesOnly={issuesOnly}
          />
        </section>
        <section className="review-section">
          <h2>Supplier details</h2>
          <FieldRows
            names={SUPPLIER_NAMES}
            byName={byName}
            findings={findings}
            issuesOnly={issuesOnly}
          />
        </section>
        <section className="review-section review-section-wide">
          <h2>Buyer details</h2>
          <FieldRows
            names={BUYER_NAMES}
            byName={byName}
            findings={findings}
            issuesOnly={issuesOnly}
          />
        </section>
        <section className="review-section review-section-wide">
          <div className="review-section-head">
            <h2>Amounts</h2>
            <ApprovalLimit
              grandTotal={grandTotal}
              invoiceCurrency={currency}
              approval={supplierApproval}
            />
          </div>
          <FieldRows
            names={AMOUNT_NAMES}
            byName={byName}
            findings={findings}
            grandTotalApproved={grandTotalApproved}
            issuesOnly={issuesOnly}
            currency={currency}
            onViewLines={onViewLines}
          />
        </section>
      </div>
      {findings.length > 0 ? (
        <div className="review-callout" role="status">
          <strong>
            {findings.length} validation {findings.length === 1 ? "issue" : "issues"} still open
          </strong>
          <ul>
            {findings.slice(0, 4).map((item) => (
              <li key={`${item.rule_code}-${item.field_name ?? ""}`}>{item.message}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}

function FieldRows({
  names,
  byName,
  findings,
  grandTotalApproved = false,
  issuesOnly,
  currency = null,
  onViewLines,
}: {
  names: string[];
  byName: Map<string, ReviewField>;
  findings: Finding[];
  grandTotalApproved?: boolean;
  issuesOnly: boolean;
  currency?: string | null;
  onViewLines?: () => void;
}): ReactElement {
  const rows = names
    .map((name) => byName.get(name))
    .filter((item): item is ReviewField => Boolean(item))
    .filter(
      (item) =>
        !issuesOnly || item.badge !== "verified" || fieldStatus(item, findings).kind === "bad",
    );
  if (rows.length === 0) {
    return <p className="review-note">No fields in this group need a look.</p>;
  }
  return (
    <ul className="review-fields">
      {rows.map((item) => {
        const header =
          item.name === "grand_total" && !grandTotalApproved ? grandHeaderNote(byName) : null;
        const status = header
          ? {
              kind: "bad" as const,
              note: `The amount should be ${header.sum}, but it is showing ${header.shown}.`,
            }
          : fieldStatus(item, findings);
        return (
          <li key={item.name} className={status.kind === "bad" ? "is-mismatch" : undefined}>
            <span className={`review-dot review-dot-${status.kind}`} aria-hidden="true" />
            <span>
              <span className="review-label">{item.label}</span>
              <span className="review-amount-line">
                <strong>
                  {currency === null ? displayField(item) : amountText(item, currency)}
                </strong>
                {isGstinField(item.name) && status.kind !== "ok" ? (
                  <em className={`review-status review-status-${status.kind}`}>{status.note}</em>
                ) : null}
                {item.name === "grand_total" && onViewLines ? (
                  <button className="review-button" type="button" onClick={onViewLines}>
                    View each line item
                  </button>
                ) : null}
              </span>
            </span>
            {status.kind === "ok" || isGstinField(item.name) ? null : (
              <em className={`review-status review-status-${status.kind}`}>{status.note}</em>
            )}
          </li>
        );
      })}
    </ul>
  );
}

function amountText(item: ReviewField, currency: string | null): string {
  if (item.absence || !item.value) {
    return displayField(item);
  }
  return money(item.value, currency);
}

function fieldStatus(
  item: ReviewField,
  findings: Finding[],
): { kind: "ok" | "warn" | "bad" | "muted"; note: string } {
  const finding = findings.find(
    (entry) =>
      entry.field_name === item.name ||
      (entry.field_name === "supplier_gstin" && item.name === "supplier_tax_number_reviewed"),
  );
  if (finding) {
    return {
      kind: finding.severity === "BLOCKING" ? "bad" : "warn",
      note: finding.message,
    };
  }
  if (item.absence === "left_blank") {
    return { kind: "muted", note: notMandatory(item.name) ? "Not mandatory" : "Optional" };
  }
  if (item.absence === "not_applicable") {
    return { kind: "muted", note: "Not applicable" };
  }
  if (item.absence === "unregistered") {
    return { kind: "warn", note: "Unregistered" };
  }
  if (item.badge === "verified") {
    return { kind: "ok", note: item.reasons[0] ?? "Verified" };
  }
  return { kind: "warn", note: item.reasons[0] ?? "Requires verification" };
}

function notMandatory(name: string): boolean {
  return (
    name === "due_date" ||
    name === "customer_gstin" ||
    name === "customer_billing_address" ||
    name === "customer_shipping_address" ||
    name === "customer_state"
  );
}

function displayField(item: ReviewField): string {
  if (item.absence === "left_blank") {
    return notMandatory(item.name) ? "Not mandatory" : "Not specified";
  }
  if (item.absence === "not_applicable") {
    return "Not applicable";
  }
  if (item.absence === "unregistered") {
    return "Unregistered";
  }
  if (!item.value) {
    return "Not extracted";
  }
  if (item.name === "invoice_type") {
    return (
      {
        tax_invoice: "Tax invoice",
        bill_of_supply: "Bill of supply",
        proforma: "Proforma",
        non_gst: "Non-GST invoice",
      }[item.value] ?? item.value
    );
  }
  if (item.name === "invoice_date_raw" || item.name === "due_date") {
    return displayDate(item.value);
  }
  if (item.name === "currency" && item.value === "INR") {
    return "INR";
  }
  return item.value;
}

/** Open checks only. A cleared check, including currency, stays off this list. */
function ValidationPane({
  findings,
  onCompare,
}: {
  findings: Finding[];
  onCompare: () => void;
}): ReactElement {
  return (
    <div className="review-pane">
      <h2>Validation checks</h2>
      {findings.length === 0 ? <p className="review-note review-ok">Ready for approval</p> : null}
      {findings.length > 0 ? (
        <ul className="review-checks">
          {findings.map((item) => (
            <li key={`${item.rule_code}-${item.field_name ?? ""}`}>
              <span
                className={`review-dot review-dot-${item.severity === "BLOCKING" ? "bad" : "warn"}`}
              />
              <span>
                <strong>{checkTitle(item)}</strong>
                <p>{item.message}</p>
                {item.rule_code.startsWith("duplicate_") ? (
                  <button className="review-button" type="button" onClick={onCompare}>
                    Compare
                  </button>
                ) : null}
              </span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

function checkTitle(item: Finding): string {
  if (item.rule_code.startsWith("duplicate_")) {
    return "Duplicate invoice";
  }
  if (
    item.rule_code.includes("arithmetic") ||
    item.rule_code.includes("tax") ||
    item.rule_code.includes("total")
  ) {
    return "Arithmetic validation";
  }
  if (item.rule_code.includes("supplier")) {
    return "Supplier matching";
  }
  if (item.rule_code.includes("date")) {
    return "Invoice date";
  }
  if (item.rule_code.includes("currency")) {
    return "Currency";
  }
  if (item.rule_code.includes("threshold")) {
    return "Supplier threshold";
  }
  if (item.rule_code.includes("purchase") || item.rule_code.includes("po_")) {
    return "Purchase order";
  }
  return item.rule_code.replaceAll("_", " ");
}

function HistoryPane({ invoiceId }: { invoiceId: string }): ReactElement {
  const history = useQuery({
    queryKey: ["history", invoiceId],
    queryFn: () => invoiceHistory(invoiceId),
  });
  return (
    <div className="review-pane">
      <h2>Audit history</h2>
      {history.isPending ? <p className="review-note">Loading the log.</p> : null}
      {history.isError ? <p className="review-note">The log could not be loaded.</p> : null}
      {history.data ? <HistoryList items={history.data.items as HistoryEvent[]} /> : null}
    </div>
  );
}

function DocumentPane({
  invoiceId,
  mimeType,
  pageCount,
  onReadAgain,
}: {
  invoiceId: string;
  mimeType: string;
  pageCount: number;
  onReadAgain?: () => void;
}): ReactElement {
  const count = mimeType.startsWith("image/") ? 1 : Math.max(pageCount, 1);
  const [page, setPage] = useState(1);
  const [zoom, setZoom] = useState(1);
  const current = Math.min(page, count);
  return (
    <section className="review-document">
      <div className="review-pane-head">
        <h2>Original document</h2>
        {onReadAgain ? (
          <button className="review-button" type="button" onClick={onReadAgain}>
            Read again
          </button>
        ) : null}
      </div>
      <div className="review-pager" role="toolbar" aria-label="Document pages">
        <div className="review-pager-group">
          <button
            type="button"
            aria-label="Previous page"
            disabled={current <= 1}
            onClick={() => setPage((value) => Math.max(1, value - 1))}
          >
            ‹
          </button>
          <span>
            Page {current} of {count}
          </span>
          <button
            type="button"
            aria-label="Next page"
            disabled={current >= count}
            onClick={() => setPage((value) => Math.min(count, value + 1))}
          >
            ›
          </button>
        </div>
        <div className="review-pager-group">
          <button
            type="button"
            aria-label="Zoom out"
            disabled={zoom <= 0.5}
            onClick={() => setZoom((value) => Math.max(0.5, roundZoom(value - 0.25)))}
          >
            −
          </button>
          <span>{Math.round(zoom * 100)}%</span>
          <button
            type="button"
            aria-label="Zoom in"
            disabled={zoom >= 2}
            onClick={() => setZoom((value) => Math.min(2, roundZoom(value + 0.25)))}
          >
            +
          </button>
        </div>
      </div>
      <div className="review-page">
        <img
          src={`/api/v1/invoices/${invoiceId}/pages/${current}`}
          alt={count === 1 ? "Original invoice" : `Invoice page ${current}`}
          style={{ width: `${zoom * 100}%` }}
        />
      </div>
    </section>
  );
}

function roundZoom(value: number): number {
  return Math.round(value * 100) / 100;
}

/** The matched supplier's limit. Green when the total is within it, red when over. */
function ApprovalLimit({
  grandTotal,
  invoiceCurrency,
  approval,
}: {
  grandTotal: string | null;
  invoiceCurrency: string | null;
  approval: { amount: string | null; currency: string | null } | null;
}): ReactElement {
  const amount = approval?.amount ?? null;
  const limitCurrency = approval?.currency ?? null;
  const sameCurrency =
    amount !== null &&
    limitCurrency !== null &&
    invoiceCurrency !== null &&
    limitCurrency.toUpperCase() === invoiceCurrency.toUpperCase();
  const order = sameCurrency ? compareMoney(grandTotal, amount) : null;
  const tone = order === null ? "" : order > 0 ? "review-bad" : "review-ok";
  return (
    <p className="review-limit">
      Maximum approval
      <strong className={tone}>{amount ? money(amount, limitCurrency) : "Not set"}</strong>
    </p>
  );
}

/** Header total: subtotal minus discount, plus GST and additional charges. */
function grandHeaderNote(byName: Map<string, ReviewField>): { sum: string; shown: string } | null {
  const subtotal = moneyUnits(byName.get("subtotal")?.value ?? null);
  if (subtotal === null) {
    return null;
  }
  const discount = moneyUnits(byName.get("discount_amount")?.value ?? null) ?? 0n;
  const charges = moneyUnits(byName.get("additional_charges")?.value ?? null) ?? 0n;
  const tax = moneyUnits(byName.get("tax_total")?.value ?? null) ?? 0n;
  const raw = (byName.get("grand_total")?.value ?? "").trim();
  const current = moneyUnits(raw || null);
  const sum = subtotal - discount + charges + tax;
  if (current !== null && current === sum) {
    return null;
  }
  return { sum: unitsText(sum), shown: raw || "a blank amount" };
}

function unitsText(units: bigint): string {
  const sign = units < 0n ? "-" : "";
  const absolute = units < 0n ? -units : units;
  const whole = absolute / 10000n;
  const fraction = (absolute % 10000n).toString().padStart(4, "0").replace(/0+$/, "");
  return `${sign}${whole}.${fraction.length < 2 ? fraction.padEnd(2, "0") : fraction}`;
}

function compareMoney(left: string | null, right: string | null): number | null {
  const first = moneyUnits(left);
  const second = moneyUnits(right);
  if (first === null || second === null) {
    return null;
  }
  if (first === second) {
    return 0;
  }
  return first > second ? 1 : -1;
}

function moneyUnits(value: string | null): bigint | null {
  const text = (value ?? "").trim();
  if (!/^-?\d+(\.\d+)?$/.test(text)) {
    return null;
  }
  const negative = text.startsWith("-");
  const [whole, fraction = ""] = text.slice(negative ? 1 : 0).split(".");
  const digits = `${fraction}0000`.slice(0, 4);
  const units = BigInt(whole) * 10000n + BigInt(digits);
  return negative ? -units : units;
}

function money(value: string | null, currency: string | null): string {
  if (!value) {
    return "Not extracted";
  }
  const negative = value.startsWith("-");
  const [whole, fraction = ""] = value.replace("-", "").split(".");
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const shown = `${negative ? "-" : ""}${grouped}${fraction ? `.${fraction}` : ""}`;
  if ((currency ?? "").toUpperCase() === "INR") {
    return `₹${shown}`;
  }
  return currency ? `${currency} ${shown}` : shown;
}

function displayDate(value: string): string {
  const iso = /^(\d{4})-(\d{2})-(\d{2})/.exec(value);
  if (!iso) {
    return value;
  }
  const date = new Date(Date.UTC(Number(iso[1]), Number(iso[2]) - 1, Number(iso[3])));
  return new Intl.DateTimeFormat("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(date);
}
