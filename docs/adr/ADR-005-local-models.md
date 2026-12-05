# ADR-005: Local models on native Ollama

- **Status:** Provisional (waiting for benchmark B1 results, M1.8; embeddings wait for B2, M5)
- **Date:** 2026-12-05
- **Decider:** Sadique Ul Hussain (blueprint revision 2.1, D5)

## Context

The assignment requires a small open-weight model through Ollama, local embeddings and no paid key (6.8), and the full stack must run on an 8 GB laptop (AC-07). The M6 agent depends on reliable tool calling and structured JSON, which small models do unevenly. D5 forbids freezing a model, or stating its memory use, without a measurement on real 8 GB hardware.

## Decision (provisional)

- **Runtime:** Ollama runs natively on the host, not in Docker (revision 2.1): Docker on Apple Silicon has no Metal GPU, and a model inside the Docker VM would need that VM to be several GB larger. Containers reach it at `OLLAMA_BASE_URL=http://host.docker.internal:11434`. Ollama listens on 127.0.0.1 only. Setup: [ollama_setup_macos.md](../runbook/ollama_setup_macos.md).
- **Candidates:** chat model qwen3:4b (primary), qwen3:1.7b (named fallback), llama3.2:3b (lighter alternative); embeddings nomic-embed-text (primary), all-minilm (fallback).
- **Runtime settings:** thinking off (`think: false`), temperature 0, fixed seed, `num_predict` cap, `num_ctx` 8192 for the agent (4096 for /chat, both tuned from measured prompt sizes), `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_MAX_LOADED_MODELS=2`. KV-cache quantisation is kept only if B1 shows lower memory without worse tool-call validity.
- **Selection rule:** the smallest model with at least 90% valid tool calls and 95% valid JSON in B1 that fits in 8 GB with the full stack running, measured on real 8 GB hardware.

## How it is measured

Benchmark B1 (`ai/benchmarks/`, standard library only) gives each model the agent's four tools as mocks and ten scripted claims, then records valid tool calls, valid JSON, required tools called, agreement with the expected coverage (informational: the LLM is never authoritative, D6), steps, latency p50/p95, output tokens per second and peak Ollama memory. It runs on Sadique's MacBook Air M4 (16 GB, labelled as such) and on a GitHub-hosted private-repo runner (real 8 GB, CPU-only) through the manual `8 GB measurement` workflow. Results: [docs/evidence/b1/](../evidence/b1/README.md).

## Alternatives considered

- Ollama in Docker: everything in one compose file, but CPU-only on a Mac and a larger Docker VM.
- qwen3:8b: likely better tool calling; too large for 8 GB next to the stack. Measured on the 16 GB Mac only, for comparison.
- sentence-transformers in the backend image: adds PyTorch to the image; embedding through Ollama avoids it.
- Hosted APIs: not allowed as the default (no paid key).

## Consequences

- One install step outside Docker, documented with exact commands.
- The model name stays in `.env` (`LLM_MODEL`, `EMBED_MODEL`), so the B1 decision needs no code change.
- This ADR becomes **Accepted** only when Sadique chooses the chat model from the B1 report; the decision and the numbers are then recorded here.
