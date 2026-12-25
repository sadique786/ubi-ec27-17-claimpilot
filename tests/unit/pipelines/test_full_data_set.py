"""The full synthetic data set through Silver, the checks, Gold and process_fnol.

The counts of the checks are compared with the generator's truth file, and every claim is
computed twice: once in the batch and once alone as an online claim (ER-A).
"""

import json
from collections import defaultdict
from datetime import date

import pandas as pd
import pyarrow.parquet as pq
import pytest

from pipelines import generate, gold, quality, silver
from pipelines.fnol import InvalidFnol, process_fnol


@pytest.fixture(scope="module")
def data(tmp_path_factory) -> dict:
    out = tmp_path_factory.mktemp("full")
    generate.run(42, 5000, 10000, "2026-12-01", out)
    raw_policies = pd.read_csv(out / "policies.csv", dtype=str, keep_default_na=False)
    records = json.loads((out / "fnol.json").read_text())
    policies, _ = silver.build_policies(raw_policies)
    claims, rejected = silver.build_claims(records, policies)
    assert not rejected
    silver.write_parquet(policies, silver.POLICIES_SCHEMA, out / "policies.parquet")
    silver.write_parquet(claims, silver.CLAIMS_SCHEMA, out / "claims.parquet")
    return {
        "records": records,
        "truth": json.loads((out / "truth.json").read_text())["claim_ids"],
        "policies": pq.read_table(out / "policies.parquet").to_pylist(),
        "claims": pq.read_table(out / "claims.parquet").to_pylist(),
    }


@pytest.fixture(scope="module")
def stored(data) -> tuple[list[dict], dict[str, dict]]:
    """Claims and policies in the shape that PostgreSQL returns."""
    claims = [
        {**claim, "policy_no": claim["policy_no"] if claim["policy_found"] else None}
        for claim in data["claims"]
    ]
    policies = {
        policy["policy_no"]: {name.removeprefix("vehicle_"): v for name, v in policy.items()}
        | {"registration": policy["vehicle_reg"]}
        for policy in data["policies"]
    }
    return claims, policies


@pytest.fixture(scope="module")
def batch(stored) -> list[gold.GoldRows]:
    return gold.build_all(*stored)


def test_checks_find_exactly_the_injected_defects(data) -> None:
    checks = quality.silver_checks(data["policies"], data["claims"], [], date(2026, 12, 5))
    found = {check.check_name: set(check.failed_ids) for check in checks}
    truth = {name: set(ids) for name, ids in data["truth"].items()}
    assert found == {
        "loss_date_within_policy_period": truth["loss_outside_period"],
        "policy_number_exists": truth["unknown_policy"],
        "vehicle_registration_format": truth["malformed_registration"],
        "no_duplicate_claims": truth["repeated_incident"],
        "estimate_plausible": truth["zero_estimate"],
        "dates_in_order": truth["loss_after_report"],
    }


def test_every_claim_gets_one_route(batch) -> None:
    assert len({row.triage["claim_id"] for row in batch}) == len(batch) == 10_000
    assert {row.view["preliminary_route"] for row in batch} == {
        "FAST_TRACK",
        "STANDARD",
        "COMPLEX",
    }


def test_one_online_claim_equals_the_batch_for_every_claim(data, stored, batch) -> None:
    claims, policies = stored
    on_policy: dict[str, list[dict]] = defaultdict(list)
    for claim in claims:
        on_policy[claim["policy_no"]].append(claim)
    online = [
        process_fnol(
            record,
            policies.get(record["policy_no"]),
            on_policy.get(record["policy_no"], []),
        ).gold
        for record in data["records"]
    ]
    online.sort(key=lambda row: row.triage["claim_id"])
    assert online == batch
    assert gold.content_hash(online) == gold.content_hash(batch)


def test_online_claim_reports_every_problem_at_once(data) -> None:
    record = {**data["records"][0], "loss_type": "meteor", "circumstance": "sleepy"}
    with pytest.raises(InvalidFnol) as error:
        process_fnol(record, None, [])
    assert len(error.value.problems) == 2


def test_online_claim_refuses_the_wrong_policy(data, stored) -> None:
    record = data["records"][0]
    other = next(p for number, p in stored[1].items() if number != record["policy_no"])
    with pytest.raises(ValueError, match="not the one named"):
        process_fnol(record, other, [])
