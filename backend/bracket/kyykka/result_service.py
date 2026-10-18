"""The result state machine (spec section 5) with audit logging.

    scheduled -> awaiting_confirmation (home submits; home may correct until the away team answers)
    awaiting_confirmation -> final (away confirms the version it saw)
    awaiting_confirmation -> disputed (away disputes; locked from both teams)
    any -> final (admin sets the result)

Every transition runs in a transaction holding a row lock on kyykka_match. When a result becomes
final, the outcome is written to Bracket's match, which updates the standings and moves the
winner forward in the playoff tree.
"""

import json
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel
from starlette import status

from bracket.database import database
from bracket.kyykka.results import (
    ExtraRound,
    InvalidResult,
    KyykkaResult,
    MatchKind,
    ResultState,
    bracket_scores,
    outcome,
    validate_result,
)
from bracket.logic.ranking.calculation import recalculate_ranking_for_stage_item
from bracket.logic.ranking.elimination import update_inputs_in_subsequent_elimination_rounds
from bracket.models.db.stage_item import StageType
from bracket.sql.stage_items import get_stage_item
from bracket.utils.id_types import MatchId, RoundId, StageItemId, TeamId, TournamentId

ADMIN = "admin"
TEAM = "team"


class MatchContext(BaseModel):
    tournament_id: TournamentId
    match_id: MatchId
    round_id: RoundId
    stage_item_id: StageItemId
    kind: MatchKind
    home_team_id: TeamId | None
    home_team_name: str | None
    away_team_id: TeamId | None
    away_team_name: str | None


class MatchResultStatus(BaseModel):
    state: ResultState
    version: int
    result: KyykkaResult | None
    dispute_comment: str | None


def match_kind(stage_item_type: str, round_id: int, last_round_id: int) -> MatchKind:
    """The series final is the last round of the playoff tree (spec section 3.5)."""
    if stage_item_type == StageType.ROUND_ROBIN.value:
        return MatchKind.GROUP
    return MatchKind.FINAL if round_id == last_round_id else MatchKind.PLAYOFF


async def get_match_context(tournament_id: TournamentId, match_id: MatchId) -> MatchContext:
    row = await database.fetch_one(
        """
        SELECT matches.id AS match_id, matches.round_id, rounds.stage_item_id,
               stage_items.type AS stage_item_type,
               (SELECT max(r2.id) FROM rounds r2 WHERE r2.stage_item_id = stage_items.id)
                   AS last_round_id,
               home_input.team_id AS home_team_id, home_team.name AS home_team_name,
               away_input.team_id AS away_team_id, away_team.name AS away_team_name
        FROM matches
        JOIN rounds ON rounds.id = matches.round_id
        JOIN stage_items ON stage_items.id = rounds.stage_item_id
        JOIN stages ON stages.id = stage_items.stage_id
        LEFT JOIN stage_item_inputs home_input ON home_input.id = matches.stage_item_input1_id
        LEFT JOIN teams home_team ON home_team.id = home_input.team_id
        LEFT JOIN stage_item_inputs away_input ON away_input.id = matches.stage_item_input2_id
        LEFT JOIN teams away_team ON away_team.id = away_input.team_id
        WHERE matches.id = :match_id AND stages.tournament_id = :tournament_id
        """,
        values={"match_id": match_id, "tournament_id": tournament_id},
    )
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Could not find match with id {match_id}")
    return MatchContext(
        tournament_id=tournament_id,
        match_id=row["match_id"],
        round_id=row["round_id"],
        stage_item_id=row["stage_item_id"],
        kind=match_kind(row["stage_item_type"], row["round_id"], row["last_round_id"]),
        home_team_id=row["home_team_id"],
        home_team_name=row["home_team_name"],
        away_team_id=row["away_team_id"],
        away_team_name=row["away_team_name"],
    )


async def _lock_status(context: MatchContext) -> MatchResultStatus:
    """Create the Kyykkä row if needed and lock it for the rest of the transaction."""
    await database.execute(
        """
        INSERT INTO kyykka_match (match_id, tournament_id) VALUES (:match_id, :tournament_id)
        ON CONFLICT (match_id) DO NOTHING
        """,
        values={"match_id": context.match_id, "tournament_id": context.tournament_id},
    )
    row = await database.fetch_one(
        "SELECT * FROM kyykka_match WHERE match_id = :match_id FOR UPDATE",
        values={"match_id": context.match_id},
    )
    assert row is not None
    return await _status_from_row(row)


async def _status_from_row(row: Any) -> MatchResultStatus:
    result = None
    if row["home_r1"] is not None:
        extra = await database.fetch_all(
            """
            SELECT home_points, away_points FROM kyykka_match_extra_round
            WHERE match_id = :match_id ORDER BY round_no
            """,
            values={"match_id": row["match_id"]},
        )
        result = KyykkaResult(
            home_r1=row["home_r1"],
            home_r2=row["home_r2"],
            away_r1=row["away_r1"],
            away_r2=row["away_r2"],
            tiebreak_home=row["tiebreak_home"],
            tiebreak_away=row["tiebreak_away"],
            extra_rounds=[ExtraRound.model_validate(dict(r._mapping)) for r in extra],
        )
    return MatchResultStatus(
        state=ResultState(row["result_state"]),
        version=row["version"],
        result=result,
        dispute_comment=row["dispute_comment"],
    )


