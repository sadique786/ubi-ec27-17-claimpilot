# Architecture decision records

Each ADR is the single authoritative statement of its decision (D2). README, runbook and deck link here instead of restating it.

Status values: **Proposed** (agreed in the blueprint, file not written yet), **Accepted** (written, approved, in force), **Provisional** (waiting for a measurement), **Superseded**.

| ADR | Decision | Status | Written in |
|---|---|---|---|
| [ADR-001](ADR-001-modular-monolith.md) | Modular monolith in 4 containers + one-shot migrate job; native Ollama | Accepted | M1 |
| [ADR-002](ADR-002-application-stack.md) | React + Vite + TypeScript (beginner-level); FastAPI, Pydantic v2, sync SQLAlchemy 2, Alembic, psycopg 3, PyJWT, bcrypt; one uv project | Accepted | M1 |
| [ADR-003](ADR-003-local-medallion.md) | Local medallion: Bronze CSV/JSON, Silver Parquet, Gold in PostgreSQL only | Accepted | M1 |
| [ADR-004](ADR-004-pgvector.md) | pgvector in the same PostgreSQL; exact cosine search, one row per clause, no HNSW index (amendment 1) | Accepted | M1, M5.2 |
| [ADR-005](ADR-005-local-models.md) | Native Ollama; chat model qwen3 4B instruct, chosen from B1 (amendment 2); embedding model nomic-embed-text and eight retrieved clauses, chosen after B2 (amendment 3) | Accepted | M1.8, M5.2 |
| [ADR-006](ADR-006-triage-agent.md) | One LangGraph graph, 4 read-only look-ups as plain functions, 8 model calls / 10 minutes (amendment 1), code limits the actions and checks the reply | Accepted | M6.2 |
| [ADR-007](ADR-007-pure-rules.md) | Pure-Python core/ owns all rules; LLM never authoritative | Accepted | M2.4 |
| [ADR-008](ADR-008-route-and-disposition.md) | Preliminary route separated from approved disposition; what a decision does and the limit on offers (amendment 1) | Accepted | M2.4, M6.1 |
| [ADR-009](ADR-009-database-roles.md) | Three DB roles in one schema; column-level grants; isolated credentials | Accepted | M1.2 |
| [ADR-010](ADR-010-online-fnol.md) | Online FNOL calls pipelines.process_fnol in-process | Accepted | M2.5 |
| [ADR-011](ADR-011-no-protected-attributes.md) | No protected attributes in scoring | Accepted | M2.4 |
| [ADR-012](ADR-012-rag-grounding.md) | RAG grounding: clause chunks, a low similarity limit, citation and number checks after the model; 180 seconds (amendment 1) | Accepted | M5.3 |
| [ADR-013](ADR-013-separate-evaluations.md) | Three separate evaluations: rules, RAG, agent | Accepted | M5.5 |
| [ADR-014](ADR-014-public-claim-status.md) | One public endpoint for the status of a claim: three matching facts, five fields, a limit on attempts; no customer accounts | Accepted | After M6 |
