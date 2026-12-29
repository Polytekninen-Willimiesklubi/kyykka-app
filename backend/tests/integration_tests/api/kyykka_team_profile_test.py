import pytest

from bracket.database import database
from bracket.utils.http import HTTPMethod
from bracket.utils.types import JsonDict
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

PROFILE = {"short_name": "AL", "captain_name": "Kalle Kapteeni", "phone": "040 123 4567"}


async def _profiles(auth_context: AuthContext, tournament_id: int) -> dict[str, JsonDict]:
    response = await send_auth_request(
        HTTPMethod.GET, f"tournaments/{tournament_id}/kyykka/team_pins", auth_context
    )
    return {
        row["team_name"]: {key: row[key] for key in ("short_name", "captain_name", "phone")}
        for row in response["data"]
    }


@pytest.mark.asyncio(loop_scope="session")
async def test_admin_sets_and_clears_team_profile(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        alfa, _beta = await add_teams(tournament_id, ["Alfa", "Beta"])
        empty = {"short_name": None, "captain_name": None, "phone": None}
        assert await _profiles(auth_context, tournament_id) == {"Alfa": empty, "Beta": empty}

        endpoint = f"tournaments/{tournament_id}/kyykka/teams/{alfa}/profile"
        response = await send_auth_request(HTTPMethod.PUT, endpoint, auth_context, json=PROFILE)
        assert response == {"success": True}
        assert await _profiles(auth_context, tournament_id) == {"Alfa": PROFILE, "Beta": empty}

        response = await send_auth_request(
            HTTPMethod.PUT, endpoint, auth_context, json=PROFILE | {"phone": ""}
        )
        assert response == {"success": True}
        assert (await _profiles(auth_context, tournament_id))["Alfa"]["phone"] is None


@pytest.mark.asyncio(loop_scope="session")
async def test_invalid_profile_rejected(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        [alfa] = await add_teams(tournament_id, ["Alfa"])
        endpoint = f"tournaments/{tournament_id}/kyykka/teams/{alfa}/profile"
        for body in ({"phone": "soita"}, {"short_name": "x" * 16}):
            response = await send_auth_request(HTTPMethod.PUT, endpoint, auth_context, json=body)
            assert "detail" in response, body
        assert (await _profiles(auth_context, tournament_id))["Alfa"]["phone"] is None


@pytest.mark.asyncio(loop_scope="session")
async def test_profile_endpoint_scoped_to_tournament(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with (
        created_tournament(auth_context, **SMALL) as (first, _),
        created_tournament(auth_context, **SMALL, name="Toinen") as (second, _),
    ):
        [other_team] = await add_teams(second, ["Beta"])
        response = await send_auth_request(
            HTTPMethod.PUT,
            f"tournaments/{first}/kyykka/teams/{other_team}/profile",
            auth_context,
            json=PROFILE,
        )
        assert response == {"detail": f"Could not find team with id {other_team}"}
        rows = await database.fetch_all(
            "SELECT 1 FROM kyykka_team_profile WHERE team_id = :team_id",
            values={"team_id": other_team},
        )
        assert rows == []


@pytest.mark.asyncio(loop_scope="session")
async def test_profile_requires_admin(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        [alfa] = await add_teams(tournament_id, ["Alfa"])
        pin = (await generate_pins(auth_context, tournament_id))["Alfa"]
        await set_status(auth_context, tournament_id, "running")
        _, login = await team_login(tournament_id, pin)
        team_token = login["data"]["access_token"]

        endpoint = f"tournaments/{tournament_id}/kyykka/teams/{alfa}/profile"
        for token in (None, team_token):
            status, _ = await request("PUT", endpoint, token, json=PROFILE)
            assert status == 401
            status, _ = await request("GET", f"tournaments/{tournament_id}/kyykka/team_pins", token)
            assert status == 401


@pytest.mark.asyncio(loop_scope="session")
async def test_profile_not_shown_to_teams(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    """Captain and phone are admin-only: never in a team's own view (spec section 9)."""
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        alfa, _beta = await add_teams(tournament_id, ["Alfa", "Beta"])
        await send_auth_request(
            HTTPMethod.PUT,
            f"tournaments/{tournament_id}/kyykka/teams/{alfa}/profile",
            auth_context,
            json=PROFILE,
        )
        pins = await generate_pins(auth_context, tournament_id)
        await set_status(auth_context, tournament_id, "running")
        for name in ("Alfa", "Beta"):
            _, login = await team_login(tournament_id, pins[name])
            status, body = await request("GET", "kyykka/team/me", login["data"]["access_token"])
            assert status == 200
            assert PROFILE["captain_name"] not in str(body)
            assert PROFILE["phone"] not in str(body)


@pytest.mark.asyncio(loop_scope="session")
async def test_profile_change_logged_without_personal_data(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        [alfa] = await add_teams(tournament_id, ["Alfa"])
        endpoint = f"tournaments/{tournament_id}/kyykka/teams/{alfa}/profile"
        await send_auth_request(HTTPMethod.PUT, endpoint, auth_context, json=PROFILE)
        await send_auth_request(HTTPMethod.PUT, endpoint, auth_context, json=PROFILE)  # no change

        response = await send_auth_request(
            HTTPMethod.GET, f"tournaments/{tournament_id}/kyykka/audit", auth_context
        )
        entries = [e for e in response["data"] if e["action"] == "team_profile_updated"]
        assert len(entries) == 1
        assert entries[0]["after"] == {
            "team_id": alfa,
            "team_name": "Alfa",
            "fields": ["short_name", "captain_name", "phone"],
        }
        assert PROFILE["phone"] not in str(response)
        assert PROFILE["captain_name"] not in str(response)


@pytest.mark.asyncio(loop_scope="session")
async def test_registration_format_set_at_creation(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL, registration_format="multi_team") as (
        tournament_id,
        _,
    ):
        response = await send_auth_request(
            HTTPMethod.GET, f"tournaments/{tournament_id}/kyykka/config", auth_context
        )
        assert response["data"]["registration_format"] == "multi_team"


@pytest.mark.asyncio(loop_scope="session")
async def test_registration_format_changes_only_in_draft(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        endpoint = f"tournaments/{tournament_id}/kyykka/registration_format"
        config = f"tournaments/{tournament_id}/kyykka/config"

        response = await send_auth_request(
            HTTPMethod.PUT, endpoint, auth_context, json={"registration_format": "multi_team"}
        )
        assert response == {"success": True}
        assert (await send_auth_request(HTTPMethod.GET, config, auth_context))["data"][
            "registration_format"
        ] == "multi_team"

        response = await send_auth_request(
            HTTPMethod.PUT, endpoint, auth_context, json={"registration_format": "other"}
        )
        assert "detail" in response

        await set_status(auth_context, tournament_id, "running")
        response = await send_auth_request(
            HTTPMethod.PUT, endpoint, auth_context, json={"registration_format": "single_team"}
        )
        assert "draft" in response["detail"]
        # Saving the current value is not a change, so it is allowed.
        response = await send_auth_request(
            HTTPMethod.PUT, endpoint, auth_context, json={"registration_format": "multi_team"}
        )
        assert response == {"success": True}

        audit = await send_auth_request(
            HTTPMethod.GET, f"tournaments/{tournament_id}/kyykka/audit", auth_context
        )
        changes = [e for e in audit["data"] if e["action"] == "registration_format_changed"]
        assert [(e["before"], e["after"]) for e in changes] == [
            ({"registration_format": "single_team"}, {"registration_format": "multi_team"})
        ]
