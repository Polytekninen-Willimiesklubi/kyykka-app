from uuid import uuid4

import pytest

from bracket.database import database
from bracket.utils.http import HTTPMethod
from bracket.utils.types import JsonDict
from tests.integration_tests.api.kyykka_shared import (
    SMALL,
    created_tournament,
    generate_pins,
    request,
    set_status,
    team_login,
)
from tests.integration_tests.api.kyykka_standings_test import (
    RESULTS,
    Setup,
    decide,
    set_result,
    tournament,
)
from tests.integration_tests.api.shared import send_auth_request
from tests.integration_tests.models import AuthContext


async def board(setup: Setup) -> JsonDict:
    status, body = await request("GET", f"kyykka/public/tournaments/{setup.tournament_id}/board")
    assert status == 200, body
    return body["data"]  # type: ignore[no-any-return]


def final_sides(data: JsonDict) -> list[tuple[str | None, bool, str | None, int | None]]:
    [final_round] = data["playoff_rounds"]
    [final] = final_round["matches"]
    return [
        (side["team_name"], side["projected"], side["group_name"], side["group_position"])
        for side in (final["home"], final["away"])
    ]


@pytest.mark.asyncio(loop_scope="session")
async def test_board_only_for_running_or_finished_series(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        endpoint = f"kyykka/public/tournaments/{tournament_id}/board"
        assert (await request("GET", endpoint))[0] == 404  # draft
        await set_status(auth_context, tournament_id, "running")
        assert (await request("GET", endpoint))[0] == 200
        await set_status(auth_context, tournament_id, "finished")
        assert (await request("GET", endpoint))[0] == 200


@pytest.mark.asyncio(loop_scope="session")
async def test_board_shows_final_results_and_projected_playoffs(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with tournament(auth_context) as setup:
        await send_auth_request(
            HTTPMethod.POST,
            f"tournaments/{setup.tournament_id}/stages/activate",
            auth_context,
            json={"direction": "next"},
        )
        await set_status(auth_context, setup.tournament_id, "running")

        data = await board(setup)
        [group] = data["groups"]
        assert group["standing"]["name"] == "Lohko A"
        assert len(group["matches"]) == 6
        assert all(m["home_points"] is None and m["winner"] is None for m in group["matches"])
        # Nothing played yet: the final only names its sources, no projected teams.
        assert final_sides(data) == [(None, False, "Lohko A", 1), (None, False, "Lohko A", 2)]

        await set_result(auth_context, setup, "Alfa", "Beta", (10, 20))
        data = await board(setup)
        [shown] = [m for m in data["groups"][0]["matches"] if m["home_points"] is not None]
        assert sorted([shown["home_points"], shown["away_points"]]) == [10, 20]
        assert shown["winner"] in ("home", "away")
        assert final_sides(data) == [
            ("Alfa", True, "Lohko A", 1),
            # Beta, Gamma and Delta are level on 0 points; only Beta has played, so it has an OKA.
            ("Beta", True, "Lohko A", 2),
        ]

        for (first, second), points in RESULTS.items():
            await set_result(auth_context, setup, first, second, points)
        await decide(auth_context, setup, ["Gamma", "Beta"])
        data = await board(setup)
        assert data["groups"][0]["standing"]["status"] == "complete"
        assert final_sides(data) == [("Alfa", False, "Lohko A", 1), ("Gamma", False, "Lohko A", 2)]


@pytest.mark.asyncio(loop_scope="session")
async def test_board_hides_unconfirmed_results_and_personal_data(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with tournament(auth_context) as setup:
        await send_auth_request(
            HTTPMethod.PUT,
            f"tournaments/{setup.tournament_id}/kyykka/teams/{setup.team_ids['Alfa']}/profile",
            auth_context,
            json={"short_name": "ALF", "captain_name": "Kalle Kapteeni", "phone": "040 999 8888"},
        )
        pins = await generate_pins(auth_context, setup.tournament_id)
        await send_auth_request(
            HTTPMethod.POST,
            f"tournaments/{setup.tournament_id}/stages/activate",
            auth_context,
            json={"direction": "next"},
        )
        await set_status(auth_context, setup.tournament_id, "running")

        # A result waiting for the away team's confirmation is not public yet.
        match_id = await database.fetch_val(
            """
            SELECT matches.id FROM matches
            JOIN stage_item_inputs home ON home.id = matches.stage_item_input1_id
            JOIN rounds ON rounds.id = matches.round_id
            WHERE rounds.stage_item_id = :group_id AND home.team_id = :team_id
            ORDER BY matches.id LIMIT 1
            """,
            values={"group_id": setup.group_id, "team_id": setup.team_ids["Alfa"]},
        )
        _, login = await team_login(setup.tournament_id, pins["Alfa"])
        status, body = await request(
            "POST",
            f"kyykka/team/matches/{match_id}/result",
            login["data"]["access_token"],
            {
                "result": {"home_r1": 5, "home_r2": 5, "away_r1": 10, "away_r2": 10},
                "idempotency_key": uuid4().hex,
            },
        )
        assert status == 200, body
        data = await board(setup)
        [match] = [m for m in data["groups"][0]["matches"] if m["match_id"] == match_id]
        assert (match["home_points"], match["away_points"], match["winner"]) == (None, None, None)

        text = str(data)
        for secret in ("Kalle Kapteeni", "040 999 8888", *pins.values()):
            assert secret not in text
