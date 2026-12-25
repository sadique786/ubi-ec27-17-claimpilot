"""Silver step: validation, duplicate rule, orphan handling, determinism (M1.3 AC 3 and 6)."""

import copy
import hashlib
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from pipelines import silver

SAMPLE = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "handwritten_sample"


@pytest.fixture
def sample_policies() -> pd.DataFrame:
    return pd.read_csv(SAMPLE / "policies.csv", dtype=str, keep_default_na=False)


@pytest.fixture
def sample_claims() -> list[dict]:
    return json.loads((SAMPLE / "fnol.json").read_text())


def _claim(**changes) -> dict:
    base = {
        "claim_id": "C-1",
        "policy_no": "P-1",
        "loss_date": "2026-05-01",
        "reported_at": "2026-05-02T10:00:00Z",
        "loss_type": "collision",
        "description": "bumper",
        "estimated_amount": 500,
        "injuries": False,
        "third_party_involved": True,
        "police_report_no": None,
        "vehicle_reg": None,
        "channel": "web",
    }
    return {**base, **changes}


def _policies(*rows: tuple[str, str, str]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"policy_no": p, "start_date": date.fromisoformat(s), "end_date": date.fromisoformat(e)}
            for p, s, e in rows
        ]
    )


POLICIES = _policies(("P-1", "2026-01-01", "2026-12-31"))


# --- the documented defects in the committed sample ------------------------------------


def test_sample_policies(sample_policies) -> None:
    policies, rejected = silver.build_policies(sample_policies)
    assert len(policies) == 19
    assert [(r["record_key"], r["reason"]) for r in rejected] == [
        ("POL-S-0020", "cover_type: 'XYZ' not allowed")
    ]


def test_sample_claims_reach_silver_or_rejected_with_reason(sample_policies, sample_claims):
    policies, _ = silver.build_policies(sample_policies)
    claims, rejected = silver.build_claims(sample_claims, policies)
    assert len(claims) == 26
    reasons = sorted((r["record_key"], r["reason"]) for r in rejected)
    assert reasons == [
        ("CLM-S-0012", "loss_type: 'meteor' not allowed"),
        ("CLM-S-0015", "estimated_amount: negative"),
        ("CLM-S-0018", "loss_date: impossible date"),
        ("CLM-S-0021", "exact_duplicate_removed"),
        ("CLM-S-0023", "conflicting_duplicate"),
        ("CLM-S-0023", "conflicting_duplicate"),
    ]
    # Nothing silently dropped: every input record is accounted for.
    assert len(claims) + len(rejected) == len(sample_claims)


def test_sample_orphan_keeps_policy_number_and_period_flags(sample_policies, sample_claims):
    policies, _ = silver.build_policies(sample_policies)
    claims, _ = silver.build_claims(sample_claims, policies)
    orphans = claims[~claims["policy_found"]]
    assert orphans[["claim_id", "policy_no"]].values.tolist() == [["CLM-S-0009", "POL-S-9999"]]
    assert orphans["loss_in_period"].isna().all()
    outside = claims[claims["loss_in_period"] == False]  # noqa: E712 - pandas element-wise
    assert sorted(outside["claim_id"]) == ["CLM-S-0003", "CLM-S-0006"]


# --- duplicate rule ----------------------------------------------------------------------


def test_exact_duplicate_keeps_one_and_records_the_copy() -> None:
    claims, rejected = silver.build_claims([_claim(), _claim()], POLICIES)
    assert claims["claim_id"].tolist() == ["C-1"]
    assert [r["reason"] for r in rejected] == ["exact_duplicate_removed"]


def test_conflicting_duplicates_are_all_rejected() -> None:
    claims, rejected = silver.build_claims([_claim(), _claim(estimated_amount=999)], POLICIES)
    assert claims.empty
    assert [r["reason"] for r in rejected] == ["conflicting_duplicate"] * 2
    assert {json.loads(r["raw_record"])["estimated_amount"] for r in rejected} == {500, 999}


