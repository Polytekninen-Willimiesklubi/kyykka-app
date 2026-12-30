"""Team details only the admin sees: short name, captain and phone number (spec section 9).

They are kept out of Bracket's teams table, which Bracket publishes on its public pages.
"""

import re
from typing import Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, Field

from bracket.database import database
from bracket.kyykka.schema import (
    CAPTAIN_NAME_MAX_LENGTH,
    PHONE_MAX_LENGTH,
    SHORT_NAME_MAX_LENGTH,
)
from bracket.utils.id_types import TeamId, TournamentId

PHONE_PATTERN = re.compile(r"^\+?[0-9(][0-9 ()-]*$")


def _blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _check_phone(value: str | None) -> str | None:
    if value is not None and (
        not PHONE_PATTERN.match(value) or not any(char.isdigit() for char in value)
    ):
        raise ValueError("Phone number may only contain digits, spaces, +, -, ( and )")
    return value


# Trimmed text; blank becomes None before the length is checked.
ShortName = Annotated[
    Annotated[str, Field(max_length=SHORT_NAME_MAX_LENGTH)] | None,
    BeforeValidator(_blank_to_none),
]
CaptainName = Annotated[
    Annotated[str, Field(max_length=CAPTAIN_NAME_MAX_LENGTH)] | None,
    BeforeValidator(_blank_to_none),
]
Phone = Annotated[
    Annotated[str, Field(max_length=PHONE_MAX_LENGTH)] | None,
    BeforeValidator(_blank_to_none),
    AfterValidator(_check_phone),
]


class TeamProfile(BaseModel):
    """Every field is optional: the sign-up may lack them, and the admin can add them later."""

    short_name: ShortName = None
    captain_name: CaptainName = None
    phone: Phone = None


async def get_team_profile(team_id: TeamId) -> TeamProfile:
    row = await database.fetch_one(
        """
        SELECT short_name, captain_name, phone FROM kyykka_team_profile
        WHERE team_id = :team_id
        """,
        values={"team_id": team_id},
    )
    return TeamProfile() if row is None else TeamProfile.model_validate(dict(row._mapping))


async def save_team_profile(
    tournament_id: TournamentId, team_id: TeamId, profile: TeamProfile
) -> None:
    await database.execute(
        """
        INSERT INTO kyykka_team_profile (team_id, tournament_id, short_name, captain_name, phone)
        VALUES (:team_id, :tournament_id, :short_name, :captain_name, :phone)
        ON CONFLICT (team_id) DO UPDATE SET
            short_name = EXCLUDED.short_name,
            captain_name = EXCLUDED.captain_name,
            phone = EXCLUDED.phone,
            updated = now()
        """,
        values={"team_id": team_id, "tournament_id": tournament_id, **profile.model_dump()},
    )


async def get_short_names(tournament_id: TournamentId) -> dict[TeamId, str]:
    """Teams that have a short name; other teams are shown it instead of the full name."""
    rows = await database.fetch_all(
        """
        SELECT team_id, short_name FROM kyykka_team_profile
        WHERE tournament_id = :tournament_id AND short_name IS NOT NULL AND short_name <> ''
        ORDER BY team_id
        """,
        values={"tournament_id": tournament_id},
    )
    return {TeamId(row._mapping["team_id"]): row._mapping["short_name"] for row in rows}


def changed_fields(before: TeamProfile, after: TeamProfile) -> list[str]:
    """Names of the changed fields. The audit log records these, not the personal data."""
    return [
        field
        for field in ("short_name", "captain_name", "phone")
        if getattr(before, field) != getattr(after, field)
    ]
