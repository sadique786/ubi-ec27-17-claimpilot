// A fake backend for tests: replaces window.fetch and answers like the FastAPI app.
// It records every request so tests can check what the frontend sent.
import { vi } from "vitest";
import type {
  AgentRun,
  AuditItem,
  ChatAnswer,
  ClaimDetail,
  ClaimPhotos,
  ClaimQueueItem,
  ClaimStatus,
  CustomerClaim,
  ErrorDetail,
  LossType,
  NewClaim,
  NewPhoto,
  PipelineRun,
  PolicyDetail,
  QualityReport,
  QueueMetrics,
  Recommendation,
  RepairerSuggestion,
  Role,
  SlaMetrics,
  WaitingItem,
  Workload,
} from "../api/types";

export const VALID_USER = { username: "handler1", password: "handler-password-123" };
export const TOKEN = "test-token";

export interface RecordedRequest {
  method: string;
  path: string; // path with query, without the /api/v1 prefix
  authorization: string | null;
  body: string | null;
}

const LOSS_TYPES: LossType[] = ["collision", "theft", "fire", "windscreen"];

// 26 claims like the M1 sample. Three have special values that the tests look for.
export function sampleClaims(): ClaimQueueItem[] {
  return Array.from({ length: 26 }, (_, i) => {
    const n = String(i + 1).padStart(4, "0");
    return {
      claim_id: `CLM-S-${n}`,
      policy_no: i === 8 ? null : `POL-S-${String((i % 19) + 1).padStart(4, "0")}`,
      cover_type: i === 8 ? null : "COMP",
      loss_date: "2026-06-03",
      reported_at: "2026-06-04T09:30:00Z",
      loss_type: LOSS_TYPES[i % LOSS_TYPES.length],
      estimated_amount: i === 0 ? "1000000.10" : "4137.50",
      status: (i % 2 === 0 ? "NEW" : "UNDER_TRIAGE") as ClaimStatus,
      disposition: i === 2 ? "SIU_REFERRAL" : null, // CLM-S-0003 was decided
      preliminary_route: "STANDARD",
      score: 30,
      indicator_codes: i === 0 ? ["LATE_REPORT", "EARLY_LOSS"] : [],
      sla_due_at: "2026-06-09T09:30:00Z",
    };
  });
}

export function sampleWorkload(): Workload {
  return {
    as_of: "2026-06-10T08:00:00Z",
    total_claims: 1236,
    items: [
      { queue: "STANDARD", status: "NEW", claim_count: 1200 },
      { queue: "STANDARD", status: "UNDER_TRIAGE", claim_count: 35 },
      { queue: "SIU_REFERRAL", status: "DISPOSITIONED", claim_count: 1 },
    ],
  };
}

export function sampleSla(): SlaMetrics {
  const none = { overdue: 0, due_soon: 0, due_later: 0, decided_in_time: 0, decided_late: 0 };
  return {
    as_of: "2026-06-10T08:00:00.123456Z",
    total_claims: 1236,
    items: [
      { ...none, queue: "FAST_TRACK", target_days: 2, decided_in_time: 1 },
      { ...none, queue: "STANDARD", target_days: 5, overdue: 1100, due_soon: 30, due_later: 104 },
      { ...none, queue: "COMPLEX", target_days: 10, decided_late: 1 },
    ],
  };
}

// March has no claims, and April has none for the standard and complex routes.
export function sampleMetrics(): QueueMetrics {
  return {
    run_id: "11111111-1111-4111-8111-111111111111",
    as_of: "2026-06-09T06:00:00Z",
    total_claims: 1000,
    by_route: [
      {
        preliminary_route: "COMPLEX",
        claim_count: 200,
        avg_estimate: "8364.20",
        indicator_rate: "0.3104",
      },
      {
        preliminary_route: "FAST_TRACK",
        claim_count: 300,
        avg_estimate: "1215.70",
        indicator_rate: "0.0000",
      },
      {
        preliminary_route: "STANDARD",
        claim_count: 500,
        avg_estimate: "3420.79",
        indicator_rate: "0.0883",
      },
    ],
    by_loss_type: [
      {
        loss_type: "collision",
        claim_count: 250,
        avg_estimate: "2869.74",
        indicator_rate: "0.1037",
      },
      { loss_type: "theft", claim_count: 750, avg_estimate: "8279.14", indicator_rate: "0.3679" },
    ],
    by_month: [
      { month: "2026-02-01", preliminary_route: "COMPLEX", claim_count: 200 },
      { month: "2026-02-01", preliminary_route: "FAST_TRACK", claim_count: 100 },
      { month: "2026-02-01", preliminary_route: "STANDARD", claim_count: 500 },
      { month: "2026-04-01", preliminary_route: "FAST_TRACK", claim_count: 200 },
    ],
  };
}

