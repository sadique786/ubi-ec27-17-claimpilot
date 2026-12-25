"""Publish a run to PostgreSQL as claimpilot_pipeline, and keep the run log.

Three separate transactions, so a failure is always recorded (decided 5 Dec 2026):
  1. start_run      INSERT pipeline_runs (status RUNNING), commit.
  2. publish        ONE transaction: upsert policies and vehicles, insert new claims
                    (ON CONFLICT DO NOTHING), run the rules on every stored claim, write
                    triage_scores, the Gold tables and the check results, set the run
                    PUBLISHED. Any error rolls back all of it.
  3. fail_run       only after a failure: a NEW transaction sets the run FAILED and saves
                    the check results. It must be separate, because the failed
                    transaction's writes are rolled back.

"Current" data is defined only by a PUBLISHED run in PostgreSQL. Files of a failed run
may remain on disk; no atomicity across files and PostgreSQL is claimed (ADR-003).
"""

import json
from datetime import UTC
from pathlib import Path

import psycopg
import pyarrow.parquet as pq
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from pipelines import gold, quality

PIPELINE_ROLE = "claimpilot_pipeline"

CLAIM_INSERT = """
INSERT INTO claims (claim_id, policy_no, loss_date, reported_at, loss_type, description,
                    estimated_amount, injuries, third_party, police_report_no, circumstance,
                    source, run_id)
VALUES (%(claim_id)s, %(policy_no)s, %(loss_date)s, %(reported_at)s, %(loss_type)s,
        %(description)s, %(estimated_amount)s, %(injuries)s, %(third_party)s,
        %(police_report_no)s, %(circumstance)s, 'batch', %(run_id)s)
ON CONFLICT (claim_id) DO NOTHING
"""

POLICY_UPSERT = """
INSERT INTO policies (policy_no, start_date, end_date, cover_type, compulsory_excess,
                      voluntary_excess, young_driver_excess, driver_age)
VALUES (%(policy_no)s, %(start_date)s, %(end_date)s, %(cover_type)s, %(compulsory_excess)s,
        %(voluntary_excess)s, %(young_driver_excess)s, %(driver_age)s)
ON CONFLICT (policy_no) DO UPDATE SET
    start_date = EXCLUDED.start_date, end_date = EXCLUDED.end_date,
    cover_type = EXCLUDED.cover_type, compulsory_excess = EXCLUDED.compulsory_excess,
    voluntary_excess = EXCLUDED.voluntary_excess,
    young_driver_excess = EXCLUDED.young_driver_excess, driver_age = EXCLUDED.driver_age
"""

VEHICLE_UPSERT = """
INSERT INTO vehicles (policy_no, registration, make, model, year, value)
VALUES (%(policy_no)s, %(vehicle_reg)s, %(make)s, %(model)s, %(year)s, %(vehicle_value)s)
ON CONFLICT (registration) DO UPDATE SET
    policy_no = EXCLUDED.policy_no, make = EXCLUDED.make, model = EXCLUDED.model,
    year = EXCLUDED.year, value = EXCLUDED.value
"""


# The claims facts that the rules use, as stored. Compared with Silver to find claim IDs
# that arrive again with different facts.
CLAIM_FACTS = (
    "claim_id",
    "policy_no",
    "loss_date",
    "reported_at",
    "loss_type",
    "description",
    "estimated_amount",
    "injuries",
    "third_party",
    "police_report_no",
    "circumstance",
)
SELECT_CLAIMS = f"SELECT {', '.join(CLAIM_FACTS)} FROM claims"  # noqa: S608 - fixed names

# A policy has one vehicle in this data; if it was replaced, the newest row counts.
SELECT_POLICIES = """
SELECT DISTINCT ON (p.policy_no)
       p.policy_no, p.start_date, p.end_date, p.cover_type, p.compulsory_excess,
       p.voluntary_excess, p.young_driver_excess, p.driver_age,
       v.registration, v.make, v.model, v.value
FROM policies p LEFT JOIN vehicles v ON v.policy_no = p.policy_no
ORDER BY p.policy_no, v.id DESC
"""

TRIAGE_UPSERT = """
INSERT INTO triage_scores (claim_id, preliminary_route, score, score_points, indicators,
                           coverage_result, coverage_clause_ids, coverage_reason,
                           excess_applicable, rules_version, run_id)
VALUES (%(claim_id)s, %(preliminary_route)s, %(score)s, %(score_points)s, %(indicators)s,
        %(coverage_result)s, %(coverage_clause_ids)s, %(coverage_reason)s,
        %(excess_applicable)s, %(rules_version)s, %(run_id)s)
ON CONFLICT (claim_id) DO UPDATE SET
    preliminary_route = EXCLUDED.preliminary_route, score = EXCLUDED.score,
    score_points = EXCLUDED.score_points, indicators = EXCLUDED.indicators,
    coverage_result = EXCLUDED.coverage_result,
    coverage_clause_ids = EXCLUDED.coverage_clause_ids,
    coverage_reason = EXCLUDED.coverage_reason,
    excess_applicable = EXCLUDED.excess_applicable,
    rules_version = EXCLUDED.rules_version, run_id = EXCLUDED.run_id,
    computed_at = EXCLUDED.computed_at
"""

