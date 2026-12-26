# ADR-010: An online claim uses the pipeline's own functions, in-process

- **Status:** Accepted, with amendment 1 (2026-12-26)
- **Date:** 2026-12-25
- **Decider:** Sadique Ul Hussain (blueprint revision 2.1, ER-A; Milestone 2 design)

## Context

A claim can arrive in a batch file or through `POST /claims/fnol` (M3). Both must get the same validation, coverage result, indicators and route. Two implementations would drift apart.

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
- The function is built and tested in M2.5; `POST /claims/fnol` calls it from M3.3.
- The function writes no files. Amendment 1 says where the raw JSON of an online claim is kept.

## Amendment 1 (2026-12-26, M3.3): saving an online claim

Approved by Sadique Ul Hussain on 2026-12-25 with the Milestone 3 design. **Point 1 changes blueprint revision 2.1.**

1. **The raw JSON is kept in the claim's audit row, not in a Bronze file.** A file cannot be part of a database transaction, so a crash could leave a file without a claim. The audit row is saved with the claim and can never be changed. Batch data keeps its Bronze files.
2. **The server sets the claim ID and the report time.** IDs are `CLM-API-000001` onwards, from a database sequence; a refused or failed request can leave a gap. A report time from the client could change the result of claims already stored on the policy.
3. **Claims on one policy take turns**, with a PostgreSQL advisory lock on the policy number. Without it, two claims arriving together would not count each other, and the next batch would give a different result.
4. **The API refuses what a handler can correct:** an unknown policy number, a loss date after today (UTC), and an estimate of zero or above £500,000. The batch keeps such claims and flags them, because it has nobody to ask.

If policies, rules and earlier claims do not change, the next batch gives an online claim the same rows.
