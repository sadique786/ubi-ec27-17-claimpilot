import type { FormEvent } from "react";
import { Link, useSearchParams } from "react-router";
import { readAsOf } from "../api/client";
import { SLA_STATES, type QueueSla, type SlaMetrics, type SlaState } from "../api/types";
import { useApi } from "../api/useApi";
import { formatCount, formatDateTime, SLA_LABELS } from "../format";
import { RequestState } from "./RequestState";
import { RouteLabel } from "./RouteLabel";

// How many claims get their first decision in time, per queue. The page's URL holds the
// reference time (?as_of=2026-12-01T12:00:00Z). Without one, the server uses its clock.
export function TimeTargets() {
  const [searchParams, setSearchParams] = useSearchParams();
  const asOf = readAsOf(searchParams.get("as_of"));
  const query = asOf === null ? "" : `?${new URLSearchParams({ as_of: asOf })}`;
  const { state, retry } = useApi<SlaMetrics>(`/metrics/sla${query}`);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = String(new FormData(event.currentTarget).get("as_of") ?? "");
    setSearchParams(text === "" ? {} : { as_of: `${text}:00Z` });
  }

  return (
    <section className="panel" aria-label="Time targets">
      <div className="panel-head">
        <h2>Time targets</h2>
        <form className="as-of" onSubmit={handleSubmit}>
          <label>
            Show figures as of (UTC)
            {/* key: a new time in the URL (Back button) gives a fresh input. */}
            <input
              key={asOf}
              type="datetime-local"
              name="as_of"
              defaultValue={asOf?.slice(0, 16)}
            />
          </label>
          <button type="submit" className="secondary">
            Show
          </button>
        </form>
      </div>
      <p className="small">
        The claims manual sets the time from the report to the first decision of a team leader. A
        claim counts in the queue that the rules suggest, because it waits there for that decision.
      </p>
      {asOf !== null && (
        <button type="button" className="link" onClick={() => setSearchParams({})}>
          Use the present time
        </button>
      )}
      <RequestState state={state} what="time targets" onRetry={retry} />
      {state.kind === "ready" && <TargetTable metrics={state.data} chosen={asOf !== null} />}
    </section>
  );
}

function TargetTable({ metrics, chosen }: { metrics: SlaMetrics; chosen: boolean }) {
  // null means "all", for the totals.
  function count(queue: QueueSla | null, state: SlaState | null): number {
    const states = state === null ? SLA_STATES : [state];
    return (queue === null ? metrics.items : [queue])
      .flatMap((item) => states.map((s) => item[s.toLowerCase() as Lowercase<SlaState>]))
      .reduce((sum, number) => sum + number, 0);
  }

  function cell(queue: QueueSla | null, state: SlaState | null) {
    const label = state === null ? "Total" : SLA_LABELS[state];
    const number = count(queue, state);
    // The queue gets the same time, so it shows exactly the claims that were counted.
    const filters = new URLSearchParams({ as_of: metrics.as_of });
    if (queue !== null) filters.set("route", queue.queue);
    if (state !== null) filters.set("sla", state);
    return (
      <td key={state} className="num" data-label={label}>
        {number === 0 ? <span className="zero">0</span> : <Link to={`/claims?${filters}`}>{formatCount(number)}</Link>}
      </td>
    );
  }

  return (
    <>
      <p className="small">
        {chosen ? "As it was on" : "Counted at"} <strong>{formatDateTime(metrics.as_of)}</strong>.
        {chosen && " Later reports and decisions are left out."}
      </p>
      <table className="cards totals">
        <thead>
          <tr>
            <th>Queue</th>
            <th>Target</th>
            {SLA_STATES.map((state) => (
              <th key={state} className="num">
                {SLA_LABELS[state]}
              </th>
            ))}
            <th className="num">Total</th>
          </tr>
        </thead>
        <tbody>
          {[...metrics.items, null].map((queue) => (
            <tr key={queue?.queue ?? "all"}>
              <th scope="row">
                {queue === null ? "All queues" : <RouteLabel route={queue.queue} />}
              </th>
              <td data-label="Target">{queue === null ? "–" : `${queue.target_days} days`}</td>
              {[...SLA_STATES, null].map((state) => cell(queue, state))}
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
