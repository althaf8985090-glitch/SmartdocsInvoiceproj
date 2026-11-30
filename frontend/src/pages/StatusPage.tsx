import { useQuery } from "@tanstack/react-query";
import type { ReactElement } from "react";

import { fetchHealth, fetchReady } from "../services/systemStatus";

/**
 * Process check. It reports whether the API and the database answer.
 * It is not an invoice screen and does not show a validation result.
 */
export function StatusPage(): ReactElement {
  const health = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    retry: false,
    refetchInterval: 15000,
  });
  const ready = useQuery({
    queryKey: ["ready"],
    queryFn: fetchReady,
    retry: false,
    refetchInterval: 15000,
  });

  return (
    <main className="ledger">
      <div className="ledger-content">
        <header className="ledger-heading">
          <div>
            <p className="ledger-kicker">Northwind Borough Council</p>
            <h1>SmartDocs</h1>
            <p>This screen checks that the application process and the database answer.</p>
          </div>
        </header>
        <section className="ledger-stats ledger-pair" aria-label="Service status">
          <StatusCard
            title="API"
            state={health.isPending ? "Checking" : health.isError ? "Not reachable" : "Reachable"}
            detail={health.isError ? "The API did not respond." : "The API process answered."}
          />
          <StatusCard
            title="Database"
            state={
              ready.isPending
                ? "Checking"
                : ready.isError || ready.data?.database !== "ok"
                  ? "Not ready"
                  : "Ready"
            }
            detail={
              ready.data?.database === "ok"
                ? "MongoDB accepted a check query."
                : "MongoDB is not ready. Invoice data is not available."
            }
          />
        </section>
      </div>
    </main>
  );
}

type StatusCardProps = {
  title: string;
  state: string;
  detail: string;
};

function StatusCard({ title, state, detail }: StatusCardProps): ReactElement {
  return (
    <article className="ledger-stat">
      <span>{title}</span>
      <strong>{state}</strong>
      <p className="ledger-note">{detail}</p>
    </article>
  );
}
