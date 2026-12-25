"""POST /auth/token (OAuth2 password flow) and GET /auth/me."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel

from backend.app.api.deps import CurrentUser, SessionDep, get_current_user
from backend.app.db.queries.users import get_user_by_username
from backend.app.errors import error_responses
from backend.app.security import create_access_token, verify_password

public_router = APIRouter(prefix="/auth", tags=["auth"])
protected_router = APIRouter(
    prefix="/auth",
    tags=["auth"],
    dependencies=[Depends(get_current_user)],
    responses=error_responses(401),
)

Role = Literal["handler", "team_leader"]


class Token(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 - OAuth2 token type, not a secret
    expires_in: int  # seconds


class Me(BaseModel):
    id: int
    username: str
    role: Role


@public_router.post("/token", response_model=Token, responses=error_responses(401, 422))
def login(
    request: Request,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: SessionDep,
) -> Token:
    settings = request.app.state.settings
    user = get_user_by_username(session, form.username)
    # One check, one message for every failure: unknown user, wrong password, inactive.
    valid = verify_password(form.password, user.password_hash if user else None)
    if not valid or user is None or not user.is_active:
        raise HTTPException(
            status_code=401,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token(
        user.id, user.role, settings.jwt_secret.get_secret_value(), settings.jwt_expire_minutes
    )
    return Token(access_token=token, expires_in=settings.jwt_expire_minutes * 60)


@protected_router.get("/me", response_model=Me)
def me(user: CurrentUser) -> Me:
    return Me(id=user.id, username=user.username, role=user.role)
