# Benchmark B1 results

B1 checks whether a local model can drive the agent's four tools and return valid JSON ([ADR-005](../../adr/ADR-005-local-models.md)). Each machine gets its own folder with the raw result per model (`b1_<model>.json`) and a `report.md` table.

| Folder | Machine | Counts as 8 GB evidence |
|---|---|---|
| `macbook-air-m4-16-gb/` | Sadique's MacBook Air M4, 16 GB, native Ollama with Metal | **No**: 16 GB development measurement |
| `github-runner-...` | GitHub-hosted private-repo runner, about 8 GB, 2 CPU, no GPU (manual `8 GB measurement` workflow) | **Yes**, CPU-only latency |

How to run: [ollama_setup_macos.md](../../runbook/ollama_setup_macos.md) (Mac) and the `8 GB measurement` workflow (Actions tab, "Run workflow"). The runner's capacity and ClaimPilot's own peak are reported separately in the workflow summary.

No results yet: nothing here is a measurement until a result file exists.
