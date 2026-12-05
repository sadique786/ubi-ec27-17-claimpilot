"""Default deny, error schema, request IDs, the start-up role guard (M1.4 AC 4-6)."""

import pytest
from fastapi.testclient import TestClient

from backend.app.db.session import UnsafeDatabaseRole
from backend.app.main import PUBLIC_PATHS, create_app
from backend.app.settings import Settings

pytestmark = pytest.mark.db


def test_every_non_public_route_requires_a_token(app, client) -> None:
    # The OpenAPI document lists every API operation (it is also what /docs shows),
    # so a new endpoint is covered by this test automatically.
    operations = [
        (method.upper(), path)
        for path, methods in app.openapi()["paths"].items()
        for method in methods
    ]
    assert {path for _, path in operations} >= PUBLIC_PATHS
    protected = [(method, path) for method, path in operations if path not in PUBLIC_PATHS]
    assert len(protected) >= 2, "expected protected routes"
    for method, path in protected:
        response = client.request(method, path.replace("{", "").replace("}", ""))
        assert response.status_code == 401, f"{method} {path} is not protected"


def test_health_is_public(client) -> None:
    assert client.get("/health").json() == {"status": "ok", "database": "ok"}


def test_unknown_path_uses_error_schema_and_request_id(client) -> None:
    response = client.get("/api/v1/nope")
    error = response.json()["error"]
    assert response.status_code == 404
    assert error["code"] == "NOT_FOUND"
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_incoming_request_id_is_kept_only_if_safe(client) -> None:
    kept = client.get("/health", headers={"X-Request-ID": "trace-123"})
    assert kept.headers["X-Request-ID"] == "trace-123"
    replaced = client.get("/health", headers={"X-Request-ID": "bad id <script>"})
    assert replaced.headers["X-Request-ID"] != "bad id <script>"


def test_unexpected_error_hides_internals(settings, caplog) -> None:
    app = create_app(settings)

    @app.get("/boom")
    def boom():
        raise RuntimeError("database password is hunter2 at /secret/path")

    response = TestClient(app, raise_server_exceptions=False).get("/boom")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert response.json()["error"]["message"] == "Internal server error"
    assert "hunter2" not in response.text and "Traceback" not in response.text
    assert response.headers["X-Request-ID"] == response.json()["error"]["request_id"]
    assert "hunter2" in caplog.text  # the detail is kept server-side for debugging


@pytest.mark.parametrize("role", ["claimpilot_owner", "claimpilot_pipeline", "admin"])
def test_backend_refuses_to_start_with_the_wrong_role(prepared_db, settings, role) -> None:
    wrong = Settings(
        database_url=prepared_db.sqlalchemy_url(role),
        jwt_secret=settings.jwt_secret.get_secret_value(),
    )
    with pytest.raises(UnsafeDatabaseRole):
        create_app(wrong)
