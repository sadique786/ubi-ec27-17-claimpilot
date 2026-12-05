"""Passwords and tokens, in one place (bcrypt + PyJWT, ADR-002).

Every password check and every token check in the backend goes through these functions.
"""

from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

ALGORITHM = "HS256"
BCRYPT_MAX_BYTES = 72  # bcrypt ignores (newer versions reject) anything longer

# Used when the username does not exist, so the response takes as long as a real check.
# Without it, a fast "unknown user" response would reveal which usernames exist (timing).
_DUMMY_HASH = bcrypt.hashpw(b"not-a-real-password", bcrypt.gensalt()).decode()


class InvalidToken(Exception):
    """Token missing, malformed, tampered with or expired. Always mapped to 401."""


def hash_password(password: str) -> str:
    encoded = password.encode()
    if len(encoded) > BCRYPT_MAX_BYTES:
        raise ValueError(f"password longer than {BCRYPT_MAX_BYTES} bytes")
    return bcrypt.hashpw(encoded, bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str | None) -> bool:
    """Constant-shape check: always runs bcrypt once, even for an unknown user."""
    encoded = password.encode()
    if len(encoded) > BCRYPT_MAX_BYTES:
        encoded = b""  # cannot match; still spend the bcrypt time below
    target = (password_hash or _DUMMY_HASH).encode()
    matches = bcrypt.checkpw(encoded, target)
    return matches and password_hash is not None


def create_access_token(
    user_id: int, role: str, secret: str, expire_minutes: int, now: datetime | None = None
) -> str:
    issued = now or datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "role": role,
        "iat": issued,
        "exp": issued + timedelta(minutes=expire_minutes),
    }
    return jwt.encode(claims, secret, algorithm=ALGORITHM)


def decode_access_token(token: str, secret: str) -> dict:
    try:
        # algorithms is a fixed list: a token claiming "none" or another algorithm fails.
        return jwt.decode(
            token, secret, algorithms=[ALGORITHM], options={"require": ["exp", "sub", "iat"]}
        )
    except jwt.PyJWTError as error:
        raise InvalidToken(str(error)) from None
