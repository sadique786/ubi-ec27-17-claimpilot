# ADR-010: An online claim uses the pipeline's own functions, in-process

- **Status:** Accepted
- **Date:** 2026-12-25
- **Decider:** Sadique Ul Hussain (blueprint revision 2.1, ER-A; Milestone 2 design)

## Context

A claim can arrive in a batch file or through `POST /claims` (M3). Both must get the same validation, coverage result, indicators and route. Two implementations would drift apart.

## Decision

`pipelines.fnol.process_fnol(record, policy, earlier_claims)` handles one claim. It calls the functions that the batch calls: `silver.parse_claim` for validation and `gold.build_gold` for the rules.

- It is a plain function: no database, no HTTP. The backend reads the policy and the earlier claims, calls it, and saves the claim, its triage row and its Gold row in one transaction.
- An invalid record raises `InvalidFnol` with every problem, which the API will return as a 422.
- "Earlier claims" are those reported before this one on the same policy, with the claim ID deciding ties. A result therefore never depends on claims that arrive later.
- The next batch run recomputes every stored claim, online ones included, and gets the same rows.

## Alternatives rejected

- **A message queue or a pipeline service:** one more container to run, and the handler would have to wait for the route.
- **Rules in SQL or triggers:** a second implementation, and hard to unit test.
- **Start the batch CLI for one claim:** slow, and the backend would need the pipeline's database credentials.

## Consequences

- The backend imports `pipelines`, so its image contains pandas and pyarrow.
- `queue_metrics` changes only when a batch runs. Screens show its "as of" time.
- The function is built and tested in M2.5; no endpoint calls it before M3.
- The blueprint also stores the raw JSON of an online claim in Bronze. This function writes no files, so M3 decides how that copy is kept.
