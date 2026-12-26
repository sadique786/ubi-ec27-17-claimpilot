# Queue timing (AC-05)

- **Result:** the 2 second limit is **met**. The slowest of 965 requests took 127 ms.
- **Machine:** Claude's cloud workspace (4 CPU cores, 16 GB, no Docker, PostgreSQL 16 on the same machine)
- **Data:** 10,000 claims
- **Measured by:** the API's own request log (`duration_ms`), so network and browser time are not included.
- **Requests:** 193 different ones, 5 times each, one after another: every subset of the six filters in every sort order, and page 100 with 100 claims.

| Requests | Count | Median ms | 95th percentile ms | Slowest ms |
|---|---|---|---|---|
| no filter | 15 | 12 | 20 | 22 |
| `queue` alone | 15 | 18 | 27 | 30 |
| `route` alone | 15 | 10 | 26 | 32 |
| `status` alone | 15 | 15 | 46 | 50 |
| `loss_type` alone | 15 | 11 | 27 | 28 |
| `cover_type` alone | 15 | 11 | 36 | 43 |
| `q` alone | 15 | 16 | 57 | 58 |
| 2 filters | 225 | 16 | 37 | 127 |
| 3 filters | 300 | 16 | 29 | 47 |
| 4 filters | 225 | 16 | 24 | 29 |
| 5 filters | 90 | 16 | 22 | 117 |
| 6 filters | 15 | 17 | 20 | 22 |
| sorted by `newest` | 325 | 16 | 30 | 127 |
| sorted by `due_soonest` | 320 | 15 | 28 | 73 |
| sorted by `highest_score` | 320 | 18 | 30 | 60 |
| 100th page of 100 claims | 5 | 21 | 23 | 23 |
| **all requests** | 965 | 16 | 29 | 127 |

