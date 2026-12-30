import pytest

from bracket.database import database
from bracket.kyykka.rate_limit import TEAM_LOGIN_LIMIT
from bracket.sql.stage_item_inputs import sql_set_team_id_for_stage_item_input
from bracket.sql.stages import get_full_tournament_details
from bracket.utils.http import HTTPMethod
from tests.integration_tests.api.kyykka_shared import (
    SMALL,
    add_teams,
    created_tournament,
    generate_pins,
    request,
    set_status,
    team_login,
)
from tests.integration_tests.api.shared import send_auth_request
from tests.integration_tests.models import AuthContext


@pytest.mark.asyncio(loop_scope="session")
async def test_generate_pins_keeps_existing(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        await add_teams(tournament_id, ["Alfa", "Beta", "Gamma"])
        first = await generate_pins(auth_context, tournament_id)
        assert sorted(first) == ["Alfa", "Beta", "Gamma"]
        assert all(len(pin) == 6 and pin.isdigit() for pin in first.values())
        assert len(set(first.values())) == 3

        await add_teams(tournament_id, ["Delta"])
        second = await generate_pins(auth_context, tournament_id)
        assert {name: second[name] for name in first} == first
        assert second["Delta"] not in first.values()

        listed = await send_auth_request(
            HTTPMethod.GET, f"tournaments/{tournament_id}/kyykka/team_pins", auth_context
        )
        assert {row["team_name"]: row["pin"] for row in listed["data"]} == second


@pytest.mark.asyncio(loop_scope="session")
async def test_login_only_to_running_tournament(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        await add_teams(tournament_id, ["Alfa"])
        pin = (await generate_pins(auth_context, tournament_id))["Alfa"]

        assert (await team_login(tournament_id, pin))[0] == 401  # draft
        await set_status(auth_context, tournament_id, "running")
        status, body = await team_login(tournament_id, pin)
        assert status == 200
        assert body["data"]["team_name"] == "Alfa"
        assert body["data"]["tournament_name"] == "Testiturnaus"
        await set_status(auth_context, tournament_id, "finished")
        assert (await team_login(tournament_id, pin))[0] == 401


@pytest.mark.asyncio(loop_scope="session")
async def test_wrong_pin_and_other_tournaments_pin_rejected(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with (
        created_tournament(auth_context, **SMALL) as (first, _),
        created_tournament(auth_context, **SMALL, name="Toinen") as (second, _),
    ):
        await add_teams(first, ["Alfa"])
        await add_teams(second, ["Beta"])
        await generate_pins(auth_context, first)
        await generate_pins(auth_context, second)
        await database.execute(
            "UPDATE kyykka_team_access SET pin = '111111' WHERE tournament_id = :t",
            values={"t": first},
        )
        await database.execute(
            "UPDATE kyykka_team_access SET pin = '222222' WHERE tournament_id = :t",
            values={"t": second},
        )
        await set_status(auth_context, first, "running")
        await set_status(auth_context, second, "running")

        assert (await team_login(first, "111111"))[0] == 200
        assert (await team_login(first, "222222"))[0] == 401
        assert (await team_login(first, "999999"))[0] == 401
        assert (await team_login(first, "12345"))[0] == 422


@pytest.mark.asyncio(loop_scope="session")
async def test_new_pin_ends_old_sessions(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        [team_id] = await add_teams(tournament_id, ["Alfa"])
        old_pin = (await generate_pins(auth_context, tournament_id))["Alfa"]
        await set_status(auth_context, tournament_id, "running")
        token = (await team_login(tournament_id, old_pin))[1]["data"]["access_token"]
        assert (await request("GET", "kyykka/team/me", token))[0] == 200

        response = await send_auth_request(
            HTTPMethod.POST, f"tournaments/{tournament_id}/kyykka/teams/{team_id}/pin", auth_context
        )
        new_pin = response["data"]["pin"]
        assert new_pin != old_pin

        assert (await request("GET", "kyykka/team/me", token))[0] == 401
        assert (await team_login(tournament_id, old_pin))[0] == 401
        new_token = (await team_login(tournament_id, new_pin))[1]["data"]["access_token"]
        assert (await request("GET", "kyykka/team/me", new_token))[0] == 200


@pytest.mark.asyncio(loop_scope="session")
async def test_session_ends_when_tournament_is_deleted(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        await add_teams(tournament_id, ["Alfa"])
        pin = (await generate_pins(auth_context, tournament_id))["Alfa"]
        await set_status(auth_context, tournament_id, "running")
        token = (await team_login(tournament_id, pin))[1]["data"]["access_token"]
    assert (await request("GET", "kyykka/team/me", token))[0] == 401


@pytest.mark.asyncio(loop_scope="session")
async def test_team_and_admin_tokens_are_separate(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        await add_teams(tournament_id, ["Alfa"])
        pin = (await generate_pins(auth_context, tournament_id))["Alfa"]
        await set_status(auth_context, tournament_id, "running")
        team_token = (await team_login(tournament_id, pin))[1]["data"]["access_token"]

        # Team lists, stages etc. are public for public tournaments (spec 1.3), so check
        # endpoints that need admin rights, including mutations.
        for method, endpoint, body in (
            ("GET", f"tournaments/{tournament_id}/kyykka/team_pins", None),
            ("GET", "clubs", None),
            ("POST", f"tournaments/{tournament_id}/kyykka/team_pins/generate", None),
            ("PUT", f"tournaments/{tournament_id}/kyykka/status", {"status": "finished"}),
            ("POST", f"tournaments/{tournament_id}/teams", {"name": "X", "active": True}),
        ):
            assert (await request(method, endpoint, team_token, body))[0] == 401, endpoint

        admin_token = auth_context.headers["Authorization"].split(" ")[1]
        assert (await request("GET", "kyykka/team/me", admin_token))[0] == 401


@pytest.mark.asyncio(loop_scope="session")
async def test_team_view_shows_own_matches(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        team_ids = await add_teams(tournament_id, ["Alfa", "Beta", "Gamma", "Delta"])
        group_stage, _ = await get_full_tournament_details(tournament_id)
        group = group_stage.stage_items[0]
        for stage_item_input, team_id in zip(
            sorted(group.inputs, key=lambda i: i.slot), team_ids, strict=True
        ):
            await sql_set_team_id_for_stage_item_input(tournament_id, stage_item_input.id, team_id)

        pins = await generate_pins(auth_context, tournament_id)
        await set_status(auth_context, tournament_id, "running")
        token = (await team_login(tournament_id, pins["Alfa"]))[1]["data"]["access_token"]

        # Not scheduled yet: every match is TBA.
        _, body = await request("GET", "kyykka/team/me", token)
        view = body["data"]
        assert view["team_name"] == "Alfa"
        assert len(view["matches"]) == 3
        assert {m["opponent_name"] for m in view["matches"]} == {"Beta", "Gamma", "Delta"}

        # Other teams are shown by their short name, also on the public board.
        await send_auth_request(
            HTTPMethod.PUT,
            f"tournaments/{tournament_id}/kyykka/teams/{team_ids[1]}/profile",
            auth_context,
            json={"short_name": "BT"},
        )
        _, body = await request("GET", "kyykka/team/me", token)
        matches = body["data"]["matches"]
        assert {m["opponent_name"] for m in matches} == {"BT", "Gamma", "Delta"}
        full_names = {m["opponent_name"]: m["opponent_full_name"] for m in matches}
        assert full_names == {"BT": "Beta", "Gamma": None, "Delta": None}
        _, body = await request("GET", f"kyykka/public/tournaments/{tournament_id}/board")
        [group] = body["data"]["groups"]
        names = {m[side]["team_name"] for m in group["matches"] for side in ("home", "away")}
        assert names == {"Alfa", "BT", "Gamma", "Delta"}
        assert all(m["court_name"] is None and m["start_time"] is None for m in view["matches"])
        assert all(m["stage_item_name"] == "Lohko A" for m in view["matches"])

        await send_auth_request(
            HTTPMethod.POST, f"tournaments/{tournament_id}/schedule_matches", auth_context
        )
        _, body = await request("GET", "kyykka/team/me", token)
        matches = body["data"]["matches"]
        assert all(m["court_name"] is not None for m in matches)
        assert [m["start_time"] for m in matches] == sorted(m["start_time"] for m in matches)


@pytest.mark.asyncio(loop_scope="session")
async def test_public_tournaments_lists_only_running(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with (
        created_tournament(auth_context, **SMALL, name="Luonnos") as (_, _),
        created_tournament(auth_context, **SMALL, name="Käynnissä") as (running, _),
    ):
        await set_status(auth_context, running, "running")
        status, body = await request("GET", "kyykka/public/tournaments")
        assert status == 200
        assert body["data"] == [{"id": running, "name": "Käynnissä"}]


@pytest.mark.asyncio(loop_scope="session")
async def test_admin_pin_endpoints_scoped_to_tournament(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with (
        created_tournament(auth_context, **SMALL) as (first, _),
        created_tournament(auth_context, **SMALL, name="Toinen") as (second, _),
    ):
        [other_team] = await add_teams(second, ["Beta"])
        response = await send_auth_request(
            HTTPMethod.POST, f"tournaments/{first}/kyykka/teams/{other_team}/pin", auth_context
        )
        assert response == {"detail": f"Could not find team with id {other_team}"}

        response = await send_auth_request(
            HTTPMethod.PUT, f"tournaments/{first}/kyykka/status", auth_context, json={"status": "x"}
        )
        assert "detail" in response


@pytest.mark.asyncio(loop_scope="session")
async def test_team_login_rate_limited(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        await add_teams(tournament_id, ["Alfa"])
        pin = (await generate_pins(auth_context, tournament_id))["Alfa"]
        await set_status(auth_context, tournament_id, "running")
        wrong = "000000" if pin != "000000" else "111111"
        await database.execute(
            "DELETE FROM kyykka_rate_limit_events WHERE client_key LIKE '9.9.9.%'"
        )
        for _ in range(TEAM_LOGIN_LIMIT.max_failures):
            assert (await team_login(tournament_id, wrong, ip="9.9.9.9"))[0] == 401
        assert (await team_login(tournament_id, pin, ip="9.9.9.9"))[0] == 429
        assert (await team_login(tournament_id, pin, ip="9.9.9.8"))[0] == 200


@pytest.mark.asyncio(loop_scope="session")
async def test_team_chooses_itself_and_changes_its_pin(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        alfa, beta = await add_teams(tournament_id, ["Alfa", "Beta"])
        pins = await generate_pins(auth_context, tournament_id)
        teams_url = f"kyykka/public/tournaments/{tournament_id}/teams"
        assert (await request("GET", teams_url))[0] == 404  # draft
        await set_status(auth_context, tournament_id, "running")

        _, body = await request("GET", teams_url)
        assert body["data"] == [
            {"team_id": alfa, "team_name": "Alfa", "short_name": None},
            {"team_id": beta, "team_name": "Beta", "short_name": None},
        ]
        # A PIN only opens the team it belongs to.
        assert (await team_login(tournament_id, pins["Alfa"], team_id=beta))[0] == 401

        token = (await team_login(tournament_id, pins["Alfa"]))[1]["data"]["access_token"]
        _, body = await request("GET", "kyykka/team/me", token)
        assert body["data"]["suggest_pin_change"] is True

        # The same PIN as another team is allowed.
        status, _ = await request("PUT", "kyykka/team/pin", token, {"pin": pins["Beta"]})
        assert status == 200
        _, body = await request("GET", "kyykka/team/me", token)
        assert body["data"]["suggest_pin_change"] is False  # and the session still works
        status, body = await team_login(tournament_id, pins["Beta"], team_id=alfa)
        assert (status, body["data"]["team_name"]) == (200, "Alfa")
        status, body = await team_login(tournament_id, pins["Beta"], team_id=beta)
        assert (status, body["data"]["team_name"]) == (200, "Beta")

        # The admin sees the PIN the team chose.
        listed = await send_auth_request(
            HTTPMethod.GET, f"tournaments/{tournament_id}/kyykka/team_pins", auth_context
        )
        assert {r["team_name"]: r["pin"] for r in listed["data"]}["Alfa"] == pins["Beta"]

        other = (await team_login(tournament_id, pins["Beta"], team_id=beta))[1]["data"]
        assert (await request("POST", "kyykka/team/pin/keep", other["access_token"]))[0] == 200
        _, body = await request("GET", "kyykka/team/me", other["access_token"])
        assert body["data"]["suggest_pin_change"] is False
        assert (await request("PUT", "kyykka/team/pin", token, {"pin": "12345"}))[0] == 422
        assert (await request("PUT", "kyykka/team/pin", None, {"pin": "123456"}))[0] == 401
