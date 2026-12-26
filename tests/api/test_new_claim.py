"""M3.3: capture one claim, all or nothing, with the same result as the batch."""

import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import exc as sa_exc
from sqlalchemy import insert
from sqlalchemy.orm import Session

from backend.app.db.models import AuditEntry, Claim, TriagedClaim, TriageScore
from backend.app.services import fnol
from pipelines import cli
from pipelines.config import PipelineConfig
from tests.api.conftest import SAMPLE_DIR

pytestmark = pytest.mark.db

CLAIMS = "/api/v1/claims"
FNOL = f"{CLAIMS}/fnol"
VALID = {
    "policy_no": "POL-S-0001",
    "loss_date": "2026-06-15",
    "loss_type": "collision",
    "circumstance": "none_reported",
    "description": "Hit a gate post while parking",
    "estimated_amount": "1234.50",
    "injuries": False,
    "third_party": False,
    "police_report_no": None,
    "confirm_duplicate": False,
}
TABLES = ("claims", "triage_scores", "claims_triage_view", "audit_log")


@pytest.fixture(autouse=True)
def remove_online_claims(prepared_db):
    """Other tests expect only the sample. Audit rows cannot be removed, by design."""
    yield
    with prepared_db.connect("admin") as admin:
        for table in ("claims_triage_view", "triage_scores", "claims"):
            admin.execute(
                f"DELETE FROM {table} WHERE claim_id LIKE 'CLM-API-%'"  # noqa: S608 - fixed names
            )


@pytest.fixture
def send(client, handler_headers):
    def post(**changes):
        return client.post(FNOL, headers=handler_headers, json={**VALID, **changes})

    return post


def counts(db) -> dict[str, int]:
    with db.connect("claimpilot_app") as app:
        return {
            table: app.execute(f"SELECT count(*) FROM {table}").fetchone()[0]  # noqa: S608
            for table in TABLES
        }


def error_of(response, status: int) -> dict:
    assert response.status_code == status, response.text
    return response.json()["error"]


# --- a saved claim ------------------------------------------------------------------


def test_a_new_claim_is_scored_and_can_be_opened(client, handler_headers, send) -> None:
    before = datetime.now(UTC)
    response = send()
    assert response.status_code == 201, response.text
    body = response.json()
    claim_id = body["claim"]["claim_id"]
    assert re.fullmatch(r"CLM-API-\d{6}", claim_id)
    assert before <= datetime.fromisoformat(body["claim"]["reported_at"]) <= datetime.now(UTC)
    assert body["claim"]["source"] == "api"
    for field in set(VALID) - {"confirm_duplicate"}:
        assert body["claim"][field] == VALID[field], field
    assert body["policy"]["policy_no"] == VALID["policy_no"]
    assert body["assessment"]["preliminary_route"]
    assert body["assessment"]["coverage_clause_ids"]
    assert (body["workflow"]["status"], body["workflow"]["version"]) == ("NEW", 1)

    assert response.headers["Location"] == f"{CLAIMS}/{claim_id}"
    assert client.get(response.headers["Location"], headers=handler_headers).json() == body
    found = client.get(CLAIMS, headers=handler_headers, params={"q": claim_id}).json()
    assert [claim["claim_id"] for claim in found["items"]] == [claim_id]


def test_audit_row_has_the_user_the_request_and_the_json_as_sent(client, handler_headers) -> None:
    sent = {**VALID, "estimated_amount": 99.5, "description": "  spaces are kept  "}
    response = client.post(
        FNOL, headers={**handler_headers, "X-Request-ID": "fnol-test-1"}, json=sent
    )
    claim = response.json()["claim"]
    assert (claim["description"], claim["estimated_amount"]) == ("spaces are kept", "99.50")
    history = client.get(f"{CLAIMS}/{claim['claim_id']}/audit", headers=handler_headers).json()
    (entry,) = history["items"]
    assert (entry["action"], entry["actor_type"], entry["actor"], entry["request_id"]) == (
        "CLAIM_CREATED",
        "user",
        "handler1",
        "fnol-test-1",
    )
    assert entry["before"] is None
    assert entry["after"]["submitted"] == sent
    assert entry["after"]["status"] == "NEW"