export function sampleQuality(): QualityReport {
  return {
    run: {
      run_id: "11111111-1111-4111-8111-111111111111",
      status: "PUBLISHED",
      started_at: "2026-06-09T05:59:00Z",
      ended_at: "2026-06-09T06:00:00Z",
    },
    checks: [
      {
        check_name: "vehicle_registration_format",
        layer: "silver",
        severity: "WARN",
        passed: false,
        checked_count: 15000,
        failed_count: 1200,
        sample_ids: ["CLM-S-0001", "POL-S-0007"],
      },
      {
        check_name: "dates_in_order",
        layer: "silver",
        severity: "WARN",
        passed: true,
        checked_count: 10000,
        failed_count: 0,
        sample_ids: [],
      },
      {
        check_name: "one_route_per_claim",
        layer: "gold",
        severity: "BLOCK",
        passed: true,
        checked_count: 10000,
        failed_count: 0,
        sample_ids: [],
      },
    ],
  };
}

export function sampleChatAnswer(): ChatAnswer {
  return {
    answerable: true,
    answer: "Third party only cover does not include damage to the windscreen.",
    citations: [
      {
        document: "Motor Policy Wording",
        section: "Section D: Windscreen and windows",
        clause_id: "PW-D.4",
        title: "No windscreen cover without comprehensive cover",
        text: "Third party only does not include Section D.\n\n<b>Not HTML</b>",
      },
    ],
    searched: [{ clause_id: "PW-D.4", similarity: 0.81 }],
  };
}

export const NOT_FOUND: ChatAnswer = {
  answerable: false,
  answer: "Not found in the available sources.",
  citations: [],
  searched: [{ clause_id: "PW-1.3", similarity: 0.65 }],
};

// 26 runs, newest first. The newest one failed.
export function sampleRuns(): PipelineRun[] {
  return Array.from({ length: 26 }, (_, i) => ({
    run_id: `run-${26 - i}`,
    status: i === 0 ? "FAILED" : "PUBLISHED",
    started_at: `2026-05-${String(26 - i).padStart(2, "0")}T06:00:00Z`,
    ended_at: `2026-05-${String(26 - i).padStart(2, "0")}T06:01:00Z`,
    params: { run_date: "2026-05-01" },
    params_hash: "abc123",
    rows_bronze: i === 0 ? null : 10000,
    rows_silver: i === 0 ? null : 9990,
    rows_gold: i === 0 ? null : 9990,
    checksums: i === 0 ? null : { gold: { content: "def456" } },
  }));
}

// CLM-S-0001 in full: a theft that a person must look at.
export function sampleDetail(): ClaimDetail {
  return {
    claim: {
      claim_id: "CLM-S-0001",
      policy_no: "POL-S-0001",
      loss_date: "2026-06-03",
      reported_at: "2026-06-04T09:30:00Z",
      loss_type: "theft",
      circumstance: "keys_left_in_vehicle",
      description: "Car taken from a <b>station</b> car park.",
      estimated_amount: "57145.00",
      injuries: false,
      third_party: true,
      police_report_no: null,
      source: "batch",
    },
    policy: {
      policy_no: "POL-S-0001",
      start_date: "2026-01-10",
      end_date: "2027-01-09",
      cover_type: "COMP",
      compulsory_excess: "250.00",
      voluntary_excess: "100.00",
      young_driver_excess: "300.00",
    },
    vehicle: {
      registration: "FP41 JGW",
      make: "BMW",
      model: "3 Series",
      year: 2025,
      value: "37350.00",
    },
    assessment: {
      coverage_result: "REFER",
      coverage_clause_ids: ["PW-N.2", "PW-B.3"],
      coverage_reason: "The theft has no police report number.",
      excess_applicable: null,
      preliminary_route: "COMPLEX",
      score: 75,
      score_points: { theft_or_fire: 15, estimate: 60 },
      indicators: [{ code: "THEFT_NO_POLICE_REPORT", detail: "Theft without a police report" }],
      rules_version: "1.0.0",
      computed_at: "2026-06-10T08:00:00Z",
    },
    workflow: {
      status: "NEW",
      disposition: null,
      settlement_offer_amount: null,
      sla_due_at: "2026-06-14T09:30:00Z",
      updated_by: null,
      updated_at: null,
      version: 1,
      latest_run_id: null,
    },
  };
}

