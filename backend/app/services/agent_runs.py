"""Runs of the triage agent: start one, work on it in the background, save what it did.

A run belongs to one claim. While it works, the claim is UNDER_TRIAGE. It ends with a
proposal that waits for a team leader, or with a reason, and then the claim is open again.
Every one of these changes writes an audit row in the same transaction (AC-04, AC-13).
"""

import logging
import queue
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import Engine, insert, select
from sqlalchemy.orm import Session, sessionmaker

from ai.agent.graph import Result, Step, run_agent
from backend.app.agent_tools import ClaimFile, open_case, read_claim_file
from backend.app.db.models import AgentRun, AgentStep, Claim, Recommendation, TriageScore
from backend.app.errors import RequestProblem
from backend.app.logs import request_id_var
from backend.app.services.claim_changes import open_status, save_change, state
from backend.app.settings import Settings
from core.actions import Action

log = logging.getLogger("backend.agent")

BUSY = {
    "UNDER_TRIAGE": "The agent is already working on this claim",
    "AWAITING_APPROVAL": "A proposal for this claim already waits for a decision",
    "DISPOSITIONED": "This claim is already decided",
}
RESTARTED = "The backend was restarted during the run"
UNEXPECTED = "An unexpected error ended the run"


def start_run(
    session: Session, settings: Settings, claim_id: str, *, user_id: int, request_id: str
) -> int:
    """Create the run and return its ID. The caller commits before the work begins."""
    claim = session.get(Claim, claim_id, with_for_update=True)  # a second start has to wait
    if claim is None:
        raise RequestProblem(404, "Claim not found", [])
    if claim.status in BUSY:
        raise RequestProblem(409, BUSY[claim.status], [])
    if session.get(TriageScore, claim_id) is None:
        raise RequestProblem(409, "The rules have not run on this claim yet", [])

    run_id = session.scalar(
        insert(AgentRun)
        .values(claim_id=claim_id, started_by=user_id, model_name=settings.llm_model)
        .returning(AgentRun.id)
    )
    before = state(claim)
    claim.status = "UNDER_TRIAGE"
    save_change(
        session,
        claim,
        before,
        "AGENT_RUN_STARTED",
        user_id=user_id,
        request_id=request_id,
        agent_run_id=run_id,
    )
    return run_id


class AgentWorker:
    """Works on one run after the other, because Ollama answers one request at a time.

    A daemon thread, so that stopping the backend never waits for the model. What was
    running or waiting then is ended by `fail_interrupted_runs` at the next start. This
    needs a single backend process, which is how the image starts it.
    """

    def __init__(self, engine: Engine, settings: Settings) -> None:
        self._engine = engine
        self._settings = settings
        self._sessions = sessionmaker(bind=engine, expire_on_commit=False)
        self._waiting: queue.SimpleQueue[tuple[int, str]] = queue.SimpleQueue()
        self._start = threading.Lock()
        self._thread: threading.Thread | None = None

    def submit(self, run_id: int, request_id: str) -> None:
        self._waiting.put((run_id, request_id))
        with self._start:
            if self._thread is None:
                self._thread = threading.Thread(target=self._work, name="agent", daemon=True)
                self._thread.start()

    def _work(self) -> None:
        while True:
            run_id, request_id = self._waiting.get()
            request_id_var.set(request_id)  # so the log lines carry the request that asked
            try:
                self._run(run_id, request_id)
            except Exception:  # the next run must still get its turn
                log.exception("a run could not be saved", extra={"fields": {"run_id": run_id}})

    def _run(self, run_id: int, request_id: str) -> None:
        started = time.monotonic()  # waiting for other runs does not count
        steps = 0

        def save_step(step: Step) -> None:
            nonlocal steps
            steps += 1
            with self._sessions.begin() as session:
                session.execute(
                    insert(AgentStep).values(
                        run_id=run_id,
                        step_no=steps,
                        # Left out, not None: for a JSON column None would be stored as 'null'.
                        **{name: value for name, value in vars(step).items() if value is not None},
                    )
                )

        file = None
        try:
            with self._sessions() as session:
                claim_id = session.get_one(AgentRun, run_id).claim_id
            deadline = started + self._settings.agent_time_limit_seconds
            file = read_claim_file(self._engine, claim_id)
            result = run_agent(
                open_case(self._engine, self._settings, file, deadline),
                base_url=self._settings.ollama_base_url,
                model=self._settings.llm_model,
                deadline=deadline,
                on_step=save_step,
            )
        except Exception:
            log.exception("a run failed", extra={"fields": {"run_id": run_id}})
            result = Result("FAILED", error=UNEXPECTED)
        try:
            with self._sessions.begin() as session:
                finish_run(session, run_id, result, file, request_id=request_id)
        except Exception:  # a proposal that cannot be saved must not keep the claim locked
            log.exception("a result could not be saved", extra={"fields": {"run_id": run_id}})
            result = Result("FAILED", error=UNEXPECTED)
            with self._sessions.begin() as session:
                finish_run(session, run_id, result, None, request_id=request_id)
        log.info(
            "run ended",
            extra={
                "fields": {
                    "run_id": run_id,
                    "status": result.status,
                    "steps": steps,
                    "duration_ms": round((time.monotonic() - started) * 1000),
                }
            },
        )


