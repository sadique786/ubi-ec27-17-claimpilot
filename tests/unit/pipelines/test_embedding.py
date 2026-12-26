"""The embedding client: right prefix, no silent cutting, clear errors."""

import pytest

from pipelines.embedding import EmbeddingError, embed_clauses, embed_question
from tests.fake_ollama import fake_ollama


def _recorder(sent: list[dict]):
    def answer(path: str, body: dict) -> tuple[int, dict]:
        sent.append({"path": path, **body})
        return 200, {"embeddings": [[1.0, float(n)] for n, _ in enumerate(body["input"])]}

    return answer


@pytest.mark.parametrize(
    ("model", "clause", "question"),
    [
        ("nomic-embed-text", "search_document: a", "search_query: q"),
        ("nomic-embed-text:v1.5", "search_document: a", "search_query: q"),
        ("all-minilm", "a", "q"),
    ],
)
def test_each_model_gets_its_own_prefixes(model: str, clause: str, question: str) -> None:
    sent: list[dict] = []
    with fake_ollama(_recorder(sent)) as url:
        assert embed_clauses(url, model, ["a", "b"]) == [[1.0, 0.0], [1.0, 1.0]]
        assert embed_question(url, model, "q") == [1.0, 0.0]
    assert sent[0]["input"][0] == clause
    assert sent[1]["input"] == [question]
    assert all(s["path"] == "/api/embed" and s["truncate"] is False for s in sent)


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        ((404, {"error": "model not found, try pulling it first"}), "404.*try pulling"),
        ((400, {"error": "input length exceeds the context length"}), "exceeds the context"),
        ((200, {"embeddings": [[1.0]]}), "expected 2 vectors"),
        ((200, {"embeddings": [[1.0], [1.0, 2.0]]}), "of one length"),
        ((200, {"embeddings": [[], []]}), "expected 2 vectors"),
        ((200, {}), "expected 2 vectors"),
    ],
)
def test_a_bad_reply_is_an_error(reply: tuple[int, dict], message: str) -> None:
    with fake_ollama(lambda path, body: reply) as url, pytest.raises(EmbeddingError, match=message):
        embed_clauses(url, "all-minilm", ["a", "b"])


def test_no_server_is_an_error_that_names_the_address() -> None:
    with fake_ollama(lambda path, body: (200, {})) as url:
        pass  # stopped again: nothing listens on this port now
    with pytest.raises(EmbeddingError, match=f"no answer from Ollama at {url}"):
        embed_question(url, "all-minilm", "q")
