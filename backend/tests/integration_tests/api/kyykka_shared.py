"""Helpers shared by the Kyykkä integration tests."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from bracket.database import database
from bracket.kyykka.club import CLUB_NAME
from bracket.logic.tournaments import sql_delete_tournament_completely
from bracket.utils.http import HTTPMethod
from bracket.utils.id_types import TournamentId
from bracket.utils.types import JsonDict
from tests.integration_tests.api.shared import send_auth_request
from tests.integration_tests.models import AuthContext


def settings_body(**overrides: Any) -> JsonDict:
    return {
        "name": "Testiturnaus",
        "team_count": 14,
        "group_count": 2,
        "playoff_qualifiers": 8,
        "field_count": 2,
        "match_duration_min": 30,
        "first_match_start": "2026-11-07T15:00:00+00:00",
        "group_to_playoff_break_min": 60,
        "playoff_round_break_min": 10,
    } | overrides


@asynccontextmanager
async def created_tournament(
    auth_context: AuthContext, **overrides: Any
) -> AsyncIterator[tuple[TournamentId, JsonDict]]:
    response = await send_auth_request(
        HTTPMethod.POST, "kyykka/tournaments", auth_context, json=settings_body(**overrides)
    )
    assert "data" in response, response
    tournament_id = TournamentId(response["data"]["tournament_id"])
    try:
        yield tournament_id, response["data"]
    finally:
        await sql_delete_tournament_completely(tournament_id)
        await database.execute(
            "DELETE FROM clubs WHERE name = :name "
            "AND NOT EXISTS (SELECT 1 FROM tournaments WHERE tournaments.club_id = clubs.id)",
            values={"name": CLUB_NAME},
        )
