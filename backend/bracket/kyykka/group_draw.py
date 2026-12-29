"""Place the teams into the group slots: random draw and swapping (decided 2026-12-30).

The draw is something the admin asks for and reviews; standings are still never decided by lot.
Both are locked as soon as a result has been entered, as the group matches follow the slots.
"""

import secrets
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel
from starlette import status

from bracket.database import database
from bracket.kyykka.audit import ADMIN, write_audit
from bracket.utils.id_types import StageItemId, StageItemInputId, TeamId, TournamentId


class GroupSlot(BaseModel):
    input_id: StageItemInputId
    slot: int
    team_id: TeamId | None
    team_name: str | None


class Group(BaseModel):
    stage_item_id: StageItemId
    name: str
    slots: list[GroupSlot]


class UnplacedTeam(BaseModel):
    team_id: TeamId
    team_name: str


class GroupDraw(BaseModel):
    groups: list[Group]
    unplaced: list[UnplacedTeam]
    # A result has been entered: the groups can no longer change.
    locked: bool


def fill_order(group_sizes: list[int]) -> list[tuple[int, int]]:
    """
    (group index, slot index) in filling order: every group gets its first team, then every group
    its second, and so on. With fewer teams than slots the empty slots spread over the groups.
    """
    return [
        (group, slot)
        for slot in range(max(group_sizes, default=0))
        for group, size in enumerate(group_sizes)
        if slot < size
    ]


async def _lock(tournament_id: TournamentId) -> None:
    row = await database.fetch_one(
        """
        SELECT 1 FROM kyykka_tournament_config
        WHERE tournament_id = :tournament_id FOR UPDATE
        """,
        values={"tournament_id": tournament_id},
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tournament {tournament_id} has no Kyykkä configuration",
        )


async def get_group_draw(tournament_id: TournamentId) -> GroupDraw:
    rows = await database.fetch_all(
        """
        SELECT stage_items.id AS stage_item_id, stage_items.name AS group_name,
            inputs.id AS input_id, inputs.slot, inputs.team_id, teams.name AS team_name
        FROM stage_item_inputs inputs
        JOIN stage_items ON stage_items.id = inputs.stage_item_id
        LEFT JOIN teams ON teams.id = inputs.team_id
        WHERE inputs.tournament_id = :tournament_id AND stage_items.type = 'ROUND_ROBIN'
        ORDER BY stage_items.id, inputs.slot
        """,
        values={"tournament_id": tournament_id},
    )
    groups: dict[int, Group] = {}
    for row in rows:
        values: Any = row._mapping
        group = groups.setdefault(
            values["stage_item_id"],
            Group(stage_item_id=values["stage_item_id"], name=values["group_name"], slots=[]),
        )
        group.slots.append(GroupSlot.model_validate(dict(values)))

    placed = {slot.team_id for group in groups.values() for slot in group.slots}
    teams = await database.fetch_all(
        """
        SELECT id AS team_id, name AS team_name FROM teams
        WHERE tournament_id = :tournament_id AND active ORDER BY name, id
        """,
        values={"tournament_id": tournament_id},
    )
    locked = await database.fetch_one(
        """
        SELECT 1 FROM kyykka_match
        WHERE tournament_id = :tournament_id AND result_state <> 'scheduled' LIMIT 1
        """,
        values={"tournament_id": tournament_id},
    )
    return GroupDraw(
        groups=sorted(groups.values(), key=lambda g: g.name),
        unplaced=[
            UnplacedTeam.model_validate(dict(row._mapping))
            for row in teams
            if row._mapping["team_id"] not in placed
        ],
        locked=locked is not None,
    )


async def _unlocked_draw(tournament_id: TournamentId) -> GroupDraw:
    await _lock(tournament_id)
    draw = await get_group_draw(tournament_id)
    if draw.locked:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="group_draw_locked")
    return draw


async def _set_team(input_id: StageItemInputId, team_id: TeamId | None) -> None:
    await database.execute(
        "UPDATE stage_item_inputs SET team_id = :team_id WHERE id = :input_id",
        values={"team_id": team_id, "input_id": input_id},
    )


async def draw_groups(tournament_id: TournamentId) -> None:
    """Draw every team into a random group slot, replacing any earlier placement."""
    async with database.transaction():
        draw = await _unlocked_draw(tournament_id)
        team_ids = [slot.team_id for g in draw.groups for slot in g.slots if slot.team_id]
        team_ids += [team.team_id for team in draw.unplaced]
        order = fill_order([len(group.slots) for group in draw.groups])
        if not team_ids:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="group_draw_empty")
        if len(team_ids) > len(order):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="group_draw_too_many_teams"
            )
        secrets.SystemRandom().shuffle(team_ids)

        # Clear first: a team may only be in a group once, also while the teams move.
        for group in draw.groups:
            for slot in group.slots:
                await _set_team(slot.input_id, None)
        for team_id, (group_index, slot_index) in zip(team_ids, order, strict=False):
            await _set_team(draw.groups[group_index].slots[slot_index].input_id, team_id)

        drawn = await get_group_draw(tournament_id)
        await write_audit(
            tournament_id,
            None,
            ADMIN,
            None,
            "groups_drawn",
            None,
            {g.name: [s.team_name for s in g.slots if s.team_name] for g in drawn.groups},
        )


async def swap_slots(
    tournament_id: TournamentId, first: StageItemInputId, second: StageItemInputId
) -> None:
    """Swap the teams of two group slots; one of them may be empty (the team moves there)."""
    async with database.transaction():
        draw = await _unlocked_draw(tournament_id)
        slots = {slot.input_id: (group.name, slot) for group in draw.groups for slot in group.slots}
        if first == second or first not in slots or second not in slots:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Could not find the group slots"
            )
        (first_group, first_slot), (second_group, second_slot) = slots[first], slots[second]

        await _set_team(first, None)
        await _set_team(second, first_slot.team_id)
        await _set_team(first, second_slot.team_id)
        await write_audit(
            tournament_id,
            None,
            ADMIN,
            None,
            "group_teams_swapped",
            None,
            {
                "team_names": [first_slot.team_name, second_slot.team_name],
                "group_names": [first_group, second_group],
            },
        )
