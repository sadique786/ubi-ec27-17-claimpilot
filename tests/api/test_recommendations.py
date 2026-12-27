"""M6.1: only a team leader decides, and a decision is saved whole with its audit row."""

import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import exc as sa_exc
from sqlalchemy import insert

from backend.app.services import claim_changes
from backend.app.services import recommendations as service
from pipelines import cli
from pipelines.config import PipelineConfig
from tests.api.conftest import SAMPLE_DIR

pytestmark = pytest.mark.db

URL = "/api/v1/recommendations"
COVERED = "CLM-S-0005"  # fast track, estimate 837.50, excess 250.00, no third party
HIGHEST = "587.50"
NOT_COVERED = "CLM-S-0002"
REFERRED = "CLM-S-0001"
THIRD_PARTY = "CLM-S-0014"  # estimate 2075.00, excess 250.00


@pytest.fixture
def decide(client, leader_headers):
    def post(recommendation_id, what="approve", headers=leader_headers, **body):
        return client.post(f"{URL}/{recommendation_id}/{what}", headers=headers, json=body)

    return post


@pytest.fixture
def workflow(client, leader_headers):
    def read(claim_id):
        body = client.get(f"/api/v1/claims/{claim_id}", headers=leader_headers).json()["workflow"]
        return body["status"], body["disposition"], body["settlement_offer_amount"]

    return read


@pytest.fixture
def last_audit(client, leader_headers):
    def read(claim_id):
        history = client.get(f"/api/v1/claims/{claim_id}/audit", headers=leader_headers)
        return history.json()["items"][0]

    return read


def error_of(response, status: int) -> dict:
    assert response.status_code == status, response.text
    return response.json()["error"]


def snapshot(db) -> list:
    """Everything a decision may change."""
    with db.connect("claimpilot_app") as app:
        return [
            app.execute("SELECT * FROM claims ORDER BY claim_id").fetchall(),
            app.execute("SELECT * FROM recommendations ORDER BY id").fetchall(),
            app.execute("SELECT count(*) FROM audit_log").fetchall(),
        ]


# --- the proposal takes effect --------------------------------------------------------


@pytest.mark.parametrize(
    ("claim_id", "action", "amount", "expected"),
    [
        (COVERED, "CONFIRM_ROUTE", None, ("DISPOSITIONED", "FAST_TRACK", None)),
        (COVERED, "SETTLEMENT_OFFER", HIGHEST, ("DISPOSITIONED", "FAST_TRACK", HIGHEST)),
        (REFERRED, "REFER_SIU", None, ("DISPOSITIONED", "SIU_REFERRAL", None)),
        (REFERRED, "REQUEST_INFO", None, ("INFO_REQUESTED", None, None)),
    ],
)
def test_approving_each_action(propose, decide, workflow, claim_id, action, amount, expected):
    recommendation_id = propose(claim_id, action, amount)
    assert workflow(claim_id) == ("AWAITING_APPROVAL", None, None)
    response = decide(recommendation_id)
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["status"], body["final_action"]) == ("APPROVED", action)
    assert (body["final_route"], body["final_amount"]) == (body["proposed_route"], amount)
    assert (body["decided_by"], body["decision_reason"]) == ("teamlead1", None)
    assert body["citations"][0]["clause_id"].startswith("PW-")
    assert workflow(claim_id) == expected


def test_the_audit_row_says_who_what_and_why(propose, decide, leader_headers, last_audit) -> None:
    recommendation_id = propose(COVERED, "SETTLEMENT_OFFER", HIGHEST)
    decide(
        recommendation_id,
        headers={**leader_headers, "X-Request-ID": "decision-1"},
        reason="Photographs checked",
    )
    entry = last_audit(COVERED)
    assert (entry["action"], entry["actor"], entry["request_id"]) == (
        "RECOMMENDATION_APPROVED",
        "teamlead1",
        "decision-1",
    )
    assert entry["before"] == {
        "status": "AWAITING_APPROVAL",
        "disposition": None,
        "settlement_offer_amount": None,
    }
    assert entry["after"] == {
        "status": "DISPOSITIONED",
        "disposition": "FAST_TRACK",
        "settlement_offer_amount": HIGHEST,
        "recommendation_id": recommendation_id,
        "proposed_action": "SETTLEMENT_OFFER",
        "final_action": "SETTLEMENT_OFFER",
        "reason": "Photographs checked",
    }


