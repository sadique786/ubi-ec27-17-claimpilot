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

## Amendment 1 (2026-12-26, M6.1): what a decision does

Approved by Sadique Ul Hussain on 2026-12-26 with the Milestone 6 design. **Points 1, 3 and 4 change blueprint revision 2.1.**

1. **Five actions, four of them for the agent.** The agent can propose the first four rows. Only a team leader can change the route.

| Action | Status of the claim | Disposition |
|---|---|---|
| CONFIRM_ROUTE | DISPOSITIONED | The route in the proposal, which was the rules' route |
| SETTLEMENT_OFFER | DISPOSITIONED | The same, plus the amount |
| REFER_SIU | DISPOSITIONED | SIU_REFERRAL |
| REQUEST_INFO | INFO_REQUESTED | None |
| CHANGE_ROUTE | DISPOSITIONED | The team leader's route, never the rules' route |

2. **Approve, override or reject.** An override and a rejection need a reason. The proposal stays on record next to the decision. After a rejection the claim is NEW again, or INFO_REQUESTED if that was the last decision.
3. **An offer has a limit that nobody can pass**, a team leader included: the cost minus the excess (`core/settlement.py`, manual CM-6.2), and no offer unless the rules say COVERED (CM-6.3). The limit is checked again at the decision, because the rules may have run again since the proposal. With a third party, the vehicle's value is no limit, because the one estimate can include the third party's loss.
4. **A decided claim stays decided.** The status SUPERSEDED of the blueprint is not needed.
5. **One transaction.** The recommendation, the claim and the audit row are saved together. Both rows are locked first, so of two leaders at the same moment the second gets a 409.
6. **The database holds the main rule too:** a claim can only be DISPOSITIONED with a disposition and the recommendation behind it.

A team leader may decide a run that they started (blueprint O2, default).
