"""The four look-ups of the triage agent (FR-M06, ER-C). They only read.

The backend builds them for one claim and hands them to ai/agent as plain functions.
PostgreSQL opens their transactions read-only, so even a mistake here cannot change a claim.
"""

import re
import time
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from ai.agent.checks import Case, Toolbox
from ai.agent.graph import ToolError
from backend.app.db.models import Claim, Policy, TriageScore, Vehicle
from backend.app.db.queries.chunks import clauses_by_id, closest_clauses
from backend.app.db.queries.policies import get_policy
from backend.app.settings import Settings
from core.actions import Action, allowed_actions
from core.coverage import Coverage
from core.settlement import highest_offer
from core.triage import Route
from pipelines.embedding import embed_question

CLAUSES = 5  # fewer than in /chat: a run searches twice, and every clause costs reading time
MAX_QUERY = 500  # characters
_CLAUSE_ID = re.compile(r"\b(?:PW|CM)-\w+\.\d+")

_MEANING = {
    Action.CONFIRM_ROUTE: "handle the claim in the route that the rules gave",
    Action.REFER_SIU: (
        "refer it to the special investigations unit, because it has two or more fraud indicators"
    ),
    Action.SETTLEMENT_OFFER: (
        "offer the amount that the rules calculated, when the description fits the recorded facts"
    ),
    Action.REQUEST_INFO: (
        "only when a recorded fact is missing (policy, police report number) or the description "
        "contradicts the recorded facts. Documents still to be collected, such as photographs, "
        "belong in next_steps"
    ),
}


# What a request for information has to ask for, by the clause of the rules, and why.
_MISSING = {
    "PW-N.2": ("the police report number", ", which is missing"),
    "PW-N.4": ("the correct policy number", ", because no policy has the one that was given"),
}


@dataclass(frozen=True)
class ClaimFile:
    """Claim, policy and rule results, read once: a pipeline run in between changes nothing."""

    claim: Claim
    policy: Policy | None
    vehicle: Vehicle | None
    rules: TriageScore
    offer: Decimal | None


def read_claim_file(engine: Engine, claim_id: str) -> ClaimFile:
    with Session(_read_only(engine), expire_on_commit=False) as session:
        return _read(session, claim_id)


def open_case(engine: Engine, settings: Settings, file: ClaimFile, deadline: float) -> Case:
    """The case that the agent works on. `deadline` is a time.monotonic() value."""

    def search_wording(query: str) -> dict:
        return _search_wording(
            _read_only(engine), settings, deadline, query, file.rules.coverage_clause_ids
        )

    def open_toolbox(mentioned: str | None) -> Toolbox:
        return _toolbox(file, mentioned, search_wording)

    return Case(
        claim_id=file.claim.claim_id,
        description=file.claim.description,
        has_policy=file.policy is not None,
        coverage_result=file.rules.coverage_result,
        rule_clause_ids=tuple(file.rules.coverage_clause_ids),
        open_toolbox=open_toolbox,
    )


def _read_only(engine: Engine) -> Engine:
    return engine.execution_options(postgresql_readonly=True)


def _read(session: Session, claim_id: str) -> ClaimFile:
    claim = session.get_one(Claim, claim_id)
    rules = session.get_one(TriageScore, claim_id)
    policy, vehicle = (claim.policy_no and get_policy(session, claim.policy_no)) or (None, None)
    offer = highest_offer(
        coverage=Coverage(rules.coverage_result),
        estimated_amount=claim.estimated_amount,
        excess=rules.excess_applicable,
        vehicle_value=vehicle.value if vehicle else None,
        third_party=claim.third_party,
    )
    return ClaimFile(claim, policy, vehicle, rules, offer)


