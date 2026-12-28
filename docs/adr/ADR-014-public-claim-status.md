# ADR-014: One public endpoint for the status of a claim

- **Status:** Accepted
- **Date:** 2026-12-28
- **Decider:** Sadique Ul Hussain (design of the customer status page, FR-S02)

## Context

A customer should be able to see where their claim stands. Until now, every claim endpoint needed a staff login. Most of them accept any signed-in user, so a customer with an account could read every claim.

## Decision

- `POST /api/v1/customer/claim-status` is public. It answers only if claim number, policy number and vehicle registration belong together. One query checks all three, and every wrong combination gets the same 404.
- The answer has five fields: claim number, type of loss, day of the report, status, day of the last update. A test fails if one is added.
- The customer sees four states instead of the internal ones. Every decision, a referral to special investigations included, is `ASSESSED`. Route, score, indicators, coverage, amounts, people, history and the agent are never shown.
- A claim that was worked on is never `RECEIVED` again, although a failed run or a rejected proposal makes it `NEW` inside.
- nginx allows 10 attempts a minute for each address, and 10 more at once. Then it answers 429.
- The three facts travel in the body of a POST request, because addresses end up in logs and in the browser history.

## Alternatives rejected

- **Accounts for customers:** needs a third role, a link between users and policies, and a role check on every staff endpoint first. One forgotten endpoint would open all claims.
- **Claim number alone:** the numbers count upwards, so anyone could read every status.
- **The limit inside the backend:** needs a counter in memory or a table. nginx already stands in front and has this function.

## Consequences

- The registration is the real barrier, because claim and policy numbers can be guessed. Our generator has about 103 million possible registrations; at 10 attempts a minute, trying all of them for one claim takes about 19 years.
- Someone who knows all three facts, such as a relative, can see the status. This is why the answer is so small.
- The limit works on port 8080 only. Port 8000 has none, but it is open only to the same computer. In Docker, all visitors can appear to nginx as one address and then share the limit.
- A claim with an unknown policy number cannot be found (100 of the 10,000 synthetic claims).
- For real customers, HTTPS and a second check, such as a code by e-mail, would be needed.
