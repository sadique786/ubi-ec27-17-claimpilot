"""M3.2: queue filters, search and sorting; one claim; its history; policies."""

import itertools
import json

import pytest

pytestmark = pytest.mark.db

CLAIMS = "/api/v1/claims"


def queue(client, headers, **params) -> list[dict]:
    response = client.get(CLAIMS, headers=headers, params={"size": 100, **params})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == len(body["items"])  # the sample fits on one page
    return body["items"]


@pytest.fixture
def decided_claim(prepared_db):
    """CLM-S-0001 with an approved decision that differs from its preliminary route."""
    with prepared_db.connect("claimpilot_app") as app:
        app.execute(
            "UPDATE claims SET status = 'DISPOSITIONED', disposition = 'SIU_REFERRAL',"
            " updated_by = (SELECT id FROM users WHERE username = 'teamlead1'),"
            " updated_at = now(), version = 2 WHERE claim_id = 'CLM-S-0001'"
        )
    yield "CLM-S-0001"
    with prepared_db.connect("claimpilot_app") as app:
        app.execute(
            "UPDATE claims SET status = 'NEW', disposition = NULL, updated_by = NULL,"
            " updated_at = NULL, version = 1 WHERE claim_id = 'CLM-S-0001'"
        )


# --- queue --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("parameter", "field"),
    [
        ("route", "preliminary_route"),
        ("queue", "preliminary_route"),  # nothing is decided yet
        ("cover_type", "cover_type"),
        ("loss_type", "loss_type"),
    ],
)
def test_each_filter_returns_exactly_the_matching_claims(
    client, handler_headers, parameter, field
) -> None:
    everything = queue(client, handler_headers)
    values = {claim[field] for claim in everything} - {None}
    assert len(values) >= 2
    for value in values:
        expected = [claim for claim in everything if claim[field] == value]
        assert queue(client, handler_headers, **{parameter: value}) == expected


def test_filters_combine_with_and(client, handler_headers) -> None:
    everything = queue(client, handler_headers)
    fields = ("preliminary_route", "cover_type", "loss_type")
    values = [sorted({claim[field] for claim in everything} - {None}) for field in fields]
    non_empty = 0
    for route, cover_type, loss_type in itertools.product(*values):
        expected = [
            claim
            for claim in everything
            if tuple(claim[field] for field in fields) == (route, cover_type, loss_type)
        ]
        found = queue(
            client, handler_headers, route=route, cover_type=cover_type, loss_type=loss_type
        )
        assert found == expected
        non_empty += bool(found)
    assert non_empty >= 2


def test_queue_follows_the_decision_and_route_does_not(
    client, handler_headers, decided_claim
) -> None:
    def ids(**params) -> set[str]:
        return {claim["claim_id"] for claim in queue(client, handler_headers, **params)}

    (decided,) = queue(client, handler_headers, queue="SIU_REFERRAL")
    assert decided["claim_id"] == decided_claim
    route = decided["preliminary_route"]
    assert decided_claim in ids(route=route)
    assert decided_claim not in ids(queue=route)


def test_search_finds_claim_policy_and_registration(client, handler_headers) -> None:
    detail = client.get(f"{CLAIMS}/CLM-S-0001", headers=handler_headers).json()
    registration = detail["vehicle"]["registration"]
    policy_no = detail["claim"]["policy_no"]
    searches = (
        "CLM-S-0001",
        "clm-s-0001",
        "  S-0001 ",
        policy_no,
        registration,
        registration.replace(" ", "").lower(),
    )
    for text in searches:
        found = {claim["claim_id"] for claim in queue(client, handler_headers, q=text)}
        assert "CLM-S-0001" in found, text
    assert len(queue(client, handler_headers, q="CLM-S-0001")) == 1


@pytest.mark.parametrize("text", ["%", "_", "\\", "' OR 1=1 --", "no such claim"])
def test_search_treats_special_characters_as_text(client, handler_headers, text) -> None:
    assert queue(client, handler_headers, q=text) == []


def test_blank_search_is_no_filter(client, handler_headers) -> None:
    assert queue(client, handler_headers, q="  ") == queue(client, handler_headers)


@pytest.mark.parametrize(
    "params",
    [
        {"q": "a\x00b"},
        {"q": "x" * 51},
        {"queue": "LOST"},
        {"route": "SIU_REFERRAL"},  # a decision, never a preliminary route
        {"cover_type": "ALL"},
        {"sort": "claim_id; DROP TABLE claims"},
    ],
)
def test_bad_queue_parameters_are_422(client, handler_headers, params) -> None:
    response = client.get(CLAIMS, headers=handler_headers, params=params)
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == f"query.{next(iter(params))}"


