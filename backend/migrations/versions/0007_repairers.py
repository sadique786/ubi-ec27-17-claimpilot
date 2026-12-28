"""FR-G03: the repairers that the claim page can suggest. All 24 are invented.

The rows are part of the migration, so no extra start-up step is needed. The app may only
read them. Design: docs/architecture/database_design.md.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-28
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

TABLES = """
CREATE TABLE repairers (
    id            integer NOT NULL,
    name          text    NOT NULL,
    work          text    NOT NULL,
    makes         text[]  NOT NULL,  -- empty: all makes
    start_in_days integer NOT NULL,
    CONSTRAINT pk_repairers PRIMARY KEY (id),
    CONSTRAINT uq_repairers_name UNIQUE (name),
    CONSTRAINT ck_repairers_work CHECK (work IN ('BODYWORK', 'GLASS', 'FIRE_AND_FLOOD')),
    CONSTRAINT ck_repairers_start_in_days CHECK (start_in_days >= 0)
);

INSERT INTO repairers (id, name, work, makes, start_in_days) VALUES
    (1,  'Sample Bodyshop 01', 'BODYWORK',       '{}',                4),
    (2,  'Sample Bodyshop 02', 'BODYWORK',       '{}',                6),
    (3,  'Sample Bodyshop 03', 'BODYWORK',       '{}',                9),
    (4,  'Sample Bodyshop 04', 'BODYWORK',       '{}',                12),
    (5,  'Sample Bodyshop 05', 'BODYWORK',       '{Ford,Vauxhall}',   5),
    (6,  'Sample Bodyshop 06', 'BODYWORK',       '{Toyota,Nissan}',   3),
    (7,  'Sample Bodyshop 07', 'BODYWORK',       '{VW,BMW}',          7),
    (8,  'Sample Bodyshop 08', 'BODYWORK',       '{Kia,Tesla}',       10),
    (9,  'Sample Glass 01',    'GLASS',          '{}',                1),
    (10, 'Sample Glass 02',    'GLASS',          '{}',                2),
    (11, 'Sample Glass 03',    'GLASS',          '{}',                3),
    (12, 'Sample Glass 04',    'GLASS',          '{}',                5),
    (13, 'Sample Glass 05',    'GLASS',          '{Ford,Vauxhall}',   2),
    (14, 'Sample Glass 06',    'GLASS',          '{Toyota,Nissan}',   1),
    (15, 'Sample Glass 07',    'GLASS',          '{VW,BMW}',          4),
    (16, 'Sample Glass 08',    'GLASS',          '{Kia,Tesla}',       3),
    (17, 'Sample Restorer 01', 'FIRE_AND_FLOOD', '{}',                8),
    (18, 'Sample Restorer 02', 'FIRE_AND_FLOOD', '{}',                11),
    (19, 'Sample Restorer 03', 'FIRE_AND_FLOOD', '{}',                14),
    (20, 'Sample Restorer 04', 'FIRE_AND_FLOOD', '{}',                20),
    (21, 'Sample Restorer 05', 'FIRE_AND_FLOOD', '{Ford,Vauxhall}',   9),
    (22, 'Sample Restorer 06', 'FIRE_AND_FLOOD', '{Toyota,Nissan}',   12),
    (23, 'Sample Restorer 07', 'FIRE_AND_FLOOD', '{VW,BMW}',          7),
    (24, 'Sample Restorer 08', 'FIRE_AND_FLOOD', '{Kia,Tesla}',       15);

-- claimpilot_pipeline gets nothing here.
GRANT SELECT ON repairers TO claimpilot_app;
"""


def upgrade() -> None:
    op.execute(TABLES)


def downgrade() -> None:
    op.execute("DROP TABLE repairers;")
