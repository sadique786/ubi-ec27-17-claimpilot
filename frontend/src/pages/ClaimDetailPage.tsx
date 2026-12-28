import { useEffect, useState, type ReactNode } from "react";
import { Link, useLocation, useParams, useSearchParams } from "react-router";
import { readPage, startTriage } from "../api/client";
import type {
  Assessment,
  AuditItem,
  AuditPage,
  ClaimDetail,
  ClaimFacts,
  Policy,
  Route,
  Vehicle,
  Workflow,
} from "../api/types";
import { useApi, useSubmit } from "../api/useApi";
import { useAuth } from "../auth/AuthContext";
import { AgentRunView, useAgentRun } from "../components/AgentRunView";
import { DecisionForm } from "../components/DecisionForm";
import { Fact } from "../components/Fact";
import { Pager } from "../components/Pager";
import { PhotosPanel } from "../components/PhotosPanel";
import { RepairersPanel } from "../components/RepairersPanel";
import { RequestState } from "../components/RequestState";
import {
  COVER_LABELS,
  COVERAGE_LABELS,
  formatDate,
  formatDateTime,
  formatMoney,
  humanize,
} from "../format";

// Field names in the history that the screens call something else.
const FIELD_LABELS: Record<string, string> = {
  media_type: "Type",
  photo_id: "Photo number",
  sha256: "Checksum (SHA-256)",
  size_bytes: "Size in bytes",
  preliminary_route: "Suggested route",
  submitted: "Data as submitted",
};

export function ClaimDetailPage() {
  const { claimId = "" } = useParams();
  const { state, retry, refresh } = useApi<ClaimDetail>(`/claims/${encodeURIComponent(claimId)}`);
  const [photosAdded, setPhotosAdded] = useState(0); // on this visit

  // The queue passes its filters along. Without them (a bookmark, for example) the link
  // opens the plain queue.
  const location = useLocation();
  const linkState = location.state as {
    queueSearch?: string;
    justSaved?: boolean;
    fromApprovals?: boolean;
  } | null;
  const queueSearch = linkState?.queueSearch ?? "";

  // 404: no such claim. 422: the text in the URL cannot be a claim ID. Retrying either
  // would give the same answer, so they get their own message.
  const notFound =
    state.kind === "error" && (state.error.status === 404 || state.error.status === 422);

  return (
    <>
      <title>{`${claimId} | ClaimPilot`}</title>
      <p>
        {linkState?.fromApprovals ? (
          <Link to="/approvals">Back to the approvals</Link>
        ) : (
          <Link to={`/claims${queueSearch}`}>Back to the queue</Link>
        )}
      </p>
      <h1>Claim {claimId}</h1>
      {linkState?.justSaved && (
        <p role="status" className="success">
          Claim saved. The rules have already scored it.
        </p>
      )}
      {notFound ? (
        <p role="alert">There is no claim with this ID.</p>
      ) : (
        <RequestState state={state} what="claim" onRetry={retry} />
      )}
      {state.kind === "ready" && (
        <>
          <div className="panels">
            <ReportedFacts claim={state.data.claim} />
            <PolicyContext policy={state.data.policy} vehicle={state.data.vehicle} />
            <RuleResults assessment={state.data.assessment} />
            <AgentPanel detail={state.data} onChange={refresh} />
            <WorkflowPanel workflow={state.data.workflow} />
          </div>
          {/* A referral to investigations ends the suggestion, so it follows the version. */}
          <RepairersPanel key={state.data.workflow.version} claimId={claimId} />
          <PhotosPanel claimId={claimId} onAdded={() => setPhotosAdded((count) => count + 1)} />
          {/* A new version of the claim or a photo has a new entry: the history starts again. */}
          <History key={`${state.data.workflow.version}-${photosAdded}`} claimId={claimId} />
        </>
      )}
    </>
  );
}

