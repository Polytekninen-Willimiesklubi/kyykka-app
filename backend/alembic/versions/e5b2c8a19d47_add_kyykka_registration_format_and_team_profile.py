"""add kyykka registration format and team profile

Revision ID: e5b2c8a19d47
Revises: d3f1b7a95e20
Create Date: 2026-11-01 12:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str | None = "e5b2c8a19d47"
down_revision: str | None = "d3f1b7a95e20"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "kyykka_tournament_config",
        sa.Column("registration_format", sa.String(), server_default="single_team", nullable=False),
    )
    op.create_check_constraint(
        "ck_kyykka_tournament_config_registration_format",
        "kyykka_tournament_config",
        "registration_format IN ('single_team', 'multi_team')",
    )
    op.create_table(
        "kyykka_team_profile",
        sa.Column("team_id", sa.BigInteger(), nullable=False),
        sa.Column("tournament_id", sa.BigInteger(), nullable=False),
        sa.Column("short_name", sa.String(length=12), nullable=True),
        sa.Column("captain_name", sa.String(length=100), nullable=True),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column(
            "updated",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["team_id"], ["teams.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tournament_id"], ["tournaments.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("team_id"),
    )
    op.create_index(
        op.f("ix_kyykka_team_profile_tournament_id"),
        "kyykka_team_profile",
        ["tournament_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_kyykka_team_profile_tournament_id"), table_name="kyykka_team_profile")
    op.drop_table("kyykka_team_profile")
    op.drop_constraint(
        "ck_kyykka_tournament_config_registration_format",
        "kyykka_tournament_config",
        type_="check",
    )
    op.drop_column("kyykka_tournament_config", "registration_format")
