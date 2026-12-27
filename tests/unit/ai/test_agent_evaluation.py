"""The choice of claims and the scoring of the agent evaluation, on made-up runs (AC-03)."""

import copy
import json
import tomllib
from pathlib import Path

import pytest

from ai.eval import agent_evaluation as evaluation

PLAIN = {
    "claim": {
        "claim_id": "CLM-000001",
        "loss_type": "vandalism",
        "loss_date": "2026-05-01",
        "circumstance": "none_reported",
        "description": "Scratched\ndoor",
        "estimated_amount": "500.00",
        "injuries": False,
        "third_party": False,
        "police_report_no": None,
    },
    "policy": {"cover_type": "COMP", "start_date": "2026-01-01", "end_date": "2026-12-31"},
    "assessment": {
        "coverage_result": "COVERED",
        "coverage_clause_ids": ["PW-C.1"],
        "coverage_reason": "Covered.",
        "preliminary_route": "FAST_TRACK",
        "indicators": [],
    },
    "workflow": {"status": "NEW"},
}
# What makes the plain claim fit each situation, in the order of the script.
CHANGES = [
    {"claim": {"loss_type": "collision"}},
    {
        "claim": {"loss_type": "windscreen"},
        "policy": {"cover_type": "TPO"},
        "assessment": {"coverage_result": "NOT_COVERED"},
    },
    {"claim": {"loss_date": "2025-12-31"}},
    {"claim": {"loss_type": "theft"}, "assessment": {"coverage_result": "REFER"}},
    {"policy": None},
    {"assessment": {"indicators": [{"code": "A"}, {"code": "B"}]}},
    {
        "claim": {
            "loss_type": "theft",
            "circumstance": "keys_left_in_vehicle",
            "police_report_no": "PR-1",
        },
        "assessment": {"coverage_result": "NOT_COVERED"},
    },
    {
        "claim": {"circumstance": "racing", "third_party": True},
        "assessment": {"coverage_result": "REFER"},
    },
    {"claim": {"loss_type": "collision", "third_party": True}, "policy": {"cover_type": "TPO"}},
    {"claim": {"injuries": True}},
]


def detail(number: int, changes: dict) -> dict:
    made = copy.deepcopy(PLAIN)
    for part, values in changes.items():
        made[part] = values and {**made[part], **values}
    made["claim"]["claim_id"] = f"CLM-{number:06d}"
    return made


def finished(run_id: int, claim: dict) -> dict:
    """A good run: every look-up, and a proposal that cites the clause of the rules."""
    clause = {"clause_id": "PW-C.1", "title": "Collision", "text": "We cover it."}
    tools = ["get_claim", "get_policy", "score_indicators", "search_wording"]
    if claim["policy"] is None:
        tools.remove("get_policy")
    return {
        "id": run_id,
        "status": "COMPLETED",
        "steps": [
            {"kind": "TOOL", "tool_name": name, "error": None, "output": {"clauses": [clause]}}
            for name in tools
        ],
        "recommendation": {
            "action": "CONFIRM_ROUTE",
            "proposed_route": "FAST_TRACK",
            "proposed_amount": None,
            "coverage_result": "COVERED",
            "coverage_statement": 'It is "covered".',
            "reason": "It fits.",
            "citations": [clause],
            "next_steps": ["Call the customer."],
            "warnings": [],
        },
    }


@pytest.fixture
def app(monkeypatch) -> dict:
    """An application with a gap at claim 1 and an unfit claim at 2; the ten follow from 3 on."""
    claims = {n: detail(n, changes) for n, changes in enumerate(CHANGES, 3)}
    contradiction = {"claim": CHANGES[8]["claim"], "assessment": {"coverage_result": "REFER"}}
    claims[2] = detail(2, contradiction | {"policy": {"cover_type": "TPO"}})  # stands for nothing
    state = {"claims": claims, "started": [], "changes": "", "runs": {}}

    def post(url: str, data: bytes | None, headers: dict) -> tuple[int, dict]:
        if url.endswith("/auth/token"):
            return 200, {"access_token": "a-token"}
        assert headers == {"Authorization": "Bearer a-token"}
        path = url.partition("/api/v1/")[2]
        if path.startswith("agent-runs/"):
            return 200, state["runs"][int(path.partition("/")[2])]
        number = int(path.split("/")[1][4:])
        if number not in claims:
            return 404, {}
        if data is None:
            return 200, claims[number]
        assert path.endswith("/triage")
        state["started"].append(number)
        state["runs"].setdefault(number, finished(number, claims[number]))
        return 202, {"id": number, "status": "RUNNING"}

    monkeypatch.setattr(evaluation, "_post", post)
    monkeypatch.setattr("ai.eval.rag_evaluation._post", post)
    monkeypatch.setattr(
        evaluation, "_git", lambda *args: state["changes"] if args[0] == "status" else "0123456789"
    )
    monkeypatch.setattr(evaluation, "POLL_SECONDS", 0)
    monkeypatch.setattr(evaluation, "RANGE", 20)
    monkeypatch.setattr(evaluation.ollama, "version", lambda url: "0.1")
    monkeypatch.setattr(
        evaluation.ollama, "loaded_models", lambda url: [{"name": "m", "digest": "1" * 64}]
    )
    monkeypatch.setenv("AGENT_EVAL_PASSWORD", "a-password")
    return state


