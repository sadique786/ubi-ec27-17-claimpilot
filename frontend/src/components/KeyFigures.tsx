import { Link } from "react-router";
import type { ApiState } from "../api/useApi";
import type { ClaimStatus, Role, SlaMetrics, Workload } from "../api/types";
import { formatCount } from "../format";

interface Props {
  workload: ApiState<Workload>;
  sla: ApiState<SlaMetrics>; // for the present time
  onRetrySla: () => void;
  role: Role | undefined;
}

// Five totals at a glance. They add up the same answers that the tables below show in full.
export function KeyFigures({ workload, sla, onRetrySla, role }: Props) {
  function withStatus(status: ClaimStatus): number | null {
    if (workload.kind !== "ready") return null;
    return workload.data.items
      .filter((item) => item.status === status)
      .reduce((sum, item) => sum + item.claim_count, 0);
  }

  function inState(state: "overdue" | "due_soon"): number | null {
    if (sla.kind !== "ready") return null;
    return sla.data.items.reduce((sum, item) => sum + item[state], 0);
  }

  // Only a convenience: a handler gets the same claims in the queue, not the server's 403.
  const waiting = role === "team_leader" ? "/approvals" : "/claims?status=AWAITING_APPROVAL";

  return (
    <section aria-label="Key figures">
      <div className="panel key-figures">
        <Figure
          name="New"
          count={withStatus("NEW")}
          note="No triage started yet"
          to="/claims?status=NEW"
        />
        <Figure
          name="Awaiting approval"
          count={withStatus("AWAITING_APPROVAL")}
          note="For a team leader to decide"
          to={waiting}
          attention
        />
        <Figure
          name="Overdue"
          count={inState("overdue")}
          note="Target passed, no decision"
          to="/claims?sla=OVERDUE"
        />
        <Figure
          name="Due within 24 hours"
          count={inState("due_soon")}
          note="No decision yet"
          to="/claims?sla=DUE_SOON"
          attention
        />
        <Figure
          name="Dispositioned"
          count={withStatus("DISPOSITIONED")}
          note="Decided by a team leader"
          to="/claims?status=DISPOSITIONED"
        />
      </div>
      {sla.kind === "error" && (
        <p className="small">
          The two figures about time could not be loaded.{" "}
          <button type="button" className="link" onClick={onRetrySla}>
            Load them again
          </button>
        </p>
      )}
    </section>
  );
}

function Figure({
  name,
  count,
  note,
  to,
  attention = false,
}: {
  name: string;
  count: number | null; // null: not loaded
  note: string;
  to: string;
  attention?: boolean; // a person should act as soon as the number is not zero
}) {
  const content = (
    <>
      <span className="name">{name}</span>{" "}
      <strong className={count ? undefined : "zero"}>
        {count === null ? "–" : formatCount(count)}
      </strong>{" "}
      <span className="small">{note}</span>
    </>
  );
  if (!count) return <div>{content}</div>; // nothing to open
  return (
    <Link to={to} className={attention ? "attention" : undefined}>
      {content}
    </Link>
  );
}
