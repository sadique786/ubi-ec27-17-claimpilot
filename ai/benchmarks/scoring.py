"""Pure scoring rules for B1: is a tool call valid, is the final answer valid JSON.

No I/O, so the rules are unit-tested with canned model responses (tests/unit/ai/).
"""

import json
from typing import Any

from .b1_cases import COVERAGE_VALUES, TOOLS

_TOOL_PARAMS = {t["function"]["name"]: t["function"]["parameters"] for t in TOOLS}

FINAL_ANSWER_KEYS = {
    "claim_id": str,
    "coverage": str,
    "cited_clause_ids": list,
    "next_steps": list,
    "risk_flags": list,
}


def tool_call_problem(name: str, arguments: Any) -> str | None:
    """None when the call names a real tool with valid arguments, otherwise the reason."""
    if name not in _TOOL_PARAMS:
        return f"unknown tool {name!r}"
    if not isinstance(arguments, dict):
        return "arguments are not an object"
    schema = _TOOL_PARAMS[name]
    for key in schema["required"]:
        if key not in arguments:
            return f"missing argument {key!r}"
    for key, value in arguments.items():
        spec = schema["properties"].get(key)
        if spec is None:
            return f"unexpected argument {key!r}"
        if not isinstance(value, str):
            return f"argument {key!r} is not a string"
        if "enum" in spec and value not in spec["enum"]:
            return f"argument {key!r} not in {spec['enum']}"
    return None


def strip_code_fence(text: str) -> str:
    """Accept ```json ... ``` around the answer; many small models add it."""
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    return text.strip()


def final_answer_problem(content: str, claim_id: str) -> tuple[dict | None, str | None]:
    """Parse and check the final answer. Returns (answer, None) or (None, reason)."""
    try:
        answer = json.loads(strip_code_fence(content))
    except json.JSONDecodeError as exc:
        return None, f"not JSON: {exc.msg}"
    if not isinstance(answer, dict):
        return None, "not a JSON object"
    for key, kind in FINAL_ANSWER_KEYS.items():
        if key not in answer:
            return None, f"missing key {key!r}"
        if not isinstance(answer[key], kind):
            return None, f"{key!r} has the wrong type"
    if answer["claim_id"] != claim_id:
        return None, "claim_id does not match the claim"
    if answer["coverage"] not in COVERAGE_VALUES:
        return None, f"coverage not in {COVERAGE_VALUES}"
    if not all(
        isinstance(item, str)
        for key in ("cited_clause_ids", "next_steps", "risk_flags")
        for item in answer[key]
    ):
        return None, "list items must be strings"
    return answer, None
