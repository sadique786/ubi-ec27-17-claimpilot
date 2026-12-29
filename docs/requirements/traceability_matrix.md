# Requirements traceability matrix

> Source: approved blueprint revision 2.1 (approved by Sadique Ul Hussain on 5 Dec 2026). This file is the in-repo copy; when design and code disagree, fix one of them in the same change.

Status values: **Planned → In progress → Implemented → Tested → Verified**. A status moves only when evidence exists (a test run, a CI log, an evidence file). **Partial** means: built and tested, and the acceptance criteria of the assignment are met, but a quality target that the project set itself was missed. **Deferred** means: an optional feature, left out of this submission by decision. Milestone-level progress lives in [implementation_status.md](../progress/implementation_status.md).

| ID | What must be true | Owning component | How we verify it | Milestone | Status |
|---|---|---|---|---|---|
| FR-M01 | 5,000 policies, 10,000 FNOL, seeded, indicators injected | pipelines/generate | Row-count test; checksum test (AC-06) | M2 | Tested |
| FR-M02 | Claims joined to policies, period checked | pipelines/silver + core/coverage | Boundary-date unit tests; DQ results | M2 | Tested |
| FR-M03 | One preliminary route per claim + fraud indicators | core/triage, core/indicators → triage_scores | Unit test per rule; AC-02 query | M2 | Tested |
| FR-M04 | Queue dashboard with filters | GET /claims (Gold joined to live workflow) + Queue screen | API and component tests; AC-05 timing; [screenshots](../evidence/m4/README.md) | M3, M4 | Tested |
| FR-M05 | RAG over student-written wording and manual | corpus/ + pipelines/ingest + ai/rag | Ingestion tests; RAG evaluation (AC-12) | M5 | **Partial**: four answers of run 1 left out required facts |
| FR-M06 | Agent gives coverage check + next steps | ai/agent + backend/app/agent_tools.py + services/agent_runs.py + core/actions.py | tests/unit/ai/test_agent.py (scripted model), tests/api/test_agent_tools.py, tests/api/test_agent_runs.py; [agent evaluation](../evidence/ac03/README.md) | M6 | **Partial**: four of ten proposed actions were marked wrong in the last run |
| FR-M07 | Team-leader approval before any disposition or settlement | services/recommendations.py + core/settlement.py + DecisionForm and Approvals screen | tests/api/test_recommendations.py: 401, 403 and every action; audit SQL test; frontend/src/pages/Agent.test.tsx | M6 | Tested |
| 6.4 DQ | 5+ DQ checks persisted and visible | pipelines/quality + Data quality screen | Test per check; component tests; [screenshot](../evidence/m4/data-quality-1280.png) | M2, M4 | Tested |
| AC-01 | Coverage correct on 30 labels, at least 27 | core/coverage (rules evaluation only) | Accuracy + confusion matrix vs Sadique's labels | M2 (first), M7 (final) | Tested |
| AC-02 | 100% of claims have exactly 1 route; distribution reported | core/triage + PK on triage_scores | SQL test + distribution in run report | M2 | Tested |
| AC-03 | Every coverage statement cites a valid clause (10-run sample) | Checks on the reply (ai/agent/checks.py) | [Agent evaluation report](../evidence/ac03/README.md), three runs through the running app on the Mac: 10 of 10 each. The project's own target for acceptable actions is a separate line in the report: 6, 5 and 6 of 10, target 8, failed | M6 | Tested |
| AC-04 | SIU needs approver: 403 for others; 100% audit coverage | require_role + services/recommendations.py + services/agent_runs.py | API test; audit completeness SQL | M6 | Tested (every decision, and every start and end of a run) |
| AC-05 | Queue filters under 2 s | Gold indexes + paginated query | [Timing logs](../evidence/ac05/README.md): 107 ms at most on the Mac with Docker (`5b5d272`). The time-target filter: 53 ms at most. The backend has not changed since then | M3, M7 | Tested at `5b5d272` |
| AC-06 | Same seed and inputs give identical outputs | pipelines/generate | CI SHA-256 comparison of two runs | M2 | Tested |
| AC-07 | Clean clone to running stack, 8 GB laptop, 30 min | infra/ + README | [Full runs at `f882f6d`](../evidence/ac07/README.md): 206 s on a real 8 GB machine (a server, not a laptop), 44 s on the Mac. The runs at `5b5d272` before: 214 s and 85 s | M1 (first), M7 (final) | Tested at `f882f6d` |
| AC-08 | CI lint + tests on every push and PR, green at the end | .github/workflows/ci.yml | Actions history; green on `5b5d272` (run 52339933612), `dd09a90` (run 52356940561), `7c9a27e` (run 52365214335), `f882f6d` (run 52494467178) and `a98e837` (run 52541986072). The technical runbook names the run of the submitted commit | M1 onward | Tested |
| AC-09 | Backend line coverage at least 60% | tests/ | pytest-cov in CI (gate in ci.yml from M1.7): 98%, run 52541986072 on `a98e837` | M3 onward | Tested |
| AC-10 | Swagger lists every endpoint with schemas | Routers + Pydantic models | OpenAPI snapshot test ([openapi.json](../api/openapi.json)) | M3 | Tested |
| AC-11 | 401 unauthenticated, 403 wrong role | Auth dependencies | Default-deny route test + role matrix | M3, M6.1 (approval endpoints) | Tested |
| AC-12 | 15+ questions, 3+ unanswerable, all declined | ai/eval | [RAG evaluation report](../evidence/ac12/README.md), run 1: 20 questions, 4 unanswerable, 4 of 4 declined. The project's own target for correct answers is a separate line in the report: 12 of 16, target 14, failed | M5 | Tested |
| AC-13 | Each agent run stores a viewable trace | LangGraph event stream saved by services/agent_runs.py → agent_runs/agent_steps, GET /agent-runs/{run_id} + AgentRunView on the claim and chat screens | tests/api/test_agent_runs.py, frontend/src/pages/Agent.test.tsx; demo | M6 | Tested |
| AC-14 | No secrets in Git history | .gitignore, gitleaks | Full-history scan in CI: 66 commits, no leaks, run 52541986072 on `a98e837` | M1 onward | Tested |
| NFR-1 | No protected attributes in scoring | core/triage, core/indicators | Test: score unchanged when driver_age varies | M2 | Tested |
| NFR-2 | JSON logs with request ID; consistent error schema | Backend middleware + handler | Log and error-shape tests | M3 | Tested |
| NFR-3 | Env-based config; API URL from env | Settings classes; frontend calls same-origin /api, optional VITE_API_BASE_URL | Startup validation test | M1 | Tested |
| NFR-4 | Responsive at 375 and 1280 px; loading/empty/error states | frontend/ | Component tests; [screenshots](../evidence/m4/README.md) at both widths, [chat](../evidence/m5/README.md) included. After M6, the phone layout was [seen on the Mac](../evidence/ac07/README.md#mac-clean-clone) at 492 px; the redesigned screens were [seen there](../evidence/ac07/README.md#mac-clean-clone-f882f6d) at about 490 px | M4 | Tested |
| NFR-5 | Business impact measured or labelled as estimate | Deck, README | Compared with the evidence files on 29 December 2026: the README states only measured results; the deck labels its one time saving as an illustrative estimate, with its assumptions | M8 | Tested |
| ER-A | One transformation implementation, two hosts | pipelines.process_fnol | Batch vs FNOL Gold row hash equal; claim sent through the API, then a batch run | M2 | Tested |
| ER-B | Alembic owns all DDL | backend/migrations | Migrate empty DB to head in CI: run 52541986072 on `a98e837` | M1 onward | Tested |
| ER-C | Agent has no DB write path | ai/ takes plain functions; agent_tools.py + services/agent_runs.py | Import contract; read-only transactions; tests/api/test_agent_tools.py: a whole run changes nothing | M6 | Tested (the services save the proposal; the agent only returns it) |
| ER-D | No circular imports between the packages | import-linter contracts | CI step: 3 contracts kept, run 52541986072 on `a98e837` | M1 onward | Tested |
| ER-E | Idempotent, checksummed files; transactional PostgreSQL publish | pipelines/publish | Double-run and failure-injection tests | M2 | Tested |
| ER-F | Security controls on every protected route and in the database (runtime role cannot alter schema, disable triggers or change audit history) | backend security | Security test suite + DB privilege tests + startup role check | M3, M6.1 (approval endpoints) | Tested |
| ER-G | Untrusted context, citation verification | ai/rag | `test_rag_answer.py`: orders in a question or clause, made-up clause, invalid citation, invented number, unusable reply | M5 | Tested |
| ER-H | Rules eval separate from LLM eval | ai/eval, tests/acceptance | Three separate reports (ADR-013): [rules](../evidence/ac01/README.md), [document search](../evidence/ac12/README.md), [agent](../evidence/ac03/README.md) | M5 to M7 | Tested |
| FR-G02 | SLA tracking per queue | db/queries/sla.py, `GET /metrics/sla`, filter `sla` of the queue, TimeTargets.tsx | `test_sla.py`, `test_sla_full_data_set.py`, frontend tests | After M6 | Tested |
| FR-G01 | Claim photo placeholder, metadata only | Migration `0006`, api/photos.py, services/photos.py, PhotosPanel.tsx | `test_claim_photos.py`, `test_db_privileges.py`, `PhotosPanel.test.tsx` | After M6 | Tested |
| FR-G03 | Repairer suggestion | Migration `0007`, core/repairers.py, api/repairers.py, RepairersPanel.tsx | `core/test_repairers.py`, `api/test_repairers.py`, `test_db_privileges.py`, `RepairersPanel.test.tsx` | After M6 | Tested |
| FR-S01 | Fraud model | None | Not applicable | Stretch (optional) | **Deferred**, future work |
| FR-S02 | Customer status page | None. The application has no public page for customers | Not applicable. Deliberate [security and scope decision](../progress/implementation_status.md#stretch-features-deferred), not an unfinished mandatory requirement | Stretch (optional) | **Deferred**, future work |
