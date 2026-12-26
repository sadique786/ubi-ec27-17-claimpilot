# Benchmark B2: embedding models

- **Machine:** Claude's workspace, 16 GB, 4 CPU, no GPU, Ollama 0.40.25
- **Task:** find the right clause among 78 for 30 answerable tuning questions
- **Rule, fixed before the run:** most questions with an expected clause in the first 5, a tie goes to the smaller model, at least 27 of 30 needed
- **Rule result:** no model finds enough clauses; discuss keyword search

| Model | Vector length | First | In first 3 | In first 5 | In first 8 | Median ms per question |
|---|---|---|---|---|---|---|
| `all-minilm` | 384 | 15 | 21 | 25 | 26 | 6 |
| `nomic-embed-text` | 768 | 16 | 24 | 25 | 28 | 39 |

Similarity of the closest clause, which decides where a limit can be:

| Model | Lowest, answerable | Highest, not answerable | Unanswerable questions below the lowest answerable |
|---|---|---|---|
| `all-minilm` | 0.423 | 0.509 | 7 of 10 |
| `nomic-embed-text` | 0.667 | 0.706 | 5 of 10 |

Questions whose expected clause is not in the first 5:

- `all-minilm`: T01 (rank 7), T05 (rank 10), T11 (rank 34), T20 (rank 16), T25 (rank 27)
- `nomic-embed-text`: T05 (rank 7), T07 (rank 8), T11 (rank 16), T20 (rank 15), T26 (rank 6)