function Panel({
  title,
  className = "",
  children,
}: {
  title: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <section className={`panel ${className}`} aria-label={title}>
      <h2>{title}</h2>
      {children}
    </section>
  );
}

function ReportedFacts({ claim }: { claim: ClaimFacts }) {
  return (
    <Panel title="Reported facts">
      <dl className="facts">
        <Fact name="Loss type">{humanize(claim.loss_type)}</Fact>
        <Fact name="Loss date">{formatDate(claim.loss_date)}</Fact>
        <Fact name="Reported">{formatDateTime(claim.reported_at)}</Fact>
        <Fact name="Circumstance">{humanize(claim.circumstance)}</Fact>
        <Fact name="Estimate">{formatMoney(claim.estimated_amount)}</Fact>
        <Fact name="Injuries">{claim.injuries ? "Yes" : "No"}</Fact>
        <Fact name="Third party involved">{claim.third_party ? "Yes" : "No"}</Fact>
        <Fact name="Police report">{claim.police_report_no ?? "None given"}</Fact>
        <Fact name="Received through">{claim.source === "api" ? "New claim form" : "Pipeline"}</Fact>
      </dl>
      <h3>Description</h3>
      {/* React shows this as plain text, so HTML typed by a customer is never run. */}
      <p className="free-text">{claim.description}</p>
    </Panel>
  );
}

function PolicyContext({ policy, vehicle }: { policy: Policy | null; vehicle: Vehicle | null }) {
  return (
    <Panel title="Policy context">
      {policy === null ? (
        <p>The policy number on this claim is not in the system, so cover cannot be checked.</p>
      ) : (
        <dl className="facts">
          <Fact name="Policy">{policy.policy_no}</Fact>
          <Fact name="Cover type">{COVER_LABELS[policy.cover_type]}</Fact>
          <Fact name="Period">
            {formatDate(policy.start_date)} to {formatDate(policy.end_date)}
          </Fact>
          <Fact name="Compulsory excess">{formatMoney(policy.compulsory_excess)}</Fact>
          <Fact name="Voluntary excess">{formatMoney(policy.voluntary_excess)}</Fact>
          <Fact name="Young driver excess, if it applies">{formatMoney(policy.young_driver_excess)}</Fact>
        </dl>
      )}
      {vehicle !== null && (
        <>
          <h3>Insured vehicle</h3>
          <dl className="facts">
            <Fact name="Registration">{vehicle.registration}</Fact>
            <Fact name="Vehicle">
              {vehicle.make} {vehicle.model}, {vehicle.year}
            </Fact>
            <Fact name="Value">{formatMoney(vehicle.value)}</Fact>
          </dl>
        </>
      )}
    </Panel>
  );
}

function RuleResults({ assessment }: { assessment: Assessment | null }) {
  if (assessment === null) {
    return (
      <Panel title="Rule results">
        <p>The rules have not run on this claim yet.</p>
      </Panel>
    );
  }
  // Largest first: what matters most for the route is at the top.
  const points = Object.entries(assessment.score_points).sort((a, b) => b[1] - a[1]);

  return (
    <Panel title="Rule results">
      <p className="small">Calculated by fixed rules. A team leader makes the decision.</p>
      <div className={`coverage ${assessment.coverage_result.toLowerCase()}`}>
        <strong>{COVERAGE_LABELS[assessment.coverage_result]}</strong>
        <p>{assessment.coverage_reason}</p>
        {assessment.coverage_clause_ids.length > 0 && (
          <p className="small">Policy wording: {assessment.coverage_clause_ids.join(", ")}</p>
        )}
      </div>
      <dl className="facts">
        <Fact name="Excess that applies">
          {assessment.excess_applicable === null
            ? "Only for a covered claim"
            : formatMoney(assessment.excess_applicable)}
        </Fact>
        <Fact name="Suggested route">{humanize(assessment.preliminary_route)}</Fact>
      </dl>

      <h3>Score: {assessment.score}</h3>
      {points.length === 0 ? (
        <p>Nothing on this claim adds points.</p>
      ) : (
        <dl className="facts">
          {points.map(([name, value]) => (
            <Fact key={name} name={humanize(name)}>
              +{value}
            </Fact>
          ))}
        </dl>
      )}

      <h3>Fraud indicators</h3>
      {assessment.indicators.length === 0 ? (
        <p>None found.</p>
      ) : (
        <>
          <ul>
            {assessment.indicators.map((indicator) => (
              <li key={indicator.code}>{indicator.detail}</li>
            ))}
          </ul>
          <p className="small">Signals that deserve a closer look, not proof of fraud.</p>
        </>
      )}
      <p className="small">
        Rules version {assessment.rules_version}, {formatDateTime(assessment.computed_at)}
      </p>
    </Panel>
  );
}

