"""Least-privilege grants and audit protection (ADR-009, ER-F, D3).

Every forbidden action is attempted for real and must fail with PostgreSQL's
insufficient_privilege error (SQLSTATE 42501). Allowed actions are tested too, so the
grants are shown to be narrow rather than simply "deny everything".
"""

import psycopg
import pytest
from psycopg.errors import InsufficientPrivilege

pytestmark = pytest.mark.db

POLICY = "POL-T-0001"
CLAIM = "CLM-T-0001"


@pytest.fixture(scope="module", autouse=True)
def seed(test_db) -> None:
    """Committed reference rows, inserted as the owner (as the seed script will)."""
    with test_db.connect("claimpilot_owner") as owner:
        owner.execute(
            "INSERT INTO users (username, password_hash, role) VALUES"
            " ('t_handler', 'x', 'handler') ON CONFLICT DO NOTHING"
        )
        owner.execute(
            "INSERT INTO policies (policy_no, start_date, end_date, cover_type,"
            " compulsory_excess, driver_age) VALUES (%s, '2026-01-01', '2026-12-31',"
            " 'COMP', 250, 40) ON CONFLICT DO NOTHING",
            (POLICY,),
        )
        owner.execute(
            "INSERT INTO claims (claim_id, policy_no, loss_date, reported_at, loss_type,"
            " description, estimated_amount, source) VALUES (%s, %s, '2026-06-01',"
            " '2026-06-02T10:00:00Z', 'collision', 'rear-ended at junction', 1200, 'batch')"
            " ON CONFLICT DO NOTHING",
            (CLAIM, POLICY),
        )
        owner.execute(
            "INSERT INTO audit_log (actor_type, action, entity_type, entity_id)"
            " VALUES ('system', 'SEED', 'claim', %s)",
            (CLAIM,),
        )


def assert_denied(conn: psycopg.Connection, sql: str) -> str:
    with pytest.raises(InsufficientPrivilege) as error:
        conn.execute(sql)
    conn.rollback()
    return str(error.value)


# --- claimpilot_app: FastAPI runtime ------------------------------------------------

APP_FORBIDDEN = {
    "alter table": "ALTER TABLE claims ADD COLUMN sneaky integer",
    "create table": "CREATE TABLE app_made (id integer)",
    "create function": "CREATE FUNCTION f() RETURNS int LANGUAGE sql AS 'SELECT 1'",
    "drop table": "DROP TABLE claims",
    "change owner": "ALTER TABLE claims OWNER TO claimpilot_app",
    "disable audit trigger": "ALTER TABLE audit_log DISABLE TRIGGER audit_log_no_update_delete",
    "skip triggers": "SET session_replication_role = replica",
    "update audit": "UPDATE audit_log SET action = 'TAMPERED'",
    "delete audit": "DELETE FROM audit_log",
    "truncate audit": "TRUNCATE audit_log",
    "delete claims": "DELETE FROM claims",
    "truncate claims": "TRUNCATE claims",
    "update intake loss_date": "UPDATE claims SET loss_date = loss_date",
    "update intake amount": "UPDATE claims SET estimated_amount = 0",
    "create user": "INSERT INTO users (username, password_hash, role) VALUES ('x','x','handler')",
    "promote user": "UPDATE users SET role = 'team_leader'",
    "write policies": "UPDATE policies SET driver_age = 18",
    "write pipeline runs": "DELETE FROM pipeline_runs",
    "update intake circumstance": "UPDATE claims SET circumstance = 'racing'",
    "delete triage scores": "DELETE FROM triage_scores",
    "delete gold": "DELETE FROM claims_triage_view",
    "write queue metrics": "DELETE FROM queue_metrics",
    "reset claim numbers": "SELECT setval('online_claim_number', 1)",
    "write check results": "UPDATE dq_results SET passed = true",
    "change a clause": "UPDATE chunks SET content = 'Everything is covered.'",
    "delete clauses": "DELETE FROM chunks",
    "add a clause": "INSERT INTO chunks (doc_id) VALUES ('x')",
    "change a proposal": "UPDATE recommendations SET action = 'SETTLEMENT_OFFER'",
    "change a cited clause": "UPDATE recommendations SET citations = '[1]'",
    "delete recommendations": "DELETE FROM recommendations",
    "change a step": "UPDATE agent_steps SET output = '{}'",
    "delete steps": "DELETE FROM agent_steps",
    "move a run to another claim": "UPDATE agent_runs SET claim_id = claim_id",
    "delete runs": "DELETE FROM agent_runs",
    "change photo details": "UPDATE claim_photos SET caption = 'x'",
    "delete photo details": "DELETE FROM claim_photos",
    "add a repairer": "INSERT INTO repairers VALUES (99, 'x', 'GLASS', '{}', 1)",
    "change repairers": "UPDATE repairers SET start_in_days = 0",
    "delete repairers": "DELETE FROM repairers",
}


