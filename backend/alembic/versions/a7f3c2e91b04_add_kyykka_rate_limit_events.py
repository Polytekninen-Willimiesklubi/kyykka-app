"""add kyykka_rate_limit_events

Revision ID: a7f3c2e91b04
Revises: c1ab44651e79
Create Date: 2026-10-17 15:00:00.000000

"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str | None = "a7f3c2e91b04"
down_revision: str | None = "c1ab44651e79"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "kyykka_rate_limit_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("bucket", sa.String(), nullable=False),
        sa.Column("client_key", sa.String(), nullable=False),
        sa.Column(
            "created",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_kyykka_rate_limit_events_lookup",
        "kyykka_rate_limit_events",
        ["bucket", "client_key", "created"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_kyykka_rate_limit_events_lookup", table_name="kyykka_rate_limit_events")
    op.drop_table("kyykka_rate_limit_events")
