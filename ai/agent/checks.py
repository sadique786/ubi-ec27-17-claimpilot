"""Checks on the agent's reply (ADR-006). Code decides what counts as a proposal.

A problem sends the reply back to the model with the reason. A warning lets the proposal
through, and the team leader reads it first.
"""

import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from ai.agent.prompt import TOOL_ARGUMENTS
from ai.rag.answer import new_numbers

COVERAGE_RESULTS = ("COVERED", "NOT_COVERED", "REFER")
MAX_TEXT = 1000  # characters of one text field
MAX_NEXT_STEPS = 5
_CLAUSE_ID = re.compile(r"\b(?:PW|CM)-\w+\.\d+")


@dataclass(frozen=True)
class Toolbox:
    """The look-ups of one run, and what the rules allow the agent to propose."""

    tools: Mapping[str, Callable[[str], dict]]  # each takes its one argument, and only reads
    actions: tuple[str, ...]
    warning: str | None = None
    # Next steps with these words are left out: the record already answers them. With the reason.
    settled: Mapping[str, str] = field(default_factory=dict)
    missing: str | None = None  # the fact that the next steps have to ask for


@dataclass(frozen=True)
class Case:
    """What the agent has to know about its claim before the first look-up."""

    claim_id: str
    description: str
    has_policy: bool
    coverage_result: str  # of the rules, like the clause IDs
    rule_clause_ids: tuple[str, ...]
    # Called once, with the exclusion that the description mentions (or None).
    open_toolbox: Callable[[str | None], Toolbox]


@dataclass(frozen=True)
class Proposal:
    action: str
    coverage_result: str
    coverage_statement: str
    reason: str
    citations: tuple[dict, ...]  # {"clause_id", "title", "text"}, as the search returned them
    next_steps: tuple[str, ...]
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class Evidence:
    """What this run has looked up so far."""

    looked_up: frozenset[str]  # tools that answered without an error
    clauses: Mapping[str, dict]  # by clause ID
    texts: tuple[str, ...]  # everything the tools returned


def storable(value: Any) -> Any:
    """Without the characters that PostgreSQL cannot store: NUL and broken Unicode."""
    if isinstance(value, str):
        return value.replace("\0", "").encode("utf-8", "ignore").decode("utf-8")
    if isinstance(value, list):
        return [storable(item) for item in value]
    if isinstance(value, dict):
        return {storable(key): storable(item) for key, item in value.items()}
    return value


def read_reply(content: str, done_reason: str | None) -> tuple[dict | None, str]:
    """The fields of the reply, or None and what is wrong with it."""
    if done_reason == "length":
        return None, "The reply was too long and was cut off"
    try:
        # Cleaned again after parsing: an escape such as \u0000 is plain text until then.
        reply = storable(json.loads(content[content.find("{") : content.rfind("}") + 1]))
    except ValueError:
        return None, "The reply is not a JSON object"
    for name in ("coverage_statement", "reason"):
        if not _is_text(reply.get(name)):
            return None, f"{name} must be a text of 1 to {MAX_TEXT} characters"
    steps = reply.get("next_steps")
    if not (isinstance(steps, list) and 1 <= len(steps) <= MAX_NEXT_STEPS):
        return None, f"next_steps must be a list of 1 to {MAX_NEXT_STEPS} texts"
    if not all(_is_text(step) for step in steps):
        return None, "next_steps must hold only texts"
    ids = reply.get("clause_ids")
    if not (isinstance(ids, list) and ids and all(isinstance(i, str) for i in ids)):
        return None, "clause_ids must name at least one policy clause"
    if reply.get("coverage_result") not in COVERAGE_RESULTS:
        return None, "coverage_result must be one of " + ", ".join(COVERAGE_RESULTS)
    return reply, ""


def _is_text(value: object) -> bool:
    return isinstance(value, str) and 0 < len(value.strip()) and len(value) <= MAX_TEXT


def check(
    reply: dict, case: Case, toolbox: Toolbox, evidence: Evidence
) -> tuple[Proposal | None, str]:
    """The proposal with its warnings, or None and what the model has to correct."""
    missing = [
        name
        for name in TOOL_ARGUMENTS
        if name not in evidence.looked_up and (name != "get_policy" or case.has_policy)
    ]
    if missing:
        return None, f"Look-ups are missing. Call {', '.join(missing)} now, before you reply"
    if not any(clause_id.startswith("CM-") for clause_id in evidence.clauses):
        return None, (
            "The claims manual was not searched. Call search_wording now, in your own words, for "
            "the evidence or the next step, before you reply"
        )

    texts = [reply["coverage_statement"], reply["reason"], *reply["next_steps"]]
    listed = set(reply["clause_ids"])
    mentioned = set(_CLAUSE_ID.findall("\n".join(texts)))
    # A clause may refer to another one, so the text may repeat an ID that a look-up contains.
    known = set(_CLAUSE_ID.findall("\n".join(evidence.texts)))
    unknown = (listed - evidence.clauses.keys()) | (mentioned - known)
    if unknown:
        return None, f"{', '.join(sorted(unknown))}: not found by search_wording in this run"
    if not any(clause_id.startswith("PW-") for clause_id in listed):
        return None, "clause_ids must name a clause of the policy wording (PW-...)"
    if reply.get("action") not in toolbox.actions:
        return None, "action must be one of " + ", ".join(toolbox.actions)

    # Left out here, not sent back: a run has only one or two calls left at this point.
    steps = [s for s in reply["next_steps"] if not any(w in s.lower() for w in toolbox.settled)]
    if toolbox.missing and not any(toolbox.missing in step.lower() for step in steps):
        steps.insert(0, f"Ask for {toolbox.missing}.")
    if not steps:
        return None, f"next_steps ask only for what is known: {'; '.join(toolbox.settled.values())}"

    warnings = [toolbox.warning] if toolbox.warning else []
    if reply["coverage_result"] != case.coverage_result:
        warnings.append(
            f"The agent says {reply['coverage_result']}, but the rules say {case.coverage_result}."
        )
    if not listed.intersection(case.rule_clause_ids):
        warnings.append(
            "The agent cites none of the clauses that the rules used: "
            f"{', '.join(case.rule_clause_ids)}."
        )
    numbers = new_numbers("\n".join(texts), list(evidence.texts))
    if numbers:
        warnings.append(f"No look-up contains these numbers: {', '.join(sorted(numbers))}.")

    named = listed | mentioned
    return (
        Proposal(
            action=reply["action"],
            coverage_result=reply["coverage_result"],
            coverage_statement=reply["coverage_statement"].strip(),
            reason=reply["reason"].strip(),
            citations=tuple(
                {"clause_id": c["clause_id"], "title": c["title"], "text": c["text"]}
                for clause_id, c in evidence.clauses.items()
                if clause_id in named
            ),
            next_steps=tuple(step.strip() for step in steps),
            warnings=tuple(warnings),
        ),
        "",
    )
