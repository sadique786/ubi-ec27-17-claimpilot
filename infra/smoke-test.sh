#!/usr/bin/env bash
# Smoke test for the Docker Compose stack: builds and starts it, then checks it
# end to end through nginx, the way a browser would use it.
#
#   ./infra/make-env.sh        # once, if the env files do not exist yet
#   ./infra/smoke-test.sh
#
# Used by CI (docker job) and runnable on a laptop. It leaves the stack running;
# stop it with:  docker compose down -v
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
COMPOSE=(docker compose)
APP=http://127.0.0.1:8080

fail() {
    echo "SMOKE TEST FAILED: $*" >&2
    exit 1
}

step() { echo "--- $*"; }

# JSON fields are read with sed/grep so the script needs nothing beyond bash, curl and docker.
json_field() { grep -oE "\"$1\": ?(\"[^\"]*\"|[0-9]+)" | head -n 1 | sed -E 's/.*: ?"?([^"]*)"?/\1/'; }

# Read one value from an env file without printing it.
env_value() { grep -E "^$2=" "$1" | head -n 1 | cut -d= -f2-; }

# Exit code of a one-shot service once it has finished.
wait_for_exit() {
    local id
    id="$("${COMPOSE[@]}" ps -aq "$1")"
    [[ -n "$id" ]] || fail "$1 container not found"
    docker wait "$id"
}

step "Building images and starting the stack"
"${COMPOSE[@]}" up -d --build

step "migrate and pipeline must exit 0"
[[ "$(wait_for_exit migrate)" == "0" ]] || fail "migrate did not exit 0"
[[ "$(wait_for_exit pipeline)" == "0" ]] || fail "pipeline did not exit 0"

step "corpus must exit 0, or say that Ollama is the reason"
if [[ "$(wait_for_exit corpus)" == "0" ]]; then
    echo "clauses loaded for document search"
else
    # Not fatal on purpose: everything except document search works without Ollama.
    "${COMPOSE[@]}" logs --no-color corpus | grep -E 'no answer from Ollama|Ollama answered' \
        || fail "corpus failed for a reason other than Ollama"
fi

step "Waiting for the frontend and backend (through nginx)"
for _ in $(seq 1 60); do
    if curl -fsS "$APP/" >/dev/null 2>&1 \
        && [[ "$(curl -s -o /dev/null -w '%{http_code}' "$APP/api/v1/claims")" == "401" ]]; then
        break
    fi
    sleep 2
done
[[ "$(curl -s -o /dev/null -w '%{http_code}' "$APP/api/v1/claims")" == "401" ]] \
    || fail "GET /api/v1/claims without a token should be 401 through nginx"
curl -fsS "$APP/claims" | grep -q '<div id="root">' \
    || fail "a reload on /claims should return the React app (SPA fallback)"

step "Login as handler1 and list claims"
password="$(env_value .env.migrate SEED_HANDLER_PASSWORD)"
token="$(curl -fsS --data-urlencode username=handler1 --data-urlencode "password=$password" \
    "$APP/api/v1/auth/token" | json_field access_token)" || fail "login failed"
[[ -n "$token" ]] || fail "login returned no token"
total="$(curl -fsS -H "Authorization: Bearer $token" "$APP/api/v1/claims?size=100" \
    | json_field total)"
[[ "$total" == "10000" ]] || fail "expected 10000 claims in the queue, got $total"

step "Capture a claim and find it in the queue"
claim="$(curl -fsS -H "Authorization: Bearer $token" -H "Content-Type: application/json" \
    -d '{"policy_no": "POL-000007", "loss_date": "2026-11-20", "loss_type": "vandalism",
         "circumstance": "none_reported", "description": "Smoke test claim",
         "estimated_amount": "250.00", "injuries": false, "third_party": false,
         "confirm_duplicate": true}' \
    "$APP/api/v1/claims/fnol" | json_field claim_id)" || fail "the claim was not accepted"
[[ "$claim" == CLM-API-* ]] || fail "expected a CLM-API claim ID, got '$claim'"
found="$(curl -fsS -H "Authorization: Bearer $token" "$APP/api/v1/claims?q=$claim" \
    | json_field total)"
[[ "$found" == "1" ]] || fail "expected $claim once in the queue, got $found"

step "Customer status page: one claim without a login, one 404, then the limit on attempts"
detail="$(curl -fsS -H "Authorization: Bearer $token" "$APP/api/v1/claims/$claim")"
customer() {
    curl -s -w '%{http_code}' -H "Content-Type: application/json" \
        -d "{\"claim_id\": \"$claim\", \"policy_no\": \"POL-000007\", \"registration\": \"$1\"}" \
        "$APP/api/v1/customer/claim-status"
}
answer="$(customer "$(json_field registration <<<"$detail")")"
[[ "$answer" == *RECEIVED*200 ]] || fail "the customer status answered $answer"
answer="$(customer "WRONG")"
[[ "$answer" == *404 ]] || fail "a wrong registration should be 404, got $answer"
for _ in $(seq 1 15); do answer="$(customer "WRONG")"; done
[[ "$answer" == *429 ]] || fail "the limit on attempts should answer 429, got $answer"

step "A question about the documents: an answer, or 503 without Ollama"
code="$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $token" \
    -H "Content-Type: application/json" -d '{"question": "Is theft covered?"}' \
    "$APP/api/v1/chat")"
[[ "$code" == "200" || "$code" == "503" ]] || fail "POST /api/v1/chat answered $code"
echo "POST /api/v1/chat answered $code"

step "Wrong password gives the generic 401"
code="$(curl -s -o /dev/null -w '%{http_code}' --data-urlencode username=handler1 \
    --data-urlencode password=wrong-password-123 "$APP/api/v1/auth/token")"
[[ "$code" == "401" ]] || fail "wrong password should be 401, got $code"

step "Pipeline re-run is idempotent"
inserted="$("${COMPOSE[@]}" run --rm -T pipeline 2>/dev/null | tail -n 1 \
    | json_field claims_inserted)"
[[ "$inserted" == "0" ]] || fail "second pipeline run inserted $inserted claims"

step "Backend runs as claimpilot_app, never the owner"
"${COMPOSE[@]}" exec -T backend env | grep -q '^DATABASE_URL=postgresql+psycopg://claimpilot_app:' \
    || fail "backend DATABASE_URL is not the claimpilot_app role"

echo "SMOKE TEST PASSED"
