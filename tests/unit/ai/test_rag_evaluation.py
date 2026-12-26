"""The scoring of the document search evaluation, on made-up replies (AC-12)."""

import json
import tomllib
from pathlib import Path

import pytest

from ai.eval import rag_evaluation as evaluation

QUESTIONS = """
[[question]]
id = "X1"
text = "Is hail covered?"
answerable = true
expected_clauses = ["PW-C.3"]
key_facts = ["Yes, under comprehensive cover"]

[[question]]
id = "X2"
text = "Who won the race?"
answerable = false
expected_clauses = []
key_facts = []
"""


def entry(name: str, *, answerable: bool = True, **changes) -> dict:
    """An answerable question that was answered well, or an unanswerable one that was refused."""
    clause = {"clause_id": "PW-C.3"}
    reply = {
        "answerable": answerable,
        "answer": "Hail is covered." if answerable else "Not found in the available sources.",
        "citations": [clause] if answerable else [],
        "searched": [{"clause_id": "PW-1.1"}, clause],
    }
    return {
        "id": name,
        "question": 'Is "hail"\ncovered?',
        "answerable": answerable,
        "expected_clauses": ["PW-C.3"] if answerable else [],
        "key_facts": ["Yes"] if answerable else [],
        "seconds": 2.0,
        "status": changes.pop("status", 200),
        "reply": {**reply, **changes},
    }


def run_of(entries: list[dict]) -> dict:
    return {
        "started_at": "2026-12-30T10:00:00+00:00",
        "machine": "test",
        "commit": "0123456789",
        "questions_sha256": "abc",
        "ollama_version": "0",
        "models": {"chat-model": "111111111111"},
        "replies": entries,
    }


def perfect() -> list[dict]:
    return [entry(f"F{n:02d}", answerable=n <= 16) for n in range(1, 21)]


def scored(entries: list[dict], wrong: tuple[str, ...] = ()) -> str:
    run = run_of(entries)
    marks = {name: "correct" for name in tomllib.loads(evaluation.marks_sheet(run))}
    marks |= dict.fromkeys(wrong, "wrong")
    return evaluation.report(run, evaluation.score(run, marks))


def test_a_perfect_run_passes() -> None:
    text = scored(perfect())
    assert "**Result: pass.**" in text and "| fail |" not in text
    assert "| Unanswerable questions refused | 4 of 4 | 4 | pass |" in text
    assert "| Expected clause among the retrieved | 16 of 16 | 15 | pass |" in text
    assert "| F01 | yes | answered | 2 | PW-C.3 | correct | 2.0 |" in text


def test_the_pass_marks_are_exact() -> None:
    entries = perfect()
    entries[0] = entry("F01", searched=[{"clause_id": "PW-1.1"}], citations=[], answerable=False)
    entries[0]["answerable"], entries[0]["expected_clauses"] = True, ["PW-C.3"]  # refused
    assert "15 of 16 | 15 | pass" in scored(entries)
    assert "14 of 16 | 14 | pass" in scored(entries, wrong=("F02",))
    assert "**Result: pass.**" in scored(entries, wrong=("F02",))
    assert "**Result: fail.**" in scored(entries, wrong=("F02", "F03"))


@pytest.mark.parametrize(
    ("number", "bad", "line"),
    [
        (
            20,
            entry("F20") | {"answerable": False},
            "| Unanswerable questions refused | 3 of 4 | 4 | fail |",
        ),
        (  # an error is not a refusal
            20,
            entry("F20", answerable=False, status=503),
            "| Unanswerable questions refused | 3 of 4 | 4 | fail |",
        ),
        (
            16,
            entry("F16", citations=[{"clause_id": "PW-Z.9"}]),
            "| Shown answers with only valid citations | 15 of 16 | 16 | fail |",
        ),
    ],
)
def test_one_miss_that_fails_the_run(number: int, bad: dict, line: str) -> None:
    entries = perfect()
    entries[number - 1] = bad
    text = scored(entries)
    assert "**Result: fail.**" in text and line in text


