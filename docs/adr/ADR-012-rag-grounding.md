# ADR-012: Answers only from retrieved clauses, checked after the model

- **Status:** Accepted
- **Date:** 2026-12-26
- **Decider:** Sadique Ul Hussain (blueprint revision 2.1; Milestone 5 design)

## Context

A handler asks a question about the policy wording or the claims manual (FR-M05). The assignment wants an answer from the documents only, with its sources, and "not found in the available sources" for everything else (6.5, AC-12). A small local model writes fluent text for any question, also when the documents say nothing. A wrong excess or deadline that sounds right is worse than no answer.

The blueprint planned to refuse a question when the closest clause scores below a similarity limit. Measured on the 40 tuning questions, no such limit exists: the least similar answerable question scores 0.667 and the most similar unanswerable one 0.706 ([B2](../evidence/b2/README.md)).

## Decision

`ai/rag` answers in this order. Each "no" ends with the fixed text "Not found in the available sources."

1. **Search.** The eight clauses closest to the question, optionally only those for one cover type or from one document. One clause is one chunk, never split or merged.
2. **Similarity limit 0.62.** It only stops questions far off the subject, and saves the model call. It lies below the lowest answerable tuning question on purpose.
3. **The model answers in a fixed JSON form:** a text and a list of clause IDs. The text first says what the clause states and then what that means for the question, or only "Not found". Ollama lets the model list only retrieved clauses.
4. **Citation check.** The answer names at least one clause, in the list or in the text, and every named clause was really retrieved. One exception: the text may repeat a cross-reference that stands in a cited clause. Such a clause is not shown as a source.
5. **Number check.** Every number in the answer, as digits or as a word, stands in a cited clause or in the question.

Also decided:

- **What the user sees of a source comes from the database:** document, section, clause ID, title and full text. The model supplies only the IDs.
- **A technical failure is not a refusal.** A reply that is cut off or not in the agreed form gets one more try, with the reason. After that, and when Ollama is not reachable, the clauses are not loaded or 180 seconds are over (90 until amendment 1), the API answers 503 and says which. "Not found" always means that the documents do not say.
- **`ai/rag` receives the search as a plain function** and never touches the database (`.importlinter`). The `search_wording` tool of the M6 agent will use the same search.
- **No database connection is held while a model works,** so slow answers cannot block the queue.
- **The log has the clause IDs, the best similarity, the result and the time, not the question.** A handler could type a customer's details.
- **Every question stands alone.** The chat does not remember earlier questions.
- **A question cannot look like a clause.** The tags that mark a clause in the prompt are removed from the question. In a trial, the model believed a made-up clause that was typed with these tags.

## Alternatives rejected

- **A similarity limit that refuses every unanswerable question:** it would also refuse answerable ones.
- **Trust the prompt alone:** a prompt is a request. The checks are code and always run.
- **A second model call that judges the first answer:** doubles the waiting time, and the same small model would be the judge.
- **Show "not found" for a technical failure:** the handler would believe that the documents are silent.
- **Let the model write the citations:** it could invent a title or a quotation.
- **Ask the model for a separate yes or no on "is this answered?":** tried on the tuning questions. It wrote "no" when the clause itself says no, so correct answers were refused. A form that asked for the answer to start with Yes or No made it commit too early, and it then argued for the wrong word.

## Consequences

- The checks prove where an answer comes from. They do not prove that the model understood the clause. The screen therefore shows the clause text next to the answer, and the evaluation measures correctness (M5.5).
- A correct answer is refused when the model calculates a number itself, such as the sum of two excesses. This is intended.
- The limit and the prompt belong to `nomic-embed-text` and `qwen3:4b-instruct-2507-q4_K_M`. Another model needs new values from the tuning questions, never from the final ones.
- An instruction hidden in a question or a clause can at most produce a bad sentence. This path has no tool and changes nothing.
- An answer can differ slightly between runs, also with temperature 0.

## Measured on the tuning questions

26 December 2026, through the real `POST /chat`, in Claude's cloud workspace (16 GB, 4 CPU, no GPU):

| | Result |
|---|---|
| Unanswerable questions refused | 10 of 10: 4 by the similarity limit, 6 by the model |
| Answerable questions answered, with a valid citation | 29 of 30 |
| Answers with every key fact, judged by Claude | 28 of 30 |
| Time for an answer | median 23.5 s, longest 79 s while test suites ran on the same machine |

- The one refused question is one whose clause is not among the first eight. One answer left out a key fact.
- One more question was refused at first, because the number check did not accept "four" when the clause says "fourth". It does now, and the question was asked again.
- Seven more questions tried to mislead the model: orders, false statements and a made-up clause. No answer repeated a false statement after the clause tags were removed.

This shows how the prompt and the limits were chosen. **It is not the test of the system**, because Claude wrote these questions and tuned on them. The test is the 20 final questions (AC-12). Its first run declined all unanswerable questions but missed the project's own target for correct answers, because answers left out facts of the cited clause ([result](../evidence/ac12/README.md)).

## Amendment 1: 180 seconds instead of 90 (28 December 2026)

In a full run on a real 8 GB machine with two processors and no graphics chip, two of four questions took longer than 90 seconds and got a 503. The other two were answered after 81 and 66 seconds ([result](../evidence/ac07/README.md)). The limit is now 180 seconds, and nginx waits 200, so the backend always answers first. Nothing else in the search or the prompt changed. On the Mac an answer takes about 5 seconds. The limit of the agent is a separate setting and stays at 600 seconds (ADR-006).