# --- field validation ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"loss_date": "01/05/2026"}, "loss_date: not YYYY-MM-DD"),
        ({"reported_at": "2026-05-02T10:00:00"}, "reported_at: timezone missing"),
        ({"estimated_amount": "abc"}, "estimated_amount: not a number"),
        ({"estimated_amount": 10.005}, "estimated_amount: more than 2 decimal places"),
        ({"estimated_amount": 10**10}, "estimated_amount: too large"),  # over numeric(12,2)
        ({"estimated_amount": "1e30"}, "estimated_amount: too large"),
        ({"injuries": "yes"}, "injuries: not true/false"),
        ({"description": "  "}, "description: missing"),
        ({"claim_id": None}, "claim_id: missing"),
        ({"description": "a\x00b"}, "description: contains a character that cannot be stored"),
        ({"claim_id": "\ud800"}, "claim_id: contains a character that cannot be stored"),
        ({"reported_at": "0001-01-01T00:00:00+05:00"}, "reported_at: impossible time"),
    ],
)
def test_invalid_field_is_rejected_with_reason(change: dict, reason: str) -> None:
    claims, rejected = silver.build_claims([_claim(**change)], POLICIES)
    assert claims.empty
    assert rejected[0]["reason"] == reason


def test_all_problems_of_a_record_are_reported_together() -> None:
    _, rejected = silver.build_claims([_claim(loss_type="meteor", estimated_amount=-1)], POLICIES)
    assert rejected[0]["reason"] == "loss_type: 'meteor' not allowed; estimated_amount: negative"


def test_valid_claim_is_typed() -> None:
    claims, rejected = silver.build_claims([_claim(estimated_amount="1234.5")], POLICIES)
    row = claims.iloc[0]
    assert rejected == []
    assert row["loss_date"] == date(2026, 5, 1)
    assert row["estimated_amount"] == Decimal("1234.50")
    assert bool(row["third_party"]) is True
    assert bool(row["policy_found"]) is True


def test_record_that_is_not_an_object_is_rejected() -> None:
    claims, rejected = silver.build_claims([_claim(), None, "text"], POLICIES)
    assert len(claims) == 1
    assert [r["reason"] for r in rejected] == ["record: not a JSON object"] * 2


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("vehicle_value", "0", "vehicle_value: zero"),
        ("year", "99999999999", "year: too large"),
    ],
)
def test_policy_number_out_of_range_is_rejected(sample_policies, field, value, reason) -> None:
    raw = sample_policies.head(1).copy()
    raw.loc[:, field] = value
    policies, rejected = silver.build_policies(raw)
    assert policies.empty
    assert rejected[0]["reason"] == reason


def test_policy_end_before_start_is_rejected(sample_policies) -> None:
    raw = sample_policies.head(1).copy()
    raw.loc[:, "end_date"] = "2025-01-01"
    policies, rejected = silver.build_policies(raw)
    assert policies.empty
    assert rejected[0]["reason"] == "end_date: not after start_date"


# --- determinism (seed of AC-06) -------------------------------------------------------------


def test_same_input_gives_byte_identical_parquet(tmp_path, sample_policies, sample_claims) -> None:
    digests = []
    for attempt in ("a", "b"):
        policies, _ = silver.build_policies(sample_policies.copy())
        claims, _ = silver.build_claims(copy.deepcopy(sample_claims), policies)
        path = tmp_path / attempt / "claims.parquet"
        silver.write_parquet(claims, silver.CLAIMS_SCHEMA, path)
        digests.append(hashlib.sha256(path.read_bytes()).hexdigest())
    assert digests[0] == digests[1]


def test_input_order_does_not_change_output(tmp_path, sample_policies, sample_claims) -> None:
    policies, _ = silver.build_policies(sample_policies)
    forward, _ = silver.build_claims(sample_claims, policies)
    backward, _ = silver.build_claims(list(reversed(sample_claims)), policies)
    pd.testing.assert_frame_equal(forward, backward)
