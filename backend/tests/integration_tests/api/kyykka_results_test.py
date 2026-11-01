from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import uuid4

import pytest

from bracket.database import database
from bracket.sql.stage_item_inputs import sql_set_team_id_for_stage_item_input
from bracket.sql.stages import get_full_tournament_details
from bracket.utils.http import HTTPMethod
from bracket.utils.id_types import TournamentId
from bracket.utils.types import JsonDict
from tests.integration_tests.api.kyykka_shared import (
    add_teams,
    created_tournament,
    finish_group_stage,
    generate_pins,
    request,
    set_status,
    team_login,
)
from tests.integration_tests.api.shared import send_auth_request
from tests.integration_tests.models import AuthContext

TEAMS = ["Alfa", "Beta", "Gamma", "Delta"]
# One group of four (slots 1-4) and a four-team playoff: semifinals and the final.
SETTINGS = {"team_count": 4, "group_count": 1, "playoff_qualifiers": 4, "field_count": 2}


class Setup:
    def __init__(self, tournament_id: TournamentId, tokens: dict[str, str]) -> None:
        self.tournament_id = tournament_id
        self.tokens = tokens

    async def matches(self, team: str) -> list[JsonDict]:
        status, body = await request("GET", "kyykka/team/me", self.tokens[team])
        assert status == 200, body
        return list(body["data"]["matches"])

    async def match(self, home: str, away: str, kind: str | None = None) -> JsonDict:
        """The match where `home` is home against `away` (seen from the home team)."""
        for match in await self.matches(home):
            if match["is_home"] and match["opponent_name"] == away:
                if kind is None or match["kind"] == kind:
                    return match
        raise AssertionError(f"No match {home} vs {away}")


@asynccontextmanager
async def tournament(auth_context: AuthContext) -> AsyncIterator[Setup]:
    async with created_tournament(auth_context, **SETTINGS) as (tournament_id, _):
        team_ids = await add_teams(tournament_id, TEAMS)
        group_stage, playoff_stage = await get_full_tournament_details(tournament_id)
        for stage in (group_stage, playoff_stage):
            inputs = sorted(stage.stage_items[0].inputs, key=lambda i: i.slot)
            for stage_item_input, team_id in zip(inputs, team_ids, strict=True):
                await sql_set_team_id_for_stage_item_input(
                    tournament_id, stage_item_input.id, team_id
                )
        pins = await generate_pins(auth_context, tournament_id)
        await set_status(auth_context, tournament_id, "running")
        tokens = {}
        for team in TEAMS:
            tokens[team] = (await team_login(tournament_id, pins[team]))[1]["data"]["access_token"]
        yield Setup(tournament_id, tokens)


def scores(home: tuple[int, int], away: tuple[int, int], **extra: Any) -> JsonDict:
    return {"home_r1": home[0], "home_r2": home[1], "away_r1": away[0], "away_r2": away[1]} | extra


async def submit(
    setup: Setup, team: str, match_id: int, result: JsonDict, key: str | None = None
) -> tuple[int, JsonDict]:
    return await request(
        "POST",
        f"kyykka/team/matches/{match_id}/result",
        setup.tokens[team],
        {"result": result, "idempotency_key": key or uuid4().hex},
    )


async def answer(
    setup: Setup, team: str, match_id: int, action: str, version: int, comment: str = ""
) -> tuple[int, JsonDict]:
    body: JsonDict = {"version": version}
    if action == "dispute":
        body["comment"] = comment
    return await request(
        "POST", f"kyykka/team/matches/{match_id}/{action}", setup.tokens[team], body
    )


async def audit_actions(match_id: int) -> list[str]:
    rows = await database.fetch_all(
        "SELECT action FROM kyykka_audit_log WHERE match_id = :match_id ORDER BY id",
        values={"match_id": match_id},
    )
    return [row["action"] for row in rows]


async def bracket_scores(match_id: int) -> tuple[int, int]:
    row = await database.fetch_one(
        "SELECT stage_item_input1_score, stage_item_input2_score FROM matches WHERE id = :id",
        values={"id": match_id},
    )
    assert row is not None
    return row["stage_item_input1_score"], row["stage_item_input2_score"]


