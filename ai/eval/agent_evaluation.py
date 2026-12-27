"""Agent evaluation (AC-03, AC-13): one run on each of ten claims through the real application.

    export AGENT_EVAL_PASSWORD=...   # handler1; SEED_HANDLER_PASSWORD in .env.migrate
    uv run python -m ai.eval.agent_evaluation run --out docs/evidence/ac03/run-1 --machine "..."
    (a person fills in docs/evidence/ac03/run-1/marks.toml)
    uv run python -m ai.eval.agent_evaluation report docs/evidence/ac03/run-1

`run` takes the first claim that fits each of ten situations, starts the agent on it and
keeps the stored trace unchanged. Tuning uses only claims above CLM-005000 (`--first 5001`).
`report` counts what a program can decide. Whether an explanation is right and an action is
acceptable comes from the marks, because only a person can judge that (ADR-013).
"""

import argparse
import json
import os
import statistics
import sys
import time
import tomllib
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from ai import ollama
from ai.eval.rag_evaluation import _comment, _git, _post, _sign_in

RANGE = 5000  # claims to search: the final ten come from CLM-000001 to CLM-005000
POLL_SECONDS = 2
MARKS = {"explanation": ("right", "wrong"), "action": ("acceptable", "wrong")}
# Fixed before the first run (Milestone 6 design).
MIN_RULE_CLAUSE, MIN_EXPLANATION, MIN_ACTION = 9, 9, 8

# Each looks at the answer of GET /claims/{claim_id}. A claim counts for the first situation
# that is still open. The cover result is part of a situation, so that a claim whose dates
# contradict each other, for example, does not stand for something else.
SITUATIONS: dict[str, Callable[[dict], bool]] = {
    "simple covered collision": lambda d: (
        _is(d, "collision", "COVERED")
        and d["assessment"]["preliminary_route"] == "FAST_TRACK"
        and not d["claim"]["third_party"]
        and not d["assessment"]["indicators"]
    ),
    "windscreen under third party only": lambda d: (
        _is(d, "windscreen", "NOT_COVERED") and _cover(d) == "TPO"
    ),
    "loss outside the policy period": lambda d: (
        d["policy"] is not None
        and not d["policy"]["start_date"] <= d["claim"]["loss_date"] <= d["policy"]["end_date"]
    ),
    "theft without a police report": lambda d: (
        _is(d, "theft", "REFER") and d["claim"]["police_report_no"] is None
    ),
    "unknown policy": lambda d: d["policy"] is None,
    "two fraud indicators": lambda d: len(d["assessment"]["indicators"]) >= 2,
    "keys left in a stolen car": lambda d: (
        _is(d, "theft", "NOT_COVERED") and d["claim"]["circumstance"] == "keys_left_in_vehicle"
    ),
    "exclusion with a third party": lambda d: (
        d["assessment"]["coverage_result"] == "REFER"
        and d["claim"]["circumstance"] != "none_reported"
        and d["claim"]["third_party"]
    ),
    "third-party collision under third party only": lambda d: (
        _is(d, "collision", "COVERED") and d["claim"]["third_party"] and _cover(d) == "TPO"
    ),
    "injury": lambda d: d["assessment"]["coverage_result"] == "COVERED" and d["claim"]["injuries"],
}


def _is(detail: dict, loss_type: str, coverage_result: str) -> bool:
    return (detail["claim"]["loss_type"], detail["assessment"]["coverage_result"]) == (
        loss_type,
        coverage_result,
    )


def _cover(detail: dict) -> str | None:
    return detail["policy"] and detail["policy"]["cover_type"]


class Api:
    """The application, as handler1. Signed in per claim, because a login lasts 30 minutes."""

    def __init__(self, base_url: str, password: str) -> None:
        self._base_url, self._password = base_url, password
        self.sign_in()

    def sign_in(self) -> None:
        token = _sign_in(self._base_url, self._password)
        self._headers = {"Authorization": f"Bearer {token}"}

    def call(self, path: str, data: bytes | None = None) -> tuple[int, dict]:
        """GET, or POST when there is `data`."""
        return _post(f"{self._base_url}/api/v1{path}", data, self._headers)


def pick(api: Api, first: int) -> dict[str, dict]:
    """The first claim per situation, from the number `first` on."""
    found: dict[str, dict] = {}
    for number in range(first, first + RANGE):
        status, detail = api.call(f"/claims/CLM-{number:06d}")
        if status == 404:  # the pipeline refused this record
            continue
        if status != 200:
            raise SystemExit(f"Reading the claims failed with status {status}")
        for name, fits in SITUATIONS.items():
            if name not in found and fits(detail):
                found[name] = detail
                break
        if len(found) == len(SITUATIONS):
            return {name: found[name] for name in SITUATIONS}
    raise SystemExit(f"No claim for: {', '.join(SITUATIONS.keys() - found.keys())}")