def test_batch_run_gives_an_online_claim_the_same_result(
    client, handler_headers, prepared_db, tmp_path
) -> None:
    """ER-A: every stored value stays equal, for each loss type and for repeated claims."""
    created = []
    for loss_type in ("collision", "theft", "fire", "windscreen", "flood", "third_party_injury"):
        body = {**VALID, "loss_type": loss_type, "estimated_amount": "9500"}
        response = client.post(FNOL, headers=handler_headers, json=body)
        assert response.status_code == 201, response.text
        created.append(response.json())
    codes = {i["code"] for claim in created for i in claim["assessment"]["indicators"]}
    assert "FREQUENT_CLAIMS" in codes  # the earlier claims on the policy were counted

    def gold_rows() -> list:
        with prepared_db.connect("claimpilot_app") as app:
            rows = []
            for table in ("triage_scores", "claims_triage_view"):
                rows += app.execute(
                    f"SELECT to_jsonb(t) - 'run_id' - 'computed_at' - 'published_at' FROM {table} t"  # noqa: S608, E501
                    " WHERE claim_id LIKE 'CLM-API-%' ORDER BY claim_id"
                ).fetchall()
            return rows

    online = gold_rows()
    assert len(online) == 2 * len(created)
    url = prepared_db.sqlalchemy_url("claimpilot_pipeline").replace("+psycopg", "", 1)
    cli.run(Path(SAMPLE_DIR), "2026-12-05", PipelineConfig(database_url=url, data_dir=tmp_path))
    assert gold_rows() == online


def test_loss_outside_the_policy_period_is_accepted_and_scored(send) -> None:
    for loss_date in ("2001-01-01", "0001-01-01"):
        response = send(loss_date=loss_date)
        assert response.status_code == 201, response.text
        assert response.json()["assessment"]["coverage_result"] != "COVERED"


# --- refused requests ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"policy_no": "POL-NOT-THERE"}, "policy_no"),
        ({"policy_no": "' OR 1=1 --"}, "policy_no"),
        ({"loss_date": "15/06/2026"}, "loss_date"),
        ({"loss_date": "2026-02-30"}, "loss_date"),
        ({"loss_date": 0}, "loss_date"),
        ({"loss_date": "2026-06-15T10:00:00Z"}, "loss_date"),
        ({"loss_type": "meteor"}, "loss_type"),
        ({"circumstance": None}, "circumstance"),
        ({"description": "   "}, "description"),
        ({"description": "\x1c"}, "description"),
        ({"description": "x" * 2001}, "description"),
        ({"description": "a\x00b"}, "description"),
        ({"estimated_amount": 0}, "estimated_amount"),
        ({"estimated_amount": "500000.01"}, "estimated_amount"),
        ({"estimated_amount": "10.005"}, "estimated_amount"),
        ({"estimated_amount": "NaN"}, "estimated_amount"),
        ({"injuries": "yes"}, "injuries"),
        ({"police_report_no": "x" * 51}, "police_report_no"),
        ({"claim_id": "CLM-000001"}, "claim_id"),
        ({"reported_at": "2026-06-15T10:00:00Z"}, "reported_at"),
        ({"status": "DISPOSITIONED"}, "status"),
    ],
)
def test_bad_input_is_422_names_the_field_and_saves_nothing(
    send, prepared_db, changes, field
) -> None:
    before = counts(prepared_db)
    error = error_of(send(**changes), 422)
    assert [detail["field"] for detail in error["details"]] == [f"body.{field}"]
    assert counts(prepared_db) == before


def test_half_a_surrogate_pair_is_422(client, handler_headers) -> None:
    body = json.dumps({**VALID, "description": "half \ud800"})
    headers = {**handler_headers, "Content-Type": "application/json"}
    error_of(client.post(FNOL, headers=headers, content=body), 422)


@pytest.mark.parametrize("body", ["", "not json", "[]", "null", '"text"'])
@pytest.mark.parametrize("content_type", ["application/json", "text/plain"])
def test_a_body_that_is_not_a_claim_is_422(client, handler_headers, body, content_type) -> None:
    headers = {**handler_headers, "Content-Type": content_type}
    error_of(client.post(FNOL, headers=headers, content=body), 422)


