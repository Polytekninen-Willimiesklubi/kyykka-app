"""Admin routes of the timetable."""

from fastapi import APIRouter, Depends
from heliclockter import datetime_utc
from pydantic import BaseModel

from bracket.config import config
from bracket.kyykka.timetable import Timetable, get_timetable, move_match, swap_matches
from bracket.models.db.tournament import Tournament
from bracket.models.db.user import UserPublic
from bracket.routes.auth import user_authenticated_for_tournament
from bracket.routes.models import DataResponse, SuccessResponse
from bracket.routes.util import disallow_archived_tournament
from bracket.utils.id_types import CourtId, MatchId, TournamentId

router = APIRouter(prefix=config.api_prefix)


class MoveBody(BaseModel):
    match_id: MatchId
    court_id: CourtId
    start_time: datetime_utc


class SwapBody(BaseModel):
    first_match_id: MatchId
    second_match_id: MatchId


@router.get("/tournaments/{tournament_id}/kyykka/timetable", response_model=DataResponse[Timetable])
async def timetable(
    tournament_id: TournamentId,
    _: UserPublic = Depends(user_authenticated_for_tournament),
) -> DataResponse[Timetable]:
    return DataResponse(data=await get_timetable(tournament_id))


@router.post("/tournaments/{tournament_id}/kyykka/timetable/move", response_model=SuccessResponse)
async def move(
    tournament_id: TournamentId,
    body: MoveBody,
    _: UserPublic = Depends(user_authenticated_for_tournament),
    __: Tournament = Depends(disallow_archived_tournament),
) -> SuccessResponse:
    await move_match(tournament_id, body.match_id, body.court_id, body.start_time)
    return SuccessResponse()


@router.post("/tournaments/{tournament_id}/kyykka/timetable/swap", response_model=SuccessResponse)
async def swap(
    tournament_id: TournamentId,
    body: SwapBody,
    _: UserPublic = Depends(user_authenticated_for_tournament),
    __: Tournament = Depends(disallow_archived_tournament),
) -> SuccessResponse:
    await swap_matches(tournament_id, body.first_match_id, body.second_match_id)
    return SuccessResponse()
