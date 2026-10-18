"""add kyykka results: match results, extra rounds, submissions and audit log

Revision ID: d3f1b7a95e20
Revises: c9e2a4d61f08
Create Date: 2026-10-18 18:00:00.000000

"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# Copied here on purpose: a migration must not change when the application code changes.
AUDIT_LOG_APPEND_ONLY_SQL = """
CREATE OR REPLACE FUNCTION kyykka_audit_log_append_only() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'kyykka_audit_log is append-only';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER kyykka_audit_log_append_only
BEFORE UPDATE OR DELETE ON kyykka_audit_log
FOR EACH ROW EXECUTE FUNCTION kyykka_audit_log_append_only();
"""

# revision identifiers, used by Alembic.
revision: str | None = "d3f1b7a95e20"
down_revision: str | None = "c9e2a4d61f08"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "kyykka_match",
        sa.Column("match_id", sa.BigInteger(), nullable=False),
        sa.Column("tournament_id", sa.BigInteger(), nullable=False),
        sa.Column("result_state", sa.String(), server_default="scheduled", nullable=False),
        sa.Column("home_r1", sa.Integer(), nullable=True),
        sa.Column("home_r2", sa.Integer(), nullable=True),
        sa.Column("away_r1", sa.Integer(), nullable=True),
        sa.Column("away_r2", sa.Integer(), nullable=True),
        sa.Column("tiebreak_home", sa.Integer(), nullable=True),
        sa.Column("tiebreak_away", sa.Integer(), nullable=True),
        sa.Column("version", sa.Integer(), server_default="0", nullable=False),
        sa.Column("dispute_comment", sa.Text(), nullable=True),
        sa.Column(
            "updated", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint(
            "result_state IN ('scheduled', 'awaiting_confirmation', 'disputed', 'final')",
            name="ck_kyykka_match_result_state",
        ),
        sa.ForeignKeyConstraint(["match_id"], ["matches.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tournament_id"], ["tournaments.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("match_id"),
    )
    op.create_index(
        op.f("ix_kyykka_match_tournament_id"), "kyykka_match", ["tournament_id"], unique=False
    )

    op.create_table(
        "kyykka_match_extra_round",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("match_id", sa.BigInteger(), nullable=False),
        sa.Column("round_no", sa.Integer(), nullable=False),
        sa.Column("home_points", sa.Integer(), nullable=False),
        sa.Column("away_points", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["match_id"], ["kyykka_match.match_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("match_id", "round_no", name="uq_kyykka_match_extra_round_match_round"),
    )
    op.create_index(
        op.f("ix_kyykka_match_extra_round_match_id"),
        "kyykka_match_extra_round",
        ["match_id"],
        unique=False,
    )

    op.create_table(
        "kyykka_result_submission",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("match_id", sa.BigInteger(), nullable=False),
        sa.Column("actor_type", sa.String(), nullable=False),
        sa.Column("team_id", sa.BigInteger(), nullable=True),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("idempotency_key", sa.String(), nullable=True),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(["match_id"], ["matches.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "match_id", "idempotency_key", name="uq_kyykka_result_submission_idempotency"
        ),
    )

    op.create_table(
        "kyykka_audit_log",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("tournament_id", sa.BigInteger(), nullable=False),
        sa.Column("match_id", sa.BigInteger(), nullable=True),
        sa.Column("actor_type", sa.String(), nullable=False),
        sa.Column("actor_id", sa.BigInteger(), nullable=True),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("before", postgresql.JSONB(), nullable=True),
        sa.Column("after", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_kyykka_audit_log_tournament_id"),
        "kyykka_audit_log",
        ["tournament_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_kyykka_audit_log_match_id"), "kyykka_audit_log", ["match_id"], unique=False
    )
    op.execute(AUDIT_LOG_APPEND_ONLY_SQL)


def downgrade() -> None:
    op.drop_index(op.f("ix_kyykka_audit_log_match_id"), table_name="kyykka_audit_log")
    op.drop_index(op.f("ix_kyykka_audit_log_tournament_id"), table_name="kyykka_audit_log")
    op.drop_table("kyykka_audit_log")
    op.execute("DROP FUNCTION IF EXISTS kyykka_audit_log_append_only()")
    op.drop_table("kyykka_result_submission")
    op.drop_index(
        op.f("ix_kyykka_match_extra_round_match_id"), table_name="kyykka_match_extra_round"
    )
    op.drop_table("kyykka_match_extra_round")
    op.drop_index(op.f("ix_kyykka_match_tournament_id"), table_name="kyykka_match")
    op.drop_table("kyykka_match")
