from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import pytest

from bracket.database import database
from bracket.kyykka.club import CLUB_NAME
from bracket.kyykka.tournament_config import PRESETS
from bracket.logic.tournaments import sql_delete_tournament_completely
from bracket.models.db.stage_item import StageType
from bracket.schema import clubs, courts, rankings
from bracket.sql.clubs import get_clubs_for_user_id
from bracket.sql.stages import get_full_tournament_details
from bracket.utils.http import HTTPMethod
from bracket.utils.id_types import TournamentId
from bracket.utils.types import JsonDict
from tests.integration_tests.api.shared import send_auth_request, send_request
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


@pytest.mark.asyncio(loop_scope="session")
@pytest.mark.parametrize("preset", PRESETS, ids=lambda p: p.key)
async def test_create_tournament_from_preset(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext, preset: Any
) -> None:
    async with created_tournament(
        auth_context,
        team_count=preset.team_count,
        group_count=preset.group_count,
        playoff_qualifiers=preset.playoff_qualifiers,
    ) as (tournament_id, data):
        group_size = preset.team_count // preset.group_count
        expected_group_matches = preset.group_count * group_size * (group_size - 1) // 2
        assert data["estimate"]["group_match_count"] == expected_group_matches
        assert data["estimate"]["playoff_match_count"] == preset.playoff_qualifiers - 1

        group_stage, playoff_stage = await get_full_tournament_details(tournament_id)
        assert group_stage.name == "Lohkovaihe"
        assert playoff_stage.name == "Pudotuspelit"
        assert not group_stage.is_active
        assert not playoff_stage.is_active

        groups = sorted(group_stage.stage_items, key=lambda item: item.name)
        assert len(groups) == preset.group_count
        assert groups[0].name == "Lohko A"
        for group in groups:
            assert group.type == StageType.ROUND_ROBIN
            assert group.team_count == group_size
            assert all(i.team_id is None for i in group.inputs)
        group_matches = [m for g in groups for r in g.rounds for m in r.matches]
        assert len(group_matches) == expected_group_matches

        [playoff] = playoff_stage.stage_items
        assert playoff.type == StageType.SINGLE_ELIMINATION
        assert playoff.team_count == preset.playoff_qualifiers
        assert sum(len(r.matches) for r in playoff.rounds) == preset.playoff_qualifiers - 1

        court_names = await database.fetch_all(
            courts.select().where(courts.c.tournament_id == tournament_id)
        )
        assert sorted(row["name"] for row in court_names) == ["Kenttä 1", "Kenttä 2"]

        ranking = await database.fetch_one(
            rankings.select().where(rankings.c.tournament_id == tournament_id)
        )
        assert ranking is not None
        assert (ranking["win_points"], ranking["draw_points"], ranking["loss_points"]) == (2, 1, 0)

        user_clubs = await get_clubs_for_user_id(auth_context.user.id)
        assert CLUB_NAME in [club.name for club in user_clubs]


@pytest.mark.asyncio(loop_scope="session")
async def test_uneven_groups(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, team_count=13, playoff_qualifiers=4) as (
        tournament_id,
        _,
    ):
        group_stage, _ = await get_full_tournament_details(tournament_id)
        sizes = sorted((g.team_count for g in group_stage.stage_items), reverse=True)
        assert sizes == [7, 6]
        matches = sum(len(r.matches) for g in group_stage.stage_items for r in g.rounds)
        assert matches == 21 + 15


@pytest.mark.asyncio(loop_scope="session")
async def test_config_is_stored(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context) as (tournament_id, _):
        response = await send_auth_request(
            HTTPMethod.GET, f"tournaments/{tournament_id}/kyykka/config", auth_context
        )
    assert response["data"] == {
        "tournament_id": tournament_id,
        "status": "draft",
        "team_count": 14,
        "group_count": 2,
        "playoff_qualifiers": 8,
        "playoff_seeding_mode": "manual",
        "field_count": 2,
        "match_duration_min": 30,
        "first_match_start": "2026-11-07T15:00:00Z",
        "group_to_playoff_break_min": 60,
        "playoff_round_break_min": 10,
        "timezone": "Europe/Helsinki",
    }


@pytest.mark.asyncio(loop_scope="session")
async def test_existing_powi_club_is_reused(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context) as (first, _):
        async with created_tournament(auth_context, name="Toinen") as (second, _):
            powi_clubs = await database.fetch_all(clubs.select().where(clubs.c.name == CLUB_NAME))
            assert len(powi_clubs) == 1
            assert first != second


@pytest.mark.asyncio(loop_scope="session")
async def test_invalid_settings_rejected(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    response = await send_auth_request(
        HTTPMethod.POST,
        "kyykka/tournaments",
        auth_context,
        json=settings_body(team_count=15, group_count=3, playoff_qualifiers=8),
    )
    assert "divide evenly" in str(response["detail"])
    powi_clubs = await database.fetch_all(clubs.select().where(clubs.c.name == CLUB_NAME))
    assert powi_clubs == []


@pytest.mark.asyncio(loop_scope="session")
async def test_preview(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    response = await send_auth_request(
        HTTPMethod.POST, "kyykka/tournaments/preview", auth_context, json=settings_body()
    )
    assert response["data"]["total_match_count"] == 49
    assert response["data"]["estimated_end"] == "2026-11-08T04:50:00Z"


@pytest.mark.asyncio(loop_scope="session")
async def test_presets_endpoint(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    response = await send_auth_request(HTTPMethod.GET, "kyykka/presets", auth_context)
    assert [preset["key"] for preset in response["data"]] == ["pro", "normal", "business"]


@pytest.mark.asyncio(loop_scope="session")
async def test_endpoints_require_login(startup_and_shutdown_uvicorn_server: None) -> None:
    for method, endpoint, body in (
        (HTTPMethod.GET, "kyykka/presets", None),
        (HTTPMethod.POST, "kyykka/tournaments/preview", settings_body()),
        (HTTPMethod.POST, "kyykka/tournaments", settings_body()),
    ):
        response = await send_request(method, endpoint, json=body)
        assert response == {"detail": "Not authenticated"}