@pytest.mark.parametrize("sql", APP_FORBIDDEN.values(), ids=APP_FORBIDDEN.keys())
def test_app_forbidden(conn_as, sql: str) -> None:
    assert_denied(conn_as("claimpilot_app"), sql)


APP_READS = (
    *("users", "policies", "vehicles", "claims", "pipeline_runs", "audit_log"),
    *("triage_scores", "claims_triage_view", "queue_metrics", "dq_results"),
    *("chunks", "agent_runs", "agent_steps", "recommendations", "claim_photos"),
    "repairers",
)


def test_app_reads_every_table(conn_as) -> None:
    app = conn_as("claimpilot_app")
    for table in APP_READS:
        app.execute(f"SELECT count(*) FROM {table}").fetchone()  # noqa: S608 - fixed names


def test_app_inserts_fnol_claim_and_updates_workflow_columns(conn_as) -> None:
    app = conn_as("claimpilot_app")
    user_id = app.execute("SELECT id FROM users WHERE username = 't_handler'").fetchone()[0]
    app.execute(
        "INSERT INTO claims (claim_id, policy_no, loss_date, reported_at, loss_type,"
        " description, estimated_amount, source) VALUES ('CLM-T-API', %s, '2026-06-03',"
        " now(), 'windscreen', 'chip', 150, 'api')",
        (POLICY,),
    )
    app.execute(
        "UPDATE claims SET status = 'UNDER_TRIAGE', updated_by = %s, updated_at = now(),"
        " version = version + 1 WHERE claim_id = %s",
        (user_id, CLAIM),
    )
    status = app.execute("SELECT status FROM claims WHERE claim_id = %s", (CLAIM,)).fetchone()
    assert status == ("UNDER_TRIAGE",)


def test_app_appends_and_reads_audit(conn_as) -> None:
    app = conn_as("claimpilot_app")
    app.execute(
        "INSERT INTO audit_log (actor_type, action, entity_type, entity_id)"
        " VALUES ('system', 'TEST', 'claim', %s)",
        (CLAIM,),
    )
    count = app.execute("SELECT count(*) FROM audit_log WHERE action = 'TEST'").fetchone()
    assert count == (1,)


# --- claimpilot_pipeline: batch CLI --------------------------------------------------

PIPELINE_FORBIDDEN = {
    "take a claim number": "SELECT nextval('online_claim_number')",
    "read users": "SELECT * FROM users",
    "read audit": "SELECT * FROM audit_log",
    "write audit": "INSERT INTO audit_log (actor_type, action, entity_type, entity_id)"
    " VALUES ('system', 'X', 'claim', 'X')",
    "read workflow column": "SELECT status FROM claims",
    "insert workflow column": "INSERT INTO claims (claim_id, loss_date, reported_at, loss_type,"
    " description, estimated_amount, source, status) VALUES ('CLM-X', '2026-01-02', now(),"
    " 'theft', 'x', 1, 'batch', 'DISPOSITIONED')",
    "update claims": "UPDATE claims SET description = 'changed'",
    "delete claims": "DELETE FROM claims",
    "delete policies": "DELETE FROM policies",
    "delete triage scores": "DELETE FROM triage_scores",
    "rewrite check results": "UPDATE dq_results SET passed = true",
    "delete check results": "DELETE FROM dq_results",
    "truncate policies": "TRUNCATE policies",
    "truncate clauses": "TRUNCATE chunks",
    "create table": "CREATE TABLE pipe_made (id integer)",
    "alter table": "ALTER TABLE policies ADD COLUMN sneaky integer",
    "read recommendations": "SELECT * FROM recommendations",
    "add a recommendation": "INSERT INTO recommendations (claim_id) VALUES ('x')",
    "read runs": "SELECT * FROM agent_runs",
    "read steps": "SELECT * FROM agent_steps",
    "read photo details": "SELECT * FROM claim_photos",
    "read repairers": "SELECT * FROM repairers",
    "add photo details": "INSERT INTO claim_photos (claim_id) VALUES ('x')",
    "set the deciding recommendation": "UPDATE claims SET decided_recommendation_id = 1",
}


