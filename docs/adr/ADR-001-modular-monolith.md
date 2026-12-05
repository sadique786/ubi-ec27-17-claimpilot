# ADR-001: Modular monolith in four containers, with a one-shot migrate job and native Ollama

- **Status:** Accepted
- **Date:** 2026-12-05
- **Decider:** Sadique Ul Hussain (blueprint revision 2.1)

## Context

The assignment (6.7) requires a Dockerfile per service and a compose file that starts PostgreSQL with pgvector, the backend, the frontend and a pipeline runner. ClaimPilot is built by one developer in about four weeks and must run on an 8 GB laptop (AC-07). The RAG chain and the agent need the backend's authentication, services and transactions.

On Apple Silicon, Docker containers cannot use the Metal GPU, so an LLM inside Docker runs CPU-only and the model must also fit inside the Docker VM's memory.

## Decision

- One **modular monolith** backend (FastAPI) that hosts RAG and the agent in-process as Python modules from `ai/`.
- Compose runs **four containers**: `db` (PostgreSQL 16 + pgvector), `backend`, `frontend`, and `pipeline` (a one-shot CLI that runs and exits), plus a **one-shot `migrate` job** that runs Alembic and the seed script as `claimpilot_owner` and exits before `backend` and `pipeline` start.
- **Ollama runs natively** on the host as a README prerequisite. The backend and pipeline reach it at `OLLAMA_BASE_URL=http://host.docker.internal:11434`; `extra_hosts: host-gateway` makes that name work on Linux too.

## Alternatives rejected

- **Microservices per domain** (claims, RAG, agent): more network hops, deployments and failure modes, with no requirement that needs independent scaling.
- **A separate AI service:** it would need its own auth and a way back into backend transactions.
- **Ollama in Docker:** CPU-only on Apple Silicon and the model would sit inside the Docker VM's memory budget.

## Consequences

- Fewer deployment boundaries, so module boundaries must be enforced in code: import-linter contracts (ER-D) and database roles (ADR-009).
- One extra install step (Ollama) outside Docker, documented in `docs/runbook/ollama_setup_macos.md`.
- Running migrations in a separate job means the backend never needs owner credentials (see ADR-009).
