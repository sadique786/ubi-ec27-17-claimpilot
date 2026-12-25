"""The excess on a covered claim (policy wording PW-E.1 to PW-E.6).

This is the only rule that uses the driver's age (ADR-011).
"""

from dataclasses import dataclass
from decimal import Decimal

from core.coverage import Coverage, CoverageDecision

YOUNG_DRIVER_AGE_LIMIT = 25  # the extra excess applies below this age
WINDSCREEN_EXCESS = Decimal("75.00")


@dataclass(frozen=True)
class ExcessTerms:
    compulsory: Decimal
    voluntary: Decimal
    young_driver: Decimal
    driver_age: int


@dataclass(frozen=True)
class Excess:
    amount: Decimal
    clause_ids: tuple[str, ...]


def excess_for(decision: CoverageDecision, terms: ExcessTerms | None) -> Excess | None:
    """The excess in pounds, or None when the claim is not covered (PW-E.6)."""
    if decision.result is not Coverage.COVERED:
        return None
    if terms is None:
        raise ValueError("a covered claim always has a policy")
    if "D" in decision.sections:
        return Excess(WINDSCREEN_EXCESS, ("PW-E.4",))
    if not {"B", "C"} & set(decision.sections):
        return Excess(Decimal("0.00"), ("PW-E.5",))

    amount, clauses = terms.compulsory, ["PW-E.1"]
    if terms.voluntary > 0:
        amount += terms.voluntary
        clauses.append("PW-E.2")
    if terms.driver_age < YOUNG_DRIVER_AGE_LIMIT:
        amount += terms.young_driver
        clauses.append("PW-E.3")
    return Excess(amount, tuple(clauses))