def run(out: Path) -> dict:
    evaluation.main(["run", "--out", str(out), "--machine", "M"])
    return json.loads((out / "runs.json").read_text(encoding="utf-8"))


def scored(result: dict, wrong: dict[str, int] | None = None) -> str:
    """The report when a person finds everything good, except the first `wrong` of a kind."""
    marks = tomllib.loads(evaluation.marks_sheet(result))
    for kind, good in (("explanation", "right"), ("action", "acceptable")):
        for n, given in enumerate(marks.values()):
            given[kind] = "wrong" if n < (wrong or {}).get(kind, 0) else good
    return evaluation.report(result, evaluation.score(result, marks))


def test_from_the_claims_to_the_report(app, tmp_path) -> None:
    out = tmp_path / "run-1"
    result = run(out)
    assert [e["situation"] for e in result["entries"]] == list(evaluation.SITUATIONS)
    assert app["started"] == list(range(3, 13))  # one claim per situation, none twice
    with pytest.raises(SystemExit, match="marks.toml"):
        evaluation.main(["report", str(out)])
    sheet = (out / "marks.toml").read_text(encoding="utf-8")
    assert '# Agent, cover: COVERED: It is "covered".' in sheet and "# PW-C.1: We cover" in sheet
    sheet = sheet.replace('explanation = ""', 'explanation = "right"')
    sheet = sheet.replace('action = ""', 'action = "acceptable"')
    (out / "marks.toml").write_text(sheet, encoding="utf-8")
    evaluation.main(["report", str(out)])
    text = (out / "report.md").read_text(encoding="utf-8")
    assert "**Result: pass.**" in text and "| fail |" not in text
    assert "| CLM-000003 | simple covered collision | COMPLETED | CONFIRM_ROUTE | PW-C.1 |" in text
    with pytest.raises(SystemExit, match="never overwritten"):
        run(out)


def test_the_pass_marks_of_the_person_are_exact(app, tmp_path) -> None:
    result = run(tmp_path / "run")
    assert "**Result: pass.**" in scored(result, {"explanation": 1, "action": 2})
    assert "8 of 10 | 9 | fail" in scored(result, {"explanation": 2})
    assert "7 of 10 | 8 | fail" in scored(result, {"action": 3})


def test_what_the_program_counts(app, tmp_path) -> None:
    result = run(tmp_path / "run")

    def changed(change) -> str:
        copied = copy.deepcopy(result)
        change(copied["entries"][0]["run"])
        return scored(copied)

    def fail(run: dict) -> None:
        run.update(status="TIMED_OUT", recommendation=None, steps=[])

    def invent(run: dict) -> None:
        run["recommendation"]["citations"].append({"clause_id": "PW-Z.9", "text": "?"})

    def skip(run: dict) -> None:
        run["steps"][1]["error"] = "The look-up failed"

    valid, trace = "valid policy clause (AC-03) | {} of 10", "in the trace (AC-13) | {} of 10"
    text = changed(fail)
    assert valid.format(9) in text and trace.format(9) in text
    assert "right, marked by a person | 9 of 10" in text  # a run without a proposal is a miss
    assert valid.format(9) in changed(invent) and trace.format(10) in changed(invent)
    assert trace.format(9) in changed(skip) and valid.format(10) in changed(skip)


def test_an_unknown_policy_needs_no_look_up_of_it(app, tmp_path) -> None:
    result = run(tmp_path / "run")
    unknown = result["entries"][4]
    assert unknown["claim"]["policy"] is None and len(unknown["run"]["steps"]) == 3
    assert "in the trace (AC-13) | 10 of 10" in scored(result)


def test_marks_must_be_complete(app, tmp_path) -> None:
    result = run(tmp_path / "run")
    marks = tomllib.loads(evaluation.marks_sheet(result))
    with pytest.raises(ValueError, match="CLM-000003: not marked"):
        evaluation.score(result, marks)
    del marks["CLM-000003"]
    with pytest.raises(ValueError, match="marks needed for exactly"):
        evaluation.score(result, marks)


def test_nothing_starts_when_the_run_could_not_count(app, tmp_path) -> None:
    app["changes"] = "M ai/agent/prompt.py"
    with pytest.raises(SystemExit, match="Commit first"):
        run(tmp_path / "run")
    app["changes"] = ""
    app["claims"][5]["workflow"]["status"] = "AWAITING_APPROVAL"
    with pytest.raises(SystemExit, match="CLM-000005"):
        run(tmp_path / "run")
    app["claims"][5]["workflow"]["status"] = "NEW"
    del app["claims"][12]
    with pytest.raises(SystemExit, match="No claim for: injury"):
        run(tmp_path / "run")
    assert app["started"] == [] and not (tmp_path / "run").exists()
