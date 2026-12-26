"""Turn text into embedding vectors with a local Ollama model (standard library only).

Clauses and questions must be embedded by the same model, so both sides use this one
module: corpus ingestion here, and the question search in the backend (M5.3). Some
models are trained with a task prefix in front of the text; those are listed below.
"""

import json
import urllib.error
import urllib.request

# model name without its tag -> (prefix for a clause, prefix for a question)
_PREFIXES = {"nomic-embed-text": ("search_document: ", "search_query: ")}
TIMEOUT_S = 60
CLAUSES_TIMEOUT_S = 300  # all clauses in one call; slow on a machine without a GPU


class EmbeddingError(RuntimeError):
    """Ollama could not be reached or did not return one vector per text."""


def embed_clauses(base_url: str, model: str, texts: list[str]) -> list[list[float]]:
    prefix = _prefixes(model)[0]
    return _embed(base_url, model, [prefix + text for text in texts], CLAUSES_TIMEOUT_S)


def embed_question(
    base_url: str, model: str, question: str, timeout: float = TIMEOUT_S
) -> list[float]:
    return _embed(base_url, model, [_prefixes(model)[1] + question], timeout)[0]


def _prefixes(model: str) -> tuple[str, str]:
    return _PREFIXES.get(model.split(":")[0], ("", ""))


def _embed(base_url: str, model: str, texts: list[str], timeout: float) -> list[list[float]]:
    # truncate=False: a text longer than the model can read is an error, never cut silently.
    body = json.dumps({"model": model, "input": texts, "truncate": False}).encode()
    request = urllib.request.Request(  # noqa: S310 - base_url is the local Ollama URL from config
        base_url.rstrip("/") + "/api/embed",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            vectors = json.load(response).get("embeddings", [])
    except urllib.error.HTTPError as error:
        detail = error.read(500).decode(errors="replace")
        raise EmbeddingError(f"{model}: Ollama answered {error.code}: {detail}") from error
    except (OSError, ValueError) as error:  # not reachable, timed out, or not JSON
        raise EmbeddingError(f"{model}: no answer from Ollama at {base_url}: {error}") from error
    if len(vectors) != len(texts) or not all(vectors) or len({len(v) for v in vectors}) > 1:
        raise EmbeddingError(f"{model}: expected {len(texts)} vectors of one length")
    return vectors
