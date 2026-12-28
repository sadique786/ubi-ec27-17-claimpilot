# Data pipeline (Bronze → Silver → Gold)

Status: complete for Milestone 2 (generator M2.3, Gold, quality checks and `process_fnol` M2.5); loading the corpus was added in M5.2. Decisions: [ADR-003](../adr/ADR-003-local-medallion.md) (layers), [ADR-007](../adr/ADR-007-pure-rules.md) (rules), [ADR-010](../adr/ADR-010-online-fnol.md) (online claims), [ADR-009](../adr/ADR-009-database-roles.md) (pipeline role), [ADR-004](../adr/ADR-004-pgvector.md) (clause storage).

## Run it

Needs `DATABASE_URL` (`claimpilot_pipeline`) and `DATA_DIR`, for example from `.env.pipeline`:

```bash
uv run python -m pipelines run --input data/sample/bronze --run-date 2026-12-05
```
`--entity policies` loads only the policies and vehicles, from a folder that needs no `fnol.json`. It adds and changes no claim, and then recalculates the results of all stored claims, for example after a corrected cover type. A stored claim whose policy was unknown stays without a policy. The checks that look at claims show 0 checked records for such a run. The default, `--entity all`, loads both files. There is no option for claims alone, because every claim is checked against its policy.

Exit code 0 = run PUBLISHED; 1 = FAILED (reason in the log on standard output, run recorded FAILED in `pipeline_runs`). On success the last line is a JSON summary: run_id, params_hash, policies upserted, claims inserted / already present / ignored because their facts changed, orphan count, claims per route and failed checks.

## Data flow

| Step | Module | Input | Output | Rule |
|---|---|---|---|---|
| Parameters | `cli.py`, `files.py` | `--input`, `--run-date`, `--entity` | `params = {run_date, inputs: {file: sha256}}`, `params_hash`, new `run_id` | Same parameters → same hash → same partition |
| Run log | `publish.start_run` | | `pipeline_runs` row, status RUNNING (own transaction) | Every run is visible, including failed ones |
| Bronze | `bronze.py` | `policies.csv`, `fnol.json` | `DATA_DIR/bronze/run_date=…/params=…/` + `manifest.json` | Bytes copied unchanged; never edited |
| Silver | `silver.py` (pure functions) | the **Bronze copies** | `DATA_DIR/silver/run_date=…/params=…/{policies,claims,rejected}.parquet` | Typed, validated, de-duplicated, joined; sorted rows and fixed columns so checksums repeat |
| Checks 1 to 6 | `quality.silver_checks` | the Silver files on disk | results in memory | They warn; the claim is kept |
| Publish | `publish.publish` | the **Silver files on disk** | `policies`, `vehicles` (upsert), `claims` intake columns (insert if absent), then the Gold step below, `dq_results`, run PUBLISHED | One PostgreSQL transaction |
| Gold | `gold.build_all` (pure functions) | **every claim in PostgreSQL**, online ones included | `triage_scores`, `claims_triage_view` (upsert), `queue_metrics` (rebuilt) | `core/` rules; check 7 must pass or everything rolls back |
| Failure | `publish.fail_run` | | run FAILED and the check results so far (new transaction after the rollback) | PostgreSQL unchanged by the failed run |

`pipelines` imports only `core` (import-linter). The rules live in `core/`; the pipeline only gathers their inputs and stores their results.

## Silver rules (decided 5 Dec 2026)

- **Nothing is dropped silently.** Every input record ends in Silver or in `rejected.parquet` with a reason and the record exactly as received.
- **Exact duplicates** (all fields identical): one copy kept, each extra copy recorded as `exact_duplicate_removed`.
- **Conflicting duplicates** (same key, different content): all copies rejected as `conflicting_duplicate`; the pipeline does not guess which is right.
- **One bad record never stops the run.** Values that PostgreSQL could not store (a number that is too large, a null character) reject only that record.
- **All problems of a record are reported together**, e.g. `loss_type: 'meteor' not allowed; estimated_amount: negative`.
- **Orphan claims** (policy number not in the valid policies) are kept: Silver keeps `policy_no` as received with `policy_found = false` and `loss_in_period = null`; the published `claims.policy_no` is NULL because it is a foreign key.
- `loss_in_period` is a flag, not a rejection: the claim is still published (coverage decisions come from `core/` rules in M2).

## Gold

- **Computed from the stored claims, not from the file.** Claims from the API are in PostgreSQL but not in the batch input, and they need a route too.
- **Each claim is judged on what was known when it was reported.** The frequent-claims indicator counts only claims reported earlier on the same policy (ties: lower claim ID first). A later claim never changes an older result.
- **Report times are UTC.** The report day, the metric day and the target date (2, 5 or 10 days after the report, manual CM-7.1) all use UTC.
- **One vehicle per policy.** If a policy ever has two vehicle rows, the one added last counts.
- **Repeatable.** `pipeline_runs.checksums.gold.content` is a SHA-256 of all rule results. It leaves out run IDs and run times, so equal data gives an equal hash.

`fnol.process_fnol` gives one online claim the same result as the batch (ADR-010). `POST /claims/fnol` calls it ([API contracts](../api/api_contracts.md)).

Routes in the full data set (seed 42, rules 1.0.0):

| Route | Claims | Share |
|---|---|---|
| FAST_TRACK | 3,481 | 34.8% |
| STANDARD | 3,533 | 35.3% |
| COMPLEX | 2,986 | 29.9% |

The shares follow from the generator's mix and the point values; they are not a claim about real insurers.

## Quality checks (assignment 6.4)

Every run saves seven rows in `dq_results`: how many records were checked, how many failed, and the first 20 failing IDs.

