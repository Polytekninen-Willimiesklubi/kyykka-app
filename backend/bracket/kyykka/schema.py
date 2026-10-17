"""Kyykkä tables.

Defined on Bracket's metadata so that `metadata.create_all` (used for empty databases and tests)
creates them too. Schema changes also need an Alembic migration.
"""

from sqlalchemy import Column, Index, String, Table, func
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
