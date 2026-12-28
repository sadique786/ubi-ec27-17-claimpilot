# Queue timing (AC-05)

- **Result:** the 2 second limit is **met**. The slowest of 965 requests took 107 ms.
- **Machine:** MacBook Air M4, 16 GB
- **Data:** 10,001 claims
- **Measured by:** the API's own request log (`duration_ms`), so network and browser time are not included.
- **Requests:** 193 different ones, 5 times each, one after another: every subset of the six filters in every sort order, and page 100 with 100 claims.

| Requests | Count | Median ms | 95th percentile ms | Slowest ms |
|---|---|---|---|---|
| no filter | 15 | 5 | 9 | 10 |
| `queue` alone | 15 | 8 | 10 | 10 |
| `route` alone | 15 | 4 | 6 | 6 |
| `status` alone | 15 | 4 | 8 | 8 |
| `loss_type` alone | 15 | 4 | 6 | 7 |
| `cover_type` alone | 15 | 4 | 7 | 7 |
| `q` alone | 15 | 6 | 12 | 12 |
| 2 filters | 225 | 6 | 12 | 23 |
| 3 filters | 300 | 6 | 12 | 107 |
| 4 filters | 225 | 6 | 10 | 18 |
| 5 filters | 90 | 7 | 11 | 21 |
| 6 filters | 15 | 6 | 9 | 9 |
| sorted by `newest` | 325 | 6 | 12 | 107 |
| sorted by `due_soonest` | 320 | 6 | 12 | 24 |
| sorted by `highest_score` | 320 | 7 | 12 | 25 |
| 100th page of 100 claims | 5 | 11 | 13 | 13 |
| **all requests** | 965 | 6 | 12 | 107 |
