## Runner capacity (the machine, not ClaimPilot)

| CPUs | RAM | Swap | Free disk at start | Free disk at end |
|---|---|---|---|---|
| 2 | 7932 MB | 3071 MB | 11954 MB | 106 MB |

## ClaimPilot measured

- Lowest MemAvailable during the run: **3137 MB**
- Pages swapped out during the run: **21** (pass rule: 0)

| Container | Peak memory (cgroup memory.peak) |
|---|---|
| claimpilot-frontend-1 | 8 MB |
| claimpilot-backend-1 | 85 MB |
| claimpilot-db-1 | 84 MB |
