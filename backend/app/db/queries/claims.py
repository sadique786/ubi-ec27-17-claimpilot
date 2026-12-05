"""Claims queue query.

Until the Gold table claims_triage_view exists (M2), the queue reads claims LEFT JOIN
policies (decided 5 Dec 2026). LEFT JOIN keeps orphan claims, whose policy_no is NULL.
"""

from dataclasses import dataclass

from sqlalchemy import Row, func, select
from sqlalchemy.orm import Session

from backend.app.db.models import Claim, Policy


@dataclass(frozen=True)
class ClaimFilters:
    status: str | None = None
    loss_type: str | None = None


def _filtered(statement, filters: ClaimFilters):
    if filters.status is not None:
        statement = statement.where(Claim.status == filters.status)
    if filters.loss_type is not None:
        statement = statement.where(Claim.loss_type == filters.loss_type)
    return statement


def list_claims(
    session: Session, filters: ClaimFilters, page: int, size: int
) -> tuple[list[Row], int]:
    """Return one page of queue rows (newest report first) and the total match count."""
    columns = (
        Claim.claim_id,
        Claim.policy_no,
        Policy.cover_type,
        Claim.loss_date,
        Claim.reported_at,
        Claim.loss_type,
        Claim.estimated_amount,
        Claim.status,
        Claim.disposition,
    )
    rows_query = _filtered(
        select(*columns).outerjoin(Policy, Claim.policy_no == Policy.policy_no), filters
    )
    rows_query = (
        rows_query.order_by(Claim.reported_at.desc(), Claim.claim_id)
        .limit(size)
        .offset((page - 1) * size)
    )
    total = session.scalar(_filtered(select(func.count()).select_from(Claim), filters))
    return list(session.execute(rows_query).all()), total
