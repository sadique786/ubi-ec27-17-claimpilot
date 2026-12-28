# API contracts

Base path `/api/v1` (except `/health`). Interactive docs at `/docs` (Swagger) are generated from the code. All endpoints are listed here.

**Default deny:** every route except `/health`, `/api/v1/auth/token` and `/api/v1/customer/claim-status` requires `Authorization: Bearer <jwt>`. The auth dependency is attached at router level, and `tests/api/test_security_and_errors.py` checks every operation in the OpenAPI document returns 401 without a token.

**Access per role:** `tests/api/test_role_matrix.py` lists what every endpoint answers without a login, to a handler and to a team leader. It fails if an endpoint is missing from the list.

**Exact contract:** [openapi.json](openapi.json) is generated from the code, and a test fails if the two differ. This page explains it.

## Implemented (M1.4, M3.1 to M3.4, M5.3, M6.1)

| Method and path | Auth | Purpose |
|---|---|---|
| GET `/health` | public | Liveness and database reachability: `{"status": "ok", "database": "ok"}`, 503 when the database is unreachable |
| POST `/api/v1/auth/token` | public | OAuth2 password flow (form fields `username`, `password`) → `{"access_token", "token_type": "bearer", "expires_in": 1800}` |
| POST `/api/v1/customer/claim-status` | public | For customers: the status of one claim, if three facts match |
| GET `/api/v1/auth/me` | any role | `{"id", "username", "role"}`, role is `handler` or `team_leader` |
| GET `/api/v1/claims` | any role | Paginated queue with filters, search and sorting |
| POST `/api/v1/claims/fnol` | any role | Capture one claim and score it at once |
| GET `/api/v1/claims/{claim_id}` | any role | One claim with policy, vehicle, assessment and workflow |
| GET `/api/v1/claims/{claim_id}/audit` | any role | The claim's history, newest first, paginated |
| GET `/api/v1/policies/{policy_no}` | any role | A policy and its vehicle |
| GET `/api/v1/metrics/queues` | any role | Chart data of the last published pipeline run |
| GET `/api/v1/metrics/workload` | any role | Claims per queue and status, counted now |
| GET `/api/v1/metrics/sla` | any role | Time targets of the first decision per queue, now or at an earlier time |
| GET `/api/v1/data-quality/latest` | any role | The quality checks of the last finished run |
| GET `/api/v1/pipeline/runs` | team leader | Run history, newest first, paginated |
| POST `/api/v1/chat` | any role | One question about the policy wording or the claims manual, answered with its sources |
| GET, POST `/api/v1/claims/{claim_id}/photos` | any role | The details of a claim's photos; add one. The photo itself is never sent |
| GET `/api/v1/claims/{claim_id}/repairers` | any role | Up to three repairers for the damage to the insured car, advice only |
| POST `/api/v1/claims/{claim_id}/triage` | any role | Start the triage agent on one claim |
| GET `/api/v1/agent-runs/{run_id}` | any role | One run of the agent: every step, the proposal and the decision |
| GET `/api/v1/recommendations` | team leader | Proposals that wait for a decision, oldest first, paginated |
| POST `/api/v1/recommendations/{recommendation_id}/approve` | team leader | Approve a proposal, or override it with another action |
| POST `/api/v1/recommendations/{recommendation_id}/reject` | team leader | Reject a proposal |

### GET /api/v1/claims

All parameters are optional and combine with AND.

