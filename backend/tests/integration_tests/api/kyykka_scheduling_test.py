from collections import defaultdict

import pytest
from heliclockter import timedelta

from bracket.database import database
from bracket.models.db.match import MatchWithDetails, MatchWithDetailsDefinitive
from bracket.sql.stages import get_full_tournament_details
from bracket.utils.http import HTTPMethod
from bracket.utils.id_types import TournamentId
from bracket.utils.types import assert_some
from tests.integration_tests.api.kyykka_shared import created_tournament
from tests.integration_tests.api.shared import SUCCESS_RESPONSE, send_tournament_request
from tests.integration_tests.models import AuthContext

Match = MatchWithDetails | MatchWithDetailsDefinitive


async def stage_matches(tournament_id: TournamentId) -> tuple[list[Match], list[Match]]:
    group_stage, playoff_stage = await get_full_tournament_details(tournament_id)
    return (
        [m for i in group_stage.stage_items for r in i.rounds for m in r.matches],
        [m for i in playoff_stage.stage_items for r in i.rounds for m in r.matches],
    )


@pytest.mark.asyncio(loop_scope="session")
async def test_schedule_and_move_keep_the_breaks(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    async with created_tournament(
        auth_context,
        team_count=10,
        group_count=2,
        playoff_qualifiers=4,
        field_count=4,
        match_duration_min=30,
        group_to_playoff_break_min=60,
        playoff_round_break_min=15,
    ) as (tournament_id, _):
        context = auth_context.model_copy(
            update={"tournament": auth_context.tournament.model_copy(update={"id": tournament_id})}
        )
        response = await send_tournament_request(HTTPMethod.POST, "schedule_matches", context)
        assert response == SUCCESS_RESPONSE

        async def assert_schedule() -> list[Match]:
            group, playoff = await stage_matches(tournament_id)
            group_end = max(assert_some(m.start_time) for m in group) + timedelta(minutes=30)
            semifinals = sorted(playoff, key=lambda m: m.id)[:2]
            final = max(playoff, key=lambda m: m.id)
            assert min(assert_some(m.start_time) for m in semifinals) == group_end + timedelta(
                minutes=60
            )
            assert final.start_time == max(
                assert_some(m.start_time) for m in semifinals
            ) + timedelta(minutes=45)
            return group

        group = await assert_schedule()
        # Two groups of five on two fields each: 5 rounds of 2 matches per group.
        assert len({m.court_id for m in group}) == 4
        assert len({m.start_time for m in group}) == 5
        per_court = defaultdict(list)
        for match in group:
            per_court[assert_some(match.court_id)].append(match)

        first_court, second_court = sorted(per_court)[:2]
        moved = min(per_court[first_court], key=lambda m: assert_some(m.position_in_schedule))
        response = await send_tournament_request(
            HTTPMethod.POST,
            f"matches/{moved.id}/reschedule",
            context,
            json={
                "old_court_id": first_court,
                "old_position": moved.position_in_schedule,
                "new_court_id": second_court,
                "new_position": 2,
            },
        )
        assert response == SUCCESS_RESPONSE

        group = await assert_schedule()
        assert next(m for m in group if m.id == moved.id).court_id == second_court

        # Scheduling again only places the match without a time, after everything else.
        _, playoff = await stage_matches(tournament_id)
        final = max(playoff, key=lambda m: m.id)
        await database.execute(
            "UPDATE matches SET start_time = NULL, position_in_schedule = NULL, court_id = NULL "
            "WHERE id = :match_id",
            values={"match_id": final.id},
        )
        before = {m.id: (m.court_id, m.start_time) for m in group}
        response = await send_tournament_request(HTTPMethod.POST, "schedule_matches", context)
        assert response == SUCCESS_RESPONSE
        group, playoff = await stage_matches(tournament_id)
        assert {m.id: (m.court_id, m.start_time) for m in group} == before
        rescheduled = max(playoff, key=lambda m: m.id)
        assert assert_some(rescheduled.start_time) > max(
            assert_some(m.start_time) for m in playoff if m.id != final.id
        )
