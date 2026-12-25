# Benchmark B1 results

B1 checks whether a local model can drive the agent's four tools and return valid JSON ([ADR-005](../../adr/ADR-005-local-models.md)). Each machine gets its own folder with the raw result per model (`b1_<model>.json`) and a `report.md` table.

| Folder | Machine | Counts as 8 GB evidence |
|---|---|---|
| `macbook-air-m4-16-gb/` | Sadique's MacBook Air M4, 16 GB, native Ollama with Metal | **No**: 16 GB development measurement |
| `github-runner-...` | GitHub-hosted private-repo runner, about 8 GB, 2 CPU, no GPU (manual `8 GB measurement` workflow) | **Yes**, CPU-only latency |

How to run: [ollama_setup_macos.md](../../runbook/ollama_setup_macos.md) (Mac) and the `8 GB measurement` workflow (Actions tab, "Run workflow"). The runner's capacity and ClaimPilot's own peak are reported separately in the workflow summary.

## Mac baseline, 25 December 2026

The first run used Ollama 0.40.25. Its three result files are kept exactly as they were produced; [report.md](macbook-air-m4-16-gb/report.md) is regenerated and now also lists the later 4B run. None of these three models met the 90/95 rule, for three different reasons:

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

## Non-thinking 4B build, Mac, 25 December 2026

`qwen3:4b-instruct-2507-q4_K_M` (ID `0edcdef34593`), same machine, prompts, settings and Ollama version. It is the first candidate to meet the 90/95 rule on the Mac.

| Valid tool calls | Valid JSON | Required tools | Coverage agreement | Median / slowest claim | Peak Ollama memory |
|---|---|---|---|---|---|
| 100% (38) | 100% | 90% | 90% | 6.24 s / 9.88 s | 3,505 MB |

- **It repeats.** The run was done twice; all ten cases had the same tool calls and the same answers. The second run is the one kept here, because the first used the harness from before stop reasons and the model ID were recorded (its peak was 3,754 MB).
- **Case 04 is wrong.** The loss is after the policy ended. The model had both dates and clause W-1.1, and still answered COVERED. The rule in `core/` decides coverage, never the model.
- **Case 05 skipped `search_wording`**, so its answer cites no clause.
- Repeating the same ten claims shows stability, not how the model does on other claims.

No model is chosen. There are no 8 GB results yet.
