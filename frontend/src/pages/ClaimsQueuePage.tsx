import { useState, type FormEvent } from "react";
import { useSearchParams } from "react-router";
import { claimsPath, type ClaimFilters } from "../api/client";
import {
  CLAIM_STATUSES,
  COVER_TYPES,
  DISPOSITIONS,
  LOSS_TYPES,
  ROUTES,
  SORT_ORDERS,
  type ClaimPage,
  type ClaimQueueItem,
  type Disposition,
  type SortOrder,
  type Workload,
} from "../api/types";
import { useApi } from "../api/useApi";
import { RequestState } from "../components/RequestState";
import { formatCount, formatDate, formatMoney, humanize } from "../format";

const MAX_SEARCH_LENGTH = 50; // the API's limits
const MAX_PAGE = 100_000;

const COVER_LABELS = { TPO: "Third party", TPFT: "Third party, fire, theft", COMP: "Comprehensive" };
const SORT_LABELS: Record<SortOrder, string> = {
  newest: "Newest first",
  due_soonest: "Decision due first",
  highest_score: "Highest score first",
};

// "FAST_TRACK" -> "Fast track", but SIU is an abbreviation.
function queueLabel(queue: Disposition): string {
  return queue === "SIU_REFERRAL" ? "SIU referral" : humanize(queue);
}

// Values from the URL are untrusted text: keep one only if it is in the allowed list.
function oneOf<T extends string>(allowed: T[], value: string | null): T | null {
  return allowed.find((candidate) => candidate === value) ?? null;
}

function readFilters(params: URLSearchParams): ClaimFilters {
  const page = Number.parseInt(params.get("page") ?? "1", 10) || 1;
  return {
    queue: oneOf(DISPOSITIONS, params.get("queue")),
    route: oneOf(ROUTES, params.get("route")),
    status: oneOf(CLAIM_STATUSES, params.get("status")),
    lossType: oneOf(LOSS_TYPES, params.get("loss_type")),
    coverType: oneOf(COVER_TYPES, params.get("cover_type")),
    search: (params.get("q") ?? "").trim().slice(0, MAX_SEARCH_LENGTH),
    sort: oneOf(SORT_ORDERS, params.get("sort")) ?? "newest",
    page: Math.min(MAX_PAGE, Math.max(1, page)),
  };
}

export function ClaimsQueuePage() {
  // The URL (?status=NEW&page=2) is the only place that stores the filters, so Back,
  // Forward and bookmarks restore the same view without any extra state.
  const [searchParams, setSearchParams] = useSearchParams();
  const filters = readFilters(searchParams);
  const { state, retry } = useApi<ClaimPage>(claimsPath(filters));

  // An empty value removes the parameter. Any change starts again at page 1.
  function setFilter(name: string, value: string) {
    const next = new URLSearchParams(searchParams);
    if (value === "") next.delete(name);
    else next.set(name, value);
    next.delete("page");
    setSearchParams(next);
  }

  function goToPage(page: number) {
    const next = new URLSearchParams(searchParams);
    next.set("page", String(page));
    setSearchParams(next);
  }

  return (
    <>
      <title>Claims queue | ClaimPilot</title>
      <h1>Claims queue</h1>
      <QueueTabs selected={filters.queue} onSelect={(queue) => setFilter("queue", queue)} />
      <FilterBar filters={filters} onChange={setFilter} onClear={() => setSearchParams({})} />
      <RequestState state={state} what="claims" onRetry={retry} />
      {state.kind === "ready" && <ClaimsTable data={state.data} onPage={goToPage} />}
    </>
  );
}

// Where the claims are now, with live counts. The counts cover whole queues and ignore the
// other filters. If they cannot be loaded, the buttons still work without them.
function QueueTabs({
  selected,
  onSelect,
}: {
  selected: Disposition | null;
  onSelect: (queue: Disposition | "") => void;
}) {
  const { state, retry } = useApi<Workload>("/metrics/workload");

  function countText(queue: Disposition | null): string {
    if (state.kind !== "ready") return "";
    const items = state.data.items.filter((item) => queue === null || item.queue === queue);
    return ` ${formatCount(items.reduce((sum, item) => sum + item.claim_count, 0))}`;
  }

  return (
    <>
      <div role="group" aria-label="Queue" className="tabs">
        <button type="button" aria-pressed={selected === null} onClick={() => onSelect("")}>
          All{countText(null)}
        </button>
        {DISPOSITIONS.map((queue) => (
          <button
            key={queue}
            type="button"
            aria-pressed={selected === queue}
            onClick={() => onSelect(queue)}
          >
            {queueLabel(queue)}
            {countText(queue)}
          </button>
        ))}
      </div>
      {state.kind === "error" && (
        <p className="small">
          The counts could not be loaded.{" "}
          <button type="button" className="link" onClick={retry}>
            Load counts again
          </button>
        </p>
      )}
    </>
  );
}