# --- override and reject --------------------------------------------------------------


@pytest.mark.parametrize(
    ("override", "expected"),
    [
        ({"action": "REFER_SIU"}, ("DISPOSITIONED", "SIU_REFERRAL", None)),
        ({"action": "REQUEST_INFO"}, ("INFO_REQUESTED", None, None)),
        ({"action": "CHANGE_ROUTE", "route": "COMPLEX"}, ("DISPOSITIONED", "COMPLEX", None)),
        (
            {"action": "SETTLEMENT_OFFER", "amount": HIGHEST},
            ("DISPOSITIONED", "FAST_TRACK", HIGHEST),
        ),
    ],
)
def test_an_override_takes_effect_and_the_proposal_stays_on_record(
    propose, decide, workflow, last_audit, override, expected
) -> None:
    response = decide(propose(COVERED), override=override, reason="Two late reports")
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["status"], body["decision_reason"]) == ("OVERRIDDEN", "Two late reports")
    assert (body["action"], body["final_action"]) == ("CONFIRM_ROUTE", override["action"])
    assert workflow(COVERED) == expected
    after = last_audit(COVERED)["after"]
    assert (after["proposed_action"], after["final_action"], after["reason"]) == (
        "CONFIRM_ROUTE",
        override["action"],
        "Two late reports",
    )


def test_a_lower_offer_than_proposed_is_an_override(propose, decide, workflow) -> None:
    recommendation_id = propose(COVERED, "SETTLEMENT_OFFER", HIGHEST)
    override = {"action": "SETTLEMENT_OFFER", "amount": "500"}
    assert decide(recommendation_id, override=override, reason="Old damage").status_code == 200
    assert workflow(COVERED) == ("DISPOSITIONED", "FAST_TRACK", "500.00")


def test_reject_changes_nothing_but_the_status(propose, decide, workflow, last_audit) -> None:
    body = decide(propose(COVERED), "reject", reason="Wrong clause").json()
    assert (body["status"], body["final_action"]) == ("REJECTED", None)
    assert workflow(COVERED) == ("NEW", None, None)
    assert last_audit(COVERED)["action"] == "RECOMMENDATION_REJECTED"


def test_rejecting_after_a_request_for_information_keeps_that_state(
    propose, decide, workflow
) -> None:
    assert decide(propose(REFERRED, "REQUEST_INFO")).status_code == 200
    second = propose(REFERRED, "REQUEST_INFO")
    assert decide(second, "reject", reason="Already asked").status_code == 200
    assert workflow(REFERRED) == ("INFO_REQUESTED", None, None)


# --- refused decisions ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("claim_id", "override", "field", "words"),
    [
        (COVERED, {"action": "SETTLEMENT_OFFER", "amount": "587.51"}, "amount", "£587.50"),
        (THIRD_PARTY, {"action": "SETTLEMENT_OFFER", "amount": "1825.01"}, "amount", "£1,825.00"),
        (NOT_COVERED, {"action": "SETTLEMENT_OFFER", "amount": "1"}, "action", "CM-6.3"),
        (REFERRED, {"action": "SETTLEMENT_OFFER", "amount": "1"}, "action", "CM-6.3"),
        (COVERED, {"action": "CHANGE_ROUTE", "route": "FAST_TRACK"}, "route", "CONFIRM_ROUTE"),
        (COVERED, {"action": "CONFIRM_ROUTE"}, None, "approve it instead"),
    ],
)
def test_an_override_against_the_manual_is_422_and_changes_nothing(
    propose, decide, prepared_db, claim_id, override, field, words
) -> None:
    recommendation_id = propose(claim_id)
    before = snapshot(prepared_db)
    (detail,) = error_of(decide(recommendation_id, override=override, reason="x"), 422)["details"]
    assert detail["field"] == ".".join(filter(None, ["body", "override", field]))
    assert words in detail["problem"]
    assert snapshot(prepared_db) == before


