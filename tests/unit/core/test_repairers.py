from decimal import Decimal

import pytest

from core.coverage import Coverage
from core.repairers import Repairer, suggest, why_none

COVERED = {
    "loss_type": "collision",
    "coverage": Coverage.COVERED,
    "coverage_clause_ids": ["PW-C.1"],
    "estimated_amount": Decimal("9000.00"),
    "vehicle_value": Decimal("9000.00"),
    "third_party": False,
    "referred_to_siu": False,
}
ALL_MAKES_LATE = Repairer(1, "One", "BODYWORK", [], 9)
ALL_MAKES_EARLY = Repairer(2, "Two", "BODYWORK", [], 1)
FORD_LATE = Repairer(3, "Three", "BODYWORK", ["Ford", "Kia"], 9)
FORD_EARLY = Repairer(4, "Four", "BODYWORK", ["Ford"], 5)
GLASS = Repairer(5, "Five", "GLASS", [], 1)
ALL_MAKES_EARLY_TOO = Repairer(6, "Six", "BODYWORK", [], 1)
EVERYBODY = [ALL_MAKES_LATE, ALL_MAKES_EARLY_TOO, ALL_MAKES_EARLY, FORD_LATE, FORD_EARLY, GLASS]


def names(loss_type: str, make: str | None, repairers=EVERYBODY) -> list[str]:
    return [s.name for s in suggest(repairers, loss_type=loss_type, make=make)]


def test_covered_damage_up_to_the_value_of_the_car_gets_a_suggestion() -> None:
    assert why_none(**COVERED) is None
    assert why_none(**{**COVERED, "vehicle_value": None}) is None


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"referred_to_siu": True}, "special investigations"),
        ({"loss_type": "theft", "coverage_clause_ids": ["PW-B.3"]}, "stolen"),
        ({"loss_type": "third_party_injury", "coverage_clause_ids": ["PW-A.1"]}, "injury"),
        ({"coverage": Coverage.REFER, "coverage_clause_ids": ["PW-N.4"]}, "not clear yet"),
        ({"coverage": Coverage.NOT_COVERED, "coverage_clause_ids": ["PW-1.3"]}, "not cover"),
        # Covered, but only for the third party's loss: TPO cover, or worn brakes.
        ({"third_party": True, "coverage_clause_ids": ["PW-A.2", "PW-A.4"]}, "not cover"),
        ({"third_party": True, "coverage_clause_ids": ["PW-A.2", "PW-A.4", "PW-X.5"]}, "not cover"),
        ({"estimated_amount": Decimal("9000.01")}, "above the value"),
    ],
)
def test_no_suggestion_with_the_reason(changes, reason) -> None:
    assert reason in why_none(**{**COVERED, **changes})


def test_an_estimate_with_a_third_party_can_be_above_the_value() -> None:
    both = {"third_party": True, "coverage_clause_ids": ["PW-A.2", "PW-A.4", "PW-C.1"]}
    assert why_none(**{**COVERED, **both, "estimated_amount": Decimal("20000")}) is None


def test_specialists_first_then_the_earliest_start_then_the_lowest_number() -> None:
    assert names("collision", "Ford") == ["Four", "Three", "Two"]
    assert names("collision", "BMW") == ["Two", "Six", "One"]
    assert names("collision", None) == ["Two", "Six", "One"]


def test_the_order_of_the_input_does_not_matter() -> None:
    assert names("collision", "Ford", EVERYBODY[::-1]) == names("collision", "Ford")


def test_only_repairers_that_do_the_work() -> None:
    assert names("windscreen", "Ford") == ["Five"]
    assert names("flood", "Ford") == []


def test_every_reason_is_true_for_that_repairer() -> None:
    first, _, third = suggest(EVERYBODY, loss_type="vandalism", make="Ford")
    assert first.reasons == ("Repairs bodywork", "Specialist for Ford", "Can start in 5 days")
    assert third.reasons == ("Repairs bodywork", "Works on all makes", "Can start in 1 day")
