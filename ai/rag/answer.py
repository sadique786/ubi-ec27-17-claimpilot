"""Answer a question from the retrieved clauses, or say that they do not answer it (ADR-012).

The model writes the text, but it does not decide alone. Its answer is shown only when it
cites a clause that was really retrieved and when every number in it stands in a cited
clause or in the question. Otherwise the user reads NOT_FOUND. These checks prove where an
answer comes from; they cannot prove that the model understood the clause.
"""

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from ai import ollama
from ai.rag.prompt import Chunk, messages, reply_format

NOT_FOUND = "Not found in the available sources."
# Below this, no clause has anything to do with the question and the model is not asked.
# Set on the tuning questions: the lowest answerable one scores 0.667 (nomic-embed-text).
MIN_SIMILARITY = 0.62
OPTIONS = {"temperature": 0, "seed": 42, "num_ctx": 4096, "num_predict": 400}

_CLAUSE_ID = re.compile(r"\b(?:PW|CM)-\w+\.\d+")
_DIGITS = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")
_WORDS = re.compile(r"[a-z]+")
_NUMBER_WORDS = {
    word: str(value)
    for value, word in enumerate(
        "two three four five six seven eight nine ten eleven twelve thirteen fourteen "
        "fifteen sixteen seventeen eighteen nineteen twenty".split(),
        start=2,
    )
} | {"thirty": "30", "forty": "40", "fifty": "50", "sixty": "60", "ninety": "90"}
# "At least the fourth claim" supports "four claims". Without "third", because of "third party".
_ORDINALS = {
    word: str(value)
    for value, word in enumerate("fourth fifth sixth seventh eighth ninth tenth".split(), start=4)
}


class UnusableReply(RuntimeError):
    """The model's reply was cut off or not in the agreed form, also at the second try."""


@dataclass(frozen=True)
class Answer:
    """`result` says why there is no answer; for the log and the evaluation, not the user."""

    result: Literal["ANSWERED", "OFF_SUBJECT", "NOT_ANSWERED", "NO_VALID_CITATION", "NEW_NUMBER"]
    text: str
    citations: tuple[Chunk, ...]
    searched: tuple[Chunk, ...]


def answer_question(
    question: str,
    search: Callable[[str], list[Chunk]],
    *,
    base_url: str,
    model: str,
    deadline: float,
    cover_type: str | None = None,
) -> Answer:
    """`deadline` is a time.monotonic() value.

    Raises OllamaError when the model does not answer in time, and UnusableReply.
    """
    chunks = search(question)
    searched = tuple(chunks)
    if max(chunk.similarity for chunk in chunks) < MIN_SIMILARITY:
        return Answer("OFF_SUBJECT", NOT_FOUND, (), searched)

    reply = _ask(base_url, model, messages(question, chunks, cover_type), chunks, deadline)
    text = reply["answer"].strip()
    if text.lower().startswith("not found"):
        return Answer("NOT_ANSWERED", NOT_FOUND, (), searched)
    # A clause that the text mentions is a source too, also when the list leaves it out.
    named = {*reply["clause_ids"], *_CLAUSE_ID.findall(text)}
    citations = tuple(chunk for chunk in chunks if chunk.clause_id in named)
    sources = [question, *(f"{c.clause_id} {c.title}\n{c.text}" for c in citations)]
    # Clauses refer to each other, so a cited clause may bring in the number of another one.
    known = set(_CLAUSE_ID.findall("\n".join(sources)))
    if not citations or not named <= known:
        return Answer("NO_VALID_CITATION", NOT_FOUND, (), searched)
    if new_numbers(text, sources):
        return Answer("NEW_NUMBER", NOT_FOUND, (), searched)
    return Answer("ANSWERED", text, citations, searched)


def new_numbers(text: str, sources: list[str]) -> set[str]:
    """Numbers in the text that stand in none of the sources, written as digits or words."""
    known = set()
    for source in sources:
        known |= _numbers(source)
        words = _WORDS.findall(source.lower())
        known |= {_ORDINALS[word] for word in words if word in _ORDINALS}
        if "one" in words:
            known.add("1")  # only here: in an answer, "one" is seldom meant as a number
    return _numbers(text) - known


def _numbers(text: str) -> set[str]:
    text = _CLAUSE_ID.sub(" ", text)
    digits = {f"{Decimal(n.replace(',', '')).normalize():f}" for n in _DIGITS.findall(text)}
    words = {_NUMBER_WORDS[w] for w in _WORDS.findall(text.lower()) if w in _NUMBER_WORDS}
    return digits | words


def _ask(
    base_url: str, model: str, conversation: list[dict], chunks: list[Chunk], deadline: float
) -> dict:
    """One try, and one more that tells the model what was wrong."""
    problem = ""
    for _attempt in range(2):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ollama.OllamaError("no time left")
        raw = ollama.chat(
            base_url, model, conversation, OPTIONS, remaining, reply_format=reply_format(chunks)
        )
        content = raw.get("message", {}).get("content", "")
        reply, problem = _read(content, raw.get("done_reason"))
        if reply is not None:
            return reply
        conversation = [
            *conversation,
            {"role": "assistant", "content": content},
            {"role": "user", "content": f"That reply cannot be used: {problem}. Reply again."},
        ]
    raise UnusableReply(problem)


def _read(content: str, done_reason: str | None) -> tuple[dict | None, str]:
    """The reply, or None and what is wrong with it."""
    if done_reason == "length":
        return None, "it was too long and was cut off"
    try:
        reply = json.loads(content)
    except ValueError:
        return None, "it is not JSON"
    if not (
        isinstance(reply, dict)
        and isinstance(reply.get("answer"), str)
        and reply["answer"].strip()
        and isinstance(reply.get("clause_ids"), list)
        and all(isinstance(clause_id, str) for clause_id in reply["clause_ids"])
    ):
        return None, "a field is missing, empty or of the wrong type"
    return reply, ""
