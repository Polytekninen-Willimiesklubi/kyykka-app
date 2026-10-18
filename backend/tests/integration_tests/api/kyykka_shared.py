"""Helpers shared by the Kyykkä integration tests."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from secrets import randbelow
from typing import Any
from unittest.mock import patch

import aiohttp

from bracket.database import database
from bracket.kyykka.club import CLUB_NAME
from bracket.logic.tournaments import sql_delete_tournament_completely
from bracket.utils.http import HTTPMethod
from bracket.utils.id_types import TeamId, TournamentId
from bracket.utils.types import JsonDict
from tests.integration_tests.api.shared import get_root_uvicorn_url, send_auth_request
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


SMALL = {"team_count": 4, "group_count": 1, "playoff_qualifiers": 2, "field_count": 2}


async def request(
    method: str, endpoint: str, token: str | None = None, json: Any = None, ip: str | None = None
) -> tuple[int, JsonDict]:
    # A fresh client IP per request by default, so failed logins of different tests never add up.
    headers = {"X-Forwarded-For": ip or f"10.{randbelow(256)}.{randbelow(256)}.{randbelow(256)}"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    with patch("bracket.kyykka.rate_limit.config.trusted_proxy_hops", 1):
        async with aiohttp.ClientSession() as session:
            async with session.request(
                method, get_root_uvicorn_url() + endpoint, json=json, headers=headers
            ) as resp:
                return resp.status, await resp.json()


async def add_teams(tournament_id: TournamentId, names: list[str]) -> list[TeamId]:
    ids = []
    for name in names:
        ids.append(
            TeamId(
                await database.fetch_val(
                    "INSERT INTO teams (name, tournament_id, active, created) "
                    "VALUES (:name, :tournament_id, true, now()) RETURNING id",
                    values={"name": name, "tournament_id": tournament_id},
                )
            )
        )
    return ids


async def set_status(auth_context: AuthContext, tournament_id: TournamentId, status: str) -> None:
    response = await send_auth_request(
        HTTPMethod.PUT,
        f"tournaments/{tournament_id}/kyykka/status",
        auth_context,
        json={"status": status},
    )
    assert response == {"success": True}, response


async def generate_pins(auth_context: AuthContext, tournament_id: TournamentId) -> dict[str, str]:
    response = await send_auth_request(
        HTTPMethod.POST, f"tournaments/{tournament_id}/kyykka/team_pins/generate", auth_context
    )
    return {row["team_name"]: row["pin"] for row in response["data"]}


async def team_login(
    tournament_id: TournamentId, pin: str, ip: str | None = None
) -> tuple[int, Any]:
    return await request(
        "POST", "kyykka/team/login", json={"tournament_id": tournament_id, "pin": pin}, ip=ip
    )
