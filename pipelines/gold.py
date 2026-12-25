"""Gold: apply the core/ rules to published claims (FR-M03, AC-02, ER-A).

Pure functions on plain dictionaries. The batch and process_fnol both call build_gold, so
a claim gets the same result whichever way it arrives.

A claim is a dict of the claims intake columns. A policy is a dict with the policy's
columns and its vehicle's registration, make, model and value, or None when unknown.
"""

import hashlib
import json
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import UTC, date

from core.coverage import LossFacts, PolicyTerms, decide
from core.excess import ExcessTerms, excess_for
from core.indicators import find_indicators
from core.rules_version import RULES_VERSION
from core.triage import decision_due_at, triage


@dataclass(frozen=True)
class GoldRows:
    triage: dict  # one row of triage_scores
    view: dict  # one row of claims_triage_view


def build_gold(claim: dict, policy: dict | None, earlier_loss_dates: list[date]) -> GoldRows:
    """All rule results for one claim. `earlier_loss_dates`: see loss_dates_reported_before."""
    reported_at = claim["reported_at"].astimezone(UTC)
    reported_date = reported_at.date()
    decision = decide(
        LossFacts(
            loss_date=claim["loss_date"],
            reported_date=reported_date,
            loss_type=claim["loss_type"],
            circumstance=claim["circumstance"],
            third_party=claim["third_party"],
            injuries=claim["injuries"],
            police_report_no=claim["police_report_no"],
        ),
        policy and PolicyTerms(policy["start_date"], policy["end_date"], policy["cover_type"]),
    )
    excess = excess_for(
        decision,
        policy
        and ExcessTerms(
            compulsory=policy["compulsory_excess"],
            voluntary=policy["voluntary_excess"],
            young_driver=policy["young_driver_excess"],
            driver_age=policy["driver_age"],
        ),
    )
    indicators = find_indicators(
        loss_date=claim["loss_date"],
        reported_date=reported_date,
        loss_type=claim["loss_type"],
        estimated_amount=claim["estimated_amount"],
        police_report_no=claim["police_report_no"],
        policy_start=policy["start_date"] if policy else None,
        vehicle_value=policy["value"] if policy else None,
        earlier_loss_dates=earlier_loss_dates,
    )
    result = triage(
        coverage=decision.result,
        indicator_count=len(indicators),
        estimated_amount=claim["estimated_amount"],
        injuries=claim["injuries"],
        third_party=claim["third_party"],
        loss_type=claim["loss_type"],
    )
    shared = {
        "claim_id": claim["claim_id"],
        "coverage_result": decision.result.value,
        "preliminary_route": result.route.value,
        "score": result.score,
        "rules_version": RULES_VERSION,
    }
    known = policy or {}
    return GoldRows(
        triage={
            **shared,
            "score_points": dict(result.points),
            "indicators": [asdict(indicator) for indicator in indicators],
            "coverage_clause_ids": list(decision.clause_ids),
            "coverage_reason": decision.reason,
            "excess_applicable": excess.amount if excess else None,
        },
        view={
            **shared,
            "policy_no": known.get("policy_no"),
            "cover_type": known.get("cover_type"),
            "policy_start": known.get("start_date"),
            "policy_end": known.get("end_date"),
            "vehicle_registration": known.get("registration"),
            "vehicle_make": known.get("make"),
            "vehicle_model": known.get("model"),
            "vehicle_value": known.get("value"),
            "loss_type": claim["loss_type"],
            "loss_date": claim["loss_date"],
            "reported_at": reported_at,
            "estimated_amount": claim["estimated_amount"],
            "indicator_codes": [indicator.code for indicator in indicators],
            "sla_due_at": decision_due_at(result.route, reported_at),
        },
    )


def _reporting_order(claim: dict) -> tuple:
    return claim["reported_at"], claim["claim_id"]


def loss_dates_reported_before(claim: dict, same_policy: Iterable[dict]) -> list[date]:
    """Loss dates of the claims on this policy that were reported before this one.

    Judging a claim on what was known when it was reported means that a later claim never
    changes an older result, so batch and online results agree."""
    return [
        other["loss_date"]
        for other in same_policy
        if _reporting_order(other) < _reporting_order(claim)
    ]


def build_all(claims: list[dict], policies: dict[str, dict]) -> list[GoldRows]:
    """Gold rows for every claim, ordered by claim ID."""
    by_policy: dict[str, list[dict]] = defaultdict(list)
    for claim in claims:
        if claim["policy_no"] is not None:
            by_policy[claim["policy_no"]].append(claim)
    return [
        build_gold(
            claim,
            policies.get(claim["policy_no"]),
            loss_dates_reported_before(claim, by_policy.get(claim["policy_no"], [])),
        )
        for claim in sorted(claims, key=lambda claim: claim["claim_id"])
    ]


def content_hash(rows: Iterable[GoldRows]) -> str:
    """SHA-256 of the rule results. Leaves out run_id and timestamps of the run, so equal
    inputs give equal hashes on every run (ER-E)."""
    digest = hashlib.sha256()
    for row in rows:
        digest.update(json.dumps(asdict(row), sort_keys=True, default=str).encode())
    return digest.hexdigest()
