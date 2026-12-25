"""API tests run the real app against the real test database as claimpilot_app.

Before the app starts, the sample is published by the pipeline (as claimpilot_pipeline)
and the demo users are seeded (as claimpilot_owner), exactly as compose will do.
"""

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
