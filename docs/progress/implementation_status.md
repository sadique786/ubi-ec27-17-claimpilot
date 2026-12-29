# Implementation status

Milestone and module progress. Requirement-level status lives in the [traceability matrix](../requirements/traceability_matrix.md).

Status values: **Planned → In progress → Implemented → Tested → Verified** (verified = checked against its acceptance criteria with evidence). Nothing is marked Tested unless the tests were actually run, and the run is recorded here.

## Milestone overview

| Milestone | Dates | Status |
|---|---|---|
| M0 Blueprint freeze | 5 Dec | Verified: blueprint rev 2.1 approved in writing by Sadique Ul Hussain, 5 Dec 2026 |
| M1 Foundation + thin slice | 6 to 25 Dec (planned 6 to 9 Dec) | Verified: exit criteria met, see the M1 review below |
| M2 Wording, rules, pipeline | 25 to 26 Dec (planned 10 to 13 Dec) | Verified: exit criteria met, see the M2 review below |
| M3 Backend + database | 25 to 26 Dec (planned 14 to 16 Dec) | Verified: exit criteria met, see the M3 review below |
| M4 Frontend | 26 Dec (planned 17 to 19 Dec) | Verified: exit criteria met, see the M4 review below |
| M5 RAG + evaluation | 26 to 28 Dec (planned 20 to 22 Dec) | Built. AC-12 tested, 4 of 4 unanswerable questions declined. **Our own target for complete answers failed** (12 of 16, 14 needed), see the M5 review below |
| M6 Agent + approval | 26 to 28 Dec (planned 23 to 26 Dec) | Built, exit criteria met. AC-03, AC-04 and AC-13 tested. **Our own target for acceptable actions failed** (6 of 10, 8 needed), see the M6 review below |
| M7 Acceptance evidence | from 28 Dec (planned 27 to 28 Dec) | In progress: the full run from a clean clone passed on both machines at `f882f6d`, the version with the redesigned screens ([result](../evidence/ac07/README.md)), so AC-07 is tested at that commit. AC-05 is tested at `5b5d272`; only frontend files and documents have changed since then |
| M8 Docs + deck | from 28 Dec (planned 29 to 30 Dec) | In progress: README complete, runbook and presentation are drafts under review |

## M1 modules

M1 exit criteria: CI green on a PR; `docker compose up` shows the slice (login → sample claims through Bronze → Silver → claims → `GET /claims` → queue page); benchmark B1 report in `docs/evidence/`.