| Parameter | Values |
|---|---|
| `queue` | Where the claim sits now: the approved decision, or the preliminary route while there is none. FAST_TRACK, STANDARD, COMPLEX, SIU_REFERRAL |
| `route` | The preliminary route from the rules, whatever was decided later. FAST_TRACK, STANDARD, COMPLEX |
| `status` | NEW, UNDER_TRIAGE, AWAITING_APPROVAL, DISPOSITIONED, INFO_REQUESTED |
| `loss_type` | collision, theft, fire, windscreen, vandalism, flood, third_party_injury |
| `cover_type` | TPO, TPFT, COMP |
| `sla` | Time target of the first decision, at `as_of` or else now: OVERDUE, DUE_SOON (within 24 hours), DUE_LATER, DECIDED_IN_TIME, DECIDED_LATE |
| `as_of` | A time with a time zone, not in the future (else 422). Leaves out claims reported later. Only `sla` looks back to this time; `status` and all fields of the answer stay the present ones |
| `q` | Part of a claim ID, policy number or registration, up to 50 characters. Upper and lower case, and spaces in a registration, make no difference. `%` and `_` are ordinary characters |
| `sort` | `newest` (default), `due_soonest`, `highest_score` |
| `page`, `size` | 1 to 100000 (default 1), 1 to 100 (default 25) |

The query is `claims_triage_view JOIN claims`: facts come from Gold, `status` and `disposition` from the live workflow columns, so a decision shows at once. Claims with an unknown policy have `policy_no` and `cover_type` null. A claim appears once it has a Gold row, so an empty database shows an empty queue until the pipeline has run.

```json
{
  "items": [
    {"claim_id": "CLM-S-0029", "policy_no": "POL-S-0010", "cover_type": "COMP",
     "loss_date": "2026-06-03", "reported_at": "2026-06-04T09:30:00Z", "loss_type": "theft",
     "estimated_amount": "4137.50", "status": "NEW", "disposition": null,
     "preliminary_route": "STANDARD", "score": 45, "indicator_codes": ["LATE_REPORT"],
     "sla_due_at": "2026-06-09T09:30:00Z"}
  ],
  "total": 4, "page": 1, "size": 2
}
```
Money is sent as a decimal **string** (e.g. `"4137.50"`) so no precision is lost in JSON numbers. The values above show the format, not a real claim.

### GET /api/v1/claims/{claim_id}

Five blocks, so a rule result is never mixed with a human decision:

| Block | Content |
|---|---|
| `claim` | The facts as reported; they never change |
| `policy`, `vehicle` | Period, cover type, excess amounts; registration, make, model, year, value. Null for an unknown policy |
| `assessment` | Rule results: `coverage_result` with `coverage_clause_ids` and `coverage_reason`, `excess_applicable`, `preliminary_route`, `score` with `score_points` (they add up to the score), `indicators` (`code`, `detail`), `rules_version`, `computed_at`. Null only while the rules have not run on the claim |
| `workflow` | Live state: `status`, `disposition`, `settlement_offer_amount`, `sla_due_at`, `updated_by` (username), `updated_at`, `version` |

`GET /policies/{policy_no}` returns the same `policy` and `vehicle` blocks. Driver age is in no response: it is a protected attribute ([ADR-011](../adr/ADR-011-no-protected-attributes.md)) and the excess is already calculated.

### GET /api/v1/claims/{claim_id}/audit

`{items, total, page, size}`; each item has `id`, `occurred_at`, `actor_type` (user or system), `actor` (username or null), `action`, `before`, `after`, `request_id`. Empty until something changes the claim: an online claim starts with `CLAIM_CREATED`, a batch claim with nothing.

An unknown ID gives 404, an impossible one (other characters than letters, digits and `-`, or longer than 40) gives 422.

### /api/v1/claims/{claim_id}/photos

A placeholder for photo upload (FR-G01): only details are saved, never the photo. The request is JSON and has no field for the content.

```json
{"file_name": "front bumper.jpg", "media_type": "image/jpeg", "size_bytes": 2345678,
 "sha256": "<64 lower-case hexadecimal characters>", "caption": "Damage at the front"}
```