// Starts the agent, shows its newest run, and takes a team leader's decision. `onChange`
// loads the claim again, because each of these changes its status.
function AgentPanel({ detail, onChange }: { detail: ClaimDetail; onChange: () => void }) {
  const { claim, assessment, workflow } = detail;
  const { busy, error, submit } = useSubmit();
  const canStart = workflow.status === "NEW" || workflow.status === "INFO_REQUESTED";

  // The version of the claim that this page started a run on. Until the new version is
  // here, the button stays off.
  const [startedOn, setStartedOn] = useState<number | null>(null);

  async function start() {
    const problem = await submit((token) => startTriage(token, claim.claim_id));
    if (problem === null) setStartedOn(workflow.version);
    // 409: someone else was faster. The page must show that.
    if (problem === null || problem.status === 409) onChange();
  }

  return (
    <Panel title="Agent" className="agent">
      <p className="small">
        A language model reads the claim, the policy and the wording, and proposes one action.
      </p>
      {canStart && assessment !== null && (
        <button type="button" disabled={busy || startedOn === workflow.version} onClick={() => void start()}>
          {workflow.latest_run_id === null ? "Start the agent" : "Start the agent again"}
        </button>
      )}
      {error !== null && (
        <p role="alert" className="error">
          {error.message}
        </p>
      )}
      {workflow.latest_run_id !== null && (
        <LatestRun
          runId={workflow.latest_run_id}
          claimIsBehind={workflow.status === "UNDER_TRIAGE"}
          rulesRoute={assessment?.preliminary_route ?? null}
          onChange={onChange}
        />
      )}
    </Panel>
  );
}

function LatestRun({
  runId,
  claimIsBehind,
  rulesRoute,
  onChange,
}: {
  runId: number;
  claimIsBehind: boolean; // the claim, as this page knows it, still has the agent at work
  rulesRoute: Route | null;
  onChange: () => void;
}) {
  const { session } = useAuth();
  const { state, retry, refresh } = useAgentRun(runId);
  const run = state.kind === "ready" ? state.data : null;

  // The run has ended, so the claim has a new status.
  const mustReload = claimIsBehind && run !== null && run.status !== "RUNNING";
  useEffect(() => {
    if (mustReload) onChange();
  }, [mustReload, onChange]);

  const waiting = run?.recommendation?.status === "PENDING" ? run.recommendation : null;
  return (
    <>
      <AgentRunView state={state} onRetry={retry} />
      {waiting !== null && session?.user.role === "team_leader" && (
        <DecisionForm
          key={waiting.id}
          proposal={waiting}
          rulesRoute={rulesRoute}
          onChange={() => {
            refresh();
            onChange();
          }}
        />
      )}
      {run !== null && (
        <p className="small">
          <Link to={`/chat?claim=${encodeURIComponent(run.claim_id)}`}>
            Read this next to the wording chat
          </Link>
        </p>
      )}
    </>
  );
}

