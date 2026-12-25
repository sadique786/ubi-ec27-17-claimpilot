"""Claims queue query: Gold joined to the live workflow columns.

Facts and rule results come from claims_triage_view; status and disposition come from
claims, so a decision shows at once without touching Gold.
"""

from dataclasses import dataclass

from sqlalchemy import Row, Select, func, select
from sqlalchemy.orm import Session

from backend.app.db.models import Claim, TriagedClaim


@dataclass(frozen=True)
class ClaimFilters:
    status: str | None = None
    loss_type: str | None = None


def _queue(columns: tuple, filters: ClaimFilters) -> Select:
    statement = select(*columns).join_from(
        TriagedClaim, Claim, TriagedClaim.claim_id == Claim.claim_id
    )
    if filters.status is not None:
        statement = statement.where(Claim.status == filters.status)
    if filters.loss_type is not None:
        statement = statement.where(TriagedClaim.loss_type == filters.loss_type)
    return statement


def list_claims(
    session: Session, filters: ClaimFilters, page: int, size: int
) -> tuple[list[Row], int]:
    """Return one page of queue rows (newest report first) and the total match count."""
    columns = (
        TriagedClaim.claim_id,
        TriagedClaim.policy_no,
        TriagedClaim.cover_type,
        TriagedClaim.loss_date,
        TriagedClaim.reported_at,
        TriagedClaim.loss_type,
        TriagedClaim.estimated_amount,
        Claim.status,
        Claim.disposition,
    )
    rows_query = (
        _queue(columns, filters)
        .order_by(TriagedClaim.reported_at.desc(), TriagedClaim.claim_id)
        .limit(size)
        .offset((page - 1) * size)
    )
    total = session.scalar(_queue((func.count(),), filters))
    return list(session.execute(rows_query).all()), total
