"""Coverage decision: does the policy wording cover this loss? (FR-M03, AC-01)

Follows the order of checks in clause PW-N.7 and stops at the first check that settles
the claim. Every result cites the clauses it relied on. Pure functions: all facts,
including dates, are passed in. The LLM may explain this result but never changes it.
"""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from core.policy_period import loss_within_period


class Coverage(StrEnum):
    COVERED = "COVERED"
    NOT_COVERED = "NOT_COVERED"
    REFER = "REFER"


@dataclass(frozen=True)
class PolicyTerms:
    start_date: date
    end_date: date
    cover_type: str  # TPO, TPFT or COMP


@dataclass(frozen=True)
class LossFacts:
    loss_date: date
    reported_date: date
    loss_type: str
    circumstance: str
    third_party: bool
    injuries: bool
    police_report_no: str | None


@dataclass(frozen=True)
class CoverageDecision:
    result: Coverage
    clause_ids: tuple[str, ...]
    reason: str
    # Policy sections that respond, e.g. ("A", "C"). Empty unless the claim is covered.
    sections: tuple[str, ...] = ()


# PW-1.2: the sections each cover type includes.
SECTIONS_INCLUDED = {"TPO": "A", "TPFT": "AB", "COMP": "ABCD"}

# PW-1.5: the section that deals with the insured vehicle for each loss type.
OWN_VEHICLE_SECTION = {
    "collision": "C",
    "theft": "B",
    "fire": "B",
    "windscreen": "D",
    "vandalism": "C",
    "flood": "C",
}
COVER_CLAUSE = {
    "collision": "PW-C.1",
    "theft": "PW-B.3",
    "fire": "PW-B.1",
    "windscreen": "PW-D.1",
    "vandalism": "PW-C.2",
    "flood": "PW-C.3",
}
NOT_INCLUDED_CLAUSE = {"B": "PW-B.5", "C": "PW-C.6", "D": "PW-D.4"}

# Exclusions that apply to every section (PW-X.1 to PW-X.4).
GENERAL_EXCLUSIONS = {
    "unlicensed_driver": "PW-X.1",
    "alcohol_or_drugs": "PW-X.2",
    "hire_or_reward": "PW-X.3",
    "racing": "PW-X.4",
}
CIRCUMSTANCES = (
    "none_reported",
    *GENERAL_EXCLUSIONS,
    "wear_or_breakdown",
    "keys_left_in_vehicle",
)


def decide(facts: LossFacts, policy: PolicyTerms | None) -> CoverageDecision:
    """Decide cover for one claim. `policy` is None when the policy was not found."""
    if facts.loss_type not in (*OWN_VEHICLE_SECTION, "third_party_injury"):
        raise ValueError(f"unknown loss type {facts.loss_type!r}")
    if facts.circumstance not in CIRCUMSTANCES:
        raise ValueError(f"unknown circumstance {facts.circumstance!r}")

    # 1. Policy not found, or the record contradicts itself.
    if policy is None:
        return _refer("The policy number does not match any policy.", "PW-N.4")
    if facts.loss_date > facts.reported_date:
        return _refer("The loss date is after the report date.", "PW-N.5")
    injury_claim = facts.loss_type == "third_party_injury"
    if injury_claim and not (facts.third_party and facts.injuries):
        return _refer(
            "The claim is for a third party's injury, but the record shows no third party "
            "or no injury.",
            "PW-N.5",
        )

    # 2. Period of insurance.
    if not loss_within_period(facts.loss_date, policy.start_date, policy.end_date):
        return _not_covered("The loss date is outside the period of insurance.", "PW-1.3")

    # 3. Which sections respond?
    included = SECTIONS_INCLUDED[policy.cover_type]
    section_a = injury_claim or (facts.loss_type == "collision" and facts.third_party)
    own = OWN_VEHICLE_SECTION.get(facts.loss_type)
    own_covered = own is not None and own in included
    if not section_a and not own_covered:
        return _not_covered(
            f"Cover type {policy.cover_type} does not include Section {own}.",
            "PW-1.2",
            NOT_INCLUDED_CLAUSE[own],
        )

    # 4. Exclusions.
    general = GENERAL_EXCLUSIONS.get(facts.circumstance)
    if general and section_a:
        return _refer("An exclusion applies, but a third party also has a loss.", general, "PW-X.7")
    if general:
        return _not_covered("A general exclusion applies.", general)
    if facts.circumstance == "keys_left_in_vehicle" and facts.loss_type == "theft":
        return _not_covered("The keys were left in the vehicle.", "PW-X.6")
    wear_clause = ()
    if facts.circumstance == "wear_or_breakdown" and own_covered:
        if not section_a:
            return _not_covered("The damage results from wear or a breakdown.", "PW-X.5")
        own_covered, wear_clause = False, ("PW-X.5",)  # the third party's loss is still covered

    # 5. Police report for theft.
    if facts.loss_type == "theft" and not facts.police_report_no:
        return _refer("The theft has no police report number.", "PW-N.2")

    # 6. Covered.
    sections, clauses, parts = [], [], []
    if section_a:
        sections.append("A")
        clauses += ["PW-A.1"] if injury_claim else ["PW-A.2", "PW-A.4"]
        parts.append("the third party's loss")
    if own_covered:
        sections.append(own)
        clauses.append(COVER_CLAUSE[facts.loss_type])
        parts.append("the insured vehicle's loss")
    reason = f"The policy covers {' and '.join(parts)}."
    if section_a and own is not None and not own_covered:
        reason += " Damage to the insured vehicle is not covered."
    return CoverageDecision(Coverage.COVERED, (*clauses, *wear_clause), reason, tuple(sections))


def _refer(reason: str, *clause_ids: str) -> CoverageDecision:
    return CoverageDecision(Coverage.REFER, clause_ids, reason)


def _not_covered(reason: str, *clause_ids: str) -> CoverageDecision:
    return CoverageDecision(Coverage.NOT_COVERED, clause_ids, reason)
