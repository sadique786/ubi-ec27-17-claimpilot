// Hand-written TypeScript copies of the backend's Pydantic models.
// Source of truth: backend/app/api/auth.py and backend/app/api/claims.py.
// When a backend model changes, change the matching type here in the same commit.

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

export type LossType =
  | "collision"
  | "theft"
  | "fire"
  | "windscreen"
  | "vandalism"
  | "flood"
  | "third_party_injury";

// The same values as lists, for the filter drop-downs. Typing them as ClaimStatus[] and
// LossType[] means the compiler rejects a misspelt value.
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
  cover_type: string | null;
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

// Every backend error has this shape (backend/app/errors.py).
export interface ErrorBody {
  error: {
    code: string;
    message: string;
    details: { field: string; problem: string }[];
    request_id: string;
  };
}
