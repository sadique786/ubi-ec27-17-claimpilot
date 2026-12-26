# Running ClaimPilot with Docker Compose (M1.6)

## First run

```bash
./infra/make-env.sh
docker compose -f infra/compose.yaml up --build
```

`make-env.sh` is needed only once: it creates the four env files with random secrets.

Open http://localhost:8080 and sign in as `handler1` or `teamlead1`; their passwords are the `SEED_*_PASSWORD` values in `.env.migrate`. API docs: http://localhost:8000/docs.

Ollama is needed for document search only. It runs natively on the host ([Ollama setup](ollama_setup_macos.md)) and the containers reach it at `host.docker.internal:11434`. Start it before `up`, with both models pulled ([step 3](ollama_setup_macos.md#3-pull-the-models)). If you forget, everything else still works; see `corpus` below.

## What starts, in order

| Service | Kind | Env file (database role) | Notes |
|---|---|---|---|
| db | long-running | `.env.db` (superuser) | pgvector/pgvector 0.8.7 on PostgreSQL 16. `infra/postgres/init/01-roles.sh` runs on the first start with an empty volume. No host port |
| migrate | one-shot | `.env.migrate` (`claimpilot_owner`) | `alembic upgrade head`, then the idempotent seed users; exits 0 |
| pipeline | one-shot | `.env.pipeline` (`claimpilot_pipeline`) | Generates the full data set (5,000 policies, 10,000 claims), then runs Bronze, Silver and Gold; run date = today (UTC); exits 0 |
| corpus | one-shot | `.env.pipeline` (`claimpilot_pipeline`) | Loads the 78 clauses of the policy wording and the claims manual for document search. Exits 0, or 1 when Ollama or its model is missing; nothing waits for it |
| backend | long-running | `.env` (`claimpilot_app`) | FastAPI on 127.0.0.1:8000; refuses to start as owner or superuser |
| frontend | long-running | none | nginx on 127.0.0.1:8080 serving the React build; forwards `/api` to the backend |

`backend`, `pipeline` and `corpus` wait until `migrate` has **finished successfully**, not only until the database is up: the tables and grants they need exist only after the migration.

## Smoke test

`./infra/smoke-test.sh` builds and starts the stack, waits for migrate and pipeline to exit 0, accepts a failed corpus job only if its log names Ollama as the reason (CI has no Ollama), then checks through nginx: 401 without a token, the SPA fallback on `/claims`, login as `handler1`, 10,000 claims, one new claim captured and found in the queue, the generic 401 for a wrong password, a question about the documents (an answer, or 503 without Ollama), an idempotent pipeline re-run and the backend's role. CI runs it on every push. It leaves the stack running.

## Queue timing (AC-05)

With the stack running and 10,000 claims in the queue:

```bash
export QUEUE_TIMING_PASSWORD="$(grep '^SEED_HANDLER_PASSWORD=' .env.migrate | cut -d= -f2-)"
python3 infra/bench/queue_timing.py send
docker compose -f infra/compose.yaml logs --no-log-prefix backend \
    | python3 infra/bench/queue_timing.py report --claims 10000 --machine "MacBook Air M4, 16 GB"
```

`send` only reads claims. `report` prints a Markdown table made from the backend's own log, and refuses if a request is missing or failed. Results are in [docs/evidence/ac05/](../evidence/ac05/README.md).

## Ask a question without the screen

The chat screen comes in M5.4. Until then, with the stack and Ollama running:

```bash
PASSWORD="$(grep '^SEED_HANDLER_PASSWORD=' .env.migrate | cut -d= -f2-)"
TOKEN="$(curl -s --data-urlencode username=handler1 --data-urlencode "password=$PASSWORD" \
    http://localhost:8080/api/v1/auth/token | python3 -c 'import json, sys; print(json.load(sys.stdin)["access_token"])')"
curl -s -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
    -d '{"question": "What excess applies to young drivers?"}' \
    http://localhost:8080/api/v1/chat | python3 -m json.tool
```

The first answer takes longer, because Ollama loads the chat model. **Do this only after your 20 final questions are committed.**

## Everyday commands

| Command | What it does |
|---|---|
| `docker compose -f infra/compose.yaml ps` | Status and health |
| `docker compose -f infra/compose.yaml logs -f backend` | Follow one service |
| `docker compose -f infra/compose.yaml run --rm pipeline` | Run the pipeline again (idempotent) |
| `docker compose -f infra/compose.yaml run --rm --no-deps corpus` | With the stack running: load the clauses again, for example after starting Ollama. After a change in `corpus/`, first run `docker compose -f infra/compose.yaml build pipeline`, because the files are inside that image |
| `docker compose -f infra/compose.yaml down` | Stop, keep the data |
| `docker compose -f infra/compose.yaml down -v` | Stop and **delete** the database and pipeline volumes |

The generated input, Bronze copies and Silver Parquet live in the `pipeline-data` volume. To look at the output:
```bash
docker compose -f infra/compose.yaml run --rm --entrypoint sh pipeline -c "find /data -name '*.parquet'"
```

## Changing passwords

The db container applies role passwords only when its volume is empty. Either start again (`down -v`, delete the four env files, run `make-env.sh`), or keep the data: edit the passwords in `.env.db` and in the matching service file, then re-run the idempotent init script:
```bash
docker compose -f infra/compose.yaml exec db bash /docker-entrypoint-initdb.d/01-roles.sh
```

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| `env file ... not found` | Run `./infra/make-env.sh` first |
| migrate fails with `password authentication failed` | The env files were regenerated but the old `pgdata` volume kept the old passwords: `down -v` and start again |
| corpus exits 1 with `no answer from Ollama` | Ollama is not running: open it, then `docker compose -f infra/compose.yaml run --rm --no-deps corpus` |
| corpus exits 1 with `Ollama answered 404` | The embedding model is missing: `ollama pull nomic-embed-text`, then run corpus again |
| A question gets 503 | The message says why. "The clauses have not been loaded": run the corpus job again. "The language model does not answer": open Ollama and pull `qwen3:4b-instruct-2507-q4_K_M` |
| backend exits with `UnsafeDatabaseRole` | `.env` points at the owner or a superuser; it must use `claimpilot_app` |
| The queue shows more than 10,000 claims, or the pipeline log reports `claims_changed_and_ignored` | The volume still holds the older sample claims. The pipeline never changes stored claims, so start clean once: `down -v`, then `up --build` |
| Port 8000 or 8080 already in use | Stop the other program, or change the left-hand port in `infra/compose.yaml` |

## Verification status

See [implementation status](../progress/implementation_status.md): the compose file and container commands are checked in Claude's workspace, which has no Docker daemon. The first real `up --build` runs in CI (M1.7, docker job) and on Sadique's Mac.
