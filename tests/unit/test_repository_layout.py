"""Structural checks for the repository itself.

These protect two assignment rules that are easy to break by accident:
- section 6.7: the seven required top-level folders exist;
- AC-14: real env files are git-ignored while their dummy *.example files are tracked.
"""

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

REQUIRED_FOLDERS = ["frontend", "backend", "pipelines", "ai", "infra", "docs", "tests"]


@pytest.mark.parametrize("folder", REQUIRED_FOLDERS)
def test_required_folder_exists(folder: str) -> None:
    assert (ROOT / folder).is_dir(), f"assignment 6.7 requires {folder}/"


def _is_ignored(relative_path: str) -> bool:
    # `git check-ignore` exits 0 when the path is ignored, 1 when it is not.
    result = subprocess.run(  # noqa: S603 - fixed arguments, no user input
        ["git", "check-ignore", "--quiet", "--no-index", relative_path],  # noqa: S607
        cwd=ROOT,
        check=False,
    )
    return result.returncode == 0


@pytest.mark.parametrize(
    "secret_file", [".env", ".env.db", ".env.pipeline", ".env.migrate", "frontend/.env"]
)
def test_real_env_files_are_ignored(secret_file: str) -> None:
    assert _is_ignored(secret_file), f"{secret_file} could be committed with real secrets"


ENV_EXAMPLES = [".env.example", ".env.db.example", ".env.pipeline.example", ".env.migrate.example"]


@pytest.mark.parametrize("example_file", ENV_EXAMPLES)
def test_env_examples_exist_and_are_not_ignored(example_file: str) -> None:
    assert (ROOT / example_file).is_file()
    assert not _is_ignored(example_file)


@pytest.mark.parametrize("example_file", ENV_EXAMPLES)
def test_env_examples_hold_only_placeholder_passwords(example_file: str) -> None:
    # Every secret in an example file must be the placeholder "change-me":
    # the password inside a DSN, and any *_PASSWORD or *_SECRET variable.
    for line in (ROOT / example_file).read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        key, value = line.split("=", 1)
        if key == "DATABASE_URL":
            credentials = value.split("//", 1)[1].split("@", 1)[0]
            assert credentials.split(":", 1)[1] == "change-me", line
        if key.endswith(("_PASSWORD", "_SECRET")):
            assert value == "change-me", line


def test_db_credentials_live_only_in_env_db_example() -> None:
    # Only the db container may receive the superuser and role passwords.
    for example_file in ENV_EXAMPLES:
        text = (ROOT / example_file).read_text()
        has_db_secrets = "POSTGRES_PASSWORD=" in text or "CLAIMPILOT_OWNER_PASSWORD=" in text
        assert has_db_secrets == (example_file == ".env.db.example"), example_file


def test_each_service_env_uses_its_own_database_role() -> None:
    # ADR-009: credentials are isolated per service, so each example names one role.
    expected = {
        ".env.example": "claimpilot_app",
        ".env.pipeline.example": "claimpilot_pipeline",
        ".env.migrate.example": "claimpilot_owner",
    }
    for example_file, role in expected.items():
        text = (ROOT / example_file).read_text()
        assert f"//{role}:" in text, f"{example_file} must connect as {role}"
