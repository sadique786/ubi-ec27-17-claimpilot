"""M6.1: runs of the agent, their steps, and recommendations with the decision on them.

A recommendation is the agent's proposal. The app may add one and later fill in the
decision, but never change what was proposed: UPDATE is granted per column. Design:
docs/architecture/database_design.md, ADR-008 and ADR-009.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-26
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

# Exported so the privilege tests use the same lists.
ADDED_WORKFLOW_COLUMNS = ("decided_recommendation_id",)
RUN_RESULT_COLUMNS = ("status", "ended_at", "error")
DECISION_COLUMNS = (
    "status",
    "final_action",
    "final_route",
    "final_amount",
    "decided_by",
    "decided_at",
    "decision_reason",
)

TABLES = """
CREATE TABLE agent_runs (
    id         bigint GENERATED ALWAYS AS IDENTITY,
    claim_id   text        NOT NULL,
    started_by bigint      NOT NULL,
    model_name text        NOT NULL,
    status     text        NOT NULL DEFAULT 'RUNNING',
    started_at timestamptz NOT NULL DEFAULT now(),
    ended_at   timestamptz,
    error      text,  -- why the run ended without a proposal
    CONSTRAINT pk_agent_runs PRIMARY KEY (id),
    CONSTRAINT fk_agent_runs_claim_id FOREIGN KEY (claim_id) REFERENCES claims (claim_id),
    CONSTRAINT fk_agent_runs_started_by FOREIGN KEY (started_by) REFERENCES users (id),
    CONSTRAINT ck_agent_runs_status CHECK (status IN (
        'RUNNING', 'COMPLETED', 'FAILED', 'TIMED_OUT', 'STEP_LIMIT'
    )),
    CONSTRAINT ck_agent_runs_ended CHECK ((status = 'RUNNING') = (ended_at IS NULL)),
    CONSTRAINT ck_agent_runs_error CHECK (
        (error IS NULL) = (status IN ('RUNNING', 'COMPLETED'))
    )
);
CREATE INDEX ix_agent_runs_claim_id ON agent_runs (claim_id);
CREATE UNIQUE INDEX uq_agent_runs_one_active ON agent_runs (claim_id) WHERE status = 'RUNNING';

CREATE TABLE agent_steps (
    id          bigint GENERATED ALWAYS AS IDENTITY,
    run_id      bigint      NOT NULL,
    step_no     integer     NOT NULL,
    kind        text        NOT NULL,  -- DESCRIPTION: first reading; REPLY: the model's answer
    tool_name   text,
    input       jsonb,
    output      jsonb,
    error       text,  -- a tool that failed, or why a reply was refused
    duration_ms integer     NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_agent_steps PRIMARY KEY (id),
    CONSTRAINT fk_agent_steps_run_id FOREIGN KEY (run_id) REFERENCES agent_runs (id),
    CONSTRAINT uq_agent_steps_run_step UNIQUE (run_id, step_no),
    CONSTRAINT ck_agent_steps_step_no CHECK (step_no >= 1),
    CONSTRAINT ck_agent_steps_kind CHECK (kind IN ('DESCRIPTION', 'TOOL', 'REPLY')),
    CONSTRAINT ck_agent_steps_tool_name CHECK ((kind = 'TOOL') = (tool_name IS NOT NULL)),
    CONSTRAINT ck_agent_steps_duration CHECK (duration_ms >= 0)
);

