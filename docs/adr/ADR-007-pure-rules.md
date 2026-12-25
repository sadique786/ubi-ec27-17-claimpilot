# ADR-007: Pure-Python core/ owns all rules; the LLM is never authoritative

- **Status:** Accepted
- **Date:** 2026-12-25
- **Decider:** Sadique Ul Hussain (blueprint revision 2.1, D6; Milestone 2 design)

## Context

The same rules are needed in three places: the batch pipeline, a single online claim and the agent's tools. Coverage must be right on at least 27 of 30 hand-labelled claims (AC-01) and must give the same answer every time. A small local model cannot promise either.

## Decision

- Coverage, excess, fraud indicators, triage and field validators live once in `core/`, as pure functions. Facts, including all dates, are passed in. No database, file, network, clock or model call; import-linter checks the imports.
- Every coverage result cites clause IDs of the policy wording. A test checks that each ID used in `core/` exists in `corpus/`.
- An unknown loss type or circumstance is an error, not a guess.
- Stored results carry `RULES_VERSION`, so an old result can be explained after a rule changes.
- The LLM may explain and cite a result. If it disagrees, the rule result stands and the conflict is shown to the team leader.

## Alternatives rejected

- **Let the LLM decide coverage:** not repeatable, and its explanation cannot prove correctness.
- **SQL rules in PostgreSQL:** harder to test, and the wording's order of checks becomes hard to read.
- **A rules engine library:** a dependency and a second language for about 20 rules.

## Consequences

- Changing the wording may need a change in `core/`, its tests and `RULES_VERSION` together.
- Rules can only use facts recorded as fields. A circumstance mentioned only in the free text is not seen by the rules, so a person must read the description.
