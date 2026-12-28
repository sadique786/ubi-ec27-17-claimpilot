"""Bronze step and file helpers (M1.3 AC 2)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from pipelines import bronze
from pipelines.cli import parse_args
from pipelines.files import params_hash, partition, sha256_file

ROOT = Path(__file__).resolve().parents[3]
SAMPLE = ROOT / "tests" / "fixtures" / "handwritten_sample"


def test_ingest_copies_bytes_unchanged_and_writes_manifest(tmp_path: Path) -> None:
    checksums = bronze.ingest(SAMPLE, tmp_path, run_id="r-1")
    for name in bronze.INPUT_FILES:
        assert (tmp_path / name).read_bytes() == (SAMPLE / name).read_bytes()
        assert checksums[name] == sha256_file(SAMPLE / name)
    manifest = json.loads((tmp_path / bronze.MANIFEST_FILE).read_text())
    assert manifest == {"run_id": "r-1", "files": checksums}


def test_missing_input_file_fails_early(tmp_path: Path) -> None:
    (tmp_path / "policies.csv").write_text("policy_no\n")
    with pytest.raises(FileNotFoundError, match="fnol.json"):
        bronze.input_checksums(tmp_path)


def test_a_run_for_policies_needs_only_the_policies_file(tmp_path: Path) -> None:
    (tmp_path / "policies.csv").write_text("policy_no\n")
    files = bronze.ENTITY_FILES["policies"]
    assert set(bronze.input_checksums(tmp_path, files)) == {"policies.csv"}
    bronze.ingest(tmp_path, tmp_path / "bronze", "r-1", files)
    assert not (tmp_path / "bronze" / "fnol.json").exists()


def test_params_hash_ignores_key_order() -> None:
    assert params_hash({"a": 1, "b": {"x": 2, "y": 3}}) == params_hash(
        {"b": {"y": 3, "x": 2}, "a": 1}
    )
    assert params_hash({"a": 1}) != params_hash({"a": 2})


def test_partition_layout(tmp_path: Path) -> None:
    path = partition(tmp_path, "silver", "2026-12-05", "abcdef0123456789")
    assert path == tmp_path / "silver" / "run_date=2026-12-05" / "params=abcdef012345"


def test_cli_rejects_an_invalid_run_date() -> None:
    with pytest.raises(SystemExit):
        parse_args(["run", "--input", "x", "--run-date", "2026-13-01"])


def test_log_and_result_go_to_standard_output(tmp_path: Path) -> None:
    # A real process, because pytest replaces the logging set-up inside its own.
    def pipelines(*args: str) -> subprocess.CompletedProcess:
        command = [sys.executable, "-m", "pipelines", *args]
        env = {"DATABASE_URL": "postgresql://nobody@127.0.0.1:1/none", "DATA_DIR": str(tmp_path)}
        return subprocess.run(  # noqa: S603 - fixed arguments, no user input
            command, cwd=ROOT, env=env, capture_output=True, text=True, check=False
        )

    failed = pipelines("run", "--input", str(tmp_path), "--run-date", "2026-12-05")
    assert (failed.returncode, failed.stderr) == (1, "")
    assert "pipeline failed: input files missing" in failed.stdout

    done = pipelines("generate", "--policies", "50", "--claims", "100", "--out", str(tmp_path))
    assert (done.returncode, done.stderr) == (0, "")
    assert json.loads(done.stdout.splitlines()[-1])["counts"]["claims"] == 100