def _toolbox(file: ClaimFile, mentioned: str | None, search_wording) -> Toolbox:
    claim, rules = file.claim, file.rules
    # An exclusion only takes cover away, so on a claim that is not covered it changes nothing.
    differs = (
        mentioned not in (None, claim.circumstance)
        and rules.coverage_result != Coverage.NOT_COVERED
    )
    warning = None
    if differs:
        warning = (
            f"The description mentions {_words(mentioned)}, but the recorded facts do not. "
            "Ask the caller about it."
        )
    actions = allowed_actions(
        coverage=Coverage(rules.coverage_result),
        clause_ids=rules.coverage_clause_ids,
        indicator_count=len(rules.indicators),
        route=Route(rules.preliminary_route),
        third_party=claim.third_party,
        offer=file.offer,
        description_differs=differs,
    )

    def get_claim(claim_id: str) -> dict:
        _only_this(claim, claim_id)
        return {
            "claim_id": claim.claim_id,
            "policy_no": claim.policy_no,
            "loss_type": claim.loss_type,
            "loss_date": claim.loss_date.isoformat(),
            "reported_date": claim.reported_at.date().isoformat(),
            "circumstance": claim.circumstance,
            "description": claim.description,
            "estimated_amount": str(claim.estimated_amount),
            "injuries": claim.injuries,
            "third_party": claim.third_party,
            "police_report_no": claim.police_report_no,
        }

    def get_this_policy(policy_no: str) -> dict:
        policy, vehicle = file.policy, file.vehicle
        if policy is None:
            raise ToolError("This claim has no known policy")
        if policy_no != policy.policy_no:
            raise ToolError(
                f"The policy of this claim is {policy.policy_no}. Call get_policy again with it"
            )
        # The driver's age is left out on purpose (ADR-011).
        return {
            "policy_no": policy.policy_no,
            "cover_type": policy.cover_type,
            "start_date": policy.start_date.isoformat(),
            "end_date": policy.end_date.isoformat(),
            "compulsory_excess": str(policy.compulsory_excess),
            "voluntary_excess": str(policy.voluntary_excess),
            "young_driver_excess": str(policy.young_driver_excess),
            "vehicle": f"{vehicle.make} {vehicle.model}" if vehicle else None,
            "vehicle_value": str(vehicle.value) if vehicle else None,
        }

    def score_indicators(claim_id: str) -> dict:
        _only_this(claim, claim_id)
        excess = rules.excess_applicable
        return {
            "coverage_result": rules.coverage_result,
            "coverage_reason": rules.coverage_reason,
            "coverage_clause_ids": rules.coverage_clause_ids,
            "excess": None if excess is None else str(excess),
            "preliminary_route": rules.preliminary_route,
            "score": rules.score,
            "indicators": [indicator["detail"] for indicator in rules.indicators],
            "possible_actions": {action: _meaning(action, file) for action in actions},
            **({"warning": warning} if warning else {}),
        }

    return Toolbox(
        tools={
            "get_claim": get_claim,
            "get_policy": get_this_policy,
            "score_indicators": score_indicators,
            "search_wording": search_wording,
        },
        actions=tuple(actions),
        warning=warning,
        settled=_settled(claim),
        missing=missing[0] if (missing := _missing(file)) else None,
    )


def _missing(file: ClaimFile) -> tuple[str, str] | None:
    found = (_MISSING.get(clause_id) for clause_id in file.rules.coverage_clause_ids)
    return next(filter(None, found), None)


def _settled(claim: Claim) -> dict[str, str]:
    """What the handler need not ask for, because the record answers it: words, and why."""
    settled = {}
    if claim.police_report_no:
        settled["police report"] = f"The claim has the police report {claim.police_report_no}"
    if not claim.injuries:
        settled["injur"] = "Nobody was injured"
    return settled


def _only_this(claim: Claim, claim_id: str) -> None:
    if claim_id != claim.claim_id:
        raise ToolError(f"This run is about {claim.claim_id} only")


def _meaning(action: Action, file: ClaimFile) -> str:
    if action is Action.REQUEST_INFO and (missing := _missing(file)):
        return "ask for " + "".join(missing)
    detail = {
        Action.CONFIRM_ROUTE: f" ({file.rules.preliminary_route})",
        Action.SETTLEMENT_OFFER: f" (£{file.offer:,.2f})" if file.offer else "",
    }
    return _MEANING[action] + detail.get(action, "")


def _words(circumstance: str) -> str:
    return circumstance.replace("_", " ")


def _search_wording(
    engine: Engine, settings: Settings, deadline: float, query: str, rule_clauses: list[str]
) -> dict:
    """Clauses by ID if the query names any that exist, else the closest ones by meaning.

    A search by meaning also returns the clauses that the rules used. The model often asks in
    its own words, and without their text it explained the result with another clause.
    """
    if len(query) > MAX_QUERY:
        raise ToolError(f"The query is longer than {MAX_QUERY} characters")
    rows = []
    clause_ids = _CLAUSE_ID.findall(query)
    if clause_ids:
        with Session(engine) as session:
            rows = clauses_by_id(session, clause_ids)
    if not rows:
        # No connection is held during the call to Ollama.
        remaining = max(1.0, deadline - time.monotonic())
        vector = embed_question(
            settings.ollama_base_url, settings.embed_model, query, timeout=remaining
        )
        with Session(engine) as session:
            used = clauses_by_id(session, rule_clauses)
            closest = closest_clauses(session, vector, settings.embed_model, CLAUSES)
        known = {row.clause_id for row in used}
        rows = [*used, *(row for row in closest if row.clause_id not in known)]
    if not rows:
        raise ToolError("The clauses have not been loaded")
    return {
        "clauses": [
            {
                "clause_id": row.clause_id,
                "title": row.title,
                "applies_to": ", ".join(row.cover_types),
                "text": row.content,
            }
            for row in rows
        ]
    }
