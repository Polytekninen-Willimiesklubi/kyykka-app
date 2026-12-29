"""Kyykkä match scheduling (spec section 8).

Everything here is pure (no database), so the rules can be unit tested directly.

Groups and fields are split into equally shaped blocks, as the club has done by hand: e.g. 16
groups on 20 fields become 4 blocks of 4 groups and 5 fields. Within a block every field is used
whenever two free teams exist, and a team gets a rest between matches when that does not cost time.
The playoffs follow round by round, separated by the configured breaks.
"""

import math
from collections import Counter
from collections.abc import Hashable, Sequence
from dataclasses import dataclass

from heliclockter import datetime_utc, timedelta


@dataclass(frozen=True)
class GroupMatch:
    match_id: int
    round_index: int
    teams: tuple[Hashable, Hashable]


@dataclass(frozen=True)
class Placement:
    field: int  # Index in the tournament's list of fields.
    start: datetime_utc


@dataclass(frozen=True)
class TimelineMatch:
    """An already placed match; `phase` 0 is the group stage, 1.. are the playoff rounds."""

    match_id: int
    field: int
    position: float
    phase: int
    duration: timedelta
    margin: timedelta


def _split_into_blocks(
    groups: Sequence[Sequence[GroupMatch]], field_count: int
) -> list[tuple[list[int], list[GroupMatch]]]:
    block_count = math.gcd(len(groups), field_count)
    fields_per_block = field_count // block_count
    return [
        (
            list(range(i * fields_per_block, (i + 1) * fields_per_block)),
            [match for group in groups[i::block_count] for match in group],
        )
        for i in range(block_count)
    ]


def _pick_slot(
    pending: list[GroupMatch], field_count: int, played_previous: set[Hashable]
) -> list[GroupMatch]:
    remaining = Counter(team for match in pending for team in match.teams)

    def priority(match: GroupMatch) -> tuple[int, int, int]:
        # Teams with the most matches left first, or they end up playing alone at the end.
        return (
            -max(remaining[team] for team in match.teams),
            sum(team in played_previous for team in match.teams),
            match.round_index,
        )

    picked: list[GroupMatch] = []
    busy: set[Hashable] = set()
    for match in sorted(pending, key=priority):
        if len(picked) == field_count:
            break
        if busy.isdisjoint(match.teams):
            picked.append(match)
            busy.update(match.teams)
    return picked


def schedule_group_stage(
    groups: Sequence[Sequence[GroupMatch]],
    field_count: int,
    start: datetime_utc,
    duration: timedelta,
) -> dict[int, Placement]:
    placements: dict[int, Placement] = {}
    if not groups:
        return placements

    for fields, block_matches in _split_into_blocks(groups, field_count):
        pending = sorted(block_matches, key=lambda m: m.round_index)
        last_field: dict[Hashable, int] = {}
        played_previous: set[Hashable] = set()
        slot_start = start

        while pending:
            picked = _pick_slot(pending, len(fields), played_previous)
            free = list(fields)
            # Keep teams on the field they played on before, when it is free.
            unplaced = []
            for match in picked:
                preferred = next(
                    (last_field[t] for t in match.teams if last_field.get(t) in free), None
                )
                if preferred is None:
                    unplaced.append(match)
                    continue
                free.remove(preferred)
                placements[match.match_id] = Placement(preferred, slot_start)

            for match in unplaced:
                placements[match.match_id] = Placement(free.pop(0), slot_start)

            for match in picked:
                pending.remove(match)
                for team in match.teams:
                    last_field[team] = placements[match.match_id].field
            played_previous = {team for match in picked for team in match.teams}
            slot_start += duration

    return placements


def schedule_playoffs(
    rounds: Sequence[Sequence[int]],
    field_count: int,
    group_stage_end: datetime_utc,
    duration: timedelta,
    group_break: timedelta,
    round_break: timedelta,
) -> dict[int, Placement]:
    placements: dict[int, Placement] = {}
    round_start = group_stage_end + group_break

    for match_ids in rounds:
        for i, match_id in enumerate(match_ids):
            placements[match_id] = Placement(
                i % field_count, round_start + (i // field_count) * duration
            )
        round_start += math.ceil(len(match_ids) / field_count) * duration + round_break

    return placements


def retime(
    matches: Sequence[TimelineMatch],
    start: datetime_utc,
    group_break: timedelta,
    round_break: timedelta,
) -> list[tuple[TimelineMatch, datetime_utc, int]]:
    """
    Recompute start times after matches were moved, keeping the order on each field.

    Matches on a field follow each other. A playoff round never starts before the previous phase
    has ended and its break has passed, so a playoff match cannot be ordered before a group match.
    Returns each match with its new start time and position on its field.
    """
    result: list[tuple[TimelineMatch, datetime_utc, int]] = []
    field_free: dict[int, datetime_utc] = {}
    positions: Counter[int] = Counter()
    previous_end = start

    for phase in sorted({m.phase for m in matches}):
        earliest = start
        if phase > 0:
            earliest = previous_end + (group_break if phase == 1 else round_break)

        for match in sorted((m for m in matches if m.phase == phase), key=lambda m: m.position):
            match_start = max(field_free.get(match.field, start), earliest)
            field_free[match.field] = match_start + match.duration + match.margin
            previous_end = max(previous_end, match_start + match.duration)
            result.append((match, match_start, positions[match.field]))
            positions[match.field] += 1

    return result
