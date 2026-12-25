# Data pipeline (Bronze → Silver → publish)

Status: **M1.3 increment plus the M2.3 generator** (no rules, no Gold yet). DQ checks, Gold tables and `process_fnol` arrive in M2.5. Decisions: [ADR-003](../adr/ADR-003-local-medallion.md) (layers), [ADR-009](../adr/ADR-009-database-roles.md) (pipeline role).

## Run it

```bash
# needs DATABASE_URL (claimpilot_pipeline) and DATA_DIR, e.g. from .env.pipeline
uv run python -m pipelines run --input data/sample/bronze --run-date 2026-12-05
```
Exit code 0 = run PUBLISHED; 1 = FAILED (reason in the log, run recorded FAILED in `pipeline_runs`). On success it prints a JSON summary: run_id, params_hash, policies upserted, claims inserted / already present, orphan count.

## Data flow

| Step | Module | Input | Output | Rule |
|---|---|---|---|---|
| Parameters | `cli.py`, `files.py` | `--input`, `--run-date` | `params = {run_date, inputs: {file: sha256}}`, `params_hash`, new `run_id` | Same parameters → same hash → same partition |
| Run log | `publish.start_run` | | `pipeline_runs` row, status RUNNING (own transaction) | Every run is visible, including failed ones |
| Bronze | `bronze.py` | `policies.csv`, `fnol.json` | `DATA_DIR/bronze/run_date=…/params=…/` + `manifest.json` | Bytes copied unchanged; never edited |
| Silver | `silver.py` (pure functions) | the **Bronze copies** | `DATA_DIR/silver/run_date=…/params=…/{policies,claims,rejected}.parquet` | Typed, validated, de-duplicated, joined; sorted rows and fixed columns so checksums repeat |
| Publish | `publish.publish_silver` | the **Silver files on disk** | `policies`, `vehicles` (upsert), `claims` intake columns (insert if absent), run PUBLISHED | One PostgreSQL transaction |
| Failure | `publish.fail_run` | | run FAILED (new transaction after the rollback) | PostgreSQL unchanged by the failed run |

`pipelines` imports only `core` (import-linter). The policy-period rule is `core.policy_period.loss_within_period` (both ends inclusive until the M2 policy wording defines the boundary), so the online FNOL path in M2 will use the same rule.

## Silver rules (decided 5 Dec 2026)

- **Nothing is dropped silently.** Every input record ends in Silver or in `rejected.parquet` with a reason and the record exactly as received.
- **Exact duplicates** (all fields identical): one copy kept, each extra copy recorded as `exact_duplicate_removed`.
- **Conflicting duplicates** (same key, different content): all copies rejected as `conflicting_duplicate`; the pipeline does not guess which is right.
- **All problems of a record are reported together**, e.g. `loss_type: 'meteor' not allowed; estimated_amount: negative`.
- **Orphan claims** (policy number not in the valid policies) are kept: Silver keeps `policy_no` as received with `policy_found = false` and `loss_in_period = null`; the published `claims.policy_no` is NULL because it is a foreign key.
- `loss_in_period` is a flag, not a rejection: the claim is still published (coverage decisions come from `core/` rules in M2).

## Idempotency and decisions (ER-E, D3)

Re-running the same input targets the same Bronze and Silver partition (overwritten with identical bytes), upserts policies and vehicles, and inserts claims with `ON CONFLICT DO NOTHING`. The pipeline role has no UPDATE on `claims`, so a re-run can never change a claim's workflow columns, which the tests check end to end.

## Synthetic data generator (FR-M01, AC-06)

```bash
uv run python -m pipelines generate --out data/generated      # 5,000 policies, 10,000 claims
# all parameters: --seed 42 --policies 5000 --claims 10000 --as-of 2026-12-01
```
It writes `policies.csv`, `fnol.json` and `truth.json`, and prints the counts and SHA-256 checksums. `data/generated` is git-ignored.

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

`circumstance` is generated now and stays in Bronze; Silver and PostgreSQL pick it up with migration 0002 (M2.5).

## Committed sample (`data/sample/bronze/`)

Generator output with `--policies 50 --claims 100`; a test checks that it still matches. All 100 claims reach PostgreSQL, one of them without a policy. Docker Compose loads this sample until M2.6 switches it to the full data set.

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
