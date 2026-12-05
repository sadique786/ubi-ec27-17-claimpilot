"""Settings validation and the central password/token functions (no database needed)."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from pydantic import ValidationError

from backend.app.security import (
    InvalidToken,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from backend.app.settings import Settings

SECRET = "s" * 40


@pytest.mark.parametrize("secret", ["change-me", "too-short-secret"])
def test_weak_jwt_secret_stops_startup(secret: str) -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(database_url="postgresql+psycopg://x@y/z", jwt_secret=secret)


def test_secret_is_hidden_and_cors_is_a_list() -> None:
    settings = Settings(
        database_url="postgresql+psycopg://x@y/z",
        jwt_secret=SECRET,
        cors_origins="http://a:1, http://b:2",
    )
    assert SECRET not in repr(settings)
    assert settings.cors_origin_list == ["http://a:1", "http://b:2"]


def test_password_hash_round_trip() -> None:
    hashed = hash_password("correct horse battery")
    assert hashed != "correct horse battery"
    assert verify_password("correct horse battery", hashed)
    assert not verify_password("wrong", hashed)


def test_unknown_user_check_never_succeeds() -> None:
    assert verify_password("anything", None) is False


def test_overlong_password_is_refused_not_truncated() -> None:
    with pytest.raises(ValueError, match="72 bytes"):
        hash_password("x" * 73)
    assert verify_password("x" * 73, hash_password("x" * 72)) is False


def test_token_round_trip() -> None:
    claims = decode_access_token(create_access_token(7, "handler", SECRET, 30), SECRET)
    assert (claims["sub"], claims["role"]) == ("7", "handler")


def test_expired_token_is_invalid() -> None:
    old = datetime.now(UTC) - timedelta(hours=2)
    token = create_access_token(7, "handler", SECRET, 30, now=old)
    with pytest.raises(InvalidToken):
        decode_access_token(token, SECRET)


def test_token_signed_with_another_secret_is_invalid() -> None:
    token = create_access_token(7, "handler", "o" * 40, 30)
    with pytest.raises(InvalidToken):
        decode_access_token(token, SECRET)


def test_unsigned_alg_none_token_is_invalid() -> None:
    now = datetime.now(UTC)
    forged = jwt.encode(
        {"sub": "1", "role": "team_leader", "iat": now, "exp": now + timedelta(hours=1)},
        key=None,
        algorithm="none",
    )
    with pytest.raises(InvalidToken):
        decode_access_token(forged, SECRET)
