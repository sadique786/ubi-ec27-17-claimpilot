"""Check the form of the question files for document search (AC-12), never the content.

final_questions.toml is written by Sadique. A message names the question and the field
only, so running the tests does not judge a question or print it.
"""

from pathlib import Path

import pytest

from ai.eval.questions import problems, read_questions
from pipelines.corpus import read_corpus

ROOT = Path(__file__).resolve().parents[2]
EVAL = ROOT / "ai" / "eval"


@pytest.fixture(scope="module")
def clause_ids() -> set[str]:
    return {c.clause_id for document in read_corpus(ROOT / "corpus") for c in document.clauses}


def test_tuning_set_has_30_answerable_and_10_unanswerable(clause_ids: set[str]) -> None:
    questions = read_questions(EVAL / "tuning_questions.toml")
    assert [q.id for q in questions] == [f"T{n:02d}" for n in range(1, 41)]
    assert sum(q.answerable for q in questions) == 30
    assert problems(questions, clause_ids) == []


def test_final_sheet_is_blank_or_complete(clause_ids: set[str]) -> None:
    questions = read_questions(EVAL / "final_questions.toml")
    assert [q.id for q in questions] == [f"F{n:02d}" for n in range(1, 21)]
    assert [q.answerable for q in questions] == [True] * 16 + [False] * 4
    if not all(q.is_blank for q in questions):
        found = problems(questions, clause_ids)
        assert not found, "\n" + "\n".join(found)


def test_no_final_question_is_a_tuning_question(clause_ids: set[str]) -> None:
    final = [q for q in read_questions(EVAL / "final_questions.toml") if not q.is_blank]
    both = problems([*read_questions(EVAL / "tuning_questions.toml"), *final], clause_ids)
    assert not [p for p in both if "same text" in p]


# The checker itself, on made-up questions that are not part of a file.
GOOD = """
[[question]]
id = "X1"
text = "Is hail covered?"
answerable = true
expected_clauses = ["PW-C.3"]
key_facts = ["a fact"]
"""


def _problems(tmp_path: Path, text: str, clause_ids: set[str]) -> list[str]:
    path = tmp_path / "questions.toml"
    path.write_text(text, encoding="utf-8")
    return problems(read_questions(path), clause_ids)


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("", "", None),
        ("Is hail covered?", " ", "text is empty"),
        ("Is hail covered?", "x" * 501, "longer than 500"),
        ('["PW-C.3"]', "[]", "expected_clauses is empty"),
        ('["PW-C.3"]', '["PW-Q.9"]', "no such clause: PW-Q.9"),
        ('["a fact"]', '[" "]', "key_facts is empty"),
        ("answerable = true", "answerable = false", "both lists must be empty"),
    ],
)
def test_the_checker_reports_form_mistakes(
    tmp_path: Path, old: str, new: str, expected: str | None, clause_ids: set[str]
) -> None:
    found = _problems(tmp_path, GOOD.replace(old, new) if old else GOOD, clause_ids)
    assert (expected is None and not found) or (len(found) == 1 and expected in found[0])


def test_a_repeated_question_is_reported(tmp_path: Path, clause_ids: set[str]) -> None:
    twice = GOOD + GOOD.replace("X1", "X2").replace("Is hail", "is  HAIL")
    assert _problems(tmp_path, twice, clause_ids) == ["X2: same text as X1"]


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ('key_facts = ["a fact"]\n', "", "needs exactly the fields"),
        ('["PW-C.3"]', '"PW-C.3"', "wrong type"),
        ("true", '"yes"', "wrong type"),
    ],
)
def test_a_broken_entry_names_the_question(
    tmp_path: Path, old: str, new: str, message: str, clause_ids: set[str]
) -> None:
    with pytest.raises(ValueError, match=f"X1: .*{message}"):
        _problems(tmp_path, GOOD.replace(old, new), clause_ids)
