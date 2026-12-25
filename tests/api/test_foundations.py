"""M3.1: commit before the response, JSON logs, database error mapping, role check, Swagger."""

import json
import logging
import os
import socket
import subprocess
import sys
import time

import httpx
import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.api.deps import SessionDep, require_role
from backend.app.db.session import create_db_engine
from backend.app.logs import JsonFormatter
from backend.app.main import create_app
from tests.api.conftest import login

pytestmark = pytest.mark.db

SECRET_TEXT = "the driver's private description"


@pytest.fixture
def probe(settings) -> TestClient:
    """The real app plus routes that write, fail and need a role."""
    app = create_app(settings)

    @app.post("/probe/write")
    def write(session: SessionDep):
        session.execute(text("SELECT 1"))
        return {"saved": True}

    @app.post("/probe/sql")
    def run_sql(session: SessionDep, case: str):
        session.execute(text(CASES[case][0]), {"text": SECRET_TEXT})

    @app.post("/probe/null-character")
    def null_character(session: SessionDep):
        session.execute(text("SELECT :value"), {"value": f"{SECRET_TEXT}\x00"})

    @app.get("/probe/items/{item}/detail")
    def item_detail(item: str):
        return {}

    @app.get("/probe/leader", dependencies=[Depends(require_role("team_leader"))])
    def leader_only():
        return {"allowed": True}

    return TestClient(app, raise_server_exceptions=False)


CLAIM_INSERT = (
    "INSERT INTO claims (claim_id, policy_no, loss_date, reported_at, loss_type, description,"
    " estimated_amount, source) "
)
DUPLICATE_CLAIM = """
INSERT INTO claims (claim_id, policy_no, loss_date, reported_at, loss_type, description,
                    estimated_amount, source)
SELECT claim_id, policy_no, loss_date, reported_at, loss_type, :text, estimated_amount, source
FROM claims LIMIT 1
"""
CASES = {
    "unique": (
        DUPLICATE_CLAIM,
        409,
        "CONFLICT",
    ),
    "foreign key": (
        CLAIM_INSERT + "VALUES ('CLM-X', 'POL-NONE', '2026-01-01', now(), 'fire', :text, 1, 'api')",
        409,
        "CONFLICT",
    ),
    "check": (
        CLAIM_INSERT + "VALUES ('CLM-X', NULL, '2026-01-01', now(), 'meteor', :text, 1, 'api')",
        422,
        "VALIDATION_ERROR",
    ),
    "bad value": ("SELECT CAST(:text AS date)", 422, "VALIDATION_ERROR"),
    "no permission": ("DELETE FROM claims WHERE description = :text", 500, "INTERNAL_ERROR"),
}


def json_lines(caplog) -> list[dict]:
    formatter = JsonFormatter()
    return [json.loads(formatter.format(record)) for record in caplog.records]


# --- commit before the response -----------------------------------------------------


def test_a_failed_commit_is_an_error_not_a_success(probe, monkeypatch) -> None:
    assert probe.post("/probe/write").json() == {"saved": True}

    def broken_commit(self):
        raise RuntimeError("commit failed")

    monkeypatch.setattr(Session, "commit", broken_commit)
    response = probe.post("/probe/write")
    assert response.status_code == 500
    assert "saved" not in response.text


# --- database errors ----------------------------------------------------------------


@pytest.mark.parametrize("case", CASES)
def test_database_errors_are_mapped_and_leak_nothing(probe, caplog, case) -> None:
    _, status, code = CASES[case]
    response = probe.post("/probe/sql", params={"case": case})
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    for private in (SECRET_TEXT, "INSERT", "SELECT", "Traceback", "psycopg"):
        assert private not in response.text
    logged = "\n".join(json.dumps(line) for line in json_lines(caplog))
    assert "database error" in logged and "sqlstate" in logged
    assert SECRET_TEXT not in logged


def test_null_character_is_422(probe, caplog) -> None:
    response = probe.post("/probe/null-character")
    assert response.status_code == 422
    assert SECRET_TEXT not in response.text + caplog.text


def test_unreachable_database_is_503(settings) -> None:
    app = create_app(settings)
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))  # reserved but not listening: connection refused
        port = unused.getsockname()[1]
        url = f"postgresql+psycopg://claimpilot_app:x@127.0.0.1:{port}/none"
        app.state.engine = create_db_engine(url)
        app.state.session_factory.configure(bind=app.state.engine)
        client = TestClient(app, raise_server_exceptions=False)

        failed_login = login(client, "handler1")
        assert failed_login.status_code == 503
        assert failed_login.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
        health = client.get("/health")
        assert health.status_code == 503
        assert health.json() == {"status": "degraded", "database": "unreachable"}


# --- request log --------------------------------------------------------------------


