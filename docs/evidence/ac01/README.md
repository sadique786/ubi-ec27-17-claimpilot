# AC-01 evidence: coverage rules against 30 labels

| Run | Rules commit | Labels commit | Result |
|---|---|---|---|
| [run-1](run-1.md) | `4bbd46b` (rules 1.0.0) | `11012d9` | 30 of 30 correct, pass mark 27 |

Run 1 is the first and only comparison. The order was:

1. The rules were finished on 25 December 2026, before any label was on GitHub.
2. The labels were committed. The rules were not shown to Sadique, and the author of the rules did not open the labels.
3. The rules were committed unchanged, then compared once.

**What the score does not show.** The policy wording and the rules have the same author, and the wording states the order of its decision steps (PW-N.7). The score shows that the rules follow this wording on 30 cases. It says nothing about real policies.

**Open:** how the labels were written, and whether any tool helped to check or correct them, is still to be recorded here by Sadique. Until then, do not describe the labels as independent.
