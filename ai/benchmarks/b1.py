"""Benchmark B1 (D5, ADR-005): can a local model drive ClaimPilot's agent tools?

    uv run python -m ai.benchmarks.b1 --model qwen3:1.7b --machine "MacBook Air M4, 16 GB"

For each of the ten scripted claims the model gets the four mock tools and must call
them, then answer in a fixed JSON shape. Recorded per case: every tool call and whether
it was valid, the final answer and whether it was valid JSON, the text and stop reason
of every step, latency and Ollama's own token timings. Peak Ollama memory is sampled
across the whole run.
Results are written as JSON; `ai.benchmarks.b1_report` turns them into markdown.
"""

import argparse
import json
import platform
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import ollama_client
from .b1_cases import CASES, TOOLS, run_tool
from .memory import PeakSampler, ollama_rss_mb
from .scoring import final_answer_problem, tool_call_problem

MAX_STEPS = 8  # the M6 agent's step limit
CASE_TIMEOUT_S = 90  # the M6 agent's run timeout
UNLOAD_TIMEOUT_S = 60

SYSTEM_PROMPT = """You are a motor insurance claims assistant. Use the tools to look up the
claim, its policy, the policy wording and the fraud indicators before you answer.
Never guess a fact a tool can give you. If the claim has no policy number, do not call
get_policy. When you have the facts, reply with ONLY a JSON object, no other text:
{"claim_id": "...", "coverage": "COVERED" | "NOT_COVERED" | "NEEDS_REVIEW",
 "cited_clause_ids": ["..."], "next_steps": ["..."], "risk_flags": ["..."]}
Cite the clause IDs returned by search_wording that support the coverage decision."""


def run_case(base_url: str, model: str, options: dict, case: dict) -> dict[str, Any]:
    claim_id = case["claim_id"]
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"Assess claim {claim_id}."},
    ]
    calls: list[dict] = []
    llm_calls: list[dict] = []
    final: dict[str, Any] = {"content": None, "valid": False, "problem": "no final answer"}
    outcome = "STEP_LIMIT"
    started = time.monotonic()

    for _step in range(MAX_STEPS):
        remaining = CASE_TIMEOUT_S - (time.monotonic() - started)
        if remaining <= 0:
            outcome = "TIMEOUT"
            break
        try:
            reply = ollama_client.chat(base_url, model, messages, TOOLS, options, remaining)
        except ollama_client.OllamaError as exc:
            outcome = "TIMEOUT" if "timed out" in str(exc) else "ERROR"
            final["problem"] = str(exc)
            break
        message = reply.get("message", {})
        llm_calls.append(
            {
                "done_reason": reply.get("done_reason"),
                "content": message.get("content", ""),
                "thinking": message.get("thinking"),
                "prompt_tokens": reply.get("prompt_eval_count", 0),
                "output_tokens": reply.get("eval_count", 0),
                "prompt_s": reply.get("prompt_eval_duration", 0) / 1e9,
                "output_s": reply.get("eval_duration", 0) / 1e9,
                "load_s": reply.get("load_duration", 0) / 1e9,
                "total_s": reply.get("total_duration", 0) / 1e9,
            }
        )
        messages.append(message)
        tool_calls = message.get("tool_calls") or []
        if not tool_calls:
            answer, problem = final_answer_problem(message.get("content", ""), claim_id)
            final = {
                "content": message.get("content", ""),
                "valid": answer is not None,
                "problem": problem,
                "answer": answer,
            }
            # "length" = Ollama stopped at num_predict: the reply is cut off, not an answer.
            # Only the label differs; the content is scored by the same rules either way.
            outcome = "TRUNCATED" if reply.get("done_reason") == "length" else "ANSWERED"
            break
        for call in tool_calls:
            function = call.get("function", {})
            name, arguments = function.get("name", ""), function.get("arguments", {})
            problem = tool_call_problem(name, arguments)
            result = run_tool(name, arguments) if problem is None else {"error": problem}
            calls.append(
                {"name": name, "arguments": arguments, "valid": problem is None, "problem": problem}
            )
            messages.append({"role": "tool", "tool_name": name, "content": json.dumps(result)})

    called = {c["name"] for c in calls if c["valid"]}
    answer = final.get("answer") or {}
    return {
        "claim_id": claim_id,
        "note": case["note"],
        "outcome": outcome,
        "seconds": round(time.monotonic() - started, 2),
        "steps": len(llm_calls),
        "tool_calls": calls,
        "required_tools_called": sorted(case["required_tools"])
        == sorted(called & case["required_tools"]),
        "final": {k: v for k, v in final.items() if k != "answer"},
        "coverage": answer.get("coverage"),
        "coverage_agrees": answer.get("coverage") == case["expected_coverage"],
        "llm_calls": llm_calls,
    }


