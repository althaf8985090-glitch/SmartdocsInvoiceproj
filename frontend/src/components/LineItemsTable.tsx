import {
  useState,
  type Dispatch,
  type FormEvent,
  type ReactElement,
  type SetStateAction,
} from "react";

import { correctInvoice, type LineSummary, type ReviewLine, type ReviewLineCell } from "../api";

const EDITABLE = ["description", "hsn", "quantity", "rate", "discount", "gst", "total"] as const;

/**
 * One table for every line, always showing all of them. One Edit opens every
 * column in the table, including HSN, and Save stores the changes.
 * The last row is the column totals, in bold. Amounts stay decimal strings.
 * Reason, Save, and Cancel sit under the table.
 */
export function LineItemsTable({
  lines,
  summary,
  editable,
  invoiceId,
  version,
  onRun,
}: {
  lines: ReviewLine[];
  summary: LineSummary | null;
  editable: boolean;
  invoiceId: string;
  version: number;
  onRun: (action: () => Promise<unknown>) => Promise<void>;
}): ReactElement {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");

  function beginEdit(): void {
    const next: Record<string, string> = {};
    for (const line of lines) {
      for (const key of EDITABLE) {
        const cell = line.cells[key];
        if (!cell) {
          continue;
        }
        next[cell.name] = cell.absence === "not_applicable" ? "" : (cell.value ?? "");
      }
    }
    setDraft(next);
    setReason("");
    setError("");
    setEditing(true);
  }

  async function persist(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const fields: Record<string, string> = {};
    for (const line of lines) {
      for (const key of EDITABLE) {
        const cell = line.cells[key];
        if (!cell) {
          continue;
        }
        const next = (draft[cell.name] ?? "").trim();
        if (next !== (cell.value ?? "").trim()) {
          fields[cell.name] = next;
        }
      }
    }
    if (Object.keys(fields).length === 0) {
      setError("Change a column before saving.");
      return;
    }
    if (!reason.trim()) {
      setError("A correction needs a reason.");
      return;
    }
    try {
      await correctInvoice(invoiceId, version, reason.trim(), fields);
      setEditing(false);
      setError("");
      await onRun(async () => undefined);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The change was not saved.");
    }
  }

  return (
    <section className="ledger-panel ledger-lines">
      <form onSubmit={(event) => void persist(event)}>
        <div className="ledger-panel-head">
          <h2>Invoice line items</h2>
          <div className="ledger-panel-actions">
            <p className="ledger-note">
              {lines.length} {lines.length === 1 ? "item" : "items"}
            </p>
            {editable && lines.length > 0 && !editing ? (
              <button className="ledger-button" type="button" onClick={beginEdit}>
                Edit
              </button>
            ) : null}
          </div>
        </div>
        {lines.length === 0 ? (
          <p className="ledger-empty">No line items were extracted.</p>
        ) : (
          <div className="ledger-table-wrap">
            <table className="ledger-table ledger-line-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Item</th>
                  <th>HSN/SAC</th>
                  <th>Qty</th>
                  <th>Rate</th>
                  <th>Discount</th>
                  <th>GST</th>
                  <th>Total</th>
                </tr>
              </thead>
              <tbody>
                {lines.map((line) => (
                  <tr key={line.number}>
                    <td>{line.number}</td>
                    <td className="ledger-item">
                      <Cell
                        line={line}
                        name="description"
                        editing={editing}
                        draft={draft}
                        onDraft={setDraft}
                      />
                    </td>
                    <td>
                      <Cell
                        line={line}
                        name="hsn"
                        editing={editing}
                        draft={draft}
                        onDraft={setDraft}
                      />
                    </td>
                    <td>
                      <Cell
                        line={line}
                        name="quantity"
                        editing={editing}
                        draft={draft}
                        onDraft={setDraft}
                      />
                    </td>
                    <td>
                      <Cell
                        line={line}
                        name="rate"
                        editing={editing}
                        draft={draft}
                        onDraft={setDraft}
                        money
                      />
                    </td>
                    <td>
                      <Cell
                        line={line}
                        name="discount"
                        editing={editing}
                        draft={draft}
                        onDraft={setDraft}
                        money
                      />
                    </td>
                    <td>
                      {editing ? (
                        <Cell
                          line={line}
                          name="gst"
                          editing
                          draft={draft}
                          onDraft={setDraft}
                          money
                        />
                      ) : (
                        gstText(line)
                      )}
                    </td>
                    <td>
                      <Cell
                        line={line}
                        name="total"
                        editing={editing}
                        draft={draft}
                        onDraft={setDraft}
                        money
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr className="ledger-line-total">
                  <td></td>
                  <td>Total</td>
                  <td></td>
                  <td>{columnTotal(summary?.quantity)}</td>
                  <td>{columnTotal(summary?.rate)}</td>
                  <td>{columnTotal(summary?.discount)}</td>
                  <td>{columnTotal(summary?.gst)}</td>
                  <td>{columnTotal(summary?.line_total)}</td>
                </tr>
              </tfoot>
            </table>
          </div>
        )}
        {editing ? (
          <div className="ledger-line-actions">
            {error ? <p className="ledger-alert">{error}</p> : null}
            <div className="ledger-panel-actions">
              <input
                className="ledger-input"
                aria-label="Reason"
                placeholder="Reason"
                value={reason}
                onChange={(event) => setReason(event.target.value)}
              />
              <button className="ledger-button" type="submit">
                Save
              </button>
              <button
                className="ledger-button-quiet"
                type="button"
                onClick={() => {
                  setEditing(false);
                  setError("");
                }}
              >
                Cancel
              </button>
            </div>
          </div>
        ) : null}
      </form>
    </section>
  );
}

function Cell({
  line,
  name,
  editing,
  draft,
  onDraft,
  money = false,
}: {
  line: ReviewLine;
  name: string;
  editing: boolean;
  draft: Record<string, string>;
  onDraft: Dispatch<SetStateAction<Record<string, string>>>;
  money?: boolean;
}): ReactElement {
  const cell = line.cells[name];
  if (!editing || !cell) {
    return <Shown cell={cell} money={money} />;
  }
  return (
    <input
      className="ledger-input"
      aria-label={cell.name}
      value={draft[cell.name] ?? ""}
      onChange={(event) => {
        const value = event.target.value;
        onDraft((current) => ({ ...current, [cell.name]: value }));
      }}
    />
  );
}

function Shown({
  cell,
  money = false,
}: {
  cell: ReviewLineCell | undefined;
  money?: boolean;
}): ReactElement {
  const text = display(cell, money);
  if (text === "Not extracted" || text === "Not applicable") {
    return <span className="ledger-missing">{text}</span>;
  }
  return <>{text}</>;
}

function display(cell: ReviewLineCell | undefined, money: boolean): string {
  if (!cell || cell.absence === "not_applicable") {
    return cell?.absence === "not_applicable" ? "Not applicable" : "Not extracted";
  }
  if (cell.absence === "left_blank") {
    return "Left blank";
  }
  if (!cell.value) {
    return "Not extracted";
  }
  return money ? grouped(cell.value) : cell.value;
}

function gstText(line: ReviewLine): ReactElement {
  const rate = line.cells.gst_rate;
  const amount = line.cells.gst;
  if (!rate?.value && !amount?.value) {
    return <span className="ledger-missing">Not extracted</span>;
  }
  const rateText = rate?.value ? `${trimmed(rate.value)}%` : "";
  const amountText = amount?.value ? grouped(amount.value) : "";
  return <>{[rateText, amountText].filter(Boolean).join(" · ")}</>;
}

function columnTotal(value: string | null | undefined): ReactElement {
  if (!value) {
    return <span className="ledger-missing">Not extracted</span>;
  }
  return <>{grouped(value)}</>;
}

function grouped(value: string): string {
  const negative = value.startsWith("-");
  const raw = negative ? value.slice(1) : value;
  const [whole, fraction] = raw.split(".");
  const withCommas = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const text = fraction !== undefined ? `${withCommas}.${fraction}` : withCommas;
  return negative ? `-${text}` : text;
}

function trimmed(value: string): string {
  return value.replace(/(\.\d*?)0+$/, "$1").replace(/\.$/, "");
}
