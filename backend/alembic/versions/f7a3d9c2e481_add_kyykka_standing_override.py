"""add kyykka_standing_override

Revision ID: f7a3d9c2e481
Revises: e5b2c8a19d47
Create Date: 2026-11-01 15:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str | None = "f7a3d9c2e481"
down_revision: str | None = "e5b2c8a19d47"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "kyykka_standing_override",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("tournament_id", sa.BigInteger(), nullable=False),
        sa.Column("stage_item_id", sa.BigInteger(), nullable=False),
        sa.Column("team_ids", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["stage_item_id"], ["stage_items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tournament_id"], ["tournaments.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_kyykka_standing_override_stage_item_id"),
        "kyykka_standing_override",
        ["stage_item_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_kyykka_standing_override_tournament_id"),
        "kyykka_standing_override",
        ["tournament_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_kyykka_standing_override_tournament_id"), table_name="kyykka_standing_override"
    )
    op.drop_index(
        op.f("ix_kyykka_standing_override_stage_item_id"), table_name="kyykka_standing_override"
    )
    op.drop_table("kyykka_standing_override")
