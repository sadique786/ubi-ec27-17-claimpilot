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
        missing = [name for name in ("DATABASE_URL", "DATA_DIR") if not os.environ.get(name)]
        if missing:
            raise RuntimeError(f"missing environment variables: {', '.join(missing)}")
        # The env files use SQLAlchemy's "postgresql+psycopg://" form; psycopg itself
        # wants the plain libpq "postgresql://" form.
        url = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)
        return cls(database_url=url, data_dir=Path(os.environ["DATA_DIR"]))
