"""Runs of the agent through the API: start, work in the background, end, and be read again.

The database, the look-ups and the graph are real. Only Ollama is scripted.
"""

import json
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import exc as sa_exc

from ai.agent.graph import Result
from backend.app.main import create_app
from backend.app.services import agent_runs as service
from backend.app.services import claim_changes

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("no_runs_left")]

# Both are covered, on the fast track and without anything unusual: the rules allow an offer.
CLAIM, OTHER = "CLM-S-0004", "CLM-S-0005"
LOOK_UPS = ["get_claim", "get_policy", "score_indicators", "search_wording"]


@pytest.fixture
def agent_app(config) -> Iterator:
    app = create_app(config)
    yield app
    app.state.engine.dispose()


@pytest.fixture
def api(agent_app, handler_headers) -> TestClient:
    """A signed-in handler: starting a run needs no team leader."""
    return TestClient(agent_app, headers=handler_headers, raise_server_exceptions=False)


@pytest.fixture
def script(prepared_db, ollama):
    """Give the model the replies of a good run on this claim."""

    def _script(claim_id: str = CLAIM, **changes) -> None:
        with prepared_db.connect("admin") as admin:
            policy_no, coverage, clause_ids = admin.execute(
                "SELECT policy_no, coverage_result, coverage_clause_ids"
                " FROM claims JOIN triage_scores USING (claim_id) WHERE claim_id = %s",
                (claim_id,),
            ).fetchone()
        arguments = (
            {"claim_id": claim_id},
            {"policy_no": policy_no},
            {"claim_id": claim_id},
            {"query": " ".join([*clause_ids, "CM-3.1"])},
        )
        reply = {
            "clause_ids": clause_ids,
            "coverage_result": coverage,
            "coverage_statement": "The clauses cover this.",
            "action": "SETTLEMENT_OFFER",
            "reason": "The description fits the record.",
            "next_steps": ["Ask for photographs."],
            **changes,
        }
        look_ups = [
            {"function": {"name": name, "arguments": given}}
            for name, given in zip(LOOK_UPS, arguments, strict=True)
        ]
        ollama.replies += [
            {"content": '{"found": "ordinary_accident"}'},
            {"content": "", "tool_calls": look_ups},
            {"content": json.dumps(reply)},
        ]

    return _script


def start(api, claim_id: str = CLAIM):
    return api.post(f"/api/v1/claims/{claim_id}/triage")


def started(api, claim_id: str = CLAIM) -> int:
    response = start(api, claim_id)
    assert response.status_code == 202, response.text
    return response.json()["id"]


def ended(api, run_id: int) -> dict:
    """The run as the screen sees it once it has ended."""
    for _ in range(500):
        run = api.get(f"/api/v1/agent-runs/{run_id}").json()
        if run["status"] != "RUNNING":
            return run
        time.sleep(0.02)
    raise AssertionError("the run did not end")


def workflow(api, claim_id: str = CLAIM) -> dict:
    return api.get(f"/api/v1/claims/{claim_id}").json()["workflow"]


def history(prepared_db, run_id: int) -> list[tuple]:
    """(action, actor type, has an actor, after) of the audit rows of one run."""
    with prepared_db.connect("admin") as admin:
        return admin.execute(
            "SELECT action, actor_type, actor_id IS NOT NULL, after FROM audit_log"
            " WHERE (after ->> 'agent_run_id')::bigint = %s ORDER BY id",
            (run_id,),
        ).fetchall()


# --- a good run ---------------------------------------------------------------------


def test_a_run_from_the_start_to_the_waiting_proposal(api, script, prepared_db) -> None:
    script()
    response = start(api)
    run = response.json()
    assert response.status_code == 202
    assert response.headers["Location"] == f"/api/v1/agent-runs/{run['id']}"
    assert (run["status"], run["ended_at"], run["recommendation"]) == ("RUNNING", None, None)
    assert (run["claim_id"], run["started_by"]) == (CLAIM, "handler1")

    run = ended(api, run["id"])
    assert (run["status"], run["error"]) == ("COMPLETED", None)
    assert [step["step_no"] for step in run["steps"]] == [1, 2, 3, 4, 5, 6]
    assert [step["tool_name"] for step in run["steps"]] == [None, *LOOK_UPS, None]
    assert [step["kind"] for step in run["steps"]] == ["DESCRIPTION", *["TOOL"] * 4, "REPLY"]
    assert run["steps"][1]["input"] == {"claim_id": CLAIM}
    assert run["steps"][1]["output"]["claim_id"] == CLAIM
    assert [step["error"] for step in run["steps"]] == [None] * 6

    proposal = run["recommendation"]
    assert (proposal["status"], proposal["action"]) == ("PENDING", "SETTLEMENT_OFFER")
    assert proposal["citations"] and proposal["next_steps"] == ["Ask for photographs."]
    now = workflow(api)
    assert (now["status"], now["disposition"]) == ("AWAITING_APPROVAL", None)
    assert (now["latest_run_id"], now["updated_by"]) == (run["id"], None)