function WorkflowPanel({ workflow }: { workflow: Workflow }) {
  return (
    <Panel title="Workflow">
      <dl className="facts">
        <Fact name="Status">{humanize(workflow.status)}</Fact>
        <Fact name="Decision">
          {workflow.disposition === null
            ? "Waiting for a team leader"
            : humanize(workflow.disposition)}
        </Fact>
        {workflow.settlement_offer_amount !== null && (
          <Fact name="Settlement offer (simulated)">
            {formatMoney(workflow.settlement_offer_amount)}
          </Fact>
        )}
        {workflow.sla_due_at !== null && (
          <Fact name="Decision due">{formatDateTime(workflow.sla_due_at)}</Fact>
        )}
        {workflow.updated_at !== null && (
          <Fact name="Last change">
            {formatDateTime(workflow.updated_at)}
            {workflow.updated_by !== null && ` by ${workflow.updated_by}`}
          </Fact>
        )}
      </dl>
    </Panel>
  );
}

// Loads on its own, so a problem here never hides the claim. Its page number is in the
// URL (?history=2), like the queue's.
function History({ claimId }: { claimId: string }) {
  const [searchParams, setSearchParams] = useSearchParams();
  const location = useLocation();
  const page = readPage(searchParams.get("history"));
  const { state, retry } = useApi<AuditPage>(
    `/claims/${encodeURIComponent(claimId)}/audit?page=${page}`,
  );

  function goToPage(target: number) {
    // Keep location.state: it holds the queue filters for the back link.
    setSearchParams({ history: String(target) }, { state: location.state });
  }

  return (
    <Panel title="History">
      <RequestState state={state} what="history" onRetry={retry} />
      {state.kind === "ready" && state.data.total === 0 && (
        <p>Nothing has changed on this claim since the pipeline loaded it.</p>
      )}
      {state.kind === "ready" && state.data.total > 0 && (
        <>
          <ul className="history">
            {state.data.items.map((item) => (
              <HistoryEntry key={item.id} item={item} />
            ))}
          </ul>
          <Pager data={state.data} what="change" onPage={goToPage} />
        </>
      )}
    </Panel>
  );
}

function HistoryEntry({ item }: { item: AuditItem }) {
  // A value that stayed "none" says nothing.
  const names = Object.keys({ ...item.before, ...item.after }).filter(
    (name) => item.after?.[name] !== null || item.before?.[name] !== null,
  );
  // Simple values read as a sentence. Anything larger, such as the JSON a new claim was
  // sent with, is folded away.
  const isObject = (value: unknown) => typeof value === "object" && value !== null;
  const isLarge = (name: string) => isObject(item.before?.[name]) || isObject(item.after?.[name]);

  return (
    <li>
      <p>
        <strong>{humanize(item.action)}</strong> by {item.actor ?? "the system"},{" "}
        {formatDateTime(item.occurred_at)}
      </p>
      {names.filter((name) => !isLarge(name)).map((name) => (
        <p key={name} className="small">
          {fieldLabel(name)}: {changeText(item.before?.[name], item.after?.[name])}
        </p>
      ))}
      {names.filter(isLarge).map((name) => (
        <details key={name}>
          <summary>{fieldLabel(name)}</summary>
          <pre>{JSON.stringify(item.after?.[name] ?? item.before?.[name], null, 2)}</pre>
        </details>
      ))}
    </li>
  );
}

function fieldLabel(name: string): string {
  return FIELD_LABELS[name] ?? humanize(name);
}

// "NEW" -> "New"; with an old value, "New → Awaiting approval".
function changeText(before: unknown, after: unknown): string {
  return before === undefined ? valueText(after) : `${valueText(before)} → ${valueText(after)}`;
}

function valueText(value: unknown): string {
  if (value === null || value === undefined) return "none";
  // Codes such as AWAITING_APPROVAL become words; other text stays as it was written.
  const isCode = typeof value === "string" && /^[A-Z_]+$/.test(value);
  return isCode ? humanize(value) : String(value);
}
