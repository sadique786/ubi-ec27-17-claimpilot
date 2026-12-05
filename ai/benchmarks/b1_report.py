"""Turns B1 result files into a markdown table.

uv run python -m ai.benchmarks.b1_report b1_results/*.json
"""

import json
import sys
from pathlib import Path

PASS_TOOL_CALLS = 90.0  # selection rule (blueprint, D5)
PASS_JSON = 95.0


def _fmt(value: object, suffix: str = "") -> str:
    return "n/a" if value is None else f"{value}{suffix}"


def render(results: list[dict]) -> str:
    lines = []
    for machine in sorted({r["machine"] for r in results}):
        rows = [r for r in results if r["machine"] == machine]
        lines += [
            f"### {machine}",
            "",
            f"Ollama {rows[0]['ollama_version']}, {rows[0]['platform']}, "
            f"options {json.dumps(rows[0]['options'])}",
            "",
            "| Model | Quant | Valid tool calls | Valid JSON | Required tools | Coverage agrees "
            "| Steps (mean) | p50 / p95 s | Output tok/s | Peak Ollama RSS | Gate |",
            "|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        for r in sorted(rows, key=lambda r: r["model"]):
            s = r["summary"]
            passed = (s["valid_tool_call_pct"] or 0) >= PASS_TOOL_CALLS and (
                s["valid_json_pct"] or 0
            ) >= PASS_JSON
            lines.append(
                f"| {r['model']} | {r['model_details'].get('quantization_level', '?')} "
                f"| {_fmt(s['valid_tool_call_pct'], '%')} ({s['tool_calls']}) "
                f"| {_fmt(s['valid_json_pct'], '%')} | {_fmt(s['required_tools_pct'], '%')} "
                f"| {_fmt(s['coverage_agreement_pct'], '%')} | {_fmt(s['mean_steps'])} "
                f"| {_fmt(s['latency_p50_s'])} / {_fmt(s['latency_p95_s'])} "
                f"| {_fmt(s['output_tokens_per_s'])} | {r['peak_ollama_rss_mb']} MB "
                f"| {'meets 90/95' if passed else 'below 90/95'} |"
            )
        lines.append("")
    lines.append(
        "Gate = the blueprint's selection rule (at least 90% valid tool calls and 95% valid "
        "JSON). Fitting in 8 GB is judged separately, on real 8 GB hardware only."
    )
    return "\n".join(lines) + "\n"


def main() -> None:
    results = [json.loads(Path(p).read_text()) for p in sys.argv[1:]]
    sys.stdout.write(render(results))


if __name__ == "__main__":
    main()
