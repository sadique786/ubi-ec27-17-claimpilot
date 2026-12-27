"""One run of the agent with its steps and its proposal."""

from sqlalchemy import Row, select
from sqlalchemy.orm import Session

from backend.app.db.models import AgentRun, AgentStep, Recommendation, User


def get_run(session: Session, run_id: int) -> Row | None:
    """(AgentRun, username of the person who started it, ID of its recommendation or None)."""
    return session.execute(
        select(AgentRun, User.username, Recommendation.id)
        .join(User, User.id == AgentRun.started_by)
        .outerjoin(Recommendation, Recommendation.agent_run_id == AgentRun.id)
        .where(AgentRun.id == run_id)
    ).one_or_none()


def list_steps(session: Session, run_id: int) -> list[AgentStep]:
    return list(
        session.scalars(
            select(AgentStep).where(AgentStep.run_id == run_id).order_by(AgentStep.step_no)
        )
    )
