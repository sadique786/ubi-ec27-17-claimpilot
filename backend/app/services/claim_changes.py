"""What every status change of a claim has in common: who, when, and one audit row (AC-04)."""

from datetime import UTC, datetime

from sqlalchemy import insert
from sqlalchemy.orm import Session

from backend.app.db.models import AuditEntry, Claim


def state(claim: Claim) -> dict:
    """The part of a claim that people and the agent can change."""
    offer = claim.settlement_offer_amount
    return {
        "status": claim.status,
        "disposition": claim.disposition,
        "settlement_offer_amount": None if offer is None else str(offer),
    }


def open_status(claim: Claim) -> str:
    """The status of an undecided claim when the agent's work on it comes to nothing.

    Such a claim points to a decision only if that was to ask for information.
    """
    return "NEW" if claim.decided_recommendation_id is None else "INFO_REQUESTED"


def save_change(
    session: Session,
    claim: Claim,
    before: dict,
    action: str,
    *,
    user_id: int | None,
    request_id: str | None,
    **details: object,
) -> None:
    """Stamp the changed claim and add its audit row. `user_id` None means the system."""
    claim.updated_by = user_id
    claim.updated_at = datetime.now(UTC)
    claim.version += 1
    session.flush()
    session.execute(
        insert(AuditEntry).values(
            actor_id=user_id,
            actor_type="system" if user_id is None else "user",
            action=action,
            entity_type="claim",
            entity_id=claim.claim_id,
            before=before,
            after={**state(claim), **details},
            request_id=request_id,
        )
    )
