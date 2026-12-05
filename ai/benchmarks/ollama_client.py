"""Minimal Ollama HTTP client (standard library only)."""

import json
import urllib.error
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
    except (urllib.error.URLError, TimeoutError) as exc:
        raise OllamaError(f"{path}: {exc}") from exc


def chat(
    base_url: str,
    model: str,
    messages: list[dict],
    tools: list[dict],
    options: dict,
    timeout: float,
) -> dict[str, Any]:
    """One non-streaming /api/chat call. The reply carries Ollama's own timings (ns)."""
    body = {
        "model": model,
        "messages": messages,
        "tools": tools,
        "stream": False,
        "think": False,  # thinking off (ADR-005 runtime settings)
        "options": options,
    }
    return _request(base_url, "/api/chat", body, timeout)


def version(base_url: str) -> str:
    return _request(base_url, "/api/version", None, 10).get("version", "unknown")


def loaded_models(base_url: str) -> list[dict[str, Any]]:
    """`ollama ps`: models in memory with their size."""
    return _request(base_url, "/api/ps", None, 10).get("models", [])


def show(base_url: str, model: str) -> dict[str, Any]:
    """Model details (quantisation, parameter size)."""
    return _request(base_url, "/api/show", {"model": model}, 30).get("details", {})
