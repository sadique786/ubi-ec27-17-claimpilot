"""GET /policies/{policy_no}: a policy and its vehicle."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel, ConfigDict

from backend.app.api.deps import SessionDep, get_current_user
from backend.app.db.queries.policies import get_policy
from backend.app.errors import error_responses

router = APIRouter(
    prefix="/policies",
    tags=["policies"],
    dependencies=[Depends(get_current_user)],
    responses=error_responses(401),
)

CoverType = Literal["TPO", "TPFT", "COMP"]
# Every claim ID and policy number in the system fits this pattern.
RECORD_ID_PATTERN = r"^[A-Za-z0-9-]{1,40}$"
RecordId = Annotated[str, Path(pattern=RECORD_ID_PATTERN)]


class PolicyOut(BaseModel):
    """Driver age is left out on purpose: it is a protected attribute, and the screens
    need only the excess amounts that follow from it (M3 design, decision 6)."""

    model_config = ConfigDict(from_attributes=True)

    policy_no: str
    start_date: date
    end_date: date
    cover_type: CoverType
    compulsory_excess: Decimal
    voluntary_excess: Decimal
    young_driver_excess: Decimal


class VehicleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    registration: str
    make: str
    model: str
    year: int
    value: Decimal


class PolicyDetail(BaseModel):
    policy: PolicyOut
    vehicle: VehicleOut | None


@router.get("/{policy_no}", response_model=PolicyDetail, responses=error_responses(404, 422))
def read_policy(session: SessionDep, policy_no: RecordId) -> PolicyDetail:
    found = get_policy(session, policy_no)
    if found is None:
        raise HTTPException(status_code=404, detail="Policy not found")
    policy, vehicle = found
    return PolicyDetail(
        policy=PolicyOut.model_validate(policy),
        vehicle=VehicleOut.model_validate(vehicle) if vehicle else None,
    )
