"""Create the two demo users. Run by the one-shot migrate job, after Alembic, as owner.

    uv run python -m backend.seed.seed_users

Passwords come from the environment (.env.migrate), never from the repository:
    SEED_HANDLER_PASSWORD, SEED_TEAM_LEADER_PASSWORD  (at least 12 characters)

Idempotent: an existing username is left exactly as it is (ON CONFLICT DO NOTHING), so
re-running never duplicates users or silently resets a password.
"""

import os
import sys

import psycopg

from backend.app.security import hash_password

OWNER_ROLE = "claimpilot_owner"
DEMO_USERS = (
    ("handler1", "handler", "SEED_HANDLER_PASSWORD"),
    ("teamlead1", "team_leader", "SEED_TEAM_LEADER_PASSWORD"),
)
MIN_LENGTH = 12


def _passwords() -> dict[str, str]:
    problems, passwords = [], {}
    for _, _, variable in DEMO_USERS:
        value = os.environ.get(variable, "")
        if value == "change-me" or len(value) < MIN_LENGTH:
            problems.append(f"{variable} must be set to at least {MIN_LENGTH} characters")
        passwords[variable] = value
    if problems:
        raise RuntimeError("; ".join(problems))
    return passwords


def seed(database_url: str) -> list[str]:
    """Insert missing demo users; return the usernames actually created."""
    passwords = _passwords()
    url = database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    created = []
    with psycopg.connect(url) as conn:
        role = conn.execute("SELECT current_user").fetchone()[0]
        if role != OWNER_ROLE:
            raise PermissionError(f"seed must run as {OWNER_ROLE}, not {role!r}")
        for username, user_role, variable in DEMO_USERS:
            inserted = conn.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (%s, %s, %s)"
                " ON CONFLICT (username) DO NOTHING RETURNING username",
                (username, hash_password(passwords[variable]), user_role),
            ).fetchone()
            if inserted:
                created.append(username)
    return created


def main() -> int:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        print("seed_users: DATABASE_URL is not set", file=sys.stderr)
        return 1
    try:
        created = seed(database_url)
    except (RuntimeError, PermissionError) as error:
        print(f"seed_users: {error}", file=sys.stderr)
        return 1
    print(f"seed_users: created {created or 'nothing (users already exist)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
