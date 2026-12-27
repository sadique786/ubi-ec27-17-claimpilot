"""AC-10: Swagger lists every endpoint with schemas, and the API only changes on purpose.

docs/api/openapi.json is the committed copy. After an intended change to the API:

    UPDATE_OPENAPI=1 uv run pytest tests/api/test_openapi.py
"""

import json
import os
from pathlib import Path

import pytest

pytestmark = pytest.mark.db

SNAPSHOT = Path(__file__).parents[2] / "docs" / "api" / "openapi.json"


@pytest.fixture
def operations(app) -> dict[str, dict]:
    return {
        f"{method.upper()} {path}": operation
        for path, methods in app.openapi()["paths"].items()
        for method, operation in methods.items()
    }


def test_api_equals_the_committed_openapi_file(app) -> None:
    current = json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n"
    if os.environ.get("UPDATE_OPENAPI") == "1":
        SNAPSHOT.write_text(current, encoding="utf-8")
    assert json.loads(SNAPSHOT.read_text(encoding="utf-8")) == json.loads(current), (
        "The API changed. If that is intended, run "
        "UPDATE_OPENAPI=1 uv run pytest tests/api/test_openapi.py and review the diff."
    )


def test_every_success_response_has_a_named_schema(operations) -> None:
    for name, operation in operations.items():
        success = [body for status, body in operation["responses"].items() if status[0] == "2"]
        assert len(success) == 1, name
        assert "$ref" in success[0]["content"]["application/json"]["schema"], name


# Everything a start needs is in its path.
WITHOUT_BODY = {"POST /api/v1/claims/{claim_id}/triage"}


def test_every_input_has_a_schema(operations) -> None:
    for name, operation in operations.items():
        for parameter in operation.get("parameters", []):
            assert parameter["schema"], f"{name} {parameter['name']}"
        if name.startswith("POST") and name not in WITHOUT_BODY:
            (body,) = operation["requestBody"]["content"].values()
            assert "$ref" in body["schema"], name


def test_no_endpoint_is_hidden_from_swagger() -> None:
    """A hidden endpoint would escape the default-deny test and the role matrix."""
    app_folder = Path(__file__).parents[2] / "backend" / "app"
    hidden = [str(f) for f in app_folder.rglob("*.py") if "include_in_schema" in f.read_text()]
    assert hidden == []
