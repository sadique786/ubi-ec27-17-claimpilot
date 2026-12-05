# Database design

> Source: approved blueprint revision 2.1 (approved by Sadique Ul Hussain on 5 Dec 2026). When design and code disagree, fix one of them in the same change.

One PostgreSQL 16 database, one schema (public) with 14 tables, and three login roles, each with one job. Alembic in backend/migrations is the only place DDL and grants are defined (ER-B); the infra init script only creates the three roles and the pgvector extension. Gold exists only here, as the tables claims_triage_view and queue_metrics; there is no Gold Parquet copy.

## Implementation status and where things live

- **Bootstrap:** `infra/postgres/init/01-roles.sh` (roles, pgvector, database and schema privileges). Superuser, first start only, idempotent.
- **Migrations:** `backend/migrations/versions/`, hand-written SQL, run only as `claimpilot_owner` (`env.py` enforces it): `uv run alembic -c backend/alembic.ini upgrade head`.
- **Built so far (M1.2, migration `0001`):** users, policies, vehicles, claims, pipeline_runs, audit_log, their grants and the audit triggers. Each later module adds its tables in its own migration (decided 5 Dec 2026): triage_scores, claims_triage_view, queue_metrics, dq_results (M2); recommendations, agent_runs, agent_steps and `claims.decided_recommendation_id` (M6); chunks (M5, after benchmark B2 fixes the vector dimension).
- **Tests:** `tests/db/` against a real PostgreSQL 16 + pgvector.

## Roles and grants

**claimpilot_owner** owns every object and is used only by the one-shot migrate job (Alembic and the seed script); FastAPI never connects with it. **claimpilot_app** is FastAPI's runtime role: it owns nothing, so it cannot alter tables, change ownership or disable triggers; it can append to audit_log but never update or delete it; and it may update only the workflow columns of claims. **claimpilot_pipeline** has INSERT only on the intake columns of claims (column-level grant, used with ON CONFLICT DO NOTHING); SELECT, INSERT and UPDATE on policies, vehicles, triage_scores and pipeline_runs; DELETE as well only on claims_triage_view, queue_metrics and chunks, which are rebuilt or pruned per run; SELECT and INSERT on dq_results; and no access to users, recommendations, audit_log, agent_runs or agent_steps. audit_log also has triggers that reject UPDATE, DELETE and TRUNCATE for every role. The full grant table, trigger settings and privilege tests are below, under "Least-privilege grants".

## Tables