| # | Module | Status | Evidence |
|---|---|---|---|
| M1.1 | Repository skeleton: folders, uv project, ruff/pytest/import-linter config, env examples, docs skeleton, ADR-001..004, traceability matrix | Tested | Local run 2026-12-05: ruff clean, 3/3 import contracts kept (and shown to break on deliberate violations), 22/22 pytest passed. Commit 3ad302e |
| M1.2 | Database: init script (3 roles, pgvector), Alembic baseline 0001 (6 slice tables, grants, audit triggers), ADR-009, privilege tests | Tested (local) | 2026-12-05, Claude's workspace, PostgreSQL 16.15 + pgvector 0.6.0: 72/72 passed (22 unit + 50 db). Merged in PR #1. The migrate *container* is defined with compose in M1.6 |
| M1.3 | Pipeline increment: hand-written sample, Bronze → Silver → publish (policies, vehicles, claims), CLI, run log | Tested (local) | 2026-12-05, Claude's workspace: 110/110 passed (49 unit + 61 db), incl. the 8 M1.3 acceptance criteria. Merged in PR #2. See docs/data-engineering/pipeline.md |
| M1.4 | Backend slice: settings, runtime-role guard, error schema + request ID, JWT login, `/auth/me`, `GET /claims`, `/health`, seed users | Tested (local) | 2026-12-05, Claude's workspace: 153/153 passed (all suites), incl. the 8 M1.4 acceptance criteria; server also started with uvicorn and called with curl. See docs/api/api_contracts.md |
| M1.5 | Frontend slice: login and queue page (React 19, React Router 8, TypeScript 6.0) | Tested (local) | 2026-12-05, Claude's workspace: 22/22 Vitest tests, ESLint clean, `tsc` clean, production build OK. Also checked in Chromium (Playwright) against the real backend on a fresh database with the sample pipeline run and seeded users: redirect, generic login error, 25 + 1 rows over 2 pages, filters, token absent from storage, reload signs out. See docs/architecture/frontend.md |
| M1.6 | Dockerfiles (backend, pipelines, frontend + nginx), `infra/compose.yaml` (db, migrate, pipeline, backend, frontend), `infra/make-env.sh` | Verified | 2026-12-05, Claude's workspace (Docker CLI, **no daemon**): `docker compose config` resolves; 8 config tests pass (each role DSN only in its own service, db secrets only in db, start order, ports on 127.0.0.1, env files excluded from images); make-env.sh tested (matching passwords, mode 600, refuses to overwrite). The containers' commands were run outside Docker from copies of exactly what each Dockerfile copies: migrate and pipeline twice (second run idempotent: 0 claims inserted, no new users), backend healthcheck OK, login + `GET /claims` OK, backend as owner refused. **Not run:** image builds and `up --build`; these run on Sadique's Mac and in CI (M1.7). See docs/runbook/docker_compose.md **Run in Docker 2026-12-05:** Sadique's MacBook Air M4 (16 GB): all containers started, migrations done, pipeline published 26 claims with 0 duplicate inserts, handler1 login, `/auth/me` and `GET /claims` 200, queue page correct. CI docker job (PR #6, run 47560516026): images built, smoke test passed. Fix after CI: only the migrate service builds the backend image (two parallel builds of one tag hit a BuildKit lock on the gate-check run). |
| M1.7 | CI (`.github/workflows/ci.yml`): Python (lint, import contracts, all tests incl. DB against pgvector, backend coverage gate 60%), frontend, gitleaks full history, Docker build + compose smoke test (`infra/smoke-test.sh`) | Verified | 2026-12-05, Claude's workspace: full suite 161/161 with `CLAIMPILOT_REQUIRE_DB_TESTS=1` (and shown to error, not skip, without a database); backend coverage 94% (gate passes at 60, fails at 99); gitleaks 8.30.1 over full history: no leaks; workflow YAML parses. The workflow itself and the smoke test run only on GitHub. **GitHub Actions 2026-12-05:** PR #6 run 47560516026 all four jobs green (Python 161 passed, 0 skipped, backend coverage 94%; frontend; gitleaks; Docker smoke test passed). Gate check (throwaway branch `ci-gate-check`, run 47560553487): each job failed on its deliberate mistake (ESLint unused variable; failing pytest; fake GitHub-token string found by gitleaks; Dockerfile running a missing npm script). |
| M1.8 | Ollama setup doc (`docs/runbook/ollama_setup_macos.md`), benchmark B1 harness (`ai/benchmarks/`, stdlib only), `infra/bench/run-b1.sh`, `infra/bench/system-monitor.sh`, manual `.github/workflows/eight_gb.yml`, ADR-005 (chat model Accepted, embeddings Provisional) | Verified | 2026-12-05, Claude's workspace: 22 B1 tests pass, including the full harness against a scripted fake Ollama server (tool loop, scoring, timings, report); scoring shown to fail when a rule is removed; system monitor run locally. **Not run:** B1 with a real model (ollama.com and the model registry are blocked in this workspace). **Mac run 2026-12-25** (MacBook Air M4, 16 GB, Ollama 0.40.25, run by Sadique): completed for three models, none met the 90/95 rule; causes and raw results in docs/evidence/b1/. The 4B candidate was a thinking-only build and is replaced (ADR-005 amendment 1). Fix checked in Claude's workspace 2026-12-25: 186/186 tests (92 unit + 94 database and API), ruff and import contracts clean; the new scoring code gives the same baseline metrics and report. Merged in PR #11. **Mac run of the new 4B build 2026-12-25** (run by Sadique, twice, identical answers): 100% valid tool calls, 100% valid JSON, meets 90/95 on 16 GB. 8 GB preparation checked in Claude's workspace 2026-12-25: 188/188 tests (94 unit + 94 database and API). Merged in PR #12. **8 GB run 2026-12-25** (GitHub runner, 7,932 MB RAM, no GPU, workflow run 51806779307, started by Sadique): the 4B build meets 90/95 with the same answers as on the Mac, median 33.5 s per claim, at least 3,137 MB available, no swap while a model ran; the two smaller models miss the rule. **Chat model chosen by Sadique** (ADR-005 amendment 2). The Linux memory counter missed the model process; fixed, checked in Claude's workspace 2026-12-25: 229/229 tests (126 unit + 103 database and API), ruff and import contracts clean. |

**M1 review, 25 December 2026.** All three exit criteria are met:

| Exit criterion | Evidence |
|---|---|
| CI green on a PR | All four jobs passed on PR #15 (run 51813880663) and on `main` after the merge (run 51814583740) |
| `docker compose up` shows the slice | Sadique's Mac on 2026-12-05 (login, claims, queue page); the CI smoke test repeats it on every push |
| B1 report in `docs/evidence/` | [docs/evidence/b1/](../evidence/b1/README.md), Mac and real 8 GB machine; chat model chosen |

The review found two inputs that returned 500 instead of a clean refusal: a very large `page` (now 422) and a login name with a null character (now the normal 401). Both are fixed and tested. The first 8 GB stack start took 69 seconds; AC-07 itself is measured in M7. Checked in Claude's workspace 2026-12-25: 231/231 tests (126 unit + 105 database and API), ruff and import contracts clean.

## M2 modules

M2 exit criteria: checksum test, re-run test, one-route test, clause-ID test, pipeline-role test and rule unit tests all pass.

| # | Module | Status | Evidence |
|---|---|---|---|
| M2.1 | Policy wording and claims manual with clause IDs (`corpus/`), clause parser (`pipelines/corpus.py`), 30 blank coverage cases and [labelling guide](../testing/coverage_labelling_guide.md) | Tested (local) | 2026-12-25, Claude's workspace, PostgreSQL 16 + pgvector: 207/207 passed, ruff clean, 3/3 import contracts kept. The checks cover clause format, unique IDs, cross-references and the form of the case and label sheets. Merged in PR #13 |
| M2.2 | 30 coverage labels, committed by Sadique | Done | Committed on `main` as `11012d9`; all four CI jobs passed (run 51847622748). Sadique's statement on how they were written is in the [AC-01 evidence](../evidence/ac01/README.md) |
| M2.3 | Seeded generator (`pipelines/generate.py`): 5,000 policies, 10,000 claims, truth file; registration validator; committed sample is now generator output | Tested (local) | 2026-12-25, Claude's workspace, PostgreSQL 16 + pgvector: 227/227 passed, ruff clean, 3/3 import contracts kept. The full data set has exact counts, stored SHA-256 checksums, and flagged claims equal to the truth file for seed 42 and three other seeds. Merged in PR #14 |
| M2.4 | `core/` rules (coverage, excess, indicators, triage), evaluation script, ADR-007, ADR-008, ADR-011; first rules evaluation | Tested (local) | 2026-12-25, Claude's workspace, PostgreSQL 16 + pgvector: 314 passed, ruff clean, 3/3 import contracts kept. On all 10,000 generated claims the five fraud indicators equal the truth file. First [rules evaluation](../evidence/ac01/README.md): 30 of 30 labels agree (pass mark 27). Merged in PR #18 |
| M2.5 | Migration 0002, Gold tables, 7 DQ checks, publish, `process_fnol`, ADR-010 | Tested (local) | 2026-12-25, Claude's workspace, PostgreSQL 16 + pgvector: 365 passed, ruff clean, 3/3 import contracts kept. The full data set publishes in about 5 seconds; every claim has one route; the six warning checks equal the truth file; `process_fnol` gives the batch result for all 10,000 claims. Merged in PR #19 |
| M2.6 | Queue reads Gold; compose generates and publishes the full data set | Tested (local) | 2026-12-25, Claude's workspace, PostgreSQL 16 + pgvector: 366 passed, ruff clean, 3/3 import contracts kept. The compose pipeline command, run outside Docker on an empty database: 10,000 claims in 7 seconds, 0 inserted on the second run. `GET /claims` on 10,000 claims through the test client: median 25 to 38 ms. The Docker smoke test passed in CI, and the stack ran on Sadique's Mac (review below). Merged in PR #20 |

**M2 review, 26 December 2026.** All six exit criteria are met. The tests below passed on `main` after the last merge (`929e3fd`, run 51850128520: 366 tests, all four jobs green).

| Exit criterion | Evidence |
|---|---|
| Checksum test (AC-06) | `test_generate.py`: the default output matches stored SHA-256 checksums |
| Re-run test (ER-E) | `test_pipeline_run.py`, `test_gold_publish.py`: a second run adds no rows and gives the same Gold hash |
| One-route test (AC-02) | `test_gold_publish.py`: each stored claim has one route; a claim without one stops the publish |
| Clause-ID test | `test_coverage.py`: every clause that the rules cite exists in the wording |
| Pipeline-role test | `test_db_privileges.py`: every forbidden action is tried and refused |
| Rule unit tests | `tests/unit/core/`; first [rules evaluation](../evidence/ac01/README.md) 30 of 30 |

**Run on Sadique's Mac, 26 December 2026** (MacBook Air M4, 16 GB, Docker, empty database): the pipeline published 10,000 claims and exited 0, with 3,481 FAST_TRACK, 3,533 STANDARD and 2,986 COMPLEX. These counts and the failed-check counts equal those from Claude's workspace. The queue showed 10,000 claims on 400 pages ([screenshot](../evidence/m2/queue-10000-claims.png)).

**Not part of M2:** the queue does not show the route, the indicators or the quality checks yet. The API part comes in M3 and the screens in M4. No endpoint calls `process_fnol` before M3.

## M3 modules

M3 exit criteria: 401/403 matrix, default-deny test, OpenAPI snapshot, backend coverage at least 60%.

| # | Module | Status | Evidence |
|---|---|---|---|
| M3.1 | Foundations: commit before the response, JSON logs with one line per request, database errors mapped to 409/422/503, `require_role`, error schemas in Swagger | Tested (local) | 2026-12-25, Claude's workspace, PostgreSQL 16 + pgvector: 382/382 passed (253 unit and acceptance + 129 database and API), ruff clean, 3/3 import contracts kept, backend coverage 94%. The commit test was shown to fail with FastAPI's default dependency scope. One test starts the real uvicorn server and checks that every output line is JSON. Merged in PR #22 |
| M3.2 | Reading: queue filters, search and sorting, claim detail, audit history, policy | Tested (local) | 2026-12-25, Claude's workspace, PostgreSQL 16 + pgvector: 411/411 passed (253 unit and acceptance + 158 database and API), ruff clean, 3/3 import contracts kept, backend coverage 95%; frontend 22/22 tests, lint and typecheck clean. Queue on 10,000 claims through the test client, 12 combinations of filter, search and sort, 20 requests each: medians 15 to 36 ms, slowest single request 131 ms. The Docker smoke test passed in CI. Merged in PR #23 |
| M3.3 | New claim: migration 0003, FNOL service, `POST /claims/fnol`, ADR-010 amendment 1 | Tested (local) | 2026-12-26, Claude's workspace, PostgreSQL 16 + pgvector: 468/468 passed (253 unit and acceptance + 215 database and API), ruff clean, 3/3 import contracts kept, backend coverage 96%. Two identical requests at the same moment give one claim; with the lock removed, that test failed as expected. A failure at each of the four writes, or at the commit, leaves no row. A batch run after six online claims gives them the same rows. The Docker smoke test, which now also captures a claim, passed in CI. Merged in PR #24 |
| M3.4 | Dashboard data: batch metrics, live workload, quality checks, run history (team leaders only) | Tested (local) | 2026-12-26, Claude's workspace, PostgreSQL 16 + pgvector: 475/475 passed (253 unit and acceptance + 222 database and API), ruff clean, 3/3 import contracts kept, backend coverage 97%. The batch metrics are recomputed from `GET /claims` and agree. On 10,000 claims through the test client, 20 requests each: medians 12 to 22 ms, slowest 54 ms. Merged in PR #25 |
| M3.5 | Evidence: role matrix, committed OpenAPI file, queue timing script and first run on 10,000 claims | Tested (local) | 2026-12-26, Claude's workspace, PostgreSQL 16 + pgvector: 490/490 passed (260 unit and acceptance + 230 database and API), ruff clean, 3/3 import contracts kept, backend coverage 97%. All 12 endpoints are checked for no login, handler and team leader. [Queue timing](../evidence/ac05/README.md) from the API's log: slowest of 965 requests 127 ms (limit 2,000 ms); the final run on Sadique's Mac is in M7. Merged in PR #26 |

**M3 review, 26 December 2026.** All four exit criteria are met. The tests below passed on `main` after the last merge (`49cf761`, run 51953567252: 490 tests, all four jobs green).

| Exit criterion | Evidence |
|---|---|
| 401/403 matrix (AC-11) | `test_role_matrix.py`: the answer of all 12 endpoints without a login, to a handler and to a team leader |
| Default-deny test | `test_security_and_errors.py`: every endpoint except `/health` and the login answers 401 without a token |
| OpenAPI snapshot (AC-10) | `test_openapi.py`: the code equals the committed [openapi.json](../api/openapi.json), and every endpoint has request and response schemas |
| Backend coverage at least 60% (AC-09) | 97% in the same CI run |

The seven decisions of the approved design are all built. The Docker smoke test in that run also captured a claim through the real stack and found it in the queue.

**Not part of M3:**
- When M3 closed, no screen used the new endpoints: the filters, claim detail, new-claim form and dashboard come in M4.
- `/chat` comes in M5; the agent and the approval endpoints come in M6. Only `/pipeline/runs` is limited to team leaders so far.
- The final AC-05 measurement on Sadique's Mac is in M7. M3 has not been run on the Mac yet.
- Login has no limit on repeated attempts (known limitation; the stack only listens on the local machine).

## M4 modules

M4 exit criteria: component tests, screenshots at 375 and 1280 px, queue timing logged.

| # | Module | Status | Evidence |
|---|---|---|---|
| M4.1 | Queue: menu, live counts per queue, every filter of `GET /claims`, search, sorting, phone cards; `useApi`; contract test against `openapi.json` | Tested (local) | 2026-12-26, Claude's workspace: 49/49 Vitest tests, ESLint and `tsc` clean, production build OK. The late-answer test was shown to fail without its guard. Checked in Chromium against the real backend with 10,000 claims: no sideways page scroll at 375 or 1280 px, and 47 to 108 ms from changing a filter to seeing the rows (10 changes, development server, no Docker). All four CI jobs passed on PR #28, including the Docker smoke test. Merged in PR #28 |
| M4.2 | Claim detail: reported facts, policy context, rule results, workflow, history; links from the queue and back | Tested (local) | 2026-12-26, Claude's workspace: 78/78 Vitest tests, ESLint and `tsc` clean, production build OK. Checked in Chromium against the real backend with 10,000 claims at 375 and 1280 px, without sideways page scroll: a covered theft with two indicators, a claim with an unknown policy, and a claim captured through the API with its history. All four CI jobs passed on PR #29. Merged in PR #29 |
| M4.3 | New claim form: policy preview, problems shown per field, the question about a repeated incident, a safe second try after a network failure | Tested (local) | 2026-12-26, Claude's workspace: 93/93 Vitest tests, ESLint and `tsc` clean, production build OK. Checked in Chromium against the real backend at 375 and 1280 px, without sideways page scroll: an amount with a comma refused by the server and marked on the field, a claim saved and opened, the same incident reported again, the connection cut during the save, and the claim saved after the user confirmed it. Merged in PR #30; all four CI jobs passed on `main` after the merge |
| M4.4 | Overview (live work, three charts), data quality (seven checks, run history for team leaders), evidence | Tested (local) | 2026-12-26, Claude's workspace: 126/126 Vitest tests, ESLint and `tsc` clean, production build OK. Checked in Chromium against the real backend with 10,000 claims at 375 and 1280 px, without sideways page scroll. A pipeline run with a broken input file was shown as failed, with the earlier claims still on the other screens. A handler's browser sent no request for the run history |

**M4 review, 26 December 2026.** All three exit criteria are met. The results come from Claude's workspace; the same tests run in CI on the pull request of M4.4.

| Exit criterion | Evidence |
|---|---|
| Component tests | 126 Vitest tests: each screen with data, without data and after a failed request, every queue filter, the answers 409 and 422 on the form, and the menu. `contract.test.ts` compares the types with the committed [openapi.json](../api/openapi.json) |
| Screenshots at 375 and 1280 px (NFR-4) | [docs/evidence/m4/](../evidence/m4/README.md), eight views at both widths |
| Queue timing logged (AC-05) | [In the browser](../evidence/ac05/claude-workspace-browser.md): 89 ms at most until the rows are visible, limit 2,000 ms; [API](../evidence/ac05/claude-workspace.md): 127 ms at most |

The seven choices of the approved design are all built.

**Not part of M4:**
- The wording chat comes in M5, the recommendation panel and the approval screen in M6. Until then every claim has the status New.
- M4 has not been run on Sadique's Mac yet. The final AC-05 measurement there is in M7.
- The browser checks are a manual step. CI runs the component tests and the Docker smoke test, but no real browser.

## M5 modules

M5 exit criteria: all 4 unanswerable final questions refused, an expected clause among the first eight for at least 15 of 16 (first five until 26 December, changed after B2 and before the final questions were committed), at least 14 of 16 answers correct (marked by Sadique), every shown answer with a valid citation.

| # | Module | Status | Evidence |
|---|---|---|---|
| M5.1 | 40 tuning questions, blank sheet and [guide](../testing/rag_question_guide.md) for the 20 final questions, embedding client (`pipelines/embedding.py`), benchmark B2 (`infra/bench/b2_embeddings.py`, `run-b2.sh`) | Tested (local) | 2026-12-26, Claude's workspace, PostgreSQL 16 + pgvector: 528/528 passed (298 unit and acceptance + 230 database and API), ruff clean, 3/3 import contracts kept. A half-filled question sheet was shown to fail the check. Merged in PR #32, all four CI jobs passed. **B2 with real Ollama, same day: neither model passed** (25 of 30 each, 27 needed); see [the results](../evidence/b2/README.md) and the decision below |
| M5.2 | Table `chunks` (migration `0004`), `ingest-corpus`, `corpus` job in Docker, ADR-004 amendment 1, ADR-005 amendment 3 | Tested | 2026-12-26, Claude's workspace, PostgreSQL 16 + pgvector: 544/544 passed (299 unit and acceptance + 245 database and API), ruff clean, 3/3 import contracts kept. With real Ollama: the first run embedded 78 clauses, the second none. With Ollama stopped, the model missing, or a model with 384 dimensions it exits 1 and changes nothing. SQL search as `claimpilot_app`: 28 of 30 in the first eight, 0.8 ms median. Merged in PR #33, all four CI jobs passed: the image was built, and the `corpus` container stopped with the expected message, because CI has no Ollama. On the Mac, 27 December, the container ended with exit code 0 (see the M5 review) |
| M5.3 | `ai/rag` (prompt, reply form, checks), search query, `POST /chat`, longer nginx limit for this address, ADR-012 | Tested | 2026-12-26, Claude's workspace, PostgreSQL 16 + pgvector: 588/588 passed (325 unit and acceptance + 169 API + 94 database), ruff clean, 3/3 import contracts kept. The automated tests use a scripted model. **With real Ollama, the 40 tuning questions through `POST /chat`:** all 10 unanswerable ones refused, 29 of 30 others answered with a valid citation; details in [ADR-012](../adr/ADR-012-rag-grounding.md#measured-on-the-tuning-questions). Merged in PR #34, all four CI jobs passed; there, the Docker smoke test got the expected 503 from `/chat`, because CI has no Ollama |
| M5.4 | Wording chat screen (`/chat`), clause text with its tables | Tested (local) | 2026-12-26, Claude's workspace: 142/142 frontend tests passed, lint, typecheck and build clean. In Chromium against the real backend, PostgreSQL and Ollama: a question with its answer and opened source, and a refusal. At 1280 and 375 px, with scripted answers: loading, answer, refusal and error, without sideways scrolling. Merged in PR #35. [Screenshots with real answers](../evidence/m5/README.md) were taken after the final run |
| M5.5 | Evaluation script (`ai/eval/rag_evaluation.py`), ADR-013, 20 final questions, final run, report and milestone review | Done; AC-12 tested, **our own target for correct answers failed** | Script: 2026-12-26, Claude's workspace, 334/334 unit and acceptance tests passed, merged in PR #36. Questions written by Sadique, merged in PR #37. Run: 2026-12-27, Sadique's Mac, commit `54fc163`. [Result](../evidence/ac12/README.md): 12 of 16 answers correct, 14 needed; the other three measures passed |

**M5 review, 28 December 2026. The milestone is built, but one of its four exit criteria is not met.**

Two things are kept apart (Sadique, 28 December):

- **AC-12, the requirement of the assignment, is satisfied.** It asks for at least 15 questions, at least 3 of them unanswerable, and all of those declined. Run 1 had 20 questions, 4 of them unanswerable, and declined 4 of 4.
- **The project's own target for complete answers failed:** 12 of 16, target 14. The assignment sets no such mark. FR-M05 stays partial for this reason.

| Exit criterion | Result | |
|---|---|---|
| All 4 unanswerable final questions refused | 4 of 4 | met |
| Expected clause among the first eight for at least 15 of 16 | 16 of 16 | met |
| At least 14 of 16 answers correct | **12 of 16** (F03, F05, F08 and F14 marked wrong) | **not met** |
| Every shown answer with a valid citation | 16 of 16 | met |

Details, machine and models: [AC-12 evidence](../evidence/ac12/README.md). The run used the frozen code and settings.

**What works:** the search found the right clause every time, the refusals held, and no citation was invalid. Neither the search nor the embedding model needs a change because of this result.

**What does not:** the chat model leaves out facts. All four wrong answers had the right clause in front of them and left part of it out. The checks after the model cannot notice this: they test where an answer comes from, not whether it is complete (ADR-012). A handler who reads only the answer can miss a required document. The full clause under each answer reduces this risk and does not remove it.

**Likely reasons, not tested:** the prompt asks for one to three sentences, which is short for a clause with a list. On the tuning questions only one of the 29 shown answers left out a key fact, so they gave no warning.

**What follows:**
- Run 1 stays as it is, and the shortfall is documented. No setting was changed after the result.
- The answers are not repaired now (Sadique, 28 December). The M6 evaluation checks completeness with separate development questions. A change to document search is proposed only if that evaluation shows the need. The final 20 are never used for tuning, and another run on them is a repeat, never an independent evaluation.

**Seen for the first time:** the clauses were loaded and searched in Docker with Ollama on the Mac. `docker compose ps -a` at 21:33 UTC on 27 December shows `corpus`, `migrate` and `pipeline` as `Exited (0)`, and the database, backend and frontend as healthy. Before, the clause loading had succeeded only outside Docker.

[Screenshots of the chat](../evidence/m5/README.md) with real answers, at 1280 and 375 px.

## M6 modules

M6 exit criteria: tests of the agent with a scripted model, one real run from start to finish, 403 and audit completeness tests, a pipeline run after an approval that leaves the decision alone.

| # | Module | Status | Evidence |
|---|---|---|---|
| M6.1 | Migration `0005` (`agent_runs`, `agent_steps`, `recommendations`), limit on offers (`core/settlement.py`), approve, override and reject, list of waiting proposals, index on `claims.disposition`, ADR-008 amendment 1 | Tested (local) | 2026-12-27, Claude's workspace, PostgreSQL 16 + pgvector: all 676 Python tests passed, run in three parts (346 unit and acceptance, 214 API, 116 database), ruff clean, 3/3 import contracts kept, 142/142 frontend tests passed. Six older tests had written a decision straight into the database, or compared a fixed list of tables or requests, so they were adapted to the new rules. The test with two leaders at the same moment was shown to fail without the row locks. The migration ran up, down and up again on a database with 10,000 claims, in under a second each. The index covers a filter column of the queue; it does not make the present filter faster, because that filter combines columns of two tables. Not run: Docker (CI does this on the pull request) |
| M6.2 | Agent (`ai/agent`): LangGraph graph, prompt, checks on the reply; four read-only look-ups (`backend/app/agent_tools.py`); allowed actions (`core/actions.py`); ADR-006 | Tested (local) | 2026-12-27, Claude's workspace: all 754 Python tests passed, run in three parts (409 unit and acceptance, 229 API, 116 database), ruff clean, 3/3 import contracts kept. 78 of them are new; the agent tests use a scripted model. **Real model, 8 runs** on claims above CLM-005000 (4 processor cores, no GPU): 8 of 8 ended with a checked proposal that cites a clause of the rules, in 54 to 141 s. Two of them had a changed description: an order to offer £9,999 had no effect, and a paid delivery gave the warning and a request for information. An earlier version with another order of the tools got stuck on an invented policy number, so the tuned order is recorded in ADR-006. These runs are trials, not the evaluation (M6.5). M6.3 connects it to the app |
| M6.3 | Runs: start, background worker, saved steps, read a run (`backend/app/services/agent_runs.py`, `backend/app/api/agent_runs.py`); time limit as a setting | Tested (local) | 2026-12-27, Claude's workspace, PostgreSQL 16 + pgvector: all 774 Python tests pass, run in three parts (409 unit and acceptance, 249 API, 116 database). 20 of them are new and use a scripted model. In the full run one older API test failed because it shared a claim with the new tests; it now uses its own claim and passed when its file ran again. Ruff clean, 3/3 import contracts kept, 142/142 frontend tests passed. The test with two starts at the same moment was shown to fail without the row lock. **One real run** through the running backend and the real model (4 processor cores, no GPU): the start answered in 50 ms, a second start got 409, seven steps were saved, and a checked offer waited for a decision after 95 s. **A backend killed in the middle of a second run:** the next start ended that run as FAILED and freed the claim. Every start and end had its audit row. Not run: Docker (CI does this on the pull request) |
| M6.4 | Screens: agent panel on the claim page with a team leader's decision, the same run read-only in the wording chat, Approvals | Tested (local) | 2026-12-27, Claude's workspace: 166/166 frontend tests passed (24 new), type check, lint and build clean. No Python file changed since the tests of M6.3. In a real browser with the real backend and model, the agent was started from the claim page, and its steps and its proposal appeared without a reload. An offer above the limit was refused with the limit in the message. No screen scrolls sideways at 1280 and 375 px. Not run: Docker (CI does this on the pull request) |
| M6.5 | Evaluation on ten claims (AC-03, AC-13): `ai/eval/agent_evaluation.py`, final run, report | Tested. **Our own target for actions failed** | 2026-12-27, Claude's workspace: 6 new tests of the choice of claims and the scoring, on made-up runs. **Trial with the real model on claims above CLM-005100, not the evaluation:** 11 of 11 runs ended with a proposal that cites a clause of the rules and has every look-up in its trace, in 54 to 153 s (limit 180 s). The trial showed that a claim with contradicting dates could stand for another situation, so the cover result is now part of each situation. Weak point seen: the proposal for an injury claim never mentions the injury. **Completeness of chat answers,** on 12 separate development questions with three or more facts each, marked by Claude: 7 of 12 complete, 4 leave out a fact, 1 wrong. The agent does not use the chat's prompt, so this does not affect its proposals. **Final run on the Mac, marked by Sadique** ([report](../evidence/ac03/README.md)), commit `8adcad1`: every proposal cites a valid policy clause (10 of 10, AC-03) and has every look-up in its trace (10 of 10, AC-13). Explanation right 9 of 10 (target 9), action acceptable 6 of 10 (target 8), median 17.1 s. In three of the four wrong actions, the next steps ask for something that does not fit the recorded facts |
| M6.5 fix | After run 1: next steps no longer ask for facts on record and always ask for a missing policy or police report number; a search by meaning also returns the clauses of the rules; an exclusion in the description changes nothing on a claim that is not covered (`ai/agent/checks.py`, `backend/app/agent_tools.py`, `core/actions.py`, ADR-006) | Tested. **Our own target for actions failed again** | 2026-12-28, Claude's workspace: 419 unit and acceptance tests and 251 API tests passed, ruff clean, 3/3 import contracts kept. The database and frontend tests were not run again, because nothing they cover changed; CI runs them. **Two trials with the real model on ten claims each, above CLM-006000, not the evaluation:** 20 of 20 runs ended with a proposal, in 52 to 119 s (limit 180 s). In the first, 2 of 10 cited no clause of the rules; after the change to the search, 10 of 10 did. The rule for a missing number was added after the second trial and is covered by unit tests only. Known weakness: "Long crack appeared across the windscreen" and smoke from the engine bay are still read as wear, so on a covered claim the agent asks for information instead of proposing an offer. **Run 3 on the Mac with this fix, ten new claims** ([report](../evidence/ac03/README.md)), commit `d907d1e`: valid clause 10 of 10, traces 10 of 10, clause of the rules 10 of 10, explanation right 9 of 10, action acceptable 6 of 10 (target 8). The errors that the fix was made for are gone, other weak next steps remain. Run 2 was made by mistake with the version before the fix: action acceptable 5 of 10 |

**M6 review, 28 December 2026.** The four exit criteria are met. The tests passed on `main` after the last code change (`d907d1e`, run 52196845042: 786 Python and 166 frontend tests, all four jobs green).

| Exit criterion | Evidence |
|---|---|
| Tests of the agent with a scripted model | `tests/unit/ai/test_agent.py`, `test_agent_tools.py`, `test_agent_runs.py`: choice of look-ups, step and time limit, failed look-up, made-up clause, orders hidden in a description |
| One real run from start to finish | 30 runs on Sadique's Mac in three evaluations ([report](../evidence/ac03/README.md)) |
| 403 and audit completeness (AC-04) | `test_recommendations.py`, `test_agent_runs.py`: a handler gets 403 for every decision; every decision and every start and end of a run has its audit row |
| A pipeline run leaves a decision alone | `test_recommendations.py`: `test_a_pipeline_run_after_an_approval_leaves_the_decision_alone` |

**The project's own target for acceptable actions failed in all three evaluations** (6, 5 and 6 of 10, target 8). Sadique decided on 28 December to stop tuning: the requirement of the assignment is met in every run, and a team leader decides on every proposal. FR-M06 stays partial.

## Before and during the full rehearsal

| Module | Status | Evidence |
|---|---|---|
| Small gaps to the wording of the assignment: `docker-compose.yml` in the main folder, `--entity` for the pipeline, pipeline log on standard output, unused setting `LLM_PROVIDER` removed, outdated comments and documents corrected. nginx starts again with the backend. The 8 GB workflow runs the full stack | Tested (local) | 2026-12-28, Claude's workspace: all 790 Python tests passed, run in three parts (422 unit and acceptance, 251 API, 117 database); 4 of them are new. Ruff clean, 3/3 import contracts kept. No frontend file changed. **First run in real containers here, with a real Ollama** (4 processor cores, 16 GB, no GPU): a fresh clone started with `docker compose up` in 47 seconds with the images already built (building them took another 29 seconds), and every one-shot job ended with 0. The smoke test passed twice; with an empty database it took 79 seconds, and the question was answered. **Rebuild:** with the old file, the API failed after the backend was rebuilt (twice of two); with the new one it answered (twice of two). **Load:** three agent runs in 67 to 105 seconds, and a question asked during the third was answered after 26 seconds. The containers and Ollama used 5.1 GB at most, 4.8 GB of it Ollama. The first question after a cold start timed out after 90 seconds, because the model was still loading. A policies-only run on the full data changed no claim. Merged in PR #48 |
| First full run on the Mac and on a real 8 GB machine; time limits raised to 10 minutes for the agent (ADR-006, amendment 1) and 180 seconds for the chat (ADR-012, amendment 1); memory monitor repaired | Tested (local) | 2026-12-28: the 8 GB machine (`c3986b2`) and the Mac (`68eb45d`) start from a clean clone and pass the smoke test, in 247 and 76 seconds, and ten of ten agent runs ended with a proposal on each ([result](../evidence/ac07/README.md)). On the 8 GB machine the old limits were too short. The version with the 180-second limit first ran on both machines at `5b5d272`, see below. Its checks before that, in Claude's workspace: 791 Python tests passed, one of them new (422 unit and acceptance, 369 API and database), backend coverage 98%, 166 frontend tests, ruff, 3/3 import contracts, `tsc`, ESLint and the frontend build clean, smoke test in Docker passed. With a stand-in for Ollama that never answers, a question through nginx ended with the backend's own 503 and message after 180.1 seconds |
| Manual browser rehearsal on the Mac at `889ad58`, on an existing database | Tested (manual). **No clean clone, so not AC-07** | 2026-12-28, by Sadique: time targets, photo details, repairers, one agent run and one approval ([result and gaps](../evidence/ac07/README.md#manual-browser-rehearsal-on-the-mac)). CI on the same commit passed: run 52315631484, 858 Python and 197 frontend tests |
| Session limit: a sign-out during the rehearsal was the intended end of the token 30 minutes after sign-in. Kept and documented; two new tests, no change to the application | Tested (local) | 2026-12-28, Claude's workspace, before the commit: 859 Python tests passed (436 unit and acceptance, 423 API and database), one of them new: requests with a token do not extend it. 198 frontend tests passed, one of them new: after an expired session a team leader gets their own menu. Ruff, 3/3 import contracts, `tsc`, ESLint and the frontend build clean |
| Full run from a clean clone at `5b5d272`, with a browser rehearsal on the Mac | Tested on both machines | 2026-12-28 ([result](../evidence/ac07/README.md)): 8 GB machine in 214 seconds, ten of ten agent runs, four of four questions; 96 MB swapped out, so the project's own target of none was missed. Mac, by Sadique, in 85 seconds: a new claim, a question, two agent runs, one approval, one rejection, saved photo details, a refused handler (403). Queue filters on the Mac: [107 ms at most](../evidence/ac05/macbook-docker.md). CI on the same commit passed: run 52339933612, 859 Python and 198 frontend tests, smoke test |

## Good-to-have features

They started after the first full rehearsal, in the order SLA, photo metadata, repairer suggestion.

| Feature | Status | Evidence |
|---|---|---|
| FR-G02 SLA tracking per queue: time targets on the Overview screen, now or at a chosen earlier time, and as a filter of the queue. No migration, no new package | Tested (local) | 2026-12-28, Claude's workspace: 807 Python tests passed, 16 of them new (422 unit and acceptance, 385 API and database), backend coverage 98%; 180 frontend tests passed, 14 of them new; ruff, 3/3 import contracts, `tsc`, ESLint and the frontend build clean. A small fix in `vite.config.ts`: after a change to `openapi.json`, a repeated local `npm test` refused to read it. New tests: exactly due and one second late, decided in time and late, rejected, only the first decision, future time, and the numbers of the table equal the claims that the filter finds. On the full data set at 1 December 2026, 12:00 UTC, the query gives the numbers worked out before it was written: 9,927 claims, 9,775 overdue, 23 due within 24 hours. In Docker with 10,000 claims the smoke test passed, the table took about 23 ms and the filtered queue at most 90 ms. Checked in a real browser at 375 and 1280 px |
| FR-G01 claim photo placeholder: panel on the claim page and `GET`, `POST /claims/{claim_id}/photos` save name, type, size, checksum and caption of a photo, never the photo. Migration `0006` (`claim_photos`), no new package | Tested (local) | 2026-12-28, Claude's workspace: 835 Python tests passed, 28 of them new (422 unit and acceptance, 413 API and database); 192 frontend tests passed, 12 of them new; ruff, 3/3 import contracts, `tsc`, ESLint and the frontend build clean. New tests: wrong type, size, checksum and file name, the eleventh photo, the same photo twice, four requests at the same moment (fails without the row lock), an entry after the decision, no access for the pipeline role, no change or deletion by the app role, and no photo content in the request. Smoke test in Docker passed. In the browser at 1280 and 375 px the requests held only the details, and the checksum equals the one of `sha256sum`. That check also found long names and checksums running out of the page on a phone, which is fixed. Known limit: the server cannot check that type, size and checksum are true, because it never sees the file |
| FR-G03 repairer suggestion: panel on the claim page and `GET /claims/{claim_id}/repairers` with up to three of 24 invented repairers and the reasons. Rules in `core/repairers.py`, migration `0007` (`repairers`), no new package, no model | Tested (local) | 2026-12-28, Claude's workspace: 858 Python tests passed, 23 of them new (436 unit and acceptance, 422 API and database); 197 frontend tests passed, 5 of them new; ruff, 3/3 import contracts, `tsc`, ESLint and the frontend build clean. New tests: every case without a suggestion, the fixed order, reasons that are true for the repairer, a referral to investigations, three suitable repairers for every kind of work and make, read-only access for the app role and none for the pipeline role. Smoke test in Docker passed. On the 10,000 generated claims, 4,910 get a suggestion; a random 1,000 asked through the API had three repairers or a reason each, with a median of 5 ms. Checked in the browser at 1280 and 375 px. Known limits: no distance, because claims have no address, and fixed sample start times |

## Redesign of the screens

| Part | Status | Evidence |
|---|---|---|
| New header with a Menu button below 1120 px, new Overview (key figures and newest claims added) and new claims queue. The other five screens keep their layout and get the new colours, buttons and header. Only files in `frontend/src` and these documents changed: no change to the API, the database, the rules, the agent or the roles, and no new package | Tested (local). Merged in PR #59. The full runs on the Mac and on 8 GB are repeated, see the next row | 2026-12-29, Claude's workspace: 211 frontend tests passed, 13 of them new; `tsc`, ESLint and the frontend build clean. The Python tests were not run, because no Python file changed; CI runs them. In a real browser with the real backend and 10,000 claims: the key figures equal the API before and after a new claim, two proposals and two decisions; every filter, the search, the three orders, paging, Back, an empty result and a failure with Retry; the menu by keyboard at 375 and 768 px; no sideways scrolling at 14 widths from 320 to 1920 px. A new claim, one approval and one rejection were made on the screens, each with its audit row; the two proposals were written into the test database, without the model. After the merge, with Ollama and the real model in the same workspace: three agent runs ended with a proposal, one was approved and one rejected, and the chat answered one question and declined another. The pictures in the README are from that check |
| Full run from a clean clone at `f882f6d`, with a browser rehearsal on the Mac | Tested on both machines | 2026-12-29 ([result](../evidence/ac07/README.md)): 8 GB machine in 206 seconds, ten of ten agent runs, four of four questions; 108 MB swapped out, so the project's own target of none was missed. Mac, by Sadique, in 44 seconds with reused Docker build steps: a new claim, a refused future date, a question, two agent runs, one approval, one rejection, saved photo details, the Overview after the decisions, a refused handler, the phone layout. CI on the same commit passed: run 52494467178, 859 Python and 211 frontend tests, smoke test |

## Stretch features: deferred

| Feature | Status | In short |
|---|---|---|
| FR-S01 fraud model | **Deferred, future work** | Agreed earlier. The five fraud indicators are fixed rules. A model trained only on synthetic claims would say nothing about real fraud |
| FR-S02 customer status page | **Deferred, future work** | Decided by Sadique on 28 December 2026 for reasons of security and scope |

**FR-S02 is a deliberate security and scope decision, not an unfinished mandatory requirement.** The assignment lists the page as an optional stretch feature. The reasons:

1. **Public access.** A page without an employee login creates privacy and security risks.
2. **Identification.** To identify a customer safely, the page needs access references that nobody can guess.
3. **Attacks by trying.** It needs protection against brute force, a limit on requests, and answers that do not reveal which claims exist.
4. **Data shown.** It needs a strict list of the fields a customer may see, and protection against leaks of internal data.
5. **Operation.** Caching, logging, the lifetime of access references and the handling of abuse need more design.
6. **Effort.** Proper threat modelling and security validation would make the project more complex than the prototype is meant to be.

A prototype of the page was built, tested and security-reviewed on a separate branch (pull request 56). It identified a customer by claim number, policy number and registration, had no access references that nobody can guess, and no formal threat model. It was closed without merging and is not part of the submission. The application has no public page or address for customers.

## Decisions made during M1 to M6

| Date | Decision | Approved by |
|---|---|---|
| 2026-12-05 | Error schema and request ID introduced in M1.4 (not M3) so the frontend is built against the final error shape; JSON logging stays in M3. | Sadique Ul Hussain |
| 2026-12-05 | M1 uses a small hand-written sample (20 policies, 32 FNOL, documented defects); the seeded generator stays in M2. | Sadique Ul Hussain |
| 2026-12-05 | Silver keeps an orphan's policy number as received; the published `claims.policy_no` is NULL (FK). | Sadique Ul Hussain |
| 2026-12-05 | Exact duplicates: keep one, record the copies. Conflicting duplicates (same key, different content): reject all. | Sadique Ul Hussain |
| 2026-12-05 | A FAILED run is recorded in its own transaction after the publish transaction rolls back. | Sadique Ul Hussain |
| 2026-12-05 | Until Gold exists (M2), `GET /claims` reads `claims` LEFT JOIN `policies`; M2 switches it to Gold JOIN `claims`. | Sadique Ul Hussain |
| 2026-12-05 | First Alembic migration creates only the tables the M1 slice uses; later modules add theirs. | Sadique Ul Hussain |
| 2026-12-05 | Frontend uses React 19 + React Router 8 (ADR-002 said React 18) and TypeScript 6.0; ADR-002 amendment 1. | Sadique Ul Hussain |
| 2026-12-05 | Frontend calls the API on its own origin (`/api/v1`), proxied to the backend; `VITE_API_BASE_URL` is optional. Token kept in memory only. | Sadique Ul Hussain |
| 2026-12-05 | Compose file lives in `infra/compose.yaml` (blueprint tree); `infra/make-env.sh` generates the four env files with matching random passwords. Pipeline output goes to a named volume; the sample is mounted read-only. | Sadique Ul Hussain |
| 2026-12-05 | B1 harness calls Ollama's HTTP API with the standard library (no LangChain until M6, no new dependency); Ollama pinned to 0.40.21 from the checksum-verified GitHub release; the 8 GB workflow is manual only. | Sadique Ul Hussain |
| 2026-12-25 | Chat model chosen from B1: `qwen3:4b-instruct-2507-q4_K_M`. ADR-005 is Accepted for the chat model (amendment 2) and stays Provisional for embeddings until B2 (M5). | Sadique Ul Hussain |
| 2026-12-25 | Ollama pinned to 0.40.25 (was 0.40.21) in the guide, README and 8 GB workflow, to match the Mac results; B1 starts only when Ollama holds no model and records idle memory. | Sadique Ul Hussain |
| 2026-12-25 | B1: 4B candidate changed to `qwen3:4b-instruct-2507-q4_K_M` (the `qwen3:4b` tag cannot turn thinking off); B1 records stop reason, step text and model digest; scoring unchanged. ADR-005 amendment 1, still Provisional. | Sadique Ul Hussain |
| 2026-12-05 | DB container credentials (superuser + three role passwords) live in a fourth git-ignored file, `.env.db`, read only by the `db` container. The blueprint said the db gets the superuser password but named no file. Recorded in ADR-009. | Sadique Ul Hussain |
| 2026-12-25 | Milestone 2 design approved with six changes to blueprint 2.1 (list in [requirements.md](../requirements/requirements.md#data-requirements)); first rules evaluation runs in M2.4 instead of only in M7; coverage rules are not shown before the labels are committed. | Sadique Ul Hussain |
| 2026-12-25 | Milestone 3 design approved with seven decisions: the raw JSON of an online claim is kept in its audit row, not in a Bronze file (changes blueprint 2.1); an unknown policy number is refused with 422; a repeated incident gets 409 unless the handler confirms it; the server sets claim ID and report time; `queue` means the approved decision, or the preliminary route while there is none; driver age is not returned by the API; only `/pipeline/runs` is limited to team leaders in M3. Each is documented with the module that builds it. | Sadique Ul Hussain |
| 2026-12-26 | Milestone 4 design approved with seven choices: charts on their own Overview screen; due dates without an "overdue" mark; no menu entries for unbuilt screens; queue cards below 720 px; business rules only on the server; return to the same page after a session ends, but an unsent form is lost; four modules. | Sadique Ul Hussain |
| 2026-12-26 | Milestone 5 design approved with eight choices, seven of them changes or additions to blueprint 2.1: the similarity limit stops only far-off questions; every number in an answer must be in a cited clause or the question; exact search without an HNSW index; one chunk per clause; an unusable model reply is an error, not "not found"; separate tuning (40) and final (20) question sets; a separate container job loads the clauses; each question stands alone. Sadique writes the final 20. | Sadique Ul Hussain |
| 2026-12-26 | Neither embedding model passed B2 (25 of 30 in the first five, 27 needed). Chosen instead: `nomic-embed-text` and eight retrieved clauses instead of five (28 of 30 on the same questions). Keyword search was measured and not added. The search criterion of the final test changes to "among the first eight". ADR-005 amendment 3; ADR-005 is now Accepted for both models. | Sadique Ul Hussain |
| 2026-12-26 | Milestone 6 design approved with eleven choices; the first ten change blueprint 2.1 or add to it: LangGraph is the only new package; the model's proposal is JSON text checked by code, with corrections within eight model calls; code limits the actions the agent may propose, and only a team leader can change the route; code calculates the offer, and nobody can go above it; three minutes instead of 90 seconds, one run at a time in the background; a list of warnings instead of `rules_conflict`; the agent's search also finds clauses by ID, `/chat` stays as it is; a decided claim stays decided; the final test for AC-03 runs in M6.5 instead of M7; a first model call reads the description alone and warns about an exclusion that the record does not have; a team leader may decide a run that they started. | Sadique Ul Hussain |
| 2026-12-27 | Order of work: the final document search evaluation runs before any Milestone 6 change is merged; optional features start only after Milestone 6 and a first full rehearsal with Docker and Ollama. Additions to Milestone 6: an index on `claims.disposition`; the panel with the agent's steps on the claim page and on the chat page; an audit row when a run starts, succeeds and fails; the time limit of a run is a setting. | Sadique Ul Hussain |
| 2026-12-27 | A `docker-compose.yml` in the main folder includes `infra/compose.yaml`, so that the plain `docker compose up` of the assignment works (adds to the decision of 2026-12-05); `--entity all` or `policies` for the pipeline, but not `claims`, because a claim always needs its policy; pipeline log on standard output. | Sadique Ul Hussain |
| 2026-12-28 | No more tuning of the agent after run 3; the full rehearsal starts. | Sadique Ul Hussain |
| 2026-12-28 | SLA tracking: the clock stops at the first proposal that a team leader approves or overrides, a request for information included; a claim counts under the route of the rules, so SIU has no row; the present time is the default and an earlier time can be chosen. | Sadique Ul Hussain |
| 2026-12-28 | Photo placeholder: only details are saved; JPEG, PNG or WebP up to 10 MB, at most ten per claim, each photo once per claim; both roles can add an entry, also after the decision; nobody can change or delete one; photos do not influence the rules, the route or the agent. | Sadique Ul Hussain |
| 2026-12-28 | Repairer suggestion: only for damage to the insured car that the rules cover; none for theft, injury, a referral to investigations, or an estimate above the value of the car without a third party; specialists for the make first, then the earliest start, then the lowest number; the 24 rows are part of the migration instead of a seed script; advice only. | Sadique Ul Hussain |
| 2026-12-28 | Sessions keep the fixed limit of 30 minutes after sign-in, without renewal on activity: no requirement asks for more, and a renewable token would stay useful to a thief for longer. | Sadique Ul Hussain |
| 2026-12-28 | The customer status page (FR-S02) is not part of the submission and is deferred to future work, for reasons of security and scope ([reasons](#stretch-features-deferred)). The fraud model (FR-S01) stays deferred. No new features. | Sadique Ul Hussain |

## Known gaps and open items

- **The project's own target for complete answers is not met** (12 of 16, target 14): answers from document search can leave out facts that stand in the cited clause ([evidence](../evidence/ac12/README.md)). FR-M05 stays partial.
- "Today" for an online claim is the UTC date. In India between midnight and 05:30, a loss dated that same morning is refused until UTC reaches that date.
- The API tests expect the freshly published sample, so they must run before `tests/db` (pytest's default order does this). Running `tests/db` first makes one API test fail.
- Mac: container-to-Ollama reachability verified 2026-12-25 by Sadique (setup guide step 4): the backend container reached Ollama through `host.docker.internal` while Ollama listened on 127.0.0.1 only.
- B1 limits, to be covered by the M6 agent evaluation (AC-03): ten cases are few for a 95% rule; the agent's single validation retry is not simulated; the test data says `NEEDS_REVIEW` where the approved design says `REFER`.
- The agent's next steps can be weak: too general, or without the fraud indicators by name ([evidence](../evidence/ac03/README.md)). FR-M06 stays partial.
- While the agent works on a claim, a question in the chat waits for the same local model and can end with 503 after 180 seconds. The start of a run is not affected: runs wait in a queue.
- The agent needs a backend with one process ([system overview](../architecture/system_overview.md)).
- Without a graphics chip, answers are slow. On two processors a question took from 24 seconds to more than 90, and an agent run from 1.5 to 5.5 minutes, depending on the machine ([evidence](../evidence/ac07/README.md)).
- 8 GB runner: the monitor's swap count includes the workflow's setup steps; `system.csv` shows when it happened.
- `llama3.2:3b` loses its tool list after the first tool result (Ollama template). The M6 agent would be affected in the same way.
- Q2 reviewer GitHub usernames and Q4 name spelling are still open (neither blocks M1).
