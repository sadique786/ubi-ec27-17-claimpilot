"""Minimal Ollama HTTP client (standard library only)."""

import json
import urllib.request
from typing import Any


class OllamaError(RuntimeError):
    pass


def _request(base_url: str, path: str, body: dict | None, timeout: float) -> dict[str, Any]:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(  # noqa: S310 - base_url is the local Ollama URL from config
        base_url.rstrip("/") + path,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST" if body is not None else "GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            return json.loads(response.read())
    except (OSError, ValueError) as exc:  # not reachable, timed out, HTTP error, or not JSON
        raise OllamaError(f"{path}: {exc}") from exc


def chat(
    base_url: str,
    model: str,
    messages: list[dict],
    options: dict,
    timeout: float,
    *,
    tools: list[dict] | None = None,
    reply_format: dict | None = None,
) -> dict[str, Any]:
    """One non-streaming /api/chat call. The reply carries Ollama's own timings (ns).

    `reply_format` is a JSON schema that the reply must follow.
    """
    body = {
        "model": model,
        "messages": messages,
        "stream": False,
        "think": False,  # thinking off (ADR-005 runtime settings)
        "options": options,
        **({"tools": tools} if tools is not None else {}),
        **({"format": reply_format} if reply_format is not None else {}),
    }
    return _request(base_url, "/api/chat", body, timeout)


def version(base_url: str) -> str:
    return _request(base_url, "/api/version", None, 10).get("version", "unknown")


def loaded_models(base_url: str) -> list[dict[str, Any]]:
    """`ollama ps`: models in memory with their size."""
    return _request(base_url, "/api/ps", None, 10).get("models", [])


def model_digest(base_url: str, model: str) -> str | None:
    """The installed model's ID (`ollama list` shows its first 12 characters).

    A tag can point to a different build over time; the ID says which one really ran.
    """
    names = (model, f"{model}:latest")
    for entry in _request(base_url, "/api/tags", None, 10).get("models", []):
        if entry.get("name") in names:
            return entry.get("digest")
    return None


def show(base_url: str, model: str) -> dict[str, Any]:
    """Model details (quantisation, parameter size)."""
    return _request(base_url, "/api/show", {"model": model}, 30).get("details", {})