async def get_result_statuses(tournament_id: TournamentId) -> dict[MatchId, MatchResultStatus]:
    rows = await database.fetch_all(
        "SELECT * FROM kyykka_match WHERE tournament_id = :tournament_id",
        values={"tournament_id": tournament_id},
    )
    return {row["match_id"]: await _status_from_row(row) for row in rows}


async def _write_result(
    match_id: MatchId, result: KyykkaResult, state: ResultState, dispute_comment: str | None
) -> None:
    await database.execute(
        """
        UPDATE kyykka_match
        SET home_r1 = :home_r1, home_r2 = :home_r2, away_r1 = :away_r1, away_r2 = :away_r2,
            tiebreak_home = :tiebreak_home, tiebreak_away = :tiebreak_away,
            result_state = :state, version = version + 1, dispute_comment = :dispute_comment,
            updated = now()
        WHERE match_id = :match_id
        """,
        values={
            "match_id": match_id,
            "state": state.value,
            "dispute_comment": dispute_comment,
            **result.model_dump(exclude={"extra_rounds"}),
        },
    )
    await database.execute(
        "DELETE FROM kyykka_match_extra_round WHERE match_id = :match_id",
        values={"match_id": match_id},
    )
    for round_no, extra in enumerate(result.extra_rounds, start=3):
        await database.execute(
            """
            INSERT INTO kyykka_match_extra_round (match_id, round_no, home_points, away_points)
            VALUES (:match_id, :round_no, :home_points, :away_points)
            """,
            values={"match_id": match_id, "round_no": round_no, **extra.model_dump()},
        )


async def _set_state(
    match_id: MatchId, state: ResultState, dispute_comment: str | None = None
) -> None:
    await database.execute(
        """
        UPDATE kyykka_match SET result_state = :state, dispute_comment = :dispute_comment,
            updated = now()
        WHERE match_id = :match_id
        """,
        values={"match_id": match_id, "state": state.value, "dispute_comment": dispute_comment},
    )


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


async def _apply_to_bracket(context: MatchContext, result: KyykkaResult) -> None:
    """Write the final outcome to Bracket: standings and playoff progression follow it."""
    home_score, away_score = bracket_scores(outcome(result, context.kind))
    await database.execute(
        """
        UPDATE matches SET stage_item_input1_score = :home, stage_item_input2_score = :away
        WHERE id = :match_id
        """,
        values={"home": home_score, "away": away_score, "match_id": context.match_id},
    )
    stage_item = await get_stage_item(context.tournament_id, context.stage_item_id)
    await recalculate_ranking_for_stage_item(context.tournament_id, stage_item)
    if context.kind is not MatchKind.GROUP:
        await update_inputs_in_subsequent_elimination_rounds(
            context.round_id, stage_item, {context.match_id}
        )


def _check_valid(result: KyykkaResult, kind: MatchKind) -> None:
    try:
        validate_result(result, kind)
    except InvalidResult as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc


def _require_both_teams(context: MatchContext) -> None:
    if context.home_team_id is None or context.away_team_id is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Both teams of the match are not known yet")


async def _record_submission(
    context: MatchContext,
    actor_type: str,
    team_id: TeamId | None,
    kind: str,
    idempotency_key: str | None,
    result: KyykkaResult,
) -> None:
    await database.execute(
        """
        INSERT INTO kyykka_result_submission
            (match_id, actor_type, team_id, kind, idempotency_key, payload)
        VALUES (:match_id, :actor_type, :team_id, :kind, :idempotency_key, CAST(:payload AS JSONB))
        """,
        values={
            "match_id": context.match_id,
            "actor_type": actor_type,
            "team_id": team_id,
            "kind": kind,
            "idempotency_key": idempotency_key,
            "payload": result.model_dump_json(),
        },
    )


async def submit_result(
    context: MatchContext, team_id: TeamId, result: KyykkaResult, idempotency_key: str
) -> MatchResultStatus:
    """The home team submits or corrects the result (spec section 5, locking rules)."""
    if team_id != context.home_team_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the home team submits the result")
    _require_both_teams(context)
    _check_valid(result, context.kind)

    async with database.transaction():
        before = await _lock_status(context)
        repeated = await database.fetch_val(
            """
            SELECT 1 FROM kyykka_result_submission
            WHERE match_id = :match_id AND idempotency_key = :key
            """,
            values={"match_id": context.match_id, "key": idempotency_key},
        )
        if repeated:
            return before  # A retry of a submission that was already stored.
        if before.state not in (ResultState.SCHEDULED, ResultState.AWAITING_CONFIRMATION):
            raise HTTPException(status.HTTP_409_CONFLICT, "The result is locked")

        correction = before.state is ResultState.AWAITING_CONFIRMATION
        await _write_result(context.match_id, result, ResultState.AWAITING_CONFIRMATION, None)
        await _record_submission(
            context,
            TEAM,
            team_id,
            "correction" if correction else "initial",
            idempotency_key,
            result,
        )
        after = await _lock_status(context)
        await write_audit(
            context.tournament_id,
            context.match_id,
            TEAM,
            team_id,
            "result_corrected" if correction else "result_submitted",
            before,
            after,
        )
        return after


