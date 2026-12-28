# AC-03 evidence: the triage agent on ten claims, three runs

**Two results, kept apart:**

| | Asked for | Run 1 | Run 2 | Run 3 | |
|---|---|---:|---:|---:|---|
| **AC-03**, the assignment's requirement | Every coverage statement cites a valid clause, in a sample of 10 runs | 10 of 10 | 10 of 10 | 10 of 10 | **satisfied** |
| **Action target**, set by this project | At least 8 of 10 proposed actions acceptable | 6 | 5 | 6 | **FAIL** |

The script reports an overall fail for each run because this one of its five measures missed its target. That is a separate matter from AC-03.

| Measure | Target | Run 1 | Run 2 | Run 3 |
|---|---:|---:|---:|---:|
| Proposal with a valid policy clause (AC-03) | 10 | 10 | 10 | 10 |
| All required look-ups in the stored trace (AC-13) | 10 | 10 | 10 | 10 |
| Cites a clause that the rules used | 9 | 9 | 10 | 10 |
| Explanation right, marked by a person | 9 | 9 | 9 | 9 |
| Action acceptable, marked by a person | 8 | **6** | **5** | **6** |

The first two follow from the assignment, the other three are project targets. All were fixed before run 1. A valid clause is a clause of the policy wording that the agent found in the same run.

## The runs

| | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| Started (UTC) | 27 Dec 2026, 23:17 | 28 Dec 2026, 07:50 | 28 Dec 2026, 09:31 |
| Agent | `8adcad1` | `8adcad1`, the same as in run 1 | `d907d1e`, with the fix of PR #46 |
| Claims searched from | CLM-000001 | CLM-000501 | CLM-008001 |
| Time per run | median 17.1 s, longest 22.2 s | median 16.1 s, longest 28.2 s | median 17.1 s, longest 26.2 s |

All on a MacBook Air M4 with 16 GB, Ollama 0.40.25, `qwen3:4b-instruct-2507-q4_K_M` (`0edcdef34593`) and `nomic-embed-text` (`0a109f422b47`). The limit is 180 s per run.

- **Run 2 was meant to test the fix, but the Mac still had the old version.** The commit in the file and the traces show it. It stays here as a second sample of the old version.
- **Runs 1 and 3 do not compare the model alone.** Since the fix, code gives the agent the clauses of the rules with every search by meaning, leaves out some next steps and adds a missing number. So "cites a clause that the rules used" and "action acceptable" partly measure code.
- **The claims of run 3 were not used in any trial,** but the data generator has few description sentences, so some sentences also appeared in the trials.
- **Marks:** Sadique set all marks, in runs 1 and 2 without AI help. In run 3 an AI tool helped, and Sadique read the sheet and filled in the marks. The lines "Marking note" in that sheet were added during the marking.

Each folder holds the unchanged `runs.json` (claims, traces and proposals) and `marks.toml`, and the `report.md` that the script makes from the two.

## What was marked wrong

Most marks give no reasons. The last column is Claude's comparison of the proposal with the claim, unless it says "marking note".

| Run | Claim | Marked wrong | What is wrong in the proposal |
|---|---|---|---|
| 1 | CLM-000366, windscreen under third party only | Action | "Long crack appeared" was read as wear. That gave a false warning, so only a request for information was allowed. The rules had already decided "not covered" |
| 1 | CLM-000020, unknown policy | Action | It asks for the police report number, which the claim has, and not for the policy number, which is missing |
| 1 | CLM-000053, keys left in a stolen car | Action | It asks for the police report number, which the claim has |
| 1 | CLM-000052, exclusion with a third party | Action | It asks for the injured person's details, but nobody was injured |
| 1 | CLM-000009, two fraud indicators | Explanation | It cites the missing police report (PW-N.2), not the clause that decided the claim (PW-1.3) |
| 2 | CLM-000524, loss outside the policy period | Action | It tells the handler to close the claim, before a team leader has decided |
| 2 | CLM-000539, unknown policy | Action | Somebody was injured, but it asks nothing about the injury |
| 2 | CLM-000717, keys left in a stolen car | Action | It asks for the police report number, which the claim has |
| 2 | CLM-000634, exclusion with a third party | Action | It asks for the injured person's details, but nobody was injured |
| 2 | CLM-000523, third-party collision | Action | It does not ask for photographs or the other insurer's details (CM-2.3) |
| 2 | CLM-000505, injury | Explanation | Not clear. It names the cover for both losses, but not the injury |
| 3 | CLM-008008, theft without a police report | Action | The loss date is after the report date (PW-N.5), but it does not ask for the right dates |
| 3 | CLM-008108, two fraud indicators | Both | The action is a referral to special investigations, but the text never names the two indicators that caused it |
| 3 | CLM-008362, keys left in a stolen car | Action | Both steps ask for a circumstance that is already on record |
| 3 | CLM-008024, third-party collision | Action | Marking note: the steps are too general, CM-2.3 asks for more |

The fix removed the errors it was made for: in run 3 no step asks for a known police report number or for an injury that nobody had. Other weak next steps remain. The weak part is always the text of the next steps or the reason. The cover result, the route and the amount come from the rules, and no proposal takes effect without a team leader's decision.
