"""Gold, the seven checks and process_fnol against a real PostgreSQL (AC-02, 6.4, ER-A,
ER-E). Uses the committed generated sample: 50 policies, 100 claims."""

import json
import shutil
from datetime import UTC
from pathlib import Path

import pytest
from psycopg.rows import dict_row

from pipelines import cli, gold, publish, quality
from pipelines.config import PipelineConfig
from pipelines.fnol import process_fnol

pytestmark = pytest.mark.db

SAMPLE = Path(__file__).resolve().parents[2] / "data" / "sample" / "bronze"
RUN_DATE = "2026-12-05"


@pytest.fixture(scope="module")
def config(test_db, tmp_path_factory) -> PipelineConfig:
    url = test_db.sqlalchemy_url("claimpilot_pipeline")
    return PipelineConfig(
        database_url=url.replace("postgresql+psycopg://", "postgresql://", 1),
        data_dir=tmp_path_factory.mktemp("data"),
    )


@pytest.fixture(scope="module")
def first_run(config) -> dict:
    return cli.run(SAMPLE, RUN_DATE, config)


def _rows(test_db, sql: str, params=None) -> list[dict]:
    with test_db.connect("admin") as conn, conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(sql, params).fetchall()


def _gold_hash(test_db, run_id: str) -> str:
    row = _rows(test_db, "SELECT checksums FROM pipeline_runs WHERE run_id = %s", (run_id,))
    return row[0]["checksums"]["gold"]["content"]


def test_every_stored_claim_has_exactly_one_route(test_db, first_run) -> None:
    counts = _rows(
        test_db,
        "SELECT (SELECT count(*) FROM claims) AS claims,"
        " (SELECT count(*) FROM triage_scores) AS scored,"
        " (SELECT count(*) FROM claims_triage_view) AS gold,"
        " (SELECT count(*) FROM claims JOIN triage_scores USING (claim_id)"
        "  JOIN claims_triage_view g USING (claim_id)) AS joined",
    )[0]
    assert len(set(counts.values())) == 1
    assert first_run["claims_in_gold"] == counts["claims"] >= 100
    assert sum(first_run["routes"].values()) == counts["claims"]


def test_queue_metrics_add_up_to_the_claims(test_db, first_run) -> None:
    row = _rows(
        test_db,
        "SELECT sum(claim_count) AS total, (SELECT count(*) FROM claims_triage_view) AS gold,"
        " count(DISTINCT run_id) AS runs FROM queue_metrics",
    )[0]
    assert row["total"] == row["gold"]
    assert row["runs"] == 1


def test_seven_checks_are_saved_and_match_the_truth_file(test_db, first_run) -> None:
    truth = json.loads((SAMPLE / "truth.json").read_text())["claim_ids"]
    rows = _rows(test_db, "SELECT * FROM dq_results WHERE run_id = %s", (first_run["run_id"],))
    failed = {row["check_name"]: row["sample_ids"] for row in rows}
    assert failed == {
        "loss_date_within_policy_period": truth["loss_outside_period"],
        "policy_number_exists": truth["unknown_policy"],
        "vehicle_registration_format": truth["malformed_registration"],
        "no_duplicate_claims": truth["repeated_incident"],
        "estimate_plausible": truth["zero_estimate"],
        "dates_in_order": truth["loss_after_report"],
        "one_route_per_claim": [],
    }
    assert {row["check_name"] for row in rows if row["severity"] == "BLOCK"} == {
        "one_route_per_claim"
    }


def test_rerun_gives_identical_gold(test_db, config, first_run) -> None:
    second = cli.run(SAMPLE, RUN_DATE, config)
    assert second["claims_inserted"] == second["claims_changed_and_ignored"] == 0
    assert _gold_hash(test_db, second["run_id"]) == _gold_hash(test_db, first_run["run_id"])
    runs = _rows(test_db, "SELECT DISTINCT run_id::text FROM claims_triage_view")
    assert [row["run_id"] for row in runs] == [second["run_id"]]


def test_online_claim_equals_its_stored_batch_result(test_db, first_run) -> None:
    """ER-A, against what PostgreSQL holds: types and rounding included."""
    with test_db.connect("claimpilot_pipeline") as conn:
        policies = publish._stored_policies(conn)
        claims = publish._stored_claims(conn)
    for record in json.loads((SAMPLE / "fnol.json").read_text()):
        policy = policies.get(record["policy_no"])
        earlier = [c for c in claims.values() if policy and c["policy_no"] == policy["policy_no"]]
        online = process_fnol(record, policy, earlier)
        claim_id = record["claim_id"]
        assert online.claim == claims[claim_id]
        for table, expected in (
            ("triage_scores", online.gold.triage),
            ("claims_triage_view", online.gold.view),
        ):
            stored = _rows(test_db, f"SELECT * FROM {table} WHERE claim_id = %s", (claim_id,))[0]  # noqa: S608
            for name in ("reported_at", "sla_due_at"):
                if name in stored:
                    stored[name] = stored[name].astimezone(UTC)
            assert {name: stored[name] for name in expected} == expected


