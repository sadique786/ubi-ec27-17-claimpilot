"""GET /claims returns what the pipeline published (AC 3 of M1.4)."""

import pytest

from backend.app.api.claims import MAX_PAGE

pytestmark = pytest.mark.db


def _all_claims(client, headers, **params) -> list[dict]:
    response = client.get("/api/v1/claims", headers=headers, params={"size": 100, **params})
    assert response.status_code == 200
    return response.json()["items"]


def _db_count(prepared_db, where: str = "TRUE") -> int:
    with prepared_db.connect("admin") as conn:
        return conn.execute(f"SELECT count(*) FROM claims WHERE {where}").fetchone()[0]  # noqa: S608


def test_queue_returns_every_published_claim(client, handler_headers, prepared_db) -> None:
    body = client.get("/api/v1/claims", headers=handler_headers).json()
    assert body["total"] == _db_count(prepared_db)
    ids = {item["claim_id"] for item in _all_claims(client, handler_headers)}
    sample = {f"CLM-S-{n:04d}" for n in range(1, 31)} - {
        "CLM-S-0012",
        "CLM-S-0015",
        "CLM-S-0018",
        "CLM-S-0023",
    }
    assert sample <= ids  # the 26 sample claims the pipeline published


def test_orphan_claim_has_no_policy_or_cover_type(client, handler_headers) -> None:
    orphan = next(
        item for item in _all_claims(client, handler_headers) if item["claim_id"] == "CLM-S-0009"
    )
    assert (orphan["policy_no"], orphan["cover_type"]) == (None, None)


def test_known_claim_carries_policy_cover_type(client, handler_headers) -> None:
    claim = next(
        item for item in _all_claims(client, handler_headers) if item["claim_id"] == "CLM-S-0001"
    )
    assert claim["policy_no"] == "POL-S-0001"
    assert claim["cover_type"] == "TPFT"
    assert claim["status"] == "NEW"


def test_status_change_shows_at_once_without_touching_gold(
    client, handler_headers, prepared_db
) -> None:
    def set_status(status: str) -> None:
        with prepared_db.connect("claimpilot_app") as app:
            app.execute(
                "UPDATE claims SET status = %s WHERE claim_id = 'CLM-S-0002'",
                (status,),
            )

    def shown_status() -> str:
        items = _all_claims(client, handler_headers)
        return next(item["status"] for item in items if item["claim_id"] == "CLM-S-0002")

    assert shown_status() == "NEW"
    set_status("UNDER_TRIAGE")
    try:
        assert shown_status() == "UNDER_TRIAGE"
    finally:
        set_status("NEW")


def test_filter_by_loss_type(client, handler_headers, prepared_db) -> None:
    items = _all_claims(client, handler_headers, loss_type="theft")
    assert items and {item["loss_type"] for item in items} == {"theft"}
    assert len(items) == _db_count(prepared_db, "loss_type = 'theft'")


def test_filter_by_status(client, handler_headers, prepared_db) -> None:
    items = _all_claims(client, handler_headers, status="NEW")
    assert len(items) == _db_count(prepared_db, "status = 'NEW'")


def test_pages_cover_everything_once_newest_first(client, handler_headers, prepared_db) -> None:
    seen = []
    page = 1
    while True:
        body = client.get(
            "/api/v1/claims", headers=handler_headers, params={"page": page, "size": 10}
        ).json()
        if not body["items"]:
            break
        seen += body["items"]
        page += 1
    assert len(seen) == len({item["claim_id"] for item in seen}) == _db_count(prepared_db)
    times = [item["reported_at"] for item in seen]
    assert times == sorted(times, reverse=True)


def test_last_allowed_page_is_empty_not_an_error(client, handler_headers) -> None:
    params = {"page": MAX_PAGE, "size": 100}
    response = client.get("/api/v1/claims", headers=handler_headers, params=params)
    assert response.status_code == 200 and response.json()["items"] == []


@pytest.mark.parametrize(
    "params",
    [
        {"status": "LOST"},
        {"loss_type": "meteor"},
        {"page": 0},
        {"page": 10**18},
        {"size": 101},
    ],
)
def test_invalid_query_is_422_with_error_schema(client, handler_headers, params) -> None:
    response = client.get("/api/v1/claims", headers=handler_headers, params=params)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"] and all("field" in d and "problem" in d for d in error["details"])
