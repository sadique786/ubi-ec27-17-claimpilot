#!/usr/bin/env bash
# ClaimPilot database bootstrap (ADR-009).
#
# Runs as the PostgreSQL superuser. The official postgres image runs every script in
# /docker-entrypoint-initdb.d/ once, on the first start with an EMPTY data volume.
# It can also be re-run by hand (it is idempotent), e.g. to apply changed passwords:
#   docker compose exec db bash /docker-entrypoint-initdb.d/01-roles.sh
#
# What it does, and nothing more:
#   1. creates or updates the three login roles, with passwords from .env.db;
#   2. creates the pgvector extension (needs superuser, so it cannot live in Alembic);
#   3. sets database- and schema-level privileges.
# Tables, constraints, grants on tables and triggers are defined ONLY by Alembic (ER-B).
#
# Required environment (from .env.db): POSTGRES_USER, POSTGRES_DB,
# CLAIMPILOT_OWNER_PASSWORD, CLAIMPILOT_APP_PASSWORD, CLAIMPILOT_PIPELINE_PASSWORD.
# Connection settings may also come from the standard PGHOST/PGPORT/PGPASSWORD variables.
set -euo pipefail

: "${POSTGRES_USER:?POSTGRES_USER is required}"
: "${POSTGRES_DB:?POSTGRES_DB is required}"
for var in CLAIMPILOT_OWNER_PASSWORD CLAIMPILOT_APP_PASSWORD CLAIMPILOT_PIPELINE_PASSWORD; do
    if [[ -z "${!var:-}" ]]; then
        echo "01-roles.sh: $var is required" >&2
        exit 1
    fi
done

# Passwords are passed as psql variables and quoted by psql (:'name'), never pasted
# into the SQL text, so a password containing a quote cannot break the statement.
psql -v ON_ERROR_STOP=1 --no-psqlrc \
    --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    --set owner_pw="$CLAIMPILOT_OWNER_PASSWORD" \
    --set app_pw="$CLAIMPILOT_APP_PASSWORD" \
    --set pipeline_pw="$CLAIMPILOT_PIPELINE_PASSWORD" \
    --set db_name="$POSTGRES_DB" <<'SQL'
-- 1. Login roles: no superuser, no role or database creation, no replication, no RLS bypass.
SELECT 'CREATE ROLE claimpilot_owner LOGIN'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'claimpilot_owner') \gexec
SELECT 'CREATE ROLE claimpilot_app LOGIN'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'claimpilot_app') \gexec
SELECT 'CREATE ROLE claimpilot_pipeline LOGIN'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'claimpilot_pipeline') \gexec

ALTER ROLE claimpilot_owner    LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
    PASSWORD :'owner_pw';
ALTER ROLE claimpilot_app      LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
    PASSWORD :'app_pw';
ALTER ROLE claimpilot_pipeline LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
    PASSWORD :'pipeline_pw';

-- 2. pgvector, used by the chunks table (ADR-004).
CREATE EXTENSION IF NOT EXISTS vector;

-- 3a. Database level: only the three roles may connect; nobody else may create temp tables.
REVOKE ALL ON DATABASE :"db_name" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"db_name" TO claimpilot_owner, claimpilot_app, claimpilot_pipeline;

-- 3b. Schema level: only the owner may create objects in public; the others may only use it.
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO claimpilot_owner;
GRANT USAGE ON SCHEMA public TO claimpilot_app, claimpilot_pipeline;
SQL

echo "01-roles.sh: roles, pgvector and base privileges are in place for database $POSTGRES_DB"
