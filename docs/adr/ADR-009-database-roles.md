# ADR-009: Data ownership enforced by three database roles in one schema

- **Status:** Accepted
- **Date:** 2026-12-05
- **Decider:** Sadique Ul Hussain (blueprint revision 2.1; three roles decided 5 Dec; `.env.db` decided 5 Dec)

## Context

Two rules must hold even if application code has a bug: the pipeline must never overwrite a human decision (D3), and audit history must never change (AC-04, ER-F). In PostgreSQL only a table's owner (or a superuser) can ALTER it, change its owner or disable its triggers. If FastAPI connected as the owner, one bug or injection could alter tables or switch off the audit trigger.

## Decision

One database, one schema (`public`), three login roles, each with one job:

| Role | Used by | Can | Cannot |
|---|---|---|---|
| `claimpilot_owner` | One-shot `migrate` job only (Alembic + seed) | Owns every table, sequence and function; CREATE on schema `public` | Superuser, create roles or databases, replication, bypass RLS |
| `claimpilot_app` | FastAPI at runtime | Read what it serves; insert claims; update only the claims workflow columns; insert runs, steps, recommendations and photo details, then update only the result of a run and the decision on a recommendation; INSERT + SELECT on `audit_log` | Own anything, any DDL, DELETE or TRUNCATE, update audit or claims intake columns, `SET session_replication_role` |
| `claimpilot_pipeline` | Pipeline CLI | Write reference data and run logs; INSERT + SELECT on the claims **intake columns only** | Touch `users`, `audit_log`, `recommendations`, `claim_photos`, `repairers` or the agent tables; UPDATE or DELETE claims; any DDL |

- **Bootstrap** (`infra/postgres/init/01-roles.sh`, superuser, first start only, idempotent): creates the roles, `CREATE EXTENSION vector`, revokes database and schema privileges from PUBLIC, gives only the owner CREATE on `public`.
- **Everything else is Alembic** (ER-B): tables, constraints, indexes, grants and triggers. Each migration that creates a table writes that table's grants. `env.py` refuses to run as any role but `claimpilot_owner`, so every object is owned by it.
- **Audit is append-only twice over:** grants (the app has only INSERT and SELECT) and owner-owned `BEFORE UPDATE OR DELETE` row and `BEFORE TRUNCATE` statement triggers that reject changes from every role, including the owner. The trigger function is `SECURITY INVOKER`, has `search_path = pg_catalog, public` and no EXECUTE for PUBLIC.
- **Credentials are isolated per service:** `.env.db` (superuser + role passwords, `db` only), `.env.migrate` (owner DSN), `.env` (app DSN), `.env.pipeline` (pipeline DSN). All are git-ignored; each has a placeholder-only `.example`.
- **Gold holds no workflow status;** the queue is Gold JOIN `claims` (applies from M2).

## Alternatives rejected

- **Ownership by convention** (one role for everything): nothing stops a bug from writing a decision or editing audit.
- **Two roles, FastAPI as owner** (revision 2.1 first cut): the runtime could alter tables or disable the audit trigger.
- **Separate schemas per area:** search_path settings and qualified names everywhere for 14 tables; per-table and per-column grants give the same protection.
- **Running migrations at FastAPI startup:** forces the runtime to hold owner credentials.

## Consequences

- Three credentials, three grant blocks and a one-shot migrate job to maintain.
- Every grant is tested against a real PostgreSQL (`tests/db/`): forbidden actions must fail with SQLSTATE 42501, allowed ones must succeed, and the column-level grants must equal the column lists in the migration.
- The init script runs automatically only on an empty volume. Changed passwords need a manual re-run of the script (it is idempotent) or a fresh volume.
- The owner can still `DISABLE TRIGGER` on its own tables. That is accepted: the owner credential is used only by the migrate job and manual admin work, never by a long-running service.
