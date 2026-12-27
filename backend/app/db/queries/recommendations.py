"""Recommendations: one with its people, and the list that waits for a decision."""

from sqlalchemy import Row, func, select
from sqlalchemy.orm import Session

from backend.app.db.models import AgentRun, Claim, Recommendation, TriagedClaim, User


def get_recommendation(session: Session, recommendation_id: int) -> Row | None:
    """(Recommendation, username of the decider or None)."""
    return session.execute(
        select(Recommendation, User.username)
        .outerjoin(User, User.id == Recommendation.decided_by)
        .where(Recommendation.id == recommendation_id)
    ).one_or_none()


def list_pending(session: Session, page: int, size: int) -> tuple[list[Row], int]:
    """One page of the waiting proposals, oldest first, and how many wait in total."""
    rows = session.execute(
        select(
            Recommendation.id,
            Recommendation.agent_run_id,
            Recommendation.claim_id,
            Claim.loss_type,
            Claim.estimated_amount,
            TriagedClaim.sla_due_at,
            Recommendation.action,
            Recommendation.proposed_route,
            Recommendation.proposed_amount,
            Recommendation.coverage_result,
            Recommendation.warnings,
            Recommendation.created_at,
            User.username.label("started_by"),
        )
        .join(Claim, Claim.claim_id == Recommendation.claim_id)
        .join(AgentRun, AgentRun.id == Recommendation.agent_run_id)
        .join(User, User.id == AgentRun.started_by)
        .outerjoin(TriagedClaim, TriagedClaim.claim_id == Recommendation.claim_id)
        .where(Recommendation.status == "PENDING")
        .order_by(Recommendation.created_at, Recommendation.id)
        .limit(size)
        .offset((page - 1) * size)
    )
    total = session.scalar(
        select(func.count()).select_from(Recommendation).where(Recommendation.status == "PENDING")
    )
    return list(rows.all()), total
