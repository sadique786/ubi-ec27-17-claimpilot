# AC-05 evidence: queue filters under 2 seconds

| Run | Date | Machine | Measured | Slowest |
|---|---|---|---|---|
| [macbook-docker](macbook-docker.md) | 28 December 2026, commit `5b5d272` | Sadique's MacBook Air M4, Docker stack from a clean clone, 10,001 claims | 965 API requests | **107 ms** |
| [claude-workspace](claude-workspace.md) | 26 December 2026 | Claude's cloud workspace, no Docker | 965 API requests | 127 ms |
| [claude-workspace-browser](claude-workspace-browser.md) | 26 December 2026 | the same | 50 filter changes in the browser, until the rows are visible | 89 ms |

The run on the Mac is the measurement for Milestone 7. The two runs in Claude's workspace are earlier ones.

The filter for time targets (`sla`) is newer than the timing script, which does not send it. Sadique timed it on the same stack with `curl`: five requests for overdue claims took 37 to 53 ms, and five for claims due within 24 hours took 32 to 33 ms, network included.

The requests go out one after another, so this says nothing about many users at the same time. The assignment does not ask for that.

How to repeat the API run: [runbook](../../runbook/docker_compose.md#queue-timing-ac-05).
