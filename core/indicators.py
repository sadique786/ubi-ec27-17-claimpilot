"""Fraud indicators: facts that deserve a closer look, never proof (manual CM-5.1, CM-5.2).

The driver's age is deliberately not an input (NFR-1, ADR-011).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

EARLY_LOSS_DAYS = 14
LATE_REPORT_DAYS = 30
FREQUENT_WINDOW_DAYS = 365
FREQUENT_EARLIER_CLAIMS = 3  # with this claim, the fourth in the window


@dataclass(frozen=True)
class Indicator:
    code: str
    detail: str


def find_indicators(
    *,
    loss_date: date,
    reported_date: date,
    loss_type: str,
    estimated_amount: Decimal,
    police_report_no: str | None,
    policy_start: date | None,
    vehicle_value: Decimal | None,
    earlier_loss_dates: Sequence[date],
) -> tuple[Indicator, ...]:
    """All indicators for one claim, in a fixed order.

    `earlier_loss_dates` are the loss dates of claims on the same policy that were
    reported before this one, so a later claim never changes an older result.
    `policy_start` and `vehicle_value` are None when the policy was not found.
    """
    found = []
    if policy_start is not None:
        days = (loss_date - policy_start).days
        if 0 <= days <= EARLY_LOSS_DAYS:
            found.append(Indicator("EARLY_LOSS", f"Loss {days} days after the policy started"))

    delay = (reported_date - loss_date).days
    if delay > LATE_REPORT_DAYS:
        found.append(Indicator("LATE_REPORT", f"Reported {delay} days after the loss"))

    own_vehicle = loss_type != "third_party_injury"
    if own_vehicle and vehicle_value is not None and estimated_amount > vehicle_value:
        found.append(
            Indicator(
                "ESTIMATE_ABOVE_VALUE",
                f"Estimate £{estimated_amount:,.2f} is above the vehicle value "
                f"£{vehicle_value:,.2f}",
            )
        )

    if loss_type == "theft" and not police_report_no:
        found.append(Indicator("THEFT_NO_POLICE_REPORT", "Theft without a police report number"))

    nearby = sum(abs((loss_date - d).days) <= FREQUENT_WINDOW_DAYS for d in earlier_loss_dates)
    if nearby >= FREQUENT_EARLIER_CLAIMS:
        found.append(
            Indicator("FREQUENT_CLAIMS", f"{nearby} earlier claims on this policy within a year")
        )
    return tuple(found)
