"""M2.5: circumstance on claims, triage_scores, the Gold tables and dq_results.

Design: docs/architecture/database_design.md. Grants: ADR-009. Gold holds no workflow
status; the queue joins claims_triage_view to the workflow columns on claims.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-25
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

# Joins the intake columns of 0001: written at intake, never updated. Exported so the
# privilege tests use the same list.
ADDED_INTAKE_COLUMNS = ("circumstance",)

ADD_CIRCUMSTANCE = """
-- Older claims were taken in before the question was asked, so none was reported.
ALTER TABLE claims
    ADD COLUMN circumstance text NOT NULL DEFAULT 'none_reported',
    ADD CONSTRAINT ck_claims_circumstance CHECK (circumstance IN (
        'none_reported', 'unlicensed_driver', 'alcohol_or_drugs', 'hire_or_reward',
        'racing', 'wear_or_breakdown', 'keys_left_in_vehicle'
    ));
"""

TABLES = """
CREATE TABLE triage_scores (
    claim_id            text        NOT NULL,  -- primary key: exactly one route (AC-02)
    preliminary_route   text        NOT NULL,
    score               integer     NOT NULL,
    score_points        jsonb       NOT NULL,  -- {"estimate": 15, ...}, adds up to score
    indicators          jsonb       NOT NULL,  -- [{"code": ..., "detail": ...}]
    coverage_result     text        NOT NULL,
    coverage_clause_ids text[]      NOT NULL,
    coverage_reason     text        NOT NULL,
    excess_applicable   numeric(12,2),         -- NULL unless the claim is covered
    rules_version       text        NOT NULL,
    run_id              uuid,                  -- NULL when computed by the API
    computed_at         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_triage_scores PRIMARY KEY (claim_id),
    CONSTRAINT fk_triage_scores_claim_id FOREIGN KEY (claim_id) REFERENCES claims (claim_id),
    CONSTRAINT ck_triage_scores_route CHECK (
        preliminary_route IN ('FAST_TRACK', 'STANDARD', 'COMPLEX')
    ),
    CONSTRAINT ck_triage_scores_score CHECK (score >= 0),
    CONSTRAINT ck_triage_scores_coverage CHECK (
        coverage_result IN ('COVERED', 'NOT_COVERED', 'REFER')
    ),
    CONSTRAINT ck_triage_scores_cites_a_clause CHECK (cardinality(coverage_clause_ids) > 0),
    CONSTRAINT ck_triage_scores_excess CHECK (
        (coverage_result = 'COVERED') = (excess_applicable IS NOT NULL)
        AND (excess_applicable IS NULL OR excess_applicable >= 0)
    )
);
CREATE INDEX ix_triage_scores_route ON triage_scores (preliminary_route);

-- Gold read model, rebuilt from the tables above. No foreign key: it is a published copy.
CREATE TABLE claims_triage_view (
    claim_id             text        NOT NULL,
    policy_no            text,
    cover_type           text,
    policy_start         date,
    policy_end           date,
    vehicle_registration text,
    vehicle_make         text,
    vehicle_model        text,
    vehicle_value        numeric(12,2),
    loss_type            text        NOT NULL,
    loss_date            date        NOT NULL,
    reported_at          timestamptz NOT NULL,
    estimated_amount     numeric(12,2) NOT NULL,
    coverage_result      text        NOT NULL,
    preliminary_route    text        NOT NULL,
    score                integer     NOT NULL,
    indicator_codes      text[]      NOT NULL,
    sla_due_at           timestamptz NOT NULL,
    rules_version        text        NOT NULL,
    run_id               uuid,
    published_at         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_claims_triage_view PRIMARY KEY (claim_id)
);
CREATE INDEX ix_ctv_route ON claims_triage_view (preliminary_route);
CREATE INDEX ix_ctv_loss_type ON claims_triage_view (loss_type);
CREATE INDEX ix_ctv_cover_type ON claims_triage_view (cover_type);
CREATE INDEX ix_ctv_sla_due_at ON claims_triage_view (sla_due_at);
CREATE INDEX ix_ctv_reported_at ON claims_triage_view (reported_at DESC, claim_id);

CREATE TABLE queue_metrics (
    metric_date       date          NOT NULL,  -- UTC day of the report
    preliminary_route text          NOT NULL,
    loss_type         text          NOT NULL,
    claim_count       integer       NOT NULL,
    avg_estimate      numeric(12,2) NOT NULL,
    indicator_rate    numeric(5,4)  NOT NULL,  -- share of claims with an indicator
    run_id            uuid          NOT NULL,
    CONSTRAINT pk_queue_metrics PRIMARY KEY (metric_date, preliminary_route, loss_type),
    CONSTRAINT ck_queue_metrics_count CHECK (claim_count > 0),
    CONSTRAINT ck_queue_metrics_rate CHECK (indicator_rate BETWEEN 0 AND 1)
);

CREATE TABLE dq_results (
    id            bigint GENERATED ALWAYS AS IDENTITY,
    run_id        uuid    NOT NULL,
    check_name    text    NOT NULL,
    layer         text    NOT NULL,
    severity      text    NOT NULL,  -- WARN: recorded; BLOCK: the run is not published
    passed        boolean NOT NULL,
    checked_count integer NOT NULL,
    failed_count  integer NOT NULL,
    sample_ids    jsonb   NOT NULL,  -- the first failing record IDs
    CONSTRAINT pk_dq_results PRIMARY KEY (id),
    CONSTRAINT fk_dq_results_run_id FOREIGN KEY (run_id) REFERENCES pipeline_runs (run_id),
    CONSTRAINT uq_dq_results_run_check UNIQUE (run_id, check_name),
    CONSTRAINT ck_dq_results_layer CHECK (layer IN ('silver', 'gold')),
    CONSTRAINT ck_dq_results_severity CHECK (severity IN ('WARN', 'BLOCK')),
    CONSTRAINT ck_dq_results_counts CHECK (failed_count >= 0 AND checked_count >= 0),
    CONSTRAINT ck_dq_results_passed CHECK (passed = (failed_count = 0))
);
"""


def _grants() -> str:
    added = ", ".join(ADDED_INTAKE_COLUMNS)
    return f"""
-- claimpilot_app already has table-level SELECT and INSERT on claims, and no UPDATE on
-- the new column. It writes Gold only for a single online claim.
GRANT SELECT, INSERT, UPDATE ON triage_scores, claims_triage_view TO claimpilot_app;
GRANT SELECT ON queue_metrics, dq_results TO claimpilot_app;

GRANT SELECT ({added}), INSERT ({added}) ON claims TO claimpilot_pipeline;
GRANT SELECT, INSERT, UPDATE ON triage_scores TO claimpilot_pipeline;
GRANT SELECT, INSERT, UPDATE, DELETE ON claims_triage_view, queue_metrics TO claimpilot_pipeline;
GRANT SELECT, INSERT ON dq_results TO claimpilot_pipeline;
"""


def upgrade() -> None:
    op.execute(ADD_CIRCUMSTANCE)
    op.execute(TABLES)
    op.execute(_grants())


def downgrade() -> None:
    op.execute(
        "DROP TABLE dq_results, queue_metrics, claims_triage_view, triage_scores;"
        "ALTER TABLE claims DROP COLUMN circumstance;"
    )
