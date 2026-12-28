"""Document search evaluation (AC-12): the 20 final questions through the real POST /chat.

    export RAG_EVAL_PASSWORD=...     # handler1; SEED_HANDLER_PASSWORD in .env.migrate
    uv run python -m ai.eval.rag_evaluation ask --out docs/evidence/ac12/run-1 --machine "..."
    (a person fills in docs/evidence/ac12/run-1/marks.toml)
    uv run python -m ai.eval.rag_evaluation report docs/evidence/ac12/run-1

`ask` signs in, sends every question once and keeps the replies unchanged. An existing run
is never overwritten, so the first result stays on record. `report` counts what a program
can decide (refusals, retrieved clauses, citations) and takes the correctness from the
marks, because only a person can judge that.
"""

import argparse
import hashlib
import json
import os
import statistics
import subprocess
import sys
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from ai import ollama
from ai.eval.questions import read_questions

ROOT = Path(__file__).resolve().parents[2]
QUESTIONS = ROOT / "ai" / "eval" / "final_questions.toml"
MARKS = ("correct", "wrong")
# Fixed before any final question existed (Milestone 5 design, ADR-005 amendment 3).
MIN_FOUND, MIN_CORRECT = 15, 14  # of the 16 answerable questions
# Asked first and not scored: shows that everything runs, and loads the models into memory.
WARM_UP = "Is theft covered?"


def _post(url: str, data: bytes, headers: dict[str, str]) -> tuple[int, dict]:
    request = urllib.request.Request(url, data, headers)  # noqa: S310 - http(s), checked in ask
    try:
        # nginx waits 200 seconds for an answer, so it always speaks first.
        with urllib.request.urlopen(request, timeout=220) as response:  # noqa: S310
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        return error.code, json.load(error)


def _chat(base_url: str, password: str, question: str) -> tuple[int, dict]:
    # Signed in every time, because a login lasts 30 minutes and a slow run may not fit.
    headers = {
        "Authorization": f"Bearer {_sign_in(base_url, password)}",
        "Content-Type": "application/json",
    }
    return _post(f"{base_url}/api/v1/chat", json.dumps({"question": question}).encode(), headers)


def _sign_in(base_url: str, password: str) -> str:
    form = urllib.parse.urlencode({"username": "handler1", "password": password}).encode()
    status, login = _post(f"{base_url}/api/v1/auth/token", form, {})
    if status != 200:
        raise SystemExit(f"Sign-in failed with status {status}")
    return login["access_token"]


