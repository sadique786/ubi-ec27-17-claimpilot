"""M3.3: the number in the ID of an online claim (CLM-API-000001).

The generator uses CLM-000001 to CLM-010000, so the two kinds never clash. USAGE lets the
app take the next number but not reset the sequence.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-26
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE SEQUENCE online_claim_number;"
        "GRANT USAGE ON SEQUENCE online_claim_number TO claimpilot_app;"
    )


def downgrade() -> None:
    op.execute("DROP SEQUENCE online_claim_number;")
