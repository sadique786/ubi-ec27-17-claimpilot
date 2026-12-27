"""Waiting proposals of the agent, and a team leader's decision on them (FR-M07, AC-04).

The role is checked for the whole router, before anything is looked up.
"""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from backend.app.api.claims import NO_NULL_CHARACTER, FromRow, LossType, Page, Route, Size
from backend.app.api.deps import CurrentUser, SessionDep, require_role
from backend.app.db.queries.recommendations import get_recommendation, list_pending
from backend.app.errors import error_responses, request_id_of
from backend.app.services import recommendations as service
from pipelines.quality import ESTIMATE_CAP

router = APIRouter(
    prefix="/recommendations",
    tags=["recommendations"],
    dependencies=[Depends(require_role("team_leader"))],
    responses=error_responses(401, 403),
)

ProposedAction = Literal["CONFIRM_ROUTE", "REFER_SIU", "SETTLEMENT_OFFER", "REQUEST_INFO"]
FinalAction = Literal[
    "CONFIRM_ROUTE", "CHANGE_ROUTE", "REFER_SIU", "SETTLEMENT_OFFER", "REQUEST_INFO"
]
CoverageResult = Literal["COVERED", "NOT_COVERED", "REFER"]
RecommendationId = Annotated[int, Path(ge=1, le=2**63 - 1)]  # the range of the column
Reason = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=1000, pattern=NO_NULL_CHARACTER
    ),
]


class CitedClause(BaseModel):
    clause_id: str
    title: str
    text: str


class RecommendationOut(FromRow):
    """The proposal as the agent made it, and the decision once there is one."""

    id: int
    claim_id: str
    agent_run_id: int
    action: ProposedAction
    proposed_route: Route | None
    proposed_amount: Decimal | None
    coverage_result: CoverageResult
    coverage_statement: str
    reason: str
    citations: list[CitedClause]
    next_steps: list[str]
    warnings: list[str]
    created_at: datetime
    status: Literal["PENDING", "APPROVED", "OVERRIDDEN", "REJECTED"]
    final_action: FinalAction | None
    final_route: Route | None
    final_amount: Decimal | None
    decided_by: str | None  # username
    decided_at: datetime | None
    decision_reason: str | None


class WaitingItem(FromRow):
    id: int
    agent_run_id: int
    claim_id: str
    loss_type: LossType
    estimated_amount: Decimal
    sla_due_at: datetime | None
    action: ProposedAction
    proposed_route: Route | None
    proposed_amount: Decimal | None
    coverage_result: CoverageResult
    warnings: list[str]
    created_at: datetime
    started_by: str


class WaitingPage(BaseModel):
    items: list[WaitingItem]
    total: int
    page: int
    size: int


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PlainOverride(_Body):
    action: Literal["CONFIRM_ROUTE", "REFER_SIU", "REQUEST_INFO"]


class RouteOverride(_Body):
    action: Literal["CHANGE_ROUTE"]
    route: Route


class OfferOverride(_Body):
    action: Literal["SETTLEMENT_OFFER"]
    amount: Annotated[Decimal, Field(gt=0, le=ESTIMATE_CAP, decimal_places=2)]


class Approval(_Body):
    """`{}` approves the proposal as it is. An override needs a reason."""

    override: (
        Annotated[PlainOverride | RouteOverride | OfferOverride, Field(discriminator="action")]
        | None
    ) = None
    reason: Reason | None = None

    @model_validator(mode="after")
    def override_has_a_reason(self) -> "Approval":
        if self.override and not self.reason:
            raise ValueError("an override needs a reason")
        return self


class Rejection(_Body):
    reason: Reason


@router.get("", response_model=WaitingPage, responses=error_responses(422))
def get_waiting(session: SessionDep, page: Page = 1, size: Size = 25) -> WaitingPage:
    """The proposals that wait for a decision, oldest first."""
    rows, total = list_pending(session, page, size)
    return WaitingPage(
        items=[WaitingItem.model_validate(row) for row in rows], total=total, page=page, size=size
    )


def recommendation_out(session: SessionDep, recommendation_id: int) -> RecommendationOut:
    recommendation, decided_by = get_recommendation(session, recommendation_id)
    columns = {c.key: getattr(recommendation, c.key) for c in recommendation.__table__.columns}
    return RecommendationOut.model_validate({**columns, "decided_by": decided_by})


@router.post(
    "/{recommendation_id}/approve",
    response_model=RecommendationOut,
    responses=error_responses(404, 409, 422),
)
def approve(
    session: SessionDep,
    user: CurrentUser,
    request: Request,
    recommendation_id: RecommendationId,
    approval: Approval,
) -> RecommendationOut:
    """Approve the proposal, or override it with another action and a reason.

    409 if it was already decided. 422 if the override is not allowed on this claim.
    """
    service.approve(
        session,
        recommendation_id,
        override=service.Decision(**approval.override.model_dump()) if approval.override else None,
        reason=approval.reason,
        user_id=user.id,
        request_id=request_id_of(request),
    )
    return recommendation_out(session, recommendation_id)


@router.post(
    "/{recommendation_id}/reject",
    response_model=RecommendationOut,
    responses=error_responses(404, 409, 422),
)
def reject(
    session: SessionDep,
    user: CurrentUser,
    request: Request,
    recommendation_id: RecommendationId,
    rejection: Rejection,
) -> RecommendationOut:
    """Reject the proposal. Nothing takes effect, and the agent can run again."""
    service.reject(
        session,
        recommendation_id,
        reason=rejection.reason,
        user_id=user.id,
        request_id=request_id_of(request),
    )
    return recommendation_out(session, recommendation_id)
