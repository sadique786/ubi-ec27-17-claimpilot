# Rules evaluation (AC-01)

- **Result: 30 of 30 correct (100.0%). Pass** (pass mark 27).
- Excess agrees on 13 of 13 claims that both call covered (not part of the pass mark).
- Label and rule share at least one clause on 30 of 30 cases (not part of the pass mark).
- Rules version 1.0.0. The LLM plays no part in this evaluation.

## Confusion matrix

Rows are the labels, columns are the rule results.

| Label | COVERED | NOT_COVERED | REFER |
|---|---:|---:|---:|
| COVERED | 13 | 0 | 0 |
| NOT_COVERED | 0 | 11 | 0 |
| REFER | 0 | 0 | 6 |

## Cases that differ

None.

## Inputs (SHA-256)

- `coverage_cases.csv`: `e2ea18737163c00a0907cb14d673e52faae383ccb2bf83b93d6bd9079b8dc3b0`
- `coverage_labels.csv`: `611bfaab8162c0aa56dac1a93ab761c8b626afeeaaa36dbefc7d6530d788bc7d`
- `motor_policy_wording.md`: `060cd1419877fb5ef794e189faaa702df31421adb78ca1c17c68bef7cc299e7e`
