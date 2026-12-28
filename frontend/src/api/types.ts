// Hand-written TypeScript copies of the backend's Pydantic models.
// Source of truth: docs/api/openapi.json, which the backend generates.
// When a backend model changes, change the matching type here in the same commit;
// contract.test.ts fails if the lists or the test data no longer match.

export type Role = "handler" | "team_leader";

export type ClaimStatus =
  | "NEW"
  | "UNDER_TRIAGE"
  | "AWAITING_APPROVAL"
  | "DISPOSITIONED"
  | "INFO_REQUESTED";

// The route the rules suggest. A team leader's decision (disposition) is separate.
export type Route = "FAST_TRACK" | "STANDARD" | "COMPLEX";

export type Disposition = Route | "SIU_REFERRAL";

export type CoverType = "TPO" | "TPFT" | "COMP";

export type SortOrder = "newest" | "due_soonest" | "highest_score";

export type LossType =
  | "collision"
  | "theft"
  | "fire"
  | "windscreen"
  | "vandalism"
  | "flood"
  | "third_party_injury";

export type Circumstance =
  | "none_reported"
  | "unlicensed_driver"
  | "alcohol_or_drugs"
  | "hire_or_reward"
  | "racing"
  | "wear_or_breakdown"
  | "keys_left_in_vehicle";

// REFER: the wording says that a person must decide, or a fact is missing.
export type CoverageResult = "COVERED" | "NOT_COVERED" | "REFER";

// The same values as lists, for the filter controls. Typing them as ClaimStatus[],
// LossType[] and so on means the compiler rejects a misspelt value.
export const ROUTES: Route[] = ["FAST_TRACK", "STANDARD", "COMPLEX"];

export const DISPOSITIONS: Disposition[] = [...ROUTES, "SIU_REFERRAL"];

export const COVER_TYPES: CoverType[] = ["TPO", "TPFT", "COMP"];

export const SORT_ORDERS: SortOrder[] = ["newest", "due_soonest", "highest_score"];

// Where a claim stands with its time target. The first three have no decision yet.
export type SlaState = "OVERDUE" | "DUE_SOON" | "DUE_LATER" | "DECIDED_IN_TIME" | "DECIDED_LATE";

export const SLA_STATES: SlaState[] = [
  "OVERDUE",
  "DUE_SOON",
  "DUE_LATER",
  "DECIDED_IN_TIME",
  "DECIDED_LATE",
];

export const CLAIM_STATUSES: ClaimStatus[] = [
  "NEW",
  "UNDER_TRIAGE",
  "AWAITING_APPROVAL",
  "DISPOSITIONED",
  "INFO_REQUESTED",
];

export const LOSS_TYPES: LossType[] = [
  "collision",
  "theft",
  "fire",
  "windscreen",
  "vandalism",
  "flood",
  "third_party_injury",
];

export const CIRCUMSTANCES: Circumstance[] = [
  "none_reported",
  "unlicensed_driver",
  "alcohol_or_drugs",
  "hire_or_reward",
  "racing",
  "wear_or_breakdown",
  "keys_left_in_vehicle",
];

// POST /api/v1/auth/token
export interface Token {
  access_token: string;
  token_type: "bearer";
  expires_in: number; // seconds
}

// GET /api/v1/auth/me
export interface Me {
  id: number;
  username: string;
  role: Role;
}

// One row of GET /api/v1/claims
export interface ClaimQueueItem {
  claim_id: string;
  policy_no: string | null; // null for orphan claims (unknown policy number)
  cover_type: CoverType | null;
  loss_date: string; // "YYYY-MM-DD"
  reported_at: string; // ISO 8601 date-time
  loss_type: LossType;
  estimated_amount: string; // decimal string such as "4137.50"; never converted to a number
  status: ClaimStatus;
  disposition: Disposition | null;
  preliminary_route: Route;
  score: number;
  indicator_codes: string[]; // e.g. ["LATE_REPORT"]; risk signals, not proof of fraud
  sla_due_at: string; // ISO 8601 date-time
}

export interface ClaimPage {
  items: ClaimQueueItem[];
  total: number;
  page: number;
  size: number;
}

// GET /api/v1/claims/{claim_id}: five blocks, so that a rule result is never mixed up
// with what a person decided.
export interface ClaimDetail {
  claim: ClaimFacts;
  policy: Policy | null; // null for an unknown policy number
  vehicle: Vehicle | null;
  assessment: Assessment | null; // null only while the rules have not run on the claim
  workflow: Workflow;
}

// The facts as reported. They never change.
export interface ClaimFacts {
  claim_id: string;
  policy_no: string | null;
  loss_date: string;
  reported_at: string;
  loss_type: LossType;
  circumstance: Circumstance;
  description: string;
  estimated_amount: string;
  injuries: boolean;
  third_party: boolean;
  police_report_no: string | null;
  source: "batch" | "api"; // from the pipeline, or captured on the New claim screen
}

export interface Policy {
  policy_no: string;
  start_date: string;
  end_date: string;
  cover_type: CoverType;
  compulsory_excess: string;
  voluntary_excess: string;
  young_driver_excess: string;
}