def _with_new_claim(tmp_path: Path, claim_id: str) -> Path:
    changed = tmp_path / "input"
    shutil.copytree(SAMPLE, changed)
    records = json.loads((changed / "fnol.json").read_text())
    records.append({**records[0], "claim_id": claim_id, "loss_date": "2026-01-15"})
    (changed / "fnol.json").write_text(json.dumps(records))
    return changed


def test_claim_without_a_route_stops_the_publish(
    test_db, config, first_run, monkeypatch, tmp_path
) -> None:
    before = _rows(test_db, "SELECT DISTINCT run_id FROM claims_triage_view")
    build_all = gold.build_all
    monkeypatch.setattr(
        gold,
        "build_all",
        lambda *args: [r for r in build_all(*args) if r.triage["claim_id"] != "CLM-NO-ROUTE"],
    )
    with pytest.raises(quality.QualityGateError, match="one_route_per_claim failed for 1"):
        cli.run(_with_new_claim(tmp_path, "CLM-NO-ROUTE"), RUN_DATE, config)

    assert not _rows(test_db, "SELECT 1 FROM claims WHERE claim_id = 'CLM-NO-ROUTE'")
    assert _rows(test_db, "SELECT DISTINCT run_id FROM claims_triage_view") == before
    saved = _rows(
        test_db,
        "SELECT r.status, d.check_name, d.sample_ids FROM pipeline_runs r"
        " JOIN dq_results d USING (run_id) WHERE r.started_at ="
        " (SELECT max(started_at) FROM pipeline_runs)",
    )
    assert len(saved) == 7
    assert {row["status"] for row in saved} == {"FAILED"}
    assert next(r for r in saved if r["check_name"] == "one_route_per_claim")["sample_ids"] == [
        "CLM-NO-ROUTE"
    ]


def test_claim_id_with_different_facts_is_ignored_and_reported(
    test_db, config, first_run, tmp_path
) -> None:
    changed = tmp_path / "input"
    shutil.copytree(SAMPLE, changed)
    records = json.loads((changed / "fnol.json").read_text())
    target = records[0]["claim_id"]
    records[0]["description"] = "a different story"
    (changed / "fnol.json").write_text(json.dumps(records))

    summary = cli.run(changed, RUN_DATE, config)
    assert summary["claims_changed_and_ignored"] == 1
    row = _rows(test_db, "SELECT description FROM claims WHERE claim_id = %s", (target,))[0]
    assert row["description"] != "a different story"
    check = _rows(
        test_db,
        "SELECT sample_ids FROM dq_results WHERE run_id = %s AND check_name = %s",
        (summary["run_id"], quality.DUPLICATE_CHECK),
    )[0]
    assert target in check["sample_ids"]


def test_rules_also_run_on_claims_that_came_through_the_api(test_db, config, first_run) -> None:
    with test_db.connect("claimpilot_app") as app:
        app.execute(
            "INSERT INTO claims (claim_id, policy_no, loss_date, reported_at, loss_type,"
            " description, estimated_amount, circumstance, source) SELECT 'CLM-API-1', policy_no,"
            " loss_date, reported_at, loss_type, description, estimated_amount, circumstance,"
            " 'api' FROM claims WHERE policy_no IS NOT NULL ORDER BY claim_id LIMIT 1"
        )
    cli.run(SAMPLE, RUN_DATE, config)
    assert _rows(test_db, "SELECT 1 FROM triage_scores WHERE claim_id = 'CLM-API-1'")


def test_a_run_for_policies_recalculates_the_results_and_changes_no_claim(
    test_db, config, first_run, tmp_path
) -> None:
    def claims() -> list[dict]:
        return _rows(test_db, "SELECT * FROM claims ORDER BY claim_id")

    # A policy that covers damage to the own car is corrected to third party only.
    target = _rows(
        test_db,
        "SELECT claim_id, g.policy_no FROM claims_triage_view g JOIN claims USING (claim_id)"
        " WHERE cover_type = 'COMP' AND coverage_result = 'COVERED' AND g.loss_type = 'collision'"
        " AND NOT third_party AND NOT injuries ORDER BY claim_id LIMIT 1",
    )[0]
    lines = (SAMPLE / "policies.csv").read_text().splitlines(keepends=True)
    changed = [
        line.replace(",COMP,", ",TPO,") if line.startswith(target["policy_no"] + ",") else line
        for line in lines
    ]
    assert changed != lines
    (tmp_path / "policies.csv").write_text("".join(changed))  # and no fnol.json
    before = claims()

    summary = cli.run(tmp_path, RUN_DATE, config, entity="policies")
    assert summary["policies_upserted"] == first_run["policies_upserted"]
    assert summary["claims_inserted"] == summary["claims_in_silver"] == 0
    assert summary["claims_in_gold"] == len(before)
    assert claims() == before
    view = "SELECT cover_type, coverage_result FROM claims_triage_view WHERE claim_id = %s"
    after = _rows(test_db, view, (target["claim_id"],))[0]
    assert after == {"cover_type": "TPO", "coverage_result": "NOT_COVERED"}

    again = cli.run(tmp_path, RUN_DATE, config, entity="policies")
    assert _gold_hash(test_db, again["run_id"]) == _gold_hash(test_db, summary["run_id"])
    assert claims() == before
