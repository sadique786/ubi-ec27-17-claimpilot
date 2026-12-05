from datetime import date

import pytest

from core.policy_period import loss_within_period

START, END = date(2026, 1, 1), date(2026, 12, 31)


@pytest.mark.parametrize(
    ("loss", "expected"),
    [
        (date(2025, 12, 31), False),  # day before cover starts
        (START, True),  # first day inclusive
        (date(2026, 6, 15), True),
        (END, True),  # last day inclusive
        (date(2027, 1, 1), False),  # day after cover ends
    ],
)
def test_loss_within_period_boundaries(loss: date, expected: bool) -> None:
    assert loss_within_period(loss, START, END) is expected