def test_each_request_writes_one_json_line(client, handler_headers, caplog) -> None:
    caplog.set_level(logging.INFO)
    caplog.clear()
    response = client.get(
        "/api/v1/claims?size=1&status=NEW", headers={**handler_headers, "X-Request-ID": "trace-9"}
    )
    assert response.status_code == 200
    (line,) = [entry for entry in json_lines(caplog) if entry["logger"] == "backend.requests"]
    assert line["method"] == "GET"
    assert line["route"] == "/api/v1/claims"
    assert line["status"] == 200
    assert line["duration_ms"] > 0
    assert isinstance(line["user_id"], int)
    # The formatter reads the id inside the request; here we only see the finished record.
    assert set(line) >= {"time", "level", "message", "request_id"}


def test_path_values_are_not_logged(probe, caplog) -> None:
    caplog.set_level(logging.INFO)
    assert probe.get("/probe/items/private-id/detail").status_code == 200
    (line,) = [entry for entry in json_lines(caplog) if entry["logger"] == "backend.requests"]
    assert line["route"] == "/probe/items/{item}/detail"


def test_unknown_paths_and_preflight_are_logged_without_the_raw_path(client, caplog) -> None:
    caplog.set_level(logging.INFO)
    client.get("/api/v1/private-text?q=private-text")
    preflight = client.options(
        "/api/v1/claims",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers["X-Request-ID"]
    lines = [entry for entry in json_lines(caplog) if entry["logger"] == "backend.requests"]
    assert [entry["status"] for entry in lines] == [404, 200]
    assert "private-text" not in json.dumps(lines)


def test_real_server_prints_only_json_and_no_private_values(settings, tmp_path) -> None:
    """Through uvicorn itself, because it installs its own plain-text log handlers."""
    with socket.socket() as probe_socket:
        probe_socket.bind(("127.0.0.1", 0))
        port = probe_socket.getsockname()[1]
    secret = settings.jwt_secret.get_secret_value()
    output = tmp_path / "server.log"
    with output.open("w") as log_file:
        server = subprocess.Popen(  # noqa: S603 - fixed command
            [sys.executable, "-m", "uvicorn", "backend.app.main:create_app", "--factory"]
            + ["--port", str(port)],
            env={**os.environ, "DATABASE_URL": settings.database_url, "JWT_SECRET": secret},
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}") as http:
                for _ in range(100):
                    try:
                        http.get("/health")
                        break
                    except httpx.TransportError:
                        time.sleep(0.1)
                token = login(http, "handler1").json()["access_token"]
                login(http, "handler1", "wrong-password-value")
                http.get(
                    "/api/v1/claims?loss_type=private-search",
                    headers={"Authorization": f"Bearer {token}", "X-Request-ID": "trace-42"},
                )
        finally:
            server.terminate()
            server.wait(timeout=10)

    logged = output.read_text()
    lines = [json.loads(line) for line in logged.splitlines()]  # fails on any plain-text line
    (traced,) = [line for line in lines if line["request_id"] == "trace-42"]
    assert (traced["status"], traced["route"]) == (422, "/api/v1/claims")
    for private in (token, "wrong-password-value", "private-search", "handler-password", secret):
        assert private not in logged


# --- role check ---------------------------------------------------------------------


def test_role_check_gives_401_403_and_200(probe) -> None:
    def call(username: str):
        token = login(probe, username).json()["access_token"]
        return probe.get("/probe/leader", headers={"Authorization": f"Bearer {token}"})

    assert probe.get("/probe/leader").status_code == 401
    refused = call("handler1")
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "FORBIDDEN"
    assert call("teamlead1").json() == {"allowed": True}


def test_role_change_applies_to_an_existing_token(probe, prepared_db) -> None:
    def set_role(role: str) -> None:
        with prepared_db.connect("claimpilot_owner") as owner:
            owner.execute("UPDATE users SET role = %s WHERE username = 'teamlead1'", (role,))

    token = login(probe, "teamlead1").json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert probe.get("/probe/leader", headers=headers).status_code == 200
    try:
        set_role("handler")
        assert probe.get("/probe/leader", headers=headers).status_code == 403
    finally:
        set_role("team_leader")


# --- Swagger ------------------------------------------------------------------------


def test_swagger_shows_our_error_schema_for_every_error(app) -> None:
    schema = app.openapi()
    assert "HTTPValidationError" not in schema["components"]["schemas"]
    for path, methods in schema["paths"].items():
        for method, operation in methods.items():
            for status, response in operation["responses"].items():
                ref = response["content"]["application/json"]["schema"]["$ref"]
                if status.startswith("2") or path == "/health":
                    assert ref != "#/components/schemas/ErrorResponse"
                else:
                    assert ref == "#/components/schemas/ErrorResponse", f"{method} {path} {status}"


def test_error_body_matches_its_published_schema(app, client) -> None:
    fields = app.openapi()["components"]["schemas"]["ErrorBody"]["properties"]
    assert set(client.get("/api/v1/auth/me").json()["error"]) == set(fields)
