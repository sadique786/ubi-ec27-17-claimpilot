"""Coverage rules, one test per clause and boundary. The examples are written for these
tests from the policy wording; they are not the 30 labelled cases of AC-01."""

import re
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pytest

from core.coverage import Coverage, LossFacts, PolicyTerms, decide
from pipelines.corpus import CLAUSE_ID, parse_clauses

ROOT = Path(__file__).resolve().parents[3]
START, END = date(2026, 1, 1), date(2026, 12, 31)
COMP, TPFT, TPO = (PolicyTerms(START, END, cover) for cover in ("COMP", "TPFT", "TPO"))
COVERED, NOT_COVERED, REFER = Coverage


def loss(loss_type: str = "collision", **changes) -> LossFacts:
    day = changes.pop("loss_date", date(2026, 6, 1))
    injury = loss_type == "third_party_injury"
    facts = LossFacts(
        loss_date=day,
        reported_date=day + timedelta(days=1),
        loss_type=loss_type,
        circumstance="none_reported",
        third_party=injury,
        injuries=injury,
        police_report_no="PR-1" if loss_type == "theft" else None,
    )
    return replace(facts, **changes)


# --- which section responds (PW-1.2, PW-1.5) ---------------------------------------------


@pytest.mark.parametrize(
    ("loss_type", "covered_by"),
    [
        ("collision", {"COMP": "PW-C.1"}),
        ("vandalism", {"COMP": "PW-C.2"}),
        ("flood", {"COMP": "PW-C.3"}),
        ("windscreen", {"COMP": "PW-D.1"}),
        ("fire", {"COMP": "PW-B.1", "TPFT": "PW-B.1"}),
        ("theft", {"COMP": "PW-B.3", "TPFT": "PW-B.3"}),
        ("third_party_injury", {"COMP": "PW-A.1", "TPFT": "PW-A.1", "TPO": "PW-A.1"}),
    ],
)
def test_every_loss_type_under_every_cover_type(loss_type: str, covered_by: dict) -> None:
    for policy in (COMP, TPFT, TPO):
        decision = decide(loss(loss_type), policy)
        if policy.cover_type in covered_by:
            assert decision.result is COVERED
            assert covered_by[policy.cover_type] in decision.clause_ids
        else:
            assert decision.result is NOT_COVERED
            assert "PW-1.2" in decision.clause_ids
            assert decision.sections == ()


@pytest.mark.parametrize(
    ("policy", "sections"), [(COMP, ("A", "C")), (TPFT, ("A",)), (TPO, ("A",))]
)
def test_collision_with_a_third_party_is_always_covered(policy, sections) -> None:
    decision = decide(loss(third_party=True), policy)
    assert (decision.result, decision.sections) == (COVERED, sections)
    assert "PW-A.4" in decision.clause_ids


# --- period (PW-1.3, PW-1.4) -------------------------------------------------------------


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (START - timedelta(days=1), NOT_COVERED),
        (START, COVERED),
        (END, COVERED),
        (END + timedelta(days=1), NOT_COVERED),
    ],
)
def test_both_ends_of_the_period_are_included(day: date, expected: Coverage) -> None:
    assert decide(loss(loss_date=day), COMP).result is expected


def test_a_late_report_does_not_change_cover() -> None:
    facts = loss(loss_date=END, reported_date=END + timedelta(days=200))
    assert decide(facts, COMP).result is COVERED


# --- exclusions --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("circumstance", "clause"),
    [
        ("unlicensed_driver", "PW-X.1"),
        ("alcohol_or_drugs", "PW-X.2"),
        ("hire_or_reward", "PW-X.3"),
        ("racing", "PW-X.4"),
    ],
)
def test_general_exclusions(circumstance: str, clause: str) -> None:
    own_only = decide(loss(circumstance=circumstance), COMP)
    assert (own_only.result, own_only.clause_ids) == (NOT_COVERED, (clause,))
    for facts in (loss(third_party=True), loss("third_party_injury")):
        with_third_party = decide(replace(facts, circumstance=circumstance), COMP)
        assert (with_third_party.result, with_third_party.clause_ids) == (REFER, (clause, "PW-X.7"))