export function samplePolicy(): PolicyDetail {
  const { policy, vehicle } = sampleDetail();
  if (policy === null) throw new Error("the sample claim has a policy");
  return { policy, vehicle };
}

export const sampleNewClaim: NewClaim = {
  policy_no: "POL-S-0001",
  loss_date: "2026-06-03",
  loss_type: "vandalism",
  circumstance: "none_reported",
  description: "Scratched door",
  estimated_amount: "250.00",
  injuries: false,
  third_party: true,
  police_report_no: null,
  confirm_duplicate: false,
};

// What the server makes of a new claim.
function onlineClaim(): ClaimDetail {
  const detail = sampleDetail();
  return { ...detail, claim: { ...detail.claim, claim_id: "CLM-API-000001", source: "api" } };
}

export function sampleHistory(): AuditItem[] {
  return [
    {
      id: 2,
      occurred_at: "2026-06-05T10:00:00Z",
      actor_type: "system",
      actor: null,
      action: "STATUS_CHANGED",
      before: { status: "NEW", disposition: null },
      after: { status: "AWAITING_APPROVAL", disposition: "SIU_REFERRAL" },
      request_id: null,
    },
    {
      id: 1,
      occurred_at: "2026-06-04T09:30:00Z",
      actor_type: "user",
      actor: "handler1",
      action: "CLAIM_CREATED",
      before: null,
      after: { status: "NEW", submitted: { policy_no: "POL-S-0001" } },
      request_id: "req-1",
    },
  ];
}

export function sampleRepairers(): RepairerSuggestion {
  return {
    items: [
      {
        id: 7,
        name: "Sample Bodyshop 07",
        reasons: ["Repairs bodywork", "Specialist for BMW", "Can start in 7 days"],
      },
      {
        id: 1,
        name: "Sample Bodyshop 01",
        reasons: ["Repairs bodywork", "Works on all makes", "Can start in 4 days"],
      },
    ],
    none_because: null,
  };
}

export function samplePhotos(): ClaimPhotos {
  return {
    items: [
      {
        id: 1,
        file_name: "front.jpg",
        media_type: "image/jpeg",
        size_bytes: 2_345_678,
        sha256: "a".repeat(64),
        caption: "Damage at the <b>front</b>",
        added_by: "handler1",
        added_at: "2026-06-05T10:00:00Z",
      },
    ],
  };
}

// A finished run on CLM-S-0001 whose proposal waits for a team leader.
export function sampleRun(): AgentRun {
  return {
    id: 7,
    claim_id: "CLM-S-0001",
    started_by: "handler1",
    model_name: "test-model",
    status: "COMPLETED",
    started_at: "2026-06-10T09:00:00Z",
    ended_at: "2026-06-10T09:01:30Z",
    error: null,
    steps: [
      {
        step_no: 1,
        kind: "DESCRIPTION",
        tool_name: null,
        input: null,
        output: { found: "ordinary_accident" },
        error: null,
        duration_ms: 1500,
        created_at: "2026-06-10T09:00:02Z",
      },
      {
        step_no: 2,
        kind: "TOOL",
        tool_name: "get_policy",
        input: { policy_no: "POL-X" },
        output: null,
        error: "The policy of this claim is POL-S-0001",
        duration_ms: 4,
        created_at: "2026-06-10T09:00:20Z",
      },
      {
        step_no: 3,
        kind: "REPLY",
        tool_name: null,
        input: null,
        output: { action: "SETTLEMENT_OFFER" },
        error: null,
        duration_ms: 20_000,
        created_at: "2026-06-10T09:01:30Z",
      },
    ],
    recommendation: sampleProposal(),
  };
}

