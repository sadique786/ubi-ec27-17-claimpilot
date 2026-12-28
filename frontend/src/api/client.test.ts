import { describe, expect, it, vi } from "vitest";
import {
  API_BASE,
  ApiError,
  apiFetch,
  claimsPath,
  createClaim,
  isUnauthenticated,
  readAsOf,
  readPage,
  requestToken,
  type ClaimFilters,
} from "./client";
import { sampleNewClaim } from "../test/fakeBackend";

function stubFetch(response: Response | Error) {
  const mock = vi.fn<typeof fetch>(async () => {
    if (response instanceof Error) throw response;
    return response;
  });
  vi.stubGlobal("fetch", mock);
  return mock;
}

describe("apiFetch", () => {
  it("turns the backend error shape into an ApiError", async () => {
    stubFetch(
      new Response(
        JSON.stringify({
          error: { code: "FORBIDDEN", message: "Not allowed", details: [], request_id: "abc" },
        }),
        { status: 403, headers: { "X-Request-ID": "abc" } },
      ),
    );
    const error = await apiFetch("/claims").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 403, code: "FORBIDDEN", message: "Not allowed" });
    expect((error as ApiError).requestId).toBe("abc");
  });

  it("uses a generic message when the error body is not JSON", async () => {
    stubFetch(new Response("<html>Bad gateway</html>", { status: 502 }));
    await expect(apiFetch("/claims")).rejects.toMatchObject({
      status: 502,
      code: "UNKNOWN_ERROR",
      message: "Request failed. Please try again.",
    });
  });

  it("reports an unreachable server as status 0", async () => {
    stubFetch(new TypeError("Failed to fetch"));
    await expect(apiFetch("/claims")).rejects.toMatchObject({
      status: 0,
      code: "NETWORK_ERROR",
    });
  });

  it("sends the bearer token and recognises 401", async () => {
    const body = { error: { code: "UNAUTHENTICATED", message: "x", details: [], request_id: "r" } };
    const mock = stubFetch(new Response(JSON.stringify(body), { status: 401 }));
    const error = await apiFetch("/auth/me", { token: "abc" }).catch((e: unknown) => e);
    expect(isUnauthenticated(error)).toBe(true);
    const init = mock.mock.calls[0][1];
    expect(new Headers(init?.headers).get("Authorization")).toBe("Bearer abc");
  });
});

describe("endpoint functions", () => {
  it("requests a token with form fields, not JSON", async () => {
    const mock = stubFetch(
      new Response(JSON.stringify({ access_token: "t", token_type: "bearer", expires_in: 1800 })),
    );
    await requestToken("handler1", "secret value");
    const [url, init] = mock.mock.calls[0];
    expect(url).toBe("/api/v1/auth/token");
    expect(init?.method).toBe("POST");
    expect(init?.body).toBeInstanceOf(URLSearchParams);
    expect(String(init?.body)).toBe("username=handler1&password=secret+value");
  });
});

describe("createClaim", () => {
  it("sends JSON and keeps the server's details about each field", async () => {
    const details = [{ field: "body.loss_date", problem: "The loss date is in the future (UTC)" }];
    const body = {
      error: { code: "VALIDATION_ERROR", message: "Not valid", details, request_id: "r" },
    };
    const mock = stubFetch(new Response(JSON.stringify(body), { status: 422 }));
    const error = await createClaim("abc", sampleNewClaim).catch((e: unknown) => e);
    expect(error).toMatchObject({ status: 422, details });
    const [url, init] = mock.mock.calls[0];
    expect(url).toBe("/api/v1/claims/fnol");
    expect(init?.method).toBe("POST");
    expect(new Headers(init?.headers).get("Content-Type")).toBe("application/json");
    expect(JSON.parse(String(init?.body))).toEqual(sampleNewClaim);
  });
});

describe("claimsPath", () => {
  const noFilters: ClaimFilters = {
    queue: null,
    route: null,
    status: null,
    lossType: null,
    coverType: null,
    sla: null,
    asOf: null,
    search: "",
    sort: "newest",
    page: 1,
  };

  it("leaves out filters that are not used", () => {
    expect(claimsPath(noFilters)).toBe("/claims?page=1&size=25");
    expect(claimsPath({ ...noFilters, status: "NEW", page: 2 })).toBe(
      "/claims?page=2&size=25&status=NEW",
    );
  });

  it("uses the API's parameter names and escapes the search text", () => {
    const path = claimsPath({
      queue: "SIU_REFERRAL",
      route: "COMPLEX",
      status: "DISPOSITIONED",
      lossType: "theft",
      coverType: "TPFT",
      sla: "OVERDUE",
      asOf: "2026-06-10T08:00:00Z",
      search: "AB12 & page=9",
      sort: "highest_score",
      page: 3,
    });
    expect(path).toBe(
      "/claims?page=3&size=25&queue=SIU_REFERRAL&route=COMPLEX&status=DISPOSITIONED" +
        "&loss_type=theft&cover_type=TPFT&sla=OVERDUE&as_of=2026-06-10T08%3A00%3A00Z" +
        "&q=AB12+%26+page%3D9&sort=highest_score",
    );
  });
});

describe("readAsOf", () => {
  it.each([
    [null, null],
    ["2026-06-10T08:00:00Z", "2026-06-10T08:00:00Z"],
    ["2026-06-10T08:00:00.123456Z", "2026-06-10T08:00:00.123456Z"],
    ["2026-06-10T08:00:00", null], // no time zone
    ["2026-13-10T08:00:00Z", null],
    ["yesterday", null],
  ])("reads %s as %s", (text, expected) => {
    expect(readAsOf(text)).toBe(expected);
  });
});

describe("readPage", () => {
  it.each([
    [null, 1],
    ["3", 3],
    ["0", 1],
    ["-4", 1],
    ["abc", 1],
    ["999999999", 100_000],
  ])("turns %s into %i", (text, page) => {
    expect(readPage(text)).toBe(page);
  });
});

describe("API base URL", () => {
  it("defaults to the same origin when VITE_API_BASE_URL is not set", () => {
    expect(API_BASE).toBe("/api/v1");
  });
});