| Check | What fails | Severity | Failed in the full data set |
|---|---|---|---|
| `loss_date_within_policy_period` | Loss date outside the policy period (claims with a known policy) | WARN | 300 |
| `policy_number_exists` | Policy number not in the policy data | WARN | 100 |
| `vehicle_registration_format` | Registration of a policy or claim is not a valid UK format | WARN | 200 |
| `no_duplicate_claims` | Claim ID sent twice, claim ID already stored with other facts, or same policy, date and loss type as an earlier claim | WARN | 50 |
| `estimate_plausible` | Estimate is £0 or above £500,000 | WARN | 30 |
| `dates_in_order` | Loss after the report, or report after the run date | WARN | 30 |
| `one_route_per_claim` | A claim without exactly one route (AC-02) | **BLOCK** | 0 |

The six warnings equal the generator's truth file claim by claim, which a test checks.

## Idempotency and decisions (ER-E, D3)

Re-running the same input targets the same Bronze and Silver partition (overwritten with identical bytes), upserts policies and vehicles, and inserts claims with `ON CONFLICT DO NOTHING`. The pipeline role has no UPDATE on `claims`, so a re-run can never change a claim's workflow columns, which the tests check end to end. If a stored claim ID arrives again with different facts, the stored claim stays and the ID appears in `no_duplicate_claims`.

## Corpus for document search (FR-M05)

```bash
uv run python -m pipelines ingest-corpus
```

Loads `corpus/motor_policy_wording.md` and `corpus/claims_handling_manual.md` into the table `chunks`, one row per clause (78). It is separate from `run`, writes no `pipeline_runs` row, and needs `DATABASE_URL` (`claimpilot_pipeline`), `OLLAMA_BASE_URL` and `EMBED_MODEL`. Ollama must be running and have the embedding model ([setup](../runbook/ollama_setup_macos.md#3-pull-the-models)).

1. Read both files and check them (`corpus.py`): known clause form, cover types, no clause ID twice.
2. Compare each clause with the stored one: checksum of its text and metadata, and the embedding model. Only new or changed clauses go to Ollama.
3. Embed section, title and text together (`embedding.py`). No database transaction is open during this call.
4. In one transaction, save the new and changed clauses and delete those that are no longer in the files.

It prints a JSON summary: clauses, embedded, unchanged, removed. A second run embeds nothing and changes no row. Exit code 1 = nothing was changed, with the reason in the log: Ollama not reachable, model missing, or vectors of the wrong length for the table.

## Synthetic data generator (FR-M01, AC-06)

```bash
uv run python -m pipelines generate --out data/generated
```
The defaults are `--seed 42 --policies 5000 --claims 10000 --as-of 2026-12-01`. It writes `policies.csv`, `fnol.json` and `truth.json`, and prints the counts and SHA-256 checksums. `data/generated` is git-ignored.

- **Clean first, then inject.** Ordinary claims cannot trigger a check or indicator by accident: losses start 15 days after the policy, reports come within 20 days, own-damage estimates stay under 95% of the vehicle value, and no policy has two claims on one date or more than 3 claims. Each condition is then injected into an exact number of claims.
- **Same parameters, same bytes.** One seeded random generator, no clock, money in whole pence. A test compares the default output with stored checksums, so CI proves it on another machine. Change those checksums only together with `GENERATOR_VERSION`.
- **`truth.json` is for tests only.** It lists the claim IDs per injected condition. Bronze copies only the two input files, so the pipeline never sees it.
- **Conditions can overlap**, so some claims show two indicators. Conditions that would undo each other never share a claim.

| Injected condition | Share | Count at 10,000 claims |
|---|---|---|
| Loss outside the policy period | 3% | 300 |
| Unknown policy number (`POL-9…`) | 1% | 100 |
| Malformed registration | 2% | 200 |
| Same policy, date and loss type under a new claim ID | 0.5% | 50 |
| Zero estimate | 0.3% | 30 |
| Loss date after report date | 0.3% | 30 |
| Loss within 14 days of policy start | 4% | 400 |
| Reported more than 30 days after the loss | 3% | 300 |
| Estimate above vehicle value | 2% | 200 |
| Exclusion circumstance | 3% | 300 |
| Theft without police report | 30% of thefts | 298 (seed 42) |
| 5 claims on one policy; the 4th and 5th count | 1% of policies | 100 claims |

A small data set gets at least one claim per condition. Registrations use UK year codes 30 to 49, which are not issued before 2030.

## Committed sample (`data/sample/bronze/`)

Generator output with `--policies 50 --claims 100`; a test checks that it still matches. All 100 claims reach PostgreSQL, one of them without a policy. It is for quick local runs and tests; Docker Compose generates and loads the full data set.

## Hand-written sample (`tests/fixtures/handwritten_sample/`)

Written for M1 and used only by tests, because it covers rejected records, which the generator does not produce.

| File | Records | Documented defects | Expected result |
|---|---|---|---|
| `policies.csv` | 20 | POL-S-0020 cover type `XYZ` | 19 valid, 1 rejected |
| `fnol.json` | 32 | CLM-S-0003, CLM-S-0006 loss outside period | published, `loss_in_period = false` |
| | | CLM-S-0009 unknown policy POL-S-9999 | published with `policy_no` NULL; kept in Silver |
| | | CLM-S-0012 loss type `meteor` | rejected |
| | | CLM-S-0015 negative amount | rejected |
| | | CLM-S-0018 date 2026-02-30 | rejected |
| | | CLM-S-0021 exact duplicate | one kept, copy recorded |
| | | CLM-S-0023 two different versions | both rejected |

Result: 26 claims published (25 with a policy, 1 orphan), 7 rejected rows.
