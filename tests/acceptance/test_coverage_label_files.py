"""Check the form of the AC-01 label files, never whether an answer is right (D8).

coverage_labels.csv is written by Sadique from the policy wording alone. These checks
catch typing mistakes. A message names the case and the column only, so running the
tests gives no hint about the coverage rules and does not print the answers.
"""

import csv
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pytest

from pipelines.corpus import COVER_TYPES, parse_clauses
from pipelines.silver import LOSS_TYPES

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures"
LABELS = {"COVERED", "NOT_COVERED", "REFER"}
CIRCUMSTANCES = {
    "none_reported",
    "unlicensed_driver",
    "alcohol_or_drugs",
    "hire_or_reward",
    "racing",
    "wear_or_breakdown",
    "keys_left_in_vehicle",
}
ANSWER_COLUMNS = ("label", "clause_ids", "reason")


def _rows(name: str) -> list[dict[str, str]]:
    # utf-8-sig: Excel may add a byte-order mark when it saves a CSV.
    with (FIXTURES / name).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _is_amount(value: str) -> bool:
    try:
        amount = Decimal(value)
    except InvalidOperation:
        return False
    return amount.is_finite() and amount >= 0


def label_problems(rows: list[dict[str, str]], clause_ids: set[str]) -> list[str]:
    """Problems with the form of the label rows; an untouched sheet has none."""
    if not any(
        row[column].strip() for row in rows for column in (*ANSWER_COLUMNS, "excess_amount")
    ):
        return []
    problems = []
    for row in rows:
        case = row["case_id"]
        label = row["label"].strip()
        problems += [f"{case}: {c} is empty" for c in ANSWER_COLUMNS if not row[c].strip()]
        if label and label not in LABELS:
            problems.append(f"{case}: label is not one of the three allowed values")
        cited = row["clause_ids"].replace(";", " ").split()
        if any(clause_id not in clause_ids for clause_id in cited):
            problems.append(f"{case}: clause_ids has an ID that is not in the policy wording")
        excess = row["excess_amount"].strip()
        if label == "COVERED" and not _is_amount(excess):
            problems.append(f"{case}: excess_amount must be a number for a covered claim")
        if label in LABELS - {"COVERED"} and excess:
            problems.append(f"{case}: excess_amount must be empty unless the claim is covered")
    return problems


@pytest.fixture(scope="module")
def wording_ids() -> set[str]:
    text = (ROOT / "corpus" / "motor_policy_wording.md").read_text(encoding="utf-8")
    return {clause.clause_id for clause in parse_clauses(text)}


def test_case_sheet_has_30_well_formed_cases() -> None:
    cases = _rows("coverage_cases.csv")
    assert [case["case_id"] for case in cases] == [f"LBL-{n:02d}" for n in range(1, 31)]
    for case in cases:
        date.fromisoformat(case["loss_date"])
        date.fromisoformat(case["reported_date"])
        assert case["loss_type"] in LOSS_TYPES
        assert case["circumstance"] in CIRCUMSTANCES
        assert {case["third_party"], case["injuries"]} <= {"yes", "no"}
        assert _is_amount(case["estimated_amount"])
        if case["policy_found"] == "yes":
            assert date.fromisoformat(case["start_date"]) < date.fromisoformat(case["end_date"])
            assert case["cover_type"] in COVER_TYPES
            assert int(case["driver_age"]) >= 17
        else:
            assert case["policy_found"] == "no"
            assert case["cover_type"] == ""


def test_label_sheet_matches_the_cases_and_is_blank_or_complete(wording_ids: set[str]) -> None:
    labels = _rows("coverage_labels.csv")
    assert [row["case_id"] for row in labels] == [
        case["case_id"] for case in _rows("coverage_cases.csv")
    ]
    problems = label_problems(labels, wording_ids)
    assert not problems, "\n".join(problems)


# The checker itself, on made-up rows that are not part of the sheet.
GOOD = {
    "case_id": "X",
    "label": "COVERED",
    "clause_ids": "PW-1.3; PW-1.2",
    "excess_amount": "0",
    "reason": "r",
}


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({}, None),
        ({"label": "covered"}, "allowed values"),
        ({"clause_ids": "PW-Q.9"}, "not in the policy wording"),
        ({"reason": " "}, "reason is empty"),
        ({"excess_amount": ""}, "must be a number"),
        ({"excess_amount": "NaN"}, "must be a number"),
        ({"label": "REFER"}, "must be empty"),
    ],
)
def test_the_checker_reports_form_mistakes(
    change: dict[str, str], expected: str | None, wording_ids: set[str]
) -> None:
    problems = label_problems([{**GOOD, **change}], wording_ids)
    assert (expected is None and not problems) or (len(problems) == 1 and expected in problems[0])
