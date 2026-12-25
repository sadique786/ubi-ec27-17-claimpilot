"""AC-01 gate, and tests of the evaluation itself on made-up rows."""

import pytest

from tests.acceptance import rules_evaluation as ev

CASE = {
    "case_id": "X-1",
    "policy_found": "yes",
    "start_date": "2026-01-01",
    "end_date": "2026-12-31",
    "cover_type": "COMP",
    "compulsory_excess": "250.00",
    "voluntary_excess": "0.00",
    "young_driver_excess": "300.00",
    "driver_age": "40",
    "loss_date": "2026-06-01",
    "reported_date": "2026-06-02",
    "loss_type": "collision",
    "circumstance": "none_reported",
    "third_party": "no",
    "injuries": "no",
    "police_report_no": "",
    "estimated_amount": "900.00",
}
LABEL = {
    "case_id": "X-1",
    "label": "COVERED",
    "clause_ids": "PW-1.3; PW-C.1",
    "excess_amount": "250",
    "reason": "r",
}
NO_POLICY = dict.fromkeys(CASE, "") | {
    "case_id": "X-2",
    "policy_found": "no",
    "loss_date": "2026-06-01",
    "reported_date": "2026-06-01",
    "loss_type": "fire",
    "circumstance": "none_reported",
    "third_party": "no",
    "injuries": "no",
}


def test_ac01_at_least_27_of_30_labels_agree() -> None:
    labels = ev.read_rows(ev.LABELS)
    if not any(row["label"].strip() for row in labels):
        pytest.skip("the 30 labels are not written yet (M2.2)")
    outcomes = ev.evaluate(ev.read_rows(ev.CASES), labels)
    assert len(outcomes) == 30
    assert sum(outcome.correct for outcome in outcomes) >= ev.PASS_MARK


def test_agreement_and_difference_are_counted() -> None:
    wrong = LABEL | {"case_id": "X-2", "label": "NOT_COVERED", "excess_amount": ""}
    outcomes = ev.evaluate([CASE, NO_POLICY], [LABEL, wrong])
    assert [outcome.correct for outcome in outcomes] == [True, False]
    assert outcomes[0].label_excess == outcomes[0].rule_excess == 250
    text = ev.report(outcomes, {"cases.csv": "abc"})
    assert "1 of 2 correct (50.0%). Fail" in text
    assert "Excess agrees on 1 of 1" in text
    assert "| NOT_COVERED | 0 | 0 | 1 |" in text
    assert "| X-2 | NOT_COVERED | REFER |" in text


def test_an_incomplete_or_mismatched_sheet_is_refused() -> None:
    with pytest.raises(ValueError, match="not complete"):
        ev.evaluate([CASE], [LABEL | {"label": ""}])
    with pytest.raises(ValueError, match="different cases"):
        ev.evaluate([CASE], [LABEL | {"case_id": "X-9"}])


def test_a_report_is_never_overwritten(tmp_path) -> None:
    existing = tmp_path / "run-1.md"
    existing.write_text("first score")
    with pytest.raises(SystemExit):
        ev.main(["--out", str(existing)])
    assert existing.read_text() == "first score"
