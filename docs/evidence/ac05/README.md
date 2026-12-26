# AC-05 evidence: queue filters under 2 seconds

| Run | Date | Machine | Measured | Slowest |
|---|---|---|---|---|
| [claude-workspace](claude-workspace.md) | 26 December 2026 | Claude's cloud workspace, no Docker | 965 API requests | 127 ms |
| [claude-workspace-browser](claude-workspace-browser.md) | 26 December 2026 | the same | 50 filter changes in the browser, until the rows are visible | 89 ms |

These first runs show that the queue is fast enough on 10,000 claims. They are **not** the final measurement: that one runs on Sadique's Mac with the Docker stack in Milestone 7.

The requests go out one after another, so this says nothing about many users at the same time. The assignment does not ask for that.

How to repeat the API run: [runbook](../../runbook/docker_compose.md#queue-timing-ac-05).
