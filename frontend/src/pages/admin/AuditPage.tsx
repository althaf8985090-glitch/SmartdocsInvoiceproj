import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState, type ReactElement } from "react";

import { AUDIT_PAGE_SIZE, readAudit } from "../../api";
import { HistoryList } from "../../components/Chrome";
import { DateField } from "../../components/DateField";
import type { AuditGroup } from "../../format";

const AUDIT_TABS: { id: AuditGroup; label: string; empty: string }[] = [
  { id: "operations", label: "Operations log", empty: "No operations yet." },
  { id: "upload", label: "Upload log", empty: "No uploads yet." },
  { id: "changes", label: "Changes log", empty: "No changes yet." },
  { id: "deletion", label: "Deletion log", empty: "No deletions yet." },
];

/**
 * Organisation audit feed. Each tab asks the server for 25 stored events.
 * A chosen day shows that local day.
 */
export function AuditPage(): ReactElement {
  const [group, setGroup] = useState<AuditGroup>("operations");
  const [day, setDay] = useState("");
  const [offset, setOffset] = useState(0);
  const filterKey = `${group}|${day}`;
  const [seenFilter, setSeenFilter] = useState(filterKey);
  if (filterKey !== seenFilter) {
    setSeenFilter(filterKey);
    setOffset(0);
  }
  const bounds = dayBounds(day);
  const audit = useQuery({
    queryKey: ["audit", group, offset, bounds?.start ?? ""],
    queryFn: () => readAudit({ offset, group, at: bounds?.start, until: bounds?.end }),
    refetchInterval: 1000,
    placeholderData: keepPreviousData,
  });
  const total = audit.data?.total ?? 0;
  const pageStart = total === 0 ? 0 : offset + 1;
  const pageEnd = Math.min(offset + AUDIT_PAGE_SIZE, total);
  const empty = day ? "No log on that day." : AUDIT_TABS.find((tab) => tab.id === group)?.empty;
  return (
    <>
      <div className="ledger-list-tools">
        <label className="ledger-search">
          <span className="ledger-search-label">Date</span>
          <span className="ledger-log-date">
            <DateField allowFuture value={day} onValue={setDay} />
          </span>
        </label>
        {day ? (
          <button className="ledger-button-quiet" type="button" onClick={() => setDay("")}>
            Clear
          </button>
        ) : null}
      </div>
      <div className="ledger-log-tabs" role="tablist" aria-label="Audit logs">
        {AUDIT_TABS.map((tab) => (
          <button
            key={tab.id}
            className={group === tab.id ? "is-selected" : undefined}
            type="button"
            role="tab"
            aria-selected={group === tab.id}
            onClick={() => setGroup(tab.id)}
          >
            {tab.label}
            <span>{audit.data?.counts[tab.id] ?? 0}</span>
          </button>
        ))}
      </div>
      <section className="ledger-log-panel">
        {audit.isPending ? <p className="ledger-empty">Loading the log.</p> : null}
        {audit.isError ? <p className="ledger-alert">The audit log could not be loaded.</p> : null}
        {audit.data ? <HistoryList items={audit.data.items} empty={empty} /> : null}
      </section>
      {total > 0 ? (
        <nav className="ledger-pager" aria-label="Audit pages">
          <button
            className="ledger-button-quiet"
            type="button"
            disabled={offset === 0}
            onClick={() => setOffset(Math.max(0, offset - AUDIT_PAGE_SIZE))}
          >
            Previous
          </button>
          <span>
            Showing {pageStart}–{pageEnd} of {total}
          </span>
          <button
            className="ledger-button-quiet"
            type="button"
            disabled={offset + AUDIT_PAGE_SIZE >= total}
            onClick={() => setOffset(offset + AUDIT_PAGE_SIZE)}
          >
            Next
          </button>
        </nav>
      ) : null}
      <p className="ledger-note">
        Open an invoice from Invoices and choose Log to see only that invoice.
      </p>
    </>
  );
}

function dayBounds(day: string): { start: string; end: string } | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day);
  if (!match) {
    return null;
  }
  const start = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
  if (Number.isNaN(start.getTime())) {
    return null;
  }
  const end = new Date(start);
  end.setDate(end.getDate() + 1);
  return { start: start.toISOString(), end: end.toISOString() };
}
