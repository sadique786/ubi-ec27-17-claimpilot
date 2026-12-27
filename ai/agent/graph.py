"""The triage agent: one LangGraph graph that looks up a claim and proposes one action (ADR-006).

    read_description -> ask_model <-> run_tools
                            ^  \\
                            |   v
                          check_reply -> end

The model chooses the look-ups. Code limits it: at most MAX_CALLS calls to the model, a
deadline, tools that only read, and checks on the reply. The agent never writes anything:
it reports each step, and the caller decides what to store.
"""

import json
import logging
import operator
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Annotated, Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from ai import ollama
from ai.agent import prompt
from ai.agent.checks import Case, Evidence, Proposal, Toolbox, check, read_reply, storable

log = logging.getLogger("ai.agent")

MAX_CALLS = 8  # calls to the model in one run, the first look at the description included
OPTIONS = {"temperature": 0, "seed": 42, "num_ctx": 8192, "num_predict": 600}
NOT_READ = "The description could not be checked for exclusions. Read it with care."


class ToolError(Exception):
    """A look-up that cannot be answered. The model reads the text and can correct itself."""


@dataclass(frozen=True)
class Step:
    """One line of the trace. `duration_ms` is the look-up, or the model's time for a reply."""

    kind: Literal["DESCRIPTION", "TOOL", "REPLY"]
    duration_ms: int
    tool_name: str | None = None
    input: dict | None = None
    output: dict | None = None
    error: str | None = None


@dataclass(frozen=True)
class Result:
    status: Literal["COMPLETED", "FAILED", "TIMED_OUT", "STEP_LIMIT"]
    proposal: Proposal | None = None
    error: str | None = None  # set exactly when there is no proposal


class State(TypedDict):
    messages: Annotated[list[dict], operator.add]
    calls: Annotated[int, operator.add]
    looked_up: Annotated[frozenset[str], operator.or_]
    clauses: Annotated[dict[str, dict], operator.or_]
    steps: list[Step]  # of the last node only
    done_reason: str | None
    model_ms: int
    toolbox: Toolbox
    problem: str
    proposal: Proposal | None


def run_agent(
    case: Case,
    *,
    base_url: str,
    model: str,
    deadline: float,
    on_step: Callable[[Step], None],
) -> Result:
    """`deadline` is a time.monotonic() value. `on_step` gets every step as it happens.

    A model that does not answer is a Result, not an exception.
    """
    graph = _build(case, base_url, model, deadline)
    problem = ""
    try:
        # LangGraph's own limit is far too high; MAX_CALLS ends a run long before this one.
        config = {"recursion_limit": 3 * MAX_CALLS}
        for update in graph.stream({"calls": 0}, config, stream_mode="updates"):
            for changes in update.values():
                for step in changes.get("steps", []):
                    on_step(step)
                problem = changes.get("problem", problem)
                if changes.get("proposal"):
                    return Result("COMPLETED", proposal=changes["proposal"])
    except ollama.OllamaError as error:
        log.error("no answer from the model", extra={"fields": {"reason": str(error)}})
        if time.monotonic() >= deadline:
            return Result("TIMED_OUT", error="The time limit was reached")
        return Result("FAILED", error="The language model does not answer")
    reason = f"No usable proposal after {MAX_CALLS} calls to the model"
    return Result("STEP_LIMIT", error=f"{reason}. {problem}" if problem else reason)


