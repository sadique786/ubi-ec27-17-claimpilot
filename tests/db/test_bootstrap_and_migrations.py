"""The init script and the Alembic baseline create exactly what ADR-009 describes."""

import pytest

pytestmark = pytest.mark.db

TABLES = {
    *("users", "policies", "vehicles", "claims", "pipeline_runs", "audit_log"),  # 0001
    *("triage_scores", "claims_triage_view", "queue_metrics", "dq_results"),  # 0002
    "chunks",  # 0004
    *("agent_runs", "agent_steps", "recommendations"),  # 0005
    "claim_photos",  # 0006
    "repairers",  # 0007
}


def test_roles_exist_without_elevated_attributes(conn_as) -> None:
    rows = (
        conn_as("admin")
        .execute(
            "SELECT rolname, rolcanlogin, rolsuper, rolcreatedb, rolcreaterole,"
            " rolreplication, rolbypassrls FROM pg_roles WHERE rolname LIKE 'claimpilot_%'"
        )
        .fetchall()
    )
    assert {row[0] for row in rows} == {
        "claimpilot_owner",
        "claimpilot_app",
        "claimpilot_pipeline",
    }
    for name, can_login, *elevated in rows:
        assert can_login, name
        assert not any(elevated), f"{name} has an elevated attribute"


def test_pgvector_extension_is_installed(conn_as) -> None:
    version = (
        conn_as("claimpilot_app").execute(
            "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
        )
    ).fetchone()
    assert version is not None


def test_only_owner_may_create_in_public_schema(conn_as) -> None:
    check = conn_as("admin").execute(
        "SELECT r, has_schema_privilege(r, 'public', 'CREATE') FROM unnest(ARRAY["
        "'claimpilot_owner', 'claimpilot_app', 'claimpilot_pipeline']) AS r"
    )
    assert dict(check.fetchall()) == {
        "claimpilot_owner": True,
        "claimpilot_app": False,
        "claimpilot_pipeline": False,
    }


def test_public_has_no_database_privileges(conn_as) -> None:
    # REVOKE ALL ON DATABASE ... FROM PUBLIC: only the three roles were granted CONNECT.
    acl = conn_as("admin").execute(
        "SELECT datacl::text FROM pg_database WHERE datname = current_database()"
    )
    entries = acl.fetchone()[0].strip("{}").split(",")
    assert not [entry for entry in entries if entry.startswith("=")], entries


def test_init_script_is_idempotent(test_db) -> None:
    rerun = test_db.run_init_script()
    assert rerun.returncode == 0, rerun.stderr


def test_every_table_is_owned_by_claimpilot_owner(conn_as) -> None:
    owners = conn_as("admin").execute(
        "SELECT tablename, tableowner FROM pg_tables WHERE schemaname = 'public'"
    )
    tables = dict(owners.fetchall())
    assert set(tables) == TABLES | {"alembic_version"}
    assert set(tables.values()) == {"claimpilot_owner"}


def test_every_filter_column_of_the_queue_has_an_index(conn_as) -> None:
    """The first column counts: an index on (a, b) does not help a filter on b alone."""
    indexed = conn_as("admin").execute(
        "SELECT i.indrelid::regclass::text, a.attname FROM pg_index i"
        " JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = i.indkey[0]"
    )
    assert {
        ("claims", "status"),
        ("claims", "disposition"),
        ("claims_triage_view", "preliminary_route"),
        ("claims_triage_view", "loss_type"),
        ("claims_triage_view", "cover_type"),
    } <= set(indexed.fetchall())


def test_audit_trigger_function_is_hardened(conn_as) -> None:
    row = (
        conn_as("admin")
        .execute(
            "SELECT pg_get_userbyid(proowner), prosecdef, proconfig,"
            " has_function_privilege('claimpilot_app', oid, 'EXECUTE')"
            " FROM pg_proc WHERE proname = 'audit_log_reject_change'"
        )
        .fetchone()
    )
    owner, security_definer, config, app_can_execute = row
    assert owner == "claimpilot_owner"
    assert security_definer is False
    assert config == ["search_path=pg_catalog, public"]
    assert app_can_execute is False


@pytest.mark.parametrize("role", ["admin", "claimpilot_app", "claimpilot_pipeline"])
def test_migrations_refuse_any_role_but_owner(test_db, role: str) -> None:
    result = test_db.alembic("current", role=role)
    assert result.returncode != 0
    assert "Migrations must run as claimpilot_owner" in result.stderr


def test_downgrade_then_upgrade_round_trip(test_db, conn_as) -> None:
    down = test_db.alembic("downgrade", "base")
    assert down.returncode == 0, down.stderr
    left = conn_as("admin").execute(
        "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
        " AND tablename <> 'alembic_version'"
    )
    assert left.fetchall() == []

    up = test_db.alembic("upgrade", "head")
    assert up.returncode == 0, up.stderr
    current = test_db.alembic("current")
    assert "0007 (head)" in current.stdout
