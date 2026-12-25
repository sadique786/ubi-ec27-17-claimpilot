# Coverage labelling guide (AC-01, D8)

Sadique Ul Hussain labels 30 made-up claims by reading the policy wording. The labels are the independent answer key for the coverage rules in `core/`: at least 27 of 30 must agree.

## Why the order matters

If the person writing the labels has already seen the rules, the test only shows that the rules agree with themselves. So:

1. The wording is merged first and does not change until the labels are committed.
2. The labels are written from the wording only, with no help from an AI tool. (Plan. What was done is in the [AC-01 evidence](../evidence/ac01/README.md).)
3. The labels are committed before the coverage rules are reviewed or scored. The Git history shows this order.
4. The first score is recorded before any correction. A later correction is reported next to it, with the reason.

## What to use

| File | Use |
|---|---|
| `corpus/motor_policy_wording.md` | The only source for your answers |
| `tests/fixtures/coverage_cases.csv` | The 30 cases. Read only |
| `tests/fixtures/coverage_labels.csv` | Your answers |

## How to fill in a row

| Column | What to write |
|---|---|
| `case_id` | Already filled in. Keep the order |
| `label` | `COVERED`, `NOT_COVERED` or `REFER` |
| `clause_ids` | The clauses that settle the case, separated by a semicolon and a space |
| `excess_amount` | For a covered claim, the excess in pounds as a plain number, `0` if there is none. Leave it empty for the other two labels |
| `reason` | One short sentence in your own words |

- **COVERED:** the wording clearly covers the loss.
- **NOT_COVERED:** the wording clearly does not cover it.
- **REFER:** the wording says a person must decide, or a needed fact is missing.

An empty `police_report_no` means none was given. `policy_found = no` means the policy number did not match, so the policy columns are empty.

If you cannot decide a case because the wording is unclear, note the case number and choose the label you find most likely. An unclear clause is a finding to record, not a mistake.

## Before you commit

Edit the file in VS Code, or save it from a spreadsheet as "CSV UTF-8". Then check the form of your answers:

```bash
uv run pytest tests/acceptance/test_coverage_label_files.py
```

The check finds typing mistakes only, such as a clause ID that does not exist. It never says whether an answer is right. The sheet must be either untouched or complete, so a half-filled sheet fails.

## Scoring (after the labels are committed)

```bash
uv run python -m tests.acceptance.rules_evaluation --out docs/evidence/ac01/run-1.md
```

The report shows the score, the confusion matrix, each case that differs and the checksums of the inputs. It never overwrites an earlier report, so the first score stays on record.
