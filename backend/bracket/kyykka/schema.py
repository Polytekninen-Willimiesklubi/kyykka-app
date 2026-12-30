"""Kyykkä tables.

Defined on Bracket's metadata so that `metadata.create_all` (used for empty databases and tests)
creates them too. Schema changes also need an Alembic migration.
"""

from sqlalchemy import (
    DDL,
    Boolean,
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    event,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.sql.sqltypes import BigInteger

from bracket.schema import DateTimeTZ, metadata

SHORT_NAME_MAX_LENGTH = 15
CAPTAIN_NAME_MAX_LENGTH = 100
PHONE_MAX_LENGTH = 30

kyykka_rate_limit_events = Table(
    "kyykka_rate_limit_events",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column("bucket", String, nullable=False),
    Column("client_key", String, nullable=False),
    Column("created", DateTimeTZ, nullable=False, server_default=func.now()),
    Index("ix_kyykka_rate_limit_events_lookup", "bucket", "client_key", "created"),
)

kyykka_tournament_config = Table(
    "kyykka_tournament_config",
    metadata,
    Column(
        "tournament_id",
        BigInteger,
        ForeignKey("tournaments.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("status", String, nullable=False, server_default="draft"),
    Column("team_count", Integer, nullable=False),
    Column("group_count", Integer, nullable=False),
    Column("playoff_qualifiers", Integer, nullable=False),
    Column("playoff_seeding_mode", String, nullable=False),
    Column("field_count", Integer, nullable=False),
    Column("match_duration_min", Integer, nullable=False),
    Column("first_match_start", DateTimeTZ, nullable=False),
    Column("group_to_playoff_break_min", Integer, nullable=False),
    Column("playoff_round_break_min", Integer, nullable=False),
    Column("timezone", String, nullable=False, server_default="Europe/Helsinki"),
    Column("registration_format", String, nullable=False, server_default="single_team"),
    Column("created", DateTimeTZ, nullable=False, server_default=func.now()),
    CheckConstraint(
        "status IN ('draft', 'running', 'finished')", name="ck_kyykka_tournament_config_status"
    ),
    CheckConstraint(
        "registration_format IN ('single_team', 'multi_team')",
        name="ck_kyykka_tournament_config_registration_format",
    ),
)

# Team details only the admin sees (spec section 9). Bracket publishes its team list, so the
# captain and phone number must not be stored on Bracket's teams table.
kyykka_team_profile = Table(
    "kyykka_team_profile",
    metadata,
    Column("team_id", BigInteger, ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "tournament_id",
        BigInteger,
        ForeignKey("tournaments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("short_name", String(SHORT_NAME_MAX_LENGTH), nullable=True),
    Column("captain_name", String(CAPTAIN_NAME_MAX_LENGTH), nullable=True),
    Column("phone", String(PHONE_MAX_LENGTH), nullable=True),
    Column("updated", DateTimeTZ, nullable=False, server_default=func.now()),
)

kyykka_team_access = Table(
    "kyykka_team_access",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column(
        "tournament_id",
        BigInteger,
        ForeignKey("tournaments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column(
        "team_id",
        BigInteger,
        ForeignKey("teams.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    ),
    # Plain text on purpose: admins can always look up a team's PIN (spec section 1.2).
    Column("pin", String(6), nullable=False),
    # Incremented when the PIN is regenerated; team sessions carry it, so old ones stop working.
    Column("pin_version", Integer, nullable=False, server_default="1"),
    Column("created", DateTimeTZ, nullable=False, server_default=func.now()),
    Column("rotated", DateTimeTZ, nullable=True),
    # True until the team has changed its PIN or chosen to keep it.
    Column("suggest_pin_change", Boolean, nullable=False, server_default="true"),
)

kyykka_match = Table(
    "kyykka_match",
    metadata,
    Column("match_id", BigInteger, ForeignKey("matches.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "tournament_id",
        BigInteger,
        ForeignKey("tournaments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("result_state", String, nullable=False, server_default="scheduled"),
    Column("home_r1", Integer, nullable=True),
    Column("home_r2", Integer, nullable=True),
    Column("away_r1", Integer, nullable=True),
    Column("away_r2", Integer, nullable=True),
    Column("tiebreak_home", Integer, nullable=True),
    Column("tiebreak_away", Integer, nullable=True),
    # Optimistic locking: the away team confirms the version it saw (spec section 5).
    Column("version", Integer, nullable=False, server_default="0"),
    Column("dispute_comment", Text, nullable=True),
    Column("updated", DateTimeTZ, nullable=False, server_default=func.now()),
    CheckConstraint(
        "result_state IN ('scheduled', 'awaiting_confirmation', 'disputed', 'final')",
        name="ck_kyykka_match_result_state",
    ),
)

kyykka_match_extra_round = Table(
    "kyykka_match_extra_round",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column(
        "match_id",
        BigInteger,
        ForeignKey("kyykka_match.match_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("round_no", Integer, nullable=False),
    Column("home_points", Integer, nullable=False),
    Column("away_points", Integer, nullable=False),
    UniqueConstraint("match_id", "round_no", name="uq_kyykka_match_extra_round_match_round"),
)

kyykka_result_submission = Table(
    "kyykka_result_submission",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column("match_id", BigInteger, ForeignKey("matches.id", ondelete="CASCADE"), nullable=False),
    Column("actor_type", String, nullable=False),
    Column("team_id", BigInteger, nullable=True),
    Column("kind", String, nullable=False),
    # Sent by the phone and reused on retries, so a repeated submission is not stored twice.
    Column("idempotency_key", String, nullable=True),
    Column("payload", JSONB, nullable=False),
    Column("created", DateTimeTZ, nullable=False, server_default=func.now()),
    UniqueConstraint("match_id", "idempotency_key", name="uq_kyykka_result_submission_idempotency"),
)

# Append-only (spec section 4). No foreign keys, so the history outlives deleted tournaments.
kyykka_audit_log = Table(
    "kyykka_audit_log",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column("tournament_id", BigInteger, nullable=False, index=True),
    Column("match_id", BigInteger, nullable=True, index=True),
    Column("actor_type", String, nullable=False),
    Column("actor_id", BigInteger, nullable=True),
    Column("action", String, nullable=False),
    Column("before", JSONB, nullable=True),
    Column("after", JSONB, nullable=True),
    Column("created", DateTimeTZ, nullable=False, server_default=func.now()),
)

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

event.listen(kyykka_audit_log, "after_create", DDL(AUDIT_LOG_APPEND_ONLY_SQL))

# The admin's order of teams in an unresolved group tie (spec section 6). Append-only: the newest
# decision for the same set of tied teams applies, and only while exactly that tie exists.
kyykka_standing_override = Table(
    "kyykka_standing_override",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column(
        "tournament_id",
        BigInteger,
        ForeignKey("tournaments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column(
        "stage_item_id",
        BigInteger,
        ForeignKey("stage_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("team_ids", JSONB, nullable=False),
    Column("created", DateTimeTZ, nullable=False, server_default=func.now()),
)