| Table | Key columns | Keys and constraints | Indexes |
|---|---|---|---|
| users [M] | id, username, password_hash, role, is_active, created_at | PK id; UNIQUE username; CHECK role IN ('handler','team_leader') | username |
| policies [M] | policy_no, start_date, end_date, cover_type, compulsory_excess, voluntary_excess, young_driver_excess, driver_age | PK policy_no; CHECK end_date > start_date; CHECK cover_type IN ('TPO','TPFT','COMP'); CHECK excesses >= 0 | cover_type |
| vehicles [M] | id, policy_no, registration, make, model, year, value | PK id; FK policy_no → policies; UNIQUE registration; CHECK value > 0 | policy_no |
| claims [M] (intake + workflow) | claim_id, policy_no, loss_date, reported_at, loss_type, description, estimated_amount, injuries, third_party, police_report_no, source, run_id, created_at; workflow: status (default 'NEW'), disposition, settlement_offer_amount, decided_recommendation_id, updated_by, updated_at, version | PK claim_id; policy_no nullable FK → policies (orphans kept and flagged by DQ); CHECK estimated_amount >= 0; CHECK loss_type IN (...); CHECK source IN ('batch','api'); CHECK status IN ('NEW','UNDER_TRIAGE','AWAITING_APPROVAL','DISPOSITIONED','INFO_REQUESTED'); CHECK disposition IN ('FAST_TRACK','STANDARD','COMPLEX','SIU_REFERRAL') or NULL, and only when DISPOSITIONED; FK decided_recommendation_id → recommendations, updated_by → users | policy_no, loss_date, loss_type, status |
| triage_scores [M] | claim_id, preliminary_route, score, indicators JSONB, coverage_result, coverage_clause_ids TEXT[], excess_applicable, rules_version, run_id, computed_at | PK claim_id (exactly one route, AC-02); FK → claims; CHECK preliminary_route IN ('FAST_TRACK','STANDARD','COMPLEX'); CHECK coverage_result IN ('COVERED','NOT_COVERED','REFER') | preliminary_route |
| recommendations [M] | id, claim_id, agent_run_id, action, proposed_route, proposed_amount, coverage_statement, coverage_result, citations JSONB, next_steps JSONB, rules_conflict, status, final_action, final_route, decided_by, decided_at, decision_reason, created_at | PK id; FK claim_id, agent_run_id (UNIQUE), decided_by; CHECK action IN ('CONFIRM_ROUTE','CHANGE_ROUTE','REFER_SIU','SETTLEMENT_OFFER','REQUEST_INFO'); CHECK status IN ('PENDING','APPROVED','OVERRIDDEN','REJECTED','SUPERSEDED'); CHECK decision_reason IS NOT NULL when REJECTED or OVERRIDDEN; partial UNIQUE (claim_id) WHERE status = 'PENDING' | (status, created_at), claim_id |
| audit_log [M] | id, occurred_at, actor_id, actor_type, action, entity_type, entity_id, before JSONB, after JSONB, request_id | PK id; FK actor_id → users (NULL only for actor_type 'system'); triggers reject UPDATE, DELETE and TRUNCATE | (entity_type, entity_id), occurred_at |
| agent_runs | id, claim_id, started_by, status, model_name, step_count, started_at, ended_at, error | PK id; FK claim_id, started_by; CHECK status IN ('RUNNING','COMPLETED','FAILED','TIMED_OUT','STEP_LIMIT') | claim_id |
| agent_steps | id, run_id, step_no, kind, tool_name, input JSONB, output JSONB, latency_ms, error | PK id; FK run_id; UNIQUE (run_id, step_no) | run_id |
| claims_triage_view [M] (Gold) | claim_id, policy and vehicle context, coverage_result, preliminary_route, score, indicator flags, loss_type, cover_type, sla_due_at, run_id, published_at | PK claim_id; no FK (published read model, rebuilt by runs) | preliminary_route, loss_type, cover_type, sla_due_at |
| queue_metrics [M] (Gold) | metric_date, preliminary_route, loss_type, claim_count, avg_estimate, indicator_rate, run_id | PK (metric_date, preliminary_route, loss_type) | — |
| pipeline_runs | run_id, params JSONB, params_hash, started_at, ended_at, rows_bronze, rows_silver, rows_gold, checksums JSONB, status | PK run_id; CHECK status IN ('RUNNING','PUBLISHED','FAILED') | params_hash |
| dq_results | id, run_id, check_name, layer, passed, failed_count, sample_ids JSONB | PK id; FK run_id; UNIQUE (run_id, check_name) | run_id |
| chunks | id, doc_id, doc_title, section, clause_id, chunk_no, cover_types TEXT[], content, content_sha256, embedding vector(768) | PK id; UNIQUE (doc_id, clause_id, chunk_no) | HNSW (embedding vector_cosine_ops); doc_id |

## Entity relationships

policies 1–N vehicles · policies 1–N claims · claims 1–1 triage_scores · claims 1–1 claims_triage_view · claims 1–N agent_runs · agent_runs 1–N agent_steps · agent_runs 1–1 recommendations · claims N–1 recommendations (decided_recommendation_id: the one that set the disposition) · users 1–N recommendations (decided_by) · users 1–N audit_log · pipeline_runs 1–N dq_results. The runbook ER diagram is generated from the migrated schema so it always matches the code.

Volumes are small (5,000 policies, 10,000 claims, a few hundred chunks), so all queries stay on indexes and the AC-05 two-second budget has ample room; it will still be measured, not assumed.


## Least-privilege grants (decided 5 Dec 2026)

