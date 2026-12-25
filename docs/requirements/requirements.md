# ClaimPilot requirements (UBI-EC27-17)

> Source: approved blueprint revision 2.1 (approved by Sadique Ul Hussain on 5 Dec 2026). This file is the in-repo copy; when design and code disagree, fix one of them in the same change.

All nine supplied files were read on 4 Dec 2026. When they disagree, the higher row wins.

| Rank | Source | Role | Notes |
|---|---|---|---|
| 1 | UBI-EC27-17 assignment PDF (14 pages) | Primary requirements: FR-M01..S02, sections 6.1 to 6.8, AC-01..AC-14, rubric | Everything marked [M] below is quoted or paraphrased from here. |
| 2 | Student_Guidelines.pdf (4 pages) | Shared rules, deliverables, AI-use and responsible-AI rules, FAQ | Adds: record AI assistance in README; avoid protected attributes in scoring unless fairness is tested. |
| 3 | Submission_Templates (README .md, runbook .docx, deck .pptx) | Required document structure | README 13 sections; runbook 18 sections; deck 12 slides. |
| 4 | READ_ME_FIRST.txt | Package index | Confirms the three deliverables and the 2 Jan 2027 deadline. |
| 5 | ClaimPilot_Claude_Handoff_Pack.zip | Earlier summary and draft CLAUDE.md | Consistent with the PDF. Its docs layout differs (see D2). |
| 6 | Two ChatGPT export PDFs/zip, resume | Context only | Earlier analysis; flags the name and "NIT-KKR, Pune" metadata. Not used as requirements. |

Facts in your message that are **not in any file**: the 4 Jan 2027 joining date (the package says only "January 2027") and the Data Engineering + GenAI track. Neither changes the requirements. The office location in the PDF is Pune; it has no effect on the build.

## Requirements extracted from the assignment

The assignment has 7 must-have features, 3 good-to-have, 2 stretch, 14 acceptance criteria and a 100-mark rubric. Stretch work never compensates for a missing must-have (section 5.3), so the plan builds all [M] items first.

### Functional requirements

| ID | Priority | Requirement (assignment wording, shortened) |
|---|---|---|
| FR-M01 | [M] | Seeded synthetic generator: 5,000 policies and 10,000 FNOL records, with injected indicators |
| FR-M02 | [M] | Pipeline joins claims to policies with coverage-period checks |
| FR-M03 | [M] | Triage score (fast-track, standard, complex) and fraud indicator flags |
| FR-M04 | [M] | Claims queue dashboard with filters |
| FR-M05 | [M] | RAG over a student-written motor policy wording and claims manual |
| FR-M06 | [M] | Claims Triage Agent producing coverage check and next steps |
| FR-M07 | [M] | Team-leader approval before routing or settlement offer (simulated) |
| FR-G01 | [G] | Claim photo upload placeholder, metadata only |
| FR-G02 | [G] | SLA tracking per queue |
| FR-G03 | [G] | Repairer assignment suggestion |
| FR-S01 | [S] | Simple fraud model trained on synthetic labels |
| FR-S02 | [S] | Customer status page |

### Technical requirements by tier (all [M])

- **Frontend (6.1):** React (Vite) or Angular SPA with routing and login. Screens: Claims queue, Claim detail with policy context, Wording chat, Team-leader approval. Role-aware navigation. Charts, search and multi-field filters. Chat panel shows answer, citations and the agent's step trace. Loading, empty and error states on every data view. Responsive at 375 px and 1280 px. API base URL from environment.
- **Backend (6.2):** FastAPI with routers per domain, Pydantic models, service layer. Endpoints at minimum: POST /claims/fnol, GET /claims?queue=&status=, POST /claims/{id}/triage, POST /chat, POST /recommendations/{id}/approve, GET /health. JWT (OAuth2 password flow), at least 2 roles, 401/403 enforced server-side. Global error schema, structured JSON logs with request ID, pagination, Swagger at /docs.
- **Database (6.3):** tables policies, vehicles, claims, triage_scores, recommendations, users, audit_log at minimum. Migrations or SQL init from scratch. PK, FK, NOT NULL, CHECK, indexes on filter columns. pgvector. audit_log records every approval, rejection and status change with user and timestamp. Seed script for demo users.
- **Data engineering (6.4):** Bronze = raw FNOL JSON and policy CSV. Silver = claims joined to policies with validated dates and cover types. Gold = claims_triage_view and queue_metrics. Minimum checks: loss date within policy period or flagged; policy number exists; vehicle registration format valid. Parameterised, one command, idempotent (no duplicates on re-run), DQ results stored and shown in the app, Gold consumed by the API. Rubric asks for **at least 5** DQ checks and documented lineage.
- **RAG (6.5):** corpus = motor policy wording (cover sections, exclusions, excess) + claims handling manual. Justified chunking, free local embeddings, top-k with metadata filters, answer only from context, every answer lists sources (document, record ID, section or page), out-of-corpus questions get "not found in the available sources". Eval set of 15+ questions with 3+ unanswerable; report retrieval hit rate and answer correctness.
- **Agent (6.6):** tools get_claim(id), get_policy(policy_no), search_wording(query), score_indicators(claim). LangGraph, LangChain tool calling or equivalent; the model chooses tools. Max step count and timeout; tool errors handled. Each run stores tool calls, inputs, outputs and final recommendation. Backend enforces approval; the agent only creates drafts or pending actions. A single LLM call or plain chatbot does not count.
- **DevOps (6.7, 6.8):** folders frontend/, backend/, pipelines/, ai/, infra/, docs/, tests/. Feature branches and PRs. Dockerfile per service; compose starts PostgreSQL (pgvector), backend, frontend and pipeline runner. .env.example with dummy values. GitHub Actions: install, lint, unit tests, Docker image build on every push and PR. Default LLM = small open-weight model on Ollama; must work without any paid key.
### Non-functional requirements and constraints

