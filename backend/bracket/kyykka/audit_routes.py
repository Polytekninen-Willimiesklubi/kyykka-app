"""Reading the audit log: a tournament's history and a single match's history for the admin."""

import json
from typing import Any

from fastapi import APIRouter, Depends
from heliclockter import datetime_utc
from pydantic import BaseModel

from bracket.config import config
from bracket.database import database
from bracket.models.db.user import UserPublic
from bracket.routes.auth import user_authenticated_for_tournament
from bracket.routes.models import DataResponse
from bracket.utils.id_types import MatchId, TournamentId

router = APIRouter(prefix=config.api_prefix)

MAX_ENTRIES = 1000


class AuditEntry(BaseModel):
    id: int
    created: datetime_utc
    actor_type: str
    # Team name for team actions; None for the admin (the shared account).
    actor_name: str | None
    action: str
    match_id: MatchId | None
    # Current teams and group or playoff of the match, e.g. "Alfa – Beta · Lohko A"
    # (None for tournament-level entries).
    match_label: str | None
    before: Any
    after: Any


@router.get(
    "/tournaments/{tournament_id}/kyykka/audit", response_model=DataResponse[list[AuditEntry]]
)
async def get_audit_log(
    tournament_id: TournamentId,
    match_id: MatchId | None = None,
    _: UserPublic = Depends(user_authenticated_for_tournament),
) -> DataResponse[list[AuditEntry]]:
    """Newest first. With `match_id`, only that match (its full result history)."""
    rows = await database.fetch_all(
        """
        SELECT log.id, log.created, log.actor_type, actor_team.name AS actor_name, log.action,
               log.match_id, log.before, log.after,
               CASE WHEN log.match_id IS NULL THEN NULL
                    ELSE coalesce(home_team.name, '?') || ' – ' || coalesce(away_team.name, '?')
                         || coalesce(' · ' || stage_items.name, '')
               END AS match_label
        FROM kyykka_audit_log log
        LEFT JOIN teams actor_team
            ON log.actor_type = 'team' AND actor_team.id = log.actor_id
        LEFT JOIN matches ON matches.id = log.match_id
        LEFT JOIN rounds ON rounds.id = matches.round_id
        LEFT JOIN stage_items ON stage_items.id = rounds.stage_item_id
        LEFT JOIN stage_item_inputs home_input ON home_input.id = matches.stage_item_input1_id
        LEFT JOIN teams home_team ON home_team.id = home_input.team_id
        LEFT JOIN stage_item_inputs away_input ON away_input.id = matches.stage_item_input2_id
        LEFT JOIN teams away_team ON away_team.id = away_input.team_id
        WHERE log.tournament_id = :tournament_id
            AND (CAST(:match_id AS BIGINT) IS NULL OR log.match_id = :match_id)
        ORDER BY log.id DESC
        LIMIT :limit
        """,
        values={"tournament_id": tournament_id, "match_id": match_id, "limit": MAX_ENTRIES},
    )
    return DataResponse(data=[_entry(dict(row._mapping)) for row in rows])


def _entry(row: dict[str, Any]) -> AuditEntry:
    # The database driver returns JSONB columns as text.
    for key in ("before", "after"):
        if isinstance(row[key], str):
            row[key] = json.loads(row[key])
    return AuditEntry.model_validate(row)