def test_the_route_and_the_amount_come_from_the_rules(api, script, prepared_db) -> None:
    script()
    proposal = ended(api, started(api))["recommendation"]
    with prepared_db.connect("admin") as admin:
        route, highest = admin.execute(
            "SELECT preliminary_route, (estimated_amount - excess_applicable)::text"
            " FROM claims JOIN triage_scores USING (claim_id) WHERE claim_id = %s",
            (CLAIM,),
        ).fetchone()
    assert (proposal["proposed_route"], proposal["proposed_amount"]) == (route, highest)


def test_an_action_without_a_route_or_an_amount(api, script) -> None:
    script(action="REQUEST_INFO")
    proposal = ended(api, started(api))["recommendation"]
    assert proposal["action"] == "REQUEST_INFO"
    assert (proposal["proposed_route"], proposal["proposed_amount"]) == (None, None)


def test_a_leader_can_approve_what_the_agent_proposed(api, script, leader_headers) -> None:
    script()
    run = ended(api, started(api))
    url = f"/api/v1/recommendations/{run['recommendation']['id']}/approve"
    assert api.post(url, headers=leader_headers, json={}).status_code == 200
    decided = ended(api, run["id"])["recommendation"]
    assert (decided["status"], decided["decided_by"]) == ("APPROVED", "teamlead1")
    assert workflow(api)["status"] == "DISPOSITIONED"
    assert start(api).status_code == 409


def test_steps_can_be_read_while_the_run_works(api, script, ollama) -> None:
    script()
    ollama.wait_at_reply(3)
    run_id = started(api)
    ollama.reached.wait(10)
    run = api.get(f"/api/v1/agent-runs/{run_id}").json()
    ollama.go_on.set()
    assert (run["status"], len(run["steps"])) == ("RUNNING", 5)
    assert ended(api, run_id)["status"] == "COMPLETED"


# --- who may start, and when --------------------------------------------------------


def test_a_second_start_while_the_agent_works(api, script, ollama, prepared_db) -> None:
    script()
    ollama.wait_at_reply(1)
    run_id = started(api)
    assert workflow(api)["status"] == "UNDER_TRIAGE"
    response = start(api)
    ollama.go_on.set()
    assert (response.status_code, response.json()["error"]["message"]) == (
        409,
        "The agent is already working on this claim",
    )
    assert ended(api, run_id)["status"] == "COMPLETED"
    waiting = start(api)
    assert (waiting.status_code, "waits for a decision" in waiting.text) == (409, True)
    with prepared_db.connect("admin") as admin:
        assert admin.execute("SELECT count(*) FROM agent_runs").fetchone() == (1,)


def test_two_starts_at_the_same_moment(agent_app, handler_headers, monkeypatch) -> None:
    """The second waits for the first and sees its run. The unique index is the second guard."""
    monkeypatch.setattr(service.AgentWorker, "submit", lambda *_: None)
    real, both = service.state, threading.Barrier(2)

    def slow(claim):
        time.sleep(0.3)
        return real(claim)

    monkeypatch.setattr(service, "state", slow)

    def post(_):
        client = TestClient(agent_app, headers=handler_headers, raise_server_exceptions=False)
        both.wait()
        response = start(client)
        return response.status_code, (response.json()["error"] or {}).get("message", "")

    with ThreadPoolExecutor(2) as pool:
        answers = sorted(pool.map(post, range(2)))
    assert answers == [(202, ""), (409, service.BUSY["UNDER_TRIAGE"])]


