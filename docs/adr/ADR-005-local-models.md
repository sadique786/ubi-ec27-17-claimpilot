# ADR-005: Local models on native Ollama

- **Status:** Accepted for the chat model (2026-12-25, amendment 2); Provisional for embeddings (waiting for B2, M5)
- **Date:** 2026-12-05
- **Decider:** Sadique Ul Hussain (blueprint revision 2.1, D5)

## Context

The assignment requires a small open-weight model through Ollama, local embeddings and no paid key (6.8), and the full stack must run on an 8 GB laptop (AC-07). The M6 agent depends on reliable tool calling and structured JSON, which small models do unevenly. D5 forbids freezing a model, or stating its memory use, without a measurement on real 8 GB hardware.

## Decision

- **Runtime:** Ollama runs natively on the host, not in Docker (revision 2.1): Docker on Apple Silicon has no Metal GPU, and a model inside the Docker VM would need that VM to be several GB larger. Containers reach it at `OLLAMA_BASE_URL=http://host.docker.internal:11434`. Ollama listens on 127.0.0.1 only. Setup: [ollama_setup_macos.md](../runbook/ollama_setup_macos.md).
- **Chat model:** `qwen3:4b-instruct-2507-q4_K_M`, chosen from B1 (amendment 2). Also tested: qwen3:1.7b (was the named fallback) and llama3.2:3b (lighter alternative); neither meets the selection rule.
- **Embedding candidates (provisional):** nomic-embed-text (primary), all-minilm (fallback).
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
- Only Sadique chooses a model, from the benchmark report. The chat model was chosen this way in amendment 2; the embedding model follows after B2.
- There is no fallback chat model that meets the rule. Changing the model, its build or the Ollama version needs a new B1 run.

## Amendment 1 (2026-12-25, M1.8)

Approved by Sadique Ul Hussain on the B1 fix card, after the first B1 run on his Mac. The status stays **Provisional**: no model is chosen here.

- **The 4B candidate is now `qwen3:4b-instruct-2507-q4_K_M`, not `qwen3:4b`.** This ADR requires thinking off. Ollama's `qwen3:4b` tag is Qwen3-4B-Thinking-2507 (ID `359d7dd4bcda`), which [supports only thinking mode](https://huggingface.co/Qwen/Qwen3-4B-Thinking-2507), so `think: false` had no effect. In all ten cases its last reply was unfinished reasoning, cut off at the 512-token cap. The instruct build has the same parameter count, quantisation and download size. Its quality is not known until B1 has run on it.
- **The full tag is used on purpose.** A short tag can point to a different build later. B1 now also records the model's digest.
- **B1 records more and scores the same.** Every step keeps its text and stop reason, and a final reply that hit the cap is labelled `TRUNCATED` instead of `ANSWERED`. Prompts, parameters, thresholds and pass rules are unchanged.
- **Not chosen: a higher cap for the thinking model.** Each reply already took about 15 s on the Mac against the 90 s limit per claim, and the 8 GB runner has no GPU.

Results and causes: [docs/evidence/b1/](../evidence/b1/README.md).

## Amendment 2 (2026-12-25, M1.8): chat model chosen

Decided by Sadique Ul Hussain on the model choice card, after B1 had run on his Mac and on a real 8 GB machine: **the chat model is `qwen3:4b-instruct-2507-q4_K_M`** (ID `0edcdef34593`, Ollama 0.40.25).

Results on the 8 GB machine (GitHub-hosted runner, 7,932 MB RAM, 2 CPU, no GPU), with the M1 stack running:

| Model | Valid tool calls | Valid JSON | Coverage agreement | Median / slowest claim | Lowest available memory | Rule |
|---|---|---|---|---|---|---|
| `qwen3:4b-instruct-2507-q4_K_M` | 100% | 100% | 90% | 33.5 s / 53.0 s | 3,137 MB | met |
| `qwen3:1.7b` | 97.4% | 90% | 50% | 15.7 s / 22.4 s | 3,697 MB | not met (JSON) |
| `llama3.2:3b` | 58.5% | 30% | 10% | 9.8 s / 38.6 s | 3,570 MB | not met |

- **Why this one:** it is the only tested model that reaches 90% valid tool calls and 95% valid JSON, on both machines. The two smaller models fail the rule on both.
- **It fits, for what was tested:** no errors, and no page was swapped out while a model ran. This is B1 with the M1 stack. The embedding model, document search and the real agent are not part of it, so AC-07 is still open and is measured in M7.
- **Speed without a GPU:** about 33 s per claim on the runner against about 6 s on the Mac. The slowest claim (53 s) stays inside the agent's 90 s limit, with less room for longer prompts.
- **Known weaknesses:** it called a loss after the policy end date COVERED (case 04) and skipped the wording search for a claim without a policy (case 05). Coverage is decided by the rules in `core/`, never by the model (D6), and every disposition needs a team leader's approval.
- **Limits of the evidence:** ten claims are few for a 95% rule. The M6 agent evaluation (AC-03) tests the model again on the real agent; if it fails there, this decision is reopened.

Raw results: [docs/evidence/b1/](../evidence/b1/README.md).