async def _away_answer(
    context: MatchContext, team_id: TeamId, version: int
) -> tuple[MatchResultStatus, bool]:
    """Lock the row and check the away team may answer. Returns (status, already_done)."""
    if team_id != context.away_team_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the away team answers the result")
    current = await _lock_status(context)
    if current.state is ResultState.SCHEDULED:
        raise HTTPException(status.HTTP_409_CONFLICT, "No result has been submitted yet")
    if current.version != version:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "The result has changed, check the new result"
        )
    return current, current.state is not ResultState.AWAITING_CONFIRMATION


async def confirm_result(context: MatchContext, team_id: TeamId, version: int) -> MatchResultStatus:
    async with database.transaction():
        before, answered = await _away_answer(context, team_id, version)
        if answered:
            if before.state is ResultState.FINAL:
                return before  # A retry of a confirmation that was already stored.
            raise HTTPException(status.HTTP_409_CONFLICT, "The result is locked")
        assert before.result is not None
        await _set_state(context.match_id, ResultState.FINAL)
        await _apply_to_bracket(context, before.result)
        after = await _lock_status(context)
        await write_audit(
            context.tournament_id,
            context.match_id,
            TEAM,
            team_id,
            "result_confirmed",
            before,
            after,
        )
        return after


async def dispute_result(
    context: MatchContext, team_id: TeamId, version: int, comment: str
) -> MatchResultStatus:
    async with database.transaction():
        before, answered = await _away_answer(context, team_id, version)
        if answered:
            if before.state is ResultState.DISPUTED:
                return before  # A retry of a dispute that was already stored.
            raise HTTPException(status.HTTP_409_CONFLICT, "The result is locked")
        await _set_state(context.match_id, ResultState.DISPUTED, comment.strip() or None)
        after = await _lock_status(context)
        await write_audit(
            context.tournament_id, context.match_id, TEAM, team_id, "result_disputed", before, after
        )
        return after


async def admin_set_result(context: MatchContext, result: KyykkaResult) -> MatchResultStatus:
    """The admin sets the final result in any state, e.g. to resolve a dispute."""
    _require_both_teams(context)
    _check_valid(result, context.kind)
    async with database.transaction():
        before = await _lock_status(context)
        await _write_result(context.match_id, result, ResultState.FINAL, before.dispute_comment)
        await _record_submission(context, ADMIN, None, "admin", None, result)
        await _apply_to_bracket(context, result)
        after = await _lock_status(context)
        await write_audit(
            context.tournament_id,
            context.match_id,
            ADMIN,
            None,
            "result_set_by_admin",
            before,
            after,
        )
        return after


async def discard_results_of_stage_items(
    tournament_id: TournamentId, stage_item_ids: list[StageItemId]
) -> None:
    """Going back a stage clears Bracket's scores; clear the Kyykkä results of those matches too."""
    rows = await database.fetch_all(
        """
        SELECT kyykka_match.match_id FROM kyykka_match
        JOIN matches ON matches.id = kyykka_match.match_id
        JOIN rounds ON rounds.id = matches.round_id
        WHERE rounds.stage_item_id = ANY(:stage_item_ids)
            AND kyykka_match.tournament_id = :tournament_id
            AND kyykka_match.result_state <> 'scheduled'
        """,
        values={"stage_item_ids": stage_item_ids, "tournament_id": tournament_id},
    )
    for row in rows:
        match_id = row["match_id"]
        before = await _status_from_row(
            await database.fetch_one(
                "SELECT * FROM kyykka_match WHERE match_id = :match_id",
                values={"match_id": match_id},
            )
        )
        await database.execute(
            """
            UPDATE kyykka_match
            SET result_state = 'scheduled', home_r1 = NULL, home_r2 = NULL, away_r1 = NULL,
                away_r2 = NULL, tiebreak_home = NULL, tiebreak_away = NULL,
                dispute_comment = NULL, version = version + 1, updated = now()
            WHERE match_id = :match_id
            """,
            values={"match_id": match_id},
        )
        await database.execute(
            "DELETE FROM kyykka_match_extra_round WHERE match_id = :match_id",
            values={"match_id": match_id},
        )
        await write_audit(
            tournament_id, match_id, ADMIN, None, "result_discarded_by_stage_change", before, None
        )