def _git(*args: str) -> str:
    return subprocess.run(  # noqa: S603 - fixed command, no input from outside
        ["git", *args],  # noqa: S607
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def ask(base_url: str, ollama_url: str, machine: str, password: str, path: Path) -> dict:
    """Send every question once. A 503 is kept as a result and not repeated."""
    if not base_url.startswith(("http://", "https://")):
        raise SystemExit("--url must start with http:// or https://")
    questions = read_questions(path)
    if any(q.is_blank for q in questions):
        raise SystemExit(f"{path.name} is not filled in yet")
    if changes := _git("status", "--porcelain", "--untracked-files=no"):
        raise SystemExit(f"Commit first, so that the run belongs to one version:\n{changes}")

    status, reply = _chat(base_url, password, WARM_UP)
    if status != 200:
        raise SystemExit(f"Not ready, nothing was scored: {reply['error']['message']}")

    started_at = datetime.now(UTC).isoformat(timespec="seconds")
    replies = []
    for question in questions:
        started = time.monotonic()
        status, reply = _chat(base_url, password, question.text)
        replies.append(
            {
                "id": question.id,
                "question": question.text,
                "answerable": question.answerable,
                "expected_clauses": question.expected_clauses,
                "key_facts": question.key_facts,
                "seconds": round(time.monotonic() - started, 1),
                "status": status,
                "reply": reply,
            }
        )
        print(f"{question.id}: {replies[-1]['seconds']} s", file=sys.stderr)
    return {
        "started_at": started_at,
        "machine": machine,
        "commit": _git("rev-parse", "HEAD"),
        "questions_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "ollama_version": ollama.version(ollama_url),
        # The models that Ollama holds in memory right after the last answer.
        "models": {m["name"]: m["digest"][:12] for m in ollama.loaded_models(ollama_url)},
        "replies": replies,
    }


def shown(entry: dict) -> bool:
    """The user got an answer, not a refusal and not an error."""
    return entry["status"] == 200 and entry["reply"]["answerable"]


def marks_sheet(run: dict) -> str:
    """One line to fill in per shown answer. Refusals and errors need no person."""
    lines = [
        '# Is the answer correct? Write "correct" or "wrong" between the quotes.',
        "# Correct: it says every key fact and nothing that the documents contradict.",
        "",
    ]
    for entry in run["replies"]:
        if not (entry["answerable"] and shown(entry)):
            continue
        reply = entry["reply"]
        lines += _comment("Question", entry["question"])
        lines += _comment("Key facts", " / ".join(entry["key_facts"]))
        lines += _comment("Answer", reply["answer"])
        lines += _comment("Sources", ", ".join(c["clause_id"] for c in reply["citations"]))
        lines += [f'{entry["id"]} = ""', ""]
    return "\n".join(lines)


def _comment(name: str, text: str) -> list[str]:
    return [f"# {name}: {' '.join(text.split())}"]


def score(run: dict, marks: dict[str, str]) -> list[dict]:
    """One row per question; raises ValueError when a mark is missing or not allowed."""
    needed = {e["id"] for e in run["replies"] if e["answerable"] and shown(e)}
    if set(marks) != needed:
        raise ValueError(f"marks needed for exactly: {', '.join(sorted(needed))}")
    if bad := [name for name, mark in marks.items() if mark not in MARKS]:
        raise ValueError(f'not marked "correct" or "wrong": {", ".join(bad)}')
    rows = []
    for entry in run["replies"]:
        reply = entry["reply"]
        searched = [c["clause_id"] for c in reply.get("searched", [])]
        cited = [c["clause_id"] for c in reply.get("citations", [])]
        ranks = [n for n, c in enumerate(searched, 1) if c in entry["expected_clauses"]]
        if entry["status"] != 200:
            outcome = f"error {entry['status']}"
        else:
            outcome = "answered" if shown(entry) else "refused"
        rows.append(
            {
                "id": entry["id"],
                "answerable": entry["answerable"],
                "outcome": outcome,
                "rank": min(ranks, default=None),
                "cited": cited,
                "valid_citation": bool(cited) and set(cited) <= set(searched),
                "mark": marks.get(entry["id"]),
                "seconds": entry["seconds"],
            }
        )
    return rows


def report(run: dict, rows: list[dict]) -> str:
    yes = [r for r in rows if r["answerable"]]
    no = [r for r in rows if not r["answerable"]]
    answered = [r for r in rows if r["outcome"] == "answered"]
    measures = [
        ("Unanswerable questions refused", [r["outcome"] == "refused" for r in no], len(no)),
        ("Expected clause among the retrieved", [r["rank"] is not None for r in yes], MIN_FOUND),
        ("Answer correct, marked by a person", [r["mark"] == "correct" for r in yes], MIN_CORRECT),
        (
            "Shown answers with only valid citations",
            [r["valid_citation"] for r in answered],
            len(answered),
        ),
    ]
    passed = all(sum(results) >= needed for _, results, needed in measures)
    seconds = [r["seconds"] for r in rows]
    models = ", ".join(f"`{name}` (`{digest}`)" for name, digest in run["models"].items())
    lines = [
        "# Document search evaluation (AC-12)",
        "",
        f"**Result: {'pass' if passed else 'fail'}.**",
        "",
        "| Measure | Result | Pass mark | |",
        "|---|---:|---:|---|",
    ]
    for name, results, needed in measures:
        verdict = "pass" if sum(results) >= needed else "fail"
        lines.append(f"| {name} | {sum(results)} of {len(results)} | {needed} | {verdict} |")
    lines += [
        "",
        "An answerable question that was refused or ended in an error counts as not correct.",
        "",
        f"- **Time per question:** median {statistics.median(seconds):.1f} s, "
        f"longest {max(seconds):.1f} s (no pass mark)",
        f"- **Machine:** {run['machine']}, Ollama {run['ollama_version']}",
        f"- **Models:** {models}",
        f"- **Started:** {run['started_at']}, commit `{run['commit'][:7]}`",
        f"- **Questions (SHA-256):** `{run['questions_sha256']}`",
        "",
        "| Question | Documents answer it | Outcome | Rank of an expected clause "
        "| Sources | Mark | Seconds |",
        "|---|---|---|---:|---|---|---:|",
    ]
    lines += [
        f"| {r['id']} | {'yes' if r['answerable'] else 'no'} | {r['outcome']} "
        f"| {r['rank'] or ''} | {', '.join(r['cited'])} | {r['mark'] or ''} | {r['seconds']} |"
        for r in rows
    ]
    return "\n".join([*lines, ""])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    asking = commands.add_parser("ask", help="send the questions and keep the replies")
    asking.add_argument("--out", type=Path, required=True, help="new folder for this run")
    asking.add_argument("--machine", required=True, help='e.g. "MacBook Air M4, 16 GB"')
    asking.add_argument("--url", default="http://localhost:8080")
    asking.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    asking.add_argument("--questions", type=Path, default=QUESTIONS)
    reporting = commands.add_parser("report", help="score a run after it was marked")
    reporting.add_argument("run", type=Path, help="the folder that `ask` made")
    args = parser.parse_args(argv)

    if args.command == "ask":
        if args.out.exists():
            raise SystemExit(f"{args.out} exists; a run is never overwritten")
        password = os.environ.get("RAG_EVAL_PASSWORD")
        if not password:
            raise SystemExit("Set RAG_EVAL_PASSWORD (SEED_HANDLER_PASSWORD in .env.migrate)")
        try:
            run = ask(args.url, args.ollama_url, args.machine, password, args.questions)
        except (OSError, ollama.OllamaError) as error:
            raise SystemExit(f"Stopped, nothing was saved: {error}") from None
        args.out.mkdir(parents=True)
        (args.out / "answers.json").write_text(
            json.dumps(run, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        (args.out / "marks.toml").write_text(marks_sheet(run), encoding="utf-8")
        print(f"Now fill in {args.out / 'marks.toml'}, then run `report`.")
        return

    run = json.loads((args.run / "answers.json").read_text(encoding="utf-8"))
    marks = tomllib.loads((args.run / "marks.toml").read_text(encoding="utf-8-sig"))
    try:
        rows = score(run, marks)
    except ValueError as error:
        raise SystemExit(f"marks.toml: {error}") from None
    target = args.run / "report.md"
    target.write_text(report(run, rows), encoding="utf-8")
    print(target)


if __name__ == "__main__":
    main()
