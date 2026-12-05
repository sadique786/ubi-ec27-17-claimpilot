"""M1 baseline: the tables the M1 thin slice uses, their grants and the audit triggers.

Tables: users, policies, vehicles, claims, pipeline_runs, audit_log.
Later modules add their own tables in their own migrations (decided 5 Dec 2026).
Design: docs/architecture/database_design.md. Roles and grants: ADR-009.

Revision ID: 0001
Revises:
Create Date: 2026-12-05
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# Columns written at intake (FNOL facts). The pipeline may insert only these, and the
# app may never update them. Exported so the privilege tests use the same list.
CLAIMS_INTAKE_COLUMNS = (
    "claim_id",
    "policy_no",
    "loss_date",
    "reported_at",
    "loss_type",
    "description",
    "estimated_amount",
    "injuries",
    "third_party",
    "police_report_no",
    "source",
    "run_id",
)

# Live workflow columns. Only the backend (claimpilot_app) may update them.
# decided_recommendation_id joins this list in M6, together with its FK to recommendations.
CLAIMS_WORKFLOW_COLUMNS = (
    "status",
    "disposition",
    "settlement_offer_amount",
    "updated_by",
    "updated_at",
    "version",
)

TABLES = """
CREATE TABLE users (
    id            bigint GENERATED ALWAYS AS IDENTITY,
    username      text        NOT NULL,
    password_hash text        NOT NULL,
    role          text        NOT NULL,
    is_active     boolean     NOT NULL DEFAULT true,
    created_at    timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_users PRIMARY KEY (id),
    CONSTRAINT uq_users_username UNIQUE (username),
    CONSTRAINT ck_users_role CHECK (role IN ('handler', 'team_leader'))
);

CREATE TABLE policies (
    policy_no           text          NOT NULL,
    start_date          date          NOT NULL,
    end_date            date          NOT NULL,
    cover_type          text          NOT NULL,
    compulsory_excess   numeric(12,2) NOT NULL,
    voluntary_excess    numeric(12,2) NOT NULL DEFAULT 0,
    young_driver_excess numeric(12,2) NOT NULL DEFAULT 0,
    driver_age          integer       NOT NULL,
    CONSTRAINT pk_policies PRIMARY KEY (policy_no),
    CONSTRAINT ck_policies_period CHECK (end_date > start_date),
    CONSTRAINT ck_policies_cover_type CHECK (cover_type IN ('TPO', 'TPFT', 'COMP')),
    CONSTRAINT ck_policies_excess_non_negative CHECK (
        compulsory_excess >= 0 AND voluntary_excess >= 0 AND young_driver_excess >= 0
    )
);
CREATE INDEX ix_policies_cover_type ON policies (cover_type);

CREATE TABLE vehicles (
    id           bigint GENERATED ALWAYS AS IDENTITY,
    policy_no    text          NOT NULL,
    registration text          NOT NULL,
    make         text          NOT NULL,
    model        text          NOT NULL,
    year         integer       NOT NULL,
    value        numeric(12,2) NOT NULL,
    CONSTRAINT pk_vehicles PRIMARY KEY (id),
    CONSTRAINT fk_vehicles_policy_no FOREIGN KEY (policy_no) REFERENCES policies (policy_no),
    CONSTRAINT uq_vehicles_registration UNIQUE (registration),
    CONSTRAINT ck_vehicles_value_positive CHECK (value > 0)
);
CREATE INDEX ix_vehicles_policy_no ON vehicles (policy_no);

CREATE TABLE claims (
    -- intake: the FNOL as received, immutable after insert
    claim_id                text          NOT NULL,
    policy_no               text,          -- nullable: orphan claims are kept and flagged by DQ
    loss_date               date          NOT NULL,
    reported_at             timestamptz   NOT NULL,
    loss_type               text          NOT NULL,
    description             text          NOT NULL,
    estimated_amount        numeric(12,2) NOT NULL,
    injuries                boolean       NOT NULL DEFAULT false,
    third_party             boolean       NOT NULL DEFAULT false,
    police_report_no        text,
    source                  text          NOT NULL,
    run_id                  uuid,          -- pipeline run that ingested it; NULL for API intake
    created_at              timestamptz   NOT NULL DEFAULT now(),
    -- workflow: live state, written only by the backend
    status                  text          NOT NULL DEFAULT 'NEW',
    disposition             text,
    settlement_offer_amount numeric(12,2),
    updated_by              bigint,
    updated_at              timestamptz,
    version                 integer       NOT NULL DEFAULT 1,
    CONSTRAINT pk_claims PRIMARY KEY (claim_id),
    CONSTRAINT fk_claims_policy_no FOREIGN KEY (policy_no) REFERENCES policies (policy_no),
    CONSTRAINT fk_claims_updated_by FOREIGN KEY (updated_by) REFERENCES users (id),
    CONSTRAINT ck_claims_estimated_amount CHECK (estimated_amount >= 0),
    CONSTRAINT ck_claims_loss_type CHECK (loss_type IN (
        'collision', 'theft', 'fire', 'windscreen', 'vandalism', 'flood', 'third_party_injury'
    )),
    CONSTRAINT ck_claims_source CHECK (source IN ('batch', 'api')),
    CONSTRAINT ck_claims_status CHECK (status IN (
        'NEW', 'UNDER_TRIAGE', 'AWAITING_APPROVAL', 'DISPOSITIONED', 'INFO_REQUESTED'
    )),
    CONSTRAINT ck_claims_disposition CHECK (
        disposition IS NULL
        OR disposition IN ('FAST_TRACK', 'STANDARD', 'COMPLEX', 'SIU_REFERRAL')
    ),
    CONSTRAINT ck_claims_disposition_only_when_dispositioned CHECK (
        disposition IS NULL OR status = 'DISPOSITIONED'
    ),
    CONSTRAINT ck_claims_settlement_offer_non_negative CHECK (settlement_offer_amount >= 0),
    CONSTRAINT ck_claims_version_positive CHECK (version >= 1)
);
CREATE INDEX ix_claims_policy_no ON claims (policy_no);
CREATE INDEX ix_claims_loss_date ON claims (loss_date);
CREATE INDEX ix_claims_loss_type ON claims (loss_type);
CREATE INDEX ix_claims_status ON claims (status);