def test_wear_excludes_only_the_insured_vehicle() -> None:
    assert decide(loss("fire", circumstance="wear_or_breakdown"), COMP).result is NOT_COVERED
    decision = decide(loss(third_party=True, circumstance="wear_or_breakdown"), COMP)
    assert (decision.result, decision.sections) == (COVERED, ("A",))
    assert "PW-X.5" in decision.clause_ids


def test_keys_left_in_the_vehicle_excludes_only_theft() -> None:
    keys = {"circumstance": "keys_left_in_vehicle"}
    assert decide(loss("theft", **keys), COMP).clause_ids == ("PW-X.6",)
    assert decide(loss("flood", **keys), COMP).result is COVERED


# --- referrals and the order of checks (PW-N) --------------------------------------------


@pytest.mark.parametrize("number", [None, ""])
def test_theft_without_police_report_is_referred(number: str | None) -> None:
    decision = decide(loss("theft", police_report_no=number), TPFT)
    assert (decision.result, decision.clause_ids) == (REFER, ("PW-N.2",))


def test_unknown_policy_is_referred() -> None:
    assert decide(loss(), None).clause_ids == ("PW-N.4",)


@pytest.mark.parametrize(
    "facts",
    [
        loss(reported_date=date(2026, 5, 31)),
        loss("third_party_injury", third_party=False),
        loss("third_party_injury", injuries=False),
    ],
)
def test_contradictory_records_are_referred(facts: LossFacts) -> None:
    decision = decide(facts, COMP)
    assert (decision.result, decision.clause_ids) == (REFER, ("PW-N.5",))


def test_same_day_report_is_not_a_contradiction() -> None:
    assert decide(loss(reported_date=date(2026, 6, 1)), COMP).result is COVERED


def test_the_first_check_that_settles_the_claim_wins() -> None:
    before = START - timedelta(days=1)
    keys, no_report = "keys_left_in_vehicle", None
    steps = [
        (loss("theft", loss_date=before, reported_date=before - timedelta(days=1)), TPO, "PW-N.5"),
        (loss("theft", loss_date=before, circumstance=keys), TPO, "PW-1.3"),
        (loss("theft", circumstance=keys, police_report_no=no_report), TPO, "PW-1.2"),
        (loss("theft", circumstance=keys, police_report_no=no_report), COMP, "PW-X.6"),
        (loss("theft", police_report_no=no_report), COMP, "PW-N.2"),
    ]
    for facts, policy, clause in steps:
        assert decide(facts, policy).clause_ids[0] == clause


@pytest.mark.parametrize("change", [{"loss_type": "meteor"}, {"circumstance": "unknown"}])
def test_unknown_codes_are_errors_not_guesses(change: dict) -> None:
    with pytest.raises(ValueError, match="unknown"):
        decide(replace(loss(), **change), COMP)


def test_every_clause_used_in_core_exists_in_the_corpus() -> None:
    corpus = {
        clause.clause_id
        for path in (ROOT / "corpus").glob("*.md")
        for clause in parse_clauses(path.read_text(encoding="utf-8"))
    }
    used = {
        clause_id
        for path in (ROOT / "core").glob("*.py")
        for clause_id in CLAUSE_ID.findall(path.read_text(encoding="utf-8"))
    }
    assert used and used - corpus == set()


def test_the_circumstances_match_the_claims_manual() -> None:
    from core.coverage import CIRCUMSTANCES

    text = (ROOT / "corpus" / "claims_handling_manual.md").read_text(encoding="utf-8")
    [clause] = [c for c in parse_clauses(text) if c.clause_id == "CM-1.2"]
    assert set(re.findall(r"^\| ([a-z_]+) \|", clause.text, re.M)) == set(CIRCUMSTANCES)
