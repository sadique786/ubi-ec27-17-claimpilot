"""GET /claims: the paginated claims queue."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from backend.app.api.deps import SessionDep, get_current_user
from backend.app.db.queries.claims import ClaimFilters, list_claims
from backend.app.errors import error_responses

MAX_PAGE = 100_000  # far beyond the data; larger values would overflow the SQL OFFSET

router = APIRouter(
    prefix="/claims",
    tags=["claims"],
    dependencies=[Depends(get_current_user)],
    responses=error_responses(401),
)

ClaimStatus = Literal["NEW", "UNDER_TRIAGE", "AWAITING_APPROVAL", "DISPOSITIONED", "INFO_REQUESTED"]
LossType = Literal[
    "collision", "theft", "fire", "windscreen", "vandalism", "flood", "third_party_injury"
]


class ClaimQueueItem(BaseModel):
    claim_id: str
    policy_no: str | None  # None for orphan claims (unknown policy number)
    cover_type: str | None
    loss_date: date
    reported_at: datetime
    loss_type: LossType
    estimated_amount: Decimal
    status: ClaimStatus
    disposition: str | None


class ClaimPage(BaseModel):
    items: list[ClaimQueueItem]
    total: int
    page: int
    size: int


@router.get("", response_model=ClaimPage, responses=error_responses(422))
def get_claims(
    session: SessionDep,
    status: ClaimStatus | None = None,
    loss_type: LossType | None = None,
    page: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> ClaimPage:
    rows, total = list_claims(session, ClaimFilters(status, loss_type), page, size)
    return ClaimPage(
        items=[ClaimQueueItem.model_validate(row, from_attributes=True) for row in rows],
        total=total,
        page=page,
        size=size,
    )
