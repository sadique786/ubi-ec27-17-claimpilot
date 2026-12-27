"""Start the triage agent on a claim, and read what a run did (FR-M06, AC-13)."""

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response

from backend.app.api.claims import FromRow
from backend.app.api.deps import CurrentUser, SessionDep, get_current_user
from backend.app.api.policies import RecordId
from backend.app.api.recommendations import RecommendationOut, recommendation_out
from backend.app.db.queries.agent_runs import get_run, list_steps
from backend.app.errors import error_responses, request_id_of
from backend.app.services.agent_runs import start_run

router = APIRouter(
    tags=["agent"],
    dependencies=[Depends(get_current_user)],
    responses=error_responses(401),
)


class AgentStepOut(FromRow):
    """DESCRIPTION: the first look at the caller's words. TOOL: a look-up. REPLY: the answer."""

    step_no: int
    kind: Literal["DESCRIPTION", "TOOL", "REPLY"]
    tool_name: str | None
    input: dict[str, Any] | None
    output: dict[str, Any] | None
    error: str | None  # a look-up that failed, or why a reply was refused
    duration_ms: int
    created_at: datetime


class AgentRunOut(FromRow):
    id: int
    claim_id: str
    started_by: str  # username
    model_name: str
    status: Literal["RUNNING", "COMPLETED", "FAILED", "TIMED_OUT", "STEP_LIMIT"]
    started_at: datetime
    ended_at: datetime | None
    error: str | None  # why there is no proposal
    steps: list[AgentStepOut]
    recommendation: RecommendationOut | None


@router.post(
    "/claims/{claim_id}/triage",
    status_code=202,
    response_model=AgentRunOut,
    responses=error_responses(404, 409, 422),
)
def start_triage(
    session: SessionDep,
    user: CurrentUser,
    request: Request,
    response: Response,
    claim_id: RecordId,
) -> AgentRunOut:
    """Start the agent. It works in the background: read the run until it has ended.

    409 if the agent is working on this claim, a proposal waits, or the claim is decided.
    """
    app = request.app
    request_id = request_id_of(request)
    run_id = start_run(
        session, app.state.settings, claim_id, user_id=user.id, request_id=request_id
    )
    session.commit()  # the worker has its own connection and must see the run
    app.state.agent_worker.submit(run_id, request_id)
    prefix = request.url.path.partition("/claims/")[0]
    response.headers["Location"] = f"{prefix}/agent-runs/{run_id}"
    return read_run(session, run_id)


@router.get("/agent-runs/{run_id}", response_model=AgentRunOut, responses=error_responses(404, 422))
def read_run(session: SessionDep, run_id: Annotated[int, Path(ge=1, le=2**63 - 1)]) -> AgentRunOut:
    """The run with every step so far, and its proposal with the decision on it."""
    found = get_run(session, run_id)
    if found is None:
        raise HTTPException(status_code=404, detail="Run not found")
    run, started_by, recommendation_id = found
    return AgentRunOut(
        id=run.id,
        claim_id=run.claim_id,
        started_by=started_by,
        model_name=run.model_name,
        status=run.status,
        started_at=run.started_at,
        ended_at=run.ended_at,
        error=run.error,
        steps=[AgentStepOut.model_validate(step) for step in list_steps(session, run_id)],
        recommendation=(
            None if recommendation_id is None else recommendation_out(session, recommendation_id)
        ),
    )
