"""Command line entry point: generate data, run Bronze → Silver → Gold, load the corpus.

    uv run python -m pipelines generate --out data/generated
    uv run python -m pipelines run --input data/sample/bronze --run-date 2026-12-05
    uv run python -m pipelines run --entity policies --input … --run-date …
    uv run python -m pipelines ingest-corpus

Exit code 0 on success, 1 on failure (the reason is logged; a failed `run` is also recorded
as FAILED in pipeline_runs). The log and the JSON result go to standard output; the result is
the last line.
"""

import argparse
import json
import logging
import sys
import uuid
from datetime import date
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

from pipelines import bronze, generate, ingest, publish, quality, silver
from pipelines.config import IngestConfig, PipelineConfig
from pipelines.files import params_hash, partition, sha256_file

log = logging.getLogger("pipelines")


def _run_date(value: str) -> str:
    date.fromisoformat(value)  # argparse turns the ValueError into a usage error
    return value


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="pipelines", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run Bronze → Silver → Gold once")
    run.add_argument(
        "--input", type=Path, required=True, help="folder with policies.csv, fnol.json"
    )
    run.add_argument("--run-date", type=_run_date, required=True, help="partition date, YYYY-MM-DD")
    run.add_argument(
        "--entity",
        choices=tuple(bronze.ENTITY_FILES),
        default="all",
        help="policies: load policies.csv only, then recalculate the results of the stored claims",
    )
    gen = sub.add_parser("generate", help="write synthetic policies.csv, fnol.json, truth.json")
    gen.add_argument("--seed", type=int, default=42)
    gen.add_argument("--policies", type=int, default=5000)
    gen.add_argument("--claims", type=int, default=10000)
    gen.add_argument("--as-of", type=_run_date, default="2026-12-01", help="last possible report")
    gen.add_argument("--out", type=Path, required=True, help="folder to write to")
    corpus = sub.add_parser("ingest-corpus", help="embed the clauses for document search")
    corpus.add_argument("--corpus", type=Path, default=Path("corpus"), help="folder with the .md")
    return parser.parse_args(argv)


def build_silver(bronze_dir: Path, silver_dir: Path, with_claims: bool) -> tuple[dict, int]:
    """Read the Bronze copies (never the original input) and write the Silver files.

    Without claims, the claims file has no rows; every later step works as usual."""
    raw_policies = pd.read_csv(bronze_dir / bronze.POLICIES_FILE, dtype=str, keep_default_na=False)
    raw_claims = json.loads((bronze_dir / bronze.FNOL_FILE).read_text()) if with_claims else []

    policies, rejected = silver.build_policies(raw_policies)
    claims, rejected_claims = silver.build_claims(raw_claims, policies)
    outputs = {
        "policies.parquet": (policies, silver.POLICIES_SCHEMA),
        "claims.parquet": (claims, silver.CLAIMS_SCHEMA),
        "rejected.parquet": (
            silver.rejected_frame(rejected + rejected_claims),
            silver.REJECTED_SCHEMA,
        ),
    }
    for name, (frame, schema) in outputs.items():
        silver.write_parquet(frame, schema, silver_dir / name)
    log.info(
        "silver: %d policies, %d claims, %d rejected",
        len(policies),
        len(claims),
        len(rejected) + len(rejected_claims),
    )
    return {name: sha256_file(silver_dir / name) for name in outputs}, len(raw_claims)


def silver_checks(silver_dir: Path, run_date: str) -> list[quality.CheckResult]:
    policies, claims, rejected = (
        pq.read_table(silver_dir / f"{name}.parquet").to_pylist()
        for name in ("policies", "claims", "rejected")
    )
    checks = quality.silver_checks(policies, claims, rejected, date.fromisoformat(run_date))
    for check in checks:
        if not check.passed:
            log.warning(
                "check %s: %d of %d failed",
                check.check_name,
                len(check.failed_ids),
                check.checked_count,
            )
    return checks


def run(input_dir: Path, run_date: str, config: PipelineConfig, entity: str = "all") -> dict:
    inputs = bronze.input_checksums(input_dir, bronze.ENTITY_FILES[entity])
    params = {"run_date": run_date, "inputs": inputs}
    p_hash = params_hash(params)
    run_id = str(uuid.uuid4())
    bronze_dir = partition(config.data_dir, "bronze", run_date, p_hash)
    silver_dir = partition(config.data_dir, "silver", run_date, p_hash)

    conn = publish.connect(config.database_url)
    try:
        publish.start_run(conn, run_id, params, p_hash)
        log.info("run %s started (params_hash %s)", run_id, p_hash[:12])
        checks: list[quality.CheckResult] = []
        try:
            bronze_sums = bronze.ingest(input_dir, bronze_dir, run_id, inputs)
            silver_sums, rows_bronze = build_silver(
                bronze_dir, silver_dir, with_claims=bronze.FNOL_FILE in inputs
            )
            checksums = {"bronze": bronze_sums, "silver": silver_sums}
            checks = silver_checks(silver_dir, run_date)
            counts = publish.publish(conn, run_id, silver_dir, rows_bronze, checksums, checks)
        except Exception as error:
            if isinstance(error, quality.QualityGateError):
                checks = [*checks, error.result]
            publish.fail_run(conn, run_id, checks)
            log.exception("run %s FAILED; PostgreSQL publish rolled back", run_id)
            raise
    finally:
        conn.close()
    summary = {"run_id": run_id, "status": "PUBLISHED", "params_hash": p_hash, **counts}
    log.info("run %s PUBLISHED: %s", run_id, json.dumps(counts, sort_keys=True))
    return summary


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        stream=sys.stdout,  # Python's default is standard error
    )
    args = parse_args(argv)
    try:
        if args.command == "generate":
            summary = generate.run(args.seed, args.policies, args.claims, args.as_of, args.out)
        elif args.command == "ingest-corpus":
            summary = ingest.ingest(args.corpus, IngestConfig.from_env())
        else:
            summary = run(args.input, args.run_date, PipelineConfig.from_env(), args.entity)
    except Exception as error:  # top level: report and exit non-zero
        log.error("pipeline failed: %s", error)
        return 1
    print(json.dumps(summary, sort_keys=True))
    return 0
