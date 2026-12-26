"""Read and check the question files for the document search evaluation.

    [[question]]
    id = "F01"
    text = "..."
    answerable = true
    expected_clauses = ["PW-1.3"]    # each of these answers the question by itself
    key_facts = ["..."]              # what a correct answer must say

A question that the documents do not answer has answerable = false and two empty lists.
"""

import tomllib
from dataclasses import dataclass
from pathlib import Path

MAX_QUESTION_CHARS = 500  # the limit of POST /chat
FIELDS = {"id", "text", "answerable", "expected_clauses", "key_facts"}


@dataclass(frozen=True)
class Question:
    id: str
    text: str
    answerable: bool
    expected_clauses: tuple[str, ...]
    key_facts: tuple[str, ...]

    @property
    def is_blank(self) -> bool:
        return not (self.text.strip() or self.expected_clauses or self.key_facts)


def read_questions(path: Path) -> list[Question]:
    """Raises ValueError when the file is not valid TOML or a field is missing or mistyped."""
    questions = []
    # utf-8-sig: some editors add a byte-order mark.
    for entry in tomllib.loads(path.read_text(encoding="utf-8-sig")).get("question", []):
        name = entry.get("id", "a question without id")
        if set(entry) != FIELDS:
            raise ValueError(f"{name}: needs exactly the fields {', '.join(sorted(FIELDS))}")
        lists = (entry["expected_clauses"], entry["key_facts"])
        if not (
            isinstance(entry["id"], str)
            and isinstance(entry["text"], str)
            and isinstance(entry["answerable"], bool)
            and all(isinstance(v, list) and all(isinstance(i, str) for i in v) for v in lists)
        ):
            raise ValueError(f"{name}: a field has the wrong type")
        questions.append(
            Question(entry["id"], entry["text"], entry["answerable"], *map(tuple, lists))
        )
    return questions


def problems(questions: list[Question], known_clauses: set[str]) -> list[str]:
    """Form mistakes only. A message names the question and never judges its content."""
    found = []
    seen: dict[str, str] = {}
    for q in questions:
        text = " ".join(q.text.lower().split())
        if not text:
            found.append(f"{q.id}: text is empty")
        elif text in seen:
            found.append(f"{q.id}: same text as {seen[text]}")
        seen.setdefault(text, q.id)
        if len(q.text) > MAX_QUESTION_CHARS:
            found.append(f"{q.id}: text is longer than {MAX_QUESTION_CHARS} characters")
        if q.answerable and not q.expected_clauses:
            found.append(f"{q.id}: expected_clauses is empty")
        if q.answerable and not any(fact.strip() for fact in q.key_facts):
            found.append(f"{q.id}: key_facts is empty")
        if not q.answerable and (q.expected_clauses or q.key_facts):
            found.append(f"{q.id}: not answerable, so both lists must be empty")
        unknown = [c for c in q.expected_clauses if c not in known_clauses]
        if unknown:
            found.append(f"{q.id}: no such clause: {', '.join(unknown)}")
    return found
