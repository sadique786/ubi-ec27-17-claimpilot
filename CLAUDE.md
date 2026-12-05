# ClaimPilot repository instructions

ClaimPilot: Motor Insurance Claims Intake & Triage. UsefulBI Engineering Challenge 2027, UBI-EC27-17. Candidate: Sadique Ul Hussain.

## Read before significant work
- `docs/progress/implementation_status.md`: what exists and what is only planned.
- `docs/requirements/`: requirements and traceability matrix.
- `docs/architecture/`: system overview, data flow, database design.
- `docs/adr/`: decisions in force. The ADR is the single authoritative copy of each decision.

## Architecture rules (approved blueprint rev 2.1)
- Modular monolith; one uv project. Package imports are checked by `.importlinter`: core imports nothing from the project; pipelines imports only core; ai imports no project package and no database library; backend is the only composition root.
- Alembic in `backend/migrations` is the only place DDL and grants are defined. Three DB roles: `claimpilot_owner` (migrate job only), `claimpilot_app` (FastAPI), `claimpilot_pipeline` (CLI). The backend must never run as owner or superuser.
- Rules live once in `core/`; the LLM is never authoritative. The agent only creates PENDING recommendations; every disposition needs team-leader approval and an audit row in the same transaction.
- No new services, frameworks, abstractions or dependencies without discussing them first.

## Working rules
1. Inspect before editing. One module at a time: concept, architecture, design, implementation, tests, review, docs.
2. Synthetic data only. Never commit secrets; only `*.example` env files are tracked.
3. Never claim tests passed unless they were run; record results in implementation_status.
4. Never commit or push without Sadique's explicit permission. Feature branches and PRs.
5. Keep docs in sync with the code in the same change.

## Commands
```bash
uv sync
uv run ruff check . && uv run ruff format --check .
uv run lint-imports
uv run pytest
```
