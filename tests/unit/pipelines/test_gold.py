"""Gold rows for one claim and for many, without a database (FR-M03, ER-A, ER-E)."""

from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal

from core.triage import TARGET_DAYS, Route, decision_due_at
from pipelines import gold

POLICY = {
    "policy_no": "P-1",
    "start_date": date(2026, 1, 1),
    "end_date": date(2026, 12, 31),
    "cover_type": "COMP",
    "compulsory_excess": Decimal("250.00"),
    "voluntary_excess": Decimal("100.00"),
    "young_driver_excess": Decimal("400.00"),
    "driver_age": 40,
    "registration": "AB12 CDE",
    "make": "Ford",
    "model": "Fiesta",
    "value": Decimal("9000.00"),
}


def _claim(claim_id: str = "C-1", **changes) -> dict:
    base = {
        "claim_id": claim_id,
        "policy_no": "P-1",
        "loss_date": date(2026, 5, 1),
        "reported_at": datetime(2026, 5, 2, 10, tzinfo=UTC),
        "loss_type": "collision",
        "description": "bumper",
        "estimated_amount": Decimal("900.00"),
        "injuries": False,
        "third_party": False,
        "police_report_no": None,
        "circumstance": "none_reported",
    }
    return {**base, **changes}


def test_both_rows_tell_the_same_story() -> None:
    rows = gold.build_gold(_claim(), POLICY, [])
    for name in ("claim_id", "coverage_result", "preliminary_route", "score", "rules_version"):
        assert rows.triage[name] == rows.view[name]
    assert sum(rows.triage["score_points"].values()) == rows.triage["score"]
    assert rows.triage["coverage_clause_ids"]
    assert rows.view["vehicle_registration"] == "AB12 CDE"


def test_unknown_policy_gives_a_route_but_no_excess_or_policy_facts() -> None:
    rows = gold.build_gold(_claim(policy_no=None), None, [])
    assert rows.triage["preliminary_route"] in set(Route)
    assert rows.triage["excess_applicable"] is None
    assert rows.view["cover_type"] is rows.view["vehicle_value"] is None


def test_target_date_follows_the_route() -> None:
    reported = datetime(2026, 5, 2, 10, tzinfo=UTC)
    assert TARGET_DAYS == {Route.FAST_TRACK: 2, Route.STANDARD: 5, Route.COMPLEX: 10}
    for route, days in TARGET_DAYS.items():
        assert decision_due_at(route, reported) == reported + timedelta(days=days)
    injured = gold.build_gold(_claim(injuries=True), POLICY, [])
    assert injured.view["preliminary_route"] == "COMPLEX"
    assert injured.view["sla_due_at"] == reported + timedelta(days=10)


def test_report_day_is_the_utc_day() -> None:
    # 00:30 on 2 May in Paris is still 1 May in UTC, so batch and online agree.
    paris = datetime(2026, 5, 2, 0, 30, tzinfo=timezone(timedelta(hours=2)))
    local = gold.build_gold(_claim(reported_at=paris), POLICY, [])
    utc = gold.build_gold(_claim(reported_at=paris.astimezone(UTC)), POLICY, [])
    assert local == utc
    assert gold.content_hash([local]) == gold.content_hash([utc])


def test_only_claims_reported_before_count_as_earlier() -> None:
    first = _claim("C-1", loss_date=date(2026, 3, 1))
    same_moment = _claim("C-0", loss_date=date(2026, 4, 1))
    later = _claim("C-2", reported_at=datetime(2026, 6, 1, tzinfo=UTC))
    everything = [later, first, same_moment]
    assert gold.loss_dates_reported_before(same_moment, everything) == []
    assert gold.loss_dates_reported_before(first, everything) == [date(2026, 4, 1)]
    assert len(gold.loss_dates_reported_before(later, everything)) == 2


def test_a_new_claim_never_changes_an_older_result() -> None:
    claims = [
        _claim(f"C-{n}", loss_date=date(2026, n, 1), reported_at=datetime(2026, n, 2, tzinfo=UTC))
        for n in range(2, 8)
    ]
    policies = {"P-1": POLICY}
    before = gold.build_all(claims[:-1], policies)
    after = gold.build_all(claims, policies)
    assert after[:-1] == before
    assert "FREQUENT_CLAIMS" in after[-1].view["indicator_codes"]


def test_claims_without_a_policy_do_not_count_against_each_other() -> None:
    orphans = [
        _claim(f"C-{n}", policy_no=None, reported_at=datetime(2026, 5, n, tzinfo=UTC))
        for n in range(1, 8)
    ]
    for rows in gold.build_all(orphans, {}):
        assert "FREQUENT_CLAIMS" not in rows.view["indicator_codes"]


def test_content_hash_ignores_input_order_and_sees_changed_facts() -> None:
    claims = [_claim("C-1"), _claim("C-2", loss_type="windscreen")]
    policies = {"P-1": POLICY}
    expected = gold.content_hash(gold.build_all(claims, policies))
    assert gold.content_hash(gold.build_all(claims[::-1], policies)) == expected
    claims[0]["estimated_amount"] = Decimal("901.00")
    assert gold.content_hash(gold.build_all(claims, policies)) != expected
