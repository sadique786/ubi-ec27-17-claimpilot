"""Fixtures for tests that need a real PostgreSQL 16 + pgvector server.

These tests are skipped unless CLAIMPILOT_TEST_ADMIN_URL points at a superuser on a
DISPOSABLE server (a local container or the CI service), for example:
    CLAIMPILOT_TEST_ADMIN_URL=postgresql://postgres:postgres@localhost:5432/postgres

The session fixture then reproduces exactly what `docker compose up` will do:
1. (re)create the database `claimpilot_test`;
2. run infra/postgres/init/01-roles.sh as the superuser (roles, pgvector, base privileges);
3. run `alembic upgrade head` as claimpilot_owner.
Role passwords are random per test session and never written to disk.
"""

import os
import secrets
import shutil
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict
from sqlalchemy.engine import URL

ROOT = Path(__file__).resolve().parents[1]
INIT_SCRIPT = ROOT / "infra" / "postgres" / "init" / "01-roles.sh"
ALEMBIC_INI = ROOT / "backend" / "alembic.ini"
TEST_DB = "claimpilot_test"
ROLES = ("claimpilot_owner", "claimpilot_app", "claimpilot_pipeline")


@dataclass(frozen=True)
class TestDatabase:
    host: str
    port: int
    admin_user: str
    admin_password: str
    passwords: dict[str, str]

    def connect(self, role: str, dbname: str = TEST_DB) -> psycopg.Connection:
        if role == "admin":
            user, password = self.admin_user, self.admin_password
        else:
            user, password = role, self.passwords[role]
        return psycopg.connect(
            host=self.host, port=self.port, user=user, password=password, dbname=dbname
        )

    def sqlalchemy_url(self, role: str) -> str:
        password = self.admin_password if role == "admin" else self.passwords[role]
        user = self.admin_user if role == "admin" else role
        url = URL.create(
            "postgresql+psycopg",
            username=user,
            password=password,
            host=self.host,
            port=self.port,
            database=TEST_DB,
        )
        return url.render_as_string(hide_password=False)

    def init_env(self) -> dict[str, str]:
        return {
            **os.environ,
            "PGHOST": self.host,
            "PGPORT": str(self.port),
            "PGPASSWORD": self.admin_password,
            "POSTGRES_USER": self.admin_user,
            "POSTGRES_DB": TEST_DB,
            "CLAIMPILOT_OWNER_PASSWORD": self.passwords["claimpilot_owner"],
            "CLAIMPILOT_APP_PASSWORD": self.passwords["claimpilot_app"],
            "CLAIMPILOT_PIPELINE_PASSWORD": self.passwords["claimpilot_pipeline"],
        }

    def run_init_script(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run(  # noqa: S603 - fixed script path, no user input
            ["bash", str(INIT_SCRIPT)],  # noqa: S607
            env=self.init_env(),
            capture_output=True,
            text=True,
            check=False,
        )

    def alembic(self, *args: str, role: str = "claimpilot_owner") -> subprocess.CompletedProcess:
        return subprocess.run(  # noqa: S603 - fixed arguments, no user input
            [sys.executable, "-m", "alembic", "-c", str(ALEMBIC_INI), *args],
            env={**os.environ, "DATABASE_URL": self.sqlalchemy_url(role)},
            capture_output=True,
            text=True,
            check=False,
        )


def _skip_or_fail(reason: str) -> NoReturn:
    # Locally a missing database only skips the DB tests. CI sets
    # CLAIMPILOT_REQUIRE_DB_TESTS=1 so they can never be skipped silently there.
    if os.environ.get("CLAIMPILOT_REQUIRE_DB_TESTS") == "1":
        pytest.fail(f"database tests are required here: {reason}")
    pytest.skip(reason)


def _admin_settings() -> dict[str, str]:
    url = os.environ.get("CLAIMPILOT_TEST_ADMIN_URL")
    if not url:
        _skip_or_fail("CLAIMPILOT_TEST_ADMIN_URL not set: database tests skipped")
    if shutil.which("psql") is None:
        _skip_or_fail("psql not installed: needed to run the init script")
    return conninfo_to_dict(url)


@pytest.fixture(scope="session")
def test_db() -> Iterator[TestDatabase]:
    settings = _admin_settings()
    db = TestDatabase(
        host=settings.get("host", "localhost"),
        port=int(settings.get("port", 5432)),
        admin_user=settings.get("user", "postgres"),
        admin_password=settings.get("password", ""),
        passwords={role: secrets.token_urlsafe(24) for role in ROLES},
    )
    with db.connect("admin", dbname=settings.get("dbname", "postgres")) as admin:
        admin.autocommit = True
        admin.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {TEST_DB}")

    init = db.run_init_script()
    assert init.returncode == 0, init.stderr
    migrate = db.alembic("upgrade", "head")
    assert migrate.returncode == 0, migrate.stderr
    yield db


@pytest.fixture
def conn_as(test_db: TestDatabase) -> Iterator:
    """Open connections as a given role; every connection is rolled back and closed."""
    opened: list[psycopg.Connection] = []

    def _open(role: str) -> psycopg.Connection:
        connection = test_db.connect(role)
        opened.append(connection)
        return connection

    yield _open
    for connection in opened:
        connection.rollback()
        connection.close()
