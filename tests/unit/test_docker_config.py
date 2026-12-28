"""Checks on the Docker setup (M1.6) that need no Docker daemon.

The blueprint's config test (rev 2.1, "Migration credentials are isolated"): every
compose service receives only its own env file, so the backend's resolved environment
never contains the owner DSN or the superuser password. `docker compose config` resolves
the real compose file against the dummy *.example values; it needs the docker CLI only.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
ENV_FILES = {
    ".env.db": ".env.db.example",
    ".env": ".env.example",
    ".env.pipeline": ".env.pipeline.example",
    ".env.migrate": ".env.migrate.example",
}


def _resolve(work: Path, compose_file: str) -> dict:
    """What `docker compose config` makes of a file."""
    result = subprocess.run(  # noqa: S603 - fixed arguments, no user input
        ["docker", "compose", "-f", str(work / compose_file), "config", "--format", "json"],  # noqa: S607
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0 and "unknown flag" in result.stderr:
        pytest.skip("docker compose v2 not available")
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.fixture(scope="module")
def layout(tmp_path_factory: pytest.TempPathFactory) -> Path:
    if shutil.which("docker") is None:
        pytest.skip("docker CLI not installed")
    # A scratch copy of the layout compose expects, with the dummy example env files,
    # so the test never reads (or needs) a developer's real secrets.
    work = tmp_path_factory.mktemp("compose")
    (work / "infra").mkdir()
    for name in ("docker-compose.yml", "infra/compose.yaml"):
        shutil.copy(ROOT / name, work / name)
    for target, example in ENV_FILES.items():
        shutil.copy(ROOT / example, work / target)
    for folder in ("frontend", "infra/postgres/init"):
        (work / folder).mkdir(parents=True, exist_ok=True)
    return work


@pytest.fixture(scope="module")
def compose(layout: Path) -> dict:
    return _resolve(layout, "infra/compose.yaml")


def _env(compose: dict, service: str) -> dict:
    return compose["services"][service].get("environment") or {}


def test_the_file_in_the_root_starts_the_same_stack(layout: Path, compose: dict) -> None:
    # The name is part of it: another name would mean new, empty volumes.
    assert _resolve(layout, "docker-compose.yml") == compose


def test_expected_services(compose: dict) -> None:
    expected = {"db", "migrate", "pipeline", "corpus", "backend", "frontend"}
    assert set(compose["services"]) == expected


def test_backend_connects_as_app_only(compose: dict) -> None:
    env = _env(compose, "backend")
    assert env["DATABASE_URL"].startswith("postgresql+psycopg://claimpilot_app:")
    joined = json.dumps(env)
    assert "claimpilot_owner" not in joined
    assert "claimpilot_pipeline" not in joined
    for secret in ("POSTGRES_PASSWORD", "CLAIMPILOT_OWNER_PASSWORD", "SEED_HANDLER_PASSWORD"):
        assert secret not in env


def test_each_role_dsn_reaches_only_its_service(compose: dict) -> None:
    expected = {"migrate": "claimpilot_owner", "backend": "claimpilot_app"}
    expected["pipeline"] = expected["corpus"] = "claimpilot_pipeline"
    for service, role in expected.items():
        assert _env(compose, service)["DATABASE_URL"].split("://")[1].startswith(role + ":")
    for service in ("db", "frontend"):
        assert "DATABASE_URL" not in _env(compose, service)


def test_superuser_and_role_passwords_reach_only_db(compose: dict) -> None:
    for service in compose["services"]:
        env = _env(compose, service)
        has_db_secrets = "POSTGRES_PASSWORD" in env or "CLAIMPILOT_APP_PASSWORD" in env
        assert has_db_secrets == (service == "db"), service


def test_start_order(compose: dict) -> None:
    services = compose["services"]
    assert services["migrate"]["depends_on"]["db"]["condition"] == "service_healthy"
    for service in ("backend", "pipeline", "corpus"):
        condition = services[service]["depends_on"]["migrate"]["condition"]
        assert condition == "service_completed_successfully", service
    assert services["frontend"]["depends_on"]["backend"]["condition"] == "service_healthy"
    # nginx keeps the backend's old address if it does not start again with it (502).
    assert services["frontend"]["depends_on"]["backend"]["restart"] is True
    # Without Ollama the corpus job fails, so nothing may wait for it.
    assert not [name for name, s in services.items() if "corpus" in (s.get("depends_on") or {})]


def test_each_image_is_built_by_one_service_only(compose: dict) -> None:
    # Two services building the same tag in parallel can fail in BuildKit (seen in CI).
    builders: dict[str, list[str]] = {}
    for name, service in compose["services"].items():
        if "build" in service:
            builders.setdefault(service["image"], []).append(name)
    assert all(len(names) == 1 for names in builders.values()), builders
    backend = compose["services"]["backend"]
    assert backend["image"] == compose["services"]["migrate"]["image"]
    assert backend.get("pull_policy") == "never"
    corpus = compose["services"]["corpus"]
    assert corpus["image"] == compose["services"]["pipeline"]["image"]
    assert corpus.get("pull_policy") == "never"


def test_question_and_clauses_use_the_same_embedding_model(compose: dict) -> None:
    names = {_env(compose, service)["EMBED_MODEL"] for service in ("backend", "corpus")}
    assert names == {"nomic-embed-text"}  # ADR-005; its length is fixed in migration 0004


def test_ports_bound_to_localhost_only(compose: dict) -> None:
    assert not compose["services"]["db"].get("ports"), "the database must not be published"
    for service in compose["services"].values():
        for port in service.get("ports", []):
            assert port["host_ip"] == "127.0.0.1", port


@pytest.mark.parametrize(
    ("ignore_file", "required"),
    [
        (".dockerignore", {"**/.env", "**/.env.*"}),  # Python images, context = repo root
        ("frontend/.dockerignore", {".env", ".env.*"}),  # frontend image, context = frontend/
    ],
)
def test_env_files_never_enter_an_image(ignore_file: str, required: set[str]) -> None:
    patterns = set((ROOT / ignore_file).read_text().splitlines())
    assert required <= patterns
