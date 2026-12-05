"""Small file helpers shared by the Bronze and Silver steps: hashing and partitions."""

import hashlib
import json
from pathlib import Path

CHUNK = 1024 * 1024


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def params_hash(params: dict) -> str:
    """SHA-256 of the parameters as canonical JSON (sorted keys), so equal parameters
    always give the same hash, and therefore the same partition (ER-E)."""
    canonical = json.dumps(params, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def partition(data_dir: Path, layer: str, run_date: str, p_hash: str) -> Path:
    """data/<layer>/run_date=<date>/params=<first 12 hex chars of params_hash>/"""
    return data_dir / layer / f"run_date={run_date}" / f"params={p_hash[:12]}"