def test_unknown_claims_and_runs(api) -> None:
    assert start(api, "CLM-S-9999").status_code == 404
    assert api.get("/api/v1/agent-runs/999999999").status_code == 404
    assert api.get("/api/v1/agent-runs/0").status_code == 422
    assert workflow(api)["latest_run_id"] is None


def test_a_claim_without_rule_results_cannot_be_triaged(api, prepared_db) -> None:
    with prepared_db.connect("admin") as admin:
        admin.execute("CREATE TABLE kept AS TABLE triage_scores")
        admin.execute("DELETE FROM triage_scores WHERE claim_id = %s", (CLAIM,))
    try:
        response = start(api)
    finally:
        with prepared_db.connect("admin") as admin:
            admin.execute(
                "INSERT INTO triage_scores SELECT * FROM kept WHERE claim_id = %s", (CLAIM,)
            )
            admin.execute("DROP TABLE kept")
    assert (response.status_code, response.json()["error"]["message"]) == (
        409,
        "The rules have not run on this claim yet",
    )


def test_one_run_after_the_other(api, script, ollama) -> None:
    """The second run waits: the model gets no question about it before the first has ended."""
    script(CLAIM)
    ollama.wait_at_reply(1)
    first, second = started(api, CLAIM), started(api, OTHER)
    ollama.reached.wait(10)
    time.sleep(0.2)
    assert ollama.asked == 1
    assert api.get(f"/api/v1/agent-runs/{second}").json()["steps"] == []
    script(OTHER)
    ollama.go_on.set()
    runs = [ended(api, run_id) for run_id in (first, second)]
    assert [run["status"] for run in runs] == ["COMPLETED", "COMPLETED"]
    assert runs[0]["ended_at"] < runs[1]["steps"][0]["created_at"]


# --- a run that fails ---------------------------------------------------------------


def test_without_an_answer_from_ollama_the_claim_is_free_again(api, script, prepared_db) -> None:
    run = ended(api, started(api))  # nothing scripted: Ollama answers with an error
    assert (run["status"], run["error"]) == ("FAILED", "The language model does not answer")
    assert run["recommendation"] is None
    assert workflow(api)["status"] == "NEW"
    script()
    assert ended(api, started(api))["status"] == "COMPLETED"  # and it can be tried again


@pytest.mark.parametrize("config_changes", [{"agent_time_limit_seconds": 1}])
def test_the_time_limit_is_a_setting(config, handler_headers, script, ollama, config_changes):
    app = create_app(config.model_copy(update=config_changes))
    api = TestClient(app, headers=handler_headers)
    script()
    ollama.wait_at_reply(2)
    began = time.monotonic()
    run = ended(api, started(api))
    ollama.go_on.set()
    app.state.engine.dispose()
    assert time.monotonic() - began < 3
    assert (run["status"], run["error"]) == ("TIMED_OUT", "The time limit was reached")
    assert [step["kind"] for step in run["steps"]] == ["DESCRIPTION"]
    assert workflow(api)["status"] == "NEW"


def test_a_model_that_never_gives_a_usable_reply(api, ollama) -> None:
    ollama.replies = [{"content": "Hello"}] * 20
    run = ended(api, started(api))
    assert run["status"] == "STEP_LIMIT"
    assert "No usable proposal after 8 calls" in run["error"]
    assert (len(run["steps"]), workflow(api)["status"]) == (8, "NEW")


def test_a_failed_run_after_a_request_for_information(api, script, leader_headers) -> None:
    script(action="REQUEST_INFO")
    run = ended(api, started(api))
    url = f"/api/v1/recommendations/{run['recommendation']['id']}/approve"
    assert api.post(url, headers=leader_headers, json={}).status_code == 200
    assert workflow(api)["status"] == "INFO_REQUESTED"
    assert ended(api, started(api))["status"] == "FAILED"
    assert workflow(api)["status"] == "INFO_REQUESTED"


@pytest.mark.parametrize("broken", ["read_claim_file", "_save_proposal"])
def test_an_unexpected_error_ends_the_run_and_the_next_one_works(
    api, script, monkeypatch, broken, ollama
) -> None:
    def fail(*_):
        raise sa_exc.OperationalError("SELECT secret", {}, Exception("connection lost"))

    script()
    with monkeypatch.context() as patch:
        patch.setattr(service, broken, fail)
        run = ended(api, started(api))
    assert (run["status"], run["error"]) == ("FAILED", "An unexpected error ended the run")
    assert workflow(api)["status"] == "NEW"
    ollama.replies.clear()
    script()
    assert ended(api, started(api))["status"] == "COMPLETED"


