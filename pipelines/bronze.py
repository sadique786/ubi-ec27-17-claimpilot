"""Bronze: land the raw input files unchanged and record their checksums.

Bronze is the replay point: whatever happens downstream, the exact bytes that arrived
are kept, with a manifest that proves it.
"""

import json
import shutil
from collections.abc import Iterable
from pathlib import Path

from pipelines.files import sha256_file

POLICIES_FILE = "policies.csv"
FNOL_FILE = "fnol.json"
INPUT_FILES = (POLICIES_FILE, FNOL_FILE)
# What a run loads (`--entity`). Claims always need their policies, so there is no "claims".
ENTITY_FILES = {"all": INPUT_FILES, "policies": (POLICIES_FILE,)}
MANIFEST_FILE = "manifest.json"


def input_checksums(input_dir: Path, files: Iterable[str] = INPUT_FILES) -> dict[str, str]:
    """Checksums of the expected input files; fails early if one is missing."""
    missing = [name for name in files if not (input_dir / name).is_file()]
    if missing:
        raise FileNotFoundError(f"input files missing in {input_dir}: {', '.join(missing)}")
    return {name: sha256_file(input_dir / name) for name in files}


def ingest(
    input_dir: Path, bronze_dir: Path, run_id: str, files: Iterable[str] = INPUT_FILES
) -> dict[str, str]:
    """Copy each input file byte-for-byte into bronze_dir and write manifest.json.

    Re-running with the same parameters targets the same partition and overwrites it
    with identical bytes. Returns {file name: sha256}.
    """
    bronze_dir.mkdir(parents=True, exist_ok=True)
    checksums: dict[str, str] = {}
    for name in files:
        target = bronze_dir / name
        shutil.copyfile(input_dir / name, target)
        checksums[name] = sha256_file(target)
    manifest = {"run_id": run_id, "files": checksums}
    (bronze_dir / MANIFEST_FILE).write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return checksums
