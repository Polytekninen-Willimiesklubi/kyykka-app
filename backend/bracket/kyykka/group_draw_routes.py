"""Admin routes for placing teams into the groups."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from bracket.config import config
from bracket.kyykka.group_draw import GroupDraw, draw_groups, get_group_draw, swap_slots
from bracket.models.db.tournament import Tournament
from bracket.models.db.user import UserPublic
from bracket.routes.auth import user_authenticated_for_tournament
from bracket.routes.models import DataResponse, SuccessResponse
from bracket.routes.util import disallow_archived_tournament
from bracket.utils.id_types import StageItemInputId, TournamentId

router = APIRouter(prefix=config.api_prefix)


class SwapBody(BaseModel):
    first_input_id: StageItemInputId
    second_input_id: StageItemInputId


@router.get("/tournaments/{tournament_id}/kyykka/groups", response_model=DataResponse[GroupDraw])
async def get_groups(
    tournament_id: TournamentId,
    _: UserPublic = Depends(user_authenticated_for_tournament),
) -> DataResponse[GroupDraw]:
    return DataResponse(data=await get_group_draw(tournament_id))


@router.post("/tournaments/{tournament_id}/kyykka/groups/draw", response_model=SuccessResponse)
async def draw(
    tournament_id: TournamentId,
    _: UserPublic = Depends(user_authenticated_for_tournament),
    __: Tournament = Depends(disallow_archived_tournament),
) -> SuccessResponse:
    await draw_groups(tournament_id)
    return SuccessResponse()


@router.post("/tournaments/{tournament_id}/kyykka/groups/swap", response_model=SuccessResponse)
async def swap(
    tournament_id: TournamentId,
    body: SwapBody,
    _: UserPublic = Depends(user_authenticated_for_tournament),
    __: Tournament = Depends(disallow_archived_tournament),
) -> SuccessResponse:
    await swap_slots(tournament_id, body.first_input_id, body.second_input_id)
    return SuccessResponse()
