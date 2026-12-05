#!/usr/bin/env bash
# Creates the four git-ignored env files from their *.example files, with fresh random
# passwords and a random JWT secret, so the role passwords always match across files.
#
#   ./infra/make-env.sh          (run from anywhere; writes to the repository root)
#
# - Refuses to run if any of the four files already exists (nothing is overwritten).
#   To start again, delete them AND the database volume:
#     docker compose -f infra/compose.yaml down -v
#   (the db container sets role passwords only on its first start with an empty volume).
# - Files are created readable by you only (mode 600).
# - Prints no secret. The demo login passwords are in .env.migrate (SEED_*_PASSWORD).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

TARGETS=(.env.db .env .env.pipeline .env.migrate)
for target in "${TARGETS[@]}"; do
    if [[ -e "$target" ]]; then
        echo "make-env.sh: $target already exists; nothing was changed." >&2
        echo "Delete the existing env files (and the db volume) to generate new ones." >&2
        exit 1
    fi
done

# Letters and digits only: safe inside a URL and in sed replacements, no quoting needed.
random() {
    LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c "$1" || true
}

SUPERUSER_PW="$(random 32)"
OWNER_PW="$(random 32)"
APP_PW="$(random 32)"
PIPELINE_PW="$(random 32)"
JWT_SECRET="$(random 64)"
HANDLER_PW="$(random 16)"
LEADER_PW="$(random 16)"

umask 077 # new files: owner read/write only

# render EXAMPLE TARGET SED_EXPRESSION...: copy the example with the replacements applied.
render() {
    local example="$1" target="$2"
    shift 2
    local args=()
    for expr in "$@"; do args+=(-e "$expr"); done
    sed "${args[@]}" "$example" >"$target"
    if grep -v "^#" "$target" | grep -q "change-me"; then
        rm -f "$target"
        echo "make-env.sh: a change-me placeholder was left in $target (example changed?)" >&2
        exit 1
    fi
}

render .env.db.example .env.db \
    "s|^POSTGRES_PASSWORD=change-me|POSTGRES_PASSWORD=$SUPERUSER_PW|" \
    "s|^CLAIMPILOT_OWNER_PASSWORD=change-me|CLAIMPILOT_OWNER_PASSWORD=$OWNER_PW|" \
    "s|^CLAIMPILOT_APP_PASSWORD=change-me|CLAIMPILOT_APP_PASSWORD=$APP_PW|" \
    "s|^CLAIMPILOT_PIPELINE_PASSWORD=change-me|CLAIMPILOT_PIPELINE_PASSWORD=$PIPELINE_PW|"

render .env.example .env \
    "s|claimpilot_app:change-me@|claimpilot_app:$APP_PW@|" \
    "s|^JWT_SECRET=change-me|JWT_SECRET=$JWT_SECRET|"

render .env.pipeline.example .env.pipeline \
    "s|claimpilot_pipeline:change-me@|claimpilot_pipeline:$PIPELINE_PW@|"

render .env.migrate.example .env.migrate \
    "s|claimpilot_owner:change-me@|claimpilot_owner:$OWNER_PW@|" \
    "s|^SEED_HANDLER_PASSWORD=change-me|SEED_HANDLER_PASSWORD=$HANDLER_PW|" \
    "s|^SEED_TEAM_LEADER_PASSWORD=change-me|SEED_TEAM_LEADER_PASSWORD=$LEADER_PW|"

echo "Created ${TARGETS[*]} (mode 600, git-ignored)."
echo "Demo logins: handler1 and teamlead1; their passwords are in .env.migrate."
echo "Next: docker compose -f infra/compose.yaml up --build"
