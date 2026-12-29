from typing import Any

import pytest

from bracket.database import database
from bracket.utils.http import HTTPMethod
from bracket.utils.id_types import TournamentId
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

GENERAL = (
    "Aikaleima\tSähköpostiosoite\tJoukkueen nimi\tJoukkueen nimen lyhenne\t"
    "Kapteenin nimi, kapteeni on joukkueen 1. pelaaja\tPelaajan 2 nimi\tKapteenin puhelinnumero\n"
    "1.3.2026\ta@example.org\tKarttumiehet\tKM\tKalle Kapteeni\tPekka\t040 111 1111\n"
    "1.3.2026\tb@example.org\tPuuhapetet\tPP\tPirjo Pelaaja\tPaavo\t\n"
    "1.3.2026\tc@example.org\t\t\tNimetön\t\t\n"
)
BUSINESS = (
    "Aikaleima\tYhteyshenkilön nimi\tYhteyshenkilön puhelinnumero\tEdustamanne yritys\t"
    "Joukkueen nimi\tPelaajien lukumäärä\tJoukkueen nimi\tPelaajien lukumäärä\n"
    "1.3.2026\tYrjö Yhteys\t050 222 2222\tFirma Oy\tFirma 1\t6\tFirma 2\t5\n"
)


async def preview(auth_context: AuthContext, tournament_id: TournamentId, text: str) -> JsonDict:
    response = await send_auth_request(
        HTTPMethod.POST,
        f"tournaments/{tournament_id}/kyykka/team_import/preview",
        auth_context,
        json={"text": text},
    )
    assert "data" in response, response
    return response["data"]  # type: ignore[no-any-return]


async def do_import(
    auth_context: AuthContext, tournament_id: TournamentId, preview_data: JsonDict, **body: Any
) -> JsonDict:
    return await send_auth_request(
        HTTPMethod.POST,
        f"tournaments/{tournament_id}/kyykka/team_import",
        auth_context,
        json={"mapping": preview_data["mapping"]} | body,
    )


async def team_rows(
    tournament_id: TournamentId,
) -> list[tuple[str, str | None, str | None, str | None]]:
    rows = await database.fetch_all(
        """
        SELECT teams.name, profile.short_name, profile.captain_name, profile.phone
        FROM teams LEFT JOIN kyykka_team_profile profile ON profile.team_id = teams.id
        WHERE teams.tournament_id = :tournament_id ORDER BY teams.id
        """,
        values={"tournament_id": tournament_id},
    )
    return [(row["name"], row["short_name"], row["captain_name"], row["phone"]) for row in rows]


