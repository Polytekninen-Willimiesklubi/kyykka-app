from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest

from bracket.database import database
from bracket.sql.stage_item_inputs import sql_set_team_id_for_stage_item_input
from bracket.sql.stages import get_full_tournament_details
from bracket.utils.http import HTTPMethod
from bracket.utils.id_types import StageItemId, TeamId, TournamentId
from bracket.utils.types import JsonDict
from tests.integration_tests.api.kyykka_shared import (
    add_teams,
    created_tournament,
    generate_pins,
    request,
    set_status,
    team_login,
)
from tests.integration_tests.api.shared import send_auth_request
from tests.integration_tests.models import AuthContext

TEAMS = ["Alfa", "Beta", "Gamma", "Delta"]
# One group of four; two teams advance to the final.
SETTINGS = {"team_count": 4, "group_count": 1, "playoff_qualifiers": 2, "field_count": 2}
# Alfa wins everything; Beta and Gamma draw each other and beat Delta. Beta and Gamma end up
# level on points (4) and OKA (20) with a drawn head-to-head: an open tie at places 2-3.
RESULTS = {
    ("Alfa", "Beta"): (10, 20),
    ("Alfa", "Gamma"): (10, 20),
    ("Alfa", "Delta"): (10, 20),
    ("Beta", "Gamma"): (30, 30),
    ("Beta", "Delta"): (10, 20),
    ("Gamma", "Delta"): (10, 20),
}


class Setup:
    def __init__(
        self, tournament_id: TournamentId, team_ids: dict[str, TeamId], group_id: StageItemId
    ) -> None:
        self.tournament_id = tournament_id
        self.team_ids = team_ids
        self.group_id = group_id
        self.names = {team_id: name for name, team_id in team_ids.items()}


@asynccontextmanager
async def tournament(auth_context: AuthContext) -> AsyncIterator[Setup]:
    async with created_tournament(auth_context, **SETTINGS) as (tournament_id, _):
        team_ids = await add_teams(tournament_id, TEAMS)
        group_stage, playoff_stage = await get_full_tournament_details(tournament_id)
        group = group_stage.stage_items[0]
        for stage_item_input, team_id in zip(
            sorted(group.inputs, key=lambda i: i.slot), team_ids, strict=True
        ):
            await sql_set_team_id_for_stage_item_input(tournament_id, stage_item_input.id, team_id)
        # Playoff slots "Lohko A, sija 1" and "Lohko A, sija 2".
        for stage_item_input in playoff_stage.stage_items[0].inputs:
            await database.execute(
                """
                UPDATE stage_item_inputs
                SET winner_from_stage_item_id = :group_id, winner_position = :position
                WHERE id = :id
                """,
                values={
                    "group_id": group.id,
                    "position": stage_item_input.slot,
                    "id": stage_item_input.id,
                },
            )
        yield Setup(tournament_id, dict(zip(TEAMS, team_ids, strict=True)), group.id)


async def activate_next(auth_context: AuthContext, setup: Setup) -> JsonDict:
    return await send_auth_request(
        HTTPMethod.POST,
        f"tournaments/{setup.tournament_id}/stages/activate",
        auth_context,
        json={"direction": "next"},
    )


async def set_result(
    auth_context: AuthContext, setup: Setup, first: str, second: str, points: tuple[int, int]
) -> None:
    """Final result between two teams; game points are split over the two rounds."""
    row = await database.fetch_one(
        """
        SELECT matches.id, home.team_id AS home_team_id
        FROM matches
        JOIN rounds ON rounds.id = matches.round_id
        JOIN stage_item_inputs home ON home.id = matches.stage_item_input1_id
        JOIN stage_item_inputs away ON away.id = matches.stage_item_input2_id
        WHERE rounds.stage_item_id = :group_id
            AND ARRAY[home.team_id, away.team_id] @> ARRAY[:first, :second]::bigint[]
        """,
        values={
            "group_id": setup.group_id,
            "first": setup.team_ids[first],
            "second": setup.team_ids[second],
        },
    )
    assert row is not None
    home, away = points if row["home_team_id"] == setup.team_ids[first] else points[::-1]
    response = await send_auth_request(
        HTTPMethod.PUT,
        f"tournaments/{setup.tournament_id}/kyykka/matches/{row['id']}/result",
        auth_context,
        json={
            "result": {
                "home_r1": home // 2,
                "home_r2": home - home // 2,
                "away_r1": away // 2,
                "away_r2": away - away // 2,
            }
        },
    )
    assert response["data"]["state"] == "final", response


async def standings(auth_context: AuthContext, setup: Setup) -> JsonDict:
    response = await send_auth_request(
        HTTPMethod.GET, f"tournaments/{setup.tournament_id}/kyykka/standings", auth_context
    )
    [group] = response["data"]
    return group  # type: ignore[no-any-return]


def table(setup: Setup, group: JsonDict) -> list[tuple[str, int, int, str]]:
    return [
        (setup.names[row["team_id"]], row["position"], row["points"], row["decided_by"])
        for row in group["rows"]
    ]


async def decide(
    auth_context: AuthContext, setup: Setup, order: list[str], group_id: int | None = None
) -> JsonDict:
    return await send_auth_request(
        HTTPMethod.PUT,
        f"tournaments/{setup.tournament_id}/kyykka/standings/{group_id or setup.group_id}/decision",
        auth_context,
        json={"team_ids": [setup.team_ids[name] for name in order]},
    )


