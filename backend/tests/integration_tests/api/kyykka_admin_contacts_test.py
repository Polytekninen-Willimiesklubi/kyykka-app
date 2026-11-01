import pytest

from bracket.utils.http import HTTPMethod
from tests.integration_tests.api.kyykka_shared import generate_pins, request, set_status, team_login
from tests.integration_tests.api.kyykka_standings_test import tournament
from tests.integration_tests.api.shared import send_auth_request
from tests.integration_tests.models import AuthContext


@pytest.mark.asyncio(loop_scope="session")
async def test_admin_sees_captains_of_both_teams(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    """The admin can call the captains about a result; teams never see each other's numbers."""
    async with tournament(auth_context) as setup:
        await send_auth_request(
            HTTPMethod.PUT,
            f"tournaments/{setup.tournament_id}/kyykka/teams/{setup.team_ids['Alfa']}/profile",
            auth_context,
            json={"captain_name": "Kalle Kapteeni", "phone": "040 111 2222"},
        )
        response = await send_auth_request(
            HTTPMethod.GET, f"tournaments/{setup.tournament_id}/kyykka/matches", auth_context
        )
        contacts = {
            (m["home_team_name"], m["away_team_name"]): (m["home_contact"], m["away_contact"])
            for m in response["data"]
            if m["home_team_name"] is not None
        }
        alfa = {"captain_name": "Kalle Kapteeni", "phone": "040 111 2222"}
        empty = {"captain_name": None, "phone": None}
        alfa_matches = [pair for teams, pair in contacts.items() if "Alfa" in teams]
        assert len(alfa_matches) == 3
        for (home, away), pair in contacts.items():
            expected = (alfa if home == "Alfa" else empty, alfa if away == "Alfa" else empty)
            assert pair == expected, (home, away)

        pins = await generate_pins(auth_context, setup.tournament_id)
        await set_status(auth_context, setup.tournament_id, "running")
        _, login = await team_login(setup.tournament_id, pins["Beta"])
        status, body = await request("GET", "kyykka/team/me", login["data"]["access_token"])
        assert status == 200
        assert "Kalle Kapteeni" not in str(body) and "040 111 2222" not in str(body)