@pytest.mark.asyncio(loop_scope="session")
async def test_preview_writes_nothing(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        data = await preview(auth_context, tournament_id, GENERAL)
        assert data["registration_format"] == "single_team"
        assert data["mapping"] == {
            "team_name_columns": [2],
            "short_name_column": 3,
            "captain_column": 4,
            "phone_column": 6,
        }
        assert [(c["key"], c["name"], c["status"]) for c in data["candidates"]] == [
            ("2-1", "Karttumiehet", "ok"),
            ("3-1", "Puuhapetet", "warning"),
            ("4-1", "", "invalid"),
        ]
        assert (data["existing_team_count"], data["team_count"]) == (0, 4)
        assert await team_rows(tournament_id) == []


@pytest.mark.asyncio(loop_scope="session")
async def test_import_creates_teams_profiles_and_pins(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        data = await preview(auth_context, tournament_id, GENERAL)
        response = await do_import(
            auth_context, tournament_id, data, text=GENERAL, selected=["2-1", "3-1"]
        )
        assert response == {"data": {"team_names": ["Karttumiehet", "Puuhapetet"]}}
        assert await team_rows(tournament_id) == [
            ("Karttumiehet", "KM", "Kalle Kapteeni", "040 111 1111"),
            ("Puuhapetet", "PP", "Pirjo Pelaaja", None),
        ]
        pins = await generate_pins(auth_context, tournament_id)  # already there: nothing new
        assert sorted(pins) == ["Karttumiehet", "Puuhapetet"]
        assert all(pin is not None for pin in pins.values())

        audit = await send_auth_request(
            HTTPMethod.GET, f"tournaments/{tournament_id}/kyykka/audit", auth_context
        )
        [entry] = [e for e in audit["data"] if e["action"] == "teams_imported"]
        assert entry["after"] == {"count": 2, "team_names": ["Karttumiehet", "Puuhapetet"]}
        assert "Kalle" not in str(audit) and "040 111" not in str(audit)


@pytest.mark.asyncio(loop_scope="session")
async def test_repeated_import_is_rejected(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    """A double click or a retry must not create the teams twice."""
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        data = await preview(auth_context, tournament_id, GENERAL)
        body = {"text": GENERAL, "selected": ["2-1", "3-1"]}
        assert "data" in await do_import(auth_context, tournament_id, data, **body)
        response = await do_import(auth_context, tournament_id, data, **body)
        assert response == {"detail": "import_outdated"}
        assert len(await team_rows(tournament_id)) == 2


@pytest.mark.asyncio(loop_scope="session")
async def test_duplicates_only_when_allowed(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        await add_teams(tournament_id, ["karttumiehet"])
        data = await preview(auth_context, tournament_id, GENERAL)
        assert data["candidates"][0]["status"] == "duplicate"
        assert data["candidates"][0]["issues"] == ["duplicate_existing"]

        response = await do_import(
            auth_context, tournament_id, data, text=GENERAL, selected=["2-1"]
        )
        assert response == {"detail": "import_outdated"}
        response = await do_import(
            auth_context,
            tournament_id,
            data,
            text=GENERAL,
            selected=["2-1"],
            allow_duplicates=["2-1"],
        )
        assert response == {"data": {"team_names": ["Karttumiehet"]}}
        assert [row[0] for row in await team_rows(tournament_id)] == [
            "karttumiehet",
            "Karttumiehet",
        ]


@pytest.mark.asyncio(loop_scope="session")
async def test_invalid_or_unknown_rows_rejected(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        data = await preview(auth_context, tournament_id, GENERAL)
        for selected in (["2-1", "4-1"], ["9-1"]):
            response = await do_import(
                auth_context, tournament_id, data, text=GENERAL, selected=selected
            )
            assert response == {"detail": "import_outdated"}, selected
        response = await do_import(auth_context, tournament_id, data, text=GENERAL, selected=[])
        assert response == {"detail": "import_nothing_selected"}
        assert await team_rows(tournament_id) == []


@pytest.mark.asyncio(loop_scope="session")
async def test_import_cannot_exceed_team_count(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):  # 4 teams
        await add_teams(tournament_id, ["A", "B", "C"])
        data = await preview(auth_context, tournament_id, GENERAL)
        response = await do_import(
            auth_context, tournament_id, data, text=GENERAL, selected=["2-1", "3-1"]
        )
        assert response == {"detail": "import_too_many_teams"}
        assert len(await team_rows(tournament_id)) == 3


@pytest.mark.asyncio(loop_scope="session")
async def test_business_import(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL, registration_format="multi_team") as (
        tournament_id,
        _,
    ):
        data = await preview(auth_context, tournament_id, BUSINESS)
        assert data["mapping"]["team_name_columns"] == [4, 6]
        response = await do_import(
            auth_context, tournament_id, data, text=BUSINESS, selected=["2-1", "2-2"]
        )
        assert response == {"data": {"team_names": ["Firma 1", "Firma 2"]}}
        assert await team_rows(tournament_id) == [
            ("Firma 1", None, "Yrjö Yhteys", "050 222 2222"),
            ("Firma 2", None, "Yrjö Yhteys", "050 222 2222"),
        ]


@pytest.mark.asyncio(loop_scope="session")
async def test_unreadable_text_and_bad_mapping(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        endpoint = f"tournaments/{tournament_id}/kyykka/team_import/preview"
        for text, detail in (("", "import_empty"), ("Joukkueen nimi\n", "import_no_rows")):
            response = await send_auth_request(
                HTTPMethod.POST, endpoint, auth_context, json={"text": text}
            )
            assert response == {"detail": detail}

        response = await send_auth_request(
            HTTPMethod.POST,
            endpoint,
            auth_context,
            json={"text": GENERAL, "mapping": {"team_name_columns": [2, 3]}},
        )
        assert response == {"detail": "import_invalid_mapping"}

        # No recognizable team name column: the admin picks the columns by hand.
        response = await send_auth_request(
            HTTPMethod.POST, endpoint, auth_context, json={"text": "Nimi\tPuh\nAlfa\t040\n"}
        )
        assert response["data"]["mapping"] is None
        assert response["data"]["candidates"] == []


@pytest.mark.asyncio(loop_scope="session")
async def test_import_requires_admin(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        await add_teams(tournament_id, ["Alfa"])
        pin = (await generate_pins(auth_context, tournament_id))["Alfa"]
        await set_status(auth_context, tournament_id, "running")
        _, login = await team_login(tournament_id, pin)
        team_token = login["data"]["access_token"]

        base = f"tournaments/{tournament_id}/kyykka/team_import"
        body = {"text": GENERAL, "mapping": {"team_name_columns": [2]}, "selected": ["2-1"]}
        for token in (None, team_token):
            assert (await request("POST", f"{base}/preview", token, json={"text": GENERAL}))[
                0
            ] == 401
            assert (await request("POST", base, token, json=body))[0] == 401
        assert [row[0] for row in await team_rows(tournament_id)] == ["Alfa"]


@pytest.mark.asyncio(loop_scope="session")
async def test_admin_can_correct_rows(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    # Two teams picked the same short name, and one row has no team name.
    text = GENERAL.replace("\tPP\t", "\tKM\t")
    edits = {"3-1": {"short_name": "PUU"}, "4-1": {"name": " Nimetön joukkue "}}
    async with created_tournament(auth_context, **SMALL) as (tournament_id, _):
        data = await preview(auth_context, tournament_id, text)
        assert data["candidates"][1]["status"] == "duplicate"

        response = await send_auth_request(
            HTTPMethod.POST,
            f"tournaments/{tournament_id}/kyykka/team_import/preview",
            auth_context,
            json={"text": text, "edits": edits},
        )
        corrected = response["data"]["candidates"]
        assert [c["status"] for c in corrected] == ["ok", "warning", "warning"]

        response = await do_import(
            auth_context,
            tournament_id,
            data,
            text=text,
            selected=["2-1", "3-1", "4-1"],
            edits=edits,
        )
        assert "data" in response, response
        assert [(name, short) for name, short, _, _ in await team_rows(tournament_id)] == [
            ("Karttumiehet", "KM"),
            ("Puuhapetet", "PUU"),
            ("Nimetön joukkue", None),
        ]
