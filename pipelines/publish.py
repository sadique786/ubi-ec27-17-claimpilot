"""Publish Silver to PostgreSQL as claimpilot_pipeline, and keep the run log.

Three separate transactions, so a failure is always recorded (decided 5 Dec 2026):
  1. start_run      INSERT pipeline_runs (status RUNNING), commit.
  2. publish_silver ONE transaction: upsert policies and vehicles, insert claims intake
                    columns (ON CONFLICT DO NOTHING), set the run PUBLISHED. Any error
                    rolls back everything in it, so PostgreSQL is left unchanged.
  3. fail_run       only after a failure: a NEW transaction sets the run FAILED. It must
                    be separate, because the failed transaction's writes are rolled back.

"Current" data is defined only by a PUBLISHED run in PostgreSQL. Files of a failed run
may remain on disk; no atomicity across files and PostgreSQL is claimed (ADR-003).
"""

import json
from pathlib import Path

import psycopg
import pyarrow.parquet as pq

PIPELINE_ROLE = "claimpilot_pipeline"

CLAIM_INSERT = """
INSERT INTO claims (claim_id, policy_no, loss_date, reported_at, loss_type, description,
                    estimated_amount, injuries, third_party, police_report_no, source, run_id)
VALUES (%(claim_id)s, %(policy_no)s, %(loss_date)s, %(reported_at)s, %(loss_type)s,
        %(description)s, %(estimated_amount)s, %(injuries)s, %(third_party)s,
        %(police_report_no)s, 'batch', %(run_id)s)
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


def fail_run(conn: psycopg.Connection, run_id: str) -> None:
    with conn.transaction():
        conn.execute(
            "UPDATE pipeline_runs SET status = 'FAILED', ended_at = now() WHERE run_id = %s",
            (run_id,),
        )


def _orphan_safe(claim: dict, run_id: str) -> dict:
    """claims.policy_no is a FK, so an orphan's unknown number is published as NULL.
    The number as received stays in Bronze and in Silver (decided 5 Dec 2026)."""
    return {
        **claim,
        "policy_no": claim["policy_no"] if claim["policy_found"] else None,
        "run_id": run_id,
    }


def publish_silver(
    conn: psycopg.Connection,
    run_id: str,
    silver_dir: Path,
    rows_bronze: int,
    checksums: dict,
) -> dict:
    """Publish the Silver Parquet files of this run in one transaction.

    Reads the checksummed files on disk (not in-memory data), so what is published is
    exactly what the manifest describes. Returns counts for the run summary.
    """
    policies = pq.read_table(silver_dir / "policies.parquet").to_pylist()
    claims = [
        _orphan_safe(claim, run_id)
        for claim in pq.read_table(silver_dir / "claims.parquet").to_pylist()
    ]
    claim_ids = [claim["claim_id"] for claim in claims]

    with conn.transaction():
        with conn.cursor() as cur:
            cur.executemany(POLICY_UPSERT, policies)
            cur.executemany(VEHICLE_UPSERT, policies)
            before = cur.execute(
                "SELECT count(*) FROM claims WHERE claim_id = ANY(%s)", (claim_ids,)
            ).fetchone()[0]
            cur.executemany(CLAIM_INSERT, claims)
            after = cur.execute(
                "SELECT count(*) FROM claims WHERE claim_id = ANY(%s)", (claim_ids,)
            ).fetchone()[0]
            cur.execute(
                "UPDATE pipeline_runs SET status = 'PUBLISHED', ended_at = now(),"
                " rows_bronze = %s, rows_silver = %s, checksums = %s WHERE run_id = %s",
                (rows_bronze, len(claims), json.dumps(checksums, sort_keys=True), run_id),
            )
    return {
        "policies_upserted": len(policies),
        "claims_in_silver": len(claims),
        "claims_inserted": after - before,
        "claims_already_present": len(claims) - (after - before),
        "orphan_claims": sum(1 for claim in claims if claim["policy_no"] is None),
    }
