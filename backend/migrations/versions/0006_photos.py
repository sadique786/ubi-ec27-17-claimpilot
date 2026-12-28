"""FR-G01: details of claim photos. The photo itself is never sent to the server.

The app may add and read rows, but never change or delete one. Design:
docs/architecture/database_design.md and ADR-009.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-28
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

TABLES = """
CREATE TABLE claim_photos (
    id         bigint GENERATED ALWAYS AS IDENTITY,
    claim_id   text        NOT NULL,
    file_name  text        NOT NULL,
    media_type text        NOT NULL,
    size_bytes integer     NOT NULL,
    sha256     text        NOT NULL,  -- calculated by the browser
    caption    text,
    added_by   bigint      NOT NULL,
    added_at   timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_claim_photos PRIMARY KEY (id),
    CONSTRAINT fk_claim_photos_claim_id FOREIGN KEY (claim_id) REFERENCES claims (claim_id),
    CONSTRAINT fk_claim_photos_added_by FOREIGN KEY (added_by) REFERENCES users (id),
    CONSTRAINT uq_claim_photos_once_per_claim UNIQUE (claim_id, sha256),
    CONSTRAINT ck_claim_photos_media_type CHECK (
        media_type IN ('image/jpeg', 'image/png', 'image/webp')
    ),
    CONSTRAINT ck_claim_photos_size CHECK (size_bytes BETWEEN 1 AND 10485760),
    CONSTRAINT ck_claim_photos_sha256 CHECK (sha256 ~ '^[0-9a-f]{64}$')
);

-- claimpilot_pipeline gets nothing here.
GRANT SELECT, INSERT ON claim_photos TO claimpilot_app;
"""


def upgrade() -> None:
    op.execute(TABLES)


def downgrade() -> None:
    op.execute("DROP TABLE claim_photos;")
