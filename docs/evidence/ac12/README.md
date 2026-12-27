# AC-12 evidence: document search against 20 questions

**Two results of the first run, kept apart:**

| | Asked for | Run 1 | |
|---|---|---|---|
| **AC-12**, the assignment's requirement | At least 15 questions, at least 3 unanswerable, all of those declined | 20 questions, 4 unanswerable, 4 of 4 declined | **satisfied** |
| **Answer target**, set by this project | At least 14 of 16 answers correct and complete | 12 of 16 | **FAIL** |

The evaluation script reports an overall fail because one of its four configured measures did not meet its threshold. This overall result is distinct from assignment compliance.

| Measure | Result | Target | |
|---|---:|---:|---|
| Unanswerable questions refused | 4 of 4 | 4 | pass |
| Expected clause among the eight retrieved | 16 of 16 | 15 | pass |
| Answer correct, marked by Sadique | **12 of 16** | 14 | **fail** |
| Shown answers with only valid citations | 16 of 16 | 16 | pass |

The refusal threshold comes from the assignment; the retrieval, answer-completeness and citation thresholds are additional project quality targets. All were fixed before any answer existed. FR-M05 stays partial, because four answers left out required facts.

## The run

| | |
|---|---|
| Started | 27 December 2026, 20:57:42 UTC |
| Code | commit `54fc163`, in Docker |
| Machine | MacBook Air M4, 16 GB |
| Ollama | 0.40.25 |
| Chat model | `qwen3:4b-instruct-2507-q4_K_M` (`0edcdef34593`) |
| Embedding model | `nomic-embed-text` (`0a109f422b47`) |
| Time per question | median 5.3 s, longest 13.0 s (the first question) |
| Questions | [final_questions.toml](../../../ai/eval/final_questions.toml), written by Sadique, SHA-256 `8f883d9c…515340` |

[run-1/](run-1/) holds the unchanged files: `answers.json` (every reply), `marks.toml` (Sadique's marks) and `report.md`. Run 1 stays on record and is not repeated.

## The four answers marked wrong

Each one had the expected clause and cited it. None states something that the documents contradict. Each leaves out a fact that the question sheet requires. The marks give no reasons; the last column is Claude's comparison of the answer with the key facts.

| Question | Cited | What the answer left out |
|---|---|---|
| F03 | CM-2.2, PW-N.2 | It names only the police report number. The keys, the registration document, the proof of purchase or value, and where and when the vehicle was last seen are missing |
| F05 | PW-C.1 | That fault does not matter. It says that the bollard collision is covered, but not that the clause includes collisions with an object |
| F08 | PW-E.4 | That the voluntary excess is not added either. It names the £75 and the other two |
| F14 | CM-8.2 | That audit records cannot be changed or deleted |

## Was it the frozen version?

The prompt, the models and the limits were frozen on 26 December, at `42f0c82`. Checked afterwards:

| Check | Result |
|---|---|
| Changes from `42f0c82` to `54fc163` | Only `final_questions.toml` |
| Working copy on the Mac | At `54fc163`, no changed files. The images were built from it before the run |
| Models | The IDs in the report equal the ones used for tuning |
| Questions | The checksum and all 20 entries equal the committed file |
| Clauses | Eight searched for each question. Every cited text equals the text in `corpus/` |
| Report | Made again from `answers.json` and `marks.toml`: identical |
| Changes after `54fc163` | PR #38 (M6.1), merged at 21:15 UTC, after the last answer (20:59 UTC). It changes nothing in search, prompt, checks, models, documents or questions |

The check relies on the Mac's terminal output for the image build; the images themselves were not inspected. `docker compose ps -a` after the run shows a healthy backend, started just before the run and not restarted since, and the clause loading job (`corpus`) as `Exited (0)`.

## What the result does not show

- One person marked the answers, without a second marker. The rule asks for every key fact. F09 and F13 are marked correct although they are shorter than their key facts: F09 does not say that a person will ask for the number, F13 does not say that others can propose a referral. A stricter marker could count fewer than 12.
- With 16 questions, one answer is about six percentage points.
- The questions are now known. A later run is a repeat on known questions, not a second independent test ([ADR-013](../../adr/ADR-013-separate-evaluations.md)).
