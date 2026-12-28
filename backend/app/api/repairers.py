"""Repairer suggestion for the damage to the insured car (FR-G03). Advice only."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from backend.app.api.claims import FromRow
from backend.app.api.deps import SessionDep, get_current_user
from backend.app.api.policies import RecordId
from backend.app.db.models import Repairer
from backend.app.db.queries.claims import get_claim
from backend.app.db.queries.policies import get_policy
from backend.app.errors import error_responses
from core import repairers as rules
from core.coverage import Coverage

router = APIRouter(
    prefix="/claims/{claim_id}/repairers",
    tags=["repairers"],
    dependencies=[Depends(get_current_user)],
    responses=error_responses(401, 404, 422),
)


class SuggestedRepairer(FromRow):
    id: int
    name: str
    reasons: list[str]


class RepairerSuggestion(BaseModel):
    items: list[SuggestedRepairer]  # best first, at most 3
    none_because: str | None  # set exactly when there is no suggestion


@router.get("", response_model=RepairerSuggestion)
def suggest_repairers(session: SessionDep, claim_id: RecordId) -> RepairerSuggestion:
    """Calculated on every call from the stored rule results. Nothing is saved or booked."""
    row = get_claim(session, claim_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Claim not found")
    claim, scores = row[0], row[1]
    if scores is None:
        return RepairerSuggestion(items=[], none_because="The rules have not checked this claim.")
    _, vehicle = (claim.policy_no and get_policy(session, claim.policy_no)) or (None, None)
    reason = rules.why_none(
        loss_type=claim.loss_type,
        coverage=Coverage(scores.coverage_result),
        coverage_clause_ids=scores.coverage_clause_ids,
        estimated_amount=claim.estimated_amount,
        vehicle_value=vehicle.value if vehicle else None,
        third_party=claim.third_party,
        referred_to_siu=claim.disposition == "SIU_REFERRAL",
    )
    if reason is not None:
        return RepairerSuggestion(items=[], none_because=reason)
    found = rules.suggest(
        session.scalars(select(Repairer)),
        loss_type=claim.loss_type,
        make=vehicle.make if vehicle else None,
    )
    return RepairerSuggestion(
        items=[SuggestedRepairer.model_validate(item) for item in found], none_because=None
    )
