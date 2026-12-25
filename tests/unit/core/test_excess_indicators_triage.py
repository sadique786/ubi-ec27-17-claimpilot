"""Excess, fraud indicators and triage: every rule and both sides of every limit."""

import inspect
from datetime import date, timedelta
from decimal import Decimal

import pytest

from core.coverage import Coverage, CoverageDecision
from core.excess import ExcessTerms, excess_for
from core.indicators import find_indicators
from core.triage import Route, triage

TERMS = ExcessTerms(Decimal(250), Decimal(100), Decimal(300), driver_age=40)
LOSS = date(2026, 6, 1)


def covered(*sections: str) -> CoverageDecision:
    return CoverageDecision(Coverage.COVERED, (), "", sections)


# --- excess ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("sections", "age", "amount"),
    [
        (("C",), 40, 350),
        (("B",), 25, 350),  # exactly 25 does not pay the young driver excess
        (("B",), 24, 650),
        (("A", "C"), 24, 650),
        (("D",), 24, 75),
        (("A",), 24, 0),
    ],
)
def test_excess(sections: tuple, age: int, amount: int) -> None:
    terms = ExcessTerms(TERMS.compulsory, TERMS.voluntary, TERMS.young_driver, age)
    assert excess_for(covered(*sections), terms).amount == amount


@pytest.mark.parametrize("result", [Coverage.NOT_COVERED, Coverage.REFER])
def test_no_excess_unless_covered(result: Coverage) -> None:
    assert excess_for(CoverageDecision(result, (), ""), TERMS) is None


# --- indicators --------------------------------------------------------------------------


def codes(**changes) -> list[str]:
    facts = {
        "loss_date": LOSS,
        "reported_date": LOSS,
        "loss_type": "collision",
        "estimated_amount": Decimal(1000),
        "police_report_no": None,
        "policy_start": date(2026, 1, 1),
        "vehicle_value": Decimal(8000),
        "earlier_loss_dates": [],
    } | changes
    return [indicator.code for indicator in find_indicators(**facts)]


def test_an_ordinary_claim_has_no_indicator() -> None:
    assert codes() == []


@pytest.mark.parametrize(("days", "expected"), [(-1, False), (0, True), (14, True), (15, False)])
def test_early_loss(days: int, expected: bool) -> None:
    assert ("EARLY_LOSS" in codes(policy_start=LOSS - timedelta(days=days))) is expected


@pytest.mark.parametrize(("days", "expected"), [(-1, False), (30, False), (31, True)])
def test_late_report(days: int, expected: bool) -> None:
    assert ("LATE_REPORT" in codes(reported_date=LOSS + timedelta(days=days))) is expected


def test_estimate_above_value() -> None:
    assert codes(estimated_amount=Decimal(8000)) == []
    assert codes(estimated_amount=Decimal("8000.01")) == ["ESTIMATE_ABOVE_VALUE"]
    # An injury can honestly cost more than the car.
    assert codes(estimated_amount=Decimal(9000), loss_type="third_party_injury") == []


def test_theft_without_police_report() -> None:
    assert codes(loss_type="theft") == ["THEFT_NO_POLICE_REPORT"]
    assert codes(loss_type="theft", police_report_no="PR-1") == []


@pytest.mark.parametrize(
    ("gaps", "expected"),
    [((10, 20), False), ((10, 20, 365), True), ((10, 20, 366), False), ((-10, -20, 5), True)],
)
def test_frequent_claims(gaps: tuple, expected: bool) -> None:
    earlier = [LOSS - timedelta(days=gap) for gap in gaps]
    assert ("FREQUENT_CLAIMS" in codes(earlier_loss_dates=earlier)) is expected


def test_unknown_policy_skips_only_the_policy_indicators() -> None:
    late = LOSS + timedelta(days=60)
    assert codes(policy_start=None, vehicle_value=None, reported_date=late) == ["LATE_REPORT"]


# --- triage ------------------------------------------------------------------------------


def result(**changes):
    facts = {
        "coverage": Coverage.COVERED,
        "indicator_count": 0,
        "estimated_amount": Decimal(1000),
        "injuries": False,
        "third_party": False,
        "loss_type": "collision",
    } | changes
    return triage(**facts)


@pytest.mark.parametrize(
    ("change", "score"),
    [
        ({}, 0),
        ({"injuries": True}, 60),
        ({"indicator_count": 2}, 60),
        ({"coverage": Coverage.NOT_COVERED}, 30),
        ({"coverage": Coverage.REFER}, 30),
        ({"third_party": True}, 15),
        ({"loss_type": "theft"}, 15),
        ({"loss_type": "fire"}, 15),
        ({"estimated_amount": Decimal(0)}, 0),
        ({"estimated_amount": Decimal(1500)}, 0),
        ({"estimated_amount": Decimal("1500.01")}, 15),
        ({"estimated_amount": Decimal(5000)}, 15),
        ({"estimated_amount": Decimal("5000.01")}, 30),
        ({"estimated_amount": Decimal(15000)}, 30),
        ({"estimated_amount": Decimal("15000.01")}, 60),
    ],
)
def test_points(change: dict, score: int) -> None:
    outcome = result(**change)
    assert outcome.score == score == sum(points for _, points in outcome.points)


def test_the_worked_example_from_the_design() -> None:
    claim = {"estimated_amount": Decimal(4000)}
    assert result(**claim).route is Route.FAST_TRACK  # 15
    assert result(**claim, third_party=True).route is Route.STANDARD  # 30
    assert result(**claim, third_party=True, indicator_count=1).route is Route.COMPLEX  # 60
    assert result(**claim, indicator_count=1).route is Route.STANDARD  # 45, just under 60


def test_driver_age_cannot_reach_the_indicators_or_the_score() -> None:
    # NFR-1: no parameter carries it, so it cannot influence the result.
    for rule in (find_indicators, triage):
        assert not [
            name for name in inspect.signature(rule).parameters if name.split("_")[-1] == "age"
        ]
