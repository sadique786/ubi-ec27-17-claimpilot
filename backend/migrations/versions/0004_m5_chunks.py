"""M5.2: the clauses of the policy wording and the claims manual, with their embeddings.

One row is one clause. There is no vector index: comparing a question with every clause
is exact and fast for a table this small (ADR-004, amendment 1). The vector length
belongs to the embedding model chosen in ADR-005, so another length needs a migration.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-26
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

TABLE = """
CREATE TABLE chunks (
    id             bigint GENERATED ALWAYS AS IDENTITY,
    doc_id         text        NOT NULL,
    clause_id      text        NOT NULL,
    chunk_no       integer     NOT NULL DEFAULT 1,  -- always 1: a clause is never split
    doc_title      text        NOT NULL,
    section        text        NOT NULL,
    title          text        NOT NULL,
    content        text        NOT NULL,
    cover_types    text[]      NOT NULL,
    content_sha256 text        NOT NULL,  -- of everything above: tells if it changed
    embed_model    text        NOT NULL,  -- a question must be embedded by the same model
    embedding      vector(768) NOT NULL,
    embedded_at    timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_chunks PRIMARY KEY (id),
    CONSTRAINT uq_chunks_clause UNIQUE (doc_id, clause_id, chunk_no),
    CONSTRAINT ck_chunks_chunk_no CHECK (chunk_no >= 1),
    CONSTRAINT ck_chunks_cover_types CHECK (
        cardinality(cover_types) > 0 AND cover_types <@ ARRAY['TPO', 'TPFT', 'COMP']
    )
);
"""

GRANTS = """
GRANT SELECT ON chunks TO claimpilot_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON chunks TO claimpilot_pipeline;
"""


def upgrade() -> None:
    op.execute(TABLE)
    op.execute(GRANTS)


def downgrade() -> None:
    op.execute("DROP TABLE chunks;")
