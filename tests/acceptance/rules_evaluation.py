"""Rules evaluation (AC-01, ER-H): core/ coverage results against Sadique's 30 labels.

    uv run python -m tests.acceptance.rules_evaluation --out docs/evidence/ac01/run-1.md

No LLM is involved. The pass mark counts the label only; excess and clause agreement are
reported next to it. An existing report is never overwritten, so the first score stays on
record when a rule or a label is corrected later.
"""

import argparse
import csv
import hashlib
import sys
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from core.coverage import Coverage, LossFacts, PolicyTerms, decide
from core.excess import ExcessTerms, excess_for
from core.rules_version import RULES_VERSION

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "tests" / "fixtures" / "coverage_cases.csv"
LABELS = ROOT / "tests" / "fixtures" / "coverage_labels.csv"
WORDING = ROOT / "corpus" / "motor_policy_wording.md"
PASS_MARK = 27


@dataclass(frozen=True)
class Outcome:
    case_id: str
    label: str
    rule: str
    label_clauses: tuple[str, ...]
    rule_clauses: tuple[str, ...]
    label_excess: Decimal | None
    rule_excess: Decimal | None
    reason: str

    @property
    def correct(self) -> bool:
        return self.label == self.rule


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def apply_rules(case: dict[str, str]):
    """Run the coverage and excess rules on one row of the case sheet."""
    policy = terms = None
    if case["policy_found"] == "yes":
        start, end = (date.fromisoformat(case[name]) for name in ("start_date", "end_date"))
        policy = PolicyTerms(start, end, case["cover_type"])
        terms = ExcessTerms(
            compulsory=Decimal(case["compulsory_excess"]),
            voluntary=Decimal(case["voluntary_excess"]),
            young_driver=Decimal(case["young_driver_excess"]),
            driver_age=int(case["driver_age"]),
        )
    facts = LossFacts(
        loss_date=date.fromisoformat(case["loss_date"]),
        reported_date=date.fromisoformat(case["reported_date"]),
        loss_type=case["loss_type"],
        circumstance=case["circumstance"],
        third_party=case["third_party"] == "yes",
        injuries=case["injuries"] == "yes",
        police_report_no=case["police_report_no"] or None,
    )
    decision = decide(facts, policy)
    return decision, excess_for(decision, terms)


def evaluate(cases: list[dict[str, str]], labels: list[dict[str, str]]) -> list[Outcome]:
    if [case["case_id"] for case in cases] != [row["case_id"] for row in labels]:
        raise ValueError("the label sheet and the case sheet list different cases")
    if not all(row["label"].strip() for row in labels):
        raise ValueError("the label sheet is not complete")
    outcomes = []
    for case, row in zip(cases, labels, strict=True):
        decision, excess = apply_rules(case)
        labelled_excess = row["excess_amount"].strip()
        outcomes.append(
            Outcome(
                case_id=case["case_id"],
                label=row["label"].strip(),
                rule=decision.result.value,
                label_clauses=tuple(row["clause_ids"].replace(";", " ").split()),
                rule_clauses=decision.clause_ids,
                label_excess=Decimal(labelled_excess) if labelled_excess else None,
                rule_excess=excess.amount if excess else None,
                reason=decision.reason,
            )
        )
    return outcomes


def report(outcomes: list[Outcome], checksums: dict[str, str]) -> str:
    total = len(outcomes)
    correct = sum(outcome.correct for outcome in outcomes)
    both_covered = [o for o in outcomes if o.label == o.rule == Coverage.COVERED]
    same_excess = sum(o.label_excess == o.rule_excess for o in both_covered)
    shared_clause = sum(bool({*o.label_clauses} & {*o.rule_clauses}) for o in outcomes)
    lines = [
        "# Rules evaluation (AC-01)",
        "",
        f"- **Result: {correct} of {total} correct ({correct / total:.1%}). "
        f"{'Pass' if correct >= PASS_MARK else 'Fail'}** (pass mark {PASS_MARK}).",
        f"- Excess agrees on {same_excess} of {len(both_covered)} claims that both call covered "
        "(not part of the pass mark).",
        f"- Label and rule share at least one clause on {shared_clause} of {total} cases "
        "(not part of the pass mark).",
        f"- Rules version {RULES_VERSION}. The LLM plays no part in this evaluation.",
        "",
        "## Confusion matrix",
        "",
        "Rows are the labels, columns are the rule results.",
        "",
        "| Label | " + " | ".join(Coverage) + " |",
        "|---|" + "---:|" * len(Coverage),
    ]
    for label in Coverage:
        counts = [sum(o.label == label and o.rule == rule for o in outcomes) for rule in Coverage]
        lines.append(f"| {label} | " + " | ".join(map(str, counts)) + " |")

    lines += ["", "## Cases that differ", ""]
    different = [o for o in outcomes if not o.correct]
    if different:
        lines += ["| Case | Label | Rule | Label clauses | Rule clauses | Rule's reason |"]
        lines += ["|---|---|---|---|---|---|"]
        lines += [
            f"| {o.case_id} | {o.label} | {o.rule} | {', '.join(o.label_clauses)} "
            f"| {', '.join(o.rule_clauses)} | {o.reason} |"
            for o in different
        ]
    else:
        lines.append("None.")
    lines += ["", "## Inputs (SHA-256)", ""]
    lines += [f"- `{name}`: `{digest}`" for name, digest in checksums.items()]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="new Markdown report")
    args = parser.parse_args(argv)
    if args.out.exists():
        parser.error(f"{args.out} exists; reports are never overwritten")
    outcomes = evaluate(read_rows(CASES), read_rows(LABELS))
    checksums = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (CASES, LABELS, WORDING)
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(report(outcomes, checksums), encoding="utf-8")
    correct = sum(outcome.correct for outcome in outcomes)
    print(f"{correct} of {len(outcomes)} correct; report written to {args.out}")
    return 0 if correct >= PASS_MARK else 1


if __name__ == "__main__":
    sys.exit(main())
