"""Customer status page (FR-S02): the only claim data that needs no login (ADR-014).

The answer is small on purpose. It never shows the route, the score, the coverage, an
amount, a person or the agent, and every decision looks the same, so a customer cannot
see that a claim was referred to special investigations.
"""

from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints

from backend.app.api.claims import NO_NULL_CHARACTER, LossType
from backend.app.api.deps import SessionDep
from backend.app.db.models import Claim
from backend.app.db.queries.claims import get_claim_for_customer
from backend.app.errors import error_responses

public_router = APIRouter(prefix="/customer", tags=["customer"])

# Capital letters do not matter. Whether an entry looks like a real number is not checked:
# every entry that finds nothing gets the same answer.
Entry = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_upper=True,
        min_length=1,
        max_length=40,
        pattern=NO_NULL_CHARACTER,
    ),
]
CustomerStatus = Literal["RECEIVED", "IN_ASSESSMENT", "INFO_NEEDED", "ASSESSED"]


class ClaimLookup(BaseModel):
    """Three facts that only someone involved in the claim should have together."""

    model_config = ConfigDict(extra="forbid")

    claim_id: Entry
    policy_no: Entry
    registration: Entry


class CustomerClaim(BaseModel):
    claim_id: str
    loss_type: LossType
    reported_on: date
    status: CustomerStatus
    updated_on: date


def customer_status(claim: Claim) -> CustomerStatus:
    if claim.status == "DISPOSITIONED":
        return "ASSESSED"
    if claim.status == "INFO_REQUESTED":
        return "INFO_NEEDED"
    # A failed run or a rejected proposal makes a claim NEW again. The customer should not
    # see the status go backwards, so only a claim that nobody has touched is RECEIVED.
    if claim.status == "NEW" and claim.updated_at is None:
        return "RECEIVED"
    return "IN_ASSESSMENT"


def _utc_day(moment: datetime) -> date:
    return moment.astimezone(UTC).date()


# POST although nothing changes: the three facts then stay out of addresses and logs.
@public_router.post(
    "/claim-status", response_model=CustomerClaim, responses=error_responses(404, 422)
)
def read_claim_status(session: SessionDep, lookup: ClaimLookup) -> CustomerClaim:
    """The status of one claim. All three facts must match; if not, the 404 is always the same."""
    claim = get_claim_for_customer(session, lookup.claim_id, lookup.policy_no, lookup.registration)
    if claim is None:
        raise HTTPException(status_code=404, detail="No claim matches these details")
    return CustomerClaim(
        claim_id=claim.claim_id,
        loss_type=claim.loss_type,
        reported_on=_utc_day(claim.reported_at),
        status=customer_status(claim),
        updated_on=_utc_day(claim.updated_at or claim.reported_at),
    )
