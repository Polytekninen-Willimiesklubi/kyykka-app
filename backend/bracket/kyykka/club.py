"""The single club "PoWi" that owns all tournaments (spec section 1.1).

Bracket requires every tournament to belong to a club, and club membership grants access.
"""

from bracket.database import database
from bracket.models.db.club import Club, ClubCreateBody
from bracket.schema import clubs
from bracket.sql.clubs import create_club, get_clubs_for_user_id, sql_give_user_access_to_club
from bracket.utils.db import fetch_one_parsed
from bracket.utils.id_types import UserId

CLUB_NAME = "PoWi"


async def get_or_create_powi_club(user_id: UserId) -> Club:
    """Return the PoWi club, creating it or granting the user access to it when needed."""
    if member_of := next(
        (club for club in await get_clubs_for_user_id(user_id) if club.name == CLUB_NAME), None
    ):
        return member_of

    existing = await fetch_one_parsed(
        database,
        Club,
        clubs.select().where(clubs.c.name == CLUB_NAME).order_by(clubs.c.id).limit(1),
    )
    if existing is None:
        return await create_club(ClubCreateBody(name=CLUB_NAME), user_id)

    await sql_give_user_access_to_club(user_id, existing.id)
    return existing
