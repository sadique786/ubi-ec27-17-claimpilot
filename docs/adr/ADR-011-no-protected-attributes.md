# ADR-011: No protected attributes in scoring

- **Status:** Accepted
- **Date:** 2026-12-25
- **Decider:** Sadique Ul Hussain (blueprint revision 2.1, NFR-1; Milestone 2 design)

## Context

The assignment requires `driver_age` in the data. The student guidelines say to avoid protected attributes in scoring unless fairness is tested. Age still has one legitimate use: the policy wording sets a higher excess for young drivers.

## Decision

- `driver_age` is read by `core/excess.py` only.
- The functions for fraud indicators, triage and coverage have no parameter for it, so it cannot influence them by accident. A test fails if one is added to the indicators or the score.
- The generator produces no names, gender, nationality or address.

## Alternatives rejected

- **Use age in the score and test fairness:** needs outcome data that synthetic claims cannot provide.
- **Leave age out completely:** the field is mandatory, and the young-driver excess is one of the assignment's example questions.

## Consequences

- A young driver can have a higher excess, but never a different route or indicator because of age.
- Other fields could still act as a proxy for age, such as vehicle value. This is not measured and is listed as a limitation.
