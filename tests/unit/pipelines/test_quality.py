"""Each data quality check passes on clean rows and fails on exactly the bad one."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from pipelines import quality

RUN_DATE = date(2026, 12, 5)
POLICIES = [{"policy_no": "P-1", "vehicle_reg": "AB12 CDE"}]


def _claim(claim_id: str = "C-1", **changes) -> dict:
    base = {
        "claim_id": claim_id,
        "policy_no": "P-1",
        "policy_found": True,
        "loss_in_period": True,
        "loss_date": date(2026, 5, 1),
        "reported_at": datetime(2026, 5, 2, 10, tzinfo=UTC),
        "loss_type": "collision",
        "estimated_amount": Decimal("900.00"),
        "vehicle_reg": "AB12 CDE",
    }
    return {**base, **changes}


GOOD = _claim("C-1")


def _checks(*claims: dict, policies=POLICIES, rejected=()) -> dict[str, quality.CheckResult]:
    results = quality.silver_checks(list(policies), list(claims), list(rejected), RUN_DATE)
    return {result.check_name: result for result in results}


def test_clean_rows_pass_all_six_silver_checks() -> None:
    checks = _checks(GOOD)
    assert len(checks) == 6
    assert all(check.passed and check.severity == "WARN" for check in checks.values())


@pytest.mark.parametrize(
    ("check_name", "changes"),
    [
        ("loss_date_within_policy_period", {"loss_in_period": False}),
        (
            "policy_number_exists",
            {"policy_no": "P-9", "policy_found": False, "loss_in_period": None},
        ),
        ("vehicle_registration_format", {"vehicle_reg": "12345"}),
        ("no_duplicate_claims", {"loss_date": GOOD["loss_date"]}),
        ("estimate_plausible", {"estimated_amount": Decimal("0.00")}),
        ("estimate_plausible", {"estimated_amount": Decimal("500000.01")}),
        ("dates_in_order", {"loss_date": date(2026, 5, 3)}),
        ("dates_in_order", {"reported_at": datetime(2026, 12, 6, tzinfo=UTC)}),
    ],
)
def test_each_check_finds_only_the_bad_claim(check_name: str, changes: dict) -> None:
    bad = _claim("C-2", **{"loss_date": date(2026, 4, 30), **changes})
    checks = _checks(GOOD, bad)
    assert checks.pop(check_name).failed_ids == ("C-2",)
    assert all(check.passed for check in checks.values())


def test_boundary_values_pass() -> None:
    checks = _checks(
        _claim("C-1", estimated_amount=Decimal("500000.00")),
        _claim("C-2", loss_date=date(2026, 12, 5), reported_at=datetime(2026, 12, 5, tzinfo=UTC)),
        _claim("C-3", loss_type="theft", vehicle_reg=None),
    )
    assert all(check.passed for check in checks.values())


def test_policy_registration_is_checked_too() -> None:
    checks = _checks(GOOD, policies=[{"policy_no": "P-1", "vehicle_reg": "??"}])
    assert checks["vehicle_registration_format"].failed_ids == ("P-1",)


def test_rejected_duplicates_count_and_other_rejections_do_not() -> None:
    rejected = [
        {"source": "fnol", "record_key": "C-7", "reason": "conflicting_duplicate"},
        {"source": "fnol", "record_key": "C-7", "reason": "conflicting_duplicate"},
        {"source": "fnol", "record_key": "C-8", "reason": "loss_type: 'meteor' not allowed"},
        {"source": "policies", "record_key": "P-7", "reason": "exact_duplicate_removed"},
    ]
    check = _checks(GOOD, rejected=rejected)["no_duplicate_claims"]
    assert (check.failed_ids, check.checked_count) == (("C-7",), 4)


def test_changed_claims_are_added_once_to_the_duplicate_check() -> None:
    checks = quality.silver_checks(POLICIES, [GOOD], [], RUN_DATE)
    changed = quality.add_changed_claims(checks, ["C-1", "C-1"])
    failed = {check.check_name: check.failed_ids for check in changed if not check.passed}
    assert failed == {"no_duplicate_claims": ("C-1",)}


def test_route_check_blocks_and_rows_keep_a_short_sample() -> None:
    result = quality.one_route_check(100, [f"C-{n:03d}" for n in range(30)])
    row = result.as_row()
    assert (row["severity"], row["layer"], row["passed"]) == ("BLOCK", "gold", False)
    assert (row["checked_count"], row["failed_count"]) == (100, 30)
    assert row["sample_ids"] == [f"C-{n:03d}" for n in range(20)]
    assert "one_route_per_claim failed for 30" in str(quality.QualityGateError(result))
