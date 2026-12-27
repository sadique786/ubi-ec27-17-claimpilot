# System overview

> Source: approved blueprint revision 2.1 (approved by Sadique Ul Hussain on 5 Dec 2026). When design and code disagree, fix one of them in the same change.

ClaimPilot runs as four containers: frontend, backend, a one-shot pipeline runner, and PostgreSQL with pgvector, plus two more one-shot jobs: migrate applies Alembic migrations with the owner credentials and exits before the backend starts, and corpus loads the policy wording and the claims manual for document search. The corpus job runs the pipeline's image and is separate, so claims load even when Ollama is not running. Ollama runs natively on the host as a README prerequisite (revision 2.1), and the backend reaches it at OLLAMA_BASE_URL. The RAG chain and the agent live inside the backend process as Python modules from ai/, not as separate services, because they need the backend's auth, services and transactions and nothing gains from a network hop. [R]

## Deployment view

```mermaid
flowchart LR
    user([Handler / Team leader<br/>browser])
    subgraph host[Developer machine]
        ollama[Ollama, native<br/>chat + embedding models]
        subgraph compose[docker compose]
            fe[frontend<br/>React + Vite + TS, nginx]
            be[backend<br/>FastAPI + ai/ + pipelines/ + core/]
            mig[[migrate<br/>one-shot: Alembic + seed]]
            pipe[[pipeline<br/>one-shot CLI]]
            corp[[corpus<br/>one-shot: embeds the clauses]]
            db[(db<br/>PostgreSQL 16 + pgvector)]
        end
        files[(data/<br/>Bronze CSV/JSON, Silver Parquet)]
    end
    user --> fe --> be
    be -- claimpilot_app --> db
    mig -- claimpilot_owner --> db
    pipe -- claimpilot_pipeline --> db
    pipe --> files
    be -- OLLAMA_BASE_URL --> ollama
    corp -- claimpilot_pipeline --> db
    corp -- embeddings --> ollama
```

`[[ ]]` marks one-shot containers: they run, finish and exit. `migrate` must finish successfully before `backend`, `pipeline` and `corpus` start. Nothing waits for `corpus`.

## Code dependency view (ER-D)

```mermaid
flowchart TD
    backend --> core
    backend --> pipelines
    backend --> ai
    pipelines --> core
    ai -. "plain functions passed in at startup" .-> backend
```

Arrows mean "may import". `core` imports nothing from the project; `ai` imports nothing from the project and no database library. These rules are enforced by [`.importlinter`](../../.importlinter) and checked in CI.

## Component responsibilities

| Component | Owns | Must not | Talks to |
|---|---|---|---|
| Frontend (frontend/) | Screens, routing, login, form validation, role-aware navigation, charts, loading/empty/error states | Decide permissions (hiding a button is cosmetic; the server enforces) | Backend REST only; base URL from VITE_API_BASE_URL |
| Backend API (backend/app/api) | Routers per domain, Pydantic schemas, auth dependencies, error schema, request ID, pagination | Hold business logic | Services |
| Backend services (backend/app/services) | Online workflows: FNOL intake, queue queries, agent-run orchestration, recommendation lifecycle, approval transactions, audit writes, workload metrics | Call the LLM directly; reimplement rules or transforms | Repositories, core/, pipelines/, ai/ |
| services/agent_runs.py | Starts a run, works on one run after the other in a background thread, saves steps, proposal or failure, each status change with its audit row; ends interrupted runs at start-up | Decide on a proposal, or take the route or amount from the model | ai/agent, agent_tools.py, SQLAlchemy models |
| services/recommendations.py | Only writer of a decision: approve, override, reject, with audit in the same transaction | Be reachable by the agent | SQLAlchemy models, core/ |
| Database layer (backend/app/db + migrations) | SQLAlchemy models, repositories, Alembic (single DDL owner), DB roles | Be imported by ai/ or pipelines/ | PostgreSQL |
| Pipeline runner (pipelines/ CLI) | Batch: generate, Bronze, Silver, Gold, DQ, run log, transactional Gold publish, corpus ingestion | Update workflow, recommendation or audit tables (no DB grant) | data/, PostgreSQL (pipeline role), Ollama embeddings, core/ |
| pipelines/ library functions | process_fnol() and build_gold(): the same transforms the batch uses | Know about HTTP or users | core/ |
| core/ | Coverage decision with clause IDs, triage score and preliminary route, fraud indicators, registration and field validators, excess calculation, highest offer, actions the agent may propose | Any I/O, clock reads, DB, HTTP or LLM | Nothing |
| RAG (ai/rag) | Prompt, reply form, similarity limit, citation and number checks, refusal (ADR-012) | Touch the database: the backend passes the clause search in as a plain function | Search function, Ollama |
| Agent orchestrator (ai/agent) | LangGraph state, tool-selection loop, call limit, deadline, tool errors, checks on the reply, steps of the trace (ADR-006) | Hold a DB session, approve, write anything | Look-ups passed in by the backend, Ollama |
| Human approval workflow | Approval matrix, role check, row lock, disposition change, audit, all in one transaction | Accept calls from ai/ | services/recommendations.py |
| Infrastructure (infra/, .github/) | Dockerfiles, compose, .env.example, CI, DB roles bootstrap, seed users | Contain secrets | All |

Frontend modules and choices: [frontend.md](frontend.md).

## Composition root

The backend is the only composition root. For each run it builds the agent's four look-ups for one claim (backend/app/agent_tools.py, read-only transactions), and for each question the clause search, and passes them into ai/ as plain functions. There are no interface classes and no DI framework; tests pass fake functions instead. The agent reports each step from LangGraph's event stream to the backend, which saves it to agent_steps at once.

## One backend process

The background thread for the agent lives in the backend process. The image starts one process, and that is a condition: at start-up the backend ends every run that is still RUNNING, because nothing can be working on it. A second process would end the runs of the first. This keeps a job queue out of the stack (ADR-006).
