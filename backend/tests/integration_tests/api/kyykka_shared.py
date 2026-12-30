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
    tournament_id: TournamentId, pin: str, ip: str | None = None, team_id: int | None = None
) -> tuple[int, Any]:
    if team_id is None:
        # The team that has this PIN, or one that does not exist if none has it.
        team_id = await database.fetch_val(
            "SELECT team_id FROM kyykka_team_access "
            "WHERE tournament_id = :tournament_id AND pin = :pin ORDER BY team_id LIMIT 1",
            values={"tournament_id": tournament_id, "pin": pin},
        )
    body = {"tournament_id": tournament_id, "team_id": team_id or 0, "pin": pin}
    return await request("POST", "kyykka/team/login", json=body, ip=ip)


async def finish_group_stage(tournament_id: TournamentId) -> None:
    """
    Fill empty group slots with teams and give every group match a final result.

    The playoffs can only start from complete groups (spec section 6). The team in the lower
    slot always wins, so the standings have no ties.
    """
    empty_slots = await database.fetch_all(
        """
        SELECT inputs.id FROM stage_item_inputs inputs
        JOIN stage_items ON stage_items.id = inputs.stage_item_id
        WHERE inputs.tournament_id = :tournament_id AND stage_items.type = 'ROUND_ROBIN'
            AND inputs.team_id IS NULL
        ORDER BY inputs.id
        """,
        values={"tournament_id": tournament_id},
    )
    team_ids = await add_teams(tournament_id, [f"Joukkue {i + 1}" for i in range(len(empty_slots))])
    for slot, team_id in zip(empty_slots, team_ids, strict=True):
        await database.execute(
            "UPDATE stage_item_inputs SET team_id = :team_id WHERE id = :id",
            values={"team_id": team_id, "id": slot["id"]},
        )
    await database.execute(
        """
        INSERT INTO kyykka_match
            (match_id, tournament_id, result_state, home_r1, home_r2, away_r1, away_r2)
        SELECT matches.id, :tournament_id, 'final',
            CASE WHEN home.slot < away.slot THEN 10 ELSE 20 END,
            CASE WHEN home.slot < away.slot THEN 10 ELSE 20 END,
            CASE WHEN home.slot < away.slot THEN 20 ELSE 10 END,
            CASE WHEN home.slot < away.slot THEN 20 ELSE 10 END
        FROM matches
        JOIN rounds ON rounds.id = matches.round_id
        JOIN stage_items ON stage_items.id = rounds.stage_item_id
        JOIN stage_item_inputs home ON home.id = matches.stage_item_input1_id
        JOIN stage_item_inputs away ON away.id = matches.stage_item_input2_id
        WHERE home.tournament_id = :tournament_id AND stage_items.type = 'ROUND_ROBIN'
        ON CONFLICT (match_id) DO UPDATE SET
            result_state = EXCLUDED.result_state,
            home_r1 = EXCLUDED.home_r1, home_r2 = EXCLUDED.home_r2,
            away_r1 = EXCLUDED.away_r1, away_r2 = EXCLUDED.away_r2
        """,
        values={"tournament_id": tournament_id},
    )