CREATE TABLE recommendations (
    id                 bigint GENERATED ALWAYS AS IDENTITY,
    -- the proposal: never changes
    claim_id           text        NOT NULL,
    agent_run_id       bigint      NOT NULL,
    action             text        NOT NULL,
    proposed_route     text,          -- the rules' route when the run ended
    proposed_amount    numeric(12,2), -- calculated by core/settlement.py, not by the model
    coverage_result    text        NOT NULL,
    coverage_statement text        NOT NULL,
    reason             text        NOT NULL,
    citations          jsonb       NOT NULL,  -- [{"clause_id", "title", "text"}], as it was
    next_steps         jsonb       NOT NULL,  -- ["..."]
    warnings           jsonb       NOT NULL,  -- ["..."], shown first to the team leader
    created_at         timestamptz NOT NULL DEFAULT now(),
    -- the decision of a team leader
    status             text        NOT NULL DEFAULT 'PENDING',
    final_action       text,
    final_route        text,
    final_amount       numeric(12,2),
    decided_by         bigint,
    decided_at         timestamptz,
    decision_reason    text,
    CONSTRAINT pk_recommendations PRIMARY KEY (id),
    CONSTRAINT fk_recommendations_claim_id FOREIGN KEY (claim_id) REFERENCES claims (claim_id),
    CONSTRAINT fk_recommendations_run_id FOREIGN KEY (agent_run_id) REFERENCES agent_runs (id),
    CONSTRAINT fk_recommendations_decided_by FOREIGN KEY (decided_by) REFERENCES users (id),
    CONSTRAINT uq_recommendations_run UNIQUE (agent_run_id),
    -- CHANGE_ROUTE is missing on purpose: only a team leader can choose it.
    CONSTRAINT ck_recommendations_action CHECK (action IN (
        'CONFIRM_ROUTE', 'REFER_SIU', 'SETTLEMENT_OFFER', 'REQUEST_INFO'
    )),
    CONSTRAINT ck_recommendations_proposed_route CHECK (
        (proposed_route IS NOT NULL) = (action IN ('CONFIRM_ROUTE', 'SETTLEMENT_OFFER'))
        AND (proposed_route IS NULL OR proposed_route IN ('FAST_TRACK', 'STANDARD', 'COMPLEX'))
    ),
    CONSTRAINT ck_recommendations_proposed_amount CHECK (
        (proposed_amount IS NOT NULL) = (action = 'SETTLEMENT_OFFER')
        AND (proposed_amount IS NULL OR proposed_amount > 0)
    ),
    CONSTRAINT ck_recommendations_coverage CHECK (
        coverage_result IN ('COVERED', 'NOT_COVERED', 'REFER')
    ),
    CONSTRAINT ck_recommendations_cites_a_clause CHECK (jsonb_array_length(citations) > 0),
    CONSTRAINT ck_recommendations_status CHECK (status IN (
        'PENDING', 'APPROVED', 'OVERRIDDEN', 'REJECTED'
    )),
    CONSTRAINT ck_recommendations_decided CHECK (
        (status = 'PENDING') = (decided_by IS NULL)
        AND (status = 'PENDING') = (decided_at IS NULL)
        AND (status <> 'PENDING' OR decision_reason IS NULL)
        AND (status NOT IN ('OVERRIDDEN', 'REJECTED') OR decision_reason IS NOT NULL)
    ),
    CONSTRAINT ck_recommendations_final_action CHECK (
        (final_action IS NOT NULL) = (status IN ('APPROVED', 'OVERRIDDEN'))
        AND (status <> 'APPROVED' OR final_action = action)
        AND (final_action IS NULL OR final_action IN (
            'CONFIRM_ROUTE', 'CHANGE_ROUTE', 'REFER_SIU', 'SETTLEMENT_OFFER', 'REQUEST_INFO'
        ))
    ),
    CONSTRAINT ck_recommendations_final_route CHECK (
        (final_route IS NOT NULL) = (
            final_action IS NOT NULL AND final_action NOT IN ('REFER_SIU', 'REQUEST_INFO')
        )
        AND (final_route IS NULL OR final_route IN ('FAST_TRACK', 'STANDARD', 'COMPLEX'))
    ),
    CONSTRAINT ck_recommendations_final_amount CHECK (
        (final_amount IS NOT NULL) = (
            final_action IS NOT NULL AND final_action = 'SETTLEMENT_OFFER'
        )
        AND (final_amount IS NULL OR final_amount > 0)
    )
);
CREATE INDEX ix_recommendations_claim_id ON recommendations (claim_id);
CREATE INDEX ix_recommendations_status ON recommendations (status, created_at);
CREATE UNIQUE INDEX uq_recommendations_one_pending
    ON recommendations (claim_id) WHERE status = 'PENDING';

-- The recommendation behind the current state of the claim.
ALTER TABLE claims
    ADD COLUMN decided_recommendation_id bigint,
    ADD CONSTRAINT fk_claims_decided_recommendation_id
        FOREIGN KEY (decided_recommendation_id) REFERENCES recommendations (id),
    ADD CONSTRAINT ck_claims_disposition_has_a_decision CHECK (
        status <> 'DISPOSITIONED'
        OR (disposition IS NOT NULL AND decided_recommendation_id IS NOT NULL)
    ),
    ADD CONSTRAINT ck_claims_offer_only_when_dispositioned CHECK (
        settlement_offer_amount IS NULL OR status = 'DISPOSITIONED'
    );
CREATE INDEX ix_claims_disposition ON claims (disposition);  -- a filter of the claims queue
"""


def _grants() -> str:
    return f"""
-- claimpilot_pipeline gets nothing here. The app cannot delete, nor change a step or a proposal.
GRANT SELECT, INSERT ON agent_runs, agent_steps, recommendations TO claimpilot_app;
GRANT UPDATE ({", ".join(RUN_RESULT_COLUMNS)}) ON agent_runs TO claimpilot_app;
GRANT UPDATE ({", ".join(DECISION_COLUMNS)}) ON recommendations TO claimpilot_app;
GRANT UPDATE ({", ".join(ADDED_WORKFLOW_COLUMNS)}) ON claims TO claimpilot_app;
"""


def upgrade() -> None:
    op.execute(TABLES)
    op.execute(_grants())


def downgrade() -> None:
    op.execute(
        "DROP INDEX ix_claims_disposition;"
        "ALTER TABLE claims"
        " DROP CONSTRAINT ck_claims_disposition_has_a_decision,"
        " DROP CONSTRAINT ck_claims_offer_only_when_dispositioned,"
        " DROP COLUMN decided_recommendation_id;"
        "DROP TABLE recommendations, agent_steps, agent_runs;"
    )
