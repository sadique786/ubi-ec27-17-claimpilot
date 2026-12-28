"""Dashboard numbers. Each response says what it measures and when.

/metrics/queues comes from the last published pipeline run; /metrics/workload and
/metrics/sla are counted live. A claim captured online is in the live counts at once, and
in the batch metrics after the next run.
"""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, Literal, get_args
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from backend.app.api.claims import (
    ClaimStatus,
    Disposition,
    FromRow,
    LossType,
    Page,
    ReferenceTime,
    Route,
    Size,
    SlaState,
)
from backend.app.api.deps import SessionDep, get_current_user, require_role
from backend.app.db.queries import dashboard
from backend.app.db.queries.sla import sla_counts
from backend.app.errors import error_responses
from core.triage import TARGET_DAYS

router = APIRouter(
    tags=["dashboard"],
    dependencies=[Depends(get_current_user)],
    responses=error_responses(401),
)


class RouteMetrics(FromRow):
    preliminary_route: Route
    claim_count: int
    avg_estimate: Decimal
    indicator_rate: Decimal  # share of claims with at least one fraud indicator, 0 to 1


class LossTypeMetrics(FromRow):
    loss_type: LossType
    claim_count: int
    avg_estimate: Decimal
    indicator_rate: Decimal


class MonthMetrics(FromRow):
    month: date  # first day of the month in which the claims were reported (UTC)
    preliminary_route: Route
    claim_count: int


class QueueMetrics(BaseModel):
    run_id: UUID | None  # None until a run has published claims
    as_of: datetime | None
    total_claims: int
    by_route: list[RouteMetrics]
    by_loss_type: list[LossTypeMetrics]
    by_month: list[MonthMetrics]


class WorkloadItem(FromRow):
    queue: Disposition
    status: ClaimStatus
    claim_count: int


class Workload(BaseModel):
    as_of: datetime
    total_claims: int
    items: list[WorkloadItem]


class QueueSla(BaseModel):
    queue: Route  # where the claims wait for their first decision: the route of the rules
    target_days: int
    overdue: int
    due_soon: int  # within the next 24 hours
    due_later: int
    decided_in_time: int
    decided_late: int


class SlaMetrics(BaseModel):
    as_of: datetime
    total_claims: int  # reported until as_of; each is counted once in items
    items: list[QueueSla]


class RunSummary(FromRow):
    run_id: UUID
    status: Literal["RUNNING", "PUBLISHED", "FAILED"]
    started_at: datetime
    ended_at: datetime | None


class QualityCheck(FromRow):
    check_name: str
    layer: Literal["silver", "gold"]
    severity: Literal["WARN", "BLOCK"]
    passed: bool
    checked_count: int
    failed_count: int
    sample_ids: list[str]  # the first failing records, at most 20


class QualityReport(BaseModel):
    run: RunSummary | None  # None until a run has finished
    checks: list[QualityCheck]


class PipelineRunOut(RunSummary):
    params: dict[str, Any]
    params_hash: str
    rows_bronze: int | None
    rows_silver: int | None
    rows_gold: int | None
    checksums: dict[str, Any] | None


class RunPage(BaseModel):
    items: list[PipelineRunOut]
    total: int
    page: int
    size: int


@router.get("/metrics/queues", response_model=QueueMetrics)
def read_queue_metrics(session: SessionDep) -> QueueMetrics:
    """Batch metrics of the last published run."""
    rows = dashboard.queue_metrics(session)
    by_month = [row for row in rows if row.month is not None]
    by_loss_type = [row for row in rows if row.loss_type is not None]
    by_route = [row for row in rows if row.month is None and row.loss_type is None]
    return QueueMetrics(
        run_id=rows[0].run_id if rows else None,
        as_of=rows[0].ended_at if rows else None,
        total_claims=sum(row.claim_count for row in by_route),
        by_route=[RouteMetrics.model_validate(row) for row in by_route],
        by_loss_type=[LossTypeMetrics.model_validate(row) for row in by_loss_type],
        by_month=[MonthMetrics.model_validate(row) for row in by_month],
    )


@router.get("/metrics/workload", response_model=Workload)
def read_workload(session: SessionDep) -> Workload:
    """Claims per queue and status, counted now."""
    rows = dashboard.workload(session)
    return Workload(
        as_of=datetime.now(UTC),
        total_claims=sum(row.claim_count for row in rows),
        items=[WorkloadItem.model_validate(row) for row in rows],
    )


@router.get("/metrics/sla", response_model=SlaMetrics, responses=error_responses(422))
def read_sla(session: SessionDep, as_of: ReferenceTime = None) -> SlaMetrics:
    """Time targets of the first decision per queue, now or at an earlier time."""
    as_of = as_of or datetime.now(UTC)
    counts = {(row.queue, row.state): row.claim_count for row in sla_counts(session, as_of)}
    return SlaMetrics(
        as_of=as_of,
        total_claims=sum(counts.values()),
        items=[
            QueueSla(
                queue=route,
                target_days=days,
                **{state.lower(): counts.get((route, state), 0) for state in get_args(SlaState)},
            )
            for route, days in TARGET_DAYS.items()
        ],
    )


@router.get("/data-quality/latest", response_model=QualityReport)
def read_latest_quality(session: SessionDep) -> QualityReport:
    """Checks of the last finished run. A failed run is shown too, with its status."""
    run = dashboard.latest_finished_run(session)
    checks = dashboard.checks_of_run(session, run) if run else []
    return QualityReport(
        run=RunSummary.model_validate(run) if run else None,
        checks=[QualityCheck.model_validate(check) for check in checks],
    )


@router.get(
    "/pipeline/runs",
    response_model=RunPage,
    dependencies=[Depends(require_role("team_leader"))],
    responses=error_responses(403, 422),
)
def read_pipeline_runs(session: SessionDep, page: Page = 1, size: Size = 25) -> RunPage:
    """Run history, newest first. Team leaders only."""
    rows, total = dashboard.list_runs(session, page, size)
    return RunPage(
        items=[PipelineRunOut.model_validate(row) for row in rows],
        total=total,
        page=page,
        size=size,
    )
