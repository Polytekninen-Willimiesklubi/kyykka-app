from typing import Any

import pytest
from heliclockter import datetime_utc, timedelta

from bracket.database import database
from bracket.utils.http import HTTPMethod
from bracket.utils.id_types import TournamentId
from bracket.utils.types import JsonDict
from tests.integration_tests.api.kyykka_shared import created_tournament
from tests.integration_tests.api.shared import (
    SUCCESS_RESPONSE,
    send_auth_request,
    send_tournament_request,
)
from tests.integration_tests.models import AuthContext


async def timetable(auth_context: AuthContext, tournament_id: TournamentId) -> Any:
    response = await send_auth_request(
        HTTPMethod.GET, f"tournaments/{tournament_id}/kyykka/timetable", auth_context
    )
    assert "data" in response, response
    return response["data"]


async def post(
    auth_context: AuthContext, tournament_id: TournamentId, action: str, body: JsonDict
) -> JsonDict:
    return await send_auth_request(
        HTTPMethod.POST,
        f"tournaments/{tournament_id}/kyykka/timetable/{action}",
        auth_context,
        json=body,
    )


def spot(data: Any, match_id: int) -> tuple[int, datetime_utc]:
    match = next(m for m in data["matches"] if m["id"] == match_id)
    return match["court_id"], datetime_utc.fromisoformat(match["start_time"])


@pytest.mark.asyncio(loop_scope="session")
async def test_move_swap_and_keep_times(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(
        auth_context, team_count=6, group_count=2, playoff_qualifiers=2, field_count=2
    ) as (tournament_id, _):
        context = auth_context.model_copy(
            update={"tournament": auth_context.tournament.model_copy(update={"id": tournament_id})}
        )
        await send_tournament_request(HTTPMethod.POST, "schedule_matches", context)
        data = await timetable(auth_context, tournament_id)
        assert data["warnings"] == []
        assert len(data["matches"]) == 7
        first, second = data["matches"][0], data["matches"][1]

        court, start = spot(data, first["id"])
        later = start + timedelta(hours=5)
        body = {"match_id": first["id"], "court_id": court, "start_time": later.isoformat()}
        assert await post(auth_context, tournament_id, "move", body) == SUCCESS_RESPONSE
        moved = await timetable(auth_context, tournament_id)
        assert spot(moved, first["id"]) == (court, later)
        # Nothing else moved, and the final now starts before the group stage has ended.
        assert spot(moved, second["id"]) == spot(data, second["id"])
        assert [w["type"] for w in moved["warnings"]] == ["phase_too_early"]

        swap = {"first_match_id": first["id"], "second_match_id": second["id"]}
        assert await post(auth_context, tournament_id, "swap", swap) == SUCCESS_RESPONSE
        swapped = await timetable(auth_context, tournament_id)
        assert spot(swapped, second["id"]) == (court, later)
        assert spot(swapped, first["id"]) == spot(data, second["id"])

        # Bracket's own drag and drop would recompute the times, so it is not allowed.
        response = await send_tournament_request(
            HTTPMethod.POST,
            f"matches/{first['id']}/reschedule",
            context,
            json={
                "old_court_id": court,
                "old_position": 0,
                "new_court_id": court,
                "new_position": 1,
            },
        )
        assert response == {"detail": "Kyykkä matches are moved in the timetable"}

        await database.execute(
            """
            INSERT INTO kyykka_match (match_id, tournament_id, result_state)
            VALUES (:match_id, :tournament_id, 'final')
            """,
            values={"match_id": first["id"], "tournament_id": tournament_id},
        )
        played = {"detail": "timetable_match_played"}
        assert await post(auth_context, tournament_id, "move", body) == played
        assert await post(auth_context, tournament_id, "swap", swap) == played


@pytest.mark.asyncio(loop_scope="session")
async def test_shift_times_and_change_breaks(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(
        auth_context,
        team_count=6,
        group_count=2,
        playoff_qualifiers=2,
        field_count=2,
        group_to_playoff_break_min=60,
    ) as (tournament_id, _):
        context = auth_context.model_copy(
            update={"tournament": auth_context.tournament.model_copy(update={"id": tournament_id})}
        )
        await send_tournament_request(HTTPMethod.POST, "schedule_matches", context)
        data = await timetable(auth_context, tournament_id)
        by_time = sorted(data["matches"], key=lambda m: m["start_time"])
        first, later = by_time[0], by_time[2]
        court, start = spot(data, later["id"])

        # Ten minutes late from the second time slot on, on one field only.
        body = {"from_time": start.isoformat(), "minutes": 10, "court_id": court}
        assert await post(auth_context, tournament_id, "shift", body) == SUCCESS_RESPONSE
        shifted = await timetable(auth_context, tournament_id)
        for match in data["matches"]:
            match_court, match_start = spot(data, match["id"])
            expected = timedelta(minutes=10 if match_court == court and match_start >= start else 0)
            assert spot(shifted, match["id"]) == (match_court, match_start + expected)
        assert spot(shifted, first["id"]) == spot(data, first["id"])

        # A longer break moves nothing, but warns about the final.
        response = await send_auth_request(
            HTTPMethod.PUT,
            f"tournaments/{tournament_id}/kyykka/timetable/breaks",
            auth_context,
            json={"group_to_playoff_break_min": 90, "playoff_round_break_min": 0},
        )
        assert response == SUCCESS_RESPONSE
        changed = await timetable(auth_context, tournament_id)
        assert changed["breaks"]["group_to_playoff_break_min"] == 90
        assert changed["matches"] == shifted["matches"]
        assert "phase_too_early" in [w["type"] for w in changed["warnings"]]
