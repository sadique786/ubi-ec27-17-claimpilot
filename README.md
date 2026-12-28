# ClaimPilot: Motor Insurance Claims Intake & Triage

[![CI](https://github.com/sadique786/ubi-ec27-17-claimpilot/actions/workflows/ci.yml/badge.svg)](https://github.com/sadique786/ubi-ec27-17-claimpilot/actions/workflows/ci.yml)

> UsefulBI Pre-Onboarding Engineering Challenge 2027 · Assignment ID: `UBI-EC27-17` · Candidate: Sadique Ul Hussain

> **Status: under construction.** Milestone 1 (foundation and first working slice), Milestone 2 (policy wording, rules and data pipeline), Milestone 3 (backend API for claims and the dashboard) and Milestone 4 (screens for the queue, claims, overview and data quality) are done. Milestone 5 (document search with citations) and Milestone 6 (triage agent and approvals) are built; each missed one of the project's own quality targets ([search](docs/evidence/ac12/README.md), [agent](docs/evidence/ac03/README.md)). Sections marked *Planned* describe the approved design, not working software. Live progress: [docs/progress/implementation_status.md](docs/progress/implementation_status.md).

## 1. Overview
ClaimPilot helps a motor insurer's claims team take in first notice of loss (FNOL) reports, triage them with deterministic rules, ask questions about the policy wording with cited answers, and get an AI triage recommendation that only a team leader can approve. All data is synthetic.

## 2. Architecture
Modular monolith ([ADR-001](docs/adr/ADR-001-modular-monolith.md)); details in [docs/architecture/system_overview.md](docs/architecture/system_overview.md).

| Tier | Technology | Folder |
|---|---|---|
| Presentation | React + Vite + TypeScript | `frontend/` |
| Application | FastAPI, PostgreSQL | `backend/` |
| Data & AI | pandas + pyarrow, LLM via Ollama, pgvector, LangGraph | `pipelines/`, `core/`, `ai/` |
| DevOps | Docker, Docker Compose, GitHub Actions | `infra/`, `.github/workflows/` |

## 3. Features
- [x] FR-M01 – Seeded synthetic generator: 5,000 policies, 10,000 FNOL records, injected indicators
- [x] FR-M02 – Claims joined to policies with coverage-period checks
- [x] FR-M03 – Triage route (fast-track, standard, complex) and fraud indicator flags
- [x] FR-M04 – Claims queue dashboard with filters
- [ ] FR-M05 – RAG over the motor policy wording and claims manual, with citations (built; some answers leave out facts)
- [ ] FR-M06 – Claims triage agent: coverage check and next steps (built; some next steps are weak)
- [x] FR-M07 – Team-leader approval before routing or settlement offer (simulated)
- [x] FR-G01 – Claim photo placeholder: name, type, size, checksum and caption of a photo are saved; the photo itself is not uploaded
- [x] FR-G02 – SLA tracking per queue: overdue, due soon and decided in time. The synthetic claims end on 1 December 2026, so all of them are overdue today; the Overview screen can also show an earlier time
- [x] FR-G03 – Repairer suggestion: up to three of 24 invented repairers with the reasons, only for covered damage to the insured car. Advice only

## 4. Datasets
All data is synthetic, so no source URL, licence or download date applies. The seeded generator (version 1.0.0, seed 42) writes 5,000 policies and 10,000 FNOL records with documented, injected defects: `uv run python -m pipelines generate --out data/generated` ([details](docs/data-engineering/pipeline.md#synthetic-data-generator-fr-m01-ac-06)). A 50-policy, 100-claim sample is committed in `data/sample/bronze/`.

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
`make-env.sh` is needed once. App: http://localhost:8080 (`handler1` / `teamlead1`, passwords in `.env.migrate`). API docs: http://localhost:8000/docs.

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
*Planned.* Local Docker deployment, verified on a clean clone (AC-07).

## 10. RAG evaluation results
**First run, 27 December 2026.** 20 questions written by the candidate, on a MacBook Air M4 (16 GB) with local models.

- **AC-12 is satisfied:** at least 15 questions, at least 3 unanswerable, all of those declined (4 of 4).
- **The project's own target for complete answers failed:** 12 of 16, target 14.

| Measure | Result | Target |
|---|---:|---:|
| Unanswerable questions declined | 4 of 4 | 4 |
| Expected clause retrieved (hit rate) | 16 of 16 | 15 |
| Answers correct, marked by the candidate | **12 of 16** | 14 |
| Answers with only valid citations | 16 of 16 | 16 |

The four wrong answers cite the right clause but leave out required facts. Median time 5.3 s. Details in [docs/evidence/ac12/](docs/evidence/ac12/README.md).

## 11. Screenshots
Every screen at 1280 and 375 px is in [docs/evidence/m4/](docs/evidence/m4/README.md). The wording chat with real answers is in [docs/evidence/m5/](docs/evidence/m5/README.md). The approval screen follows in Milestone 6.

![Overview: live work per queue and status, and three charts of the last pipeline run](docs/evidence/m4/overview-1280.png)

## 12. Acknowledgements and AI assistance
Claude (Anthropic) is used as an architecture mentor, pair programmer and reviewer. Every design decision was reviewed and approved by the candidate, and is recorded in [docs/adr/](docs/adr/README.md). The policy wording and claims manual in `corpus/` were drafted with Claude, then reviewed and edited by the candidate. The candidate wrote the 30 coverage labels and made every decision, with a little AI help to understand the clauses ([details](docs/evidence/ac01/README.md)). Claude wrote the 40 tuning questions for document search. Details will be expanded before submission.

## 13. Known limitations
- Answers from document search can leave out facts of the cited clause (section 10). The full clause is shown under each answer.

To be filled from measured results; see [implementation status](docs/progress/implementation_status.md).
