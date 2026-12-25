"""The rules on the full synthetic data set: every claim gets a result, and the fraud
indicators find exactly the claims that the generator injected (FR-M03, AC-02)."""

from collections import defaultdict
from datetime import date
from decimal import Decimal

import pytest

from core.coverage import LossFacts, PolicyTerms, decide
from core.excess import ExcessTerms, excess_for
from core.indicators import find_indicators
from core.triage import Route, triage
from pipelines.generate import generate

TRUTH_NAMES = {
    "EARLY_LOSS": "early_loss",
    "LATE_REPORT": "late_report",
    "ESTIMATE_ABOVE_VALUE": "estimate_above_value",
    "THEFT_NO_POLICE_REPORT": "theft_without_police_report",
    "FREQUENT_CLAIMS": "frequent_claims",
}


def pounds(pence: int) -> Decimal:
    return Decimal(pence) / 100


@pytest.fixture(scope="module")
def dataset():
    return generate(42, 5000, 10000, date(2026, 12, 1))


@pytest.fixture(scope="module")
def results(dataset) -> dict[str, tuple]:
    policies = {policy.policy_no: policy for policy in dataset.policies}
    earlier: dict[str, list[date]] = defaultdict(list)
    results = {}
    for claim in dataset.claims:  # already in reporting order
        policy = policies.get(claim.policy_no)
        facts = LossFacts(
            loss_date=claim.loss_date,
            reported_date=claim.reported_at.date(),
            loss_type=claim.loss_type,
            circumstance=claim.circumstance,
            third_party=claim.third_party,
            injuries=claim.injuries,
            police_report_no=claim.police_report_no,
        )
        terms = policy and PolicyTerms(policy.start_date, policy.end_date, policy.cover_type)
        decision = decide(facts, terms)
        excess = excess_for(
            decision,
            policy
            and ExcessTerms(
                pounds(policy.compulsory_excess),
                pounds(policy.voluntary_excess),
                pounds(policy.young_driver_excess),
                policy.driver_age,
            ),
        )
        indicators = find_indicators(
            loss_date=claim.loss_date,
            reported_date=claim.reported_at.date(),
            loss_type=claim.loss_type,
            estimated_amount=pounds(claim.estimate),
            police_report_no=claim.police_report_no,
            policy_start=policy.start_date if policy else None,
            vehicle_value=pounds(policy.vehicle_value) if policy else None,
            earlier_loss_dates=earlier[claim.policy_no],
        )
        earlier[claim.policy_no].append(claim.loss_date)
        outcome = triage(
            coverage=decision.result,
            indicator_count=len(indicators),
            estimated_amount=pounds(claim.estimate),
            injuries=claim.injuries,
            third_party=claim.third_party,
            loss_type=claim.loss_type,
        )
        results[claim.claim_id] = (decision, excess, indicators, outcome)
    return results


def test_every_claim_gets_a_cited_decision_and_one_route(results) -> None:
    assert len(results) == 10000
    for decision, excess, _, outcome in results.values():
        assert decision.clause_ids and decision.reason
        assert (excess is not None) == (decision.result == "COVERED")
        assert outcome.route in Route
    assert {outcome.route for *_, outcome in results.values()} == set(Route)


@pytest.mark.parametrize(("code", "condition"), TRUTH_NAMES.items())
def test_indicators_find_exactly_the_injected_claims(code, condition, results, dataset) -> None:
    flagged = {
        claim_id
        for claim_id, (_, _, indicators, _) in results.items()
        if code in {indicator.code for indicator in indicators}
    }
    assert flagged == set(dataset.truth[condition])
