from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.db.models import User


def get_user_by_username(session: Session, username: str) -> User | None:
    if "\x00" in username:  # PostgreSQL text cannot hold it, so no such user can exist
        return None
    return session.scalar(select(User).where(User.username == username))


def get_user_by_id(session: Session, user_id: int) -> User | None:
    return session.get(User, user_id)
