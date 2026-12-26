import { Link, useSearchParams } from "react-router";
import { readPage } from "../api/client";
import type { PipelineRun, QualityCheck, QualityReport, RunPage, RunSummary } from "../api/types";
import { useApi } from "../api/useApi";
import { useAuth } from "../auth/AuthContext";
import { Pager } from "../components/Pager";
import { RequestState } from "../components/RequestState";
import { formatCount, formatDateTime, humanize } from "../format";

export function DataQualityPage() {
  const { session } = useAuth();
  const { state, retry } = useApi<QualityReport>("/data-quality/latest");

  return (
    <>
      <title>Data quality | ClaimPilot</title>
      <h1>Data quality</h1>
      <RequestState state={state} what="quality checks" onRetry={retry} />
      {state.kind === "ready" && <Report report={state.data} />}
      {/* Only a convenience: the API refuses this request from a handler (403). */}
      {session?.user.role === "team_leader" && <RunHistory />}
    </>
  );
}

function Report({ report }: { report: QualityReport }) {
  const { run, checks } = report;
  if (run === null) {
    return <p>No pipeline run has finished yet, so there are no checks to show.</p>;
  }
  return (
    <section className="panel" aria-label="Checks of the last run">
      <h2>Checks of the last run</h2>
      {run.status === "FAILED" ? (
        <p role="alert" className="error">
          The last pipeline run failed on {formatDateTime(run.ended_at ?? run.started_at)} and
          published nothing. The other screens still show the claims from before this run.
        </p>
      ) : (
        <p>
          The last pipeline run was published on {formatDateTime(run.ended_at ?? run.started_at)}.
        </p>
      )}
      <ul className="small">
        <li>
          A warning check flags records. They are published, because a person must look at them.
        </li>
        <li>A blocking check stops the run, so nothing is published.</li>
      </ul>
      {checks.length === 0 ? (
        <p>The run stopped before its checks, so there are no results.</p>
      ) : (
        <ChecksTable run={run} checks={checks} />
      )}
    </section>
  );
}

// What a failed check means depends on its kind.
function resultOf(check: QualityCheck): { text: string; style: string } {
  if (check.passed) return { text: "✓ Passed", style: "passed" };
  if (check.severity === "WARN") return { text: "! Flagged", style: "flagged" };
  return { text: "✕ Run stopped", style: "stopped" };
}

function ChecksTable({ run, checks }: { run: RunSummary; checks: QualityCheck[] }) {
  return (
    <table className="cards">
      <thead>
        <tr>
          <th>Check</th>
          <th>Kind</th>
          <th>Result</th>
          <th className="num">Checked</th>
          <th className="num">Failed</th>
          <th>Examples</th>
        </tr>
      </thead>
      <tbody>
        {checks.map((check) => {
          const result = resultOf(check);
          return (
            <tr key={check.check_name}>
              <th scope="row">{humanize(check.check_name)}</th>
              <td data-label="Kind">{check.severity === "WARN" ? "Warning" : "Blocking"}</td>
              <td data-label="Result">
                <span className={`badge ${result.style}`}>{result.text}</span>
              </td>
              <td className="num" data-label="Checked">
                {formatCount(check.checked_count)}
              </td>
              <td className="num" data-label="Failed">
                {formatCount(check.failed_count)}
              </td>
              <td className="examples">
                {check.sample_ids.length > 0 && <Examples run={run} check={check} />}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

// The registration check covers policies too, so an example can be a policy number, which
// has no screen of its own. After a failed run a claim may not be in the database.
function Examples({ run, check }: { run: RunSummary; check: QualityCheck }) {
  const { sample_ids: ids, failed_count: failed } = check;
  return (
    <details>
      <summary>
        Examples: {ids.length} of {formatCount(failed)}
      </summary>
      <ul>
        {ids.map((id) => (
          <li key={id}>
            {run.status === "PUBLISHED" && id.startsWith("CLM-") ? (
              <Link to={`/claims/${encodeURIComponent(id)}`}>{id}</Link>
            ) : (
              id
            )}
          </li>
        ))}
      </ul>
    </details>
  );
}

function RunHistory() {
  const [searchParams, setSearchParams] = useSearchParams();
  const page = readPage(searchParams.get("page"));
  const { state, retry } = useApi<RunPage>(`/pipeline/runs?page=${page}`);

  return (
    <section className="panel" aria-label="Run history">
      <h2>Run history</h2>
      <p className="small">Only team leaders see this part.</p>
      <RequestState state={state} what="run history" onRetry={retry} />
      {state.kind === "ready" && state.data.total === 0 && <p>There are no runs yet.</p>}
      {state.kind === "ready" && state.data.total > 0 && (
        <>
          <RunsTable runs={state.data.items} />
          <Pager
            data={state.data}
            what="run"
            onPage={(next) => setSearchParams({ page: String(next) })}
          />
        </>
      )}
    </section>
  );
}

function RunsTable({ runs }: { runs: PipelineRun[] }) {
  return (
    <table className="cards">
      <thead>
        <tr>
          <th>Started</th>
          <th>Ended</th>
          <th>Status</th>
          <th className="num">Bronze rows</th>
          <th className="num">Silver rows</th>
          <th className="num">Gold rows</th>
          <th>Details</th>
        </tr>
      </thead>
      <tbody>
        {runs.map((run) => (
          <tr key={run.run_id}>
            <th scope="row">{formatDateTime(run.started_at)}</th>
            <td data-label="Ended">{run.ended_at ? formatDateTime(run.ended_at) : "Not yet"}</td>
            <td data-label="Status">{humanize(run.status)}</td>
            <RowCount label="Bronze rows" count={run.rows_bronze} />
            <RowCount label="Silver rows" count={run.rows_silver} />
            <RowCount label="Gold rows" count={run.rows_gold} />
            <td className="examples">
              <details>
                <summary>Inputs and checksums</summary>
                {/* Two runs with equal checksums worked on the same bytes. */}
                <pre>
                  {JSON.stringify(
                    { run_id: run.run_id, params: run.params, checksums: run.checksums },
                    null,
                    2,
                  )}
                </pre>
              </details>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function RowCount({ label, count }: { label: string; count: number | null }) {
  return (
    <td className="num" data-label={label}>
      {count === null ? "None" : formatCount(count)}
    </td>
  );
}
