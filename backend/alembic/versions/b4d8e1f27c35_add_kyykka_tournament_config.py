"""add kyykka_tournament_config

Revision ID: b4d8e1f27c35
Revises: a7f3c2e91b04
Create Date: 2026-10-17 17:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str | None = "b4d8e1f27c35"
down_revision: str | None = "a7f3c2e91b04"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "kyykka_tournament_config",
        sa.Column("tournament_id", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(), server_default="draft", nullable=False),
        sa.Column("team_count", sa.Integer(), nullable=False),
        sa.Column("group_count", sa.Integer(), nullable=False),
        sa.Column("playoff_qualifiers", sa.Integer(), nullable=False),
        sa.Column("playoff_seeding_mode", sa.String(), nullable=False),
        sa.Column("field_count", sa.Integer(), nullable=False),
        sa.Column("match_duration_min", sa.Integer(), nullable=False),
        sa.Column("first_match_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("group_to_playoff_break_min", sa.Integer(), nullable=False),
        sa.Column("playoff_round_break_min", sa.Integer(), nullable=False),
        sa.Column("timezone", sa.String(), server_default="Europe/Helsinki", nullable=False),
        sa.Column(
            "created",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'running', 'finished')",
            name="ck_kyykka_tournament_config_status",
        ),
        sa.ForeignKeyConstraint(["tournament_id"], ["tournaments.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("tournament_id"),
    )


def downgrade() -> None:
    op.drop_table("kyykka_tournament_config")
