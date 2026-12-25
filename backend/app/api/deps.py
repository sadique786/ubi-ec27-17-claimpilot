"""Shared FastAPI dependencies: database session and the current user."""

from collections.abc import Callable, Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from backend.app.db.models import User
from backend.app.db.queries.users import get_user_by_id
from backend.app.db.session import session_scope
from backend.app.security import InvalidToken, decode_access_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token", auto_error=False)

UNAUTHENTICATED = HTTPException(
    status_code=401,
    detail="Not authenticated",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_session(request: Request) -> Iterator[Session]:
    yield from session_scope(request.app.state.session_factory)


# scope="function": commit before the response is sent (see session_scope).
SessionDep = Annotated[Session, Depends(get_session, scope="function")]


def get_current_user(
    request: Request,
    session: SessionDep,
    token: Annotated[str | None, Depends(oauth2_scheme)],
) -> User:
    """Every protected route depends on this (attached at router level: default deny)."""
    if not token:
        raise UNAUTHENTICATED
    try:
        claims = decode_access_token(
            token, request.app.state.settings.jwt_secret.get_secret_value()
        )
        user = get_user_by_id(session, int(claims["sub"]))
    except (InvalidToken, ValueError):
        raise UNAUTHENTICATED from None
    if user is None or not user.is_active:
        raise UNAUTHENTICATED
    request.state.user_id = user.id  # for the request log line
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_role(role: str) -> Callable[[User], User]:
    """Dependency for role-restricted routes: 401 without a login, 403 for another role.

    The role comes from the users table on every request, not from the token, so a changed
    role takes effect at once.
    """

    def check(user: CurrentUser) -> User:
        if user.role != role:
            raise HTTPException(status_code=403, detail=f"This action needs the {role} role")
        return user

    return check
