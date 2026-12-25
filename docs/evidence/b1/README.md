# Benchmark B1 results

B1 checks whether a local model can drive the agent's four tools and return valid JSON ([ADR-005](../../adr/ADR-005-local-models.md)). Each machine gets its own folder with the raw result per model (`b1_<model>.json`) and a `report.md` table.

| Folder | Machine | Counts as 8 GB evidence |
|---|---|---|
| `macbook-air-m4-16-gb/` | Sadique's MacBook Air M4, 16 GB, native Ollama with Metal | **No**: 16 GB development measurement |
| `github-runner-...` | GitHub-hosted private-repo runner, about 8 GB, 2 CPU, no GPU (manual `8 GB measurement` workflow) | **Yes**, CPU-only latency |

How to run: [ollama_setup_macos.md](../../runbook/ollama_setup_macos.md) (Mac) and the `8 GB measurement` workflow (Actions tab, "Run workflow"). The runner's capacity and ClaimPilot's own peak are reported separately in the workflow summary.

## Mac baseline, 25 December 2026

The first run ([report](macbook-air-m4-16-gb/report.md), Ollama 0.40.25) is kept exactly as it was produced. No model met the 90/95 rule, for three different reasons:

| Model | Valid tool calls / JSON | Cause |
|---|---|---|
| `qwen3:4b` | 100% / 0% | Configuration: this tag is a thinking-only build, so `think: false` has no effect. All ten final replies stopped at exactly 512 tokens, still reasoning. Replaced by the instruct build ([ADR-005, amendment 1](../../adr/ADR-005-local-models.md)). |
| `qwen3:1.7b` | 97.9% / 80% | Model behaviour in this setup: case 04 repeated the same four tool calls until the step limit; case 05 answered with a plain sentence. Its coverage answers for cases 03, 07 and 08 contradict the clauses they cite. |
| `llama3.2:3b` | 38.3% / 20% | Ollama's template for this model shows the tools only while the last message is from the user. After the first tool result the prompt shrinks from 492 to between 267 and 278 tokens and the model guesses tool arguments. |

Read these numbers with care:

- One run of ten cases describes this setup, not the models in general. Only 10 out of 10 meets a 95% rule.
- "Valid tool call" checks the call's shape. An invented policy number still counts as valid.
- In this baseline, `ANSWERED` also covers replies that were cut off. Later runs label those `TRUNCATED`.
- The peak memory of `qwen3:1.7b` (3,334 MB) may include the previous model still unloading. Do not use it as evidence for 8 GB.
- p95 is the slowest of ten cases, which is always case 01 because it includes loading the model.

There are no 8 GB results yet.
