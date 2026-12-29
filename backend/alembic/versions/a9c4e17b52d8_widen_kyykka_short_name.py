"""widen the kyykka team short name to 15 characters

Revision ID: a9c4e17b52d8
Revises: f7a3d9c2e481
Create Date: 2026-12-30 00:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str | None = "a9c4e17b52d8"
down_revision: str | None = "f7a3d9c2e481"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.alter_column(
        "kyykka_team_profile",
        "short_name",
        existing_type=sa.String(length=12),
        type_=sa.String(length=15),
        existing_nullable=True,
    )


def downgrade() -> None:
    # Longer short names are cut, as the old column cannot hold them.
    op.alter_column(
        "kyykka_team_profile",
        "short_name",
        existing_type=sa.String(length=15),
        type_=sa.String(length=12),
        existing_nullable=True,
        postgresql_using="left(short_name, 12)",
    )