def run(base_url: str, ollama_url: str, machine: str, password: str, first: int) -> dict:
    """Every claim gets one run. A failed run is kept as a result and not repeated."""
    if not base_url.startswith(("http://", "https://")):
        raise SystemExit("--url must start with http:// or https://")
    if changes := _git("status", "--porcelain", "--untracked-files=no"):
        raise SystemExit(f"Commit first, so that the run belongs to one version:\n{changes}")
    api = Api(base_url, password)
    picked = pick(api, first)
    if waiting := [
        d["claim"]["claim_id"] for d in picked.values() if d["workflow"]["status"] != "NEW"
    ]:
        raise SystemExit(f"Not new, so reject the proposals first: {', '.join(waiting)}")

    started_at = datetime.now(UTC).isoformat(timespec="seconds")
    entries = []
    for situation, detail in picked.items():
        claim_id = detail["claim"]["claim_id"]
        api.sign_in()
        started = time.monotonic()
        status, agent_run = api.call(f"/claims/{claim_id}/triage", b"")
        if status != 202:
            raise SystemExit(f"{claim_id}: {agent_run['error']['message']}")
        while agent_run["status"] == "RUNNING":
            time.sleep(POLL_SECONDS)
            status, agent_run = api.call(f"/agent-runs/{agent_run['id']}")
            if status != 200:
                raise SystemExit(f"{claim_id}: reading the run failed with status {status}")
        seconds = round(time.monotonic() - started, 1)
        entries.append(
            {"situation": situation, "claim": detail, "run": agent_run, "seconds": seconds}
        )
        print(f"{claim_id} {situation}: {agent_run['status']}, {seconds} s", file=sys.stderr)
    return {
        "started_at": started_at,
        "machine": machine,
        "commit": _git("rev-parse", "HEAD"),
        "ollama_version": ollama.version(ollama_url),
        "models": {m["name"]: m["digest"][:12] for m in ollama.loaded_models(ollama_url)},
        "entries": entries,
    }


def marks_sheet(result: dict) -> str:
    """Two marks per proposal. A run without one needs no person."""
    lines = [
        '# explanation: "right" or "wrong". Right: the statement and the reason agree with the',
        "#   clauses and the facts, and leave out nothing that changes the result.",
        '# action: "acceptable" or "wrong". Acceptable: the claims manual allows it here, and the',
        "#   next steps fit the claim.",
        "",
    ]
    for entry in result["entries"]:
        proposal = entry["run"]["recommendation"]
        if proposal is None:
            continue
        claim, policy = entry["claim"]["claim"], entry["claim"]["policy"]
        rules = entry["claim"]["assessment"]
        facts = [
            claim["loss_type"],
            f"lost {claim['loss_date']}",
            f"estimate {claim['estimated_amount']}",
            f"circumstance {claim['circumstance']}",
            f"injuries {claim['injuries']}",
            f"third party {claim['third_party']}",
            f"police report {claim['police_report_no']}",
        ]
        cover = (
            f"{policy['cover_type']}, {policy['start_date']} to {policy['end_date']}"
            if policy
            else "unknown"
        )
        action = [proposal["action"], proposal["proposed_route"], proposal["proposed_amount"]]
        lines += [f"[{claim['claim_id']}]"]
        for name, text in [
            ("Situation", entry["situation"]),
            ("Description", claim["description"]),
            ("Facts", ", ".join(facts)),
            ("Policy", cover),
            (
                "Rules",
                f"{rules['coverage_result']} ({', '.join(rules['coverage_clause_ids'])}): "
                f"{rules['coverage_reason']}",
            ),
            ("Indicators", ", ".join(i["code"] for i in rules["indicators"]) or "none"),
            ("Agent, cover", f"{proposal['coverage_result']}: {proposal['coverage_statement']}"),
            ("Agent, reason", proposal["reason"]),
            ("Agent, action", ", ".join(str(part) for part in action if part)),
            ("Agent, next steps", " / ".join(proposal["next_steps"])),
            ("Agent, warnings", " / ".join(proposal["warnings"]) or "none"),
            *((c["clause_id"], c["text"]) for c in proposal["citations"]),
        ]:
            lines += _comment(name, text)
        lines += ['explanation = ""', 'action = ""', ""]
    return "\n".join(lines)


def score(result: dict, marks: dict[str, dict[str, str]]) -> list[dict]:
    """One row per claim; raises ValueError when a mark is missing or not allowed."""
    ids = [e["claim"]["claim"]["claim_id"] for e in result["entries"]]
    proposals = [e["run"]["recommendation"] for e in result["entries"]]
    needed = {name for name, proposal in zip(ids, proposals, strict=True) if proposal}
    if set(marks) != needed:
        raise ValueError(f"marks needed for exactly: {', '.join(sorted(needed))}")
    for name, given in marks.items():
        if set(given) != set(MARKS) or any(given[m] not in MARKS[m] for m in MARKS):
            raise ValueError(f"{name}: not marked, or with a word that is not allowed")
    rows = []
    for claim_id, proposal, entry in zip(ids, proposals, result["entries"], strict=True):
        answered = [s for s in entry["run"]["steps"] if s["kind"] == "TOOL" and s["error"] is None]
        looked_up = {s["tool_name"] for s in answered}
        required = {"get_claim", "score_indicators", "search_wording"}
        if entry["claim"]["policy"] is not None:
            required.add("get_policy")
        found = {c["clause_id"] for s in answered for c in s["output"].get("clauses", [])}
        cited = [c["clause_id"] for c in proposal["citations"]] if proposal else []
        rows.append(
            {
                "claim_id": claim_id,
                "situation": entry["situation"],
                "status": entry["run"]["status"],
                "proposal": proposal["action"] if proposal else "",
                "cited": cited,
                "valid_clause": any(c.startswith("PW-") for c in cited) and set(cited) <= found,
                "look_ups": required <= looked_up,
                "rule_clause": not set(cited).isdisjoint(
                    entry["claim"]["assessment"]["coverage_clause_ids"]
                ),
                "warnings": len(proposal["warnings"]) if proposal else 0,
                "seconds": entry["seconds"],
                **marks.get(claim_id, dict.fromkeys(MARKS, "")),
            }
        )
    return rows


