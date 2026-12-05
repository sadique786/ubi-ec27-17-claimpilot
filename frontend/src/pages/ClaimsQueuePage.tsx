import { useEffect, useState } from "react";
import { useSearchParams } from "react-router";
import { ApiError, fetchClaims, isUnauthenticated } from "../api/client";
import {
  CLAIM_STATUSES,
  LOSS_TYPES,
  type ClaimPage,
  type ClaimStatus,
  type LossType,
} from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { formatDateTime, humanize, roleLabel } from "../format";

export const PAGE_SIZE = 25;
const SESSION_ENDED = "Your session has ended. Please sign in again.";

// What the table area shows. A union with a "kind" field lets TypeScript check that
// each case is handled and that `data` is only read once it has arrived.
type View =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; data: ClaimPage };

// Values from the URL are untrusted text; these checks turn them into our union types.
function isClaimStatus(value: string | null): value is ClaimStatus {
  return CLAIM_STATUSES.includes(value as ClaimStatus);
}
function isLossType(value: string | null): value is LossType {
  return LOSS_TYPES.includes(value as LossType);
}

export function ClaimsQueuePage() {
  const { session, logout } = useAuth();
  const token = session?.token ?? "";

  // Filters and page live in the URL (?status=NEW&page=2), so the browser's Back and
  // Forward buttons move between filtered views without any extra state.
  const [searchParams, setSearchParams] = useSearchParams();
  const rawStatus = searchParams.get("status");
  const rawLossType = searchParams.get("loss_type");
  const status = isClaimStatus(rawStatus) ? rawStatus : null;
  const lossType = isLossType(rawLossType) ? rawLossType : null;
  const page = Math.max(1, Number.parseInt(searchParams.get("page") ?? "1", 10) || 1);

  // The result remembers which request it belongs to; while the current request is
  // still running, the stored result is for an older one and we show "loading".
  const requestKey = `${status}|${lossType}|${page}`;
  const [result, setResult] = useState<{ key: string; view: View } | null>(null);

  useEffect(() => {
    let cancelled = false; // ignore answers that arrive after the filters changed
    fetchClaims(token, { status, lossType, page, size: PAGE_SIZE })
      .then((data) => {
        if (!cancelled) setResult({ key: requestKey, view: { kind: "ready", data } });
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        if (isUnauthenticated(err)) {
          logout(SESSION_ENDED); // expired or revoked token: back to the login page
          return;
        }
        const message = err instanceof ApiError ? err.message : "Could not load claims.";
        setResult({ key: requestKey, view: { kind: "error", message } });
      });
    return () => {
      cancelled = true;
    };
  }, [token, status, lossType, page, requestKey, logout]);

  const view: View = result?.key === requestKey ? result.view : { kind: "loading" };

  function updateFilter(name: "status" | "loss_type", value: string) {
    const next = new URLSearchParams(searchParams);
    if (value === "") next.delete(name);
    else next.set(name, value);
    next.delete("page"); // a new filter starts again at page 1
    setSearchParams(next);
  }

  function goToPage(target: number) {
    const next = new URLSearchParams(searchParams);
    next.set("page", String(target));
    setSearchParams(next);
  }

  return (
    <main className="queue">
      <header className="topbar">
        <h1>Claims queue</h1>
        {session && (
          <div className="user">
            <span>
              {session.user.username} ({roleLabel(session.user.role)})
            </span>
            <button type="button" onClick={() => logout()}>
              Sign out
            </button>
          </div>
        )}
      </header>

      <section className="filters">
        <label>
          Status
          <select value={status ?? ""} onChange={(e) => updateFilter("status", e.target.value)}>
            <option value="">All</option>
            {CLAIM_STATUSES.map((s) => (
              <option key={s} value={s}>
                {humanize(s)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Loss type
          <select
            value={lossType ?? ""}
            onChange={(e) => updateFilter("loss_type", e.target.value)}
          >
            <option value="">All</option>
            {LOSS_TYPES.map((t) => (
              <option key={t} value={t}>
                {humanize(t)}
              </option>
            ))}
          </select>
        </label>
      </section>

      {view.kind === "loading" && <p>Loading claims…</p>}
      {view.kind === "error" && (
        <p role="alert" className="error">
          {view.message}
        </p>
      )}
      {view.kind === "ready" && <ClaimsTable data={view.data} onPage={goToPage} />}
    </main>
  );
}

function ClaimsTable({ data, onPage }: { data: ClaimPage; onPage: (page: number) => void }) {
  if (data.total === 0) {
    return <p>No claims match these filters.</p>;
  }
  const totalPages = Math.max(1, Math.ceil(data.total / data.size));

  return (
    <>
      <table>
        <thead>
          <tr>
            <th>Claim</th>
            <th>Policy</th>
            <th>Cover</th>
            <th>Loss date</th>
            <th>Reported</th>
            <th>Loss type</th>
            <th className="num">Estimated amount</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          {data.items.map((claim) => (
            <tr key={claim.claim_id}>
              <td>{claim.claim_id}</td>
              <td>{claim.policy_no ?? <em>Unknown policy</em>}</td>
              <td>{claim.cover_type ?? "–"}</td>
              <td>{claim.loss_date}</td>
              <td>{formatDateTime(claim.reported_at)}</td>
              <td>{humanize(claim.loss_type)}</td>
              {/* The decimal string from the API, unchanged: no float rounding. */}
              <td className="num">{claim.estimated_amount}</td>
              <td>{humanize(claim.status)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <nav className="pager" aria-label="Pagination">
        <button type="button" disabled={data.page <= 1} onClick={() => onPage(data.page - 1)}>
          Previous
        </button>
        <span>
          Page {data.page} of {totalPages} ({data.total} claims)
        </span>
        <button
          type="button"
          disabled={data.page >= totalPages}
          onClick={() => onPage(data.page + 1)}
        >
          Next
        </button>
      </nav>
    </>
  );
}
