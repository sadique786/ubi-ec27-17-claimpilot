"""The claims queue, one claim in detail, its history, and capturing a new claim."""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import (
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StringConstraints,
)

from backend.app.api.deps import CurrentUser, SessionDep, get_current_user
from backend.app.api.policies import (
    RECORD_ID_PATTERN,
    CoverType,
    PolicyOut,
    RecordId,
    VehicleOut,
)
from backend.app.db.queries.claims import (
    ClaimFilters,
    claim_exists,
    get_claim,
    list_claim_audit,
    list_claims,
)
from backend.app.db.queries.policies import get_policy
from backend.app.errors import ErrorDetail, RequestProblem, error_responses, request_id_of
from backend.app.services.fnol import create_claim
from pipelines.quality import ESTIMATE_CAP

MAX_PAGE = 100_000  # far beyond the data; larger values would overflow the SQL OFFSET
NO_NULL_CHARACTER = r"^[^\x00]*$"  # PostgreSQL cannot store one in text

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
Circumstance = Literal[
    "none_reported",
    "unlicensed_driver",
    "alcohol_or_drugs",
    "hire_or_reward",
    "racing",
    "wear_or_breakdown",
    "keys_left_in_vehicle",
]
Route = Literal["FAST_TRACK", "STANDARD", "COMPLEX"]
Disposition = Literal["FAST_TRACK", "STANDARD", "COMPLEX", "SIU_REFERRAL"]
SlaState = Literal["OVERDUE", "DUE_SOON", "DUE_LATER", "DECIDED_IN_TIME", "DECIDED_LATE"]
Sort = Literal["newest", "due_soonest", "highest_score"]
Page = Annotated[int, Query(ge=1, le=MAX_PAGE)]
Size = Annotated[int, Query(ge=1, le=100)]


def reference_time(
    as_of: Annotated[
        AwareDatetime | None,
        Query(description="Leave out reports, and for sla decisions, after this time (with zone)"),
    ] = None,
) -> datetime | None:
    if as_of and as_of > datetime.now(UTC):
        detail = ErrorDetail(field="query.as_of", problem="must not be in the future")
        raise RequestProblem(422, "The reference time must not be in the future", [detail])
    return as_of


ReferenceTime = Annotated[datetime | None, Depends(reference_time)]


class FromRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ClaimQueueItem(FromRow):
    claim_id: str
    policy_no: str | None  # None for orphan claims (unknown policy number)
    cover_type: CoverType | None
    loss_date: date
    reported_at: datetime
    loss_type: LossType
    estimated_amount: Decimal
    status: ClaimStatus
    disposition: Disposition | None
    preliminary_route: Route
    score: int
    indicator_codes: list[str]
    sla_due_at: datetime


class ClaimPage(BaseModel):
    items: list[ClaimQueueItem]
    total: int
    page: int
    size: int


class ClaimFacts(FromRow):
    """The claim as reported. Never changes after intake."""

    claim_id: str
    policy_no: str | None
    loss_date: date
    reported_at: datetime
    loss_type: LossType
    circumstance: Circumstance
    description: str
    estimated_amount: Decimal
    injuries: bool
    third_party: bool
    police_report_no: str | None
    source: Literal["batch", "api"]


def _iso_date_only(value: object) -> object:
    """Pydantic also reads numbers and date-times as dates; the contract is YYYY-MM-DD."""
    if not isinstance(value, str) or len(value) != 10:
        raise ValueError("must be a date in the form YYYY-MM-DD")
    return value


class NewClaim(BaseModel):
    """What a handler knows. The server sets the claim ID, report time, status and source."""

    model_config = ConfigDict(extra="forbid")

    policy_no: Annotated[str, StringConstraints(strip_whitespace=True, pattern=RECORD_ID_PATTERN)]
    loss_date: Annotated[date, BeforeValidator(_iso_date_only)]
    loss_type: LossType
    circumstance: Circumstance
    description: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=2000, pattern=NO_NULL_CHARACTER
        ),
    ]
    estimated_amount: Annotated[Decimal, Field(gt=0, le=ESTIMATE_CAP, decimal_places=2)]
    injuries: StrictBool
    third_party: StrictBool
    police_report_no: (
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, max_length=50, pattern=NO_NULL_CHARACTER),
        ]
        | None
    ) = None
    confirm_duplicate: Annotated[
        StrictBool,
        Field(description="Save the claim although the same incident was already reported"),
    ] = False


class IndicatorOut(BaseModel):
    code: str
    detail: str


class Assessment(FromRow):
    """What the deterministic rules concluded, with their reasons. Not a decision."""

    coverage_result: Literal["COVERED", "NOT_COVERED", "REFER"]
    coverage_clause_ids: list[str]
    coverage_reason: str
    excess_applicable: Decimal | None
    preliminary_route: Route
    score: int
    score_points: dict[str, int]
    indicators: list[IndicatorOut]
    rules_version: str
    computed_at: datetime


