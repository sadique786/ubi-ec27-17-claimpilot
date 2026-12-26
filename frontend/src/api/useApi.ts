import { useEffect, useState } from "react";
import { useAuth } from "../auth/AuthContext";
import { ApiError, apiFetch, isUnauthenticated } from "./client";

export const SESSION_ENDED = "Your session has ended. Please sign in again.";

// What a data view can show. The "kind" field lets TypeScript check that `data` is only
// read once it has arrived.
export type ApiState<T> =
  | { kind: "loading" }
  | { kind: "error"; error: ApiError }
  | { kind: "ready"; data: T };

// Loads one GET path and loads again when the path changes or retry() is called.
//   const { state, retry } = useApi<ClaimPage>("/claims?page=2");
export function useApi<T>(path: string): { state: ApiState<T>; retry: () => void } {
  const { session, logout } = useAuth();
  const token = session?.token ?? "";
  const [attempt, setAttempt] = useState(0);

  // The result remembers which request it belongs to. While the current request is still
  // running, the stored result is for an older one and we report "loading".
  const requestKey = `${attempt} ${path}`;
  const [result, setResult] = useState<{ key: string; state: ApiState<T> } | null>(null);

  useEffect(() => {
    let outdated = false; // set when the path changes or the page closes
    apiFetch<T>(path, { token })
      .then((data) => {
        if (!outdated) setResult({ key: requestKey, state: { kind: "ready", data } });
      })
      .catch((err: unknown) => {
        if (outdated) return;
        if (isUnauthenticated(err)) {
          logout(SESSION_ENDED); // expired or revoked token: back to the login page
          return;
        }
        const error =
          err instanceof ApiError
            ? err
            : new ApiError(0, "UNKNOWN_ERROR", "The server's answer could not be read.", null);
        setResult({ key: requestKey, state: { kind: "error", error } });
      });
    return () => {
      outdated = true;
    };
  }, [path, token, requestKey, logout]);

  return {
    state: result?.key === requestKey ? result.state : { kind: "loading" },
    retry: () => setAttempt((n) => n + 1),
  };
}