| Role | Used by | Granted | Never granted |
|---|---|---|---|
| claimpilot_owner | Only the one-shot migrate job (Alembic upgrade and seed script) and manual admin work. FastAPI never connects with it | Owns every ClaimPilot table, sequence and function; LOGIN, NOSUPERUSER, NOCREATEDB, NOCREATEROLE, NOREPLICATION, NOBYPASSRLS | Superuser, role creation, other databases |
| claimpilot_app | FastAPI at runtime | CONNECT; USAGE on schema public and needed sequences; SELECT on the tables it reads; INSERT on claims and UPDATE only on the claims workflow columns (status, disposition, settlement_offer_amount, decided_recommendation_id, updated_by, updated_at, version); INSERT, UPDATE on triage_scores and claims_triage_view (one online FNOL claim), recommendations, agent_runs; INSERT on agent_steps; INSERT and SELECT only on audit_log; SELECT only on users, policies, vehicles, queue_metrics, pipeline_runs, dq_results, chunks | Ownership of anything; any DDL (CREATE, ALTER, DROP); DELETE or TRUNCATE on any table; UPDATE on audit_log or on claims intake columns; TRIGGER and REFERENCES privileges; SET on session_replication_role; CREATE on schema public |
| claimpilot_pipeline | Pipeline CLI only | CONNECT, USAGE on schema public and needed sequences; SELECT, INSERT, UPDATE on policies, vehicles, triage_scores, pipeline_runs; SELECT and INSERT only on the claims intake columns; SELECT, INSERT, UPDATE, DELETE on claims_triage_view, queue_metrics and chunks (rebuilt or pruned per run); SELECT and INSERT on dq_results | Any access to users, recommendations, audit_log, agent_runs, agent_steps; UPDATE or DELETE on claims; TRUNCATE; any DDL |

**Why three roles.** Revision 2.1 first cut the roles to two, which left FastAPI running as the owner. Sadique chose on 5 Dec to separate ownership from runtime access. Keeping exactly two roles would then have forced the pipeline to share the app role, losing the database-enforced rule that the pipeline never touches decisions (D3). So there are three roles, each with one job. The cost is one more credential and one more grant block in the migrations.

**How the protections hold:**

- **The app cannot alter structure or disable triggers.** In PostgreSQL only a table's owner (or a superuser) can ALTER a table, change its owner or DISABLE TRIGGER. claimpilot_app owns nothing. The other way to skip triggers, `SET session_replication_role = replica`, needs a superuser or an explicit grant on that parameter, and the app gets neither.
- **Audit is append-only for the app.** It has only INSERT and SELECT on audit_log. As a second guard, a BEFORE UPDATE OR DELETE row trigger and a BEFORE TRUNCATE statement trigger reject any change, even from the owner during normal operation.
- **Trigger functions are owned by claimpilot_owner.** They are SECURITY INVOKER, because they only raise an error and need no extra rights, with a fixed `search_path = pg_catalog, public` and EXECUTE revoked from PUBLIC. Audit rows are written by the services in the same transaction as the change, so no SECURITY DEFINER function is needed.
- **Migration credentials are isolated.** Each compose service gets only its own env file. db gets .env.db (PostgreSQL superuser password and the three role passwords), used once by the init script to create the three roles and pgvector; no other service receives it (file name decided by Sadique on 5 Dec 2026). migrate gets .env.migrate (owner DSN), backend gets .env (app DSN) and pipeline gets .env.pipeline (pipeline DSN). All four are git-ignored, each has a dummy .example, and CI uses generated passwords. The backend checks `current_user` at startup and refuses to start if it is claimpilot_owner or a superuser.
**CI privilege tests** (tests/api/test_db_privileges.py, against a real migrated PostgreSQL). Connected as claimpilot_app, each of these must fail: ALTER TABLE, CREATE TABLE, DROP, ALTER ... OWNER TO, ALTER TABLE audit_log DISABLE TRIGGER, SET session_replication_role, UPDATE, DELETE and TRUNCATE on audit_log, DELETE on claims, and UPDATE of a claims intake column. Allowed actions are tested too. Connected as claimpilot_pipeline, every forbidden table and column is tried. Connected as the owner, UPDATE on audit_log still fails because of the trigger. A config test checks that the backend service's resolved compose environment contains no owner DSN.
