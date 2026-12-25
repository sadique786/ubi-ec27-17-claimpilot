"""M1.3 acceptance criteria, end to end against a real PostgreSQL (see the PR / status doc).

AC1 one command publishes · AC2 Bronze unchanged · AC3 Silver checksums repeat ·
AC4 re-run adds no duplicates · AC5 re-run keeps human decisions · AC6 rejected rows
have reasons · AC7 failed publish changes nothing and is recorded FAILED in its own
transaction · AC8 owner and superuser are refused.
"""

import json
import shutil
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from pipelines import bronze, cli, publish
from pipelines.config import PipelineConfig
from pipelines.files import params_hash, partition

pytestmark = pytest.mark.db

SAMPLE = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "handwritten_sample"
RUN_DATE = "2026-12-05"


def _libpq(test_db, role: str) -> str:
    return test_db.sqlalchemy_url(role).replace("postgresql+psycopg://", "postgresql://", 1)


@pytest.fixture(scope="module")
def data_dir(tmp_path_factory) -> Path:
    return tmp_path_factory.mktemp("data")


@pytest.fixture(scope="module")
def config(test_db, data_dir) -> PipelineConfig:
    return PipelineConfig(database_url=_libpq(test_db, "claimpilot_pipeline"), data_dir=data_dir)


@pytest.fixture(scope="module")
def first_run(config) -> dict:
    return cli.run(SAMPLE, RUN_DATE, config)


def _scalar(test_db, sql: str, params=None):
    with test_db.connect("admin") as conn:
        return conn.execute(sql, params).fetchone()


def test_ac1_one_command_publishes_the_sample(test_db, first_run) -> None:
    assert first_run["status"] == "PUBLISHED"
    assert first_run["claims_inserted"] == 26
    assert first_run["policies_upserted"] == 19
    status, rows_bronze, rows_silver, checksums = _scalar(
        test_db,
        "SELECT status, rows_bronze, rows_silver, checksums FROM pipeline_runs WHERE run_id = %s",
        (first_run["run_id"],),
    )
    assert (status, rows_bronze, rows_silver) == ("PUBLISHED", 32, 26)
    assert set(checksums) == {"bronze", "silver", "gold"}
    assert set(checksums["silver"]) == {"policies.parquet", "claims.parquet", "rejected.parquet"}


def test_ac1_cli_main_exit_codes(monkeypatch, config, first_run) -> None:
    monkeypatch.setenv("DATABASE_URL", config.database_url)
    monkeypatch.setenv("DATA_DIR", str(config.data_dir))
    assert cli.main(["run", "--input", str(SAMPLE), "--run-date", RUN_DATE]) == 0
    monkeypatch.delenv("DATA_DIR")
    assert cli.main(["run", "--input", str(SAMPLE), "--run-date", RUN_DATE]) == 1


def test_ac1_orphan_published_with_null_policy_but_preserved_in_silver(
    test_db, config, first_run
) -> None:
    assert _scalar(test_db, "SELECT policy_no FROM claims WHERE claim_id = 'CLM-S-0009'") == (None,)
    silver_dir = partition(config.data_dir, "silver", RUN_DATE, first_run["params_hash"])
    claims = pq.read_table(silver_dir / "claims.parquet").to_pylist()
    orphan = next(c for c in claims if c["claim_id"] == "CLM-S-0009")
    assert (orphan["policy_no"], orphan["policy_found"]) == ("POL-S-9999", False)


def test_ac2_bronze_is_byte_identical_to_input(config, first_run) -> None:
    bronze_dir = partition(config.data_dir, "bronze", RUN_DATE, first_run["params_hash"])
    for name in ("policies.csv", "fnol.json"):
        assert (bronze_dir / name).read_bytes() == (SAMPLE / name).read_bytes()


