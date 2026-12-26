# AC-05 evidence: queue filters under 2 seconds

| Run | Date | Machine | Slowest of 965 requests |
|---|---|---|---|
| [claude-workspace](claude-workspace.md) | 26 December 2026 | Claude's cloud workspace, no Docker | 127 ms |

This first run shows that the queries are fast enough on 10,000 claims. It is **not** the final measurement: that one runs on Sadique's Mac with the Docker stack in Milestone 7.

The requests go out one after another, so this says nothing about many users at the same time. The assignment does not ask for that.

How to repeat it: [runbook](../../runbook/docker_compose.md#queue-timing-ac-05).
