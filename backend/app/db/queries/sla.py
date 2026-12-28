"""Is the first decision on a claim in time? (FR-G02; manual CM-7.1)

One SQL expression gives the state of a claim at a chosen moment. The Overview screen
counts it and the claims queue filters by it, so their numbers always agree. The due time
itself comes from core/triage.py and is stored by the pipeline or at intake.
"""

from datetime import datetime, timedelta

from sqlalchemy import Case, Row, case, func, select
from sqlalchemy.orm import Session

from backend.app.db.models import Recommendation, TriagedClaim

SOON = timedelta(hours=24)


def sla_state(as_of: datetime) -> Case:
    """The clock stops at the first proposal that a team leader approved or overrode.

    A rejection does not stop it, because nothing was decided about the claim. Decisions
    after `as_of` count as not made yet.
    """
    decided_at = (
        select(func.min(Recommendation.decided_at))
        .where(
            Recommendation.claim_id == TriagedClaim.claim_id,
            Recommendation.status.in_(("APPROVED", "OVERRIDDEN")),
            Recommendation.decided_at <= as_of,
        )
        .correlate(TriagedClaim)
        .scalar_subquery()
    )
    due_at = TriagedClaim.sla_due_at
    # Without a decision, decided_at is NULL and the first two lines do not match.
    return case(
        (decided_at <= due_at, "DECIDED_IN_TIME"),
        (decided_at > due_at, "DECIDED_LATE"),
        (due_at < as_of, "OVERDUE"),
        (due_at <= as_of + SOON, "DUE_SOON"),
        else_="DUE_LATER",
    )


def sla_counts(session: Session, as_of: datetime) -> list[Row]:
    """Claims reported until `as_of`, per route of the rules and state."""
    claims = (
        select(TriagedClaim.preliminary_route.label("queue"), sla_state(as_of).label("state"))
        .where(TriagedClaim.reported_at <= as_of)
        .subquery()
    )
    return list(
        session.execute(
            select(claims.c.queue, claims.c.state, func.count().label("claim_count")).group_by(
                claims.c.queue, claims.c.state
            )
        ).all()
    )