VIEW_UPSERT = """
INSERT INTO claims_triage_view (claim_id, policy_no, cover_type, policy_start, policy_end,
                                vehicle_registration, vehicle_make, vehicle_model,
                                vehicle_value, loss_type, loss_date, reported_at,
                                estimated_amount, coverage_result, preliminary_route, score,
                                indicator_codes, sla_due_at, rules_version, run_id)
VALUES (%(claim_id)s, %(policy_no)s, %(cover_type)s, %(policy_start)s, %(policy_end)s,
        %(vehicle_registration)s, %(vehicle_make)s, %(vehicle_model)s,
        %(vehicle_value)s, %(loss_type)s, %(loss_date)s, %(reported_at)s,
        %(estimated_amount)s, %(coverage_result)s, %(preliminary_route)s, %(score)s,
        %(indicator_codes)s, %(sla_due_at)s, %(rules_version)s, %(run_id)s)
ON CONFLICT (claim_id) DO UPDATE SET
    policy_no = EXCLUDED.policy_no, cover_type = EXCLUDED.cover_type,
    policy_start = EXCLUDED.policy_start, policy_end = EXCLUDED.policy_end,
    vehicle_registration = EXCLUDED.vehicle_registration,
    vehicle_make = EXCLUDED.vehicle_make, vehicle_model = EXCLUDED.vehicle_model,
    vehicle_value = EXCLUDED.vehicle_value, loss_type = EXCLUDED.loss_type,
    loss_date = EXCLUDED.loss_date, reported_at = EXCLUDED.reported_at,
    estimated_amount = EXCLUDED.estimated_amount, coverage_result = EXCLUDED.coverage_result,
    preliminary_route = EXCLUDED.preliminary_route, score = EXCLUDED.score,
    indicator_codes = EXCLUDED.indicator_codes, sla_due_at = EXCLUDED.sla_due_at,
    rules_version = EXCLUDED.rules_version, run_id = EXCLUDED.run_id,
    published_at = EXCLUDED.published_at
"""

METRICS_INSERT = """
INSERT INTO queue_metrics (metric_date, preliminary_route, loss_type, claim_count,
                           avg_estimate, indicator_rate, run_id)
SELECT (reported_at AT TIME ZONE 'UTC')::date, preliminary_route, loss_type, count(*),
       round(avg(estimated_amount), 2),
       round(avg((cardinality(indicator_codes) > 0)::int), 4), %s
FROM claims_triage_view
GROUP BY 1, 2, 3
"""

DQ_INSERT = """
INSERT INTO dq_results (run_id, check_name, layer, severity, passed, checked_count,
                        failed_count, sample_ids)
VALUES (%(run_id)s, %(check_name)s, %(layer)s, %(severity)s, %(passed)s, %(checked_count)s,
        %(failed_count)s, %(sample_ids)s)
"""


def connect(database_url: str) -> psycopg.Connection:
    """Connect and refuse to continue as any role but claimpilot_pipeline (ADR-009)."""
    conn = psycopg.connect(database_url)
    role, is_superuser = conn.execute(
        "SELECT current_user, rolsuper FROM pg_roles WHERE rolname = current_user"
    ).fetchone()
    conn.rollback()
    if role != PIPELINE_ROLE or is_superuser:
        conn.close()
        raise PermissionError(
            f"the pipeline must connect as {PIPELINE_ROLE}, not {role!r} (ADR-009); "
            "use the DATABASE_URL from .env.pipeline"
        )
    return conn


def start_run(conn: psycopg.Connection, run_id: str, params: dict, p_hash: str) -> None:
    with conn.transaction():
        conn.execute(
            "INSERT INTO pipeline_runs (run_id, params, params_hash, started_at, status)"
            " VALUES (%s, %s, %s, now(), 'RUNNING')",
            (run_id, json.dumps(params, sort_keys=True), p_hash),
        )


def fail_run(
    conn: psycopg.Connection, run_id: str, checks: list[quality.CheckResult] | None = None
) -> None:
    with conn.transaction():
        _save_checks(conn, run_id, checks or [])
        conn.execute(
            "UPDATE pipeline_runs SET status = 'FAILED', ended_at = now() WHERE run_id = %s",
            (run_id,),
        )


def _save_checks(conn: psycopg.Connection, run_id: str, checks: list[quality.CheckResult]) -> None:
    rows = [check.as_row() for check in checks]
    with conn.cursor() as cur:
        cur.executemany(
            DQ_INSERT,
            [{**row, "sample_ids": Jsonb(row["sample_ids"]), "run_id": run_id} for row in rows],
        )


def _orphan_safe(claim: dict, run_id: str) -> dict:
    """claims.policy_no is a FK, so an orphan's unknown number is published as NULL.
    The number as received stays in Bronze and in Silver (decided 5 Dec 2026)."""
    return {
        **claim,
        "policy_no": claim["policy_no"] if claim["policy_found"] else None,
        "run_id": run_id,
    }


