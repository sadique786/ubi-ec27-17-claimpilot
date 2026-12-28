# AC-07 evidence: from a clean clone to the running application on 8 GB

The assignment asks for a clean clone that runs with `docker compose up` on a laptop with 8 GB of memory, in less than 30 minutes.

**These are first runs, on the commits named here. The final rehearsal is still to come:** no later version, including the one with the longer limit for questions, has been tested on these two machines.

All runs on 28 December 2026, with Ollama, document search and agent:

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

"Checked" means that `infra/smoke-test.sh` passed: login, 10,000 claims, a new claim, a second pipeline run.

## 8 GB machine

A GitHub runner for private repositories (7,931 MB, Linux), measured by the manual `8 GB measurement` workflow: [run 1](https://github.com/sadique786/ubi-ec27-17-claimpilot/actions/runs/52275333541), [run 2](https://github.com/sadique786/ubi-ec27-17-claimpilot/actions/runs/52287145086) ([lines from its log](github-runner-8gb.txt)). The points about memory are from run 2.

- **The memory is enough:** 2,240 MB were still available at the lowest point. Nothing crashed. The containers of database, backend and frontend had peaks of 169, 170 and 8 MB; almost all the rest is Ollama.
- **Swap: our own rule of 0 pages was missed.** 21,589 pages (84 MB) were swapped out during the whole job, set-up included.
- **It is slow without a graphics chip.** In run 2, two questions needed more than 90 seconds and got an error message. The limit was then raised to 180 seconds ([ADR-012](../../adr/ADR-012-rag-grounding.md)). **Whether that is enough on 8 GB is not measured yet.**
- The agent runs of run 1 all took longer than the old limit of three minutes. The limit was raised to ten minutes for these measurements, and then in the application ([ADR-006](../../adr/ADR-006-triage-agent.md)).
- It is a server, not a laptop: a desktop and a browser would need some of the free memory.

## Mac

Run by Sadique with a fresh clone, its own containers and an empty database: [agent times](macbook-agent.txt), [memory every few seconds](macbook-memory.txt). Docker's base images were probably there from earlier builds. Docker Desktop itself needs some memory on top.

The agent runs on both machines only measure time. They are not part of the evaluation for AC-03, and nobody marked them.

**Still to do:** the final rehearsal, with the final version, on both machines.