| Field | Rule |
|---|---|
| `file_name` | 1 to 255 characters, without `/`, `\`, control characters or characters that turn the text direction |
| `media_type` | `image/jpeg`, `image/png` or `image/webp` |
| `size_bytes` | 1 to 10485760 (10 MB) |
| `sha256` | The checksum of the file, calculated in the browser |
| `caption` | Optional, up to 200 characters |

GET answers 200 and POST 201, both with all photos of the claim, oldest first: `{items}`, each with the fields above and `id`, `added_by` (username) and `added_at`.

- **409:** the claim already has a photo with this checksum, or ten photos. Requests for one claim take turns, so two at the same moment cannot pass the limit.
- An entry can be added in every status of the claim, also after the decision. It cannot be changed or deleted, and it does not change the rules, the route or the agent. The claim's history gets an entry `PHOTO_DETAILS_ADDED`.
- **Known limit:** the server never sees the file, so it cannot check that type, size and checksum are true. A real upload would check the content on the server.

### GET /api/v1/claims/{claim_id}/repairers

A suggestion (FR-G03) from 24 invented repairers. The rules are in `core/repairers.py`.

```json
{"items": [{"id": 7, "name": "Sample Bodyshop 07",
            "reasons": ["Repairs bodywork", "Specialist for BMW", "Can start in 7 days"]}],
 "none_because": null}
```

- **Who is suggested:** repairers that do the kind of work (bodywork, glass, fire and flood) on this make. Specialists for the make come first, then the earliest start, then the lowest `id`. At most three.
- **No suggestion:** `items` is empty and `none_because` gives the reason. This is the answer for a claim that was referred to the special investigations unit, a theft, an injury, damage to the insured car that is not covered or not clear yet, and an estimate above the value of the car. The last one does not count with a third party, because the one estimate can include their loss.
- It is calculated on every call. Nothing is saved, booked or sent, and the agent does not use it.
- **Known limits:** claims have no address, so distance cannot count. The start times are fixed sample values.

### POST /api/v1/claims/fnol

```json
{"policy_no": "POL-000007", "loss_date": "2026-11-20", "loss_type": "collision",
 "circumstance": "none_reported", "description": "Hit a gate post while parking",
 "estimated_amount": "1234.50", "injuries": false, "third_party": false,
 "police_report_no": null, "confirm_duplicate": false}