def publish(
    conn: psycopg.Connection,
    run_id: str,
    silver_dir: Path,
    rows_bronze: int,
    checksums: dict,
    checks: list[quality.CheckResult],
) -> dict:
    """Publish the Silver Parquet files of this run and rebuild Gold, in one transaction.

    Reads the checksummed files on disk (not in-memory data), so what is published is
    exactly what the manifest describes. Returns counts for the run summary.
    Raises QualityGateError, and publishes nothing, if a claim is left without a route.
    """
    policies = pq.read_table(silver_dir / "policies.parquet").to_pylist()
    claims = [
        _orphan_safe(claim, run_id)
        for claim in pq.read_table(silver_dir / "claims.parquet").to_pylist()
    ]
    claim_ids = [claim["claim_id"] for claim in claims]

    with conn.transaction(), conn.cursor() as cur:
        cur.executemany(POLICY_UPSERT, policies)
        cur.executemany(VEHICLE_UPSERT, policies)
        count_present = "SELECT count(*) FROM claims WHERE claim_id = ANY(%s)"
        before = cur.execute(count_present, (claim_ids,)).fetchone()[0]
        cur.executemany(CLAIM_INSERT, claims)
        after = cur.execute(count_present, (claim_ids,)).fetchone()[0]

        # Gold describes the claims PostgreSQL holds, including online ones, not the file.
        stored = _stored_claims(conn)
        gold_rows = gold.build_all(list(stored.values()), _stored_policies(conn))
        _write_gold(cur, run_id, gold_rows)

        changed = [c["claim_id"] for c in claims if _facts(c) != _facts(stored[c["claim_id"]])]
        checks = quality.add_changed_claims(checks, changed)
        route_check = _one_route_check(conn)
        if not route_check.passed:
            raise quality.QualityGateError(route_check)
        _save_checks(conn, run_id, [*checks, route_check])

        gold_hash = gold.content_hash(gold_rows)
        cur.execute(
            "UPDATE pipeline_runs SET status = 'PUBLISHED', ended_at = now(),"
            " rows_bronze = %s, rows_silver = %s, rows_gold = %s, checksums = %s"
            " WHERE run_id = %s",
            (
                rows_bronze,
                len(claims),
                len(gold_rows),
                Jsonb({**checksums, "gold": {"content": gold_hash}}),
                run_id,
            ),
        )
    routes = [row.triage["preliminary_route"] for row in gold_rows]
    return {
        "policies_upserted": len(policies),
        "claims_in_silver": len(claims),
        "claims_inserted": after - before,
        "claims_already_present": len(claims) - (after - before),
        "claims_changed_and_ignored": len(changed),
        "orphan_claims": sum(1 for claim in claims if claim["policy_no"] is None),
        "claims_in_gold": len(gold_rows),
        "routes": {route: routes.count(route) for route in sorted(set(routes))},
        "checks_failed": {
            check.check_name: len(check.failed_ids) for check in checks if not check.passed
        },
    }


def _facts(claim: dict) -> dict:
    return {name: claim[name] for name in CLAIM_FACTS}


def _stored_claims(conn: psycopg.Connection) -> dict[str, dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        rows = cur.execute(SELECT_CLAIMS).fetchall()
    for row in rows:  # PostgreSQL answers in the session's time zone
        row["reported_at"] = row["reported_at"].astimezone(UTC)
    return {row["claim_id"]: row for row in rows}


def _stored_policies(conn: psycopg.Connection) -> dict[str, dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        return {row["policy_no"]: row for row in cur.execute(SELECT_POLICIES).fetchall()}


def _write_gold(cur: psycopg.Cursor, run_id: str, rows: list[gold.GoldRows]) -> None:
    cur.executemany(
        TRIAGE_UPSERT,
        [
            {
                **row.triage,
                "score_points": Jsonb(row.triage["score_points"]),
                "indicators": Jsonb(row.triage["indicators"]),
                "run_id": run_id,
            }
            for row in rows
        ],
    )
    cur.executemany(VIEW_UPSERT, [{**row.view, "run_id": run_id} for row in rows])
    cur.execute("DELETE FROM queue_metrics")
    cur.execute(METRICS_INSERT, (run_id,))


def _one_route_check(conn: psycopg.Connection) -> quality.CheckResult:
    """Asked of the database itself: a claim passes only with a row in both tables that
    agree on the route. The primary keys already rule out a second row."""
    total = conn.execute("SELECT count(claim_id) FROM claims").fetchone()[0]
    missing = conn.execute(
        "SELECT c.claim_id FROM claims c LEFT JOIN triage_scores t USING (claim_id)"
        " LEFT JOIN claims_triage_view g USING (claim_id)"
        " WHERE t.preliminary_route IS NULL OR g.preliminary_route IS NULL"
        " OR t.preliminary_route <> g.preliminary_route"
    ).fetchall()
    return quality.one_route_check(total, [row[0] for row in missing])
