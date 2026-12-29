import type { ReactNode } from "react";
import { Link } from "react-router";
import {
  CLAIM_STATUSES,
  DISPOSITIONS,
  ROUTES,
  type ClaimPage,
  type ClaimStatus,
  type Disposition,
  type QueueMetrics,
  type SlaMetrics,
  type Workload,
} from "../api/types";
import { useApi } from "../api/useApi";
import { useAuth } from "../auth/AuthContext";
import { BarChart, ShareBar } from "../components/BarChart";
import { KeyFigures } from "../components/KeyFigures";
import { MonthChart } from "../components/MonthChart";
import { RequestState } from "../components/RequestState";
import { RouteLabel } from "../components/RouteLabel";
import { TimeTargets } from "../components/TimeTargets";
import { formatCount, formatDate, formatDateTime, formatMoney, humanize } from "../format";

// Every part loads separately: the live counts, the newest claims, the time targets, and the
// numbers of the last pipeline run. The parts say when they were measured, because their
// totals can differ. The key figures always show the present, also while the time targets
// show a chosen time.
export function OverviewPage() {
  const workload = useApi<Workload>("/metrics/workload");
  const sla = useApi<SlaMetrics>("/metrics/sla");
  const metrics = useApi<QueueMetrics>("/metrics/queues");
  const { session } = useAuth();

  return (
    <>
      <title>Overview | ClaimPilot</title>
      <h1>Overview</h1>
      <KeyFigures
        workload={workload.state}
        sla={sla.state}
        onRetrySla={sla.retry}
        role={session?.user.role}
      />

      <div className="overview">
        <section className="panel" aria-label="Work now">
          <h2>Work now</h2>
          <RequestState state={workload.state} what="live counts" onRetry={workload.retry} />
          {workload.state.kind === "ready" && <WorkNow workload={workload.state.data} />}
        </section>
        <NewestClaims />
        <TimeTargets />
        {metrics.state.kind === "ready" ? (
          <Charts metrics={metrics.state.data} />
        ) : (
          <div>
            <RequestState state={metrics.state} what="charts" onRetry={metrics.retry} />
          </div>
        )}
      </div>
    </>
  );
}

// The API sorts by the time of the report, newest first, unless it is asked otherwise.
function NewestClaims() {
  const { state, retry } = useApi<ClaimPage>("/claims?page=1&size=5");
  return (
    <section className="panel" aria-label="Newest claims">
      <div className="panel-head">
        <h2>Newest claims</h2>
        <Link to="/claims">Open the queue</Link>
      </div>
      <RequestState state={state} what="newest claims" onRetry={retry} />
      {state.kind === "ready" && state.data.total === 0 && <p>There are no claims yet.</p>}
      {state.kind === "ready" && (
        <ul className="newest">
          {state.data.items.map((claim) => (
            <li key={claim.claim_id}>
              <Link to={`/claims/${claim.claim_id}`}>{claim.claim_id}</Link>
              <span className="num">{formatMoney(claim.estimated_amount)}</span>
              <span className="small">
                {humanize(claim.loss_type)}, reported {formatDate(claim.reported_at)}
              </span>
              <span className="small">
                <RouteLabel route={claim.preliminary_route} />
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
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
  const largest = Math.max(1, ...DISPOSITIONS.map((queue) => count(queue, null)));

  return (
    <>
      <p className="small">
        Counted at {formatDateTime(workload.as_of)}. A number opens these claims in the queue. A
        claim saved on the New claim screen is counted here at once.
      </p>
      <table className="cards totals">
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
              <th scope="row">
                {queue === null ? (
                  "All queues"
                ) : (
                  <>
                    <RouteLabel route={queue} />
                    {count(queue, null) > 0 && (
                      <ShareBar
                        count={count(queue, null)}
                        largest={largest}
                        colour={queue.toLowerCase()}
                      />
                    )}
                  </>
                )}
              </th>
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
        <span className="zero">0</span>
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
      <Panel title="Claims by suggested route">
        <BarChart heading="Suggested route" bars={routes} />
        <p className="small">
          The charts show the {formatCount(metrics.total_claims)} claims of the pipeline run that
          finished on {formatDateTime(metrics.as_of)}. The route is the one the rules suggest. An
          indicator is a signal that deserves a closer look, not proof of fraud.
        </p>
      </Panel>
      <Panel title="Claims reported per month">
        <MonthChart rows={metrics.by_month} />
        <p className="small">Months in UTC. The newest month can be incomplete.</p>
      </Panel>
      <Panel title="Claims by loss type">
        <BarChart heading="Loss type" bars={lossTypes} />
      </Panel>
    </>
  );
}

function Panel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="panel" aria-label={title}>
      <h2>{title}</h2>
      {children}
    </section>
  );
}
