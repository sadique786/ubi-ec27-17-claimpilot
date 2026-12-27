# ADR-013: Three separate evaluations

- **Status:** Accepted
- **Date:** 2026-12-26
- **Decider:** Sadique Ul Hussain (blueprint revision 2.1; Milestone 5 design)

## Context

ClaimPilot has three parts that can be wrong in different ways: rules in code, document search with a language model, and an agent that proposes next steps. One number for all of them would hide which part fails. A language model that grades another one would add an error that nobody measures.

## Decision

Each part has its own test set, its own report and its own pass marks, fixed before the first result.

| Evaluation | Compared with | Needs a model | Report |
|---|---|---|---|
| Coverage rules (AC-01) | 30 labels written by Sadique | No | [ac01](../evidence/ac01/README.md) |
| Document search and answers (AC-12) | 20 questions written by Sadique | Yes | [ac12](../evidence/ac12/README.md) |
| Agent (AC-03) | 10 fixed claims, one per situation, marked by Sadique | Yes | `ai/eval/agent_evaluation.py`, report in docs/evidence/ac03 after the final run |

For document search:

- **Tuning and testing are separate.** Claude wrote 40 tuning questions; they chose the embedding model, the similarity limit and the prompt. Sadique writes the 20 final questions before seeing any answer of the system, and they choose nothing.
- **The whole path is tested.** `ai/eval/rag_evaluation.py` signs in and uses the real `POST /chat`.
- **A program counts what is countable:** refusals, the rank of an expected clause, valid citations. **A person decides whether an answer is correct.**
- **The first result stays on record.** A run is never overwritten. After a fix, the next run is called a repeat on known questions.
- An answerable question that is refused, or ends in an error, counts as not correct.

## Alternatives rejected

- **One blended accuracy:** 30 correct rules would hide five wrong answers.
- **A language model as the judge:** the only models that fit the machine are the one being tested or smaller ones.
- **One question set for tuning and testing:** the result would look better than it is.

## Consequences

- More evaluation code, but each acceptance criterion has its own evidence.
- With 16 answerable questions, one answer is about six percentage points. The report shows counts next to the pass marks, not percentages.
