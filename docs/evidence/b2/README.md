# Benchmark B2 results

B2 checks which embedding model finds the right clause more often ([ADR-005](../../adr/ADR-005-local-models.md)). **There is no result yet.**

Both models embed the 78 clauses and the 40 [tuning questions](../../../ai/eval/tuning_questions.toml). For each question, every clause is ranked by cosine similarity.

**Rule, fixed before the first run:** the model with more answerable questions that have an expected clause in the first five wins. A tie goes to `all-minilm`, because it is smaller. At least 27 of 30 are needed; if neither model reaches that, keyword search is discussed first.

How to run: [ollama_setup_macos.md, section 6](../../runbook/ollama_setup_macos.md#6-run-benchmark-b2). Each machine gets its own folder with one JSON file per model and a `report.md`. The tuning questions were written by Claude and are not the final test of the system (AC-12).
