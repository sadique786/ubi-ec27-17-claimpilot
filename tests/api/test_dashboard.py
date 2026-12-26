"""M3.4: batch metrics, live workload, quality checks, run history."""

import uuid
from collections import Counter
from decimal import Decimal

import pytest

from tests.api.conftest import login

pytestmark = pytest.mark.db

API = "/api/v1"
CHECKS = 7


@pytest.fixture
def get(client, handler_headers):
    def fetch(path: str, **params) -> dict:
        response = client.get(API + path, headers=handler_headers, params=params)
        assert response.status_code == 200, response.text
        return response.json()

    return fetch


@pytest.fixture
def leader_headers(client) -> dict[str, str]:
    return {"Authorization": f"Bearer {login(client, 'teamlead1').json()['access_token']}"}


@pytest.fixture
def add_run(prepared_db):
    """Store a run as the pipeline would; removed afterwards."""
    added = []

    def add(status: str, ended: str | None, check: str | None = None) -> str:
        run_id = str(uuid.uuid4())
        with prepared_db.connect("claimpilot_pipeline") as pipeline:
            pipeline.execute(
                "INSERT INTO pipeline_runs (run_id, params, params_hash, started_at, ended_at,"
                " status) VALUES (%s, '{}', 'x', now() + interval '1 hour', "
                " now() + %s::interval, %s)",
                (run_id, ended, status),
            )
            if check:
                pipeline.execute(
                    "INSERT INTO dq_results (run_id, check_name, layer, severity, passed,"
                    " checked_count, failed_count, sample_ids)"
                    " VALUES (%s, %s, 'gold', 'BLOCK', false, 5, 1, '[\"CLM-X\"]')",
                    (run_id, check),
                )
        added.append(run_id)
        return run_id

    yield add
    with prepared_db.connect("admin") as admin:
        admin.execute("DELETE FROM dq_results WHERE run_id = ANY(%s::uuid[])", (added,))
        admin.execute("DELETE FROM pipeline_runs WHERE run_id = ANY(%s::uuid[])", (added,))


# --- metrics ------------------------------------------------------------------------


def test_queue_metrics_equal_the_claims_in_the_queue(get) -> None:
    """Recomputed from GET /claims, which reads another table."""
    claims = get("/claims", size=100)["items"]
    metrics = get("/metrics/queues")
    assert metrics["total_claims"] == len(claims)
    assert metrics["run_id"] and metrics["as_of"]

    for block, field in (("by_route", "preliminary_route"), ("by_loss_type", "loss_type")):
        assert {row[field] for row in metrics[block]} == {claim[field] for claim in claims}
        for row in metrics[block]:
            group = [claim for claim in claims if claim[field] == row[field]]
            assert row["claim_count"] == len(group)
            average = sum(Decimal(claim["estimated_amount"]) for claim in group) / len(group)
            assert abs(Decimal(row["avg_estimate"]) - average) <= Decimal("0.01")
            rate = Decimal(sum(bool(claim["indicator_codes"]) for claim in group)) / len(group)
            assert abs(Decimal(row["indicator_rate"]) - rate) <= Decimal("0.0001")

    expected = Counter(
        (f"{claim['reported_at'][:7]}-01", claim["preliminary_route"]) for claim in claims
    )
    by_month = metrics["by_month"]
    assert {(r["month"], r["preliminary_route"]): r["claim_count"] for r in by_month} == expected
    assert [r["month"] for r in by_month] == sorted(r["month"] for r in by_month)


def test_workload_follows_a_decision_and_batch_metrics_do_not(get, prepared_db) -> None:
    def workload() -> Counter:
        body = get("/metrics/workload")
        counts = Counter({(i["queue"], i["status"]): i["claim_count"] for i in body["items"]})
        assert body["total_claims"] == counts.total() == get("/claims")["total"]
        return counts

    before, batch_before = workload(), get("/metrics/queues")
    route = get("/claims/CLM-S-0001")["assessment"]["preliminary_route"]
    with prepared_db.connect("claimpilot_app") as app:
        app.execute(
            "UPDATE claims SET status = 'DISPOSITIONED', disposition = 'SIU_REFERRAL'"
            " WHERE claim_id = 'CLM-S-0001'"
        )
    try:
        change = Counter(workload())
        change.subtract(before)
        assert {key: count for key, count in change.items() if count} == {
            (route, "NEW"): -1,
            ("SIU_REFERRAL", "DISPOSITIONED"): 1,
        }
        assert get("/metrics/queues") == batch_before
    finally:
        with prepared_db.connect("claimpilot_app") as app:
            app.execute(
                "UPDATE claims SET status = 'NEW', disposition = NULL WHERE claim_id = 'CLM-S-0001'"
            )


# --- quality checks -----------------------------------------------------------------


def test_latest_quality_report_has_the_seven_checks(get) -> None:
    report = get("/data-quality/latest")
    assert report["run"]["status"] == "PUBLISHED"
    assert len({check["check_name"] for check in report["checks"]}) == CHECKS
    for check in report["checks"]:
        assert check["passed"] == (check["failed_count"] == 0)
        assert len(check["sample_ids"]) == min(check["failed_count"], 20)
    assert any(not check["passed"] for check in report["checks"])  # the sample has defects


def test_a_failed_run_is_shown_and_a_running_one_is_not(get, add_run) -> None:
    metrics = get("/metrics/queues")
    failed = add_run("FAILED", "2 hours", check="one_route_per_claim")
    add_run("RUNNING", None)
    report = get("/data-quality/latest")
    assert (report["run"]["run_id"], report["run"]["status"]) == (failed, "FAILED")
    assert [check["sample_ids"] for check in report["checks"]] == [["CLM-X"]]
    assert get("/metrics/queues") == metrics  # still the last published run


# --- run history --------------------------------------------------------------------


def test_run_history_is_for_team_leaders(client, handler_headers, leader_headers) -> None:
    url = f"{API}/pipeline/runs"
    refused = client.get(url, headers=handler_headers)
    assert (refused.status_code, refused.json()["error"]["code"]) == (403, "FORBIDDEN")
    assert client.get(url, headers=leader_headers).status_code == 200


def test_run_history_newest_first_with_paging(client, leader_headers, add_run) -> None:
    def runs(**params) -> dict:
        return client.get(f"{API}/pipeline/runs", headers=leader_headers, params=params).json()

    before = runs(size=100)
    published = before["items"][-1]
    assert published["status"] == "PUBLISHED"
    assert published["params"]["run_date"] == "2026-12-05"
    assert set(published["checksums"]) == {"bronze", "silver", "gold"}
    assert published["rows_gold"] > 0

    running = add_run("RUNNING", None)
    after = runs(size=1)
    assert (after["total"], after["items"][0]["run_id"]) == (before["total"] + 1, running)
    assert after["items"][0]["ended_at"] is None
    assert runs(size=1, page=2)["items"][0] == before["items"][0]


# --- before the first run -----------------------------------------------------------


def test_empty_database_gives_empty_answers_not_errors(
    client, handler_headers, monkeypatch
) -> None:
    from backend.app.db.queries import dashboard

    for name in ("queue_metrics", "workload"):
        monkeypatch.setattr(dashboard, name, lambda session: [])
    monkeypatch.setattr(dashboard, "latest_finished_run", lambda session: None)

    def body(path: str) -> dict:
        return client.get(API + path, headers=handler_headers).json()

    metrics = body("/metrics/queues")
    assert (metrics["run_id"], metrics["total_claims"], metrics["by_route"]) == (None, 0, [])
    assert body("/metrics/workload")["items"] == []
    assert body("/data-quality/latest") == {"run": None, "checks": []}