def test_the_marks_sheet_asks_only_what_a_person_must_decide() -> None:
    refused = entry("F02", answerable=False) | {"answerable": True}
    run = run_of([entry("F01"), refused, entry("F03", status=503), entry("F17", answerable=False)])
    sheet = evaluation.marks_sheet(run)
    assert tomllib.loads(sheet) == {"F01": ""}
    assert '# Question: Is "hail" covered?' in sheet and "# Answer: Hail is covered." in sheet
    for marks in ({"F01": ""}, {"F01": "yes"}, {}, {"F01": "correct", "F02": "correct"}):
        with pytest.raises(ValueError, match="mark"):
            evaluation.score(run, marks)


@pytest.fixture
def backend(monkeypatch, tmp_path) -> dict:
    """Replaces the network and git. `state` says how they answer and what was sent."""
    state = {"sent": [], "changes": "", "down": False, "questions": tmp_path / "questions.toml"}
    state["questions"].write_text(QUESTIONS, encoding="utf-8")

    def post(url: str, data: bytes, headers: dict) -> tuple[int, dict]:
        if url.endswith("/auth/token"):
            return 200, {"access_token": "a-token"}
        assert headers["Authorization"] == "Bearer a-token"
        state["sent"].append(json.loads(data))
        if state["down"]:
            return 503, {"error": {"message": "The clauses have not been loaded"}}
        return 200, entry("any", answerable="hail" in state["sent"][-1]["question"])["reply"]

    monkeypatch.setattr(evaluation, "_post", post)
    monkeypatch.setattr(
        evaluation, "_git", lambda *args: state["changes"] if args[0] == "status" else "0123456789"
    )
    monkeypatch.setattr(evaluation.ollama, "version", lambda url: "0.1")
    monkeypatch.setattr(
        evaluation.ollama, "loaded_models", lambda url: [{"name": "m", "digest": "1" * 64}]
    )
    monkeypatch.setenv("RAG_EVAL_PASSWORD", "a-password")
    return state


def ask(backend: dict, out: Path) -> None:
    evaluation.main(
        ["ask", "--out", str(out), "--machine", "M", "--questions", str(backend["questions"])]
    )


def test_from_the_questions_to_the_report(backend, tmp_path) -> None:
    out = tmp_path / "run-1"
    ask(backend, out)
    assert [body["question"] for body in backend["sent"]] == [
        evaluation.WARM_UP,
        "Is hail covered?",
        "Who won the race?",
    ]
    with pytest.raises(SystemExit, match="marks.toml"):
        evaluation.main(["report", str(out)])
    marks = (out / "marks.toml").read_text(encoding="utf-8")
    (out / "marks.toml").write_text(marks.replace('""', '"correct"'), encoding="utf-8")
    evaluation.main(["report", str(out)])
    text = (out / "report.md").read_text(encoding="utf-8")
    assert "| X1 | yes | answered | 2 | PW-C.3 | correct |" in text
    assert "`m` (`111111111111`)" in text and "commit `0123456`" in text
    # The first result stays on record.
    with pytest.raises(SystemExit, match="never overwritten"):
        ask(backend, out)
    assert len(backend["sent"]) == 3


def test_nothing_is_asked_before_the_questions_are_final(backend, tmp_path) -> None:
    backend["changes"] = "M ai/eval/final_questions.toml"
    with pytest.raises(SystemExit, match="Commit first"):
        ask(backend, tmp_path / "run")
    backend["changes"] = ""
    blank = tmp_path / "blank.toml"
    blank.write_text(
        '[[question]]\nid = "X1"\ntext = ""\nanswerable = true\n'
        "expected_clauses = []\nkey_facts = []\n",
        encoding="utf-8",
    )
    backend["questions"] = blank
    with pytest.raises(SystemExit, match="not filled in"):
        ask(backend, tmp_path / "run")
    assert backend["sent"] == [] and not (tmp_path / "run").exists()


def test_a_stack_that_is_not_ready_uses_up_no_run(backend, tmp_path) -> None:
    backend["down"] = True
    with pytest.raises(SystemExit, match="nothing was scored: The clauses have not"):
        ask(backend, tmp_path / "run")
    assert len(backend["sent"]) == 1 and not (tmp_path / "run").exists()