def test_a_restart_ends_the_runs_that_it_cut_off(
    config, handler_headers, prepared_db, monkeypatch
) -> None:
    monkeypatch.setattr(service.AgentWorker, "submit", lambda *_: None)  # stopped before the work
    before, after = create_app(config), create_app(config)
    old = TestClient(before, headers=handler_headers)
    run_ids = [started(old, CLAIM), started(old, OTHER)]
    with TestClient(after, headers=handler_headers) as new:  # `with` runs the start-up
        for run_id, claim_id in zip(run_ids, (CLAIM, OTHER), strict=True):
            run = new.get(f"/api/v1/agent-runs/{run_id}").json()
            assert (run["status"], run["error"]) == ("FAILED", service.RESTARTED)
            assert run["ended_at"] is not None
            assert workflow(new, claim_id)["status"] == "NEW"
    assert [row[0] for row in history(prepared_db, run_ids[0])] == [
        "AGENT_RUN_STARTED",
        "AGENT_RUN_FAILED",
    ]
    # What the old process still wanted to save comes too late and changes nothing.
    with before.state.session_factory.begin() as session:
        late = Result("TIMED_OUT", error="late")
        service.finish_run(session, run_ids[0], late, None, request_id=None)
    assert len(history(prepared_db, run_ids[0])) == 2
    for app in (before, after):
        app.state.engine.dispose()


# --- the audit log (AC-04) ----------------------------------------------------------


def test_every_status_change_of_a_run_has_its_audit_row(api, script, prepared_db) -> None:
    script()
    good = started(api)
    proposal = ended(api, good)["recommendation"]
    failed = started(api, OTHER)
    ended(api, failed)

    start_row, end_row = history(prepared_db, good)
    assert start_row[:3] == ("AGENT_RUN_STARTED", "user", True)
    assert start_row[3]["status"] == "UNDER_TRIAGE"
    assert end_row[:3] == ("AGENT_RUN_COMPLETED", "system", False)
    assert end_row[3]["status"] == "AWAITING_APPROVAL"
    assert end_row[3]["recommendation_id"] == proposal["id"]
    assert end_row[3]["proposed_action"] == "SETTLEMENT_OFFER"

    start_row, end_row = history(prepared_db, failed)
    assert end_row[:3] == ("AGENT_RUN_FAILED", "system", False)
    assert (end_row[3]["status"], end_row[3]["run_status"]) == ("NEW", "FAILED")
    assert end_row[3]["error"] == "The language model does not answer"

    items = api.get(f"/api/v1/claims/{CLAIM}/audit").json()["items"]
    actions = [item["action"] for item in items]
    assert {"AGENT_RUN_STARTED", "AGENT_RUN_COMPLETED"} <= set(actions)


def test_the_log_lines_of_a_run_and_its_audit_rows_share_the_request_id(
    api, script, prepared_db, caplog
) -> None:
    script()
    with caplog.at_level("INFO", logger="backend.agent"):
        response = start(api)
        run_id = response.json()["id"]
        ended(api, run_id)
        for _ in range(100):  # the line comes just after the commit
            if any(record.message == "run ended" for record in caplog.records):
                break
            time.sleep(0.01)
    fields = [r.fields for r in caplog.records if r.message == "run ended"]
    assert fields[0]["run_id"] == run_id and fields[0]["steps"] == 6
    with prepared_db.connect("admin") as admin:
        ids = admin.execute(
            "SELECT DISTINCT request_id::text FROM audit_log"
            " WHERE (after ->> 'agent_run_id')::bigint = %s",
            (run_id,),
        ).fetchall()
    assert ids == [(response.headers["X-Request-ID"],)]


def test_without_its_audit_row_a_run_does_not_start(api, prepared_db, monkeypatch) -> None:
    def failing_insert(_):
        raise sa_exc.OperationalError("INSERT", {}, Exception("connection lost"))

    monkeypatch.setattr(claim_changes, "insert", failing_insert)
    assert start(api).status_code == 503
    with prepared_db.connect("admin") as admin:
        assert admin.execute("SELECT count(*) FROM agent_runs").fetchone() == (0,)
    assert workflow(api)["status"] == "NEW"
