// The one place that talks HTTP to the backend.
import type {
  AgentRun,
  Approval,
  ChatAnswer,
  ChatQuestion,
  ClaimDetail,
  ClaimLookup,
  ClaimPhotos,
  ClaimStatus,
  CoverType,
  CustomerClaim,
  Disposition,
  ErrorBody,
  ErrorDetail,
  LossType,
  Me,
  NewClaim,
  NewPhoto,
  Recommendation,
  Route,
  SlaState,
  SortOrder,
  Token,
} from "./types";

// VITE_API_BASE_URL is the backend's origin (e.g. http://localhost:8000). Left empty, the
// app calls its own origin and the Vite dev server (or nginx in Docker) forwards /api to
// the backend. Vite copies the value into the built files, so it must never be a secret.
export const API_BASE = `${import.meta.env.VITE_API_BASE_URL ?? ""}/api/v1`;

// Thrown for every failed request, so pages only handle one error type.
export class ApiError extends Error {
  status: number; // HTTP status, or 0 when the server could not be reached
  code: string;
  requestId: string | null;
  details: ErrorDetail[]; // which field has which problem, if the server said so

  constructor(
    status: number,
    code: string,
    message: string,
    requestId: string | null,
    details: ErrorDetail[] = [],
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
    this.details = details;
  }
}

export function isUnauthenticated(error: unknown): boolean {
  return error instanceof ApiError && error.status === 401;
}

interface RequestOptions {
  token?: string;
  method?: "GET" | "POST";
  body?: URLSearchParams | string; // form fields, or JSON text
}

export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (options.token) {
    headers.Authorization = `Bearer ${options.token}`;
  }
  if (typeof options.body === "string") {
    headers["Content-Type"] = "application/json"; // for form fields, fetch sets it itself
  }

  let response: Response;
  try {
    response = await fetch(API_BASE + path, {
      method: options.method ?? "GET",
      headers,
      body: options.body,
    });
  } catch {
    throw new ApiError(0, "NETWORK_ERROR", "Cannot reach the server. Please try again.", null);
  }

  if (!response.ok) {
    throw await toApiError(response);
  }
  return (await response.json()) as T;
}

async function toApiError(response: Response): Promise<ApiError> {
  const requestId = response.headers.get("X-Request-ID");
  try {
    const { error } = (await response.json()) as ErrorBody;
    return new ApiError(response.status, error.code, error.message, requestId, error.details);
  } catch {
    // Not our JSON error shape (for example a proxy error page): show a generic message.
    return new ApiError(response.status, "UNKNOWN_ERROR", "Request failed. Please try again.", requestId);
  }
}

// ---- Endpoints ----

export function requestToken(username: string, password: string): Promise<Token> {
  // OAuth2 password flow: the token endpoint takes form fields, not JSON.
  const body = new URLSearchParams({ username, password });
  return apiFetch<Token>("/auth/token", { method: "POST", body });
}

export function fetchMe(token: string): Promise<Me> {
  return apiFetch<Me>("/auth/me", { token });
}

// For customers: no token, because nobody is signed in.
export function fetchClaimStatus(lookup: ClaimLookup): Promise<CustomerClaim> {
  return apiFetch<CustomerClaim>("/customer/claim-status", {
    method: "POST",
    body: JSON.stringify(lookup),
  });
}

export function createClaim(token: string, claim: NewClaim): Promise<ClaimDetail> {
  return apiFetch<ClaimDetail>("/claims/fnol", {
    token,
    method: "POST",
    body: JSON.stringify(claim),
  });
}

// Takes seconds, or minutes without a graphics chip. The server gives up after 180 seconds
// and answers 503.
export function askQuestion(token: string, question: ChatQuestion): Promise<ChatAnswer> {
  return apiFetch<ChatAnswer>("/chat", {
    token,
    method: "POST",
    body: JSON.stringify(question),
  });
}

// Answers at once; the agent then works in the background.
export function addPhoto(token: string, claimId: string, photo: NewPhoto): Promise<ClaimPhotos> {
  return apiFetch<ClaimPhotos>(`/claims/${encodeURIComponent(claimId)}/photos`, {
    token,
    method: "POST",
    body: JSON.stringify(photo),
  });
}

export function startTriage(token: string, claimId: string): Promise<AgentRun> {
  return apiFetch<AgentRun>(`/claims/${encodeURIComponent(claimId)}/triage`, {
    token,
    method: "POST",
  });
}

export function approve(token: string, id: number, approval: Approval): Promise<Recommendation> {
  return apiFetch<Recommendation>(`/recommendations/${id}/approve`, {
    token,
    method: "POST",
    body: JSON.stringify(approval),
  });
}

export function reject(token: string, id: number, reason: string): Promise<Recommendation> {
  return apiFetch<Recommendation>(`/recommendations/${id}/reject`, {
    token,
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}

export const PAGE_SIZE = 25;
const MAX_PAGE = 100_000; // the API refuses higher page numbers

// Turns the page number in a URL, which can be any text, into one the API accepts.
export function readPage(text: string | null): number {
  const page = Number.parseInt(text ?? "1", 10) || 1;
  return Math.min(MAX_PAGE, Math.max(1, page));
}

// Reads a reference time from a URL: a UTC time such as 2026-12-01T12:00:00Z, or null.
export function readAsOf(text: string | null): string | null {
  const valid = text !== null && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z$/.test(text);
  return valid && !Number.isNaN(Date.parse(text)) ? text : null;
}

// What the queue can be narrowed by. null (or "" for the search text) means "not used".
export interface ClaimFilters {
  queue: Disposition | null;
  route: Route | null;
  status: ClaimStatus | null;
  lossType: LossType | null;
  coverType: CoverType | null;
  sla: SlaState | null;
  asOf: string | null; // the claims as they were at this time
  search: string;
  sort: SortOrder;
  page: number;
}

// The path of GET /claims for these filters. Loading it is the job of useApi.
export function claimsPath(filters: ClaimFilters): string {
  const query = new URLSearchParams({ page: String(filters.page), size: String(PAGE_SIZE) });
  if (filters.queue) query.set("queue", filters.queue);
  if (filters.route) query.set("route", filters.route);
  if (filters.status) query.set("status", filters.status);
  if (filters.lossType) query.set("loss_type", filters.lossType);
  if (filters.coverType) query.set("cover_type", filters.coverType);
  if (filters.sla) query.set("sla", filters.sla);
  if (filters.asOf) query.set("as_of", filters.asOf);
  if (filters.search) query.set("q", filters.search);
  if (filters.sort !== "newest") query.set("sort", filters.sort); // the API's default
  return `/claims?${query.toString()}`;
}
