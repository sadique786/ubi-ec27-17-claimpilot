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
