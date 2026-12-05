import { describe, expect, it, vi } from "vitest";
import {
  API_BASE,
  ApiError,
  apiFetch,
  fetchClaims,
  isUnauthenticated,
  requestToken,
} from "./client";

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

  it("builds the claims query and leaves out empty filters", async () => {
    const empty = { items: [], total: 0, page: 1, size: 25 };
    const mock = stubFetch(new Response(JSON.stringify(empty)));
    await fetchClaims("t", { status: "NEW", lossType: null, page: 2, size: 25 });
    expect(mock.mock.calls[0][0]).toBe("/api/v1/claims?page=2&size=25&status=NEW");
  });
});

describe("API base URL", () => {
  it("defaults to the same origin when VITE_API_BASE_URL is not set", () => {
    expect(API_BASE).toBe("/api/v1");
  });
});
