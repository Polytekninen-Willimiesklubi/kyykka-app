from typing import Any

import pytest

from bracket.database import database
from bracket.kyykka.club import CLUB_NAME
from bracket.kyykka.tournament_config import PRESETS, home_slot
from bracket.models.db.stage_item import StageType
from bracket.schema import clubs, courts, rankings
from bracket.sql.clubs import get_clubs_for_user_id
from bracket.sql.stages import get_full_tournament_details
from bracket.utils.http import HTTPMethod
from tests.integration_tests.api.kyykka_shared import created_tournament, settings_body
from tests.integration_tests.api.shared import send_auth_request, send_request
from tests.integration_tests.models import AuthContext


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

        # First round pairs follow the slot order (1-2, 3-4, ...), with the upper slot at home.
        # Seeding (spec section 7) relies on this.
        slot_of = {i.id: i.slot for i in playoff.inputs}
        first_round = min(playoff.rounds, key=lambda r: r.id)
        pairs = sorted(
            (slot_of[m.stage_item_input1_id], slot_of[m.stage_item_input2_id])
            for m in first_round.matches
            if m.stage_item_input1_id is not None and m.stage_item_input2_id is not None
        )
        assert pairs == [(s, s + 1) for s in range(1, preset.playoff_qualifiers, 2)]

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
        "registration_format": "single_team",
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
    # A company's contact person signs up several teams (decided 2026-11-01).
    assert [preset["registration_format"] for preset in response["data"]] == [
        "single_team",
        "single_team",
        "multi_team",
    ]


@pytest.mark.asyncio(loop_scope="session")
async def test_endpoints_require_login(startup_and_shutdown_uvicorn_server: None) -> None:
    for method, endpoint, body in (
        (HTTPMethod.GET, "kyykka/presets", None),
        (HTTPMethod.POST, "kyykka/tournaments/preview", settings_body()),
        (HTTPMethod.POST, "kyykka/tournaments", settings_body()),
    ):
        response = await send_request(method, endpoint, json=body)
        assert response == {"detail": "Not authenticated"}


@pytest.mark.asyncio(loop_scope="session")
async def test_home_and_away_are_balanced(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, team_count=13, playoff_qualifiers=4) as (
        tournament_id,
        _,
    ):
        rows = await database.fetch_all(
            """
            SELECT stage_items.name AS item, stage_items.type, home.slot AS home_slot,
                   away.slot AS away_slot
            FROM matches
            JOIN rounds ON rounds.id = matches.round_id
            JOIN stage_items ON stage_items.id = rounds.stage_item_id
            JOIN stages ON stages.id = stage_items.stage_id
            JOIN stage_item_inputs home ON home.id = matches.stage_item_input1_id
            JOIN stage_item_inputs away ON away.id = matches.stage_item_input2_id
            WHERE stages.tournament_id = :tournament_id
            """,
            values={"tournament_id": tournament_id},
        )
    group_rows = [row for row in rows if row["type"] == "ROUND_ROBIN"]
    assert len(group_rows) == 21 + 15
    for row in group_rows:
        assert row["home_slot"] == home_slot(row["home_slot"], row["away_slot"])

    home_counts: dict[tuple[str, int], int] = {}
    for row in group_rows:
        key = (row["item"], row["home_slot"])
        home_counts[key] = home_counts.get(key, 0) + 1
    seven = {count for (item, _), count in home_counts.items() if item == "Lohko A"}
    six = {count for (item, _), count in home_counts.items() if item == "Lohko B"}
    assert seven == {3}  # 7 teams: 6 matches each, exactly 3 at home
    assert six <= {2, 3}  # 6 teams: 5 matches each

    # Playoffs: the upper slot of each first round pairing is home (slots 1-2, 3-4).
    playoff_rows = [row for row in rows if row["type"] == "SINGLE_ELIMINATION"]
    assert sorted((r["home_slot"], r["away_slot"]) for r in playoff_rows) == [(1, 2), (3, 4)]
