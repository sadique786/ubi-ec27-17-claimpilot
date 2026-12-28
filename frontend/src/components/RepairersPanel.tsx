import type { RepairerSuggestion } from "../api/types";
import { useApi } from "../api/useApi";
import { RequestState } from "./RequestState";

// Up to three repairers for the damage to the insured car. The server picks and orders them.
export function RepairersPanel({ claimId }: { claimId: string }) {
  const { state, retry } = useApi<RepairerSuggestion>(
    `/claims/${encodeURIComponent(claimId)}/repairers`,
  );

  return (
    <section className="panel" aria-label="Repairer suggestion">
      <h2>Repairer suggestion</h2>
      <p className="small">
        Advice only. Nothing is booked, and nobody is contacted. All repairers are invented.
      </p>
      <RequestState state={state} what="repairers" onRetry={retry} />
      {state.kind === "ready" &&
        (state.data.none_because !== null ? (
          <p>No suggestion. {state.data.none_because}</p>
        ) : (
          <ol className="repairers">
            {state.data.items.map((repairer) => (
              <li key={repairer.id}>
                <strong>{repairer.name}</strong>
                <br />
                {repairer.reasons.join(" · ")}
              </li>
            ))}
          </ol>
        ))}
    </section>
  );
}
