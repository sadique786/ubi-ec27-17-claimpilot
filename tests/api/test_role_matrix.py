"""AC-11: what every endpoint answers without a login, to a handler and to a team leader.

The table must name every endpoint, so a new one cannot be added without deciding who may
use it. Requests are valid, so a role that is let in gets a 2xx and nothing else.
"""

import pytest

from ai.rag.answer import NOT_FOUND, Answer
from backend.app.api import chat
from backend.app.services.agent_runs import AgentWorker
from tests.api.conftest import PASSWORDS, login
from tests.api.test_claim_photos import PHOTO, remove_photos  # noqa: F401 - autouse fixture
from tests.api.test_new_claim import VALID, remove_online_claims  # noqa: F401 - autouse fixture

pytestmark = pytest.mark.db

PUBLIC = (200, 200, 200)
BOTH_ROLES = (401, 200, 200)
TEAM_LEADER = (401, 403, 200)

ACCESS = {  # no login, handler, team leader
    ("GET", "/health"): PUBLIC,
    ("POST", "/api/v1/auth/token"): PUBLIC,
    ("GET", "/api/v1/auth/me"): BOTH_ROLES,
    ("POST", "/api/v1/customer/claim-status"): PUBLIC,
    ("GET", "/api/v1/claims"): BOTH_ROLES,
    ("POST", "/api/v1/claims/fnol"): (401, 201, 201),
    ("GET", "/api/v1/claims/{claim_id}"): BOTH_ROLES,
    ("GET", "/api/v1/claims/{claim_id}/audit"): BOTH_ROLES,
    ("GET", "/api/v1/claims/{claim_id}/photos"): BOTH_ROLES,
    ("POST", "/api/v1/claims/{claim_id}/photos"): (401, 201, 201),
    ("GET", "/api/v1/claims/{claim_id}/repairers"): BOTH_ROLES,
    ("POST", "/api/v1/claims/{claim_id}/triage"): (401, 202, 202),
    ("GET", "/api/v1/agent-runs/{run_id}"): BOTH_ROLES,
    ("GET", "/api/v1/policies/{policy_no}"): BOTH_ROLES,
    ("GET", "/api/v1/metrics/queues"): BOTH_ROLES,
    ("GET", "/api/v1/metrics/workload"): BOTH_ROLES,
    ("GET", "/api/v1/metrics/sla"): BOTH_ROLES,
    ("GET", "/api/v1/data-quality/latest"): BOTH_ROLES,
    ("GET", "/api/v1/pipeline/runs"): TEAM_LEADER,
    ("POST", "/api/v1/chat"): BOTH_ROLES,
    ("GET", "/api/v1/recommendations"): TEAM_LEADER,
    ("POST", "/api/v1/recommendations/{recommendation_id}/approve"): TEAM_LEADER,
    ("POST", "/api/v1/recommendations/{recommendation_id}/reject"): TEAM_LEADER,
}
CALLERS = (None, "handler1", "teamlead1")
BODIES = {
    "/api/v1/auth/token": {
        "data": {"username": "handler1", "password": PASSWORDS["handler1"]},
    },
    "/api/v1/customer/claim-status": {
        "json": {"claim_id": "CLM-S-0001", "policy_no": "POL-S-0001", "registration": "AB11 CBC"},
    },
    "/api/v1/claims/fnol": {"json": {**VALID, "confirm_duplicate": True}},
    "/api/v1/claims/{claim_id}/photos": {"json": PHOTO},
    "/api/v1/chat": {"json": {"question": "Is theft covered?"}},
    "/api/v1/recommendations/{recommendation_id}/approve": {"json": {}},
    "/api/v1/recommendations/{recommendation_id}/reject": {"json": {"reason": "Wrong clause"}},
}


@pytest.fixture(autouse=True)
def no_model(monkeypatch) -> None:
    """Who may ask is tested here; the answers are tested in test_chat.py and test_agent_runs."""
    monkeypatch.setattr(AgentWorker, "submit", lambda *_: None)
    monkeypatch.setattr(chat, "ask", lambda *_: Answer("NOT_ANSWERED", NOT_FOUND, (), ()))


def test_the_matrix_names_every_endpoint(app) -> None:
    listed = {
        (method.upper(), path)
        for path, methods in app.openapi()["paths"].items()
        for method in methods
    }
    assert set(ACCESS) == listed


@pytest.mark.parametrize("caller", range(len(CALLERS)), ids=["no login", "handler", "team leader"])
def test_every_endpoint_for_one_caller(client, propose, prepared_db, caller) -> None:
    waiting = {"approve": propose("CLM-S-0004"), "reject": propose("CLM-S-0005")}
    with prepared_db.connect("admin") as admin:
        run_id = admin.execute("SELECT max(id) FROM agent_runs").fetchone()[0]
    username = CALLERS[caller]
    headers = {}
    if username:
        headers["Authorization"] = f"Bearer {login(client, username).json()['access_token']}"
    answers = {
        (method, path): client.request(
            method,
            path.format(
                claim_id="CLM-S-0001",
                policy_no="POL-S-0001",
                run_id=run_id,
                recommendation_id=waiting.get(path.rpartition("/")[2]),
            ),
            headers=headers,
            **BODIES.get(path, {}),
        ).status_code
        for method, path in ACCESS
    }
    assert answers == {endpoint: expected[caller] for endpoint, expected in ACCESS.items()}
