"""FR-G03: up to three repairers for covered damage to the insured car."""

import pytest

from core.coverage import COVER_CLAUSE
from core.repairers import WORK_NEEDED
from pipelines.generate import VEHICLES

pytestmark = pytest.mark.db


@pytest.fixture
def ask(client, handler_headers):
    def get(claim_id: str) -> dict:
        response = client.get(f"/api/v1/claims/{claim_id}/repairers", headers=handler_headers)
        assert response.status_code == 200, response.text
        return response.json()

    return get


@pytest.fixture
def claims(prepared_db) -> list[tuple]:
    with prepared_db.connect("admin") as admin:
        return admin.execute(
            "SELECT c.claim_id, c.loss_type, t.coverage_clause_ids, v.vehicle_make,"
            " c.estimated_amount > v.vehicle_value AND NOT c.third_party"
            " FROM claims c JOIN triage_scores t USING (claim_id)"
            " JOIN claims_triage_view v USING (claim_id) WHERE t.coverage_result = 'COVERED'"
            " ORDER BY claim_id"
        ).fetchall()


def own_damage(claims) -> list[tuple]:
    return [c for c in claims if c[1] in WORK_NEEDED and COVER_CLAUSE[c[1]] in c[2] and not c[4]]


def test_every_covered_damage_to_the_own_car_gets_three(ask, claims) -> None:
    expected = {claim[0] for claim in own_damage(claims)}
    assert expected
    for claim_id, *_ in claims:
        answer = ask(claim_id)
        assert len(answer["items"]) == (3 if claim_id in expected else 0), claim_id
        assert (answer["none_because"] is None) == (claim_id in expected), claim_id


def test_the_reasons_fit_the_claim_and_the_answer_stays_the_same(ask, claims) -> None:
    claim_id, loss_type, _, make, _ = next(c for c in own_damage(claims) if c[1] == "collision")
    answer = ask(claim_id)
    first = answer["items"][0]
    assert first["name"].startswith("Sample Bodyshop")
    assert first["reasons"][:2] == ["Repairs bodywork", f"Specialist for {make}"]
    assert ask(claim_id) == answer


def test_a_claim_with_the_special_investigations_unit_gets_none(
    client, leader_headers, propose, ask, claims
) -> None:
    claim_id = own_damage(claims)[0][0]
    assert ask(claim_id)["items"]
    approval = f"/api/v1/recommendations/{propose(claim_id, 'REFER_SIU')}/approve"
    assert client.post(approval, headers=leader_headers, json={}).status_code == 200
    answer = ask(claim_id)
    assert (answer["items"], "investigations" in answer["none_because"]) == ([], True)


def test_an_unknown_claim_is_404(client, handler_headers) -> None:
    response = client.get("/api/v1/claims/CLM-NONE/repairers", headers=handler_headers)
    assert response.status_code == 404


def test_there_are_three_repairers_for_every_work_and_make(prepared_db) -> None:
    with prepared_db.connect("claimpilot_app") as app:
        rows = app.execute("SELECT work, makes FROM repairers").fetchall()
    assert len(rows) == 24
    makes = {make for make, _, _ in VEHICLES}
    assert {make for _, own in rows for make in own} == makes  # no spelling mistake
    for work in set(WORK_NEEDED.values()):
        for make in makes:
            suitable = [own for kind, own in rows if kind == work and (not own or make in own)]
            assert len(suitable) >= 3, (work, make)
