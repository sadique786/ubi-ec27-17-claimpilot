import { Link, useSearchParams } from "react-router";
import { readPage } from "../api/client";
import type { WaitingItem, WaitingPage } from "../api/types";
import { useApi } from "../api/useApi";
import { Pager } from "../components/Pager";
import { RequestState } from "../components/RequestState";
import { actionText, COVERAGE_LABELS, formatDateTime, formatMoney, humanize } from "../format";

// Every proposal that waits for a team leader. The decision is made on the claim page,
// next to the facts. A handler who opens this address gets the server's 403.
export function ApprovalsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const page = readPage(searchParams.get("page"));
  const { state, retry } = useApi<WaitingPage>(`/recommendations?page=${page}`);

  return (
    <>
      <title>Approvals | ClaimPilot</title>
      <h1>Approvals</h1>
      <p>Proposals of the agent that wait for your decision, oldest first.</p>
      <RequestState state={state} what="proposals" onRetry={retry} />
      {state.kind === "ready" && state.data.total === 0 && <p>No proposal is waiting.</p>}
      {state.kind === "ready" && state.data.total > 0 && (
        <>
          <table className="cards">
            <thead>
              <tr>
                <th>Claim</th>
                <th>Loss type</th>
                <th className="num">Estimate</th>
                <th>Proposal</th>
                <th>Cover</th>
                <th>Warnings</th>
                <th>Proposed</th>
                <th>Decision due</th>
              </tr>
            </thead>
            <tbody>
              {state.data.items.map((item) => (
                <WaitingRow key={item.id} item={item} />
              ))}
            </tbody>
          </table>
          <Pager
            data={state.data}
            what="proposal"
            onPage={(target) => setSearchParams({ page: String(target) })}
          />
        </>
      )}
    </>
  );
}

function WaitingRow({ item }: { item: WaitingItem }) {
  return (
    <tr>
      <td className="claim-id">
        <Link to={`/claims/${item.claim_id}`} state={{ fromApprovals: true }}>
          {item.claim_id}
        </Link>
      </td>
      <td data-label="Loss type">{humanize(item.loss_type)}</td>
      <td data-label="Estimate" className="num">
        {formatMoney(item.estimated_amount)}
      </td>
      <td data-label="Proposal">
        {actionText(item.action, item.proposed_route, item.proposed_amount)}
      </td>
      <td data-label="Cover">{COVERAGE_LABELS[item.coverage_result]}</td>
      <td data-label="Warnings">{item.warnings.length === 0 ? "None" : item.warnings.length}</td>
      <td data-label="Proposed">
        {formatDateTime(item.created_at)}, started by {item.started_by}
      </td>
      <td data-label="Decision due">
        {item.sla_due_at === null ? "–" : formatDateTime(item.sla_due_at)}
      </td>
    </tr>
  );
}
