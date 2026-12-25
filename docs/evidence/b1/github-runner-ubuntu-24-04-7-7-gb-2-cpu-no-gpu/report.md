### GitHub runner ubuntu-24.04, 7.7 GB, 2 CPU, no GPU

Ollama 0.40.25, Linux-7.0.0-1020-azure-x86_64-with-glibc2.39, options {"temperature": 0, "seed": 42, "num_ctx": 8192, "num_predict": 512}

| Model | Quant | Valid tool calls | Valid JSON | Required tools | Coverage agrees | Steps (mean) | p50 / p95 s | Output tok/s | Peak Ollama RSS | Gate |
|---|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | Q4_K_M | 58.5% (41) | 30.0% | 0.0% | 10.0% | 4.7 | 9.81 / 38.6 | 12.9 | 51.1 MB | below 90/95 |
| qwen3:1.7b | Q4_K_M | 97.4% (39) | 90.0% | 80.0% | 50.0% | 4.9 | 15.72 / 22.44 | 18.0 | 51.9 MB | below 90/95 |
| qwen3:4b-instruct-2507-q4_K_M | Q4_K_M | 100.0% (38) | 100.0% | 90.0% | 90.0% | 4.8 | 33.45 / 52.99 | 8.2 | 50.2 MB | meets 90/95 |

Gate = the blueprint's selection rule (at least 90% valid tool calls and 95% valid JSON). Fitting in 8 GB is judged separately, on real 8 GB hardware only.