export function sampleProposal(): Recommendation {
  return {
    id: 3,
    claim_id: "CLM-S-0001",
    agent_run_id: 7,
    action: "SETTLEMENT_OFFER",
    proposed_route: "FAST_TRACK",
    proposed_amount: "460.00",
    coverage_result: "COVERED",
    coverage_statement: "Section C covers collision damage.",
    reason: "The description fits the record.",
    citations: [{ clause_id: "PW-C.1", title: "Collision", text: "We cover <b>damage</b>." }],
    next_steps: ["Ask for photographs."],
    warnings: ["A number in the reason is not in the look-ups."],
    created_at: "2026-06-10T09:01:30Z",
    status: "PENDING",
    final_action: null,
    final_route: null,
    final_amount: null,
    decided_by: null,
    decided_at: null,
    decision_reason: null,
  };
}

export function sampleWaiting(): WaitingItem {
  return {
    id: 3,
    agent_run_id: 7,
    claim_id: "CLM-S-0001",
    loss_type: "theft",
    estimated_amount: "535.00",
    sla_due_at: "2026-06-14T09:30:00Z",
    action: "SETTLEMENT_OFFER",
    proposed_route: "FAST_TRACK",
    proposed_amount: "460.00",
    coverage_result: "COVERED",
    warnings: ["A number in the reason is not in the look-ups."],
    created_at: "2026-06-10T09:01:30Z",
    started_by: "handler1",
  };
}

export function sampleCustomerClaim(): CustomerClaim {
  return {
    claim_id: "CLM-S-0001",
    loss_type: "theft",
    reported_on: "2026-06-04",
    status: "IN_ASSESSMENT",
    updated_on: "2026-06-10",
  };
}

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", "X-Request-ID": "req-test" },
  });
}

function errorBody(code: string, message: string, details: ErrorDetail[] = []) {
  return { error: { code, message, details, request_id: "req-test" } };
}

// How POST /claims/fnol can go wrong. "offline": the request gets no answer.
export type FnolProblem = "offline" | { status: number; message: string; details?: ErrorDetail[] };

export interface FakeBackend {
  requests: RecordedRequest[];
  // Set to make GET /claims answer with this status (401 = expired token, 500 = failure).
  failClaimsWith: number | null;
  failWorkloadWith: number | null;
  failHistoryWith: number | null;
  // What GET /claims/CLM-S-0001 and its /audit answer. Tests change these.
  detail: ClaimDetail;
  history: AuditItem[];
  photos: ClaimPhotos;
  repairers: RepairerSuggestion;
  // The next POSTs of a photo fail like this, one entry each. Then they succeed.
  photoProblems: { status: number; message: string }[];
  // The next POSTs of a new claim fail like this, one entry each. Then they succeed.
  fnolProblems: FnolProblem[];
  // Answers to the next questions; after that, sampleChatAnswer().
  chatReplies: (ChatAnswer | FnolProblem)[];
  // When set, a question is answered only after this promise.
  chatGate: Promise<void> | null;
  // Set to a promise to hold back the answer to a new claim until it resolves.
  fnolGate: Promise<void> | null;
  role: Role; // of the user who signs in
  metrics: QueueMetrics;
  failMetricsWith: number | null;
  quality: QualityReport;
  failQualityWith: number | null;
  // What GET /agent-runs/{run_id} answers. Starting the agent sets it to a run without steps.
  run: AgentRun;
  waiting: WaitingItem[];
  // The next start or decision fails like this, one entry each. Then they succeed.
  agentProblems: { status: number; message: string; details?: ErrorDetail[] }[];
  // Answers to the next customers. A number is an error page of nginx or the backend.
  customerReplies: (CustomerClaim | number | "offline")[];
}