| Area | Requirement | Source |
|---|---|---|
| Performance | Queue filters respond in under 2 s, response time logged by the API | AC-05 |
| Resources | Clean clone to running stack within 30 min on an 8 GB RAM laptop, model download excluded | AC-07 |
| Reproducibility | Same seed and inputs give identical outputs (checksum) | AC-06 |
| Quality | Backend line coverage at least 60%; lint clean; pipeline and agent tools unit-tested | AC-09, rubric |
| Security | No secrets anywhere in Git history; 401/403 tested | AC-14, AC-11 |
| Responsible AI | Synthetic data only; consequential decisions simulated and behind approval; avoid protected attributes in scoring unless fairness is tested | Guidelines 5 |
| Cost | No paid service required | Appendix B |
| Honesty | Business-impact claims measured or labelled as estimates | Sections 3, 10 |

### Deliverables (due 2 Jan 2027)

1. **GitHub repository** (suggested name ubi-ec27-17-claimpilot), private with reviewer access or public without secrets: all source, schema, compose, CI, tests, generator plus small sample data, .env.example, README with screenshots and an AI-assistance section.
1. **Presentation**, .pptx, 8 to 12 slides, following the 12-slide template.
1. **Technical runbook**, .docx, following the 18-section template.
1. A **live demo within 15 minutes** (rubric, Documentation and Presentation).
### Additional engineering requirements [C]

These come from Sadique, not from the assignment. They are binding for this project and are traced in the matrix below as ER-A to ER-H.

| ID | Requirement |
|---|---|
| ER-A | Pipeline runner owns batch processing; FastAPI owns online workflows; both call the same pipelines/core functions; no subprocess per FNOL; no duplicated transformations |
| ER-B | Alembic is the single owner of schema migrations; schemas, tables, keys, constraints and indexes defined explicitly |
| ER-C | Agent has no direct DB write access; tool interfaces separate from backend implementations; RecommendationService owns persistence and approval transactions |
| ER-D | Enforced dependency direction, no circular imports; core independent; pipelines depends on core; backend integrates through explicit interfaces |
| ER-E | Idempotent batches, run IDs, deterministic checksums, transactional Gold publishing, defined sync between Gold and live records |
| ER-F | JWT, RBAC, audit completeness, input validation, safe errors, secret protection, access control on every protected endpoint |
| ER-G | Stable clause IDs and metadata, retrieval validation, citation verification, retrieved content treated as untrusted; tests for unsupported questions, invalid citations and prompt injection |
| ER-H | Rule evaluation separate from LLM evaluation; model explanations never used as proof of rule correctness |


## Mandatory vs optional technologies

Only six technologies are fixed by the assignment; the rest are choices we must justify in ADRs.

| Area | Mandatory [M] | Allowed choices in the assignment | Not required |
|---|---|---|---|
| Frontend | SPA with routing and login; a chart library | React (Vite) or Angular; Recharts, Chart.js or ngx-charts | TypeScript, beginner-level (decided 5 Dec) |
| Backend | FastAPI, Pydantic, JWT OAuth2 password flow | Alembic or plain SQL init | Any ORM choice |
| Database | PostgreSQL | pgvector or a documented alternative vector store | Separate vector DB |
| Pipeline | Bronze/Silver/Gold, parameterised, idempotent | Local folders or S3; pandas, PySpark, delta-rs all mentioned | Spark, Airflow, Databricks, AWS |
| LLM | Free local model by default; works with no paid key | Ollama small instruct model; hosted free tier via env vars | Any paid API |
| Embeddings | Free local model | sentence-transformers or Ollama embedding model | Hosted embeddings |
| Agent | A real multi-tool agent with step limit, timeout, trace | LangGraph, LangChain tool calling or equivalent | Multi-agent frameworks |
| DevOps | Git/GitHub, Dockerfile per service, docker compose, GitHub Actions, .env.example | AWS optional | Kubernetes, Terraform |

