import type { ReactNode } from "react";
import type { ClaimStatus } from "../api/types";
import { humanize } from "../format";

const ring = <circle cx="6" cy="6" r="4" />;

// Each status has its own shape, so it can be told apart without its colour.
const SHAPES: Record<ClaimStatus, ReactNode> = {
  NEW: ring,
  UNDER_TRIAGE: (
    <>
      {ring}
      <path className="filled" d="M6 2a4 4 0 0 1 0 8z" />
    </>
  ),
  AWAITING_APPROVAL: <circle className="filled" cx="6" cy="6" r="4" />,
  DISPOSITIONED: <path d="M2.5 6.5L5 9l4.5-5.5" />,
  INFO_REQUESTED: <path d="M4 4.2a2 2 0 1 1 2.7 1.9C6.2 6.3 6 6.6 6 7.2M6 9.6v.1" />,
};

export function StatusBadge({ status }: { status: ClaimStatus }) {
  return (
    <span className={`status ${status.toLowerCase()}`}>
      <svg viewBox="0 0 12 12" aria-hidden="true">
        {SHAPES[status]}
      </svg>
      {humanize(status)}
    </span>
  );
}