def finish_run(
    session: Session, run_id: int, result: Result, file: ClaimFile | None, *, request_id: str | None
) -> None:
    """Save the result, and the proposal if there is one, together with the claim's status."""
    run = session.get_one(AgentRun, run_id)
    claim = session.get_one(Claim, run.claim_id, with_for_update=True)
    session.refresh(run)
    if run.status != "RUNNING":  # already ended, for example by a restart
        return
    run.status = result.status
    run.ended_at = datetime.now(UTC)
    run.error = result.error
    details: dict[str, object] = {"agent_run_id": run_id, "run_status": result.status}
    before = state(claim)
    if result.proposal is None or file is None:
        claim.status = open_status(claim)
        details["error"] = result.error
        action = "AGENT_RUN_FAILED"
    else:
        claim.status = "AWAITING_APPROVAL"
        details["recommendation_id"] = _save_proposal(session, run, result.proposal, file)
        details["proposed_action"] = result.proposal.action
        action = "AGENT_RUN_COMPLETED"
    save_change(session, claim, before, action, user_id=None, request_id=request_id, **details)


def _save_proposal(session: Session, run: AgentRun, proposal, file: ClaimFile) -> int:
    """The route and the amount come from the rules, not from the model."""
    with_route = proposal.action in (Action.CONFIRM_ROUTE, Action.SETTLEMENT_OFFER)
    return session.scalar(
        insert(Recommendation)
        .values(
            claim_id=run.claim_id,
            agent_run_id=run.id,
            action=proposal.action,
            proposed_route=file.rules.preliminary_route if with_route else None,
            proposed_amount=file.offer if proposal.action == Action.SETTLEMENT_OFFER else None,
            coverage_result=proposal.coverage_result,
            coverage_statement=proposal.coverage_statement,
            reason=proposal.reason,
            citations=list(proposal.citations),
            next_steps=list(proposal.next_steps),
            warnings=list(proposal.warnings),
        )
        .returning(Recommendation.id)
    )


def fail_interrupted_runs(sessions: Callable[[], Session]) -> int:
    """At start-up nothing can be running, so a RUNNING run was cut off. Frees its claim."""
    with sessions() as session, session.begin():
        run_ids = session.scalars(select(AgentRun.id).where(AgentRun.status == "RUNNING")).all()
        for run_id in run_ids:
            finish_run(session, run_id, Result("FAILED", error=RESTARTED), None, request_id=None)
    if run_ids:
        log.warning("interrupted runs ended", extra={"fields": {"run_ids": list(run_ids)}})
    return len(run_ids)
