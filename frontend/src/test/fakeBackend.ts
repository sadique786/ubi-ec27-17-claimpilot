// A fake backend for tests: replaces window.fetch and answers like the FastAPI app.
// It records every request so tests can check what the frontend sent.
import { vi } from "vitest";
import type { ClaimQueueItem, ClaimStatus, LossType } from "../api/types";

export const VALID_USER = { username: "handler1", password: "handler-password-123" };
export const TOKEN = "test-token";

export interface RecordedRequest {
  method: string;
  path: string; // path with query, without the /api/v1 prefix
  authorization: string | null;
  body: string | null;
}

const LOSS_TYPES: LossType[] = ["collision", "theft", "fire", "windscreen"];

// 26 claims like the M1 sample. Two have special values that the tests look for.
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
      // CLM-S-0001 is a value a JS number would print differently ("1000000.1").
      estimated_amount: i === 0 ? "1000000.10" : "4137.50",
      status: (i % 2 === 0 ? "NEW" : "UNDER_TRIAGE") as ClaimStatus,
      disposition: null,
      preliminary_route: "STANDARD",
      score: 30,
      indicator_codes: [],
      sla_due_at: "2026-06-09T09:30:00Z",
    };
  });
}

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", "X-Request-ID": "req-test" },
  });
}

function errorBody(code: string, message: string) {
  return { error: { code, message, details: [], request_id: "req-test" } };
}

export interface FakeBackend {
  requests: RecordedRequest[];
  // Set to make GET /claims answer with this status (401 = expired token, 500 = failure).
  failClaimsWith: number | null;
}

export function installFakeBackend(): FakeBackend {
  const state: FakeBackend = { requests: [], failClaimsWith: null };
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

    if (headers.get("Authorization") !== `Bearer ${TOKEN}`) {
      return json(401, errorBody("UNAUTHENTICATED", "Not authenticated"));
    }

    if (url.pathname === "/api/v1/auth/me") {
      return json(200, { id: 1, username: VALID_USER.username, role: "handler" });
    }

    if (url.pathname === "/api/v1/claims") {
      if (state.failClaimsWith === 401) {
        return json(401, errorBody("UNAUTHENTICATED", "Token expired"));
      }
      if (state.failClaimsWith !== null) {
        return json(state.failClaimsWith, errorBody("INTERNAL_ERROR", "Internal server error"));
      }
      const status = url.searchParams.get("status");
      const lossType = url.searchParams.get("loss_type");
      const page = Number(url.searchParams.get("page") ?? "1");
      const size = Number(url.searchParams.get("size") ?? "25");
      const matching = claims.filter(
        (c) => (!status || c.status === status) && (!lossType || c.loss_type === lossType),
      );
      const items = matching.slice((page - 1) * size, page * size);
      return json(200, { items, total: matching.length, page, size });
    }

    return json(404, errorBody("NOT_FOUND", "Not Found"));
  });

  vi.stubGlobal("fetch", fetchMock);
  return state;
}
