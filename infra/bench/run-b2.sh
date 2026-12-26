#!/usr/bin/env bash
# Runs benchmark B2 (embedding models) against the Ollama server already running here.
#
#   MACHINE="MacBook Air M4, 16 GB" ./infra/bench/run-b2.sh
#
# MACHINE is required: every result is labelled with the hardware it ran on. Each model
# is pulled if missing, tested on the 40 tuning questions, then unloaded.
# Results: docs/evidence/b2/<machine>/b2_<model>.json and report.md beside them.
set -euo pipefail

: "${MACHINE:?Set MACHINE, e.g. MACHINE=\"MacBook Air M4, 16 GB\"}"
OLLAMA_URL="${OLLAMA_URL:-http://127.0.0.1:11434}"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
SLUG="$(echo "$MACHINE" | tr 'A-Z' 'a-z' | tr -c 'a-z0-9\n' '-' | tr -s '-' | sed 's/^-//; s/-$//')"
OUT="docs/evidence/b2/$SLUG"

curl -fsS "$OLLAMA_URL/api/version" >/dev/null \
    || { echo "Ollama is not reachable at $OLLAMA_URL (see docs/runbook/ollama_setup_macos.md)" >&2; exit 1; }

for model in all-minilm nomic-embed-text; do
    echo "=== $model"
    ollama pull "$model"
    uv run python -m infra.bench.b2_embeddings run --model "$model" --machine "$MACHINE" \
        --ollama-url "$OLLAMA_URL" --out "$OUT"
    ollama stop "$model" || true
done

uv run python -m infra.bench.b2_embeddings report "$OUT"/b2_*.json >"$OUT/report.md"
echo "Report: $OUT/report.md"