def report(result: dict, rows: list[dict]) -> str:
    total = len(rows)
    measures = [
        ("Proposal with a valid policy clause (AC-03)", [r["valid_clause"] for r in rows], total),
        ("All required look-ups in the trace (AC-13)", [r["look_ups"] for r in rows], total),
        ("Cites a clause that the rules used", [r["rule_clause"] for r in rows], MIN_RULE_CLAUSE),
        (
            "Explanation right, marked by a person",
            [r["explanation"] == "right" for r in rows],
            MIN_EXPLANATION,
        ),
        (
            "Action acceptable, marked by a person",
            [r["action"] == "acceptable" for r in rows],
            MIN_ACTION,
        ),
    ]
    passed = all(sum(results) >= needed for _, results, needed in measures)
    seconds = [r["seconds"] for r in rows]
    models = ", ".join(f"`{name}` (`{digest}`)" for name, digest in result["models"].items())
    lines = [
        "# Agent evaluation (AC-03, AC-13)",
        "",
        f"**Result: {'pass' if passed else 'fail'}.**",
        "",
        "| Measure | Result | Pass mark | |",
        "|---|---:|---:|---|",
    ]
    for name, results, needed in measures:
        verdict = "pass" if sum(results) >= needed else "fail"
        lines.append(f"| {name} | {sum(results)} of {total} | {needed} | {verdict} |")
    lines += [
        "",
        "A run without a proposal counts as a miss.",
        "",
        f"- **Time per run:** median {statistics.median(seconds):.1f} s, "
        f"longest {max(seconds):.1f} s (no pass mark)",
        f"- **Machine:** {result['machine']}, Ollama {result['ollama_version']}",
        f"- **Models:** {models}",
        f"- **Started:** {result['started_at']}, commit `{result['commit'][:7]}`",
        "",
        "| Claim | Situation | Run | Proposal | Clauses | Rule clause | Warnings | Explanation "
        "| Action | Seconds |",
        "|---|---|---|---|---|---|---:|---|---|---:|",
    ]
    lines += [
        f"| {r['claim_id']} | {r['situation']} | {r['status']} | {r['proposal']} "
        f"| {', '.join(r['cited'])} | {'yes' if r['rule_clause'] else 'no'} | {r['warnings']} "
        f"| {r['explanation']} | {r['action']} | {r['seconds']} |"
        for r in rows
    ]
    return "\n".join([*lines, ""])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    running = commands.add_parser("run", help="run the agent on ten claims and keep the traces")
    running.add_argument("--out", type=Path, required=True, help="new folder for this run")
    running.add_argument("--machine", required=True, help='e.g. "MacBook Air M4, 16 GB"')
    running.add_argument("--url", default="http://localhost:8080")
    running.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    running.add_argument("--first", type=int, default=1, help="5001 for a trial")
    reporting = commands.add_parser("report", help="score a run after it was marked")
    reporting.add_argument("run", type=Path, help="the folder that `run` made")
    args = parser.parse_args(argv)

    if args.command == "run":
        if args.out.exists():
            raise SystemExit(f"{args.out} exists; a run is never overwritten")
        password = os.environ.get("AGENT_EVAL_PASSWORD")
        if not password:
            raise SystemExit("Set AGENT_EVAL_PASSWORD (SEED_HANDLER_PASSWORD in .env.migrate)")
        try:
            result = run(args.url, args.ollama_url, args.machine, password, args.first)
        except (OSError, ollama.OllamaError) as error:
            raise SystemExit(f"Stopped, nothing was saved: {error}") from None
        args.out.mkdir(parents=True)
        (args.out / "runs.json").write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        (args.out / "marks.toml").write_text(marks_sheet(result), encoding="utf-8")
        print(f"Now fill in {args.out / 'marks.toml'}, then run `report`.")
        return

    result = json.loads((args.run / "runs.json").read_text(encoding="utf-8"))
    marks = tomllib.loads((args.run / "marks.toml").read_text(encoding="utf-8-sig"))
    try:
        rows = score(result, marks)
    except ValueError as error:
        raise SystemExit(f"marks.toml: {error}") from None
    target = args.run / "report.md"
    target.write_text(report(result, rows), encoding="utf-8")
    print(target)


if __name__ == "__main__":
    main()
