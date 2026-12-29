import itertools
from collections import defaultdict
from zoneinfo import ZoneInfo

import pytest
from heliclockter import datetime_utc, timedelta

from bracket.kyykka.scheduling import (
    GroupMatch,
    Placement,
    TimelineMatch,
    retime,
    schedule_group_stage,
    schedule_playoffs,
)

START = datetime_utc(2027, 3, 1, 8, 0, tzinfo=ZoneInfo("UTC"))
SLOT = timedelta(minutes=30)
NO_BREAK = timedelta()


def round_robin(group: int, size: int) -> list[GroupMatch]:
    """Circle method, like Bracket: every round uses each team at most once."""
    teams: list[int | None] = list(range(size))
    if size % 2:
        teams.append(None)

    matches: list[GroupMatch] = []
    for round_index in range(len(teams) - 1):
        for i in range(len(teams) // 2):
            a, b = teams[i], teams[-1 - i]
            if a is not None and b is not None:
                match_id = group * 1000 + len(matches)
                matches.append(GroupMatch(match_id, round_index, ((group, a), (group, b))))
        teams.insert(1, teams.pop())
    return matches


def slots_used(placements: dict[int, Placement]) -> int:
    return len({p.start for p in placements.values()})


def assert_valid(groups: list[list[GroupMatch]], placements: dict[int, Placement]) -> None:
    matches = list(itertools.chain.from_iterable(groups))
    assert set(placements) == {m.match_id for m in matches}
    assert len({(p.field, p.start) for p in placements.values()}) == len(matches)

    teams_per_slot: defaultdict[datetime_utc, list[object]] = defaultdict(list)
    for match in matches:
        teams_per_slot[placements[match.match_id].start].extend(match.teams)
    for teams in teams_per_slot.values():
        assert len(teams) == len(set(teams))


@pytest.mark.parametrize(
    ("group_count", "size", "field_count", "expected_slots", "fields_per_group"),
    [
        (8, 5, 8, 10, 1),  # Firma: one group per field.
        (2, 7, 4, 11, 2),  # Pro: one group on two fields.
        (16, 5, 20, 8, 5),  # Yleinen: four groups share five fields.
    ],
)
def test_club_formats_use_the_fields_fully(
    group_count: int, size: int, field_count: int, expected_slots: int, fields_per_group: int
) -> None:
    groups = [round_robin(g, size) for g in range(group_count)]
    placements = schedule_group_stage(groups, field_count, START, SLOT)

    assert_valid(groups, placements)
    assert slots_used(placements) == expected_slots
    for group in groups:
        assert len({placements[m.match_id].field for m in group}) <= fields_per_group


@pytest.mark.parametrize(
    ("group_count", "size", "field_count"),
    [(16, 5, 8), (3, 4, 4), (1, 5, 6), (5, 6, 3), (4, 3, 1)],
)
def test_uneven_combinations_are_valid_and_close_to_optimal(
    group_count: int, size: int, field_count: int
) -> None:
    groups = [round_robin(g, size) for g in range(group_count)]
    placements = schedule_group_stage(groups, field_count, START, SLOT)

    assert_valid(groups, placements)
    total = sum(len(g) for g in groups)
    parallel = min(field_count, group_count * (size // 2))
    lower_bound = max(-(-total // parallel), size - 1)
    assert slots_used(placements) <= lower_bound + 2


def test_alternating_groups_give_every_team_a_rest() -> None:
    groups = [round_robin(0, 5), round_robin(1, 5)]
    placements = schedule_group_stage(groups, 2, START, SLOT)

    starts = defaultdict(list)
    for match in itertools.chain.from_iterable(groups):
        for team in match.teams:
            starts[team].append(placements[match.match_id].start)
    back_to_back = sum(
        later - earlier == SLOT
        for times in starts.values()
        for earlier, later in itertools.pairwise(sorted(times))
    )
    assert slots_used(placements) == 10
    assert back_to_back <= 4  # Out of 30 pairs of consecutive matches.


def test_playoffs_wait_for_the_breaks() -> None:
    placements = schedule_playoffs(
        [[1, 2, 3, 4], [5, 6], [7]],
        field_count=2,
        group_stage_end=START,
        duration=SLOT,
        group_break=timedelta(minutes=60),
        round_break=timedelta(minutes=10),
    )

    minutes = {i: int((p.start - START).total_seconds() / 60) for i, p in placements.items()}
    assert minutes == {1: 60, 2: 60, 3: 90, 4: 90, 5: 130, 6: 130, 7: 170}
    assert [placements[i].field for i in range(1, 8)] == [0, 1, 0, 1, 0, 1, 0]


def timeline(match_id: int, field: int, position: float, phase: int) -> TimelineMatch:
    return TimelineMatch(match_id, field, position, phase, SLOT, NO_BREAK)


def test_retime_keeps_breaks_after_a_move() -> None:
    matches = [
        timeline(1, field=0, position=0, phase=0),
        timeline(2, field=0, position=1, phase=0),
        timeline(3, field=1, position=0, phase=0),
        # A playoff match dragged in front of the group matches of its field.
        timeline(4, field=1, position=-0.5, phase=1),
        timeline(5, field=0, position=2, phase=2),
    ]

    result = {
        m.match_id: (int((start - START).total_seconds() / 60), position)
        for m, start, position in retime(
            matches, START, timedelta(minutes=60), timedelta(minutes=15)
        )
    }

    assert result == {1: (0, 0), 2: (30, 1), 3: (0, 0), 4: (120, 1), 5: (165, 2)}
