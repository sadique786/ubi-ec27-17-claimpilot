### MacBook Air M4, 16 GB

Ollama 0.40.25, macOS-27.3.1-arm64-arm-64bit, options {"temperature": 0, "seed": 42, "num_ctx": 8192, "num_predict": 512}

| Model | Quant | Valid tool calls | Valid JSON | Required tools | Coverage agrees | Steps (mean) | p50 / p95 s | Output tok/s | Peak Ollama RSS | Gate |
|---|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | Q4_K_M | 38.3% (60) | 20.0% | 0.0% | 10.0% | 6.3 | 6.0 / 8.13 | 42.3 | 3475.8 MB | below 90/95 |
| qwen3:1.7b | Q4_K_M | 97.9% (48) | 80.0% | 90.0% | 50.0% | 5.7 | 3.64 / 5.87 | 66.6 | 3334.4 MB | below 90/95 |
| qwen3:4b | Q4_K_M | 100.0% (16) | 0.0% | 20.0% | 0.0% | 2.6 | 27.25 / 73.98 | 32.3 | 4012.4 MB | below 90/95 |
| qwen3:4b-instruct-2507-q4_K_M | Q4_K_M | 100.0% (38) | 100.0% | 90.0% | 90.0% | 4.8 | 6.24 / 9.88 | 35.3 | 3505.2 MB | meets 90/95 |

Gate = the blueprint's selection rule (at least 90% valid tool calls and 95% valid JSON). Fitting in 8 GB is judged separately, on real 8 GB hardware only.
