# Data flow and data ownership

> Source: approved blueprint revision 2.1 (approved by Sadique Ul Hussain on 5 Dec 2026). When design and code disagree, fix one of them in the same change.

Six flows move data through ClaimPilot. Batch data and single online claims share one transformation implementation, analytics and live workflow state live in separate tables with separate owners, and only the approval flow can change a claim's disposition. This section becomes docs/architecture/data_flow.md in M1.


## Data ownership and source of truth

| Data | Source of truth | Only writer | Readers | Notes |
|---|---|---|---|---|
| Bronze (data/bronze/) | Raw synthetic policies CSV, FNOL JSON. The JSON of an online claim is in audit_log instead (ADR-010, amendment 1) | Pipeline (batch) | Silver step | Never modified after write; one folder per run_date plus manifest |
| Silver (data/silver/) | Validated, typed, deduplicated, joined records | Pipeline | Gold step | Rebuilt per run; Parquet; checksummed in pipeline_runs |
| claims_triage_view (Gold, PostgreSQL only) | Gold read model: claim + policy context, coverage pre-check, preliminary route, indicators | Gold publish (batch or process_fnol) | GET /claims | Holds **no** workflow status |
| queue_metrics (Gold, PostgreSQL only) | Batch analytics per preliminary route, loss type and day, with as_of run | Gold publish | Dashboard charts | Labelled "as of run X" |
| policies, vehicles | Reference data | Pipeline (insert or update) | Everyone | Synthetic only |
| claims, intake columns | The FNOL as received | Pipeline (insert if absent) or FNOL API (insert) | Everyone | Facts are immutable after insert |
| triage_scores | Deterministic preliminary route, score, indicators, coverage pre-check, rules_version | process functions (batch or online) | Queue, agent tool | Recomputed identically on re-run |
| claims, workflow columns | Live status and approved disposition | Backend services only: `services/agent_runs.py` for the status during and after a run, `services/recommendations.py` for a decision | Queue, detail | Pipeline role has INSERT only on the intake columns and no UPDATE on claims |
| recommendations | AI proposal + human decision | `services/agent_runs.py` saves the proposal, `services/recommendations.py` the decision | Approval screen | The proposal columns cannot be changed (column grants). The agent has no access |
| audit_log | Who did what, when; for an online claim also the JSON as received | Backend services, in the same transaction as the change | Detail, audit checks | Insert-only (trigger) |
| agent_runs, agent_steps | Agent execution trace | `services/agent_runs.py`, each step in its own transaction as the agent reports it | `GET /agent-runs/{run_id}`, trace panel (M6.4) | Steps can only be added (grants). One RUNNING run per claim (partial unique index) |
| chunks | `corpus/*.md`: one row per clause, with metadata and embedding | Corpus ingestion (`ingest-corpus`) | retrieve function (/chat and search_wording) | Keyed by (doc_id, clause_id, chunk_no). Only new or changed clauses are embedded; clauses removed from the files are deleted |
| pipeline_runs, dq_results | Lineage and DQ results | Pipeline | DQ panel, run history | One row per run and per check |

## How the API combines Gold with live state

GET /claims runs one SQL query: claims_triage_view JOIN claims on claim_id. Analytical columns come from Gold; status and disposition always come from the workflow columns on claims, so an approval shows in the queue immediately without touching Gold. Live workload counts (open claims per disposition) come from a SQL aggregate over claims (GET /metrics/workload); batch charts come from queue_metrics with their as-of time. Nothing is copied between the two.

## Batch consistency (ER-E)

1. **Run identity.** Every run gets a run_id (UUID) and a params_hash (SHA-256 of the sorted parameters). Partitions are keyed by run_date and params_hash, so the same parameters always target the same partition.
1. **Determinism.** The generator uses one seeded random generator; outputs are written with sorted rows and fixed column order, and each file's SHA-256 is stored in the run manifest. AC-06 compares manifests of two runs.
1. **Idempotency.** Re-running with the same parameters overwrites the same Bronze and Silver partition and upserts by natural key in PostgreSQL; claims are inserted only if absent (ON CONFLICT DO NOTHING) with the workflow columns at their defaults, and the pipeline role has no right to update them.
1. **Transactional publish.** Bronze and Silver files are written and checksummed first. One PostgreSQL transaction then stores the reference data and new claims, computes the Gold rows for every stored claim, checks that each claim has one route, and sets the pipeline_runs status to PUBLISHED. If that transaction fails, PostgreSQL is unchanged and the run is marked FAILED; its files stay under its run_id but are never read as current. The transaction covers PostgreSQL only; no atomicity across files and PostgreSQL is claimed.
1. **Online claims.** process_fnol runs the same Silver and Gold functions for one claim inside the API transaction. That transaction saves four rows or none: claims, triage_scores, claims_triage_view and audit_log. The next batch recomputes that claim to an identical Gold row, which the test for ER-A checks.
## DQ checks (rubric needs 5 or more)

| # | Check | Layer | Source |
|---|---|---|---|
| 1 | Loss date within policy period, else flagged | Silver | 6.4 [M] |
| 2 | Policy number exists | Silver | 6.4 [M] |
| 3 | Vehicle registration format valid | Silver | 6.4 [M] |
| 4 | claim_id unique, no duplicate FNOL | Silver | [R] |
| 5 | estimated_amount above 0 and below a sanity cap | Silver | [R] |
| 6 | loss_date not in the future and not after reported_at | Silver | [R] |
| 7 | Every claim has exactly one preliminary route | Gold | AC-02 [R] |

Checks 1 to 6 have severity WARN: the claim is kept and the problem is recorded. Check 7 has severity BLOCK: if it fails, nothing is published. Results go to dq_results (run_id, check, layer, severity, passed, checked_count, failed_count, sample IDs) and the DQ panel (M4). Lineage: every Gold row carries run_id, and the run's checksums name its source files; pipeline_runs stores parameters, timings, row counts per layer and status.