async def group_stats(tournament_id: TournamentId) -> dict[str, tuple[int, int, int]]:
    """(wins, draws, losses) per team in the group."""
    group_stage, _ = await get_full_tournament_details(tournament_id)
    return {
        i.team.name: (i.wins, i.draws, i.losses)  # type: ignore[union-attr]
        for i in group_stage.stage_items[0].inputs
    }


# Slots 1-4 = Alfa, Beta, Gamma, Delta. Home by parity rule: Alfa (1) is home against Beta (2).


@pytest.mark.asyncio(loop_scope="session")
async def test_submit_and_confirm(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with tournament(auth_context) as setup:
        match = await setup.match("Alfa", "Beta")
        assert match["kind"] == "group"
        assert match["result_state"] == "scheduled"

        status, body = await submit(setup, "Alfa", match["match_id"], scores((40, 30), (35, 30)))
        assert status == 200, body
        assert body["data"]["result_state"] == "awaiting_confirmation"
        version = body["data"]["result_version"]

        beta_view = next(
            m for m in await setup.matches("Beta") if m["match_id"] == match["match_id"]
        )
        assert beta_view["is_home"] is False
        assert beta_view["result"]["home_r1"] == 40
        assert beta_view["result_version"] == version

        status, body = await answer(setup, "Beta", match["match_id"], "confirm", version)
        assert status == 200, body
        assert body["data"]["result_state"] == "final"

        # Beta (away) has the smaller total 65 < 70 and wins.
        assert await bracket_scores(match["match_id"]) == (0, 1)
        stats = await group_stats(setup.tournament_id)
        assert stats["Beta"] == (1, 0, 0)
        assert stats["Alfa"] == (0, 0, 1)
        # Unplayed matches are not draws any more.
        assert stats["Gamma"] == (0, 0, 0)
        assert await audit_actions(match["match_id"]) == ["result_submitted", "result_confirmed"]

        # Locked: the home team cannot change a final result.
        status, _ = await submit(setup, "Alfa", match["match_id"], scores((1, 1), (1, 1)))
        assert status == 409


@pytest.mark.asyncio(loop_scope="session")
async def test_correction_needs_new_confirmation(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with tournament(auth_context) as setup:
        match_id = (await setup.match("Alfa", "Beta"))["match_id"]
        _, first = await submit(setup, "Alfa", match_id, scores((40, 30), (35, 30)))
        old_version = first["data"]["result_version"]
        _, second = await submit(setup, "Alfa", match_id, scores((20, 30), (35, 30)))
        assert second["data"]["result_state"] == "awaiting_confirmation"
        new_version = second["data"]["result_version"]
        assert new_version > old_version

        status, body = await answer(setup, "Beta", match_id, "confirm", old_version)
        assert status == 409, body
        status, _ = await answer(setup, "Beta", match_id, "confirm", new_version)
        assert status == 200
        assert await bracket_scores(match_id) == (1, 0)  # Alfa 50 < Beta 65
        assert await audit_actions(match_id) == [
            "result_submitted",
            "result_corrected",
            "result_confirmed",
        ]
        # Retrying the same confirmation is harmless.
        assert (await answer(setup, "Beta", match_id, "confirm", new_version))[0] == 200


@pytest.mark.asyncio(loop_scope="session")
async def test_only_the_right_team_acts(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with tournament(auth_context) as setup:
        match_id = (await setup.match("Alfa", "Beta"))["match_id"]
        result = scores((40, 30), (35, 30))
        assert (await submit(setup, "Beta", match_id, result))[0] == 403  # away submits
        assert (await submit(setup, "Gamma", match_id, result))[0] == 403  # not playing
        assert (await answer(setup, "Beta", match_id, "confirm", 0))[0] == 409  # nothing yet
        _, body = await submit(setup, "Alfa", match_id, result)
        version = body["data"]["result_version"]
        assert (await answer(setup, "Alfa", match_id, "confirm", version))[0] == 403  # home
        assert (await answer(setup, "Gamma", match_id, "confirm", version))[0] == 403


@pytest.mark.asyncio(loop_scope="session")
async def test_retried_submission_is_stored_once(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with tournament(auth_context) as setup:
        match_id = (await setup.match("Alfa", "Beta"))["match_id"]
        key = uuid4().hex
        _, first = await submit(setup, "Alfa", match_id, scores((40, 30), (35, 30)), key)
        _, retry = await submit(setup, "Alfa", match_id, scores((40, 30), (35, 30)), key)
        assert retry["data"]["result_version"] == first["data"]["result_version"]
        count = await database.fetch_val(
            "SELECT count(*) FROM kyykka_result_submission WHERE match_id = :id",
            values={"id": match_id},
        )
        assert count == 1


@pytest.mark.asyncio(loop_scope="session")
async def test_dispute_locks_until_admin_sets_result(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with tournament(auth_context) as setup:
        match_id = (await setup.match("Alfa", "Beta"))["match_id"]
        _, body = await submit(setup, "Alfa", match_id, scores((40, 30), (35, 30)))
        version = body["data"]["result_version"]
        # A dispute needs a reason.
        assert (await answer(setup, "Beta", match_id, "dispute", version, ""))[0] == 422
        assert (await answer(setup, "Beta", match_id, "dispute", version, "   "))[0] == 422
        status, body = await answer(setup, "Beta", match_id, "dispute", version, "Väärä erä 2")
        assert status == 200
        assert body["data"]["result_state"] == "disputed"
        assert body["data"]["dispute_comment"] == "Väärä erä 2"

        assert (await submit(setup, "Alfa", match_id, scores((1, 1), (2, 2))))[0] == 409
        assert (await answer(setup, "Beta", match_id, "confirm", version))[0] == 409

        response = await send_auth_request(
            HTTPMethod.PUT,
            f"tournaments/{setup.tournament_id}/kyykka/matches/{match_id}/result",
            auth_context,
            json={"result": scores((40, 30), (40, 30))},
        )
        assert response["data"]["state"] == "final", response
        assert await bracket_scores(match_id) == (1, 1)  # a draw
        assert await audit_actions(match_id) == [
            "result_submitted",
            "result_disputed",
            "result_set_by_admin",
        ]

        listed = await send_auth_request(
            HTTPMethod.GET, f"tournaments/{setup.tournament_id}/kyykka/matches", auth_context
        )
        admin_view = next(m for m in listed["data"] if m["match_id"] == match_id)
        assert admin_view["result_state"] == "final"
        assert admin_view["home_team_name"] == "Alfa"


@pytest.mark.asyncio(loop_scope="session")
async def test_invalid_results_rejected(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with tournament(auth_context) as setup:
        match_id = (await setup.match("Alfa", "Beta"))["match_id"]
        tied_with_tiebreak = scores((40, 30), (35, 35), tiebreak_home=1, tiebreak_away=0)
        assert (await submit(setup, "Alfa", match_id, tied_with_tiebreak))[0] == 400
        assert (await submit(setup, "Alfa", match_id, scores((1000, 0), (0, 0))))[0] == 422


@pytest.mark.asyncio(loop_scope="session")
async def test_playoff_tiebreak_and_final_extra_rounds(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with tournament(auth_context) as setup:
        # Semifinals pair slots 1-2 and 3-4; the upper slot is home.
        semi = await setup.match("Alfa", "Beta", kind="playoff")
        tied = scores((40, 30), (35, 35))
        assert (await submit(setup, "Alfa", semi["match_id"], tied))[0] == 400
        _, body = await submit(
            setup, "Alfa", semi["match_id"], tied | {"tiebreak_home": 0, "tiebreak_away": 1}
        )
        await answer(setup, "Beta", semi["match_id"], "confirm", body["data"]["result_version"])
        assert await bracket_scores(semi["match_id"]) == (0, 1)

        other = await setup.match("Gamma", "Delta", kind="playoff")
        _, body = await submit(setup, "Gamma", other["match_id"], scores((10, 10), (30, 30)))
        await answer(setup, "Delta", other["match_id"], "confirm", body["data"]["result_version"])

        # Beta won the first semifinal (upper slot of the final) and plays Gamma.
        final = await setup.match("Beta", "Gamma", kind="final")
        tied_final = scores((40, 30), (35, 35))
        status, body = await submit(setup, "Beta", final["match_id"], tied_final)
        assert status == 400
        assert "still tied" in body["detail"]
        third = tied_final | {"extra_rounds": [{"home_points": 12, "away_points": 10}]}
        _, body = await submit(setup, "Beta", final["match_id"], third)
        assert body["data"]["result"]["extra_rounds"] == [{"home_points": 12, "away_points": 10}]
        await answer(setup, "Gamma", final["match_id"], "confirm", body["data"]["result_version"])
        assert await bracket_scores(final["match_id"]) == (0, 1)  # Gamma 80 < Beta 82


@pytest.mark.asyncio(loop_scope="session")
async def test_bracket_score_editing_blocked(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with tournament(auth_context) as setup:
        match = await setup.match("Alfa", "Beta")
        group_stage, _ = await get_full_tournament_details(setup.tournament_id)
        round_id = next(
            m.round_id
            for r in group_stage.stage_items[0].rounds
            for m in r.matches
            if m.id == match["match_id"]
        )
        body: JsonDict = {
            "round_id": round_id,
            "stage_item_input1_score": 5,
            "stage_item_input2_score": 3,
            "court_id": None,
        }
        response = await send_auth_request(
            HTTPMethod.PUT,
            f"tournaments/{setup.tournament_id}/matches/{match['match_id']}",
            auth_context,
            json=body,
        )
        assert "Kyykkä result form" in response["detail"]
        body |= {"stage_item_input1_score": 0, "stage_item_input2_score": 0}
        response = await send_auth_request(
            HTTPMethod.PUT,
            f"tournaments/{setup.tournament_id}/matches/{match['match_id']}",
            auth_context,
            json=body,
        )
        assert response == {"success": True}


@pytest.mark.asyncio(loop_scope="session")
async def test_audit_log_is_append_only(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with tournament(auth_context) as setup:
        match_id = (await setup.match("Alfa", "Beta"))["match_id"]
        await submit(setup, "Alfa", match_id, scores((40, 30), (35, 30)))
    for statement in (
        "UPDATE kyykka_audit_log SET action = 'x' WHERE match_id = :id",
        "DELETE FROM kyykka_audit_log WHERE match_id = :id",
    ):
        with pytest.raises(Exception, match="append-only"):
            await database.execute(statement, values={"id": match_id})
    # The history outlives the deleted tournament.
    assert await audit_actions(match_id) == ["result_submitted"]


@pytest.mark.asyncio(loop_scope="session")
async def test_actions_need_a_running_tournament(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with tournament(auth_context) as setup:
        match_id = (await setup.match("Alfa", "Beta"))["match_id"]
        await set_status(auth_context, setup.tournament_id, "finished")
        assert (await submit(setup, "Alfa", match_id, scores((40, 30), (35, 30))))[0] == 409


@pytest.mark.asyncio(loop_scope="session")
async def test_going_back_a_stage_discards_kyykka_results(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with tournament(auth_context) as setup:
        semi = await setup.match("Alfa", "Beta", kind="playoff")
        _, body = await submit(setup, "Alfa", semi["match_id"], scores((10, 10), (30, 30)))
        await answer(setup, "Beta", semi["match_id"], "confirm", body["data"]["result_version"])
        await finish_group_stage(setup.tournament_id)
        for direction in ("next", "next"):  # no stage active -> group stage -> playoffs
            await send_auth_request(
                HTTPMethod.POST,
                f"tournaments/{setup.tournament_id}/stages/activate",
                auth_context,
                json={"direction": direction},
            )
        response = await send_auth_request(
            HTTPMethod.POST,
            f"tournaments/{setup.tournament_id}/stages/activate",
            auth_context,
            json={"direction": "previous", "confirm_discard_results": True},
        )
        assert response == {"success": True}, response
        state = await database.fetch_val(
            "SELECT result_state FROM kyykka_match WHERE match_id = :id",
            values={"id": semi["match_id"]},
        )
        assert state == "scheduled"
        assert (await audit_actions(semi["match_id"]))[-1] == "result_discarded_by_stage_change"
