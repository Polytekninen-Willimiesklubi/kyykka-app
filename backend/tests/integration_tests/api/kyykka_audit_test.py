import json
from typing import Any
from uuid import uuid4

import pytest

from bracket.utils.http import HTTPMethod
from bracket.utils.id_types import TournamentId
from bracket.utils.types import JsonDict
from tests.integration_tests.api.kyykka_results_test import TEAMS, tournament
from tests.integration_tests.api.kyykka_shared import (
    SMALL,
    add_teams,
    created_tournament,
    finish_group_stage,
    generate_pins,
    request,
    set_status,
)
from tests.integration_tests.api.shared import send_auth_request
from tests.integration_tests.models import AuthContext


async def audit(
    auth_context: AuthContext, tournament_id: TournamentId, match_id: int | None = None
) -> list[JsonDict]:
    query = f"?match_id={match_id}" if match_id is not None else ""
    response = await send_auth_request(
        HTTPMethod.GET, f"tournaments/{tournament_id}/kyykka/audit{query}", auth_context
    )
    return list(response["data"])


def actions(entries: list[JsonDict]) -> list[str]:
    return [entry["action"] for entry in entries]


@pytest.mark.asyncio(loop_scope="session")
async def test_admin_actions_are_logged(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        await add_teams(tournament_id, ["Alfa", "Beta"])
        pins = await generate_pins(auth_context, tournament_id)
        await set_status(auth_context, tournament_id, "running")
        await set_status(auth_context, tournament_id, "running")  # unchanged: not logged
        alfa_id = next(
            row["team_id"]
            for row in (
                await send_auth_request(
                    HTTPMethod.GET, f"tournaments/{tournament_id}/kyykka/team_pins", auth_context
                )
            )["data"]
            if row["team_name"] == "Alfa"
        )
        await send_auth_request(
            HTTPMethod.POST, f"tournaments/{tournament_id}/kyykka/teams/{alfa_id}/pin", auth_context
        )

        entries = await audit(auth_context, tournament_id)
        assert actions(entries) == [
            "pin_regenerated",
            "status_changed",
            "pins_generated",
            "tournament_created",
        ]
        assert all(entry["actor_type"] == "admin" for entry in entries)
        assert entries[1]["before"] == {"status": "draft"}
        assert entries[1]["after"] == {"status": "running"}
        assert sorted(entries[2]["after"]["team_names"]) == ["Alfa", "Beta"]
        assert entries[0]["after"]["team_name"] == "Alfa"
        assert entries[3]["after"]["team_count"] == SMALL["team_count"]
        # PINs are never written to the log.
        logged = json.dumps(entries)
        assert all(pin not in logged for pin in pins.values())


@pytest.mark.asyncio(loop_scope="session")
async def test_match_history(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with tournament(auth_context) as setup:
        match = await setup.match("Alfa", "Beta")
        match_id = match["match_id"]
        result: dict[str, Any] = {"home_r1": 40, "home_r2": 30, "away_r1": 35, "away_r2": 30}
        _, body = await request(
            "POST",
            f"kyykka/team/matches/{match_id}/result",
            setup.tokens["Alfa"],
            {"result": result, "idempotency_key": uuid4().hex},
        )
        version = body["data"]["result_version"]
        await request(
            "POST",
            f"kyykka/team/matches/{match_id}/dispute",
            setup.tokens["Beta"],
            {"version": version, "comment": "Erä 2 väärin"},
        )
        await send_auth_request(
            HTTPMethod.PUT,
            f"tournaments/{setup.tournament_id}/kyykka/matches/{match_id}/result",
            auth_context,
            json={"result": result | {"home_r2": 20}},
        )

        history = await audit(auth_context, setup.tournament_id, match_id)
        assert actions(history) == ["result_set_by_admin", "result_disputed", "result_submitted"]
        assert [e["actor_name"] for e in history] == [None, "Beta", "Alfa"]
        assert all(e["match_label"] == "Alfa – Beta · Lohko A" for e in history)
        # The original submission stays visible next to the admin's correction.
        assert history[2]["after"]["result"]["home_r2"] == 30
        assert history[1]["after"]["dispute_comment"] == "Erä 2 väärin"
        assert history[0]["after"]["result"]["home_r2"] == 20

        everything = await audit(auth_context, setup.tournament_id)
        assert set(actions(history)) <= set(actions(everything))
        assert "tournament_created" in actions(everything)


@pytest.mark.asyncio(loop_scope="session")
async def test_teams_cannot_read_the_log(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with tournament(auth_context) as setup:
        status, _ = await request(
            "GET", f"tournaments/{setup.tournament_id}/kyykka/audit", setup.tokens[TEAMS[0]]
        )
        assert status == 401


@pytest.mark.asyncio(loop_scope="session")
async def test_stage_revert_is_logged(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        await finish_group_stage(tournament_id)
        for direction in ("next", "next", "previous"):
            await send_auth_request(
                HTTPMethod.POST,
                f"tournaments/{tournament_id}/stages/activate",
                auth_context,
                json={"direction": direction},
            )
        entries = await audit(auth_context, tournament_id)
        assert entries[0]["action"] == "stage_reverted"
        assert entries[0]["before"]["stage_name"] == "Pudotuspelit"
        await set_status(auth_context, tournament_id, "running")
