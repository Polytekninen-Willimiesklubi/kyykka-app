"""Public results board (spec section 10): standings, every match and the playoff tree.

Shown without logging in, also on an info screen at the event. Only final results are shown;
a result waiting for confirmation or under dispute is not public yet. Team names, fields and
times are public anyway; captains, phone numbers and PINs are never part of the board.
"""

from typing import Literal

from fastapi import HTTPException
from heliclockter import datetime_utc
from pydantic import BaseModel
from starlette import status

from bracket.database import database
from bracket.kyykka.result_service import MatchResultStatus, get_result_statuses, match_kind
from bracket.kyykka.results import MatchKind, ResultState, outcome
from bracket.kyykka.standings_service import GroupStandingView, get_group_standings
from bracket.kyykka.team_profile import get_short_names
from bracket.models.db.match import MatchWithDetails, MatchWithDetailsDefinitive
from bracket.models.db.stage_item import StageType
from bracket.models.db.stage_item_inputs import (
    StageItemInput,
    StageItemInputFinal,
    StageItemInputTentative,
)
from bracket.sql.stages import get_full_tournament_details
from bracket.utils.id_types import MatchId, StageItemId, TeamId, TournamentId


class BoardSide(BaseModel):
    team_name: str | None
    # A team that would advance from a group that is not complete yet: shown faded.
    projected: bool = False
    # Where the team comes from in the playoff tree: "Lohko A, 1." or the winner of a match.
    group_name: str | None = None
    group_position: int | None = None
    from_match_id: MatchId | None = None


class BoardMatch(BaseModel):
    match_id: MatchId
    court_name: str | None
    # None: TBA (no field assigned yet).
    start_time: datetime_utc | None
    home: BoardSide
    away: BoardSide
    # Only for a final result: game points (with extra rounds), and the winner.
    home_points: int | None = None
    away_points: int | None = None
    winner: Literal["home", "away", "draw"] | None = None
    decided_by_tiebreak: bool = False


class BoardGroup(BaseModel):
    standing: GroupStandingView
    matches: list[BoardMatch]


class BoardRound(BaseModel):
    matches: list[BoardMatch]


class Board(BaseModel):
    tournament_name: str
    groups: list[BoardGroup]
    playoff_rounds: list[BoardRound]


def _result(
    match: BoardMatch, result_status: MatchResultStatus | None, kind: MatchKind
) -> BoardMatch:
    if (
        result_status is None
        or result_status.state != ResultState.FINAL
        or result_status.result is None
    ):
        return match
    result = result_status.result
    match.home_points = result.home_total()
    match.away_points = result.away_total()
    match.winner = outcome(result, kind)
    match.decided_by_tiebreak = kind is MatchKind.PLAYOFF and match.home_points == match.away_points
    return match


def _side(
    stage_item_input: StageItemInput | None,
    from_match_id: MatchId | None,
    groups: dict[StageItemId, GroupStandingView],
    short_names: dict[TeamId, str],
) -> BoardSide:
    if isinstance(stage_item_input, StageItemInputFinal):
        team = stage_item_input.team
        side = BoardSide(team_name=short_names.get(team.id, team.name))
    else:
        side = BoardSide(team_name=None, from_match_id=from_match_id)
    source_group = (
        stage_item_input.winner_from_stage_item_id
        if isinstance(stage_item_input, (StageItemInputFinal, StageItemInputTentative))
        else None
    )
    if stage_item_input is None or source_group is None or source_group not in groups:
        return side

    group = groups[source_group]
    side.group_name = group.name
    side.group_position = stage_item_input.winner_position
    if isinstance(stage_item_input, StageItemInputTentative):
        position = stage_item_input.winner_position - 1
        played = any(row.played > 0 for row in group.rows)
        # Before the first result the order is just the slot order, so nothing is shown.
        if played and position < len(group.rows):
            row = group.rows[position]
            side.team_name = short_names.get(row.team_id, row.team_name)
            side.projected = group.status != "complete"
    return side


async def get_board(tournament_id: TournamentId) -> Board:
    tournament = await database.fetch_one(
        """
        SELECT tournaments.name FROM tournaments
        JOIN kyykka_tournament_config config ON config.tournament_id = tournaments.id
        WHERE tournaments.id = :tournament_id AND config.status IN ('running', 'finished')
        """,
        values={"tournament_id": tournament_id},
    )
    if tournament is None:
        # Draft tournaments are not public (spec section 1.2).
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Series not found")

    standings = await get_group_standings(tournament_id)
    standings_by_id = {group.stage_item_id: group for group in standings}
    statuses = await get_result_statuses(tournament_id)
    short_names = await get_short_names(tournament_id)
    group_matches: dict[StageItemId, list[BoardMatch]] = {}
    playoff_rounds: list[BoardRound] = []

    for stage in await get_full_tournament_details(tournament_id, no_draft_rounds=True):
        for stage_item in stage.stage_items:
            last_round_id = max((r.id for r in stage_item.rounds), default=0)
            for round_ in stage_item.rounds:
                kind = match_kind(stage_item.type.value, round_.id, last_round_id)
                matches = [
                    _result(
                        _board_match(match, standings_by_id, short_names),
                        statuses.get(match.id),
                        kind,
                    )
                    for match in sorted(round_.matches, key=lambda m: m.id)
                ]
                if stage_item.type is StageType.ROUND_ROBIN:
                    group_matches.setdefault(stage_item.id, []).extend(matches)
                else:
                    playoff_rounds.append(BoardRound(matches=matches))

    def schedule_order(match: BoardMatch) -> tuple[bool, datetime_utc, int]:
        return match.start_time is None, match.start_time or datetime_utc.now(), match.match_id

    return Board(
        tournament_name=tournament["name"],
        groups=[
            BoardGroup(
                standing=group,
                matches=sorted(group_matches.get(group.stage_item_id, []), key=schedule_order),
            )
            for group in standings
        ],
        playoff_rounds=playoff_rounds,
    )


def _board_match(
    match: MatchWithDetails | MatchWithDetailsDefinitive,
    groups: dict[StageItemId, GroupStandingView],
    short_names: dict[TeamId, str],
) -> BoardMatch:
    return BoardMatch(
        match_id=match.id,
        court_name=match.court.name if match.court is not None else None,
        start_time=match.start_time if match.court is not None else None,
        home=_side(
            match.stage_item_input1,
            match.stage_item_input1_winner_from_match_id,
            groups,
            short_names,
        ),
        away=_side(
            match.stage_item_input2,
            match.stage_item_input2_winner_from_match_id,
            groups,
            short_names,
        ),
    )
