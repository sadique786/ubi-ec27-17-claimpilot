import type { ReactNode } from "react";
import { Link } from "react-router";
import {
  CLAIM_STATUSES,
  DISPOSITIONS,
  ROUTES,
  type ClaimStatus,
  type Disposition,
  type QueueMetrics,
  type Workload,
} from "../api/types";
import { useApi } from "../api/useApi";
import { BarChart } from "../components/BarChart";
import { MonthChart } from "../components/MonthChart";
import { RequestState } from "../components/RequestState";
import { TimeTargets } from "../components/TimeTargets";
import { formatCount, formatDateTime, humanize } from "../format";

// Three sources, loaded separately: the live counts, the time targets, and the numbers of
// the last pipeline run. Each part says when it was measured, because their totals can differ.
export function OverviewPage() {
  const workload = useApi<Workload>("/metrics/workload");
  const metrics = useApi<QueueMetrics>("/metrics/queues");

  return (
    <>
      <title>Overview | ClaimPilot</title>
      <h1>Overview</h1>

      <section className="panel" aria-label="Work now">
        <h2>Work now</h2>
        <RequestState state={workload.state} what="live counts" onRetry={workload.retry} />
        {workload.state.kind === "ready" && <WorkNow workload={workload.state.data} />}
      </section>

      <TimeTargets />

      <RequestState state={metrics.state} what="charts" onRetry={metrics.retry} />
      {metrics.state.kind === "ready" && <Charts metrics={metrics.state.data} />}
    </>
  );
}

function WorkNow({ workload }: { workload: Workload }) {
  // null means "all", for the totals.
  function count(queue: Disposition | null, status: ClaimStatus | null): number {
    return workload.items
      .filter((item) => queue === null || item.queue === queue)
      .filter((item) => status === null || item.status === status)
      .reduce((sum, item) => sum + item.claim_count, 0);
  }

  return (
    <>
      <p className="small">
        Counted at {formatDateTime(workload.as_of)}. A number opens these claims in the queue. A
        claim saved on the New claim screen is counted here at once.
      </p>
      <table className="cards">
        <thead>
          <tr>
            <th>Queue</th>
            {CLAIM_STATUSES.map((status) => (
              <th key={status} className="num">
                {humanize(status)}
              </th>
            ))}
            <th className="num">Total</th>
          </tr>
        </thead>
        <tbody>
          {[...DISPOSITIONS, null].map((queue) => (
            <tr key={queue}>
              <th scope="row">{queue === null ? "All queues" : humanize(queue)}</th>
              {[...CLAIM_STATUSES, null].map((status) => (
                <CountCell
                  key={status}
                  queue={queue}
                  status={status}
                  count={count(queue, status)}
                />
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

function CountCell({
  queue,
  status,
  count,
}: {
  queue: Disposition | null;
  status: ClaimStatus | null;
  count: number;
}) {
  const label = status === null ? "Total" : humanize(status);
  if (count === 0) {
    // Nothing to open. On a phone only the total is worth a line.
    return (
      <td className={status === null ? "num" : "num wide-only"} data-label={label}>
        0
      </td>
    );
  }
  const filters = new URLSearchParams();
  if (queue !== null) filters.set("queue", queue);
  if (status !== null) filters.set("status", status);
  return (
    <td className="num" data-label={label}>
      <Link to={`/claims?${filters}`}>{formatCount(count)}</Link>
    </td>
  );
}

function Charts({ metrics }: { metrics: QueueMetrics }) {
  if (metrics.as_of === null || metrics.total_claims === 0) {
    return <p>No pipeline run has published claims yet, so there is nothing to draw.</p>;
  }

  const routes = metrics.by_route
    .toSorted((a, b) => ROUTES.indexOf(a.preliminary_route) - ROUTES.indexOf(b.preliminary_route))
    .map((row) => ({
      ...row,
      label: humanize(row.preliminary_route),
      colour: row.preliminary_route.toLowerCase(),
    }));
  const lossTypes = metrics.by_loss_type
    .toSorted((a, b) => b.claim_count - a.claim_count)
    .map((row) => ({ ...row, label: humanize(row.loss_type), colour: "plain" }));

  return (
    <>
      <p className="as-of">
        The charts show the {formatCount(metrics.total_claims)} claims of the pipeline run that
        finished on {formatDateTime(metrics.as_of)}. The route is the one the rules suggest. An
        indicator is a signal that deserves a closer look, not proof of fraud.
      </p>
      <div className="panels">
        <Panel title="Claims by suggested route">
          <BarChart heading="Suggested route" bars={routes} />
        </Panel>
        <Panel title="Claims by loss type">
          <BarChart heading="Loss type" bars={lossTypes} />
        </Panel>
        <Panel title="Claims reported per month" wide>
          <MonthChart rows={metrics.by_month} />
          <p className="small">Months in UTC. The newest month can be incomplete.</p>
        </Panel>
      </div>
    </>
  );
}

function Panel({ title, wide, children }: { title: string; wide?: boolean; children: ReactNode }) {
  return (
    <section className={wide ? "panel wide" : "panel"} aria-label={title}>
      <h2>{title}</h2>
      {children}
    </section>
  );
}