@pytest.mark.asyncio(loop_scope="session")
async def test_group_stage_to_playoffs(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with tournament(auth_context) as setup:
        assert await activate_next(auth_context, setup) == {"success": True}  # groups start

        group = await standings(auth_context, setup)
        assert (group["status"], group["unfinished_matches"], group["qualifiers"]) == (
            "in_progress",
            6,
            2,
        )
        response = await activate_next(auth_context, setup)
        assert "Lohko A: 6 matches without a final result" in response["detail"]
        assert await decide(auth_context, setup, ["Gamma", "Beta"]) == {
            "detail": "These teams are not in a tie that needs a decision"
        }

        for (first, second), points in RESULTS.items():
            await set_result(auth_context, setup, first, second, points)

        group = await standings(auth_context, setup)
        assert group["status"] == "needs_admin_decision"
        assert table(setup, group) == [
            ("Alfa", 1, 6, "points"),
            ("Beta", 2, 3, "oka"),
            ("Gamma", 2, 3, "oka"),
            ("Delta", 4, 0, "points"),
        ]
        assert group["ties_to_decide"] == [[setup.team_ids["Beta"], setup.team_ids["Gamma"]]]
        assert group["rows"][1]["oka"] == 20.0
        response = await activate_next(auth_context, setup)
        assert "Lohko A: tie needs an admin decision" in response["detail"]

        # Only exactly the tied teams can be ordered.
        assert "detail" in await decide(auth_context, setup, ["Alfa", "Beta"])
        assert "detail" in await decide(auth_context, setup, ["Gamma", "Gamma"])
        assert await decide(auth_context, setup, ["Gamma", "Beta"]) == {"success": True}

        group = await standings(auth_context, setup)
        assert group["status"] == "complete"
        assert table(setup, group)[1:3] == [("Gamma", 2, 3, "admin"), ("Beta", 3, 3, "admin")]

        audit = await send_auth_request(
            HTTPMethod.GET, f"tournaments/{setup.tournament_id}/kyykka/audit", auth_context
        )
        [entry] = [e for e in audit["data"] if e["action"] == "standing_decided"]
        assert entry["after"]["team_names"] == ["Gamma", "Beta"]
        assert entry["after"]["group_name"] == "Lohko A"

        # The playoff slots are filled in the Kyykkä order, including the admin's decision.
        assert await activate_next(auth_context, setup) == {"success": True}
        _, playoff_stage = await get_full_tournament_details(setup.tournament_id)
        slots = {
            stage_item_input.slot: setup.names[TeamId(stage_item_input.team_id or 0)]
            for stage_item_input in playoff_stage.stage_items[0].inputs
        }
        assert slots == {1: "Alfa", 2: "Gamma"}


@pytest.mark.asyncio(loop_scope="session")
async def test_changed_result_reopens_the_tie(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    """A decision applies only to exactly the same tie (spec section 6)."""
    async with tournament(auth_context) as setup:
        await activate_next(auth_context, setup)
        for (first, second), points in RESULTS.items():
            await set_result(auth_context, setup, first, second, points)
        assert await decide(auth_context, setup, ["Gamma", "Beta"]) == {"success": True}

        # Gamma beats Alfa instead: Gamma 5, Alfa 4, Beta 3. No tie, nothing to decide.
        await set_result(auth_context, setup, "Alfa", "Gamma", (30, 20))
        group = await standings(auth_context, setup)
        assert group["status"] == "complete"
        assert table(setup, group) == [
            ("Gamma", 1, 5, "points"),
            ("Alfa", 2, 4, "points"),
            ("Beta", 3, 3, "points"),
            ("Delta", 4, 0, "points"),
        ]

        # Back to the original result: exactly the same tie again, so the decision applies.
        await set_result(auth_context, setup, "Alfa", "Gamma", (10, 20))
        group = await standings(auth_context, setup)
        assert group["status"] == "complete"
        assert table(setup, group)[1:3] == [("Gamma", 2, 3, "admin"), ("Beta", 3, 3, "admin")]

        # Delta beats Beta: Gamma 3, Delta 2, Beta 1. The tie is gone, and with it the decision.
        await set_result(auth_context, setup, "Beta", "Delta", (30, 20))
        group = await standings(auth_context, setup)
        assert group["status"] == "complete"
        assert table(setup, group) == [
            ("Alfa", 1, 6, "points"),
            ("Gamma", 2, 3, "points"),
            ("Delta", 3, 2, "points"),
            ("Beta", 4, 1, "points"),
        ]


@pytest.mark.asyncio(loop_scope="session")
async def test_team_sees_standings_of_its_series(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with tournament(auth_context) as setup:
        pins = await generate_pins(auth_context, setup.tournament_id)
        await set_status(auth_context, setup.tournament_id, "running")
        _, login = await team_login(setup.tournament_id, pins["Beta"])
        token = login["data"]["access_token"]

        status, body = await request("GET", "kyykka/team/standings", token)
        assert status == 200
        assert body["data"]["team_id"] == setup.team_ids["Beta"]
        [group] = body["data"]["groups"]
        assert group["name"] == "Lohko A"
        assert sorted(row["team_name"] for row in group["rows"]) == sorted(TEAMS)

        # Teams cannot use the admin endpoints.
        endpoint = f"tournaments/{setup.tournament_id}/kyykka/standings"
        assert (await request("GET", endpoint, token))[0] == 401
        decision = {"team_ids": [setup.team_ids["Beta"], setup.team_ids["Gamma"]]}
        assert (await request("PUT", f"{endpoint}/{setup.group_id}/decision", token, decision))[
            0
        ] == 401
        assert (await request("GET", "kyykka/team/standings"))[0] == 401


@pytest.mark.asyncio(loop_scope="session")
async def test_decision_scoped_to_tournament(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with tournament(auth_context) as setup, tournament(auth_context) as other:
        response = await decide(auth_context, setup, ["Gamma", "Beta"], group_id=other.group_id)
        assert response == {"detail": f"Could not find group with id {other.group_id}"}
