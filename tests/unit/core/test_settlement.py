"""The limit on a settlement offer (CM-6.2, CM-6.3)."""

from decimal import Decimal

import pytest

from core.coverage import Coverage
from core.settlement import highest_offer

COVERED = {
    "coverage": Coverage.COVERED,
    "estimated_amount": Decimal("1448.00"),
    "excess": Decimal("400.00"),
    "vehicle_value": Decimal("9000.00"),
    "third_party": False,
}


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, "1048.00"),
        ({"excess": Decimal("0.00")}, "1448.00"),
        ({"estimated_amount": Decimal("9000.01")}, "8600.00"),  # above the vehicle's value
        ({"estimated_amount": Decimal("400.01")}, "0.01"),
        ({"vehicle_value": None}, "1048.00"),
        # The one estimate can include the third party's loss, so the value is no limit.
        ({"estimated_amount": Decimal("12000.00"), "third_party": True}, "11600.00"),
    ],
)
def test_cost_minus_excess(changes, expected) -> None:
    assert highest_offer(**{**COVERED, **changes}) == Decimal(expected)


@pytest.mark.parametrize("estimate", ["400.00", "399.99", "0.00"])
def test_no_offer_when_the_excess_is_not_lower_than_the_cost(estimate) -> None:
    assert highest_offer(**{**COVERED, "estimated_amount": Decimal(estimate)}) is None


@pytest.mark.parametrize("coverage", [Coverage.NOT_COVERED, Coverage.REFER])
def test_no_offer_unless_the_rules_say_covered(coverage) -> None:
    assert highest_offer(**{**COVERED, "coverage": coverage, "excess": None}) is None


def test_covered_without_an_excess_is_a_bug() -> None:
    with pytest.raises(ValueError, match="excess"):
        highest_offer(**{**COVERED, "excess": None})
