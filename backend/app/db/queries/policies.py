from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.db.models import Policy, Vehicle


def get_policy(session: Session, policy_no: str) -> tuple[Policy, Vehicle | None] | None:
    """A policy and its vehicle. With several vehicles the newest row counts, which is the
    same choice the pipeline makes (SELECT_POLICIES in pipelines/publish.py)."""
    row = session.execute(
        select(Policy, Vehicle)
        .outerjoin(Vehicle, Vehicle.policy_no == Policy.policy_no)
        .where(Policy.policy_no == policy_no)
        .order_by(Vehicle.id.desc())
        .limit(1)
    ).one_or_none()
    return None if row is None else (row[0], row[1])
