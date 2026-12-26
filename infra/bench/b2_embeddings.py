#!/usr/bin/env python3
"""Benchmark B2 (ADR-005): which embedding model finds the right clause more often?

    MACHINE="MacBook Air M4, 16 GB" ./infra/bench/run-b2.sh

`run` embeds every clause and the tuning questions with one model, ranks the clauses by
cosine similarity and writes one JSON file. `report` compares the files and applies the
rule that was fixed before the first run. The database is not needed: comparing the
question with every clause gives the same order as the exact search in PostgreSQL.
"""

import argparse
import hashlib
import json
import math
import platform
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from ai.benchmarks import ollama_client
from ai.eval.questions import problems, read_questions
from pipelines.corpus import DOCUMENTS, read_corpus
from pipelines.embedding import EmbeddingError, embed_clauses, embed_question

ROOT = Path(__file__).resolve().parents[2]
QUESTIONS = ROOT / "ai" / "eval" / "tuning_questions.toml"
CORPUS = ROOT / "corpus"
MODELS = ("all-minilm", "nomic-embed-text")  # smallest first: it wins a tie
# The rule as fixed before the first run. ClaimPilot now retrieves 8 (ADR-005, amendment 3).
TOP_K = 5
MIN_HITS = 27  # of 30; below this, keyword search is discussed first


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


def _inputs() -> dict[str, str]:
    """Checksums, so that a report never compares runs on different texts."""
    files = [QUESTIONS, *(CORPUS / f"{doc_id}.md" for doc_id in DOCUMENTS)]
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in files}


def run(base_url: str, model: str, machine: str) -> dict:
    clauses = [clause for document in read_corpus(CORPUS) for clause in document.clauses]
    questions = read_questions(QUESTIONS)
    if found := problems(questions, {clause.clause_id for clause in clauses}):
        raise SystemExit("\n".join(found))

    started = time.monotonic()
    clause_vectors = embed_clauses(base_url, model, [clause.search_text for clause in clauses])
    clauses_s = time.monotonic() - started

    results = []
    for question in questions:
        started = time.monotonic()
        vector = embed_question(base_url, model, question.text)
        milliseconds = (time.monotonic() - started) * 1000
        scored = sorted(
            (
                (cosine(vector, clause_vector), clause.clause_id)
                for clause, clause_vector in zip(clauses, clause_vectors, strict=True)
            ),
            key=lambda pair: (-pair[0], pair[1]),
        )
        ranks = [n for n, (_, c) in enumerate(scored, 1) if c in question.expected_clauses]
        results.append(
            {
                "id": question.id,
                "answerable": question.answerable,
                "rank": min(ranks, default=None),  # best rank of an expected clause
                "best_similarity": round(scored[0][0], 4),
                "top": [clause_id for _, clause_id in scored[:TOP_K]],
                "ms": round(milliseconds, 1),
            }
        )
    return {
        "model": model,
        "model_digest": ollama_client.model_digest(base_url, model),
        "dimensions": len(clause_vectors[0]),
        "machine": machine,
        "platform": platform.platform(),
        "ollama_version": ollama_client.version(base_url),
        "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "inputs": _inputs(),
        "clauses": len(clauses),
        "clauses_s": round(clauses_s, 2),
        "questions": results,
    }


def hits(result: dict, k: int) -> int:
    return sum(1 for q in result["questions"] if q["rank"] is not None and q["rank"] <= k)


def choose(results: list[dict]) -> str | None:
    """The rule from the approved design; None when no model finds enough clauses."""
    best = max(results, key=lambda r: (hits(r, TOP_K), -MODELS.index(r["model"])))
    return best["model"] if hits(best, TOP_K) >= MIN_HITS else None


def report(results: list[dict]) -> str:
    results = sorted(results, key=lambda r: r["model"])
    if sorted(r["model"] for r in results) != sorted(MODELS):
        raise SystemExit(f"B2 needs exactly one result for each of: {', '.join(MODELS)}")
    for field in ("inputs", "machine", "ollama_version"):
        if results[0][field] != results[1][field]:
            raise SystemExit(f"The two results differ in {field}; run both models again.")

    answerable = sum(q["answerable"] for q in results[0]["questions"])
    winner = choose(results)
    lines = [
        "# Benchmark B2: embedding models",
        "",
        f"- **Machine:** {results[0]['machine']}, Ollama {results[0]['ollama_version']}",
        f"- **Task:** find the right clause among {results[0]['clauses']} for {answerable}"
        " answerable tuning questions",
        f"- **Rule, fixed before the run:** most questions with an expected clause in the first"
        f" {TOP_K}, a tie goes to the smaller model, at least {MIN_HITS} of {answerable} needed",
        f"- **Rule result:** `{winner}`"
        if winner
        else "- **Rule result:** no model finds enough clauses; discuss keyword search",
        "",
        f"| Model | Vector length | First | In first 3 | In first {TOP_K} | In first 8 "
        "| Median ms per question |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in results:
        found = " | ".join(str(hits(r, k)) for k in (1, 3, TOP_K, 8))
        median = statistics.median(q["ms"] for q in r["questions"])
        lines.append(f"| `{r['model']}` | {r['dimensions']} | {found} | {median:.0f} |")
    lines += [
        "",
        "Similarity of the closest clause, which decides where a limit can be:",
        "",
        "| Model | Lowest, answerable | Highest, not answerable "
        "| Unanswerable questions below the lowest answerable |",
        "|---|---|---|---|",
    ]
    for r in results:
        yes = [q["best_similarity"] for q in r["questions"] if q["answerable"]]
        no = [q["best_similarity"] for q in r["questions"] if not q["answerable"]]
        below = sum(value < min(yes) for value in no)
        lines.append(f"| `{r['model']}` | {min(yes):.3f} | {max(no):.3f} | {below} of {len(no)} |")
    lines += ["", f"Questions whose expected clause is not in the first {TOP_K}:", ""]
    for r in results:
        missed = [
            f"{q['id']} (rank {q['rank']})"
            for q in r["questions"]
            if q["answerable"] and q["rank"] > TOP_K
        ]
        lines.append(f"- `{r['model']}`: {', '.join(missed) or 'none'}")
    return "\n".join([*lines, ""])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    running = commands.add_parser("run", help="test one model")
    running.add_argument("--model", required=True, choices=MODELS)
    running.add_argument("--machine", required=True, help='e.g. "MacBook Air M4, 16 GB"')
    running.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    running.add_argument("--out", type=Path, required=True, help="folder for b2_<model>.json")
    reporting = commands.add_parser("report", help="compare the results of both models")
    reporting.add_argument("files", type=Path, nargs="+")
    args = parser.parse_args(argv)

    if args.command == "report":
        sys.stdout.write(report([json.loads(path.read_text("utf-8")) for path in args.files]))
        return
    try:
        result = run(args.ollama_url, args.model, args.machine)
    except (EmbeddingError, ollama_client.OllamaError) as error:
        raise SystemExit(f"B2 stopped: {error}") from None
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / f"b2_{args.model}.json"
    target.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"{target}: expected clause in the first {TOP_K} for {hits(result, TOP_K)} questions")


if __name__ == "__main__":
    main()