@pytest.mark.parametrize("sql", PIPELINE_FORBIDDEN.values(), ids=PIPELINE_FORBIDDEN.keys())
def test_pipeline_forbidden(conn_as, sql: str) -> None:
    assert_denied(conn_as("claimpilot_pipeline"), sql)


def test_pipeline_writes_reference_data_and_run_log(conn_as) -> None:
    pipe = conn_as("claimpilot_pipeline")
    pipe.execute(
        "INSERT INTO policies (policy_no, start_date, end_date, cover_type, compulsory_excess,"
        " driver_age) VALUES ('POL-T-PIPE', '2026-01-01', '2026-12-31', 'TPO', 300, 30)"
    )
    pipe.execute("UPDATE policies SET voluntary_excess = 100 WHERE policy_no = 'POL-T-PIPE'")
    pipe.execute(
        "INSERT INTO vehicles (policy_no, registration, make, model, year, value)"
        " VALUES ('POL-T-PIPE', 'AB12 CDE', 'Ford', 'Fiesta', 2019, 9000)"
    )
    pipe.execute(
        "INSERT INTO pipeline_runs (run_id, params, params_hash, started_at, status)"
        " VALUES (gen_random_uuid(), '{}', 'h', now(), 'RUNNING')"
    )


def test_pipeline_reads_intake_columns(conn_as) -> None:
    row = (
        conn_as("claimpilot_pipeline")
        .execute("SELECT claim_id, loss_type FROM claims WHERE claim_id = %s", (CLAIM,))
        .fetchone()
    )
    assert row == (CLAIM, "collision")


def _recommendation(app: psycopg.Connection, claim_id: str) -> int:
    run_id = app.execute(
        "INSERT INTO agent_runs (claim_id, started_by, model_name, status, ended_at)"
        " SELECT %s, id, 'test-model', 'COMPLETED', now() FROM users"
        " WHERE username = 't_handler' RETURNING id",
        (claim_id,),
    ).fetchone()[0]
    return app.execute(
        "INSERT INTO recommendations (claim_id, agent_run_id, action, coverage_result,"
        " coverage_statement, reason, citations, next_steps, warnings) VALUES (%s, %s,"
        " 'REFER_SIU', 'REFER', 'x', 'x', '[{}]', '[]', '[]') RETURNING id",
        (claim_id, run_id),
    ).fetchone()[0]


def test_pipeline_rerun_never_overwrites_a_human_decision(test_db) -> None:
    """D3: a claim the backend has moved on stays as the backend left it after a re-run."""
    insert_intake = (
        "INSERT INTO claims (claim_id, policy_no, loss_date, reported_at, loss_type,"
        " description, estimated_amount, source) VALUES ('CLM-T-RERUN', %s, '2026-07-01',"
        " '2026-07-01T09:00:00Z', 'theft', 'stolen from drive', 8000, 'batch')"
        " ON CONFLICT DO NOTHING"
    )
    with test_db.connect("claimpilot_pipeline") as pipe:
        pipe.execute(insert_intake, (POLICY,))
    with test_db.connect("claimpilot_app") as app:
        recommendation_id = _recommendation(app, "CLM-T-RERUN")
        app.execute(
            "UPDATE claims SET status = 'DISPOSITIONED', disposition = 'SIU_REFERRAL',"
            " decided_recommendation_id = %s, version = version + 1"
            " WHERE claim_id = 'CLM-T-RERUN'",
            (recommendation_id,),
        )
    with test_db.connect("claimpilot_pipeline") as pipe:  # the batch runs again
        pipe.execute(insert_intake, (POLICY,))
    with test_db.connect("claimpilot_app") as app:
        row = app.execute(
            "SELECT status, disposition, version FROM claims WHERE claim_id = 'CLM-T-RERUN'"
        ).fetchone()
    assert row == ("DISPOSITIONED", "SIU_REFERRAL", 2)


# --- claimpilot_owner: the trigger still guards audit history ------------------------


@pytest.mark.parametrize(
    "sql",
    ["UPDATE audit_log SET action = 'TAMPERED'", "DELETE FROM audit_log", "TRUNCATE audit_log"],
    ids=["update", "delete", "truncate"],
)
def test_owner_cannot_change_audit_history(conn_as, sql: str) -> None:
    message = assert_denied(conn_as("claimpilot_owner"), sql)
    assert "append-only" in message


