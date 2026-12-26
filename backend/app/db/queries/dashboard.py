"""Numbers for the dashboard: batch metrics, live workload, quality checks, run history."""

from sqlalchemy import Row, func, select, text
from sqlalchemy.orm import Session

from backend.app.db.models import Claim, DqResult, PipelineRun, TriagedClaim

# One statement, so that all numbers come from the same run even if a run is published
# meanwhile. GROUPING SETS gives three groupings of the same rows; `grouping` tells which
# columns a result row leaves out. The stored averages are per day, route and loss type, so
# they are weighted by their number of claims.
QUEUE_METRICS = text("""
SELECT date_trunc('month', m.metric_date::timestamp)::date AS month,
       m.preliminary_route,
       m.loss_type,
       sum(m.claim_count) AS claim_count,
       round(sum(m.avg_estimate * m.claim_count) / sum(m.claim_count), 2) AS avg_estimate,
       round(sum(m.indicator_rate * m.claim_count) / sum(m.claim_count), 4) AS indicator_rate,
       r.run_id,
       r.ended_at
FROM queue_metrics m JOIN pipeline_runs r USING (run_id)
GROUP BY r.run_id, r.ended_at,
         GROUPING SETS ((preliminary_route), (loss_type), (month, preliminary_route))
ORDER BY month, preliminary_route, loss_type
""")


def queue_metrics(session: Session) -> list[Row]:
    """Rows per route, per loss type, and per month and route; other columns are None."""
    return list(session.execute(QUEUE_METRICS).all())


def workload(session: Session) -> list[Row]:
    """Live number of claims per queue and status, with the queue as in GET /claims."""
    queue = func.coalesce(Claim.disposition, TriagedClaim.preliminary_route).label("queue")
    return list(
        session.execute(
            select(queue, Claim.status, func.count().label("claim_count"))
            .join_from(TriagedClaim, Claim, TriagedClaim.claim_id == Claim.claim_id)
            .group_by(queue, Claim.status)
            .order_by(queue, Claim.status)
        ).all()
    )


def latest_finished_run(session: Session) -> PipelineRun | None:
    """The newest run that ended, failed ones included: hiding a failed run would hide the
    reason it failed."""
    return session.scalar(
        select(PipelineRun)
        .where(PipelineRun.status != "RUNNING")
        .order_by(PipelineRun.ended_at.desc(), PipelineRun.run_id)
        .limit(1)
    )


def checks_of_run(session: Session, run: PipelineRun) -> list[DqResult]:
    """In the order in which the pipeline runs them."""
    return list(
        session.scalars(select(DqResult).where(DqResult.run_id == run.run_id).order_by(DqResult.id))
    )


def list_runs(session: Session, page: int, size: int) -> tuple[list[PipelineRun], int]:
    rows = session.scalars(
        select(PipelineRun)
        .order_by(PipelineRun.started_at.desc(), PipelineRun.run_id)
        .limit(size)
        .offset((page - 1) * size)
    )
    return list(rows), session.scalar(select(func.count()).select_from(PipelineRun))