class Workflow(BaseModel):
    """What people have decided so far."""

    status: ClaimStatus
    disposition: Disposition | None
    settlement_offer_amount: Decimal | None
    sla_due_at: datetime | None
    updated_by: str | None
    updated_at: datetime | None
    version: int
    latest_run_id: int | None  # of the agent: GET /agent-runs/{run_id}


class ClaimDetail(BaseModel):
    claim: ClaimFacts
    policy: PolicyOut | None
    vehicle: VehicleOut | None
    assessment: Assessment | None  # None only if the rules have not run on this claim yet
    workflow: Workflow


class AuditItem(FromRow):
    id: int
    occurred_at: datetime
    actor_type: Literal["user", "system"]
    actor: str | None  # username; None for the system
    action: str
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    request_id: str | None


class AuditPage(BaseModel):
    items: list[AuditItem]
    total: int
    page: int
    size: int


@router.get("", response_model=ClaimPage, responses=error_responses(422))
def get_claims(
    session: SessionDep,
    status: ClaimStatus | None = None,
    loss_type: LossType | None = None,
    queue: Annotated[
        Disposition | None,
        Query(description="Approved decision, or the preliminary route while there is none"),
    ] = None,
    route: Annotated[
        Route | None, Query(description="Preliminary route from the rules, whatever was decided")
    ] = None,
    cover_type: CoverType | None = None,
    q: Annotated[
        str | None,
        Query(
            max_length=50,
            pattern=NO_NULL_CHARACTER,
            description="Part of a claim ID, policy number or registration",
        ),
    ] = None,
    sla: Annotated[
        SlaState | None,
        Query(description="Time target of the first decision, at as_of or else now"),
    ] = None,
    as_of: ReferenceTime = None,
    sort: Sort = "newest",
    page: Page = 1,
    size: Size = 25,
) -> ClaimPage:
    filters = ClaimFilters(
        status=status,
        loss_type=loss_type,
        queue=queue,
        route=route,
        cover_type=cover_type,
        q=q.strip() if q else None,
        sla=sla,
        as_of=as_of or (datetime.now(UTC) if sla else None),
    )
    rows, total = list_claims(session, filters, page, size, sort)
    return ClaimPage(
        items=[ClaimQueueItem.model_validate(row) for row in rows],
        total=total,
        page=page,
        size=size,
    )


async def submitted_json(request: Request) -> dict[str, Any]:
    """The body as received, before NewClaim trims or converts anything."""
    try:
        return await request.json()
    except ValueError:  # not JSON: validation of NewClaim answers with a 422
        return {}


@router.post(
    "/fnol", status_code=201, response_model=ClaimDetail, responses=error_responses(409, 422)
)
def capture_claim(
    session: SessionDep,
    user: CurrentUser,
    request: Request,
    response: Response,
    new_claim: NewClaim,
    submitted: Annotated[dict[str, Any], Depends(submitted_json)],
) -> ClaimDetail:
    """Capture one claim (first notification of loss) and score it at once.

    409 if the policy already has a claim with the same loss date and loss type; the
    error details name it. Send `confirm_duplicate: true` to save the claim anyway.
    """
    claim_id = create_claim(
        session,
        **new_claim.model_dump(),
        submitted=submitted,
        user_id=user.id,
        request_id=request_id_of(request),
    )
    response.headers["Location"] = f"{request.url.path.removesuffix('/fnol')}/{claim_id}"
    return read_claim(session, claim_id)


@router.get("/{claim_id}", response_model=ClaimDetail, responses=error_responses(404, 422))
def read_claim(session: SessionDep, claim_id: RecordId) -> ClaimDetail:
    found = get_claim(session, claim_id)
    if found is None:
        raise HTTPException(status_code=404, detail="Claim not found")
    claim, triage, sla_due_at, updated_by, latest_run_id = found
    policy, vehicle = (claim.policy_no and get_policy(session, claim.policy_no)) or (None, None)
    return ClaimDetail(
        claim=ClaimFacts.model_validate(claim),
        policy=PolicyOut.model_validate(policy) if policy else None,
        vehicle=VehicleOut.model_validate(vehicle) if vehicle else None,
        assessment=Assessment.model_validate(triage) if triage else None,
        workflow=Workflow(
            status=claim.status,
            disposition=claim.disposition,
            settlement_offer_amount=claim.settlement_offer_amount,
            sla_due_at=sla_due_at,
            updated_by=updated_by,
            updated_at=claim.updated_at,
            version=claim.version,
            latest_run_id=latest_run_id,
        ),
    )


@router.get("/{claim_id}/audit", response_model=AuditPage, responses=error_responses(404, 422))
def read_claim_audit(
    session: SessionDep, claim_id: RecordId, page: Page = 1, size: Size = 25
) -> AuditPage:
    if not claim_exists(session, claim_id):
        raise HTTPException(status_code=404, detail="Claim not found")
    rows, total = list_claim_audit(session, claim_id, page, size)
    return AuditPage(
        items=[AuditItem.model_validate(row) for row in rows], total=total, page=page, size=size
    )
