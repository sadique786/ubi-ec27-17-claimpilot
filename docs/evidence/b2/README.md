# Benchmark B2 results

B2 checks which embedding model finds the right clause more often ([ADR-005](../../adr/ADR-005-local-models.md)). **Neither model passed the rule.** Sadique Ul Hussain then chose `nomic-embed-text` with eight retrieved clauses instead of five ([ADR-005, amendment 3](../../adr/ADR-005-local-models.md)).

Both models embed the 78 clauses and the 40 [tuning questions](../../../ai/eval/tuning_questions.toml). For each question, every clause is ranked by cosine similarity.

**Rule, fixed before the first run:** the model with more answerable questions that have an expected clause in the first five wins. A tie goes to `all-minilm`, because it is smaller. At least 27 of 30 are needed; if neither model reaches that, keyword search is discussed first.

## First run, 26 December 2026

| Folder | Machine |
|---|---|
| [claude-s-workspace-16-gb-4-cpu-no-gpu/](claude-s-workspace-16-gb-4-cpu-no-gpu/report.md) | Claude's cloud workspace, 16 GB, 4 CPU, no GPU, Ollama 0.40.25 |

| Model | In first 5 | In first 8 | Median time per question | Rule |
|---|---|---|---|---|
| `all-minilm` | 25 of 30 | 26 of 30 | 6 ms | not met |
| `nomic-embed-text` | 25 of 30 | 28 of 30 | 39 ms | not met |

The files are the unchanged output of the script. The times are for this machine only. B2 has not been run on Sadique's Mac. The ranking hardly depends on the machine, so that run is optional.

## What was compared next

Same 30 questions, same day, same machine. Each number counts the questions with an expected clause among the retrieved ones.

| Variant | all-minilm, first 5 | all-minilm, first 8 | nomic-embed-text, first 5 | nomic-embed-text, first 8 |
|---|---|---|---|---|
| As designed | 25 | 26 | 25 | **28** |
| PostgreSQL keyword search added | 22 | 27 | 24 | 28 |
| Document title added to the embedded text | 27 | 28 | 27 | 28 |

- Keyword search means PostgreSQL full-text search in English, any word of the question, with the title weighted higher. The two rankings were combined with reciprocal rank fusion (constant 60). Alone, it found 18 of 30 in the first five.
- These variants came from a throwaway script that is not in the repository. `b2_embeddings.py` still applies the original rule.
- With 30 questions, a difference of one or two can be chance.

**This is not the test of the system.** Claude wrote the tuning questions, and the search was chosen on them. The independent test is the 20 final questions (AC-12).

## Checked again in PostgreSQL (M5.2)

After `ingest-corpus` had loaded the real embeddings, the same questions were searched with SQL as `claimpilot_app`: 25 of 30 in the first five and 28 of 30 in the first eight, the same as B2. A search took 0.8 ms (median) and 4.3 ms at most, without a vector index.

## How to run

[ollama_setup_macos.md, section 6](../../runbook/ollama_setup_macos.md#6-run-benchmark-b2). Each machine gets its own folder with one JSON file per model and a `report.md`.
