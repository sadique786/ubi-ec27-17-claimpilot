# API contracts

Base path `/api/v1` (except `/health`). Interactive docs at `/docs` (Swagger) are generated from the code. Implemented endpoints are listed here; the full planned set is in the [blueprint's API table](../architecture/system_overview.md) and arrives with M3 and M6.

**Default deny:** every route except `/health` and `/api/v1/auth/token` requires `Authorization: Bearer <jwt>`. The auth dependency is attached at router level, and `tests/api/test_security_and_errors.py` checks every operation in the OpenAPI document returns 401 without a token.

## Implemented (M1.4)

| Method and path | Auth | Purpose |
|---|---|---|
| GET `/health` | public | Liveness and database reachability: `{"status": "ok", "database": "ok"}`, 503 when the database is unreachable |
| POST `/api/v1/auth/token` | public | OAuth2 password flow (form fields `username`, `password`) → `{"access_token", "token_type": "bearer", "expires_in": 1800}` |
| GET `/api/v1/auth/me` | any role | `{"id", "username", "role"}`, role is `handler` or `team_leader` |
| GET `/api/v1/claims` | any role | Paginated queue, newest report first |

### GET /api/v1/claims

Query: `status` (NEW, UNDER_TRIAGE, AWAITING_APPROVAL, DISPOSITIONED, INFO_REQUESTED), `loss_type` (collision, theft, fire, windscreen, vandalism, flood, third_party_injury), `page` (1 to 100000, default 1), `size` (1 to 100, default 25). Filters `route`, `cover_type` and `q` arrive in M3.

The query is `claims_triage_view JOIN claims`: facts come from Gold, `status` and `disposition` from the live workflow columns, so a decision shows at once. Claims with an unknown policy have `policy_no` and `cover_type` null. A claim appears once it has a Gold row, so an empty database shows an empty queue until the pipeline has run.

```json
{
  "items": [
    {"claim_id": "CLM-S-0029", "policy_no": "POL-S-0010", "cover_type": "COMP",
     "loss_date": "2026-06-03", "reported_at": "2026-06-04T09:30:00Z", "loss_type": "theft",
     "estimated_amount": "4137.50", "status": "NEW", "disposition": null}
  ],
  "total": 4, "page": 1, "size": 2
}
```
Money is sent as a decimal **string** (e.g. `"4137.50"`) so no precision is lost in JSON numbers.

## Tokens

JWT HS256 signed with `JWT_SECRET` (≥ 32 characters; the backend refuses to start otherwise). Claims: `sub` (user id), `role`, `iat`, `exp` (30 minutes). Only HS256 is accepted, so unsigned (`alg: none`) tokens fail. A token stops working as soon as its user is deactivated, because the user is re-read on every request.

## Errors

Every error, including 404, 405, 422 and 500, has the same shape and an `X-Request-ID` response header with the same id:

```json
{"error": {"code": "UNAUTHENTICATED", "message": "Incorrect username or password", "details": [], "request_id": "e587e28d…"}}
```

| Status | code |
|---|---|
| 401 | UNAUTHENTICATED (missing, invalid, expired token; failed login, the same message for unknown user and wrong password) |
| 403 | FORBIDDEN (role checks arrive in M3/M6) |
| 404 / 405 | NOT_FOUND / METHOD_NOT_ALLOWED |
| 422 | VALIDATION_ERROR, `details`: `[{"field": "query.size", "problem": "..."}]`; submitted values are never echoed |
| 500 | INTERNAL_ERROR with the fixed message "Internal server error"; the real exception is only logged, with the request id |

A client may send its own `X-Request-ID` (letters, digits, `.`, `_`, `-`, up to 64 characters); anything else is replaced by a generated id.