export function installFakeBackend(): FakeBackend {
  const state: FakeBackend = {
    requests: [],
    failClaimsWith: null,
    failWorkloadWith: null,
    failHistoryWith: null,
    detail: sampleDetail(),
    history: [],
    photos: { items: [] },
    repairers: { items: [], none_because: "The car was stolen." },
    photoProblems: [],
    fnolProblems: [],
    chatReplies: [],
    chatGate: null,
    fnolGate: null,
    role: "handler",
    metrics: sampleMetrics(),
    failMetricsWith: null,
    quality: sampleQuality(),
    failQualityWith: null,
    run: sampleRun(),
    waiting: [sampleWaiting()],
    agentProblems: [],
    customerReplies: [],
  };
  const claims = sampleClaims();

  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    const path = url.pathname.replace("/api/v1", "") + url.search;
    const headers = new Headers(init?.headers);
    const body = init?.body ? String(init.body) : null;
    state.requests.push({
      method: init?.method ?? "GET",
      path,
      authorization: headers.get("Authorization"),
      body,
    });

    if (url.pathname === "/api/v1/auth/token") {
      const form = new URLSearchParams(body ?? "");
      if (
        form.get("username") === VALID_USER.username &&
        form.get("password") === VALID_USER.password
      ) {
        return json(200, { access_token: TOKEN, token_type: "bearer", expires_in: 1800 });
      }
      return json(401, errorBody("UNAUTHENTICATED", "Incorrect username or password"));
    }

    if (url.pathname === "/api/v1/customer/claim-status") {
      const reply = state.customerReplies.shift() ?? sampleCustomerClaim();
      if (reply === "offline") throw new TypeError("Failed to fetch");
      if (typeof reply === "number") return new Response("<html></html>", { status: reply });
      return json(200, reply);
    }

    if (headers.get("Authorization") !== `Bearer ${TOKEN}`) {
      return json(401, errorBody("UNAUTHENTICATED", "Not authenticated"));
    }

    if (url.pathname === "/api/v1/auth/me") {
      return json(200, { id: 1, username: VALID_USER.username, role: state.role });
    }

    if (url.pathname === "/api/v1/claims") {
      if (state.failClaimsWith === 401) {
        return json(401, errorBody("UNAUTHENTICATED", "Token expired"));
      }
      if (state.failClaimsWith !== null) {
        return json(state.failClaimsWith, errorBody("INTERNAL_ERROR", "Internal server error"));
      }
      const wanted = (name: string) => url.searchParams.get(name);
      const page = Number(url.searchParams.get("page") ?? "1");
      const size = Number(url.searchParams.get("size") ?? "25");
      const matches = (name: string, value: string | null) =>
        wanted(name) === null || wanted(name) === value;
      const matching = claims.filter(
        (c) =>
          matches("queue", c.disposition ?? c.preliminary_route) &&
          matches("route", c.preliminary_route) &&
          matches("status", c.status) &&
          matches("loss_type", c.loss_type) &&
          matches("cover_type", c.cover_type) &&
          c.claim_id.includes(wanted("q") ?? ""),
      );
      const items = matching.slice((page - 1) * size, page * size);
      return json(200, { items, total: matching.length, page, size });
    }

    if (url.pathname === "/api/v1/claims/fnol") {
      if (state.fnolGate) await state.fnolGate;
      const problem = state.fnolProblems.shift();
      if (problem === "offline") throw new TypeError("Failed to fetch");
      if (problem) {
        return json(problem.status, errorBody("PROBLEM", problem.message, problem.details));
      }
      return json(201, onlineClaim());
    }

    if (url.pathname === "/api/v1/chat") {
      if (state.chatGate) await state.chatGate;
      const reply = state.chatReplies.shift() ?? sampleChatAnswer();
      if (reply === "offline") throw new TypeError("Failed to fetch");
      if ("status" in reply) return json(reply.status, errorBody("PROBLEM", reply.message));
      return json(200, reply);
    }

    if (url.pathname === "/api/v1/claims/CLM-API-000001") {
      return json(200, onlineClaim());
    }

    if (url.pathname === "/api/v1/claims/CLM-API-000001/audit") {
      return json(200, { items: [sampleHistory()[1]], total: 1, page: 1, size: 25 });
    }

    if (url.pathname === "/api/v1/policies/POL-S-0001") {
      return json(200, samplePolicy());
    }

    if (url.pathname === "/api/v1/claims/CLM-S-0001") {
      return json(200, state.detail);
    }

    if (/^\/api\/v1\/claims\/[^/]+\/repairers$/.test(url.pathname)) {
      return json(200, state.repairers);
    }

    if (/^\/api\/v1\/claims\/[^/]+\/photos$/.test(url.pathname)) {
      if (init?.method !== "POST") return json(200, state.photos);
      const problem = state.photoProblems.shift();
      if (problem) return json(problem.status, errorBody("PROBLEM", problem.message));
      const added = {
        ...(JSON.parse(body ?? "{}") as NewPhoto),
        id: state.photos.items.length + 1,
        added_by: "handler1",
        added_at: "2026-06-10T08:00:00Z",
      };
      state.photos = { items: [...state.photos.items, added] };
      return json(201, state.photos);
    }

    if (url.pathname === "/api/v1/claims/CLM-S-0001/triage") {
      const problem = state.agentProblems.shift();
      if (problem) return json(problem.status, errorBody("PROBLEM", problem.message));
      state.run = { ...sampleRun(), status: "RUNNING", ended_at: null, steps: [], recommendation: null };
      const { workflow } = state.detail;
      workflow.status = "UNDER_TRIAGE";
      workflow.latest_run_id = 7;
      workflow.version += 1;
      return json(202, state.run);
    }

    if (url.pathname.startsWith("/api/v1/agent-runs/")) {
      return json(200, state.run);
    }

    if (url.pathname.startsWith("/api/v1/recommendations")) {
      if (state.role !== "team_leader") {
        return json(403, errorBody("FORBIDDEN", "You do not have permission to do this"));
      }
      if (url.pathname === "/api/v1/recommendations") {
        const items = state.waiting;
        return json(200, { items, total: items.length, page: 1, size: 25 });
      }
      const problem = state.agentProblems.shift();
      if (problem) {
        return json(problem.status, errorBody("PROBLEM", problem.message, problem.details));
      }
      const approved = url.pathname === "/api/v1/recommendations/3/approve";
      const decided: Recommendation = {
        ...sampleProposal(),
        status: approved ? "APPROVED" : "REJECTED",
        final_action: approved ? "SETTLEMENT_OFFER" : null,
        final_amount: approved ? "460.00" : null,
        decided_by: "teamlead1",
        decided_at: "2026-06-11T10:00:00Z",
      };
      state.run = { ...state.run, recommendation: decided };
      state.detail.workflow.status = approved ? "DISPOSITIONED" : "NEW";
      state.detail.workflow.version += 1;
      return json(200, decided);
    }

    if (url.pathname === "/api/v1/claims/CLM-S-0001/audit") {
      if (state.failHistoryWith !== null) {
        return json(state.failHistoryWith, errorBody("INTERNAL_ERROR", "Internal server error"));
      }
      const page = Number(url.searchParams.get("page") ?? "1");
      const items = state.history.slice((page - 1) * 25, page * 25);
      return json(200, { items, total: state.history.length, page, size: 25 });
    }

    if (url.pathname === "/api/v1/metrics/workload") {
      if (state.failWorkloadWith !== null) {
        return json(state.failWorkloadWith, errorBody("INTERNAL_ERROR", "Internal server error"));
      }
      return json(200, sampleWorkload());
    }

    if (url.pathname === "/api/v1/metrics/sla") {
      const asOf = url.searchParams.get("as_of");
      if (asOf !== null && asOf > "2030") {
        return json(422, errorBody("PROBLEM", "The reference time must not be in the future"));
      }
      return json(200, { ...sampleSla(), ...(asOf !== null && { as_of: asOf }) });
    }

    if (url.pathname === "/api/v1/metrics/queues") {
      if (state.failMetricsWith !== null) {
        return json(state.failMetricsWith, errorBody("INTERNAL_ERROR", "Internal server error"));
      }
      return json(200, state.metrics);
    }

    if (url.pathname === "/api/v1/data-quality/latest") {
      if (state.failQualityWith !== null) {
        return json(state.failQualityWith, errorBody("INTERNAL_ERROR", "Internal server error"));
      }
      return json(200, state.quality);
    }

    if (url.pathname === "/api/v1/pipeline/runs") {
      if (state.role !== "team_leader") {
        return json(403, errorBody("FORBIDDEN", "You do not have permission to do this"));
      }
      const page = Number(url.searchParams.get("page") ?? "1");
      const runs = sampleRuns();
      return json(200, {
        items: runs.slice((page - 1) * 25, page * 25),
        total: runs.length,
        page,
        size: 25,
      });
    }

    return json(404, errorBody("NOT_FOUND", "Not Found"));
  });

  vi.stubGlobal("fetch", fetchMock);
  return state;
}