def summarise(cases: list[dict]) -> dict[str, Any]:
    calls = [c for case in cases for c in case["tool_calls"]]
    llm = [c for case in cases for c in case["llm_calls"]]
    seconds = sorted(case["seconds"] for case in cases)
    out_tokens = sum(c["output_tokens"] for c in llm)
    out_seconds = sum(c["output_s"] for c in llm)

    def pct(part: int, whole: int) -> float | None:
        return round(100 * part / whole, 1) if whole else None

    return {
        "valid_tool_call_pct": pct(sum(c["valid"] for c in calls), len(calls)),
        "tool_calls": len(calls),
        "valid_json_pct": pct(sum(c["final"]["valid"] for c in cases), len(cases)),
        "required_tools_pct": pct(sum(c["required_tools_called"] for c in cases), len(cases)),
        "coverage_agreement_pct": pct(sum(c["coverage_agrees"] for c in cases), len(cases)),
        "outcomes": {
            o: sum(c["outcome"] == o for c in cases)
            for o in ("ANSWERED", "TRUNCATED", "STEP_LIMIT", "TIMEOUT", "ERROR")
        },
        "mean_steps": round(statistics.mean(c["steps"] for c in cases), 2) if cases else None,
        "latency_p50_s": round(statistics.median(seconds), 2) if seconds else None,
        "latency_p95_s": round(seconds[min(len(seconds) - 1, int(0.95 * len(seconds)))], 2)
        if seconds
        else None,
        "output_tokens_per_s": round(out_tokens / out_seconds, 1) if out_seconds else None,
        "max_prompt_tokens": max((c["prompt_tokens"] for c in llm), default=0),
    }


def wait_until_unloaded(base_url: str, timeout: float = UNLOAD_TIMEOUT_S) -> None:
    """Block until Ollama holds no model, so the memory peak covers the tested model only.

    `ollama stop` can return while a large model is still leaving memory.
    """
    deadline = time.monotonic() + timeout
    while loaded := [m.get("name") for m in ollama_client.loaded_models(base_url)]:
        if time.monotonic() >= deadline:
            raise SystemExit(f"still loaded after {timeout:.0f} s: {loaded}; run `ollama stop`")
        time.sleep(0.5)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--model", required=True)
    parser.add_argument("--machine", required=True, help='e.g. "MacBook Air M4, 16 GB"')
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--num-ctx", type=int, default=8192)
    parser.add_argument("--note", default="", help="server settings, e.g. KV cache type")
    parser.add_argument("--out", type=Path, default=Path("b1_results"))
    args = parser.parse_args(argv)

    options = {"temperature": 0, "seed": 42, "num_ctx": args.num_ctx, "num_predict": 512}
    wait_until_unloaded(args.ollama_url)
    idle_rss_mb = ollama_rss_mb()
    started_at = datetime.now(UTC).isoformat(timespec="seconds")
    with PeakSampler() as sampler:
        cases = []
        for case in CASES:
            result = run_case(args.ollama_url, args.model, options, case)
            print(
                f"{args.model} {case['claim_id']}: {result['outcome']} "
                f"steps={result['steps']} json_valid={result['final']['valid']} "
                f"{result['seconds']}s"
            )
            cases.append(result)
        loaded = ollama_client.loaded_models(args.ollama_url)

    report = {
        "benchmark": "B1",
        "model": args.model,
        "model_digest": ollama_client.model_digest(args.ollama_url, args.model),
        "model_details": ollama_client.show(args.ollama_url, args.model),
        "machine": args.machine,
        "platform": platform.platform(),
        "ollama_version": ollama_client.version(args.ollama_url),
        "options": options,
        "note": args.note,
        "started_at": started_at,
        "idle_ollama_rss_mb": idle_rss_mb,  # before loading: shows nothing was left over
        "peak_ollama_rss_mb": sampler.peak_mb,
        "ollama_ps": [
            {
                "name": m.get("name"),
                "size_mb": round(m.get("size", 0) / 2**20),
                "context_length": m.get("context_length"),
            }
            for m in loaded
        ],
        "summary": summarise(cases),
        "cases": cases,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"b1_{args.model.replace(':', '_').replace('/', '_')}.json"
    path.write_text(json.dumps(report, indent=2) + "\n")
    print(f"wrote {path}")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