# --- column-level grants match the migration's column lists ---------------------------


def _migration(name: str):
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / f"backend/migrations/versions/{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _column_privileges(
    conn: psycopg.Connection, role: str, privilege: str, table: str = "claims"
) -> set[str]:
    rows = conn.execute(
        "SELECT column_name FROM information_schema.column_privileges WHERE grantee = %s"
        " AND privilege_type = %s AND table_name = %s",
        (role, privilege, table),
    )
    return {row[0] for row in rows.fetchall()}


def test_column_grants_on_claims_match_the_migration(conn_as) -> None:
    baseline = _migration("0001_m1_baseline")
    admin = conn_as("admin")
    intake = {
        *baseline.CLAIMS_INTAKE_COLUMNS,
        *_migration("0002_m2_gold").ADDED_INTAKE_COLUMNS,
    }
    decisions = _migration("0005_m6_recommendations")
    workflow = {*baseline.CLAIMS_WORKFLOW_COLUMNS, *decisions.ADDED_WORKFLOW_COLUMNS}
    assert not intake & workflow
    assert _column_privileges(admin, "claimpilot_pipeline", "INSERT") == intake
    assert _column_privileges(admin, "claimpilot_pipeline", "SELECT") == intake
    assert _column_privileges(admin, "claimpilot_pipeline", "UPDATE") == set()
    assert _column_privileges(admin, "claimpilot_app", "UPDATE") == workflow


def test_the_app_can_change_only_the_decision_and_the_result_of_a_run(conn_as) -> None:
    migration, admin = _migration("0005_m6_recommendations"), conn_as("admin")
    for table, columns in (
        ("recommendations", migration.DECISION_COLUMNS),
        ("agent_runs", migration.RUN_RESULT_COLUMNS),
        ("agent_steps", ()),
    ):
        assert _column_privileges(admin, "claimpilot_app", "UPDATE", table) == set(columns)


# --- rules that hold even if the backend has a bug ------------------------------------

BROKEN_WRITES = {
    "a decision without a recommendation": "UPDATE claims SET status = 'DISPOSITIONED',"
    " disposition = 'FAST_TRACK' WHERE claim_id = 'CLM-T-0001'",
    "an offer on an open claim": "UPDATE claims SET settlement_offer_amount = 1"
    " WHERE claim_id = 'CLM-T-0001'",
    "an approval without a person": "UPDATE recommendations SET status = 'APPROVED',"
    " final_action = action, decided_at = now()",
    "an approval of another action": "UPDATE recommendations SET status = 'APPROVED',"
    " final_action = 'REQUEST_INFO', decided_at = now(), decided_by = 1",
    "a rejection without a reason": "UPDATE recommendations SET status = 'REJECTED',"
    " decided_at = now(), decided_by = 1",
    "an override without a reason": "UPDATE recommendations SET status = 'OVERRIDDEN',"
    " final_action = 'REQUEST_INFO', decided_at = now(), decided_by = 1",
    "an offer without an amount": "UPDATE recommendations SET status = 'OVERRIDDEN',"
    " final_action = 'SETTLEMENT_OFFER', final_route = 'STANDARD', decision_reason = 'x',"
    " decided_at = now(), decided_by = 1",
}


@pytest.mark.parametrize("sql", BROKEN_WRITES.values(), ids=BROKEN_WRITES.keys())
def test_the_database_refuses_an_incomplete_decision(conn_as, sql: str) -> None:
    app = conn_as("claimpilot_app")
    _recommendation(app, CLAIM)
    with pytest.raises(psycopg.errors.CheckViolation):
        app.execute(sql)


def test_one_active_run_and_one_waiting_proposal_per_claim(conn_as) -> None:
    app = conn_as("claimpilot_app")
    _recommendation(app, CLAIM)
    with pytest.raises(psycopg.errors.UniqueViolation, match="one_pending"), app.transaction():
        _recommendation(app, CLAIM)
    start = (
        "INSERT INTO agent_runs (claim_id, started_by, model_name)"
        " SELECT %s, id, 'test-model' FROM users WHERE username = 't_handler'"
    )
    app.execute(start, (CLAIM,))
    with pytest.raises(psycopg.errors.UniqueViolation, match="one_active"):
        app.execute(start, (CLAIM,))