export interface Vehicle {
  registration: string;
  make: string;
  model: string;
  year: number;
  value: string;
}

// GET /api/v1/policies/{policy_no}
export interface PolicyDetail {
  policy: Policy;
  vehicle: Vehicle | null;
}

// What the rules in core/ calculated. Nobody has decided anything yet.
export interface Assessment {
  coverage_result: CoverageResult;
  coverage_clause_ids: string[]; // e.g. ["PW-1.3"], clauses of the policy wording
  coverage_reason: string;
  excess_applicable: string | null; // null when the claim is not covered or referred
  preliminary_route: Route;
  score: number;
  score_points: Record<string, number>; // e.g. {"injury": 60}; they add up to the score
  indicators: Indicator[];
  rules_version: string;
  computed_at: string;
}

export interface Indicator {
  code: string;
  detail: string;
}

export interface Workflow {
  status: ClaimStatus;
  disposition: Disposition | null; // the team leader's decision
  settlement_offer_amount: string | null;
  sla_due_at: string | null;
  updated_by: string | null;
  updated_at: string | null;
  version: number;
  latest_run_id: number | null; // of the agent
}

// One entry of GET /api/v1/claims/{claim_id}/audit. `before` and `after` depend on the
// action, so their values are unknown until they are checked.
export interface AuditItem {
  id: number;
  occurred_at: string;
  actor_type: "user" | "system";
  actor: string | null;
  action: string;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  request_id: string | null;
}

export interface AuditPage {
  items: AuditItem[];
  total: number;
  page: number;
  size: number;
}

export type MediaType = "image/jpeg" | "image/png" | "image/webp";

export const MEDIA_TYPES: MediaType[] = ["image/jpeg", "image/png", "image/webp"];

// Body of POST /api/v1/claims/{claim_id}/photos. There is no field for the photo itself.
export interface NewPhoto {
  file_name: string;
  media_type: MediaType;
  size_bytes: number;
  sha256: string; // lower-case hexadecimal
  caption: string | null;
}

export interface Photo extends NewPhoto {
  id: number;
  added_by: string;
  added_at: string;
}

export interface ClaimPhotos {
  items: Photo[]; // oldest first
}

export interface SuggestedRepairer {
  id: number;
  name: string;
  reasons: string[];
}

export interface RepairerSuggestion {
  items: SuggestedRepairer[]; // best first, at most 3
  none_because: string | null; // set exactly when there is no suggestion
}

// One count of GET /api/v1/metrics/workload. `queue` is where the claims are now: the
// approved decision, or the suggested route while there is none.
export interface WorkloadItem {
  queue: Disposition;
  status: ClaimStatus;
  claim_count: number;
}

export interface Workload {
  as_of: string; // ISO 8601 date-time
  total_claims: number;
  items: WorkloadItem[];
}

// GET /api/v1/metrics/sla. `queue` is where the claims wait for their first decision: the
// suggested route, whatever was decided later. The states have the names of SlaState.
export type QueueSla = { queue: Route; target_days: number } & Record<Lowercase<SlaState>, number>;

export interface SlaMetrics {
  as_of: string; // ISO 8601 date-time
  total_claims: number;
  items: QueueSla[];
}

// GET /api/v1/metrics/queues: numbers of the last published pipeline run.
interface GroupMetrics {
  claim_count: number;
  avg_estimate: string; // decimal string, as all money
  indicator_rate: string; // share of claims with a fraud indicator, "0.0883" = 8.8%
}

export interface RouteMetrics extends GroupMetrics {
  preliminary_route: Route;
}

export interface LossTypeMetrics extends GroupMetrics {
  loss_type: LossType;
}

export interface MonthMetrics {
  month: string; // first day of the month, "2026-08-01"
  preliminary_route: Route;
  claim_count: number;
}

export interface QueueMetrics {
  run_id: string | null; // null until a run has published claims
  as_of: string | null;
  total_claims: number;
  by_route: RouteMetrics[];
  by_loss_type: LossTypeMetrics[];
  by_month: MonthMetrics[]; // a route without claims in a month has no row
}

export interface RunSummary {
  run_id: string;
  status: "RUNNING" | "PUBLISHED" | "FAILED";
  started_at: string;
  ended_at: string | null;
}

export interface QualityCheck {
  check_name: string;
  layer: "silver" | "gold";
  severity: "WARN" | "BLOCK"; // WARN: published and flagged. BLOCK: the run is not published
  passed: boolean;
  checked_count: number;
  failed_count: number;
  sample_ids: string[]; // the first failing records, at most 20
}

// GET /api/v1/data-quality/latest: the last finished run, failed runs included.
export interface QualityReport {
  run: RunSummary | null; // null until a run has finished
  checks: QualityCheck[];
}

// One item of GET /api/v1/pipeline/runs (team leaders only)
export interface PipelineRun extends RunSummary {
  params: Record<string, unknown>;
  params_hash: string;
  rows_bronze: number | null; // the three counts are null unless the run was published
  rows_silver: number | null;
  rows_gold: number | null;
  checksums: Record<string, unknown> | null;
}

