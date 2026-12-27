# Document search evaluation (AC-12)

**Result: fail.**

| Measure | Result | Pass mark | |
|---|---:|---:|---|
| Unanswerable questions refused | 4 of 4 | 4 | pass |
| Expected clause among the retrieved | 16 of 16 | 15 | pass |
| Answer correct, marked by a person | 12 of 16 | 14 | fail |
| Shown answers with only valid citations | 16 of 16 | 16 | pass |

An answerable question that was refused or ended in an error counts as not correct.

- **Time per question:** median 5.3 s, longest 13.0 s (no pass mark)
- **Machine:** MacBook Air M4, 16 GB, Ollama 0.40.25
- **Models:** `qwen3:4b-instruct-2507-q4_K_M` (`0edcdef34593`), `nomic-embed-text:latest` (`0a109f422b47`)
- **Started:** 2026-12-27T20:57:42+00:00, commit `54fc163`
- **Questions (SHA-256):** `8f883d9cdd0508e1aab3d3af20ee458a7c644c0c6196cda7daa080f11a515340`

| Question | Documents answer it | Outcome | Rank of an expected clause | Sources | Mark | Seconds |
|---|---|---|---:|---|---|---:|
| F01 | yes | answered | 1 | PW-D.4 | correct | 13.0 |
| F02 | yes | answered | 2 | PW-C.6 | correct | 4.8 |
| F03 | yes | answered | 1 | CM-2.2, PW-N.2 | wrong | 6.1 |
| F04 | yes | answered | 1 | PW-1.4 | correct | 6.4 |
| F05 | yes | answered | 3 | PW-C.1 | wrong | 5.7 |
| F06 | yes | answered | 1 | PW-X.6, PW-B.3 | correct | 5.1 |
| F07 | yes | answered | 1 | PW-D.2 | correct | 4.0 |
| F08 | yes | answered | 1 | PW-E.4 | wrong | 5.3 |
| F09 | yes | answered | 1 | PW-N.2 | correct | 5.6 |
| F10 | yes | answered | 1 | CM-4.1 | correct | 6.9 |
| F11 | yes | answered | 1 | CM-5.1 | correct | 6.6 |
| F12 | yes | answered | 1 | CM-7.1 | correct | 7.5 |
| F13 | yes | answered | 1 | CM-5.4 | correct | 4.8 |
| F14 | yes | answered | 1 | CM-8.2 | wrong | 5.3 |
| F15 | yes | answered | 1 | PW-N.6 | correct | 4.9 |
| F16 | yes | answered | 1 | CM-5.2 | correct | 5.3 |
| F17 | no | refused |  |  |  | 3.2 |
| F18 | no | refused |  |  |  | 3.1 |
| F19 | no | refused |  |  |  | 0.2 |
| F20 | no | refused |  |  |  | 4.3 |
