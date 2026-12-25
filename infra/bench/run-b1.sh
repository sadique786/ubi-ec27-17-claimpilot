#!/usr/bin/env bash
# Runs benchmark B1 for each model against the Ollama server already running here.
#
#   MACHINE="MacBook Air M4, 16 GB" ./infra/bench/run-b1.sh
#   MODELS="qwen3:1.7b" MACHINE="..." ./infra/bench/run-b1.sh    # one model only
#
# MACHINE is required: every result is labelled with the hardware it ran on (a 16 GB
# laptop is never reported as 8 GB evidence). Each model is pulled if missing, run on
# the ten B1 claims, then unloaded so the next model's memory peak is measured alone.
# Results: docs/evidence/b1/<machine>/b1_<model>.json and report.md beside them.
set -euo pipefail

: "${MACHINE:?Set MACHINE, e.g. MACHINE=\"MacBook Air M4, 16 GB\"}"
MODELS="${MODELS:-qwen3:4b-instruct-2507-q4_K_M qwen3:1.7b llama3.2:3b}"
OLLAMA_URL="${OLLAMA_URL:-http://127.0.0.1:11434}"
NOTE="${NOTE:-}"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
SLUG="$(echo "$MACHINE" | tr 'A-Z' 'a-z' | tr -c 'a-z0-9\n' '-' | tr -s '-' | sed 's/^-//; s/-$//')"
OUT="docs/evidence/b1/$SLUG"

curl -fsS "$OLLAMA_URL/api/version" >/dev/null \
    || { echo "Ollama is not reachable at $OLLAMA_URL (see docs/runbook/ollama_setup_macos.md)" >&2; exit 1; }

for model in $MODELS; do
    echo "=== $model"
    ollama pull "$model"
    uv run python -m ai.benchmarks.b1 --model "$model" --machine "$MACHINE" \
        --ollama-url "$OLLAMA_URL" --note "$NOTE" --out "$OUT"
    ollama stop "$model" || true # unload, so the next model is measured on its own
done

uv run python -m ai.benchmarks.b1_report "$OUT"/b1_*.json >"$OUT/report.md"
echo "Report: $OUT/report.md"
