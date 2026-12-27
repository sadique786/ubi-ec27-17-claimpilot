// What the agent did in one run: its proposal, the decision on it, and every step. The
// claim page and the wording chat both show it. It has no buttons that change anything.
import type { AgentRun, AgentStep, Recommendation, RunStatus } from "../api/types";
import { useApi, type ApiState } from "../api/useApi";
import { actionText, COVERAGE_LABELS, formatDateTime, humanize } from "../format";
import { ClauseSource } from "./ClauseText";
import { Fact } from "./Fact";
import { RequestState } from "./RequestState";

const isRunning = (run: AgentRun) => run.status === "RUNNING";

// Asks again every two seconds until the run has ended.
export function useAgentRun(runId: number) {
  return useApi<AgentRun>(`/agent-runs/${runId}`, isRunning);
}

const FAILURES: Record<Exclude<RunStatus, "RUNNING" | "COMPLETED">, string> = {
  FAILED: "The run failed.",
  TIMED_OUT: "The run took too long.",
  STEP_LIMIT: "The agent found no usable answer.",
};

export function AgentRunView({
  state,
  onRetry,
}: {
  state: ApiState<AgentRun>;
  onRetry: () => void;
}) {
  if (state.kind !== "ready") return <RequestState state={state} what="run" onRetry={onRetry} />;
  const run = state.data;
  return (
    <>
      <p className="small">
        Started by {run.started_by}, {formatDateTime(run.started_at)}. Model: {run.model_name}
      </p>
      {/* One element for all states, so that a screen reader announces the change. */}
      <div role="status">
        {run.status === "RUNNING" && (
          <p className="notice">The agent is working. This can take a few minutes…</p>
        )}
        {run.status !== "RUNNING" && run.status !== "COMPLETED" && (
          <p className="error">
            {FAILURES[run.status]} {run.error}
          </p>
        )}
        {run.recommendation !== null && <Proposal proposal={run.recommendation} />}
      </div>
      <h3>Steps</h3>
      {run.steps.length === 0 && <p>No step yet.</p>}
      <ol className="steps">
        {run.steps.map((step) => (
          <Step key={step.step_no} step={step} />
        ))}
      </ol>
    </>
  );
}

function Proposal({ proposal }: { proposal: Recommendation }) {
  return (
    <>
      {proposal.warnings.map((warning, i) => (
        <p key={i} className="notice">
          <strong>Warning:</strong> {warning}
        </p>
      ))}
      <h3>Proposal of the agent</h3>
      <p>
        <strong>
          {actionText(proposal.action, proposal.proposed_route, proposal.proposed_amount)}
        </strong>
      </p>
      <p className="free-text">{proposal.reason}</p>
      <div className={`coverage ${proposal.coverage_result.toLowerCase()}`}>
        <strong>{COVERAGE_LABELS[proposal.coverage_result]}</strong>
        <p>{proposal.coverage_statement}</p>
      </div>
      <h3>Clauses</h3>
      {proposal.citations.map((clause) => (
        <ClauseSource key={clause.clause_id} clause={clause} />
      ))}
      <h3>Next steps</h3>
      <ul>
        {proposal.next_steps.map((step, i) => (
          <li key={i}>{step}</li>
        ))}
      </ul>
      <Decision proposal={proposal} />
    </>
  );
}

function Decision({ proposal }: { proposal: Recommendation }) {
  if (proposal.status === "PENDING") {
    return <p className="notice">Nothing has happened yet: a team leader must decide.</p>;
  }
  return (
    <>
      <h3>Decision</h3>
      <dl className="facts">
        <Fact name={humanize(proposal.status)}>
          by {proposal.decided_by}
          {proposal.decided_at !== null && `, ${formatDateTime(proposal.decided_at)}`}
        </Fact>
        {proposal.final_action !== null && (
          <Fact name="Action">
            {actionText(proposal.final_action, proposal.final_route, proposal.final_amount)}
          </Fact>
        )}
        {proposal.decision_reason !== null && (
          <Fact name="Reason">{proposal.decision_reason}</Fact>
        )}
      </dl>
    </>
  );
}

const TOOL_LABELS: Record<string, string> = {
  get_claim: "Looked up the claim",
  get_policy: "Looked up the policy",
  score_indicators: "Looked up the results of the rules",
  search_wording: "Searched the wording and the manual",
};

function stepLabel(step: AgentStep): string {
  if (step.kind === "DESCRIPTION") return "Read the description of the caller";
  if (step.kind === "REPLY") return step.error === null ? "Made a proposal" : "Reply refused";
  return TOOL_LABELS[step.tool_name ?? ""] ?? "Asked for an unknown tool";
}

function Step({ step }: { step: AgentStep }) {
  return (
    <li>
      <details>
        <summary>
          {stepLabel(step)}{" "}
          <span className="small">
            {step.tool_name !== null && `${step.tool_name}, `}
            {(step.duration_ms / 1000).toFixed(1)} s
          </span>
        </summary>
        {step.input !== null && <Data name="Asked" value={step.input} />}
        {step.output !== null && <Data name="Got" value={step.output} />}
      </details>
      {step.error !== null && <p className="field-error">{step.error}</p>}
    </li>
  );
}

function Data({ name, value }: { name: string; value: Record<string, unknown> }) {
  return (
    <>
      <p className="small">{name}</p>
      <pre>{JSON.stringify(value, null, 2)}</pre>
    </>
  );
}
