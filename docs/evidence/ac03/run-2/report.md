# Agent evaluation (AC-03, AC-13)

**Result: fail.**

| Measure | Result | Pass mark | |
|---|---:|---:|---|
| Proposal with a valid policy clause (AC-03) | 10 of 10 | 10 | pass |
| All required look-ups in the trace (AC-13) | 10 of 10 | 10 | pass |
| Cites a clause that the rules used | 10 of 10 | 9 | pass |
| Explanation right, marked by a person | 9 of 10 | 9 | pass |
| Action acceptable, marked by a person | 5 of 10 | 8 | fail |

A run without a proposal counts as a miss.

- **Time per run:** median 16.1 s, longest 28.2 s (no pass mark)
- **Machine:** MacBook Air M4, 16 GB, Ollama 0.40.25
- **Models:** `qwen3:4b-instruct-2507-q4_K_M` (`0edcdef34593`), `nomic-embed-text:latest` (`0a109f422b47`)
- **Started:** 2026-12-28T07:50:35+00:00, commit `8adcad1`

| Claim | Situation | Run | Proposal | Clauses | Rule clause | Warnings | Explanation | Action | Seconds |
|---|---|---|---|---|---|---:|---|---|---:|
| CLM-000502 | simple covered collision | COMPLETED | CONFIRM_ROUTE | PW-C.1, CM-2.1, CM-2.5 | yes | 0 | right | acceptable | 20.2 |
| CLM-000501 | windscreen under third party only | COMPLETED | CONFIRM_ROUTE | PW-D.4 | yes | 0 | right | acceptable | 14.1 |
| CLM-000524 | loss outside the policy period | COMPLETED | CONFIRM_ROUTE | PW-1.3 | yes | 0 | right | wrong | 14.1 |
| CLM-000587 | theft without a police report | COMPLETED | REQUEST_INFO | PW-N.2, CM-2.2 | yes | 0 | right | acceptable | 16.1 |
| CLM-000539 | unknown policy | COMPLETED | REQUEST_INFO | PW-N.4, CM-1.1, CM-2.3, CM-1.2 | yes | 0 | right | wrong | 16.1 |
| CLM-000612 | two fraud indicators | COMPLETED | REFER_SIU | PW-B.1 | yes | 0 | right | acceptable | 16.2 |
| CLM-000717 | keys left in a stolen car | COMPLETED | CONFIRM_ROUTE | PW-X.6, CM-1.2, CM-2.2 | yes | 0 | right | wrong | 16.1 |
| CLM-000634 | exclusion with a third party | COMPLETED | REQUEST_INFO | PW-X.4, PW-X.7 | yes | 0 | right | wrong | 16.1 |
| CLM-000523 | third-party collision under third party only | COMPLETED | CONFIRM_ROUTE | PW-A.4, PW-E.5, CM-2.7 | yes | 0 | right | wrong | 22.2 |
| CLM-000505 | injury | COMPLETED | CONFIRM_ROUTE | PW-A.4, PW-A.2, PW-C.1 | yes | 0 | wrong | acceptable | 28.2 |
