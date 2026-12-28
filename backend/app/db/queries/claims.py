"""Queue, detail and history of claims.

Facts and rule results come from claims_triage_view; status and disposition come from
claims, so a decision shows at once without touching Gold.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Row, Select, func, or_, select
from sqlalchemy.orm import Session

from backend.app.db.models import (
    AgentRun,
    AuditEntry,
    Claim,
    TriagedClaim,
    TriageScore,
    User,
    Vehicle,
)
from backend.app.db.queries.sla import sla_state

SORT_ORDERS = {
    "newest": TriagedClaim.reported_at.desc(),
    "due_soonest": TriagedClaim.sla_due_at.asc(),
    "highest_score": TriagedClaim.score.desc(),
}


@dataclass(frozen=True)
class ClaimFilters:
    status: str | None = None
    loss_type: str | None = None
    queue: str | None = None
    route: str | None = None
    cover_type: str | None = None
    q: str | None = None
    sla: str | None = None  # needs as_of
    as_of: datetime | None = None  # leaves out claims reported later


def _queue(columns: tuple, filters: ClaimFilters) -> Select:
    # Where the claim sits now: the approved decision, else the rules' preliminary route.
    current_queue = func.coalesce(Claim.disposition, TriagedClaim.preliminary_route)
    exact = (
        (Claim.status, filters.status),
        (TriagedClaim.loss_type, filters.loss_type),
        (current_queue, filters.queue),
        (TriagedClaim.preliminary_route, filters.route),
        (TriagedClaim.cover_type, filters.cover_type),
    )
    statement = select(*columns).join_from(
        TriagedClaim, Claim, TriagedClaim.claim_id == Claim.claim_id
    )
    statement = statement.where(*(column == value for column, value in exact if value is not None))
    if filters.as_of:
        statement = statement.where(TriagedClaim.reported_at <= filters.as_of)
        if filters.sla:
            statement = statement.where(sla_state(filters.as_of) == filters.sla)
    if filters.q:
        # autoescape: % and _ typed by the user are ordinary characters, not wildcards.
        registration = func.replace(TriagedClaim.vehicle_registration, " ", "")
        statement = statement.where(
            or_(
                TriagedClaim.claim_id.icontains(filters.q, autoescape=True),
                TriagedClaim.policy_no.icontains(filters.q, autoescape=True),
                registration.icontains(filters.q.replace(" ", ""), autoescape=True),
            )
        )
    return statement


def list_claims(
    session: Session, filters: ClaimFilters, page: int, size: int, sort: str = "newest"
) -> tuple[list[Row], int]:
    """Return one page of queue rows and the total match count."""
    columns = (
        TriagedClaim.claim_id,
        TriagedClaim.policy_no,
        TriagedClaim.cover_type,
        TriagedClaim.loss_date,
        TriagedClaim.reported_at,
        TriagedClaim.loss_type,
        TriagedClaim.estimated_amount,
        TriagedClaim.preliminary_route,
        TriagedClaim.score,
        TriagedClaim.indicator_codes,
        TriagedClaim.sla_due_at,
        Claim.status,
        Claim.disposition,
    )
    rows_query = (
        _queue(columns, filters)
        # claim_id breaks ties, so a claim never appears on two pages.
        .order_by(SORT_ORDERS[sort], TriagedClaim.claim_id)
        .limit(size)
        .offset((page - 1) * size)
    )
    total = session.scalar(_queue((func.count(),), filters))
    return list(session.execute(rows_query).all()), total


def get_claim(session: Session, claim_id: str) -> Row | None:
    """(Claim, TriageScore, due time, username of the last change, ID of the latest run).

    Each but the first can be None.
    """
    latest_run = (
        select(func.max(AgentRun.id)).where(AgentRun.claim_id == Claim.claim_id).scalar_subquery()
    )
    return session.execute(
        select(Claim, TriageScore, TriagedClaim.sla_due_at, User.username, latest_run)
        .outerjoin(TriageScore, TriageScore.claim_id == Claim.claim_id)
        .outerjoin(TriagedClaim, TriagedClaim.claim_id == Claim.claim_id)
        .outerjoin(User, User.id == Claim.updated_by)
        .where(Claim.claim_id == claim_id)
    ).one_or_none()


def get_claim_for_customer(
    session: Session, claim_id: str, policy_no: str, registration: str
) -> Claim | None:
    """The claim if all three facts belong together. One query, so that a wrong entry never
    shows which of them was wrong. Spaces in the registration do not matter."""
    return session.scalars(
        select(Claim)
        .join(Vehicle, Vehicle.policy_no == Claim.policy_no)
        .where(
            Claim.claim_id == claim_id,
            Claim.policy_no == policy_no,
            func.replace(Vehicle.registration, " ", "") == registration.replace(" ", ""),
        )
    ).first()


def claim_exists(session: Session, claim_id: str) -> bool:
    return session.scalar(select(Claim.claim_id).where(Claim.claim_id == claim_id)) is not None


def list_claim_audit(
    session: Session, claim_id: str, page: int, size: int
) -> tuple[list[Row], int]:
    """One page of a claim's history, newest first, with usernames."""
    of_this_claim = (AuditEntry.entity_type == "claim", AuditEntry.entity_id == claim_id)
    rows = session.execute(
        select(
            AuditEntry.id,
            AuditEntry.occurred_at,
            AuditEntry.actor_type,
            User.username.label("actor"),
            AuditEntry.action,
            AuditEntry.before,
            AuditEntry.after,
            AuditEntry.request_id,
        )
        .outerjoin(User, User.id == AuditEntry.actor_id)
        .where(*of_this_claim)
        .order_by(AuditEntry.id.desc())
        .limit(size)
        .offset((page - 1) * size)
    )
    total = session.scalar(select(func.count()).select_from(AuditEntry).where(*of_this_claim))
    return list(rows.all()), total
