# ClaimPilot: Motor Insurance Claims Intake & Triage

[![CI](https://github.com/sadique786/ubi-ec27-17-claimpilot/actions/workflows/ci.yml/badge.svg)](https://github.com/sadique786/ubi-ec27-17-claimpilot/actions/workflows/ci.yml)

> UsefulBI Pre-Onboarding Engineering Challenge 2027 · Assignment ID: `UBI-EC27-17` · Candidate: Sadique Ul Hussain

> **Status:** all must-have and good-to-have features are built. The two optional stretch features are deferred. The project missed two of its own quality targets, for complete chat answers and for the agent's next actions; the assignment sets no pass mark for either ([limits](#13-known-limitations)). Commit `f882f6d` started from a clean clone on both test machines, in 44 seconds (Docker reused earlier build steps) and 206 seconds ([details](#9-deployment)).

## 1. Overview
A motor insurer has to check every accident report: find the policy, check the cover, look for warning signs and choose a queue. ClaimPilot does this with fixed rules, answers questions about the policy wording with its sources, and lets an AI agent propose the next action. Only a team leader can approve it. All data is synthetic.

**Users:** a *claims handler* works through the queue, records claims, asks questions and starts the agent. A *team leader* also approves, changes or rejects proposals.

| Goal | Measured |
|---|---|
| Every claim gets a cover result and one route | 10,000 of 10,000 |
| The rules agree with a person who reads the wording | [30 of 30](docs/evidence/ac01/README.md) |
| Queue filters answer in under 2 seconds | [107 ms at most on the Mac, 127 ms in a cloud workspace](docs/evidence/ac05/README.md) |
| The chat declines questions that the documents do not answer | [4 of 4](docs/evidence/ac12/README.md) |
| The agent cites a valid policy clause | [10 of 10, in three runs](docs/evidence/ac03/README.md) |
| No decision without a team leader | Enforced by the server and the database, tested in CI |

**Assumptions:** one loss, one estimate and one vehicle per claim; the rules see only the recorded fields; policy wording, claims manual and repairers are invented.

**Out of scope:** real payments, real customer data, storing photos, contact with customers or repairers. After a decision the prototype stops: it records the decision, and nobody is paid or contacted.

## 2. Architecture
![Architecture: a React application, a FastAPI backend with rules, search and agent, PostgreSQL with pgvector, a data pipeline and local models in Ollama](docs/architecture.png)

Modular monolith ([ADR-001](docs/adr/ADR-001-modular-monolith.md)); details in [docs/architecture/system_overview.md](docs/architecture/system_overview.md), all decisions in [docs/adr/](docs/adr/README.md).

| Tier | Technology | Folder |
|---|---|---|
| Presentation | React + Vite + TypeScript | `frontend/` |
| Application | FastAPI, PostgreSQL | `backend/` |
| Data & AI | pandas + pyarrow, LLM via Ollama, pgvector, LangGraph | `pipelines/`, `core/`, `ai/` |
| DevOps | Docker, Docker Compose, GitHub Actions | `infra/`, `.github/workflows/` |

## 3. Features
A tick means built, tested and working. An empty box means not part of this version.

- [x] FR-M01 – Seeded synthetic generator: 5,000 policies, 10,000 FNOL records, injected indicators
- [x] FR-M02 – Claims joined to policies with coverage-period checks
- [x] FR-M03 – Triage route (fast-track, standard, complex) and fraud indicator flags
- [x] FR-M04 – Claims queue dashboard with filters
- [x] FR-M05 – RAG over the motor policy wording and claims manual, with citations. AC-12 is met; the project's own, stricter target for complete answers was missed ([result](#10-rag-evaluation-results))
- [x] FR-M06 – Claims triage agent: coverage check and next steps. AC-03 and AC-13 are met; the project's own, stricter target for next actions was missed ([result](docs/evidence/ac03/README.md))
- [x] FR-M07 – Team-leader approval before routing or settlement offer (simulated)
- [x] FR-G01 – Claim photo placeholder: name, type, size, checksum and caption of a photo are saved; the photo itself is not uploaded
- [x] FR-G02 – SLA tracking per queue: overdue, due soon and decided in time. The synthetic claims end on 1 December 2026, so all of them are overdue today; the Overview screen can also show an earlier time
- [x] FR-G03 – Repairer suggestion: up to three of 24 invented repairers with the reasons, only for covered damage to the insured car. Advice only
- [ ] FR-S01 – Fraud model (stretch): **deferred, future work**
- [ ] FR-S02 – Customer status page (stretch): **deferred, future work**

**Why there is no customer status page.** This is a deliberate decision about security and scope, not an unfinished mandatory requirement: the assignment lists the page as an optional stretch feature. A page that customers open without an employee login needs protection that goes beyond this prototype. The [six reasons](docs/progress/implementation_status.md#stretch-features-deferred) are in the implementation status.

## 4. Datasets
All data is synthetic, so no source URL or licence of others applies.

| Dataset | Source | Licence | Created | Volume |
|---|---|---|---|---|
| Policies and vehicles (`policies.csv`) | Own generator 1.0.0, seed 42 | Own work | At every start, same bytes | 5,000 |
| First notices of loss (`fnol.json`) | Own generator 1.0.0, seed 42 | Own work | At every start, same bytes | 10,000 |
| Motor policy wording, claims handling manual (`corpus/`) | Written for this project | Own work | 25 December 2026 | 78 clauses |
| Repairers | Invented, added by database migration 0007 | Own work | 28 December 2026 | 24 |

`uv run python -m pipelines generate --out data/generated` writes the two files with documented, injected defects ([details](docs/data-engineering/pipeline.md#synthetic-data-generator-fr-m01-ac-06)). In Docker the pipeline does this and loads the policies, vehicles and claims. The two demo users come from `backend/seed/seed_users.py`, the repairers from migration 0007. A sample with 50 policies and 100 claims is in `data/sample/bronze/`.

## 5. Prerequisites
Docker with Docker Compose 2.20.3 or newer; Ollama 0.40.25 installed natively ([setup on macOS](docs/runbook/ollama_setup_macos.md), with its two models; only document search and the agent need it); uv for local Python development; Node.js 22.22 or newer for local frontend development.

## 6. Configuration
Each service has its own env file and its own database role ([ADR-009](docs/adr/README.md)). `./infra/make-env.sh` creates all four from the examples with random passwords that match across files and a random JWT secret; it never overwrites an existing file. (By hand: copy each example and replace every `change-me`, using the same role password in `.env.db` and in the service's `DATABASE_URL`.) **Never commit the real files.**

| File | Used by | Database role |
|---|---|---|
| `.env.db.example` → `.env.db` | db container only (init script) | superuser + passwords for the three roles |
| `.env.example` → `.env` | backend | `claimpilot_app` |
| `.env.pipeline.example` → `.env.pipeline` | pipeline | `claimpilot_pipeline` |
| `.env.migrate.example` → `.env.migrate` | migrate job | `claimpilot_owner` |

## 7. Run locally
From the repository root:
```bash
./infra/make-env.sh
docker compose up --build
```
`make-env.sh` is needed once. Before the start, open Docker Desktop and Ollama with [both models](docs/runbook/ollama_setup_macos.md#3-pull-the-models).

**On Windows,** run all commands in **Git Bash**, not in PowerShell. You need [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) with WSL 2, [Git for Windows](https://git-scm.com/download/win) (it contains Git Bash) and [Ollama](https://github.com/ollama/ollama/releases/tag/v0.40.25). Open Docker Desktop and Ollama, then:
```bash
ollama pull qwen3:4b-instruct-2507-q4_K_M
ollama pull nomic-embed-text
git clone https://github.com/sadique786/ubi-ec27-17-claimpilot
cd ubi-ec27-17-claimpilot
./infra/make-env.sh
docker compose up --build
```
The full application was tested on macOS and Linux, not yet on a real Windows computer. If `make-env.sh` stops with an error about `bash\r` or `pipefail`, the files have Windows line endings: delete the folder and clone the project again.

**Sign in** at http://localhost:8080 as **`handler1`** or **`teamlead1`**. There is no standard password: `make-env.sh` creates random ones on your computer. This shows them (the password is the text after `=`):
```bash
grep '^SEED_' .env.migrate
```
**"Incorrect username or password"?** Clear what the browser filled in. If you have more than one copy of the project, `docker compose ls` shows the folder of the running one; use the passwords of that folder.

API docs: http://localhost:8000/docs.

Start-up order, everyday commands and troubleshooting: [docs/runbook/docker_compose.md](docs/runbook/docker_compose.md).

Backend on its own (needs a migrated database). Create the demo users once, as `claimpilot_owner` with the environment from `.env.migrate`:
```bash
uv run python -m backend.seed.seed_users
```
Then start the API with the environment from `.env` (docs at http://localhost:8000/docs):
```bash
uv run uvicorn backend.app.main:create_app --factory --port 8000
```

Frontend on its own, at http://localhost:5173 (backend running on port 8000; the dev server forwards `/api` to it):
```bash
cd frontend
npm ci
npm run dev
```

Load the clauses for document search (needs Ollama with `nomic-embed-text`, a migrated database and the environment from `.env.pipeline`; in Docker the `corpus` job does this):
```bash
uv run python -m pipelines ingest-corpus
```

Pipeline on its own (needs a migrated database and the pipeline role's `DATABASE_URL` and `DATA_DIR`):
```bash
uv run python -m pipelines run --input data/sample/bronze --run-date 2026-12-05
```

## 8. Tests and CI
Available now:
```bash
uv sync
uv run ruff check . && uv run ruff format --check .
uv run lint-imports
uv run pytest
```
Frontend checks:
```bash
cd frontend
npm ci
npm run lint && npm run typecheck && npm test && npm run build
```
Database tests (`tests/db/`, marker `db`) need a **disposable** PostgreSQL 16 + pgvector server and `psql`. They are skipped when `CLAIMPILOT_TEST_ADMIN_URL` is not set (CI sets `CLAIMPILOT_REQUIRE_DB_TESTS=1`, so there they fail instead of being skipped):
```bash
docker run -d --name claimpilot-testdb -e POSTGRES_PASSWORD=postgres -p 55432:5432 pgvector/pgvector:pg16
CLAIMPILOT_TEST_ADMIN_URL=postgresql://postgres:postgres@localhost:55432/postgres uv run pytest -v -m db
docker rm -f claimpilot-testdb
```
Docker smoke test (builds the images, starts the stack and checks login, `GET /claims`, capturing a claim and an idempotent pipeline re-run through nginx). Skip `make-env.sh` if the env files exist:
```bash
./infra/make-env.sh
./infra/smoke-test.sh
docker compose down -v
```

**CI** (`.github/workflows/ci.yml`) runs on every push, every PR into `main` and on demand. Four parallel jobs:

| Job | Checks |
|---|---|
| Python | `uv lock --check`, ruff lint + format, import contracts, all pytest suites against a pgvector service container (DB tests may not skip), backend coverage at least 60% (AC-09) |
| Frontend | ESLint, `tsc`, Vitest, production build |
| Secret scan | gitleaks 8.30.1 (checksum-verified release binary) over the full Git history (AC-14) |
| Docker | `make-env.sh` with throwaway secrets, then `infra/smoke-test.sh`: all three images built and the stack checked in real containers |

The workflow token is read-only, no repository secrets are used, and third-party actions are pinned to commit SHAs.

**API contract** (AC-10): `docs/api/openapi.json` is the committed copy of the API description, and a test fails if the code differs from it. After an intended change, run `UPDATE_OPENAPI=1 uv run pytest tests/api/test_openapi.py` (it needs the test database) and review the diff.

**Queue timing** (AC-05): `infra/bench/queue_timing.py`, see the [runbook](docs/runbook/docker_compose.md#queue-timing-ac-05). Results in [docs/evidence/ac05/](docs/evidence/ac05/README.md).

**Model benchmark B1** ([ADR-005](docs/adr/ADR-005-local-models.md)): `MACHINE="..." ./infra/bench/run-b1.sh` on a machine with Ollama. Results in [docs/evidence/b1/](docs/evidence/b1/README.md).

**Full stack on 8 GB** (AC-07): the manual **8 GB measurement** workflow starts everything on a real 8 GB runner, with Ollama, and measures time and memory.

**Embedding benchmark B2** ([ADR-005](docs/adr/ADR-005-local-models.md)): `MACHINE="..." ./infra/bench/run-b2.sh` on a machine with Ollama. Results in [docs/evidence/b2/](docs/evidence/b2/README.md).

**Document search evaluation** (AC-12, [ADR-013](docs/adr/ADR-013-separate-evaluations.md)): `ai/eval/rag_evaluation.py` sends 20 questions to the running application, and a person marks the answers. Steps in the [question guide](docs/testing/rag_question_guide.md#the-final-run).

**Agent evaluation** (AC-03, AC-13, [ADR-013](docs/adr/ADR-013-separate-evaluations.md)): `ai/eval/agent_evaluation.py` runs the agent on ten fixed claims in the running application, and a person marks its proposals. The commands are at the top of the file.

## 9. Deployment
Local only, with Docker Compose (section 7). There is no cloud deployment, because the project should work without a paid service.

**Rehearsal on commit `f882f6d`, from a clean clone**, 29 December 2026 ([evidence](docs/evidence/ac07/README.md)):

| | 8 GB machine, 2 processors, no graphics chip | MacBook Air M4, 16 GB |
|---|---:|---:|
| Clean clone to checked application (limit 30 minutes) | 206 s, including Ollama and the models | 44 s; Ollama, the models and the build steps of Docker were already there |
| Agent runs with a proposal | 10 of 10, 95 to 131 s | 2 of 2, 20 and 16 s |
| Chat questions answered | 4 of 4, the last three in 25 to 47 s | 2 of 2, 9 s each |
| Lowest free memory | 2,263 MB | not measured |

- **Automatic checks** on the same commit [passed](https://github.com/sadique786/ubi-ec27-17-claimpilot/actions/runs/52494467178): 859 Python and 211 frontend tests, images built, smoke test.
- **By hand on the Mac:** a new claim, a chat question, two agent runs, one approval, one rejection, saved photo details, the time targets on the Overview, a refused future loss date, a handler who is refused on the Approvals page, and the phone layout of the menu, queue, claim, new claim, chat and approvals.
- **Own target missed:** the 8 GB machine moved 108 MB to disk; the target was zero.

**Rehearsal before the redesign of the screens**, `5b5d272`, 28 December: 214 s on the 8 GB machine and 85 s on the Mac. The slowest of 965 queue requests on the Mac took 107 ms (limit 2 s). The backend has not changed since then.

**Earlier runs, on older versions:** `c3986b2` on the 8 GB machine (247 s; agent runs 238 to 329 s; 2 of 4 questions within the limit of that version, 90 s) and `68eb45d` on the Mac (76 s; agent runs 14 to 20 s). GitHub's 8 GB machine was more than twice as fast in the two newer runs, so the shorter times there are not an improvement of the application. Whether the present limit of 180 seconds for a question is enough on a slow machine is not measured.

After the start, check: `docker compose ps -a` (migrate, pipeline and corpus exited with 0), 10,000 claims in the queue, one answer in the wording chat, one agent run, and one decision as `teamlead1`.

## 10. RAG evaluation results
**First run, 27 December 2026.** 20 questions written by the candidate, on a MacBook Air M4 (16 GB) with local models.

- **AC-12 is satisfied:** at least 15 questions, at least 3 unanswerable, all of those declined (4 of 4).
- **The project's own target for complete answers failed:** 12 of 16, target 14. The assignment asks for the correctness to be reported and sets no pass mark.

| Measure | Result | Target |
|---|---:|---:|
| Unanswerable questions declined | 4 of 4 | 4 |
| Expected clause retrieved (hit rate) | 16 of 16 | 15 |
| Answers correct, marked by the candidate | **12 of 16** | 14 |
| Answers with only valid citations | 16 of 16 | 16 |

Example: "Is windscreen damage covered under third party only?" is answered with clause PW-D.4 as its source.

The four wrong answers cite the right clause but leave out required facts. Median time 5.3 s. Details in [docs/evidence/ac12/](docs/evidence/ac12/README.md).

## 11. Screenshots
From commit `f882f6d` with the full data set and the real model. Every screen at 1280 and 375 px, from an earlier version, is in [docs/evidence/m4/](docs/evidence/m4/README.md).

**Claims queue with filters**
![Claims queue filtered to complex claims](docs/screenshots/queue.png)

**The agent's proposal and the team leader's decision**
![Claim page with facts, policy, rule results, the agent's proposal, its clauses and steps, and the decision form](docs/screenshots/claim-with-proposal.png)

**After the approval**
![A referral approved by a team leader, with person, time and reason](docs/screenshots/claim-approved.png)

**Wording chat: an answer with its source, and a declined question**
![Wording chat](docs/screenshots/wording-chat.png)

**Overview with time targets, as on 1 December 2026**
![Overview](docs/screenshots/overview.png)

More: [approvals](docs/screenshots/approvals.png), [data quality](docs/screenshots/data-quality.png), [claim page on a phone](docs/screenshots/claim-phone.png).

## 12. Acknowledgements and AI assistance
**How AI was used.** Claude (Anthropic) was the main programmer in this project.

| Area | Claude | Sadique Ul Hussain |
|---|---|---|
| Design | Proposed options and wrote the ADRs | Reviewed and approved every design |
| Code and tests | Wrote most of it. Most commits name Claude as author or co-author | Reviewed the changes and merged every pull request |
| Business rules | Wrote them from the policy wording | Approved the design, wrote the 30 labels that test them, with a little AI help to understand the clauses ([details](docs/evidence/ac01/README.md)) |
| Policy wording, claims manual | First draft | Reviewed and edited |
| Chat evaluation | Wrote 40 tuning questions and the script | Wrote the 20 final questions, ran them, marked the answers |
| Agent evaluation | Wrote the script and chose the claims by fixed rules | Ran all three runs and set all marks, in the third with help of an AI tool |
| Documentation | First drafts, screenshots, diagrams | Reviewed and edited |

**Open-source software and models:** React, React Router and Vite (MIT), TypeScript (Apache 2.0), FastAPI, Pydantic, SQLAlchemy, Alembic, PyJWT and LangGraph (MIT), pandas and Uvicorn (BSD-3-Clause), pyarrow and bcrypt (Apache 2.0), psycopg (LGPL-3.0), PostgreSQL and pgvector (PostgreSQL License), nginx (BSD-2-Clause), Ollama (MIT), Qwen3 4B Instruct and nomic-embed-text (Apache 2.0).

## 13. Known limitations
- **Chat answers can leave out facts** of the cited clause: 12 of 16 were complete, the project's own target was 14. The full clause is shown under each answer.
- **The agent's next steps can be weak:** 6, 5 and 6 of 10 proposed actions were acceptable, the own target was 8 ([evidence](docs/evidence/ac03/README.md)). Cover, route and amount come from the rules, and a team leader decides.
- **Slow without a graphics chip:** on the 8 GB machine a question took from 24 seconds to more than 90, and an agent run from 1.5 to 5.5 minutes, depending on how fast the machine was that day.
- **One backend process, one agent run at a time.** A question during a run waits for the model and can end with an error after 180 seconds.
- **Synthetic data.** Routes and shares say nothing about real claims. All claims are past their time target today; the Overview screen can show an earlier time.
- **Photos:** only details are saved, and the server cannot check them. Adding works only on localhost or with HTTPS.
- **A session ends 30 minutes after sign-in, also during work.** There is no warning, and text that was not saved is lost. Extending it on activity would let a stolen token live longer.
- **For one computer:** no HTTPS, no limit on login attempts, and a page reload signs out.
- "Today" is the UTC date, so in India a loss of the same morning is refused until 05:30.

More detail: [implementation status](docs/progress/implementation_status.md).