CREATE TABLE pipeline_runs (
    run_id      uuid        NOT NULL,
    params      jsonb       NOT NULL,
    params_hash text        NOT NULL,
    started_at  timestamptz NOT NULL,
    ended_at    timestamptz,
    rows_bronze integer,
    rows_silver integer,
    rows_gold   integer,
    checksums   jsonb,
    status      text        NOT NULL,
    CONSTRAINT pk_pipeline_runs PRIMARY KEY (run_id),
    CONSTRAINT ck_pipeline_runs_status CHECK (status IN ('RUNNING', 'PUBLISHED', 'FAILED'))
);
CREATE INDEX ix_pipeline_runs_params_hash ON pipeline_runs (params_hash);

CREATE TABLE audit_log (
    id          bigint GENERATED ALWAYS AS IDENTITY,
    occurred_at timestamptz NOT NULL DEFAULT now(),
    actor_id    bigint,
    actor_type  text        NOT NULL,
    action      text        NOT NULL,
    entity_type text        NOT NULL,
    entity_id   text        NOT NULL,
    before      jsonb,
    after       jsonb,
    request_id  text,
    CONSTRAINT pk_audit_log PRIMARY KEY (id),
    CONSTRAINT fk_audit_log_actor_id FOREIGN KEY (actor_id) REFERENCES users (id),
    CONSTRAINT ck_audit_log_actor_type CHECK (actor_type IN ('user', 'system')),
    CONSTRAINT ck_audit_log_actor_required CHECK (actor_type = 'system' OR actor_id IS NOT NULL)
);
CREATE INDEX ix_audit_log_entity ON audit_log (entity_type, entity_id);
CREATE INDEX ix_audit_log_occurred_at ON audit_log (occurred_at);
"""

# audit_log is append-only. Grants already stop the app; these triggers also stop the
# owner during normal operation. SECURITY INVOKER: the function only raises an error, so
# it needs no extra rights. A fixed search_path stops it being hijacked by a lookalike
# object placed earlier on the path.
AUDIT_TRIGGERS = """
CREATE FUNCTION audit_log_reject_change() RETURNS trigger
    LANGUAGE plpgsql
    SECURITY INVOKER
    SET search_path = pg_catalog, public
AS $$
BEGIN
    RAISE EXCEPTION 'audit_log is append-only: % is not allowed', TG_OP
        USING ERRCODE = 'insufficient_privilege';
END;
$$;
REVOKE EXECUTE ON FUNCTION audit_log_reject_change() FROM PUBLIC;

CREATE TRIGGER audit_log_no_update_delete
    BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION audit_log_reject_change();

CREATE TRIGGER audit_log_no_truncate
    BEFORE TRUNCATE ON audit_log
    FOR EACH STATEMENT EXECUTE FUNCTION audit_log_reject_change();
"""


def _grants() -> str:
    intake = ", ".join(CLAIMS_INTAKE_COLUMNS)
    workflow = ", ".join(CLAIMS_WORKFLOW_COLUMNS)
    return f"""
-- claimpilot_app (FastAPI runtime): owns nothing; no DELETE or TRUNCATE anywhere.
GRANT SELECT ON users, policies, vehicles, pipeline_runs TO claimpilot_app;
GRANT SELECT, INSERT ON claims TO claimpilot_app;
GRANT UPDATE ({workflow}) ON claims TO claimpilot_app;
GRANT SELECT, INSERT ON audit_log TO claimpilot_app;

-- claimpilot_pipeline (batch CLI): reference data and run log; claims intake only;
-- no access at all to users or audit_log.
GRANT SELECT, INSERT, UPDATE ON policies, vehicles, pipeline_runs TO claimpilot_pipeline;
GRANT SELECT ({intake}) ON claims TO claimpilot_pipeline;
GRANT INSERT ({intake}) ON claims TO claimpilot_pipeline;
"""


def upgrade() -> None:
    op.execute(TABLES)
    op.execute(AUDIT_TRIGGERS)
    op.execute(_grants())


def downgrade() -> None:
    # Dropping a table also drops its grants, indexes and triggers.
    op.execute(
        "DROP TABLE audit_log, pipeline_runs, claims, vehicles, policies, users;"
        "DROP FUNCTION audit_log_reject_change();"
    )