@pytest.mark.parametrize(
    ("what", "body"),
    [
        ("approve", {"override": {"action": "REFER_SIU"}}),  # no reason
        ("approve", {"override": {"action": "REFER_SIU"}, "reason": "  "}),
        ("approve", {"override": {"action": "CHANGE_ROUTE"}, "reason": "x"}),
        ("approve", {"override": {"action": "CHANGE_ROUTE", "route": "SIU"}, "reason": "x"}),
        ("approve", {"override": {"action": "REFER_SIU", "amount": "5"}, "reason": "x"}),
        ("approve", {"override": {"action": "SETTLEMENT_OFFER", "amount": "0"}, "reason": "x"}),
        ("approve", {"override": {"action": "SETTLEMENT_OFFER", "amount": "NaN"}, "reason": "x"}),
        ("approve", {"override": {"action": "PAY"}, "reason": "x"}),
        ("approve", {"approved": True}),
        ("reject", {}),
        ("reject", {"reason": "\x00"}),
        ("reject", {"reason": "x" * 1001}),
    ],
)
def test_bad_input_is_422_and_changes_nothing(propose, decide, prepared_db, what, body) -> None:
    recommendation_id = propose(COVERED)
    before = snapshot(prepared_db)
    error_of(decide(recommendation_id, what, **body), 422)
    assert snapshot(prepared_db) == before


@pytest.mark.parametrize(
    ("changes", "words"),
    [
        ("coverage_result = 'REFER', excess_applicable = NULL", "CM-6.3"),
        ("excess_applicable = 300", "£537.50"),
        ("excess_applicable = 900", "No offer is possible"),
    ],
)
def test_an_offer_that_the_rules_no_longer_allow_cannot_be_approved(
    propose, decide, prepared_db, changes, words
) -> None:
    """The pipeline can run with new rules between the proposal and the decision."""
    recommendation_id = propose(COVERED, "SETTLEMENT_OFFER", HIGHEST)
    with prepared_db.connect("admin") as admin:
        admin.execute(
            f"UPDATE triage_scores SET {changes} WHERE claim_id = %s",  # noqa: S608 - fixed
            (COVERED,),
        )
    try:
        assert words in error_of(decide(recommendation_id), 409)["message"]
    finally:
        with prepared_db.connect("admin") as admin:
            admin.execute(
                "UPDATE triage_scores SET coverage_result = 'COVERED', excess_applicable = 250"
                " WHERE claim_id = %s",
                (COVERED,),
            )


@pytest.mark.parametrize(("what", "body"), [("approve", {}), ("reject", {"reason": "x"})])
def test_a_handler_gets_403_and_nothing_changes(
    propose, decide, handler_headers, prepared_db, what, body
) -> None:
    """AC-04: also for a referral to special investigations."""
    recommendation_id = propose(REFERRED, "REFER_SIU")
    before = snapshot(prepared_db)
    error_of(decide(recommendation_id, what, headers=handler_headers, **body), 403)
    error_of(decide(recommendation_id, what, headers={}, **body), 401)
    error_of(decide(999_999, what, headers=handler_headers, **body), 403)  # not even a 404
    assert snapshot(prepared_db) == before


def test_a_request_without_a_body_is_not_an_approval(client, leader_headers, propose) -> None:
    error_of(client.post(f"{URL}/{propose(COVERED)}/approve", headers=leader_headers), 422)


def test_unknown_and_impossible_ids(decide) -> None:
    error_of(decide(999_999), 404)
    for recommendation_id in ("0", "-1", "x", str(2**63)):
        error_of(decide(recommendation_id), 422)


# --- once, and all or nothing ---------------------------------------------------------


@pytest.mark.parametrize("what", ["approve", "reject"])
def test_a_second_decision_is_409(propose, decide, prepared_db, what) -> None:
    recommendation_id = propose(COVERED)
    assert decide(recommendation_id).status_code == 200
    before = snapshot(prepared_db)
    error_of(decide(recommendation_id, what, reason="x"), 409)
    assert snapshot(prepared_db) == before


def test_two_leaders_at_the_same_moment(app, propose, leader_headers, monkeypatch) -> None:
    """Both read the waiting proposal before either saves. Without the lock both succeed."""
    recommendation_id = propose(COVERED)
    real, both_started = service.state, threading.Barrier(2)

    def slow(claim):
        threading.Event().wait(0.3)
        return real(claim)

    monkeypatch.setattr(service, "state", slow)

    def post(what):
        client = TestClient(app, raise_server_exceptions=False)
        both_started.wait()
        return client.post(
            f"{URL}/{recommendation_id}/{what}", headers=leader_headers, json={"reason": "x"}
        ).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(post, ("approve", "reject"))) == [200, 409]


