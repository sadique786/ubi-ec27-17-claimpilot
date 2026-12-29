import type { ApiState } from "../api/useApi";

interface Props {
  state: ApiState<unknown>;
  what: string; // what is being loaded, e.g. "claims"
  onRetry: () => void;
}

// The loading and error display of every data view. Shows nothing once the data is there.
export function RequestState({ state, what, onRetry }: Props) {
  if (state.kind === "loading") {
    return (
      <p role="status" className="loading">
        Loading {what}…
      </p>
    );
  }
  if (state.kind === "error") {
    return (
      <div role="alert" className="error">
        <p>{state.error.message}</p>
        {/* The same id is in the backend's log line for this request. */}
        {state.error.requestId && <p className="small">Request ID: {state.error.requestId}</p>}
        <button type="button" className="secondary" onClick={onRetry}>
          Retry
        </button>
      </div>
    );
  }
  return null;
}