Per your instructions, Kafka, Spark, Airflow and microservices stay out: 10,000 rows fit in memory in pandas in about a second, and nothing in the assignment needs streaming or distributed compute.

## Data requirements

> **Revision note, 25 Dec 2026** (approved by Sadique Ul Hussain with the Milestone 2 design). Six changes to blueprint revision 2.1, applied in the tables below: (1) claims get a `circumstance` intake field, so rules can check exclusions; (2) the frequent-claims flag fires at 4 or more claims in 12 months instead of 3, because 10,000 claims on 5,000 policies makes 3 common; (3) "estimate above vehicle value" applies only to losses of the insured vehicle; (4) two more injected defects, zero estimate and loss date after report date; (5) `dq_results` also stores `severity` and `checked_count`; (6) `holder_name`, `named_drivers_count` and `ncd_years` are not generated, because nothing uses them.

Three data sets are needed: synthetic policies (CSV), synthetic FNOL claims (JSON), and two student-written documents for RAG. All are fictional and generated by a seeded script; no external dataset is downloaded, so the README dataset table records "synthetic, seed 42, generator version".

### Synthetic policies and vehicles [M], 5,000 rows

Required attributes (section 9): policy_no, start_date, end_date, cover_type, excess, driver_age. Additions [R]: vehicle_reg, make, model, year, vehicle_value, voluntary_excess, young_driver_excess. Cover types follow the wording we write: **TPO** (third party only), **TPFT** (third party, fire and theft), **COMP** (comprehensive).

### Synthetic FNOL claims [M], 10,000 records

Required attributes: claim_id, policy_no, loss_date, loss_type, description, estimated_amount. Additions [R]: reported_at, vehicle_reg, police_report_no, injuries (bool), third_party_involved (bool), channel, circumstance (none_reported, unlicensed_driver, alcohol_or_drugs, hire_or_reward, racing, wear_or_breakdown, keys_left_in_vehicle). Loss types: collision, theft, fire, windscreen, vandalism, flood, third_party_injury.

### Documented indicator injection [M]

The generator deliberately injects known defects and fraud signals at fixed rates, recorded in a manifest, so DQ checks and fraud flags can be tested against known truth.

| Injected condition | Rate [R] | Caught by |
|---|---|---|
| Loss date outside policy period | 3% | DQ check + coverage rule |
| Unknown policy number | 1% | DQ check (orphan claim) |
| Malformed vehicle registration | 2% | DQ check |
| Loss within 14 days of policy start | 4% | Fraud flag |
| Reported more than 30 days after loss | 3% | Fraud flag |
| Estimate above vehicle value (own-vehicle losses only) | 2% | Fraud flag |
| 4+ claims on one policy in 12 months | 1% of policies | Fraud flag |
| Theft with no police report | 30% of thefts | Fraud flag + evidence rule |
| Duplicate FNOL (same policy, date, type) | 0.5% | DQ check (flagged, both kept) |
| Zero estimate | 0.3% | DQ check |
| Loss date after report date | 0.3% | DQ check + coverage rule |
| Exclusion circumstance reported | 3% | Coverage rule |

The rates are my proposal and can be tuned; they only need to be documented and seeded.

### Student-written documents [M]

- **Motor policy wording**, about 8 to 12 pages in Markdown: definitions; Section A third-party liability; Section B fire and theft; Section C accidental damage; Section D windscreen; general exclusions; excess schedule (compulsory, voluntary, young or inexperienced driver); conditions. Every clause gets a stable ID such as `PW-B.3` so citations are checkable.
- **Claims handling manual**, about 6 to 10 pages: FNOL steps, evidence required per loss type, triage route definitions, SIU referral criteria, settlement authority limits, SLA targets per queue.
The three example questions in 6.5 (windscreen under TPO, young-driver excess, theft evidence) must be answerable from these documents, so they are written to cover them.

### Protected attributes

driver_age is a required field. It is used **only** for the young-driver excess, because the policy wording says so; it is **excluded from the triage score and fraud flags**. No gender, nationality or postcode-derived proxies are generated. This follows Guidelines 5 and is stated in an ADR.
