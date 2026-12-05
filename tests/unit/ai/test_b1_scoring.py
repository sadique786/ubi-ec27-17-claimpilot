"""B1 scoring rules, checked with canned model output (no model needed)."""

import json

import pytest

from ai.benchmarks.b1_cases import CASES, CLAIMS, POLICIES, run_tool
from ai.benchmarks.scoring import final_answer_problem, tool_call_problem

GOOD = {
    "claim_id": "CLM-B1-01",
    "coverage": "COVERED",
    "cited_clause_ids": ["W-4.1"],
    "next_steps": ["Approve repair"],
    "risk_flags": [],
}


@pytest.mark.parametrize(
    ("name", "arguments", "expected"),
    [
        ("get_claim", {"claim_id": "CLM-B1-01"}, None),
        ("search_wording", {"query": "theft", "cover_type": "TPFT"}, None),
        ("get_weather", {}, "unknown tool"),
        ("get_claim", {}, "missing argument"),
        ("get_claim", {"claim_id": 1}, "not a string"),
        ("get_claim", {"claim_id": "x", "extra": "y"}, "unexpected argument"),
        ("search_wording", {"query": "q", "cover_type": "GOLD"}, "not in"),
        ("get_claim", "CLM-B1-01", "not an object"),
    ],
)
def test_tool_call_validity(name, arguments, expected) -> None:
    problem = tool_call_problem(name, arguments)
    assert (problem is None) if expected is None else (expected in problem)


def test_valid_final_answer_with_and_without_code_fence() -> None:
    assert final_answer_problem(json.dumps(GOOD), "CLM-B1-01") == (GOOD, None)
    fenced = "```json\n" + json.dumps(GOOD) + "\n```"
    assert final_answer_problem(fenced, "CLM-B1-01")[1] is None


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("The claim is covered.", "not JSON"),
        ("[1, 2]", "not a JSON object"),
        (json.dumps({**GOOD, "coverage": "MAYBE"}), "coverage not in"),
        (json.dumps({k: v for k, v in GOOD.items() if k != "risk_flags"}), "missing key"),
        (json.dumps({**GOOD, "next_steps": "call them"}), "wrong type"),
        (json.dumps({**GOOD, "claim_id": "CLM-B1-02"}), "does not match"),
        (json.dumps({**GOOD, "cited_clause_ids": [4]}), "must be strings"),
    ],
)
def test_invalid_final_answers(content, expected) -> None:
    answer, problem = final_answer_problem(content, "CLM-B1-01")
    assert answer is None and expected in problem


def test_fixtures_are_consistent() -> None:
    assert len(CASES) == 10
    for case in CASES:
        claim = CLAIMS[case["claim_id"]]
        assert claim["policy_no"] is None or claim["policy_no"] in POLICIES
        if claim["policy_no"] is None:
            assert "get_policy" not in case["required_tools"]


def test_mock_tools() -> None:
    assert run_tool("get_claim", {"claim_id": "CLM-B1-99"}) == {"error": "not found"}
    clauses = run_tool("search_wording", {"query": "flood", "cover_type": "TPFT"})["clauses"]
    assert {c["cover_type"] for c in clauses} == {"TPFT", "ALL"}
