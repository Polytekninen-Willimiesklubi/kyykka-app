"""Guards on Bracket's own routes in Kyykkä tournaments."""

from fastapi import HTTPException
from starlette import status

from bracket.database import database
from bracket.models.db.match import Match, MatchBody
from bracket.utils.id_types import TournamentId


async def is_kyykka_tournament(tournament_id: TournamentId) -> bool:
    return bool(
        await database.fetch_val(
            "SELECT 1 FROM kyykka_tournament_config WHERE tournament_id = :tournament_id",
            values={"tournament_id": tournament_id},
        )
    )


async def ensure_scores_unchanged_in_kyykka_tournament(
    tournament_id: TournamentId, match: Match, body: MatchBody
) -> None:
    """
    Results of Kyykkä tournaments go through the Kyykkä result flow (state machine and audit log),
    so Bracket's own match form may change the court and timing but not the scores.
    """
    scores_changed = (
        body.stage_item_input1_score != match.stage_item_input1_score
        or body.stage_item_input2_score != match.stage_item_input2_score
    )
    if scores_changed and await is_kyykka_tournament(tournament_id):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Results of Kyykkä tournaments are entered with the Kyykkä result form",
        )
