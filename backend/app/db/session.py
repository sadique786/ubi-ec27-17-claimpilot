"""Engine, sessions and the runtime-role guard (ADR-009)."""

from collections.abc import Iterator

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

RUNTIME_ROLE = "claimpilot_app"


class UnsafeDatabaseRole(RuntimeError):
    """The backend was configured with credentials it must never run with."""


def create_db_engine(database_url: str) -> Engine:
    # pool_pre_ping: replace connections the database closed (e.g. after a restart).
    # hide_parameters: SQLAlchemy error texts never contain the values of a query.
    # connect_timeout: an unreachable database gives a 503 after 5 s instead of hanging.
    return create_engine(
        database_url,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"connect_timeout": 5},
    )


def verify_runtime_role(engine: Engine) -> None:
    """Refuse to start unless connected as claimpilot_app without superuser rights.

    The owner could alter tables or disable the audit trigger; a superuser could do
    anything. Neither may ever serve HTTP requests.
    """
    with engine.connect() as conn:
        role, is_superuser = conn.execute(
            text("SELECT current_user, rolsuper FROM pg_roles WHERE rolname = current_user")
        ).one()
    if role != RUNTIME_ROLE or is_superuser:
        raise UnsafeDatabaseRole(
            f"backend must connect as {RUNTIME_ROLE} (non-superuser), not {role!r}; "
            "check DATABASE_URL in the backend's .env"
        )


def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    """One session per request: committed if the endpoint returns, rolled back if it raises.

    Must be used with Depends(scope="function"): FastAPI's default scope runs the code
    after `yield` once the response is already sent, so a failed commit would still look
    like a success to the client.
    """
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
