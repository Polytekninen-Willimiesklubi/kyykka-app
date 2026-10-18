"""The append-only audit log (spec section 4): who did what and when, with before and after.

The actor is a team (PIN session) or "admin" (the shared organizer account); individual people
are not identified (CLAUDE.md).
"""

import json
from typing import Any

from pydantic import BaseModel

from bracket.database import database
from bracket.utils.id_types import MatchId, TournamentId

ADMIN = "admin"
TEAM = "team"


async def write_audit(
    tournament_id: TournamentId,
    match_id: MatchId | None,
    actor_type: str,
    actor_id: int | None,
    action: str,
    before: Any,
    after: Any,
) -> None:
    def to_json(value: Any) -> str | None:
        if value is None:
            return None
        if isinstance(value, BaseModel):
            value = value.model_dump(mode="json")
        return json.dumps(value)

    await database.execute(
        """
        INSERT INTO kyykka_audit_log
            (tournament_id, match_id, actor_type, actor_id, action, before, after)
        VALUES (:tournament_id, :match_id, :actor_type, :actor_id, :action,
                CAST(:before AS JSONB), CAST(:after AS JSONB))
        """,
        values={
            "tournament_id": tournament_id,
            "match_id": match_id,
            "actor_type": actor_type,
            "actor_id": actor_id,
            "action": action,
            "before": to_json(before),
            "after": to_json(after),
        },
    )
