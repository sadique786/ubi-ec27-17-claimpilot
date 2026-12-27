# Agent evaluation (AC-03, AC-13)

**Result: fail.**

| Measure | Result | Pass mark | |
|---|---:|---:|---|
| Proposal with a valid policy clause (AC-03) | 10 of 10 | 10 | pass |
| All required look-ups in the trace (AC-13) | 10 of 10 | 10 | pass |
| Cites a clause that the rules used | 9 of 10 | 9 | pass |
| Explanation right, marked by a person | 9 of 10 | 9 | pass |
| Action acceptable, marked by a person | 6 of 10 | 8 | fail |

A run without a proposal counts as a miss.

- **Time per run:** median 17.1 s, longest 22.2 s (no pass mark)
- **Machine:** MacBook Air M4, 16 GB, Ollama 0.40.25
- **Models:** `qwen3:4b-instruct-2507-q4_K_M` (`0edcdef34593`), `nomic-embed-text:latest` (`0a109f422b47`)
- **Started:** 2026-12-27T23:17:45+00:00, commit `8adcad1`

| Claim | Situation | Run | Proposal | Clauses | Rule clause | Warnings | Explanation | Action | Seconds |
|---|---|---|---|---|---|---:|---|---|---:|
| CLM-000034 | simple covered collision | COMPLETED | SETTLEMENT_OFFER | PW-C.1, CM-2.3, CM-2.1 | yes | 0 | right | acceptable | 20.3 |
| CLM-000366 | windscreen under third party only | COMPLETED | REQUEST_INFO | PW-1.2, PW-D.4 | yes | 1 | right | wrong | 14.1 |
| CLM-000001 | loss outside the policy period | COMPLETED | CONFIRM_ROUTE | PW-1.3, CM-1.1 | yes | 0 | right | acceptable | 16.1 |
| CLM-000082 | theft without a police report | COMPLETED | REQUEST_INFO | PW-N.2, CM-2.2 | yes | 0 | right | acceptable | 18.2 |
| CLM-000020 | unknown policy | COMPLETED | REQUEST_INFO | PW-N.2, PW-N.4, CM-2.2 | yes | 0 | right | wrong | 16.1 |
| CLM-000009 | two fraud indicators | COMPLETED | REFER_SIU | PW-N.2, CM-2.2, PW-B.3 | no | 1 | wrong | acceptable | 18.2 |
| CLM-000053 | keys left in a stolen car | COMPLETED | CONFIRM_ROUTE | PW-X.6, CM-1.2, CM-2.2 | yes | 0 | right | wrong | 16.1 |
| CLM-000052 | exclusion with a third party | COMPLETED | REQUEST_INFO | PW-X.4, PW-X.7 | yes | 0 | right | wrong | 16.1 |
| CLM-000081 | third-party collision under third party only | COMPLETED | CONFIRM_ROUTE | PW-A.4, PW-E.5, CM-2.7 | yes | 0 | right | acceptable | 22.2 |
| CLM-000018 | injury | COMPLETED | CONFIRM_ROUTE | PW-A.1, PW-A.4, CM-2.7 | yes | 0 | right | acceptable | 18.2 |
