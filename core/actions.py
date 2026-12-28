"""Which actions the triage agent may propose for a claim (ADR-006, ADR-008).

The claims manual already says when some actions are allowed, so code decides that and the
model chooses from what is left. A team leader is not bound by this list: an override can
be any action, within the limit on offers (core/settlement.py).
"""

from collections.abc import Collection
from decimal import Decimal
from enum import StrEnum

from core.coverage import Coverage
from core.triage import Route

# CM-5.3: from this number on, a referral to special investigations is proposed.
INDICATORS_FOR_REFERRAL = 2
# Referred because a fact is missing or contradicts another one: only the customer can help.
FACT_MISSING_CLAUSES = frozenset({"PW-N.2", "PW-N.4", "PW-N.5"})


class Action(StrEnum):
    """What the agent can propose. Changing the route is left to a team leader."""

    CONFIRM_ROUTE = "CONFIRM_ROUTE"
    REFER_SIU = "REFER_SIU"
    SETTLEMENT_OFFER = "SETTLEMENT_OFFER"
    REQUEST_INFO = "REQUEST_INFO"


def allowed_actions(
    *,
    coverage: Coverage,
    clause_ids: Collection[str],
    indicator_count: int,
    route: Route,
    third_party: bool,
    offer: Decimal | None,
    description_differs: bool,
) -> tuple[Action, ...]:
    """The first rule that fits counts.

    `offer` is the highest possible offer or None (core/settlement.py). `description_differs`:
    the caller's own words mention an exclusion that the recorded facts do not have.
    """
    if indicator_count >= INDICATORS_FOR_REFERRAL:
        return (Action.REFER_SIU,)
    if coverage is Coverage.REFER and FACT_MISSING_CLAUSES.intersection(clause_ids):
        return (Action.REQUEST_INFO,)  # CM-3.3
    if coverage is Coverage.NOT_COVERED:
        return (Action.CONFIRM_ROUTE,)  # CM-3.2: a person reads the clauses and explains them
    if description_differs:
        return (Action.REQUEST_INFO,)
    if (
        coverage is Coverage.COVERED
        and route is Route.FAST_TRACK
        and indicator_count == 0
        and not third_party  # one estimate for both losses, so no offer can be worked out
        and offer is not None
    ):
        return (Action.SETTLEMENT_OFFER, Action.REQUEST_INFO)  # CM-4.1, CM-6.2
    return (Action.CONFIRM_ROUTE, Action.REQUEST_INFO)
