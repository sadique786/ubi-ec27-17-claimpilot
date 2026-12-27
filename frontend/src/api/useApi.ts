import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../auth/AuthContext";
import { ApiError, apiFetch, isUnauthenticated } from "./client";

export const SESSION_ENDED = "Your session has ended. Please sign in again.";

// What a data view can show. The "kind" field lets TypeScript check that `data` is only
// read once it has arrived.
export type ApiState<T> =
  | { kind: "loading" }
  | { kind: "error"; error: ApiError }
  | { kind: "ready"; data: T };

const POLL_MS = 2000;

interface Api<T> {
  state: ApiState<T>;
  retry: () => void; // load again, showing "loading"
  refresh: () => void; // load again, showing the old data until the new data is there
}

// Loads one GET path and loads again when the path changes or retry() is called.
//   const { state, retry } = useApi<ClaimPage>("/claims?page=2");
// `unfinished` is for data that still grows: while it returns true, the hook asks again
// every two seconds. It must be a function that stays the same, so define it outside the
// component.
export function useApi<T>(path: string, unfinished?: (data: T) => boolean): Api<T> {
  const { session, logout } = useAuth();
  const token = session?.token ?? "";
  const [attempt, setAttempt] = useState(0);
  const [refreshes, setRefreshes] = useState(0);

  // The result remembers which request it belongs to. While the current request is still
  // running, the stored result is for an older one and we report "loading".
  const requestKey = `${attempt} ${path}`;
  const [result, setResult] = useState<{ key: string; state: ApiState<T> } | null>(null);

  useEffect(() => {
    let outdated = false; // set when the path changes or the page closes
    let timer: ReturnType<typeof setTimeout> | undefined;

    function load() {
      apiFetch<T>(path, { token })
        .then((data) => {
          if (outdated) return;
          setResult({ key: requestKey, state: { kind: "ready", data } });
          if (unfinished?.(data)) timer = setTimeout(load, POLL_MS);
        })
        .catch((err: unknown) => {
          if (outdated) return;
          if (isUnauthenticated(err)) {
            logout(SESSION_ENDED); // expired or revoked token: back to the login page
            return;
          }
          setResult({ key: requestKey, state: { kind: "error", error: toApiError(err) } });
        });
    }

    load();
    return () => {
      outdated = true;
      clearTimeout(timer);
    };
  }, [path, token, requestKey, refreshes, logout, unfinished]);

  return {
    state: result?.key === requestKey ? result.state : { kind: "loading" },
    retry: useCallback(() => setAttempt((n) => n + 1), []),
    refresh: useCallback(() => setRefreshes((n) => n + 1), []),
  };
}

// For a button that sends something: busy while it runs, then done or an error to show.
//   const { busy, error, submit } = useSubmit();
//   await submit((token) => startTriage(token, claimId))   -> null when it worked
export function useSubmit() {
  const { session, logout } = useAuth();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  async function submit(send: (token: string) => Promise<unknown>): Promise<ApiError | null> {
    setBusy(true);
    setError(null);
    try {
      await send(session?.token ?? "");
      return null;
    } catch (err) {
      const problem = toApiError(err);
      if (isUnauthenticated(problem)) logout(SESSION_ENDED);
      else setError(problem);
      return problem;
    } finally {
      setBusy(false);
    }
  }

  return { busy, error, submit };
}

function toApiError(err: unknown): ApiError {
  return err instanceof ApiError
    ? err
    : new ApiError(0, "UNKNOWN_ERROR", "The server's answer could not be read.", null);
}