def _build(case: Case, base_url: str, model: str, deadline: float) -> Any:
    def call(messages: list[dict], options: dict, **more) -> tuple[dict, str | None, int]:
        """The model's message, why it stopped, and how long it took."""
        started = time.monotonic()
        if started >= deadline:
            raise ollama.OllamaError("no time left")
        raw = ollama.chat(base_url, model, messages, options, deadline - started, **more)
        message = storable(raw.get("message", {}))
        return message, raw.get("done_reason"), _ms_since(started)

    def read_description(state: State) -> dict:
        """What the caller's own words say, read before the record can suggest an answer."""
        message, _, duration = call(
            prompt.description_messages(case.description),
            {**OPTIONS, "num_predict": 40},
            reply_format=prompt.DESCRIPTION_FORMAT,
        )
        content = message.get("content", "")
        try:
            found = json.loads(content)["found"]
            mentioned = prompt.CIRCUMSTANCES[found]
        except (ValueError, KeyError, TypeError):
            toolbox = replace(case.open_toolbox(None), warning=NOT_READ)
            step = Step("DESCRIPTION", duration, output={"text": content}, error=NOT_READ)
        else:
            toolbox = case.open_toolbox(mentioned)
            step = Step("DESCRIPTION", duration, output={"found": found})
        return {
            "messages": prompt.first_messages(case.claim_id),
            "calls": 1,
            "toolbox": toolbox,
            "steps": [step],
        }

    def ask_model(state: State) -> dict:
        message, done_reason, duration = call(state["messages"], OPTIONS, tools=prompt.TOOLS)
        return {
            "messages": [{"role": "assistant", **message}],
            "calls": 1,
            "done_reason": done_reason,
            "model_ms": duration,
            "steps": [],
        }

    def run_tools(state: State) -> dict:
        steps, messages, looked_up, clauses = [], [], set(), {}
        for tool_call in state["messages"][-1]["tool_calls"]:
            step = _run_tool(state["toolbox"], tool_call)
            steps.append(step)
            if step.error is None:
                looked_up.add(step.tool_name)
                clauses |= {c["clause_id"]: c for c in step.output.get("clauses", [])}
            answer = {"error": step.error} if step.error else step.output
            messages.append(
                {
                    "role": "tool",
                    "tool_name": step.tool_name,
                    "content": json.dumps(answer, ensure_ascii=False),
                }
            )
        return {
            "messages": messages,
            "looked_up": frozenset(looked_up),
            "clauses": clauses,
            "steps": steps,
        }

    def check_reply(state: State) -> dict:
        content = state["messages"][-1].get("content", "")
        reply, problem = read_reply(content, state["done_reason"])
        proposal = None
        if reply is not None:
            looked_up = state.get("looked_up", frozenset())
            texts = tuple(m["content"] for m in state["messages"] if m["role"] == "tool")
            evidence = Evidence(looked_up, state.get("clauses", {}), texts)
            proposal, problem = check(reply, case, state["toolbox"], evidence)
        output = {"text": content} if reply is None else reply
        step = Step("REPLY", state["model_ms"], output=output, error=problem or None)
        if proposal is not None:
            return {"proposal": proposal, "steps": [step]}
        correction = f"{problem}. Correct this first, then reply with the JSON object again."
        return {
            "messages": [{"role": "user", "content": correction}],
            "problem": problem,
            "steps": [step],
        }

    def after_model(state: State) -> str:
        return "run_tools" if state["messages"][-1].get("tool_calls") else "check_reply"

    def go_on(state: State) -> str:
        if state.get("proposal") is not None or state["calls"] >= MAX_CALLS:
            return END
        return "ask_model"

    graph = StateGraph(State)
    for node in (read_description, ask_model, run_tools, check_reply):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "read_description")
    graph.add_edge("read_description", "ask_model")
    graph.add_conditional_edges("ask_model", after_model, ["run_tools", "check_reply"])
    graph.add_conditional_edges("run_tools", go_on, ["ask_model", END])
    graph.add_conditional_edges("check_reply", go_on, ["ask_model", END])
    return graph.compile()


def _run_tool(toolbox: Toolbox, tool_call: dict) -> Step:
    """Call one tool. Whatever goes wrong becomes an error that the model can read."""
    started = time.monotonic()
    function = tool_call.get("function") or {}
    name, arguments = str(function.get("name")), function.get("arguments")
    output, error = None, None
    try:
        if name not in toolbox.tools:
            raise ToolError(f"There is no tool {name}. Use one of {', '.join(toolbox.tools)}")
        argument = prompt.TOOL_ARGUMENTS[name]
        value = arguments.get(argument) if isinstance(arguments, dict) else None
        if not isinstance(value, str) or not value.strip():
            raise ToolError(f"{name} needs {argument} as a text")
        output = toolbox.tools[name](value.strip())
    except ToolError as problem:
        error = str(problem)
    except Exception:  # a failed look-up must not end the run; the log has the details
        log.exception("a look-up failed", extra={"fields": {"tool": name}})
        error = "The look-up failed"
    given = arguments if isinstance(arguments, dict) else {"arguments": arguments}
    return Step("TOOL", _ms_since(started), name, given, output, error)


def _ms_since(started: float) -> int:
    return round((time.monotonic() - started) * 1000)
