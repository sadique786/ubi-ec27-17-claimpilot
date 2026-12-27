"""API tests run the real app against the real test database as claimpilot_app.

Before the app starts, the sample is published by the pipeline (as claimpilot_pipeline)
and the demo users are seeded (as claimpilot_owner), exactly as compose will do.
"""

import json
import secrets
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app
from backend.app.settings import Settings
from backend.seed.seed_users import seed
from pipelines import cli
from pipelines.config import IngestConfig, PipelineConfig
from pipelines.ingest import ingest
from tests.fake_ollama import fake_ollama

SAMPLE_DIR = "tests/fixtures/handwritten_sample"
CORPUS = Path(__file__).parents[2] / "corpus"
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
def no_runs_left(prepared_db):
    """Afterwards the claims are NEW again, because other tests expect the plain sample.

    Audit rows stay, by design.
    """
    yield
    with prepared_db.connect("admin") as admin:
        admin.execute(
            "UPDATE claims SET status = 'NEW', disposition = NULL, settlement_offer_amount = NULL,"
            " decided_recommendation_id = NULL, updated_by = NULL, updated_at = NULL, version = 1"
            " WHERE claim_id IN (SELECT claim_id FROM agent_runs)"
        )
        admin.execute("DELETE FROM recommendations")
        admin.execute("DELETE FROM agent_steps")
        admin.execute("DELETE FROM agent_runs")


@pytest.fixture
def propose(prepared_db, no_runs_left):
    """Save a proposal without a model: a finished run, and the claim waits for a leader."""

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

    return save


class Ollama:
    """Every text gets the vector of the first clause, unless embedding is switched off."""

    def __init__(self) -> None:
        self.replies: list[dict] = []
        self.questions: list[str] = []
        self.embeds = True
        self.asked = 0
        self._stop_at = 0
        self.reached, self.go_on = threading.Event(), threading.Event()

    def wait_at_reply(self, number: int) -> None:
        """Reply number `number` waits for `go_on`, so a test can look at a run at work."""
        self._stop_at = number

    def answer(self, path: str, body: dict) -> tuple[int, dict]:
        if path == "/api/chat":
            self.asked += 1
            if self.asked == self._stop_at:
                self.reached.set()
                self.go_on.wait(10)
            if not self.replies:
                return 500, {"error": "nothing scripted"}
            return 200, {"message": self.replies.pop(0), "done_reason": "stop"}
        texts = body["input"]
        if texts[0].startswith("search_document: "):
            vectors = [[float(n == i) for n in range(768)] for i in range(len(texts))]
            return 200, {"embeddings": vectors}
        self.questions += texts
        if not self.embeds:
            return 500, {"error": "no model"}
        return 200, {"embeddings": [[1.0] + [0.0] * 767]}


@pytest.fixture
def ollama() -> Ollama:
    return Ollama()


@pytest.fixture
def config(prepared_db, settings, ollama) -> Iterator:
    """Settings of an app whose clauses are loaded and whose Ollama is scripted."""
    pipeline_url = prepared_db.sqlalchemy_url("claimpilot_pipeline").replace("+psycopg", "", 1)
    with fake_ollama(ollama.answer) as url:
        ingest(CORPUS, IngestConfig(pipeline_url, url, settings.embed_model))
        yield settings.model_copy(update={"ollama_base_url": url})
    with prepared_db.connect("admin") as admin:
        admin.execute("TRUNCATE chunks")
