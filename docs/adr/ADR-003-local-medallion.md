# ADR-003: Local medallion layout, with Gold only in PostgreSQL

- **Status:** Accepted
- **Date:** 2026-12-05
- **Decider:** Sadique Ul Hussain (blueprint revision 2.1, D3)

## Context

Assignment 6.4 requires Bronze (raw FNOL JSON and policy CSV), Silver (claims joined to policies with validated dates and cover types) and Gold (`claims_triage_view`, `queue_metrics`), a parameterised one-command pipeline, idempotent re-runs, persisted DQ results, and Gold consumed by the API. It allows local folders or S3 and mentions pandas, PySpark and delta-rs. Data is 5,000 policies and 10,000 claims.

## Decision

- **Bronze:** raw CSV and JSON files under `DATA_DIR/bronze/`, never modified after write; one folder per run date plus a manifest.
- **Silver:** validated, typed, de-duplicated, joined records as Parquet under `DATA_DIR/silver/`, written with pandas + pyarrow.
- **Gold:** only PostgreSQL tables (`claims_triage_view`, `queue_metrics`). There is no Gold Parquet copy.
- **Publish:** files are written and SHA-256 checksummed first; Gold, `triage_scores` and the `pipeline_runs` PUBLISHED status are written in **one PostgreSQL transaction**. No atomicity across files and PostgreSQL is claimed: the files of a failed run may stay on disk under its run_id, but "current" is defined only by the PUBLISHED row in PostgreSQL.
- **No storage abstraction:** file I/O lives in one pipelines module; there is no S3-ready adapter.

## Alternatives rejected

- PySpark or delta-rs: built for volumes thousands of times larger; JVM or extra runtime cost on an 8 GB laptop.
- S3 + Lambda: no cloud path is required, and it adds cost and credentials.
- An S3-ready storage adapter: an abstraction with one implementation.
- Gold Parquet plus Gold tables: two copies that must be kept in step.

## Consequences

- Adding a cloud store later means a small refactor of the I/O module.
- Reproducibility (AC-06) is checked by file checksums for Bronze and Silver and by row hashes for Gold.