function FilterBar({
  filters,
  onChange,
  onClear,
}: {
  filters: ClaimFilters;
  onChange: (name: string, value: string) => void;
  onClear: () => void;
}) {
  const [open, setOpen] = useState(false); // matters only on narrow screens
  const dropDownsInUse = [
    filters.route,
    filters.status,
    filters.lossType,
    filters.coverType,
  ].filter((value) => value !== null).length;
  const anyInUse = dropDownsInUse > 0 || filters.queue !== null || filters.search !== "";

  // The search runs on Enter or the button, so one search is one request.
  function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = new FormData(event.currentTarget).get("q");
    onChange("q", String(text ?? "").trim());
  }

  return (
    <section className="filters" aria-label="Filters">
      <form role="search" onSubmit={handleSearch}>
        <label>
          Search
          {/* key: a new search text in the URL (Back button) gives a fresh input. */}
          <input
            key={filters.search}
            type="search"
            name="q"
            defaultValue={filters.search}
            maxLength={MAX_SEARCH_LENGTH}
            placeholder="Claim, policy or registration"
          />
        </label>
        <button type="submit">Search</button>
      </form>
      <button
        type="button"
        className="secondary narrow-only"
        aria-expanded={open}
        aria-controls="more-filters"
        onClick={() => setOpen(!open)}
      >
        Filters and sort{dropDownsInUse > 0 && ` (${dropDownsInUse})`}
      </button>
      <div id="more-filters" className={open ? "more-filters open" : "more-filters"}>
        <Choice
          label="Suggested route"
          value={filters.route}
          options={ROUTES.map((r) => [r, humanize(r)])}
          onChange={(value) => onChange("route", value)}
        />
        <Choice
          label="Status"
          value={filters.status}
          options={CLAIM_STATUSES.map((s) => [s, humanize(s)])}
          onChange={(value) => onChange("status", value)}
        />
        <Choice
          label="Loss type"
          value={filters.lossType}
          options={LOSS_TYPES.map((t) => [t, humanize(t)])}
          onChange={(value) => onChange("loss_type", value)}
        />
        <Choice
          label="Cover type"
          value={filters.coverType}
          options={COVER_TYPES.map((c) => [c, COVER_LABELS[c]])}
          onChange={(value) => onChange("cover_type", value)}
        />
        <label>
          Sort by
          <select value={filters.sort} onChange={(e) => onChange("sort", e.target.value)}>
            {SORT_ORDERS.map((sort) => (
              <option key={sort} value={sort}>
                {SORT_LABELS[sort]}
              </option>
            ))}
          </select>
        </label>
      </div>
      {anyInUse && (
        <button type="button" className="link" onClick={onClear}>
          Clear all filters
        </button>
      )}
    </section>
  );
}

// One filter drop-down. "All" removes the filter. An option is [value, text to show].
function Choice({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string | null;
  options: [string, string][];
  onChange: (value: string) => void;
}) {
  return (
    <label>
      {label}
      <select value={value ?? ""} onChange={(e) => onChange(e.target.value)}>
        <option value="">All</option>
        {options.map(([optionValue, text]) => (
          <option key={optionValue} value={optionValue}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
}

function ClaimsTable({ data, onPage }: { data: ClaimPage; onPage: (page: number) => void }) {
  if (data.total === 0) {
    return <p>No claims match these filters.</p>;
  }
  const totalPages = Math.ceil(data.total / data.size);
  if (data.page > totalPages) {
    return (
      <p>
        There is no page {formatCount(data.page)}.{" "}
        <button type="button" className="link" onClick={() => onPage(totalPages)}>
          Go to the last page ({formatCount(totalPages)})
        </button>
      </p>
    );
  }

  return (
    <>
      {/* Below 720 px the CSS turns each row into a card, with data-label as the heading
          of each value; "wide-only" cells are left out there. */}
      <table className="claims">
        <thead>
          <tr>
            <th>Claim</th>
            <th>Policy</th>
            <th>Cover</th>
            <th>Loss type</th>
            <th>Loss date</th>
            <th>Reported</th>
            <th className="num">Estimate</th>
            <th>Suggested route</th>
            <th>Status</th>
            <th>Signals</th>
            <th>Decision due</th>
          </tr>
        </thead>
        <tbody>
          {data.items.map((claim) => (
            <ClaimRow key={claim.claim_id} claim={claim} />
          ))}
        </tbody>
      </table>
      <p className="small">
        Dates are in UTC. Signals are facts that deserve a closer look, not proof of fraud.
      </p>
      <nav className="pager" aria-label="Pagination">
        <button type="button" disabled={data.page <= 1} onClick={() => onPage(data.page - 1)}>
          Previous
        </button>
        <span>
          Page {formatCount(data.page)} of {formatCount(totalPages)} ({formatCount(data.total)}{" "}
          {data.total === 1 ? "claim" : "claims"})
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

function ClaimRow({ claim }: { claim: ClaimQueueItem }) {
  return (
    <tr>
      <td className="claim-id">{claim.claim_id}</td>
      <td data-label="Policy">{claim.policy_no ?? <em>Unknown policy</em>}</td>
      <td className="wide-only">{claim.cover_type ?? "–"}</td>
      <td data-label="Loss type">{humanize(claim.loss_type)}</td>
      <td className="wide-only">{formatDate(claim.loss_date)}</td>
      <td className="wide-only">{formatDate(claim.reported_at)}</td>
      <td data-label="Estimate" className="num">
        {formatMoney(claim.estimated_amount)}
      </td>
      <td data-label="Suggested route">{humanize(claim.preliminary_route)}</td>
      <td data-label="Status">
        {humanize(claim.status)}
        {claim.disposition && ` (${queueLabel(claim.disposition)})`}
      </td>
      <td data-label="Signals">{claim.indicator_codes.map(humanize).join(", ") || "None"}</td>
      <td data-label="Decision due">{formatDate(claim.sla_due_at)}</td>
    </tr>
  );
}
