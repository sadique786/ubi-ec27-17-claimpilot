"""Alembic environment for ClaimPilot.

Migrations are hand-written SQL (no autogenerate), so there is no target metadata.
Two safety rules are enforced before any migration runs:

1. DATABASE_URL must come from the environment, never from a file in Git.
2. The connection must be claimpilot_owner. If migrations ran as a superuser, the
   tables would be owned by the superuser; if they ran as the app role, the app
   would need DDL rights. Both break ADR-009.
"""

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool, text

MIGRATION_ROLE = "claimpilot_owner"

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("DATABASE_URL is not set; load .env.migrate before running Alembic")
    return url


def run_migrations_offline() -> None:
    """Render SQL to stdout without connecting (alembic upgrade --sql), for review."""
    context.configure(url=_database_url(), literal_binds=True, transaction_per_migration=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_database_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        role = connection.execute(text("SELECT current_user")).scalar_one()
        if role != MIGRATION_ROLE:
            raise RuntimeError(
                f"Migrations must run as {MIGRATION_ROLE}, not {role!r} (ADR-009). "
                "Use the DATABASE_URL from .env.migrate."
            )
        # The role check opened a transaction (SQLAlchemy 2 "autobegin"). End it, or
        # Alembic would treat it as an outer transaction and never commit the migrations.
        connection.commit()
        # Each migration runs in its own transaction: a failing migration leaves the
        # database at the previous revision instead of half-applied.
        context.configure(connection=connection, transaction_per_migration=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
