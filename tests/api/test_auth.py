"""Login, token checks and /auth/me (AC 1 and 2 of M1.4; ER-F)."""

import time
from datetime import UTC, datetime, timedelta

import pytest

from backend.app.security import create_access_token
from tests.api.conftest import login

pytestmark = pytest.mark.db


@pytest.mark.parametrize(
    ("username", "role"), [("handler1", "handler"), ("teamlead1", "team_leader")]
)
def test_login_returns_a_token_for_each_role(client, username: str, role: str) -> None:
    response = login(client, username)
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 30 * 60
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.json() == {"id": me.json()["id"], "username": username, "role": role}


def test_unknown_user_and_wrong_password_look_identical(client) -> None:
    wrong_password = login(client, "handler1", "not-the-password")
    unknown_user = login(client, "nobody", "not-the-password")
    null_character = login(client, "handler1\x00", "handler-password-123")
    for response in (wrong_password, unknown_user, null_character):
        assert response.status_code == 401
        assert response.json()["error"]["message"] == "Incorrect username or password"
        assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_inactive_user_cannot_log_in_or_use_an_old_token(client, prepared_db) -> None:
    with prepared_db.connect("claimpilot_owner") as owner:
        owner.execute(
            "INSERT INTO users (username, password_hash, role) SELECT 'inactive1',"
            " password_hash, 'handler' FROM users WHERE username = 'handler1'"
            " ON CONFLICT DO NOTHING"
        )
    token = login(client, "inactive1", "handler-password-123").json()["access_token"]
    with prepared_db.connect("claimpilot_owner") as owner:
        owner.execute("UPDATE users SET is_active = false WHERE username = 'inactive1'")

    assert login(client, "inactive1", "handler-password-123").status_code == 401
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 401


def _me(client, token: str):
    return client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})


def test_missing_token_is_401(client) -> None:
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_tampered_token_is_401(client, handler_headers) -> None:
    token = handler_headers["Authorization"].removeprefix("Bearer ")
    header, payload, signature = token.split(".")
    tampered = f"{header}.{payload}.{signature[:-2]}{'AA' if signature[-2:] != 'AA' else 'BB'}"
    assert _me(client, tampered).status_code == 401


def test_expired_token_is_401(client, settings) -> None:
    old = datetime.now(UTC) - timedelta(hours=1)
    secret = settings.jwt_secret.get_secret_value()
    assert _me(client, create_access_token(1, "handler", secret, 30, now=old)).status_code == 401


def test_an_active_user_is_signed_out_when_the_token_expires(client, settings) -> None:
    # Intended: a session ends 30 minutes after sign-in, and requests do not extend it.
    # This one has at most three seconds left, and the user keeps working.
    signed_in = datetime.now(UTC) - timedelta(minutes=30) + timedelta(seconds=3)
    token = create_access_token(1, "handler", settings.jwt_secret.get_secret_value(), 30, signed_in)
    answers = []
    give_up = time.monotonic() + 10
    while 401 not in answers and time.monotonic() < give_up:
        answers.append(_me(client, token).status_code)
        time.sleep(0.2)
    assert len(answers) > 2, "the session should still work at first"
    assert answers == [200] * (len(answers) - 1) + [401]


def test_token_for_a_user_that_does_not_exist_is_401(client, settings) -> None:
    secret = settings.jwt_secret.get_secret_value()
    assert _me(client, create_access_token(999999, "team_leader", secret, 30)).status_code == 401


def test_login_validation_error_never_echoes_the_password(client) -> None:
    response = client.post("/api/v1/auth/token", data={"password": "secret-value-xyz"})
    assert response.status_code == 422
    assert "secret-value-xyz" not in response.text
