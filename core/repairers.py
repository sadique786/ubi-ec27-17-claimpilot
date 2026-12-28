"""Which repairers to suggest for the damage to the insured car (FR-G03).

Advice only: nothing is booked, and the suggestion changes no rule result, route or
decision. Claims have no address, so distance cannot count.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal

from core.coverage import COVER_CLAUSE, Coverage

MAX_SUGGESTIONS = 3

# The kind of work for each loss type. A stolen car and an injury need no repairer.
WORK_NEEDED = {
    "collision": "BODYWORK",
    "vandalism": "BODYWORK",
    "windscreen": "GLASS",
    "fire": "FIRE_AND_FLOOD",
    "flood": "FIRE_AND_FLOOD",
}
_WORK_REASON = {
    "BODYWORK": "Repairs bodywork",
    "GLASS": "Repairs glass",
    "FIRE_AND_FLOOD": "Repairs fire and flood damage",
}


@dataclass(frozen=True)
class Repairer:
    id: int
    name: str
    work: str  # BODYWORK, GLASS or FIRE_AND_FLOOD
    makes: Sequence[str]  # empty: all makes
    start_in_days: int


@dataclass(frozen=True)
class Suggestion:
    id: int
    name: str
    reasons: tuple[str, ...]


def why_none(
    *,
    loss_type: str,
    coverage: Coverage,
    coverage_clause_ids: Sequence[str],
    estimated_amount: Decimal,
    vehicle_value: Decimal | None,
    third_party: bool,
    referred_to_siu: bool,
) -> str | None:
    """The reason why this claim gets no suggestion, or None when it gets one."""
    if referred_to_siu:
        return "The claim is with the special investigations unit."
    if loss_type == "theft":
        return "The car was stolen."
    if loss_type == "third_party_injury":
        return "The claim is for an injury."
    if coverage is Coverage.REFER:
        return "It is not clear yet whether the policy covers the damage."
    # A covered collision can be about the third party's loss alone (PW-A.4).
    if coverage is Coverage.NOT_COVERED or COVER_CLAUSE[loss_type] not in coverage_clause_ids:
        return "The policy does not cover the damage to the insured car."
    # With a third party the one estimate can include their loss (as in core/settlement.py).
    if vehicle_value is not None and not third_party and estimated_amount > vehicle_value:
        return "The estimate is above the value of the car."
    return None


def suggest(
    repairers: Iterable[Repairer], *, loss_type: str, make: str | None
) -> tuple[Suggestion, ...]:
    """Up to three repairers that do this work on this make, always in the same order.

    Specialists for the make first, then the earliest start, then the lowest number.
    """
    work = WORK_NEEDED[loss_type]
    suitable = [r for r in repairers if r.work == work and (not r.makes or make in r.makes)]
    suitable.sort(key=lambda r: (not r.makes, r.start_in_days, r.id))
    return tuple(Suggestion(r.id, r.name, _reasons(r, make)) for r in suitable[:MAX_SUGGESTIONS])


def _reasons(repairer: Repairer, make: str | None) -> tuple[str, ...]:
    days = repairer.start_in_days
    return (
        _WORK_REASON[repairer.work],
        f"Specialist for {make}" if repairer.makes else "Works on all makes",
        f"Can start in {days} {'day' if days == 1 else 'days'}",
    )
