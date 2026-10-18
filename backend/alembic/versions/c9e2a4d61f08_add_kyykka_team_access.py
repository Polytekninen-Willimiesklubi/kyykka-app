"""add kyykka_team_access

Revision ID: c9e2a4d61f08
Revises: b4d8e1f27c35
Create Date: 2026-10-18 12:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str | None = "c9e2a4d61f08"
down_revision: str | None = "b4d8e1f27c35"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "kyykka_team_access",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("tournament_id", sa.BigInteger(), nullable=False),
        sa.Column("team_id", sa.BigInteger(), nullable=False),
        sa.Column("pin", sa.String(length=6), nullable=False),
        sa.Column("pin_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "created",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("rotated", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["team_id"], ["teams.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tournament_id"], ["tournaments.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("team_id"),
        sa.UniqueConstraint("tournament_id", "pin", name="uq_kyykka_team_access_tournament_pin"),
    )
    op.create_index(
        op.f("ix_kyykka_team_access_tournament_id"),
        "kyykka_team_access",
        ["tournament_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_kyykka_team_access_tournament_id"), table_name="kyykka_team_access")
    op.drop_table("kyykka_team_access")
