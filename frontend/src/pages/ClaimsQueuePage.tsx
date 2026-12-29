import { useState, type FormEvent } from "react";
import { Link, useLocation, useSearchParams } from "react-router";
import { claimsPath, readAsOf, readPage, type ClaimFilters } from "../api/client";
import {
  CLAIM_STATUSES,
  COVER_TYPES,
  DISPOSITIONS,
  LOSS_TYPES,
  ROUTES,
  SLA_STATES,
  SORT_ORDERS,
  type ClaimPage,
  type ClaimQueueItem,
  type Disposition,
  type SortOrder,
  type Workload,
} from "../api/types";
import { useApi } from "../api/useApi";
import { Icon } from "../components/Icon";
import { Pager } from "../components/Pager";
import { RequestState } from "../components/RequestState";
import { RouteLabel } from "../components/RouteLabel";
import { StatusBadge } from "../components/StatusBadge";
import {
  COVER_LABELS,
  formatCount,
  formatDate,
  formatDateTime,
  formatMoney,
  humanize,
  SLA_LABELS,
} from "../format";

const MAX_SEARCH_LENGTH = 50; // the API's limit

const SORT_LABELS: Record<SortOrder, string> = {
  newest: "Newest first",
  due_soonest: "Decision due first",
  highest_score: "Highest score first",
};

// Values from the URL are untrusted text: keep one only if it is in the allowed list.
function oneOf<T extends string>(allowed: T[], value: string | null): T | null {
  return allowed.find((candidate) => candidate === value) ?? null;
}