```

| Field | Rule |
|---|---|
| `policy_no` | Must exist |
| `loss_date` | `YYYY-MM-DD`, not after today. Today is the UTC date |
| `loss_type` | One of the seven loss types above |
| `circumstance` | none_reported, unlicensed_driver, alcohol_or_drugs, hire_or_reward, racing, wear_or_breakdown, keys_left_in_vehicle |
| `description` | 1 to 2,000 characters |
| `estimated_amount` | Above 0, up to 500000, at most 2 decimal places |
| `injuries`, `third_party` | `true` or `false` |
| `police_report_no` | Optional, up to 50 characters |
| `confirm_duplicate` | Optional, default `false` |

All other fields must be sent, and an unknown field is refused. The server sets the claim ID, report time, status and source.

- **201:** the same body as `GET /claims/{claim_id}`, and its path in the `Location` header.
- **409:** the policy already has a claim with this loss date and loss type. `details` is `[{"field": "existing_claim_id", "problem": "CLM-API-000001"}]`. If it really is another incident, send the claim again with `confirm_duplicate: true`.
- **422:** `details` names each field, for example `body.policy_no`.

A loss outside the policy period is accepted and scored, because it can really happen. The claim, its rule results, its queue row and its first audit row are saved together or not at all ([ADR-010](../adr/ADR-010-online-fnol.md), amendment 1).

### Dashboard

Two endpoints count claims, and they answer different questions:

| Endpoint | Source | Changes when |
|---|---|---|
| `/metrics/queues` | `queue_metrics`, written by the pipeline | A pipeline run is published |
| `/metrics/workload` | Live count over the queue | A claim is captured or its status or disposition changes |
| `/metrics/sla` | Live count over the queue and the decisions | A claim is captured, a team leader decides, or time passes |

- **`/metrics/queues`:** `run_id`, `as_of` (end of that run), `total_claims`, and three lists. `by_route` and `by_loss_type` have `claim_count`, `avg_estimate` and `indicator_rate` (share of claims with a fraud indicator, 0 to 1). `by_month` has `claim_count` per month of report and route. The stored averages are rounded per day, so an average can differ from an exact one by up to 0.01. Before the first run, `run_id` is null and the lists are empty.
- **`/metrics/workload`:** `as_of`, `total_claims`, and `items` with `queue`, `status`, `claim_count`. `queue` means the same as the filter of `GET /claims`.
- **`/metrics/sla`:** optional `as_of` as in `GET /claims`. The answer has `as_of`, `total_claims` and one item per route of the rules with `target_days` and the number of claims in each state of the filter `sla`, for example `overdue`. The states exclude each other, so they add up to all claims.
  - The target runs from the report to the first proposal that a team leader approves or overrides (manual CM-7.1). A rejection does not stop the clock; an approved request for information does.
  - A claim counts under the route of the rules, also after a decision has moved it. So its target never changes, and there is no row for SIU, which has no target in the manual.
- **`/data-quality/latest`:** `run` (`run_id`, `status`, `started_at`, `ended_at`) and `checks` (`check_name`, `layer`, `severity`, `passed`, `checked_count`, `failed_count`, and the first 20 failing records in `sample_ids`). A failed run is shown too, because hiding it would hide the reason it failed. It has no checks if it failed before they ran.
- **`/pipeline/runs`:** `{items, total, page, size}`; each run also has its parameters, row counts per layer and file checksums. A handler gets 403.

### POST /api/v1/customer/claim-status

For the customer status page (FR-S02). The only claim data without a login; the reasons are in [ADR-014](../adr/ADR-014-public-claim-status.md).

```json
{"claim_id": "CLM-000001", "policy_no": "POL-003179", "registration": "GW38 DTX"}
```

```json
{"claim_id": "CLM-000001", "loss_type": "collision", "reported_on": "2024-11-21", "status": "RECEIVED", "updated_on": "2024-11-21"}
```

| `status` | Claim inside ClaimPilot |
|---|---|
| `RECEIVED` | `NEW`, and nobody has worked on it |
| `IN_ASSESSMENT` | `UNDER_TRIAGE`, `AWAITING_APPROVAL`, or `NEW` again after a failed run or a rejected proposal |
| `INFO_NEEDED` | `INFO_REQUESTED` |
| `ASSESSED` | `DISPOSITIONED`, the same for every decision |

- Capital letters, and spaces in the registration, do not matter. Dates are UTC days.
- **404:** the three facts do not belong together. The answer never says which one is wrong.
- **422:** an entry is empty, longer than 40 characters, or an unknown field was sent.
- **429:** too many attempts. This comes from nginx (port 8080) as a short HTML page, not in the error schema below. On port 8000 there is no limit.

### POST /api/v1/chat

Answers one question from the policy wording and the claims manual, and names the clauses ([ADR-012](../adr/ADR-012-rag-grounding.md)). It reads only; nothing is stored. Each question stands alone.

| Field | Rule |
|---|---|
| `question` | Required, 1 to 500 characters |
| `cover_type` | Optional: TPO, TPFT, COMP. Searches only clauses that apply to this cover type |
| `document` | Optional: `motor_policy_wording`, `claims_handling_manual` |

```json
{
  "answerable": true,
  "answer": "Third party only cover does not include damage to the windscreen.",
  "citations": [
    {"document": "Motor Policy Wording", "section": "Section D: Windscreen and windows",
     "clause_id": "PW-D.4", "title": "No windscreen cover without comprehensive cover",
     "text": "Third party only, and third party, fire and theft, do not include Section D. ..."}
  ],
  "searched": [{"clause_id": "PW-D.4", "similarity": 0.73}]
}
```
The values show the format, not a real answer.

- `citations` comes from the database, never from the model.
- `searched` lists up to eight clauses that the search returned, closest first, also when there is no answer.
- **The documents do not answer the question:** 200 with `answerable` false, `answer` "Not found in the available sources." and no citations.
- **A technical problem:** 503. The message says which one: clauses not loaded, Ollama not answering, no usable reply after a second try, or longer than 180 seconds.
- An answer takes seconds, or minutes without a graphics chip. nginx waits 200 seconds for this address, longer than the backend.
- The question is not written to the log. The clause IDs, the result and the time are.

### Recommendations

Proposals of the agent, and a team leader's decision on them ([ADR-008](../adr/ADR-008-route-and-disposition.md), amendment 1). A handler gets 403 on all three endpoints, even for an ID that does not exist.

`GET /recommendations` returns `{items, total, page, size}`. Each item has the claim (`claim_id`, `loss_type`, `estimated_amount`, `sla_due_at`), the proposal (`action`, `proposed_route`, `proposed_amount`, `coverage_result`, `warnings`), `created_at` and `started_by`.

**Approve** with `{}`, or with an optional `reason`. **Override** by sending another action. The reason is then required:

```json
{"override": {"action": "SETTLEMENT_OFFER", "amount": "500.00"}, "reason": "Old damage on the door"}
```

| `override.action` | Also needed |
|---|---|
| `CONFIRM_ROUTE`, `REFER_SIU`, `REQUEST_INFO` | Nothing |
| `CHANGE_ROUTE` | `route`: FAST_TRACK, STANDARD or COMPLEX, but not the route of the rules |
| `SETTLEMENT_OFFER` | `amount`: above 0, at most 2 decimal places, up to the limit of this claim |

**Reject** with `{"reason": "..."}`. A reason has 1 to 1,000 characters.

- **200:** the whole recommendation: the proposal with its `citations`, `next_steps` and `warnings`, and the decision (`status`, `final_action`, `final_route`, `final_amount`, `decided_by`, `decided_at`, `decision_reason`). The new state of the claim is in `GET /claims/{claim_id}`, and its history has a new entry `RECOMMENDATION_APPROVED`, `RECOMMENDATION_OVERRIDDEN` or `RECOMMENDATION_REJECTED`.
- **409:** the recommendation was already decided, or the proposed offer is no longer allowed because the rules ran again.
- **422:** the override is not allowed on this claim. `details` names the field and the reason, for example the highest possible offer.

### Runs of the agent

`POST /claims/{claim_id}/triage` has no body. It answers **202** with the new run and its address in `Location`. The agent then works in the background, one run after the other ([ADR-006](../adr/ADR-006-triage-agent.md)). A client reads `GET /agent-runs/{run_id}` every few seconds until `status` is no longer `RUNNING`.

```json
{
  "id": 7, "claim_id": "CLM-S-0004", "started_by": "handler1",
  "model_name": "qwen3:4b-instruct-2507-q4_K_M", "status": "RUNNING",
  "started_at": "2026-12-28T09:30:00Z", "ended_at": null, "error": null,
  "steps": [
    {"step_no": 1, "kind": "DESCRIPTION", "tool_name": null, "input": null,
     "output": {"found": "ordinary_accident"}, "error": null, "duration_ms": 2100,
     "created_at": "2026-12-28T09:30:02Z"}
  ],
  "recommendation": null
}
```

- **`status`:** `RUNNING`, `COMPLETED` (there is a `recommendation`), `FAILED`, `TIMED_OUT` or `STEP_LIMIT` (there is an `error`).
- **`steps`** are saved as they happen, so they can be read during the run. `DESCRIPTION` is the first look at the caller's words, `TOOL` one look-up, `REPLY` an answer of the model. A step with an `error` was refused, and the agent went on.
- **`recommendation`** has the same form as in the answer of an approval, with the decision once there is one.
- **409:** the agent is already working on this claim, a proposal waits for a decision, the claim is decided, or the rules have not run on it yet.
- The claim is `UNDER_TRIAGE` during the run and `AWAITING_APPROVAL` after a proposal. After a run without one it is open again: `NEW`, or `INFO_REQUESTED` if the last decision asked for information. `workflow.latest_run_id` in `GET /claims/{claim_id}` names the newest run.
- The history of the claim gets `AGENT_RUN_STARTED`, then `AGENT_RUN_COMPLETED` or `AGENT_RUN_FAILED`. The last two have no person: the system wrote them.
- One run may take ten minutes (`AGENT_TIME_LIMIT_SECONDS` in `.env`, 30 to 900). Waiting for other runs does not count. While a run works, `/chat` can wait for the model and may end with 503.

## Tokens

JWT HS256 signed with `JWT_SECRET` (≥ 32 characters; the backend refuses to start otherwise). Claims: `sub` (user id), `role`, `iat`, `exp` (30 minutes after sign-in, `JWT_EXPIRE_MINUTES`). Requests do not extend a token and there is no endpoint to renew one, so an active user signs in again after 30 minutes. Only HS256 is accepted, so unsigned (`alg: none`) tokens fail. A token stops working as soon as its user is deactivated, because the user is re-read on every request.

## Errors

Every error, including 404, 405, 422 and 500, has the same shape and an `X-Request-ID` response header with the same id:

```json
{"error": {"code": "UNAUTHENTICATED", "message": "Incorrect username or password", "details": [], "request_id": "e587e28d…"}}
```

| Status | code |
|---|---|
| 401 | UNAUTHENTICATED (missing, invalid, expired token; failed login, the same message for unknown user and wrong password) |
| 403 | FORBIDDEN: logged in, but the route needs another role (`require_role`; used on `/pipeline/runs` and `/recommendations`) |
| 404 / 405 | NOT_FOUND / METHOD_NOT_ALLOWED |
| 409 | CONFLICT: a repeated incident (`existing_claim_id` in `details`), a recommendation that was already decided, a claim that the agent cannot work on now, or a unique or foreign key rule in the database refused the write |
| 422 | VALIDATION_ERROR, `details`: `[{"field": "query.size", "problem": "..."}]`; submitted values are never echoed. Also used, without details, when the database refuses a value |
| 500 | INTERNAL_ERROR with the fixed message "Internal server error"; the real exception is only logged, with the request id |
| 503 | SERVICE_UNAVAILABLE: the database cannot be reached or has no free connection, or `/chat` got no answer from the model |

A client may send its own `X-Request-ID` (letters, digits, `.`, `_`, `-`, up to 64 characters); anything else is replaced by a generated id.

Swagger shows this error schema for every error an endpoint can return. A new route declares its errors with `error_responses(...)` from `backend/app/errors.py`; a test fails if one shows FastAPI's own 422 format.

## Saving

A request's database changes are committed **before** the response is sent, so a 2xx answer always means "saved". This needs `Depends(get_session, scope="function")` (already in `SessionDep`): FastAPI's default runs the commit after the response, and a failed commit would still look like a success.

## Logs

The backend writes one JSON object per line to standard output (`backend/app/logs.py`), including uvicorn's own messages. Each request adds one line:

```json
{"time": "2026-12-25T21:30:00.123+00:00", "level": "INFO", "logger": "backend.requests", "message": "request", "request_id": "trace-9", "method": "GET", "route": "/api/v1/claims", "status": 200, "duration_ms": 31.4, "user_id": 1}
```

- `route` is the template (`/api/v1/claims/{claim_id}`), or null when nothing matched. Raw paths, query strings, bodies, tokens and passwords are never logged; uvicorn's access log is off because it prints query strings.
- 5xx answers are logged at level ERROR, and the cause is on its own line with the same `request_id`.
- For a database error the log has the SQLSTATE, table, constraint and the SQL without its values. PostgreSQL's own message is left out because it can quote a whole claim.