export interface RunPage {
  items: PipelineRun[];
  total: number;
  page: number;
  size: number;
}

// POST /api/v1/claims/fnol. The server sets the claim ID, report time and status, and
// answers with a ClaimDetail.
export interface NewClaim {
  policy_no: string;
  loss_date: string;
  loss_type: LossType;
  circumstance: Circumstance;
  description: string;
  estimated_amount: string; // sent as typed; the server checks it
  injuries: boolean;
  third_party: boolean;
  police_report_no: string | null;
  confirm_duplicate: boolean; // true: save it although the same incident was reported before
}

// The two documents that can be searched.
export type DocumentId = "motor_policy_wording" | "claims_handling_manual";

export const DOCUMENTS: DocumentId[] = ["motor_policy_wording", "claims_handling_manual"];

// POST /api/v1/chat. null means "no filter".
export interface ChatQuestion {
  question: string;
  cover_type: CoverType | null;
  document: DocumentId | null;
}

// A clause that the answer rests on, as it is stored in the database.
export interface Citation {
  document: string;
  section: string;
  clause_id: string;
  title: string;
  text: string;
}

export interface SearchedClause {
  clause_id: string;
  similarity: number;
}

export interface ChatAnswer {
  answerable: boolean;
  answer: string; // "Not found in the available sources." when answerable is false
  citations: Citation[];
  searched: SearchedClause[]; // what the search found, closest first, also for a refusal
}

// What a proposal of the agent, or a decision of a team leader, does with the claim.
export type Action =
  | "CONFIRM_ROUTE"
  | "CHANGE_ROUTE" // only a team leader can choose this
  | "REFER_SIU"
  | "SETTLEMENT_OFFER"
  | "REQUEST_INFO";

export const ACTIONS: Action[] = [
  "CONFIRM_ROUTE",
  "CHANGE_ROUTE",
  "REFER_SIU",
  "SETTLEMENT_OFFER",
  "REQUEST_INFO",
];

export type RunStatus = "RUNNING" | "COMPLETED" | "FAILED" | "TIMED_OUT" | "STEP_LIMIT";

export interface AgentStep {
  step_no: number;
  kind: "DESCRIPTION" | "TOOL" | "REPLY";
  tool_name: string | null; // only for TOOL
  input: Record<string, unknown> | null;
  output: Record<string, unknown> | null;
  error: string | null; // a failed look-up, or why the reply was refused
  duration_ms: number;
  created_at: string;
}

export interface CitedClause {
  clause_id: string;
  title: string;
  text: string;
}

// The agent's proposal, and the team leader's decision once there is one.
export interface Recommendation {
  id: number;
  claim_id: string;
  agent_run_id: number;
  action: Action;
  proposed_route: Route | null;
  proposed_amount: string | null;
  coverage_result: CoverageResult;
  coverage_statement: string;
  reason: string;
  citations: CitedClause[];
  next_steps: string[];
  warnings: string[];
  created_at: string;
  status: "PENDING" | "APPROVED" | "OVERRIDDEN" | "REJECTED";
  final_action: Action | null;
  final_route: Route | null;
  final_amount: string | null;
  decided_by: string | null;
  decided_at: string | null;
  decision_reason: string | null;
}

// GET /api/v1/agent-runs/{run_id}, also the answer of POST /claims/{claim_id}/triage
export interface AgentRun {
  id: number;
  claim_id: string;
  started_by: string;
  model_name: string;
  status: RunStatus;
  started_at: string;
  ended_at: string | null;
  error: string | null; // why there is no proposal
  steps: AgentStep[]; // grows while the run works
  recommendation: Recommendation | null;
}

// One item of GET /api/v1/recommendations (team leaders only)
export interface WaitingItem {
  id: number;
  agent_run_id: number;
  claim_id: string;
  loss_type: LossType;
  estimated_amount: string;
  sla_due_at: string | null;
  action: Action;
  proposed_route: Route | null;
  proposed_amount: string | null;
  coverage_result: CoverageResult;
  warnings: string[];
  created_at: string;
  started_by: string;
}

export interface WaitingPage {
  items: WaitingItem[];
  total: number;
  page: number;
  size: number;
}

// POST /api/v1/recommendations/{id}/approve. Without an override the proposal counts.
export interface Approval {
  override?: { action: Action; route?: Route; amount?: string };
  reason?: string;
}

// POST /api/v1/customer/claim-status, the only claim data without a login
export interface ClaimLookup {
  claim_id: string;
  policy_no: string;
  registration: string;
}

export type CustomerStatus = "RECEIVED" | "IN_ASSESSMENT" | "INFO_NEEDED" | "ASSESSED";

export interface CustomerClaim {
  claim_id: string;
  loss_type: LossType;
  reported_on: string;
  status: CustomerStatus;
  updated_on: string;
}

export interface ErrorDetail {
  field: string; // e.g. "body.loss_date"
  problem: string;
}

// Every backend error has this shape (backend/app/errors.py).
export interface ErrorBody {
  error: {
    code: string;
    message: string;
    details: ErrorDetail[];
    request_id: string;
  };
}