def test_ac3_and_ac4_rerun_repeats_checksums_and_adds_no_rows(test_db, config, first_run):
    before = _scalar(test_db, "SELECT count(*) FROM claims WHERE claim_id LIKE 'CLM-S-%'")
    second = cli.run(SAMPLE, RUN_DATE, config)
    after = _scalar(test_db, "SELECT count(*) FROM claims WHERE claim_id LIKE 'CLM-S-%'")
    assert before == after == (26,)
    assert second["claims_inserted"] == 0
    assert second["params_hash"] == first_run["params_hash"]  # same partition
    sums = [
        _scalar(test_db, "SELECT checksums FROM pipeline_runs WHERE run_id = %s", (run,))[0]
        for run in (first_run["run_id"], second["run_id"])
    ]
    assert sums[0] == sums[1]
    assert _scalar(test_db, "SELECT count(*) FROM policies WHERE policy_no LIKE 'POL-S-%'") == (19,)


def test_ac5_rerun_keeps_a_decision_made_in_the_app(test_db, config, first_run) -> None:
    with test_db.connect("claimpilot_app") as app:
        app.execute(
            "UPDATE claims SET status = 'DISPOSITIONED', disposition = 'FAST_TRACK',"
            " version = version + 1 WHERE claim_id = 'CLM-S-0001'"
        )
    cli.run(SAMPLE, RUN_DATE, config)
    row = _scalar(
        test_db, "SELECT status, disposition, version FROM claims WHERE claim_id = 'CLM-S-0001'"
    )
    assert row == ("DISPOSITIONED", "FAST_TRACK", 2)


def test_ac6_every_rejected_row_has_a_reason(config, first_run) -> None:
    silver_dir = partition(config.data_dir, "silver", RUN_DATE, first_run["params_hash"])
    rejected = pq.read_table(silver_dir / "rejected.parquet").to_pylist()
    assert len(rejected) == 7
    assert all(row["reason"] and row["raw_record"] for row in rejected)
    # Inputs are fully accounted for: Silver + rejected = input records.
    inputs = json.loads((SAMPLE / "fnol.json").read_text())
    fnol_rejected = [r for r in rejected if r["source"] == "fnol"]
    assert first_run["claims_in_silver"] + len(fnol_rejected) == len(inputs)


def test_ac7_failed_publish_changes_nothing_and_is_recorded(
    test_db, config, monkeypatch, tmp_path
) -> None:
    # A new policy appears in the input, then the claims insert fails mid-transaction.
    changed_input = tmp_path / "input"
    shutil.copytree(SAMPLE, changed_input)
    with (changed_input / "policies.csv").open("a") as handle:
        handle.write(
            "POL-S-NEW,2026-01-01,2027-01-01,COMP,250.00,0.00,0.00,40,"
            "ZZ99 ZZZ,Ford,Ka,2020,5000.00\n"
        )
    monkeypatch.setattr(publish, "CLAIM_INSERT", "INSERT INTO claims (no_such_column) VALUES (1)")

    with pytest.raises(Exception, match="no_such_column"):
        cli.run(changed_input, RUN_DATE, config)

    assert _scalar(test_db, "SELECT count(*) FROM policies WHERE policy_no = 'POL-S-NEW'") == (0,)
    assert _scalar(test_db, "SELECT count(*) FROM vehicles WHERE registration = 'ZZ99 ZZZ'") == (0,)
    changed_hash = params_hash(
        {"run_date": RUN_DATE, "inputs": bronze.input_checksums(changed_input)}
    )
    status, ended = _scalar(
        test_db,
        "SELECT status, ended_at IS NOT NULL FROM pipeline_runs WHERE params_hash = %s",
        (changed_hash,),
    )
    assert (status, ended) == ("FAILED", True)


@pytest.mark.parametrize("role", ["claimpilot_owner", "admin", "claimpilot_app"])
def test_ac8_refuses_any_role_but_pipeline(test_db, data_dir, role: str) -> None:
    config = PipelineConfig(database_url=_libpq(test_db, role), data_dir=data_dir)
    with pytest.raises(PermissionError, match="claimpilot_pipeline"):
        cli.run(SAMPLE, RUN_DATE, config)
