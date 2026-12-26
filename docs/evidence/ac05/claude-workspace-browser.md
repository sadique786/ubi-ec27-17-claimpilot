# Queue timing in the browser (AC-05)

- **Result:** the 2 second limit is **met**. The slowest of 50 changes took 89 ms.
- **What is measured:** the time from a click, a choice or Enter until the new rows are on the screen. It includes the network, the API, the database and drawing the page.
- **Date:** 26 December 2026
- **Machine:** Claude's cloud workspace (4 CPU cores, 16 GB, no Docker), with Chromium, the API and PostgreSQL 16 on the same machine
- **Data:** 10,000 claims
- **Frontend:** the production build, at 1280 px
- **Changes:** ten, made one after another by a script, in 5 rounds. The filters add up until "Clear all filters", as they do for a user.

| Change | Median ms | Slowest ms |
|---|---|---|
| Loss type: theft | 39 | 73 |
| Cover type: comprehensive | 33 | 47 |
| Sort: highest score | 34 | 40 |
| Queue: Complex | 80 | 85 |
| Status: New | 37 | 50 |
| Clear all filters | 85 | 88 |
| Suggested route: Fast track | 49 | 52 |
| Sort: decision due first | 46 | 68 |
| Next page | 80 | 89 |
| Search: CLM-00012 | 63 | 68 |
| **all 50 changes** | 50 | 89 |

The script steers Chromium with Playwright, which is not a package of this project, so the script is not in the repository. The [API measurement](claude-workspace.md) covers far more filter combinations and can be repeated with the runbook.
