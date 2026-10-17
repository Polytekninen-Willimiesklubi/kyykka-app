import pytest

from bracket.logic.scheduling.builder import build_matches_for_stage_item
from bracket.models.db.match import MatchBody
from bracket.models.db.stage_item import StageItemWithInputsCreate, StageType
from bracket.models.db.stage_item_inputs import StageItemInputCreateBodyFinal
from bracket.sql.matches import sql_update_match
from bracket.sql.shared import sql_delete_stage_item_with_foreign_keys
from bracket.sql.stage_items import sql_create_stage_item_with_inputs
from bracket.sql.stages import get_full_tournament_details
from bracket.utils.dummy_records import DUMMY_STAGE1, DUMMY_STAGE2, DUMMY_TEAM1
from bracket.utils.http import HTTPMethod
from tests.integration_tests.api.shared import SUCCESS_RESPONSE, send_tournament_request
from tests.integration_tests.models import AuthContext
from tests.integration_tests.sql import inserted_stage, inserted_team


@pytest.mark.asyncio(loop_scope="session")
async def test_going_back_requires_confirmation_when_results_exist(
    startup_and_shutdown_uvicorn_server: None, auth_context: AuthContext
) -> None:
    tournament_id = auth_context.tournament.id
    async with (
        inserted_stage(
            DUMMY_STAGE1.model_copy(update={"tournament_id": tournament_id, "is_active": False})
        ),
        inserted_stage(
            DUMMY_STAGE2.model_copy(update={"tournament_id": tournament_id, "is_active": True})
        ) as playoff_stage,
        inserted_team(DUMMY_TEAM1.model_copy(update={"tournament_id": tournament_id})) as team1,
        inserted_team(DUMMY_TEAM1.model_copy(update={"tournament_id": tournament_id})) as team2,
    ):
        stage_item = await sql_create_stage_item_with_inputs(
            tournament_id,
            StageItemWithInputsCreate(
                stage_id=playoff_stage.id,
                name="Final",
                team_count=2,
                type=StageType.ROUND_ROBIN,
                inputs=[
                    StageItemInputCreateBodyFinal(slot=1, team_id=team1.id),
                    StageItemInputCreateBodyFinal(slot=2, team_id=team2.id),
                ],
            ),
        )
        try:
            await build_matches_for_stage_item(stage_item, tournament_id)
            stages = await get_full_tournament_details(tournament_id)
            playoff = next(s for s in stages if s.id == playoff_stage.id)
            match = playoff.stage_items[0].rounds[0].matches[0]
            await sql_update_match(
                match.id,
                MatchBody(**match.model_copy(update={"stage_item_input1_score": 30}).model_dump()),
                auth_context.tournament,
            )

            async def playoff_score() -> int:
                stages = await get_full_tournament_details(tournament_id)
                stage = next(s for s in stages if s.id == playoff_stage.id)
                return stage.stage_items[0].rounds[0].matches[0].stage_item_input1_score

            response = await send_tournament_request(
                HTTPMethod.POST, "stages/activate", auth_context, json={"direction": "previous"}
            )
            assert response == {
                "detail": "Going back would discard 1 recorded match results. "
                "Confirm with `confirm_discard_results`."
            }
            assert await playoff_score() == 30

            response = await send_tournament_request(
                HTTPMethod.POST,
                "stages/activate",
                auth_context,
                json={"direction": "previous", "confirm_discard_results": True},
            )
            assert response == SUCCESS_RESPONSE
            assert await playoff_score() == 0

            # Back on the playoff stage without results, no confirmation is needed.
            response = await send_tournament_request(
                HTTPMethod.POST, "stages/activate", auth_context, json={"direction": "next"}
            )
            assert response == SUCCESS_RESPONSE
            response = await send_tournament_request(
                HTTPMethod.POST, "stages/activate", auth_context, json={"direction": "previous"}
            )
            assert response == SUCCESS_RESPONSE
        finally:
            await sql_delete_stage_item_with_foreign_keys(stage_item.id)
