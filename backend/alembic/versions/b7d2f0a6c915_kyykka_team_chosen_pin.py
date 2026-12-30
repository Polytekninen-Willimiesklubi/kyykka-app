"""Teams choose their own PIN: PINs need not be unique, and the change is suggested once

Revision ID: b7d2f0a6c915
Revises: a9c4e17b52d8
Create Date: 2026-12-30 23:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str | None = "b7d2f0a6c915"
down_revision: str | None = "a9c4e17b52d8"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.drop_constraint(
        "uq_kyykka_team_access_tournament_pin", "kyykka_team_access", type_="unique"
    )
    op.add_column(
        "kyykka_team_access",
        sa.Column("suggest_pin_change", sa.Boolean(), server_default="true", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("kyykka_team_access", "suggest_pin_change")
    op.create_unique_constraint(
        "uq_kyykka_team_access_tournament_pin", "kyykka_team_access", ["tournament_id", "pin"]
    )
