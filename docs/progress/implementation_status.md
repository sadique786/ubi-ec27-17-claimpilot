# Implementation status

Milestone and module progress. Requirement-level status lives in the [traceability matrix](../requirements/traceability_matrix.md).

Status values: **Planned → In progress → Implemented → Tested → Verified** (verified = checked against its acceptance criteria with evidence). Nothing is marked Tested unless the tests were actually run, and the run is recorded here.

## Milestone overview

| Milestone | Dates | Status |
|---|---|---|
| M0 Blueprint freeze | 5 Dec | Verified: blueprint rev 2.1 approved in writing by Sadique Ul Hussain, 5 Dec 2026 |
| M1 Foundation + thin slice | 6 to 9 Dec | In progress |
| M2 Wording, rules, pipeline | 10 to 13 Dec | Planned |
| M3 Backend + database | 14 to 16 Dec | Planned |
| M4 Frontend | 17 to 19 Dec | Planned |
| M5 RAG + evaluation | 20 to 22 Dec | Planned |
| M6 Agent + approval | 23 to 26 Dec | Planned |
| M7 Acceptance evidence | 27 to 28 Dec | Planned |
| M8 Docs + deck | 29 to 30 Dec | Planned |

## M1 modules

M1 exit criteria: CI green on a PR; `docker compose up` shows the slice (login → sample claims through Bronze → Silver → claims → `GET /claims` → queue page); benchmark B1 report in `docs/evidence/`.

| # | Module | Status | Evidence |
|---|---|---|---|
| M1.1 | Repository skeleton: folders, uv project, ruff/pytest/import-linter config, env examples, docs skeleton, ADR-001..004, traceability matrix | Tested | Local run 2026-12-05: ruff clean, 3/3 import contracts kept (and shown to break on deliberate violations), 18/18 pytest passed |
| M1.2 | Database: pgvector db, init script for 3 roles, Alembic baseline, migrate job, privilege tests | Planned | |
| M1.3 | Pipeline increment: sample claims Bronze → Silver → claims (no rules) | Planned | |
| M1.4 | Backend slice: settings, owner/superuser startup guard, JWT login, `GET /claims` | Planned | |
| M1.5 | Frontend slice: login and queue page | Planned | |
| M1.6 | Dockerfiles + compose (db, migrate, backend, frontend, pipeline) | Planned | |
| M1.7 | CI: ruff, ESLint, import-linter, pytest, gitleaks, migrations, Docker build | Planned | |
| M1.8 | Ollama setup doc, benchmark B1, 8 GB runner disk/minutes check | Planned | |

## Decisions made during M1

| Date | Decision | Approved by |
|---|---|---|
| 2026-12-05 | DB container credentials (superuser + three role passwords) live in a fourth git-ignored file, `.env.db`, read only by the `db` container. The blueprint said the db gets the superuser password but named no file. To be recorded in ADR-009 (M1.2). | Sadique Ul Hussain |

## Known gaps and open items

- GitHub repository not created yet (waiting for GitHub access). Nothing is committed yet.
- Q2 reviewer GitHub usernames and Q4 name spelling are still open (neither blocks M1).
