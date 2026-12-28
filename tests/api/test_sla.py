"""FR-G02: time targets of the first decision, per queue and as a filter of the queue."""

from datetime import UTC, datetime, timedelta

import pytest

from tests.api.test_new_claim import VALID, remove_online_claims  # noqa: F401 - autouse fixture

pytestmark = pytest.mark.db

API = "/api/v1"
CLAIM = "CLM-S-0005"
STATES = ("OVERDUE", "DUE_SOON", "DUE_LATER", "DECIDED_IN_TIME", "DECIDED_LATE")
SECOND, DAY = timedelta(seconds=1), timedelta(hours=24)


@pytest.fixture
def get(client, handler_headers):
    def fetch(path: str, **params) -> dict:
        response = client.get(API + path, headers=handler_headers, params=params)
        assert response.status_code == 200, response.text
        return response.json()

    return fetch


@pytest.fixture
def state_of(get):
    """The state that the filter finds, or None if the claim was not reported yet."""

    def find(claim_id: str, as_of: datetime | None = None) -> str | None:
        moment = {"as_of": as_of.isoformat()} if as_of else {}
        found = [s for s in STATES if get("/claims", q=claim_id, sla=s, **moment)["total"]]
        assert len(found) <= 1
        return found[0] if found else None

    return find


@pytest.fixture
def claim(get) -> dict:
    """A claim's report and due times."""
    (item,) = get("/claims", q=CLAIM)["items"]
    return {name: datetime.fromisoformat(item[name]) for name in ("reported_at", "sla_due_at")}


@pytest.fixture
def decide_at(client, leader_headers, propose, prepared_db):
    """Let the team leader decide, then set the time of the decision."""

    def decide(when: datetime, action: str = "CONFIRM_ROUTE", what: str = "approve") -> None:
        recommendation_id = propose(CLAIM, action)
        response = client.post(
            f"{API}/recommendations/{recommendation_id}/{what}",
            headers=leader_headers,
            json={"reason": "A reason"},
        )
        assert response.status_code == 200, response.text
        with prepared_db.connect("admin") as admin:
            admin.execute(
                "UPDATE recommendations SET decided_at = %s WHERE id = %s",
                (when, recommendation_id),
            )

    return decide


def test_the_table_and_the_queue_agree_at_any_time(get, claim, decide_at) -> None:
    decide_at(claim["sla_due_at"])
    every_claim = get("/claims", size=100)["items"]
    moments = [None, *sorted(claim["sla_due_at"] + n * DAY for n in (-30, -3, -1, 0, 1, 30))]
    seen = set()
    for as_of in moments:
        table = get("/metrics/sla", **({"as_of": as_of.isoformat()} if as_of else {}))
        moment = datetime.fromisoformat(table["as_of"])
        assert as_of is None or moment == as_of
        reported = [c for c in every_claim if datetime.fromisoformat(c["reported_at"]) <= moment]
        assert table["total_claims"] == len(reported)
        assert [(row["queue"], row["target_days"]) for row in table["items"]] == [
            ("FAST_TRACK", 2),
            ("STANDARD", 5),
            ("COMPLEX", 10),
        ]
        for row in table["items"]:
            numbers = {state: row[state.lower()] for state in STATES}
            of_queue = [c for c in reported if c["preliminary_route"] == row["queue"]]
            assert sum(numbers.values()) == len(of_queue)
            for state, number in numbers.items():
                filters = {"route": row["queue"], "sla": state, "as_of": table["as_of"]}
                assert get("/claims", **filters)["total"] == number
                seen.add(state) if number else None
    assert seen == set(STATES) - {"DECIDED_LATE"}


def test_the_limits_of_the_open_states(claim, state_of) -> None:
    due = claim["sla_due_at"]
    assert state_of(CLAIM, due + SECOND) == "OVERDUE"
    assert state_of(CLAIM, due) == "DUE_SOON"
    assert state_of(CLAIM, due - DAY) == "DUE_SOON"
    assert state_of(CLAIM, due - DAY - SECOND) == "DUE_LATER"
    assert state_of(CLAIM, claim["reported_at"]) == "DUE_LATER"
    assert state_of(CLAIM, claim["reported_at"] - SECOND) is None


@pytest.mark.parametrize(
    ("after_due", "state"),
    [(-DAY, "DECIDED_IN_TIME"), (0 * DAY, "DECIDED_IN_TIME"), (SECOND, "DECIDED_LATE")],
)
def test_a_decision_stops_the_clock(claim, decide_at, state_of, after_due, state) -> None:
    decided = claim["sla_due_at"] + after_due
    before = state_of(CLAIM, decided - SECOND)
    decide_at(decided)
    assert state_of(CLAIM) == state_of(CLAIM, decided) == state
    assert state_of(CLAIM, decided - SECOND) == before  # not made yet at that time


def test_a_rejection_does_not_stop_the_clock(claim, decide_at, state_of) -> None:
    due = claim["sla_due_at"]
    decide_at(due - DAY, what="reject")
    assert state_of(CLAIM) == "OVERDUE"
    decide_at(due + DAY)
    assert state_of(CLAIM) == "DECIDED_LATE"


def test_only_the_first_decision_counts(claim, decide_at, state_of) -> None:
    due = claim["sla_due_at"]
    decide_at(due - DAY, action="REQUEST_INFO")
    decide_at(due + DAY)
    assert state_of(CLAIM) == "DECIDED_IN_TIME"


def test_a_referred_claim_stays_in_the_queue_where_it_waited(get, claim, decide_at) -> None:
    before = get("/metrics/sla")["items"][0]
    decide_at(claim["sla_due_at"], action="REFER_SIU")
    after = get("/metrics/sla")["items"][0]
    assert after["decided_in_time"] == before["decided_in_time"] + 1
    assert after["overdue"] == before["overdue"] - 1


def test_a_claim_reported_now_is_in_time(client, handler_headers, state_of) -> None:
    response = client.post(f"{API}/claims/fnol", headers=handler_headers, json=VALID)
    assert response.status_code == 201, response.text
    assert state_of(response.json()["claim"]["claim_id"]) in ("DUE_SOON", "DUE_LATER")


@pytest.mark.parametrize("path", ["/metrics/sla", "/claims"])
@pytest.mark.parametrize("when", ["future", "2026-12-01T12:00:00", "yesterday"])
def test_bad_reference_times_are_422(client, handler_headers, path, when) -> None:
    if when == "future":
        when = (datetime.now(UTC) + timedelta(minutes=1)).isoformat()
    response = client.get(API + path, headers=handler_headers, params={"as_of": when})
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "query.as_of"