function readFilters(params: URLSearchParams): ClaimFilters {
  return {
    queue: oneOf(DISPOSITIONS, params.get("queue")),
    route: oneOf(ROUTES, params.get("route")),
    status: oneOf(CLAIM_STATUSES, params.get("status")),
    lossType: oneOf(LOSS_TYPES, params.get("loss_type")),
    coverType: oneOf(COVER_TYPES, params.get("cover_type")),
    sla: oneOf(SLA_STATES, params.get("sla")),
    asOf: readAsOf(params.get("as_of")),
    search: (params.get("q") ?? "").trim().slice(0, MAX_SEARCH_LENGTH),
    sort: oneOf(SORT_ORDERS, params.get("sort")) ?? "newest",
    page: readPage(params.get("page")),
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
      <div className="queue">
        <FilterBar filters={filters} onChange={setFilter} onClear={() => setSearchParams({})} />
        {filters.asOf !== null && (
          <p>
            Claims reported until <strong>{formatDateTime(filters.asOf)}</strong>. The time targets
            are those of that moment; all other columns show the present.{" "}
            <button type="button" className="link" onClick={() => setFilter("as_of", "")}>
              Use the present time
            </button>
          </p>
        )}
        <RequestState state={state} what="claims" onRetry={retry} />
        {state.kind === "ready" && (
          <ClaimsTable
            data={state.data}
            sort={filters.sort}
            onPage={goToPage}
            onClear={searchParams.size > 0 ? () => setSearchParams({}) : null}
          />
        )}
      </div>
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

  function count(queue: Disposition | null) {
    if (state.kind !== "ready") return null;
    const items = state.data.items.filter((item) => queue === null || item.queue === queue);
    const sum = items.reduce((total, item) => total + item.claim_count, 0);
    return <span className="count">{formatCount(sum)}</span>;
  }

  return (
    <>
      <div role="group" aria-label="Queue" className="tabs">
        <button type="button" aria-pressed={selected === null} onClick={() => onSelect("")}>
          All {count(null)}
        </button>
        {DISPOSITIONS.map((queue) => (
          <button
            key={queue}
            type="button"
            aria-pressed={selected === queue}
            onClick={() => onSelect(queue)}
          >
            {humanize(queue)} {count(queue)}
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
    filters.sla,
  ].filter((value) => value !== null).length;
  const anyInUse =
    dropDownsInUse > 0 ||
    filters.queue !== null ||
    filters.asOf !== null ||
    filters.search !== "";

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
        <button type="submit">
          <Icon name="search" />
          <span className="visually-hidden">Search</span>
        </button>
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
        <Choice
          label="Time target"
          value={filters.sla}
          options={SLA_STATES.map((s) => [s, SLA_LABELS[s]])}
          onChange={(value) => onChange("sla", value)}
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
      <select
        className={value === null ? undefined : "in-use"}
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value)}
      >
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

function ClaimsTable({
  data,
  sort,
  onPage,
  onClear,
}: {
  data: ClaimPage;
  sort: SortOrder;
  onPage: (page: number) => void;
  onClear: (() => void) | null; // null: there is nothing to clear
}) {
  if (data.total === 0) {
    return (
      <div className="empty">
        <p>No claims match these filters.</p>
        {onClear && (
          <button type="button" className="secondary" onClick={onClear}>
            Show all claims
          </button>
        )}
      </div>
    );
  }
  const pager = <Pager data={data} what="claim" onPage={onPage} />;
  if (data.items.length === 0) {
    return pager; // the page number is too high; the pager offers the last page
  }

  return (
    <>
      {/* The second line of a cell belongs to the first: the policy to the claim, the date to
          the loss, the score to the route. Below 1120 px the CSS leaves out the "desktop-only"
          columns; below 720 px it turns each row into a card. */}
      <table className="claims">
        <thead>
          <tr>
            <th>Claim</th>
            <th>Loss</th>
            <th className="desktop-only">Cover</th>
            <SortedHeading active={sort === "newest"} direction="descending" desktopOnly>
              Reported
            </SortedHeading>
            <th className="num">Estimate</th>
            <SortedHeading active={sort === "highest_score"} direction="descending">
              Suggested route
            </SortedHeading>
            <th>Status</th>
            <th>Signals</th>
            <SortedHeading active={sort === "due_soonest"} direction="ascending">
              Decision due
            </SortedHeading>
          </tr>
        </thead>
        <tbody>
          {data.items.map((claim) => (
            <ClaimRow key={claim.claim_id} claim={claim} />
          ))}
        </tbody>
      </table>
      <div className="table-foot">
        <p className="small">
          Dates are in UTC. Signals are facts that deserve a closer look, not proof of fraud.
        </p>
        {pager}
      </div>
    </>
  );
}

// Marks the column that the claims are sorted by. It is not a button: the API offers three
// orders, and "Sort by" lists them.
function SortedHeading({
  active,
  direction,
  desktopOnly = false,
  children,
}: {
  active: boolean;
  direction: "ascending" | "descending";
  desktopOnly?: boolean;
  children: string;
}) {
  return (
    <th
      className={desktopOnly ? "desktop-only" : undefined}
      aria-sort={active ? direction : undefined}
    >
      {children}
      {active && <Icon name={direction === "ascending" ? "up" : "down"} />}
    </th>
  );
}

function ClaimRow({ claim }: { claim: ClaimQueueItem }) {
  // The detail screen gets the current filters, so that its back link restores them.
  const { search } = useLocation();
  return (
    <tr>
      <td className="claim-id">
        <Link to={`/claims/${claim.claim_id}`} state={{ queueSearch: search }}>
          {claim.claim_id}
        </Link>
        <span className="second">{claim.policy_no ?? <em>Unknown policy</em>}</span>
      </td>
      <td className="loss">
        {humanize(claim.loss_type)}
        <span className="second">{formatDate(claim.loss_date)}</span>
      </td>
      <td className="desktop-only">{claim.cover_type ?? "–"}</td>
      <td className="desktop-only">{formatDate(claim.reported_at)}</td>
      <td className="num">{formatMoney(claim.estimated_amount)}</td>
      <td className="suggested">
        <RouteLabel route={claim.preliminary_route} />
        <span className="second">Score {claim.score}</span>
      </td>
      <td className="state">
        <StatusBadge status={claim.status} />
        {claim.disposition && <span className="second">{humanize(claim.disposition)}</span>}
      </td>
      <td className="signals">
        {claim.indicator_codes.length === 0 ? (
          <span className="none">None</span>
        ) : (
          <>
            <Icon name="flag" />
            <span>{claim.indicator_codes.map(humanize).join(", ")}</span>
          </>
        )}
      </td>
      <td className="due">{formatDate(claim.sla_due_at)}</td>
    </tr>
  );
}
