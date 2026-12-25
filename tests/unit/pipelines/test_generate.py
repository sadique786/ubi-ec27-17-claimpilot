"""The synthetic data generator: volumes, reproducibility and injected truth (FR-M01, AC-06).

The detection below is written here on purpose, straight from the documented definitions,
so that the generator is not checked with its own code.
"""

import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from core.validators import valid_registration
from pipelines import cli, generate, silver

ROOT = Path(__file__).resolve().parents[3]
AS_OF = "2026-12-01"
# Update these two only together with GENERATOR_VERSION: they prove that the same seed
# gives the same bytes on another machine, not just twice on this one (AC-06).
EXPECTED_SHA256 = {
    "policies.csv": "393939ee6ac8331eed0bb05f3fd0c7ecbd9dd3be5390e71a93e8b213140e10f6",
    "fnol.json": "7d571026a657ec390d1908fa60fe1955f0d47c39ba08453be6fd0186fd96cd74",
}


@pytest.fixture(scope="module")
def full(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("generated")
    assert cli.main(["generate", "--out", str(out)]) == 0  # the documented defaults
    return out


@pytest.fixture(scope="module")
def policies(full: Path) -> dict[str, dict]:
    with (full / "policies.csv").open(newline="") as handle:
        return {row["policy_no"]: row for row in csv.DictReader(handle)}


@pytest.fixture(scope="module")
def claims(full: Path) -> list[dict]:
    return json.loads((full / "fnol.json").read_text())


@pytest.fixture(scope="module")
def truth(full: Path) -> dict:
    return json.loads((full / "truth.json").read_text())


def detect(claims: list[dict], policies: dict[str, dict]) -> dict[str, set[str]]:
    """Find every injected condition from the two input files alone."""
    found: dict[str, set[str]] = defaultdict(set)
    earlier: dict[str, list[dict]] = defaultdict(list)
    incidents: set[tuple] = set()
    for claim in sorted(claims, key=lambda c: (c["reported_at"], c["claim_id"])):
        claim_id, policy = claim["claim_id"], policies.get(claim["policy_no"])
        loss = date.fromisoformat(claim["loss_date"])
        lag = (date.fromisoformat(claim["reported_at"][:10]) - loss).days
        flags = {
            "unknown_policy": policy is None,
            "malformed_registration": not valid_registration(claim["vehicle_reg"]),
            "zero_estimate": claim["estimated_amount"] == 0,
            "loss_after_report": lag < 0,
            "late_report": lag > 30,
            "exclusion_circumstance": claim["circumstance"] != "none_reported",
            "theft_without_police_report": claim["loss_type"] == "theft"
            and claim["police_report_no"] is None,
        }
        if policy is not None:
            start, end = (date.fromisoformat(policy[k]) for k in ("start_date", "end_date"))
            incident = (claim["policy_no"], claim["loss_date"], claim["loss_type"])
            near = [
                other
                for other in earlier[claim["policy_no"]]
                if abs((date.fromisoformat(other["loss_date"]) - loss).days) <= 365
            ]
            flags |= {
                "loss_outside_period": not start <= loss <= end,
                "early_loss": 0 <= (loss - start).days <= 14,
                "estimate_above_value": claim["loss_type"] != "third_party_injury"
                and claim["estimated_amount"] > float(policy["vehicle_value"]),
                "repeated_incident": incident in incidents,
                "frequent_claims": len(near) >= 3,
            }
            incidents.add(incident)
            earlier[claim["policy_no"]].append(claim)
        for condition, present in flags.items():
            if present:
                found[condition].add(claim_id)
    return found


def test_volumes(policies: dict, claims: list) -> None:
    assert len(policies) == 5000
    assert len({claim["claim_id"] for claim in claims}) == len(claims) == 10000
    assert len({row["vehicle_reg"] for row in policies.values()}) == 5000


def test_the_same_parameters_give_the_expected_bytes(full: Path) -> None:
    actual = {
        name: hashlib.sha256((full / name).read_bytes()).hexdigest() for name in EXPECTED_SHA256
    }
    assert actual == EXPECTED_SHA256


def test_two_runs_match_and_another_seed_differs(tmp_path: Path) -> None:
    def files(folder: str, seed: int) -> list[bytes]:
        generate.run(seed, 100, 200, AS_OF, tmp_path / folder)
        return [path.read_bytes() for path in sorted((tmp_path / folder).iterdir())]

    assert files("a", 1) == files("b", 1)
    assert files("a", 1) != files("c", 2)


def test_injected_counts_match_the_design(truth: dict) -> None:
    thefts_without_report = truth["counts"].pop("theft_without_police_report")
    assert truth["counts"] == {
        "policies": 5000,
        "claims": 10000,
        "loss_outside_period": 300,
        "unknown_policy": 100,
        "malformed_registration": 200,
        "repeated_incident": 50,
        "zero_estimate": 30,
        "loss_after_report": 30,
        "early_loss": 400,
        "late_report": 300,
        "estimate_above_value": 200,
        "exclusion_circumstance": 300,
        "frequent_claims": 100,
    }
    assert thefts_without_report > 0


@pytest.mark.parametrize("seed", [None, 1, 2, 3])
def test_truth_lists_exactly_the_claims_that_show_each_condition(
    seed: int | None, policies: dict, claims: list, truth: dict, tmp_path: Path
) -> None:
    if seed is not None:  # also holds for other seeds and a smaller data set
        generate.run(seed, 1000, 2000, AS_OF, tmp_path)
        with (tmp_path / "policies.csv").open(newline="") as handle:
            policies = {row["policy_no"]: row for row in csv.DictReader(handle)}
        claims = json.loads((tmp_path / "fnol.json").read_text())
        truth = json.loads((tmp_path / "truth.json").read_text())
    found = detect(claims, policies)
    for condition, ids in truth["claim_ids"].items():
        assert found[condition] == set(ids), condition


def test_nothing_is_reported_after_the_as_of_date(claims: list) -> None:
    assert max(claim["reported_at"][:10] for claim in claims) <= AS_OF


def test_all_generated_records_reach_silver(full: Path, claims: list) -> None:
    raw = pd.read_csv(full / "policies.csv", dtype=str, keep_default_na=False)
    good_policies, rejected_policies = silver.build_policies(raw)
    good_claims, rejected_claims = silver.build_claims(claims, good_policies)
    assert (len(good_policies), len(good_claims)) == (5000, 10000)
    assert rejected_policies == rejected_claims == []


def test_registrations_use_year_codes_that_are_not_issued(policies: dict) -> None:
    codes = Counter(re.sub(r"\D", "", row["vehicle_reg"]) for row in policies.values())
    assert all(30 <= int(code) <= 49 for code in codes)


def test_too_many_claims_for_the_policies_is_an_error() -> None:
    with pytest.raises(ValueError, match="do not fit"):
        generate.generate(1, 100, 1000, date(2026, 12, 1))


def test_the_committed_sample_is_generator_output(tmp_path: Path) -> None:
    generate.run(42, 50, 100, AS_OF, tmp_path)
    sample = ROOT / "data" / "sample" / "bronze"
    for path in tmp_path.iterdir():
        assert path.read_bytes() == (sample / path.name).read_bytes(), path.name


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("AB34 CDE", True),
        ("ab34cde", True),
        ("AB34 CD", False),
        ("A34 CDE", False),
        ("AB34-CDE", False),
        ("AB34 CDE7", False),
        ("", False),
    ],
)
def test_valid_registration(text: str, expected: bool) -> None:
    assert valid_registration(text) is expected
