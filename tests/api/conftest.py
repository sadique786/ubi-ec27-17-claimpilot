"""API tests run the real app against the real test database as claimpilot_app.

Before the app starts, the sample is published by the pipeline (as claimpilot_pipeline)
and the demo users are seeded (as claimpilot_owner), exactly as compose will do.
"""

import json
import secrets

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app
from backend.app.settings import Settings
from backend.seed.seed_users import seed
from pipelines import cli
from pipelines.config import PipelineConfig

SAMPLE_DIR = "tests/fixtures/handwritten_sample"
PASSWORDS = {
    "handler1": "handler-password-123",
    "teamlead1": "leader-password-456",
}


@pytest.fixture(scope="session")
def prepared_db(test_db, tmp_path_factory):
    pipeline_url = test_db.sqlalchemy_url("claimpilot_pipeline").replace(
        "postgresql+psycopg://", "postgresql://", 1
    )
    config = PipelineConfig(database_url=pipeline_url, data_dir=tmp_path_factory.mktemp("data"))
    cli.run(cli.Path(SAMPLE_DIR), "2026-12-05", config)
    with pytest.MonkeyPatch.context() as env:
        env.setenv("SEED_HANDLER_PASSWORD", PASSWORDS["handler1"])
        env.setenv("SEED_TEAM_LEADER_PASSWORD", PASSWORDS["teamlead1"])
        seed(test_db.sqlalchemy_url("claimpilot_owner"))
    return test_db


@pytest.fixture(scope="session")
def settings(prepared_db) -> Settings:
    return Settings(
        database_url=prepared_db.sqlalchemy_url("claimpilot_app"),
        jwt_secret=secrets.token_urlsafe(48),
    )


@pytest.fixture(scope="session")
def app(settings):
    return create_app(settings)


@pytest.fixture
def client(app) -> TestClient:
    return TestClient(app, raise_server_exceptions=False)


def login(client: TestClient, username: str, password: str | None = None):
    return client.post(
        "/api/v1/auth/token",
        data={"username": username, "password": password or PASSWORDS[username]},
    )


@pytest.fixture
def handler_headers(client) -> dict[str, str]:
    token = login(client, "handler1").json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def leader_headers(client) -> dict[str, str]:
    token = login(client, "teamlead1").json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def propose(prepared_db):
    """Save a proposal as the agent will: a finished run, and the claim waits for a leader.

    Afterwards the claims are NEW again, because other tests expect the plain sample.
    Audit rows stay, by design.
    """

    def save(claim_id: str, action: str = "CONFIRM_ROUTE", amount: str | None = None) -> int:
        with prepared_db.connect("claimpilot_app") as app:
            route, coverage, clause_ids = app.execute(
                "SELECT preliminary_route, coverage_result, coverage_clause_ids"
                " FROM triage_scores WHERE claim_id = %s",
                (claim_id,),
            ).fetchone()
            run_id = app.execute(
                "INSERT INTO agent_runs (claim_id, started_by, model_name, status, ended_at)"
                " SELECT %s, id, 'test-model', 'COMPLETED', now() FROM users"
                " WHERE username = 'handler1' RETURNING id",
                (claim_id,),
            ).fetchone()[0]
            clauses = [
                {"clause_id": clause_id, "title": "Title", "text": "Text"}
                for clause_id in clause_ids
            ]
            recommendation_id = app.execute(
                "INSERT INTO recommendations (claim_id, agent_run_id, action, proposed_route,"
                " proposed_amount, coverage_result, coverage_statement, reason, citations,"
                " next_steps, warnings) VALUES (%s, %s, %s, %s, %s, %s, 'Statement', 'Reason',"
                " %s, '[\"Ask for photographs\"]', '[]') RETURNING id",
                (
                    claim_id,
                    run_id,
                    action,
                    route if action in ("CONFIRM_ROUTE", "SETTLEMENT_OFFER") else None,
                    amount,
                    coverage,
                    json.dumps(clauses),
                ),
            ).fetchone()[0]
            app.execute(
                "UPDATE claims SET status = 'AWAITING_APPROVAL' WHERE claim_id = %s", (claim_id,)
            )
        return recommendation_id

    yield save
    with prepared_db.connect("admin") as admin:
        admin.execute(
            "UPDATE claims SET status = 'NEW', disposition = NULL, settlement_offer_amount = NULL,"
            " decided_recommendation_id = NULL, updated_by = NULL, updated_at = NULL, version = 1"
            " WHERE claim_id IN (SELECT claim_id FROM agent_runs)"
        )
        admin.execute("DELETE FROM recommendations")
        admin.execute("DELETE FROM agent_steps")
        admin.execute("DELETE FROM agent_runs")
