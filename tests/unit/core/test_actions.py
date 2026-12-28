"""Which actions the agent may propose (ADR-006; manual CM-3.2, CM-3.3, CM-4.1, CM-5.3)."""

from decimal import Decimal

import pytest

from core.actions import allowed_actions
from core.coverage import Coverage
from core.triage import Route

SIMPLE = {  # covered, fast track, nothing unusual
    "coverage": Coverage.COVERED,
    "clause_ids": ["PW-C.1"],
    "indicator_count": 0,
    "route": Route.FAST_TRACK,
    "third_party": False,
    "offer": Decimal("1048.00"),
    "description_differs": False,
}
NOT_COVERED = {"coverage": Coverage.NOT_COVERED, "clause_ids": ["PW-1.3"], "offer": None}


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, ["SETTLEMENT_OFFER", "REQUEST_INFO"]),
        # each condition for an offer on its own
        ({"route": Route.STANDARD}, ["CONFIRM_ROUTE", "REQUEST_INFO"]),
        ({"indicator_count": 1}, ["CONFIRM_ROUTE", "REQUEST_INFO"]),
        ({"third_party": True}, ["CONFIRM_ROUTE", "REQUEST_INFO"]),
        ({"offer": None}, ["CONFIRM_ROUTE", "REQUEST_INFO"]),
        (NOT_COVERED, ["CONFIRM_ROUTE"]),
        # referred: a missing fact can be asked for, an exclusion with a third party cannot
        *(
            ({"coverage": Coverage.REFER, "clause_ids": [clause], "offer": None}, ["REQUEST_INFO"])
            for clause in ("PW-N.2", "PW-N.4", "PW-N.5")
        ),
        (
            {"coverage": Coverage.REFER, "clause_ids": ["PW-X.1", "PW-X.7"], "offer": None},
            ["CONFIRM_ROUTE", "REQUEST_INFO"],
        ),
        # the caller's words mention an exclusion that the record does not have
        ({"description_differs": True}, ["REQUEST_INFO"]),
        ({**NOT_COVERED, "description_differs": True}, ["CONFIRM_ROUTE"]),  # it changes nothing
        # two indicators come before everything else
        ({"indicator_count": 2}, ["REFER_SIU"]),
        ({**NOT_COVERED, "indicator_count": 3, "description_differs": True}, ["REFER_SIU"]),
    ],
)
def test_the_first_rule_that_fits_counts(changes, expected) -> None:
    assert list(allowed_actions(**{**SIMPLE, **changes})) == expected
