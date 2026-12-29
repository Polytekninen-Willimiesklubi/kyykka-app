from typing import Any

import pytest

from bracket.database import database
from bracket.kyykka.group_draw import fill_order
from bracket.utils.http import HTTPMethod
from bracket.utils.id_types import TournamentId
from bracket.utils.types import JsonDict
from tests.integration_tests.api.kyykka_shared import add_teams, created_tournament
from tests.integration_tests.api.shared import SUCCESS_RESPONSE, send_auth_request
from tests.integration_tests.models import AuthContext

TOURNAMENT = {"team_count": 6, "group_count": 2, "playoff_qualifiers": 2, "field_count": 2}
NAMES = ["Alfa", "Beta", "Gamma", "Delta", "Epsilon"]


async def groups(auth_context: AuthContext, tournament_id: TournamentId) -> Any:
    response = await send_auth_request(
        HTTPMethod.GET, f"tournaments/{tournament_id}/kyykka/groups", auth_context
    )
    assert "data" in response, response
    return response["data"]


async def post(
    auth_context: AuthContext, tournament_id: TournamentId, action: str, body: JsonDict
) -> JsonDict:
    return await send_auth_request(
        HTTPMethod.POST,
        f"tournaments/{tournament_id}/kyykka/groups/{action}",
        auth_context,
        json=body,
    )


def test_fill_order_spreads_teams_over_groups() -> None:
    assert fill_order([3, 2]) == [(0, 0), (1, 0), (0, 1), (1, 1), (0, 2)]


@pytest.mark.asyncio(loop_scope="session")
async def test_draw_swap_and_lock(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **TOURNAMENT) as (tournament_id, _):
        response = await post(auth_context, tournament_id, "draw", {})
        assert response == {"detail": "group_draw_empty"}

        await add_teams(tournament_id, NAMES)
        for _attempt in range(2):  # Drawing again replaces the first draw.
            assert await post(auth_context, tournament_id, "draw", {}) == SUCCESS_RESPONSE
        data = await groups(auth_context, tournament_id)
        assert data["unplaced"] == []
        assert data["locked"] is False
        placed = [[s["team_name"] for s in g["slots"] if s["team_name"]] for g in data["groups"]]
        assert sorted(len(group) for group in placed) == [2, 3]
        assert sorted(placed[0] + placed[1]) == sorted(NAMES)

        first, second = data["groups"][0]["slots"][0], data["groups"][1]["slots"][0]
        body = {"first_input_id": first["input_id"], "second_input_id": second["input_id"]}
        assert await post(auth_context, tournament_id, "swap", body) == SUCCESS_RESPONSE
        data = await groups(auth_context, tournament_id)
        assert data["groups"][0]["slots"][0]["team_id"] == second["team_id"]
        assert data["groups"][1]["slots"][0]["team_id"] == first["team_id"]

        # Any entered result locks the groups.
        match_id = await database.fetch_val(
            """
            SELECT matches.id FROM matches
            JOIN rounds ON rounds.id = matches.round_id
            JOIN stage_items ON stage_items.id = rounds.stage_item_id
            JOIN stages ON stages.id = stage_items.stage_id
            WHERE stages.tournament_id = :tournament_id LIMIT 1
            """,
            values={"tournament_id": tournament_id},
        )
        await database.execute(
            """
            INSERT INTO kyykka_match (match_id, tournament_id, result_state)
            VALUES (:match_id, :tournament_id, 'final')
            """,
            values={"match_id": match_id, "tournament_id": tournament_id},
        )
        locked = {"detail": "group_draw_locked"}
        assert await post(auth_context, tournament_id, "draw", {}) == locked
        assert await post(auth_context, tournament_id, "swap", body) == locked
        assert (await groups(auth_context, tournament_id))["locked"] is True


@pytest.mark.asyncio(loop_scope="session")
async def test_draw_rejects_more_teams_than_slots(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **TOURNAMENT) as (tournament_id, _):
        await add_teams(tournament_id, [*NAMES, "Zeta", "Eta"])
        response = await post(auth_context, tournament_id, "draw", {})
        assert response == {"detail": "group_draw_too_many_teams"}