@pytest.mark.parametrize(("what", "body"), [("approve", {}), ("reject", {"reason": "x"})])
def test_without_its_audit_row_a_decision_is_not_saved(
    propose, decide, prepared_db, monkeypatch, what, body
) -> None:
    """The audit row is the last write, so the claim and the recommendation come before."""
    recommendation_id = propose(COVERED)
    before = snapshot(prepared_db)

    def failing_insert(target):
        assert target is claim_changes.AuditEntry
        raise sa_exc.OperationalError("INSERT", {}, Exception("connection lost"))

    monkeypatch.setattr(claim_changes, "insert", failing_insert)
    error_of(decide(recommendation_id, what, **body), 503)
    monkeypatch.setattr(claim_changes, "insert", insert)
    assert snapshot(prepared_db) == before
    assert decide(recommendation_id, what, **body).status_code == 200


# --- the list, the audit log and the pipeline -----------------------------------------


def test_the_list_has_waiting_proposals_oldest_first(
    client, leader_headers, propose, decide
) -> None:
    ids = [propose(claim_id) for claim_id in (NOT_COVERED, COVERED, THIRD_PARTY)]
    assert decide(ids[1]).status_code == 200

    def page(number):
        params = {"page": number, "size": 1}
        return client.get(URL, headers=leader_headers, params=params).json()

    pages = [page(number) for number in (1, 2, 3)]
    assert [[item["id"] for item in p["items"]] for p in pages] == [[ids[0]], [ids[2]], []]
    assert {p["total"] for p in pages} == {2}
    item = pages[0]["items"][0]
    assert (item["claim_id"], item["loss_type"], item["started_by"]) == (
        NOT_COVERED,
        "fire",
        "handler1",
    )
    assert (item["action"], item["coverage_result"]) == ("CONFIRM_ROUTE", "NOT_COVERED")


def test_the_audit_log_is_complete(propose, decide, prepared_db) -> None:
    """AC-04: one audit row per decision, and it ends in the state that the claim has."""
    decide(propose(COVERED, "SETTLEMENT_OFFER", HIGHEST))
    decide(propose(NOT_COVERED), override={"action": "REFER_SIU"}, reason="x")
    decide(propose(REFERRED, "REQUEST_INFO"))
    decide(propose(REFERRED, "REQUEST_INFO"), "reject", reason="x")
    with prepared_db.connect("claimpilot_app") as app:
        rows = app.execute(
            "SELECT r.id, count(a.id), bool_and(a.actor_id = r.decided_by"
            "   AND a.action = 'RECOMMENDATION_' || r.status"
            "   AND a.after ->> 'final_action' IS NOT DISTINCT FROM r.final_action)"
            " FROM recommendations r LEFT JOIN audit_log a ON a.entity_type = 'claim'"
            "   AND a.entity_id = r.claim_id AND (a.after ->> 'recommendation_id')::bigint = r.id"
            " WHERE r.status <> 'PENDING' GROUP BY r.id"
        ).fetchall()
        assert [row[1:] for row in rows] == [(1, True)] * 4
        different = app.execute(
            "SELECT c.claim_id FROM claims c JOIN agent_runs USING (claim_id) CROSS JOIN LATERAL"
            " (SELECT after FROM audit_log WHERE entity_type = 'claim' AND entity_id = c.claim_id"
            "  ORDER BY id DESC LIMIT 1) last"
            " WHERE (last.after ->> 'status', last.after ->> 'disposition',"
            "        (last.after ->> 'settlement_offer_amount')::numeric)"
            " IS DISTINCT FROM (c.status, c.disposition, c.settlement_offer_amount)"
        ).fetchall()
        assert different == []


def test_a_pipeline_run_after_an_approval_leaves_the_decision_alone(
    client, leader_headers, propose, decide, prepared_db, tmp_path
) -> None:
    decide(propose(COVERED, "SETTLEMENT_OFFER", HIGHEST))
    decide(propose(NOT_COVERED), override={"action": "REFER_SIU"}, reason="x")
    waiting = propose(THIRD_PARTY)
    before = snapshot(prepared_db)
    url = prepared_db.sqlalchemy_url("claimpilot_pipeline").replace("+psycopg", "", 1)
    cli.run(Path(SAMPLE_DIR), "2026-12-05", PipelineConfig(database_url=url, data_dir=tmp_path))
    assert snapshot(prepared_db) == before

    queue = client.get("/api/v1/claims", headers=leader_headers, params={"queue": "SIU_REFERRAL"})
    assert [item["claim_id"] for item in queue.json()["items"]] == [NOT_COVERED]
    assert decide(waiting).status_code == 200
