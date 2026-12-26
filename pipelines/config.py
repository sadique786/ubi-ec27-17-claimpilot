"""Pipeline settings, read from the environment (.env.pipeline in Docker).

Fails fast with a clear message instead of failing later inside a step.
"""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PipelineConfig:
    database_url: str  # libpq form, e.g. postgresql://claimpilot_pipeline:...@db:5432/claimpilot
    data_dir: Path

    @classmethod
    def from_env(cls) -> "PipelineConfig":
        env = _required("DATABASE_URL", "DATA_DIR")
        return cls(database_url=_libpq(env["DATABASE_URL"]), data_dir=Path(env["DATA_DIR"]))


@dataclass(frozen=True)
class IngestConfig:
    database_url: str
    ollama_base_url: str
    embed_model: str

    @classmethod
    def from_env(cls) -> "IngestConfig":
        env = _required("DATABASE_URL", "OLLAMA_BASE_URL", "EMBED_MODEL")
        return cls(_libpq(env["DATABASE_URL"]), env["OLLAMA_BASE_URL"], env["EMBED_MODEL"])


def _required(*names: str) -> dict[str, str]:
    missing = [name for name in names if not os.environ.get(name)]
    if missing:
        raise RuntimeError(f"missing environment variables: {', '.join(missing)}")
    return {name: os.environ[name] for name in names}


def _libpq(url: str) -> str:
    # The env files use SQLAlchemy's "postgresql+psycopg://" form; psycopg itself wants
    # the plain libpq "postgresql://" form.
    return url.replace("postgresql+psycopg://", "postgresql://", 1)