def test_sort_orders(client, handler_headers) -> None:
    newest = queue(client, handler_headers)
    assert newest == queue(client, handler_headers, sort="newest")
    due = queue(client, handler_headers, sort="due_soonest")
    assert due == sorted(newest, key=lambda claim: (claim["sla_due_at"], claim["claim_id"]))
    score = queue(client, handler_headers, sort="highest_score")
    assert score == sorted(newest, key=lambda claim: (-claim["score"], claim["claim_id"]))


# --- one claim ----------------------------------------------------------------------


def test_every_claim_opens_and_agrees_with_the_queue(client, handler_headers) -> None:
    for row in queue(client, handler_headers):
        response = client.get(f"{CLAIMS}/{row['claim_id']}", headers=handler_headers)
        assert response.status_code == 200, response.text
        detail = response.json()
        assert set(detail) == {"claim", "policy", "vehicle", "assessment", "workflow"}
        assessment = detail["assessment"]
        assert sum(assessment["score_points"].values()) == assessment["score"] == row["score"]
        assert assessment["preliminary_route"] == row["preliminary_route"]
        assert [i["code"] for i in assessment["indicators"]] == row["indicator_codes"]
        assert detail["workflow"]["sla_due_at"] == row["sla_due_at"]
        assert detail["claim"]["estimated_amount"] == row["estimated_amount"]
        assert (detail["policy"] is None) == (row["policy_no"] is None)


def test_orphan_claim_has_no_policy_and_no_vehicle(client, handler_headers) -> None:
    detail = client.get(f"{CLAIMS}/CLM-S-0009", headers=handler_headers).json()
    assert (detail["policy"], detail["vehicle"]) == (None, None)
    assert detail["assessment"]["preliminary_route"]


def test_decision_and_rule_result_stay_apart(client, handler_headers, decided_claim) -> None:
    detail = client.get(f"{CLAIMS}/{decided_claim}", headers=handler_headers).json()
    assert detail["workflow"]["disposition"] == "SIU_REFERRAL"
    assert detail["workflow"]["updated_by"] == "teamlead1"
    assert detail["workflow"]["version"] == 2
    assert detail["assessment"]["preliminary_route"] != "SIU_REFERRAL"


@pytest.mark.parametrize("path", ["/claims/{}", "/claims/{}/audit", "/policies/{}"])
def test_unknown_and_malformed_ids(client, handler_headers, path) -> None:
    def status(record_id: str) -> int:
        return client.get("/api/v1" + path.format(record_id), headers=handler_headers).status_code

    assert status("NOT-THERE") == 404
    assert status("bad%00id") == 422
    assert status("x" * 41) == 422


# --- policy -------------------------------------------------------------------------


def test_policy_with_vehicle(client, handler_headers) -> None:
    body = client.get("/api/v1/policies/POL-S-0001", headers=handler_headers).json()
    assert body["policy"]["policy_no"] == "POL-S-0001"
    assert body["policy"]["cover_type"] == "TPFT"
    assert body["vehicle"]["registration"]
    claim = client.get(f"{CLAIMS}/CLM-S-0001", headers=handler_headers).json()
    assert {key: claim[key] for key in ("policy", "vehicle")} == body


def test_driver_age_is_in_no_response(app, client, handler_headers) -> None:
    assert "driver_age" not in json.dumps(app.openapi())
    for path in ("/claims", "/claims/CLM-S-0001", "/policies/POL-S-0001"):
        assert "driver_age" not in client.get("/api/v1" + path, headers=handler_headers).text


# --- history ------------------------------------------------------------------------


def test_history_newest_first_with_paging(client, handler_headers, prepared_db) -> None:
    url = f"{CLAIMS}/CLM-S-0004/audit"
    assert client.get(url, headers=handler_headers).json() == {
        "items": [],
        "total": 0,
        "page": 1,
        "size": 25,
    }
    insert = (
        "INSERT INTO audit_log (actor_id, actor_type, action, entity_type, entity_id, after,"
        " request_id) VALUES ({}, %s, %s, %s, 'CLM-S-0004', '{{\"status\": \"NEW\"}}', 'req-1')"
    )
    handler_id = "(SELECT id FROM users WHERE username = 'handler1')"
    with prepared_db.connect("claimpilot_app") as app:
        app.execute(insert.format(handler_id), ("user", "FIRST", "claim"))
        app.execute(insert.format("NULL"), ("system", "SECOND", "claim"))
        app.execute(insert.format("NULL"), ("system", "OTHER", "recommendation"))

    body = client.get(url, headers=handler_headers).json()
    assert [(i["action"], i["actor_type"], i["actor"]) for i in body["items"]] == [
        ("SECOND", "system", None),
        ("FIRST", "user", "handler1"),
    ]
    assert body["items"][0]["after"] == {"status": "NEW"}
    second_page = client.get(url, headers=handler_headers, params={"page": 2, "size": 1}).json()
    assert [i["action"] for i in second_page["items"]] == ["FIRST"]
    assert second_page["total"] == 2
