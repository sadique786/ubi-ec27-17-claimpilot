# AC-07 evidence: from a clean clone to the running application on 8 GB

The assignment asks for a clean clone that runs with `docker compose up` on a laptop with 8 GB of memory, in less than 30 minutes.

## Rehearsal on commit `f882f6d`

Both machines ran the same version on 29 December 2026, with Ollama, document search and agent. Full commit ID: `f882f6d61cc3894d3bfd40c3e55f3060f76b2d7f`. It has the redesigned screens. Outside the documents, only files in `frontend/src` changed after `5b5d272`, the version of the [rehearsal before](#rehearsal-on-commit-5b5d272). A later change to the application would need new runs.

| | 8 GB machine | MacBook Air M4, 16 GB |
|---|---:|---:|
| Processor | 2 cores, no graphics chip | Apple M4 |
| Clean clone to checked application (limit 30 minutes) | **206 s** | **44 s**, Docker reused earlier build steps |
| Ollama and both models | installed in that time | already there |
| Agent runs that ended with a proposal | 10 of 10 | 2 of 2 |
| Time of an agent run | 95 to 131 s | 20 and 16 s |
| Questions answered (limit 180 s) | 4 of 4, the last three in 25 to 47 s | 2 of 2, 9 s each |
| Memory | at least 2,263 MB available | not measured in this run |

"Checked" means that `infra/smoke-test.sh` passed: login, 10,000 claims, a new claim, a question, a second pipeline run.

### 8 GB machine, `f882f6d`

The manual `8 GB measurement` workflow on a GitHub runner for private repositories (7,932 MB, Linux): [run 52494520141](https://github.com/sadique786/ubi-ec27-17-claimpilot/actions/runs/52494520141), [lines from its log](github-runner-8gb-f882f6d.txt).

- **The memory is enough.** Nothing crashed. The containers of database, backend and frontend had peaks of 141, 174 and 8 MB.
- **Swap: our own rule of 0 pages was missed again.** 27,720 pages (108 MB) were swapped out during the whole job, set-up included.
- The machine was about as fast as in the rehearsal before. No question came near the limit of 180 seconds, so this run does not show either whether that limit is enough on a slower machine.
- It is a server, not a laptop: a desktop and a browser would need some of the free memory.

### Mac, clean clone, `f882f6d`

Run by Sadique with a fresh clone, its own containers and an empty database. The smoke test passed. Database, backend and frontend were healthy; migration, pipeline and corpus ended with 0. The 44 seconds are not the time for a Mac that has never built the project, because Docker reused images and build steps from earlier installations.

Sadique then worked through the application in the browser. The 26 screenshots, the terminal output and the logs are kept outside the repository. Claude compared them. Times are UTC.

| Checked | Result | Seen in |
|---|---|---|
| New claim with a loss date in the future, 10:03 | Refused with 422, and the field is marked | Screenshot, log |
| New claim CLM-API-000002 by `handler1`, 10:05 | Saved. Not covered, because the loss is outside the policy period (PW-1.3) | Screenshot, log |
| Question "Is theft covered?", 10:05 | Answered in 8.8 s with PW-B.3 and PW-X.6 | Screenshot, log |
| Agent run on CLM-005006, 10:12 | Simulated offer of £1,048 (£1,448 minus £400) with three clauses; three repairers suggested | Screenshot, log |
| Photo details on CLM-005006 by `handler1`, 10:12, during the agent run | Saved, and shown in the list and the history. The run ended normally | Screenshot, log |
| Agent run on CLM-005106, 10:17 | Not covered (PW-1.2, PW-D.4); proposed to confirm the complex route | Screenshot, log |
| Approval of the first proposal by `teamlead1`, 10:21 | The claim is decided with the offer of £1,048, and the history has the entry | Screenshot, log |
| Rejection of the second proposal by `teamlead1`, 10:23 | The claim is new again, and the history has the entry | Screenshot, log |
| Overview, 10:30 | 10,002 claims: 10,001 new, 1 dispositioned. Time targets: 9,999 overdue, 2 due later, 1 decided late | Screenshot |
| `handler1` opens the Approvals page, about 10:30 | Refused: "This action needs the team_leader role", with a request ID | Screenshot |
| Phone layout, window about 490 pixels wide | Menu, queue with its filters, claim, new claim, wording chat and Approvals in one column | Screenshots |
| Logs, 09:51 to 10:26 | No server error in 453 requests to the backend and 557 to nginx, health checks included. Slowest of 48 requests for the claims list: 44 ms | Log |

**Limits of this rehearsal:**

- The logs were saved before the last two checks, the Overview and the refused handler. Their evidence is the screenshots.
- The Overview was not seen in the phone layout on the Mac. In Claude's workspace it was checked in a browser from 320 pixels up.
- At phone width, the tabs of the queue scroll sideways inside their own row and show a scrollbar on this Mac.
- The memory on the Mac was not measured.

## Rehearsal on commit `5b5d272`

**This run tested the version before the redesign of the screens.** Both machines ran the same version on 28 December 2026, with Ollama, document search and agent. Full commit ID: `5b5d272718232a3d68503118c151b65ea3cc5f4f`.

| | 8 GB machine | MacBook Air M4, 16 GB |
|---|---:|---:|
| Processor | 2 cores, no graphics chip | Apple M4 |
| Clean clone to checked application (limit 30 minutes) | **214 s** | **85 s** |
| Ollama and both models | installed in that time | already there |
| Agent runs that ended with a proposal | 10 of 10 | 2 of 2 |
| Time of an agent run | 89 to 131 s | 15 and 18 s |
| Questions answered (limit 180 s) | 4 of 4, the last three in 24 to 46 s | 2 of 2, 9 s each |
| Memory | at least 2,252 MB available | not measured in this run |

"Checked" means that `infra/smoke-test.sh` passed: login, 10,000 claims, a new claim, a question, a second pipeline run.

### 8 GB machine

The manual `8 GB measurement` workflow on a GitHub runner for private repositories (7,932 MB, Linux): [run 52340103747](https://github.com/sadique786/ubi-ec27-17-claimpilot/actions/runs/52340103747), [lines from its log](github-runner-8gb-5b5d272.txt).

- **The memory is enough.** Nothing crashed. The containers of database, backend and frontend had peaks of 141, 174 and 8 MB.
- **Swap: our own rule of 0 pages was missed again.** 24,508 pages (96 MB) were swapped out during the whole job, set-up included.
- **The shorter times are not an improvement of the application.** The agent and the models did not change after run 2 below, but the same claims took less than half the time: GitHub gave us a faster machine with the same description. No question came near the limit of 180 seconds, so this run does not show whether that limit is enough on a slower machine.
- It is a server, not a laptop: a desktop and a browser would need some of the free memory.

### Mac, clean clone

Run by Sadique with a fresh clone, its own containers and an empty database. The smoke test passed. Database, backend and frontend were healthy; migration, pipeline and corpus ended with 0. Docker may have reused images and build steps from earlier installations, so 85 seconds is not the time for a Mac that has never built the project.

Sadique then worked through the application in the browser. The report with nine screenshots, four later screenshots and the terminal output are kept outside the repository. Claude compared them with the backend's log, which has no server error. Times are UTC.

| Checked | Result | Seen in |
|---|---|---|
| New claim CLM-API-000002 by `handler1`, 17:17 | Saved. Not covered, because the loss is outside the policy period (PW-1.3) | Screenshot, log |
| Question "Is theft covered?", 17:20 | Answered in 8.8 s with PW-B.3 and PW-X.6 | Screenshot, log |
| Agent run on CLM-005006, 17:21 | Simulated offer of £1,048 (£1,448 minus £400) with three clauses; three repairers suggested | Screenshot, log |
| Approval of that proposal by `teamlead1`, 17:25 | The claim is decided with the offer of £1,048, and the history has the entry | Screenshot, log |
| Agent run on CLM-005106, 17:24 | Not covered (PW-1.2, PW-D.4); proposed to confirm the complex route | Screenshot, log |
| Rejection of that proposal by `teamlead1`, 17:25 | The claim is new again, and the history has the entry | Screenshot, log |
| Time targets, 17:26 | 10,002 claims: 9,999 overdue, 2 due later, 1 decided late | Screenshot |
| Photo details on CLM-005006 by `teamlead1`, 17:57 | Saved, and shown in the list and the history. The checksum is the same as the one Claude calculated from the photo file | Screenshot, log |
| `handler1` opens the Approvals page, 18:08 | Refused with 403. The request ID on the screen is the one in the log | Screenshot, log |
| Queue filters | 965 requests, the slowest 107 ms. Time-target filter: 10 requests, the slowest 53 ms | [AC-05](../ac05/README.md) |

**Limits of this rehearsal:** in the phone layout only the Approvals page was seen, with the refusal. The memory on the Mac was not measured.

**Checked separately, not in the clean clone:** on the same day, 20:11 to 20:15, Sadique opened the installation of the [manual browser rehearsal](#manual-browser-rehearsal-on-the-mac) below. It runs `889ad58`, which has the same application code as `5b5d272`: only documents and two test files changed between them. The pictures and the log are kept outside the repository too.

- **Phone layout:** the queue, a claim, the Overview and the wording chat are shown in one column with the Menu button, and nothing is cut off. The window was 492 pixels wide, not 375. [Pictures at 375 pixels](../m4/README.md) are from Milestone 4, an earlier version.
- **Log of the frontend container (nginx),** 15:11 to 20:15: 1,597 requests, of which 1,384 are Docker's own health checks. There is no server error. Twelve requests were refused with 401: eleven sign-ins, and one request after the end of a session (see [below](#manual-browser-rehearsal-on-the-mac)).

## Earlier runs

**These runs tested the commits named here, not `f882f6d` or `5b5d272`.** All on 28 December 2026, with Ollama, document search and agent:

| | 8 GB machine, run 1 | 8 GB machine, run 2 | MacBook Air M4, 16 GB |
|---|---:|---:|---:|
| Tested commit | `af8d15d` | `c3986b2` | `68eb45d` |
| Processor | 2 cores, no graphics chip | 2 cores, no graphics chip | Apple M4 |
| Clean clone to checked application | **261 s** | **247 s** | **76 s** |
| Ollama and both models | installed in that time | installed in that time | already there |
| Agent runs that ended with a proposal | 10 of 10 | 10 of 10 | 10 of 10 |
| Time of an agent run | 197 to 326 s | 238 to 329 s | 14 to 20 s |
| Questions answered within 90 s, the limit in these commits | 0 of 1 | 2 of 4 (66 and 81 s) | 1 of 1 |
| Memory | not measured (error in the script) | at least 2,240 MB available | at most 4,454 MB for containers and Ollama |

Full commit IDs: `af8d15de65414cc92b8ab691205e7673eba21d06`, `c3986b218391b1008f6e7683d0ea7016462ad6cf`, `68eb45d6b0327ead05f22ef6b8a350cbe25e11e7`.

### Earlier runs on the 8 GB machine

The same workflow, on a runner with 7,931 MB: [run 1](https://github.com/sadique786/ubi-ec27-17-claimpilot/actions/runs/52275333541), [run 2](https://github.com/sadique786/ubi-ec27-17-claimpilot/actions/runs/52287145086) ([lines from its log](github-runner-8gb.txt)). The points about memory are from run 2.

- **The memory is enough:** 2,240 MB were still available at the lowest point. Nothing crashed. The containers of database, backend and frontend had peaks of 169, 170 and 8 MB; almost all the rest is Ollama.
- **Swap: our own rule of 0 pages was missed.** 21,589 pages (84 MB) were swapped out during the whole job, set-up included.
- **It is slow without a graphics chip.** In run 2, two questions needed more than 90 seconds and got an error message. The limit was then raised to 180 seconds ([ADR-012](../../adr/ADR-012-rag-grounding.md)). Both runs were made before that change.
- The agent runs of run 1 all took longer than the old limit of three minutes. The limit was raised to ten minutes for these measurements, and then in the application ([ADR-006](../../adr/ADR-006-triage-agent.md)).

### Earlier run on the Mac

Run by Sadique with a fresh clone, its own containers and an empty database: [agent times](macbook-agent.txt), [memory every few seconds](macbook-memory.txt). Docker's base images were probably there from earlier builds. Docker Desktop itself needs some memory on top.

The agent runs on both machines only measure time. They are not part of the evaluation for AC-03, and nobody marked them.

### Manual browser rehearsal on the Mac

**Not evidence for AC-07.** Sadique updated an existing installation and database to commit `889ad58` (full ID `889ad58f833f46ea8948dc9bf54a719ce1d685e7`) on 28 December 2026, so there is no clean clone, no start time and no memory figure. MacBook Air M4, 16 GB, Ollama 0.40.25. The report with ten screenshots is kept outside the repository. Times are UTC, as on the screens.

| Seen on the screenshots | Result |
|---|---|
| Time targets as on 1 December 2026, 12:00 | 9,927 claims, 9,775 overdue, 23 due within 24 hours, 129 due later. The link opened exactly 23 claims |
| Claim CLM-009858 | Covered (PW-C.1), excess £150, fast track, three repairers suggested |
| Photo details | Saved at 15:52 and shown in the history, with checksum |
| Agent run 31, started by `handler1` at 15:57 | Proposed a simulated offer of £418 (£568 minus £150) with three clauses. The seven steps shown add up to 12.5 s |
| Decision by `teamlead1` at 16:10 | Approved. The claim is decided, and the history has the entry |

- **Reported, without output in the report:** the commit, the state of the containers, and the connection to Ollama.
- **Session:** `handler1` was signed out during the work, between 15:52 and 15:57. The log of the frontend container shows why: sign-in at 15:24:40, the start of the agent refused with 401 at 15:55:18, which is 30 minutes and 38 seconds later, and a new sign-in at 15:57:07. This is the [fixed limit of 30 minutes](../../api/api_contracts.md#tokens), which is intended.
- **Not checked in this rehearsal:** wording chat, a new claim, a refused handler (403), a rejected or changed proposal, queue timing, small screens. The small screens were looked at later, see [above](#mac-clean-clone).