@pytest.mark.parametrize("field", sorted(set(VALID) - {"police_report_no", "confirm_duplicate"}))
def test_every_fact_must_be_stated(client, handler_headers, field) -> None:
    body = {key: value for key, value in VALID.items() if key != field}
    error = error_of(client.post(FNOL, headers=handler_headers, json=body), 422)
    assert error["details"][0]["field"] == f"body.{field}"


def test_future_loss_date_is_refused_and_today_is_accepted(send) -> None:
    today = datetime.now(UTC).date()
    error = error_of(send(loss_date=(today + timedelta(days=2)).isoformat()), 422)
    assert error["details"][0]["field"] == "body.loss_date"
    assert send(loss_date=today.isoformat()).status_code == 201


def test_limits_are_inclusive(send) -> None:
    longest = send(estimated_amount=500_000, description="x" * 2000)
    assert longest.status_code == 201, longest.text


def test_no_login_no_claim(client, prepared_db) -> None:
    before = counts(prepared_db)
    assert error_of(client.post(FNOL, json=VALID), 401)["code"] == "UNAUTHENTICATED"
    assert counts(prepared_db) == before


# --- repeated incident --------------------------------------------------------------


def test_repeated_incident_is_409_until_confirmed(send, prepared_db) -> None:
    first = send().json()["claim"]["claim_id"]
    before = counts(prepared_db)
    error = error_of(send(description="Same event, other words"), 409)
    assert error["details"] == [{"field": "existing_claim_id", "problem": first}]
    assert counts(prepared_db) == before

    confirmed = send(confirm_duplicate=True)
    assert confirmed.status_code == 201
    assert confirmed.json()["claim"]["claim_id"] != first
    assert send(loss_date="2026-06-14").status_code == 201  # another day
    assert send(loss_type="fire").status_code == 201  # another kind of loss


def test_a_batch_claim_counts_as_the_same_incident(client, handler_headers, send) -> None:
    stored = client.get(f"{CLAIMS}/CLM-S-0001", headers=handler_headers).json()["claim"]
    same = {key: stored[key] for key in ("policy_no", "loss_date", "loss_type")}
    error = error_of(send(**same), 409)
    assert error["details"][0]["problem"].startswith("CLM-S-")


def test_two_identical_requests_at_once_give_one_claim(
    app, handler_headers, prepared_db, monkeypatch
) -> None:
    """The first request pauses after reading the policy's claims. Without the lock the
    second would read the same claims and save a second one."""
    real, both_started = fnol.process_fnol, threading.Barrier(2)

    def slow(*args):
        time.sleep(0.5)
        return real(*args)

    monkeypatch.setattr(fnol, "process_fnol", slow)

    def post(_):
        client = TestClient(app, raise_server_exceptions=False)
        both_started.wait()
        return client.post(FNOL, headers=handler_headers, json=VALID).status_code

    before = counts(prepared_db)
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(post, range(2))) == [201, 409]
    assert counts(prepared_db) == {table: count + 1 for table, count in before.items()}


# --- all or nothing -----------------------------------------------------------------


@pytest.mark.parametrize("model", [Claim, TriageScore, TriagedClaim, AuditEntry])
def test_a_failure_at_any_write_leaves_no_row(send, prepared_db, monkeypatch, model) -> None:
    before = counts(prepared_db)

    def failing_insert(target):
        if target is model:
            raise sa_exc.OperationalError("INSERT", {}, Exception("connection lost"))
        return insert(target)

    monkeypatch.setattr(fnol, "insert", failing_insert)
    error_of(send(), 503)
    assert counts(prepared_db) == before


def test_a_failed_commit_is_an_error_and_leaves_no_row(send, prepared_db, monkeypatch) -> None:
    before = counts(prepared_db)

    def broken_commit(self):
        raise sa_exc.OperationalError("COMMIT", {}, Exception("connection lost"))

    with monkeypatch.context() as patch:
        patch.setattr(Session, "commit", broken_commit)
        error_of(send(), 503)
    assert counts(prepared_db) == before
