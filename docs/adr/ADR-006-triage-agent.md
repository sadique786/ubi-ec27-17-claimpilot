# ADR-006: One LangGraph agent with four read-only look-ups

- **Status:** Accepted
- **Date:** 2026-12-27
- **Decider:** Sadique Ul Hussain (Milestone 6 design, approved 2026-12-26; it changes blueprint revision 2.1 in the points marked with *)

## Context

FR-M06 asks for a triage agent that checks cover and proposes next steps. The assignment (6.6) names four tools, lets the model choose them, and asks for a step limit, a time limit, handled tool errors and a stored trace. The local 4B model is good at calling tools, but it skips look-ups, invents an ID now and then, and can be told things by a caller's description.

## Decision

**One graph** in `ai/agent`, built with LangGraph. The model chooses the look-ups; code decides what counts as a result.

```
read_description -> ask_model <-> run_tools
                        ^
                        v
                    check_reply -> end
```

1. **Read the description first.*** The first call sees only the caller's words and sorts them into one of the six circumstances of the policy wording or "ordinary accident". If this differs from the record, the agent may only propose a request for information, and the team leader gets a warning. On a claim that is not covered anyway it changes nothing, because an exclusion only takes cover away. It never changes the cover result.
2. **Four look-ups:** `get_claim`, `get_policy`, `score_indicators` and `search_wording`. They are plain functions that the backend builds for one claim (`backend/app/agent_tools.py`). They answer only about this claim, and PostgreSQL opens their transactions read-only. `search_wording` finds clauses by ID or by meaning.* A search by meaning also returns the clauses that the rules used, so that the explanation can rest on them. The driver's age is left out (ADR-011).
3. **Code limits the actions*** (`core/actions.py`). The first row that fits counts:

| Claim | The agent may propose |
|---|---|
| Two or more fraud indicators | REFER_SIU (CM-5.3) |
| Referred because a fact is missing or contradicts another one (PW-N.2, PW-N.4, PW-N.5) | REQUEST_INFO (CM-3.3) |
| Not covered | CONFIRM_ROUTE (CM-3.2) |
| The description mentions an exclusion that the record does not have | REQUEST_INFO |
| Covered, fast track, no indicator, no third party, possible offer above zero | SETTLEMENT_OFFER or REQUEST_INFO (CM-4.1, CM-6.2) |
| Every other claim | CONFIRM_ROUTE or REQUEST_INFO |

4. **The reply is JSON text, checked by code*** (`ai/agent/checks.py`). Refused, and sent back with the reason: a missing look-up, no policy clause, a clause that this run did not find, an action that is not allowed, a broken form. Shown to the team leader as a warning: a cover result that differs from the rules, no clause that the rules used, a number that no look-up contains. Left out of the next steps: a request for a police report that the claim already has, and questions about an injury when nobody was injured. Added if the model forgets it: a request for the policy number or police report number that the rules found missing. The trace keeps the whole reply.
5. **Limits:** eight calls to the model, the first one included, and a deadline that the backend sets: ten minutes* (three until amendment 1), a setting (`AGENT_TIME_LIMIT_SECONDS`). A look-up that fails returns its error to the model.
6. **The agent writes nothing.** It reports every step to the backend and ends with a result: COMPLETED with a proposal, or FAILED, TIMED_OUT or STEP_LIMIT with a reason. Saving is the backend's work, and every decision is a team leader's (ADR-008). The proposed route and amount come from the rules, not from the model.
7. **A run works in the background** (`backend/app/services/agent_runs.py`): one thread in the backend, one run after the other, because the local model answers one request at a time. Every step is saved as it happens. A restart ends an interrupted run as FAILED and frees its claim.

## Alternatives

| Alternative | Why not |
|---|---|
| `langchain-ollama` for the model calls | The project's own client already works with tools. LangGraph alone brings 26 more packages |
| Ollama's forced JSON form for the proposal | Ollama refuses it together with tools (HTTP 400) |
| A fifth tool to hand in the proposal | In the trial the model wrote the JSON as text instead of calling it |
| A free choice of action | In some trial runs the model ignored the claims manual |
| A fixed order of look-ups without an agent | The assignment asks for a model that chooses its tools |
| A job queue such as Celery with Redis | One more service in 8 GB of memory, for one run at a time |
| Running inside the request | The browser would wait for minutes, and nobody would see the steps |
| Several agents | More calls to a slow local model, and nothing to gain for one claim |

## Consequences

- **The prompt and the order of the tools are one tuned unit.** With another order of the same four tools, the model asked for everything at once with an invented policy number. After a change, repeat the trial on claims above CLM-005000.
- An order hidden in a description can at worst lead to a bad proposal. No tool pays, approves or writes.
- The checks prove where a proposal comes from. They cannot prove that the explanation is good: that is what the evaluation on ten claims measures (AC-03, M6.5).
- LangGraph contains the client of LangSmith, a cloud service for traces. It sends nothing unless an environment variable such as `LANGSMITH_TRACING` or `LANGCHAIN_TRACING_V2` is set, and this project never sets one.
- The agent uses a context of 8,192 tokens, `/chat` 4,096. Ollama loads the model again when it changes between them, which costs a few seconds. While a run works, `/chat` waits for the model and may reach its own limit of 90 seconds.
- The backend must run as one process (system overview). If the database is away at the very end of a run, its claim stays UNDER_TRIAGE until the backend starts again.

## Amendment 1: ten minutes instead of three (28 December 2026)

On a real machine with 8 GB of memory, two processors and no graphics chip ([run 52275333541](https://github.com/sadique786/ubi-ec27-17-claimpilot/actions/runs/52275333541), with the limit at ten minutes), all ten runs ended with a proposal, in 197 to 326 seconds. With three minutes, none of them would have finished. A longer limit costs nothing on a faster machine: on the Mac a run takes about 17 seconds. A run that hangs now keeps the next one waiting for up to ten minutes.
