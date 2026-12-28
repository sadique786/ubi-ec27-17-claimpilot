"""FR-G02 on the full synthetic data set, with the query that the API uses."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.app.db.queries.sla import sla_counts
from tests.unit.pipelines.test_full_data_set import batch, data, stored  # noqa: F401 - fixtures

pytestmark = pytest.mark.db


def test_time_targets_of_the_full_data_set(batch, test_db) -> None:  # noqa: F811
    """FR-G02 on 1 December 2026, 12:00 UTC, without decisions. The numbers were worked out
    from the rules before the query was written."""
    names = ("claim_id", "preliminary_route", "reported_at", "sla_due_at")
    with test_db.connect("admin") as admin:
        # Temporary tables hide the real ones, for this connection only.
        for table in ("claims_triage_view", "recommendations"):
            admin.execute(f"CREATE TEMP TABLE {table} AS TABLE public.{table} WITH NO DATA")
        copy_into = f"COPY claims_triage_view ({', '.join(names)}) FROM STDIN"
        with admin.cursor() as cursor, cursor.copy(copy_into) as copy:
            for row in batch:
                copy.write_row([row.view[name] for name in names])
        admin.commit()
        engine = create_engine("postgresql+psycopg://", creator=lambda: admin, poolclass=StaticPool)
        with Session(engine) as session:
            rows = sla_counts(session, datetime(2026, 12, 1, 12, tzinfo=UTC))
    counts = {(row.queue, row.state): row.claim_count for row in rows}
    assert counts == {
        ("FAST_TRACK", "OVERDUE"): 3432,
        ("FAST_TRACK", "DUE_SOON"): 8,
        ("FAST_TRACK", "DUE_LATER"): 18,
        ("STANDARD", "OVERDUE"): 3465,
        ("STANDARD", "DUE_SOON"): 6,
        ("STANDARD", "DUE_LATER"): 41,
        ("COMPLEX", "OVERDUE"): 2878,
        ("COMPLEX", "DUE_SOON"): 9,
        ("COMPLEX", "DUE_LATER"): 70,
    }
