"""FR-S02: what a customer sees without a login, and what they never see (ADR-014)."""

import logging
from pathlib import Path

import pytest
from sqlalchemy import select

from ai.agent.graph import Result
from backend.app.db.models import User
from backend.app.services.agent_runs import finish_run, start_run
from tests.api.test_new_claim import VALID, remove_online_claims  # noqa: F401 - autouse fixture

pytestmark = pytest.mark.db

URL = "/api/v1/customer/claim-status"
CLAIM = "CLM-S-0005"  # the rules cover it, estimate 837.50, excess 250.00
FIELDS = {"claim_id", "loss_type", "reported_on", "status", "updated_on"}
ASSESSING = "IN_ASSESSMENT"


@pytest.fixture
def details(prepared_db):
    """The three facts that belong to a claim."""

    def read(claim_id: str = CLAIM) -> dict[str, str]:
        with prepared_db.connect("admin") as admin:
            policy_no, registration = admin.execute(
                "SELECT policy_no, registration FROM claims JOIN vehicles USING (policy_no)"
                " WHERE claim_id = %s",
                (claim_id,),
            ).fetchone()
        return {"claim_id": claim_id, "policy_no": policy_no, "registration": registration}

    return read


@pytest.fixture
def status(client, details):
    def read(claim_id: str = CLAIM) -> str:
        response = client.post(URL, json=details(claim_id))
        assert response.status_code == 200, response.text
        return response.json()["status"]

    return read


@pytest.fixture
def decide(client, leader_headers):
    def post(recommendation_id: int, what: str = "approve", **body) -> None:
        url = f"/api/v1/recommendations/{recommendation_id}/{what}"
        response = client.post(url, headers=leader_headers, json=body)
        assert response.status_code == 200, response.text

    return post


# --- what a customer sees -------------------------------------------------------------


def test_the_answer_has_five_fields_and_no_more(client, details) -> None:
    response = client.post(URL, json=details())
    assert response.status_code == 200
    assert response.json() == {
        "claim_id": CLAIM,
        "loss_type": "flood",
        "reported_on": "2026-07-07",
        "status": "RECEIVED",
        "updated_on": "2026-07-07",  # nobody has worked on it yet
    }
    assert set(response.json()) == FIELDS


def test_capital_letters_and_spaces_do_not_matter(client, details) -> None:
    typed = {name: f" {value.lower()} " for name, value in details().items()}
    typed["registration"] = typed["registration"].replace(" ", "")
    assert client.post(URL, json=typed).json()["claim_id"] == CLAIM


def test_a_claim_captured_online_is_found_at_once(client, handler_headers, details) -> None:
    created = client.post(
        "/api/v1/claims/fnol", headers=handler_headers, json={**VALID, "confirm_duplicate": True}
    )
    claim_id = created.json()["claim"]["claim_id"]
    assert client.post(URL, json=details(claim_id)).json()["status"] == "RECEIVED"


# --- one text for each state ----------------------------------------------------------


@pytest.mark.parametrize(
    "override",
    [
        None,  # the proposal itself: confirm the route
        {"action": "CHANGE_ROUTE", "route": "COMPLEX"},
        {"action": "SETTLEMENT_OFFER", "amount": "100.00"},
        {"action": "REFER_SIU"},
    ],
    ids=["confirmed", "route changed", "offer", "special investigations"],
)
def test_every_decision_looks_the_same(client, details, propose, decide, status, override) -> None:
    recommendation_id = propose(CLAIM)
    assert status() == ASSESSING
    decide(recommendation_id, **({"override": override, "reason": "Checked"} if override else {}))
    answer = client.post(URL, json=details()).json()
    assert set(answer) == FIELDS
    assert (answer["status"], answer["loss_type"]) == ("ASSESSED", "flood")
    assert answer["updated_on"] > answer["reported_on"]


def test_a_rejected_proposal_does_not_move_the_status_back(propose, decide, status) -> None:
    decide(propose(CLAIM), "reject", reason="Wrong clause")
    assert status() == ASSESSING  # although the claim is NEW again


def test_a_failed_run_does_not_move_the_status_back(app, status, no_runs_left) -> None:
    with app.state.session_factory.begin() as session:
        user_id = session.scalar(select(User.id).where(User.username == "handler1"))
        run_id = start_run(session, app.state.settings, CLAIM, user_id=user_id, request_id="r-1")
    assert status() == ASSESSING
    with app.state.session_factory.begin() as session:
        finish_run(session, run_id, Result("FAILED", error="No answer"), None, request_id=None)
    assert status() == ASSESSING


def test_a_request_for_information_is_shown_until_work_goes_on(propose, decide, status) -> None:
    decide(propose(CLAIM, "REQUEST_INFO"))
    assert status() == "INFO_NEEDED"
    second = propose(CLAIM, "REQUEST_INFO")
    assert status() == ASSESSING
    decide(second, "reject", reason="Already asked")
    assert status() == "INFO_NEEDED"


# --- wrong entries --------------------------------------------------------------------


def test_every_wrong_combination_gets_the_same_answer(client, details) -> None:
    right, other = details(), details("CLM-S-0004")
    wrong = [{**right, name: other[name]} for name in right]  # one fact of another claim
    wrong += [{**right, name: "X"} for name in right]
    wrong += [{**right, "policy_no": "%"}, {**right, "registration": "%"}]
    # Reported with an unknown policy number, so the claim has no policy.
    wrong += [{**right, "claim_id": "CLM-S-0009", "policy_no": "POL-S-9999"}]
    answers = [client.post(URL, json=entry, headers={"X-Request-ID": "same"}) for entry in wrong]
    assert {answer.status_code for answer in answers} == {404}
    assert len({answer.text for answer in answers}) == 1


@pytest.mark.parametrize(
    "change", [{"registration": "  "}, {"claim_id": "C" * 41}, {"policy_no": "\x00"}, {"id": 1}]
)
def test_an_entry_that_is_empty_too_long_or_unknown_is_422(client, details, change) -> None:
    response = client.post(URL, json={**details(), **change})
    assert response.status_code == 422
    assert details()["registration"] not in response.text  # entries are never sent back


def test_the_log_has_none_of_the_three_facts(client, details, caplog) -> None:
    with caplog.at_level(logging.INFO):
        client.post(URL, json=details())
    lines = [record for record in caplog.records if record.name == "backend.requests"]
    assert lines[-1].fields["route"] == URL
    assert lines[-1].fields["user_id"] is None
    logged = "".join(str(vars(record)) for record in caplog.records)
    assert not [fact for fact in details().values() if fact in logged]


def test_nginx_limits_the_attempts() -> None:
    """The smoke test checks that the limit works; this one, that nobody removes it."""
    nginx = (Path(__file__).resolve().parents[2] / "frontend" / "nginx.conf").read_text()
    assert "limit_req_zone $binary_remote_addr zone=customer:1m rate=10r/m;" in nginx
    block = nginx.split("location /api/v1/customer/ {")[1].split("}")[0]
    assert "limit_req zone=customer burst=10 nodelay;" in block
    assert "limit_req_status 429;" in block
