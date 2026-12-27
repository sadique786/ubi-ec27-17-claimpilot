"""The highest settlement offer on a claim (claims manual CM-6.2, CM-6.3).

The language model never calculates or changes this amount, and a team leader cannot go
above it. An approved offer is only recorded: no money is paid (CM-6.4).
"""

from decimal import Decimal

from core.coverage import Coverage


def highest_offer(
    *,
    coverage: Coverage,
    estimated_amount: Decimal,
    excess: Decimal | None,
    vehicle_value: Decimal | None,
    third_party: bool,
) -> Decimal | None:
    """The cost minus the excess, or None when no offer may be made.

    The vehicle's value limits the cost of the insured vehicle only. With a third party
    the one estimate can include their loss, so the value is no limit then.
    """
    if coverage is not Coverage.COVERED:
        return None
    if excess is None:
        raise ValueError("a covered claim always has an excess")
    cost = estimated_amount
    if vehicle_value is not None and not third_party:
        cost = min(cost, vehicle_value)
    offer = cost - excess
    return offer if offer > 0 else None
