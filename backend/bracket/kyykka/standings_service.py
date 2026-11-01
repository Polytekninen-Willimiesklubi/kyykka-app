"""Group standings from the database (spec section 6); the rules are in standings.py."""

import json

from fastapi import HTTPException
from pydantic import BaseModel
from starlette import status

from bracket.database import database
from bracket.kyykka.standings import (
    GroupMatch,
    GroupStatus,
    StandingRow,
    group_standing,
)
from bracket.utils.id_types import StageItemId, TeamId, TournamentId


class StandingRowView(StandingRow):
    team_name: str
    short_name: str | None


class GroupStandingView(BaseModel):
    stage_item_id: StageItemId
    name: str
    status: GroupStatus
    # How many teams of this group advance to the playoffs.
    qualifiers: int
    unfinished_matches: int
    rows: list[StandingRowView]
    ties_to_decide: list[list[TeamId]]


async def is_kyykka_tournament(tournament_id: TournamentId) -> bool:
    return (
        await database.fetch_val(
            "SELECT 1 FROM kyykka_tournament_config WHERE tournament_id = :tournament_id",
            values={"tournament_id": tournament_id},
        )
        is not None
    )


async def _qualifiers_per_group(tournament_id: TournamentId) -> int:
    row = await database.fetch_one(
        """
        SELECT playoff_qualifiers, group_count FROM kyykka_tournament_config
        WHERE tournament_id = :tournament_id
        """,
        values={"tournament_id": tournament_id},
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tournament {tournament_id} has no Kyykkä configuration",
        )
    # The structure rules make this an even split (tournament_config.py).
    return int(row["playoff_qualifiers"]) // int(row["group_count"])


async def get_group_standings(tournament_id: TournamentId) -> list[GroupStandingView]:
    """Every round robin group of the tournament, in creation order (Lohko A, B, ...)."""
    qualifiers = await _qualifiers_per_group(tournament_id)
    groups = await database.fetch_all(
        """
        SELECT stage_items.id, stage_items.name
        FROM stage_items JOIN stages ON stages.id = stage_items.stage_id
        WHERE stages.tournament_id = :tournament_id AND stage_items.type = 'ROUND_ROBIN'
        ORDER BY stages.id, stage_items.id
        """,
        values={"tournament_id": tournament_id},
    )
    slots = await database.fetch_all(
        """
        SELECT inputs.stage_item_id, inputs.team_id, teams.name AS team_name, profile.short_name
        FROM stage_item_inputs inputs
        JOIN stage_items ON stage_items.id = inputs.stage_item_id
        LEFT JOIN teams ON teams.id = inputs.team_id
        LEFT JOIN kyykka_team_profile profile ON profile.team_id = inputs.team_id
        WHERE inputs.tournament_id = :tournament_id AND stage_items.type = 'ROUND_ROBIN'
        ORDER BY inputs.stage_item_id, inputs.slot
        """,
        values={"tournament_id": tournament_id},
    )
    matches = await database.fetch_all(
        """
        SELECT rounds.stage_item_id, home.team_id AS home_team_id, away.team_id AS away_team_id,
               result.result_state, result.home_r1 + result.home_r2 AS home_points,
               result.away_r1 + result.away_r2 AS away_points
        FROM matches
        JOIN rounds ON rounds.id = matches.round_id
        JOIN stage_items ON stage_items.id = rounds.stage_item_id
        JOIN stages ON stages.id = stage_items.stage_id
        LEFT JOIN stage_item_inputs home ON home.id = matches.stage_item_input1_id
        LEFT JOIN stage_item_inputs away ON away.id = matches.stage_item_input2_id
        LEFT JOIN kyykka_match result ON result.match_id = matches.id
        WHERE stages.tournament_id = :tournament_id AND stage_items.type = 'ROUND_ROBIN'
        ORDER BY matches.id
        """,
        values={"tournament_id": tournament_id},
    )
    decisions = await database.fetch_all(
        """
        SELECT stage_item_id, team_ids FROM kyykka_standing_override
        WHERE tournament_id = :tournament_id ORDER BY id
        """,
        values={"tournament_id": tournament_id},
    )

    result = []
    for group in groups:
        group_id = group["id"]
        group_slots = [slot for slot in slots if slot["stage_item_id"] == group_id]
        team_ids = [TeamId(slot["team_id"]) for slot in group_slots if slot["team_id"] is not None]
        teams = {slot["team_id"]: slot for slot in group_slots if slot["team_id"] is not None}
        group_matches = [match for match in matches if match["stage_item_id"] == group_id]
        final = [
            GroupMatch(
                home_team_id=match["home_team_id"],
                away_team_id=match["away_team_id"],
                home_points=match["home_points"] if match["result_state"] == "final" else None,
                away_points=match["away_points"] if match["result_state"] == "final" else None,
            )
            for match in group_matches
            if match["home_team_id"] is not None and match["away_team_id"] is not None
        ]
        standing = group_standing(
            team_ids,
            final,
            qualifiers,
            [
                [TeamId(team) for team in _json_list(decision["team_ids"])]
                for decision in decisions
                if decision["stage_item_id"] == group_id
            ],
        )
        unfinished = sum(1 for match in group_matches if match["result_state"] != "final")
        # A group with empty slots is not complete, whatever its played matches say.
        group_status: GroupStatus = (
            standing.status
            if len(team_ids) == len(group_slots) and unfinished == 0
            else "in_progress"
        )
        result.append(
            GroupStandingView(
                stage_item_id=group_id,
                name=group["name"],
                status=group_status,
                qualifiers=qualifiers,
                unfinished_matches=unfinished,
                rows=[
                    StandingRowView(
                        **row.model_dump(),
                        team_name=teams[row.team_id]["team_name"],
                        short_name=teams[row.team_id]["short_name"],
                    )
                    for row in standing.rows
                ],
                ties_to_decide=standing.ties_to_decide if group_status != "in_progress" else [],
            )
        )
    return result


def _json_list(value: object) -> list[int]:
    # asyncpg returns JSONB as text unless a codec is set (see audit_routes.py).
    parsed = json.loads(value) if isinstance(value, str) else value
    assert isinstance(parsed, list)
    return [int(item) for item in parsed]


async def get_group_orders(tournament_id: TournamentId) -> dict[StageItemId, list[TeamId]]:
    """Team order per group, used to fill the playoff slots ("Lohko A, sija 1")."""
    return {
        group.stage_item_id: [row.team_id for row in group.rows]
        for group in await get_group_standings(tournament_id)
    }


async def ensure_groups_decided(tournament_id: TournamentId) -> None:
    """
    The playoffs can only be formed from complete groups without open ties (decided 2026-11-01).

    The system never draws lots: an unresolved tie at a playoff place blocks the playoffs.
    """
    open_groups = [
        group for group in await get_group_standings(tournament_id) if group.status != "complete"
    ]
    if not open_groups:
        return
    details = ", ".join(
        f"{group.name}: {group.unfinished_matches} matches without a final result"
        if group.status == "in_progress"
        else f"{group.name}: tie needs an admin decision"
        for group in open_groups
    )
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=f"The group stage is not finished ({details})",
    )
