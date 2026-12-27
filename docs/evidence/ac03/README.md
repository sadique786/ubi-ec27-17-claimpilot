# AC-03 evidence: the triage agent on ten claims

**Two results of the first run, kept apart:**

| | Asked for | Run 1 | |
|---|---|---|---|
| **AC-03**, the assignment's requirement | Every coverage statement cites a valid clause, in a sample of 10 runs | 10 of 10 | **satisfied** |
| **Action target**, set by this project | At least 8 of 10 proposed actions acceptable | 6 of 10 | **FAIL** |

The script reports an overall fail because one of its five measures missed its target. That is a separate matter from AC-03.

| Measure | Result | Target | |
|---|---:|---:|---|
| Proposal with a valid policy clause (AC-03) | 10 of 10 | 10 | pass |
| All required look-ups in the stored trace (AC-13) | 10 of 10 | 10 | pass |
| Cites a clause that the rules used | 9 of 10 | 9 | pass |
| Explanation right, marked by Sadique | 9 of 10 | 9 | pass |
| Action acceptable, marked by Sadique | **6 of 10** | 8 | **fail** |

The first two follow from the assignment, the other three are project targets. All were fixed before the run. A valid clause is a clause of the policy wording that the agent found in the same run.

## The run

| | |
|---|---|
| Started | 27 December 2026, 23:17:45 UTC |
| Code | commit `8adcad1` |
| Machine | MacBook Air M4, 16 GB, Ollama 0.40.25 |
| Models | `qwen3:4b-instruct-2507-q4_K_M` (`0edcdef34593`), `nomic-embed-text` (`0a109f422b47`) |
| Time per run | median 17.1 s, longest 22.2 s (limit 180 s) |
| Claims | The first claim from CLM-000001 on for each of ten situations. The prompt was tuned only on claims above CLM-005000 |

[run-1/](run-1/) holds the unchanged files: `runs.json` (claims, traces and proposals), `marks.toml` (Sadique's marks) and `report.md`. Made again from the first two, the report is identical.

## What was marked wrong

The marks give no reasons. The last column is Claude's comparison of the proposal with the claim.

| Claim | Marked wrong | What is wrong in the proposal |
|---|---|---|
| CLM-000366, windscreen under third party only | Action | The first look at the description read "Long crack appeared" as wear or breakdown. That gave a false warning, so only a request for information was allowed. The rules had already decided "not covered" |
| CLM-000020, unknown policy | Action | It asks for the police report number, which the claim has, and not for the policy number, which is missing |
| CLM-000053, keys left in a stolen car | Action | It asks for the police report number, which the claim has |
| CLM-000052, exclusion with a third party | Action | It asks for the injured person's details, but nobody was injured |
| CLM-000009, two fraud indicators | Explanation | It cites the missing police report (PW-N.2), not the clause that decided the claim (PW-1.3). The check added a warning about this |

In three of the four actions, the next steps ask for something that does not fit the recorded facts. No proposal takes effect without a team leader's decision.
