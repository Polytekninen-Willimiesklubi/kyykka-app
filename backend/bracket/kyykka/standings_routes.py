"""Group standing routes (spec section 6): the admin's view and tie decisions, the team's view."""

import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from starlette import status

from bracket.config import config
from bracket.database import database
from bracket.kyykka.audit import ADMIN, write_audit
from bracket.kyykka.standings_service import GroupStandingView, get_group_standings
from bracket.kyykka.team_access import TeamSession, team_authenticated
from bracket.models.db.user import UserPublic
from bracket.routes.auth import user_authenticated_for_tournament
from bracket.routes.models import DataResponse, SuccessResponse
from bracket.utils.id_types import StageItemId, TeamId, TournamentId

router = APIRouter(prefix=config.api_prefix)


class TeamStandings(BaseModel):
    team_id: TeamId
    groups: list[GroupStandingView]


class TieDecisionBody(BaseModel):
    # The tied teams in the order the admin decided, best first.
    team_ids: list[TeamId] = Field(min_length=2, max_length=128)


@router.get(
    "/tournaments/{tournament_id}/kyykka/standings",
    response_model=DataResponse[list[GroupStandingView]],
)
async def get_standings(
    tournament_id: TournamentId,
    _: UserPublic = Depends(user_authenticated_for_tournament),
) -> DataResponse[list[GroupStandingView]]:
    return DataResponse(data=await get_group_standings(tournament_id))


@router.put(
    "/tournaments/{tournament_id}/kyykka/standings/{stage_item_id}/decision",
    response_model=SuccessResponse,
)
async def decide_tie(
    tournament_id: TournamentId,
    stage_item_id: StageItemId,
    body: TieDecisionBody,
    _: UserPublic = Depends(user_authenticated_for_tournament),
) -> SuccessResponse:
    """
    Order the teams of an unresolved tie (spec section 6). The system never draws lots.

    Allowed only for a tie that currently needs a decision, i.e. in a complete group.
    """
    async with database.transaction():
        # Serializes decisions and result changes of the same tournament.
        await database.execute(
            """
            SELECT 1 FROM kyykka_tournament_config
            WHERE tournament_id = :tournament_id FOR UPDATE
            """,
            values={"tournament_id": tournament_id},
        )
        group = next(
            (
                g
                for g in await get_group_standings(tournament_id)
                if g.stage_item_id == stage_item_id
            ),
            None,
        )
        if group is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Could not find group with id {stage_item_id}",
            )
        tie = next((t for t in group.ties_to_decide if set(t) == set(body.team_ids)), None)
        if tie is None or len(body.team_ids) != len(set(body.team_ids)):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="These teams are not in a tie that needs a decision",
            )
        await database.execute(
            """
            INSERT INTO kyykka_standing_override (tournament_id, stage_item_id, team_ids)
            VALUES (:tournament_id, :stage_item_id, :team_ids)
            """,
            values={
                "tournament_id": tournament_id,
                "stage_item_id": stage_item_id,
                "team_ids": json.dumps(body.team_ids),
            },
        )
        names = {row.team_id: row.team_name for row in group.rows}
        await write_audit(
            tournament_id,
            None,
            ADMIN,
            None,
            "standing_decided",
            None,
            {
                "stage_item_id": stage_item_id,
                "group_name": group.name,
                "team_names": [names[team_id] for team_id in body.team_ids],
            },
        )
    return SuccessResponse()


@router.get("/kyykka/team/standings", response_model=DataResponse[TeamStandings])
async def get_team_standings(
    session: TeamSession = Depends(team_authenticated),
) -> DataResponse[TeamStandings]:
    """All groups of the team's own series; standings are public information."""
    return DataResponse(
        data=TeamStandings(
            team_id=session.team_id, groups=await get_group_standings(session.tournament_id)
        )
    )
