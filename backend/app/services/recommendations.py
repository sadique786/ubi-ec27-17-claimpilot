"""The team leader's decision on a recommendation. The only place that sets a disposition.

The decision, the claim's new state and the audit row are saved in the request's single
transaction: all of them or none (AC-04, ADR-008).
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import insert
from sqlalchemy.orm import Session

from backend.app.db.models import AuditEntry, Claim, Recommendation, TriageScore
from backend.app.db.queries.policies import get_policy
from backend.app.errors import ErrorDetail, RequestProblem
from core.coverage import Coverage
from core.settlement import highest_offer


@dataclass(frozen=True)
class Decision:
    """What takes effect. `route` and `amount` only for the actions that need them."""

    action: str
    route: str | None = None
    amount: Decimal | None = None


def approve(
    session: Session,
    recommendation_id: int,
    *,
    override: Decision | None,
    reason: str | None,
    user_id: int,
    request_id: str,
) -> None:
    """Put the proposal into effect, or the leader's own choice if `override` is given."""
    recommendation, claim = _lock_pending(session, recommendation_id)
    if override is None:
        # The leader approves what the screen showed: the route and amount of the proposal.
        decision = Decision(
            recommendation.action, recommendation.proposed_route, recommendation.proposed_amount
        )
        if decision.action == "SETTLEMENT_OFFER":
            problem = _offer_problem(session, claim, decision.amount)
            if problem:
                raise RequestProblem(
                    409, f"This offer can no longer be approved. {problem.problem}", []
                )
    else:
        decision = _checked_override(session, recommendation, claim, override)

    recommendation.status = "APPROVED" if override is None else "OVERRIDDEN"
    recommendation.final_action = decision.action
    recommendation.final_route = decision.route
    recommendation.final_amount = decision.amount
    before = _state(claim)
    if decision.action == "REQUEST_INFO":
        claim.status = "INFO_REQUESTED"
    else:
        claim.status = "DISPOSITIONED"
        claim.disposition = "SIU_REFERRAL" if decision.action == "REFER_SIU" else decision.route
        claim.settlement_offer_amount = decision.amount
    claim.decided_recommendation_id = recommendation.id
    _finish(session, recommendation, claim, before, reason, user_id, request_id)


def reject(
    session: Session, recommendation_id: int, *, reason: str, user_id: int, request_id: str
) -> None:
    """Nothing takes effect, and the agent can run on the claim again."""
    recommendation, claim = _lock_pending(session, recommendation_id)
    recommendation.status = "REJECTED"
    before = _state(claim)
    # An open claim points to a decision only if that decision was to ask for information.
    claim.status = "NEW" if claim.decided_recommendation_id is None else "INFO_REQUESTED"
    _finish(session, recommendation, claim, before, reason, user_id, request_id)


def _lock_pending(session: Session, recommendation_id: int) -> tuple[Recommendation, Claim]:
    """Both rows, locked until the transaction ends, so a second decision has to wait."""
    recommendation = session.get(Recommendation, recommendation_id, with_for_update=True)
    if recommendation is None:
        raise RequestProblem(404, "Recommendation not found", [])
    if recommendation.status != "PENDING":
        raise RequestProblem(409, "This recommendation was already decided", [])
    claim = session.get_one(Claim, recommendation.claim_id, with_for_update=True)
    return recommendation, claim


def _checked_override(
    session: Session, recommendation: Recommendation, claim: Claim, override: Decision
) -> Decision:
    """The override with its route filled in. Refused (422) if it is not allowed."""
    rules_route = session.get_one(TriageScore, claim.claim_id).preliminary_route
    route, problem = None, None
    if override.action == "CHANGE_ROUTE":
        route = override.route
        if route == rules_route:
            problem = ErrorDetail(
                field="body.override.route",
                problem="This is already the route of the rules: use CONFIRM_ROUTE",
            )
    elif override.action == "CONFIRM_ROUTE":
        route = rules_route
    elif override.action == "SETTLEMENT_OFFER":
        route = rules_route
        problem = _offer_problem(session, claim, override.amount)

    decision = Decision(override.action, route, override.amount)
    proposed = (
        recommendation.action,
        recommendation.proposed_route,
        recommendation.proposed_amount,
    )
    if problem is None and proposed == (decision.action, decision.route, decision.amount):
        problem = ErrorDetail(
            field="body.override", problem="This is what the agent proposed: approve it instead"
        )
    if problem:
        raise RequestProblem(422, "This override is not allowed", [problem])
    return decision


def _offer_problem(session: Session, claim: Claim, amount: Decimal) -> ErrorDetail | None:
    """Why this amount may not be offered (CM-6.2, CM-6.3), or None."""
    rules = session.get_one(TriageScore, claim.claim_id)
    if rules.coverage_result != Coverage.COVERED:
        return ErrorDetail(
            field="body.override.action",
            problem="No offer is allowed: the rules do not say that the claim is covered (CM-6.3)",
        )
    _, vehicle = (claim.policy_no and get_policy(session, claim.policy_no)) or (None, None)
    highest = highest_offer(
        coverage=Coverage(rules.coverage_result),
        estimated_amount=claim.estimated_amount,
        excess=rules.excess_applicable,
        vehicle_value=vehicle.value if vehicle else None,
        third_party=claim.third_party,
    )
    if highest is None:
        return ErrorDetail(
            field="body.override.action",
            problem="No offer is possible: the excess is not lower than the cost (CM-6.2)",
        )
    if amount > highest:
        return ErrorDetail(
            field="body.override.amount",
            problem=f"The highest offer on this claim is £{highest:,.2f} (CM-6.2)",
        )
    return None


def _state(claim: Claim) -> dict:
    offer = claim.settlement_offer_amount
    return {
        "status": claim.status,
        "disposition": claim.disposition,
        "settlement_offer_amount": None if offer is None else str(offer),
    }


def _finish(
    session: Session,
    recommendation: Recommendation,
    claim: Claim,
    before: dict,
    reason: str | None,
    user_id: int,
    request_id: str,
) -> None:
    """Who, when and why, on the recommendation, the claim and in the audit log."""
    now = datetime.now(UTC)
    recommendation.decided_by = user_id
    recommendation.decided_at = now
    recommendation.decision_reason = reason
    claim.updated_by = user_id
    claim.updated_at = now
    claim.version += 1
    session.flush()
    session.execute(
        insert(AuditEntry).values(
            actor_id=user_id,
            actor_type="user",
            action=f"RECOMMENDATION_{recommendation.status}",
            entity_type="claim",
            entity_id=claim.claim_id,
            before=before,
            after={
                **_state(claim),
                "recommendation_id": recommendation.id,
                "proposed_action": recommendation.action,
                "final_action": recommendation.final_action,
                "reason": reason,
            },
            request_id=request_id,
        )
    )
