# ADR-008: The preliminary route is separate from the approved disposition

- **Status:** Accepted
- **Date:** 2026-12-25
- **Decider:** Sadique Ul Hussain (blueprint revision 2.1, D1; Milestone 2 design)

## Context

AC-02 needs exactly one route for every claim. FR-M07 needs a team leader's approval before a claim is routed. One column cannot hold both facts: an approval would overwrite what the rules said.

## Decision

- **Preliminary route:** FAST_TRACK, STANDARD or COMPLEX, computed by `core/triage.py` for every claim and stored in `triage_scores`, whose primary key is the claim ID.
- **Disposition:** the approved decision, stored in the workflow columns of `claims`. Only the backend writes it, after a team leader decides.
- The score is a sum of documented points with two thresholds (under 30, 30 to 59, 60 or more) and no overrides. The parts of the sum are kept, so the screen can show why a claim got its route.
- Referral to special investigations is a disposition, never a route. Fraud indicators only add points.

## Alternatives rejected

- **One route column, overwritten on approval:** loses the rule result and the evidence for AC-02.
- **Fixed rules per route instead of points:** several facts together need many special cases.
- **A trained model:** no real outcomes exist to learn from; labels from our own generator would only teach it our own rules.

## Consequences

- The point values are a design judgement, not a measurement. Changing one changes `RULES_VERSION`.
- Screens must label the two values clearly.
