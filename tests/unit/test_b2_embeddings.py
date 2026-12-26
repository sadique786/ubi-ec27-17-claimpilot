"""Benchmark B2: ranking, the fixed selection rule and the report (no real model)."""

import json
import re
from pathlib import Path

import pytest

from infra.bench import b2_embeddings as b2
from tests.fake_ollama import fake_ollama


def _word_counts(text: str) -> list[float]:
    """A stand-in for a model: 64 buckets of words, so shared words mean similar vectors."""
    vector = [0.01] * 64
    for word in re.findall(r"[a-z]+", text.lower()):
        vector[sum(map(ord, word)) % 64] += 1.0
    return vector


def _answer(path: str, body: dict) -> tuple[int, dict]:
    if path == "/api/embed":
        return 200, {"embeddings": [_word_counts(text) for text in body["input"]]}
    if path == "/api/tags":
        return 200, {"models": [{"name": "all-minilm:latest", "digest": "abc"}]}
    return 200, {"version": "0.40.25"}


def _result(model: str, ranks: list[int], **changes) -> dict:
    """30 answerable questions with the given ranks (the rest rank 1) and 10 others."""
    ranks = [*ranks, *[1] * (30 - len(ranks))]
    questions = [
        {"id": f"T{n}", "answerable": True, "rank": r, "best_similarity": 0.6, "ms": 5.0}
        for n, r in enumerate(ranks)
    ]
    questions += [
        {"id": f"N{n}", "answerable": False, "rank": None, "best_similarity": s, "ms": 5.0}
        for n, s in enumerate([0.7, *[0.2] * 9])
    ]
    return {
        "model": model,
        "dimensions": 3,
        "machine": "test",
        "ollama_version": "1",
        "inputs": {"a": "1"},
        "clauses": 78,
        "questions": questions,
        **changes,
    }


def test_cosine_compares_direction_not_length() -> None:
    assert b2.cosine([1, 0], [5, 0]) == pytest.approx(1)
    assert b2.cosine([1, 0], [0, 2]) == pytest.approx(0)


def test_run_ranks_every_question_against_every_clause(tmp_path: Path) -> None:
    with fake_ollama(_answer) as url:
        b2.main(
            ["run", "--model", "all-minilm", "--machine", "test", "--ollama-url", url]
            + ["--out", str(tmp_path)]
        )
    result = json.loads((tmp_path / "b2_all-minilm.json").read_text())
    assert (result["clauses"], result["dimensions"]) == (78, 64)
    assert (result["model_digest"], result["ollama_version"]) == ("abc", "0.40.25")
    assert len(result["questions"]) == 40
    for question in result["questions"]:
        assert len(question["top"]) == b2.TOP_K
        assert (question["rank"] is not None) == question["answerable"]
        assert question["rank"] is None or 1 <= question["rank"] <= 78


def test_an_unreachable_ollama_stops_without_a_result(tmp_path: Path) -> None:
    with fake_ollama(_answer) as url:
        pass
    with pytest.raises(SystemExit, match="B2 stopped"):
        b2.main(
            ["run", "--model", "all-minilm", "--machine", "test", "--ollama-url", url]
            + ["--out", str(tmp_path)]
        )
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    ("minilm", "nomic", "winner"),
    [
        ([6, 6], [6], "nomic-embed-text"),
        ([6], [6, 6], "all-minilm"),
        ([6, 6], [9, 9], "all-minilm"),  # a tie goes to the smaller model
        ([6, 6, 6], [6, 6, 6, 6], "all-minilm"),  # 27 of 30 is enough
        ([6, 6, 6, 6], [6, 6, 6, 6], None),
    ],
)
def test_the_selection_rule(minilm: list[int], nomic: list[int], winner: str | None) -> None:
    results = [_result("nomic-embed-text", nomic), _result("all-minilm", minilm)]
    assert b2.choose(results) == winner
    text = b2.report(results)
    assert (f"**Rule result:** `{winner}`" if winner else "no model finds enough") in text


def test_report_shows_misses_and_similarity_overlap() -> None:
    text = b2.report([_result("all-minilm", [1, 12]), _result("nomic-embed-text", [])])
    assert "| `all-minilm` | 3 | 29 | 29 | 29 | 29 | 5 |" in text
    assert "| `all-minilm` | 0.600 | 0.700 | 9 of 10 |" in text
    assert "- `all-minilm`: T1 (rank 12)" in text
    assert "- `nomic-embed-text`: none" in text


@pytest.mark.parametrize(
    "results",
    [
        [_result("all-minilm", [])],
        [_result("all-minilm", []), _result("all-minilm", [])],
        [_result("all-minilm", []), _result("nomic-embed-text", [], inputs={"a": "2"})],
        [_result("all-minilm", []), _result("nomic-embed-text", [], machine="other")],
    ],
    ids=["one model", "same model twice", "different texts", "different machines"],
)
def test_results_that_cannot_be_compared_give_no_report(results: list[dict]) -> None:
    with pytest.raises(SystemExit):
        b2.report(results)
