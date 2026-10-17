"""Kyykkä tables.

Defined on Bracket's metadata so that `metadata.create_all` (used for empty databases and tests)
creates them too. Schema changes also need an Alembic migration.
"""

from sqlalchemy import CheckConstraint, Column, ForeignKey, Index, Integer, String, Table, func
from sqlalchemy.sql.sqltypes import BigInteger

from bracket.schema import DateTimeTZ, metadata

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
    Column("created", DateTimeTZ, nullable=False, server_default=func.now()),
    CheckConstraint(
        "status IN ('draft', 'running', 'finished')", name="ck_kyykka_tournament_config_status"
    ),
)
