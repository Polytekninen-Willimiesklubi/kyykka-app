from itertools import combinations
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from heliclockter import datetime_utc
from pydantic import ValidationError

from bracket.kyykka.tournament_config import (
    PRESETS,
    KyykkaTournamentSettings,
    estimate_schedule,
    group_name,
    home_slot,
    split_into_groups,
)


def utc(*args: int) -> datetime_utc:
    return datetime_utc(*args, tzinfo=ZoneInfo("UTC"))


START = utc(2026, 11, 7, 15, 0, 0)


def settings(**overrides: Any) -> KyykkaTournamentSettings:
    values: dict[str, Any] = {
        "name": "Testi",
        "team_count": 14,
        "group_count": 2,
        "playoff_qualifiers": 8,
        "field_count": 2,
        "match_duration_min": 30,
        "first_match_start": START,
        "group_to_playoff_break_min": 60,
        "playoff_round_break_min": 10,
    }
    return KyykkaTournamentSettings(**(values | overrides))


@pytest.mark.parametrize(
    ("teams", "groups", "expected"),
    [(14, 2, [7, 7]), (13, 2, [7, 6]), (80, 16, [5] * 16), (11, 3, [4, 4, 3]), (5, 1, [5])],
)
def test_split_into_groups(teams: int, groups: int, expected: list[int]) -> None:
    assert split_into_groups(teams, groups) == expected


def test_group_names() -> None:
    assert [group_name(i) for i in (0, 1, 25)] == ["Lohko A", "Lohko B", "Lohko Z"]


@pytest.mark.parametrize("preset", PRESETS, ids=lambda p: p.key)
def test_presets_are_valid(preset: Any) -> None:
    settings(
        team_count=preset.team_count,
        group_count=preset.group_count,
        playoff_qualifiers=preset.playoff_qualifiers,
    )


def test_preset_values() -> None:
    assert {(p.key, p.team_count, p.group_count, p.playoff_qualifiers) for p in PRESETS} == {
        ("pro", 14, 2, 8),
        ("normal", 80, 16, 32),
        ("business", 40, 8, 16),
    }


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"team_count": 7, "group_count": 4, "playoff_qualifiers": 4}, "at least 2 teams"),
        ({"team_count": 6, "group_count": 1, "playoff_qualifiers": 8}, "cannot exceed"),
        ({"team_count": 15, "group_count": 3, "playoff_qualifiers": 8}, "divide evenly"),
        ({"team_count": 6, "group_count": 2, "playoff_qualifiers": 8}, "cannot exceed"),
        ({"team_count": 9, "group_count": 4, "playoff_qualifiers": 16}, "cannot exceed"),
        ({"team_count": 10, "group_count": 4, "playoff_qualifiers": 4}, None),
        ({"team_count": 8, "group_count": 4, "playoff_qualifiers": 8}, None),
        ({"team_count": 7, "group_count": 4, "playoff_qualifiers": 8}, "at least 2 teams"),
        ({"team_count": 12, "group_count": 4, "playoff_qualifiers": 16}, "cannot exceed"),
        ({"team_count": 20, "group_count": 4, "playoff_qualifiers": 32}, "cannot exceed"),
        ({"team_count": 40, "group_count": 8, "playoff_qualifiers": 32}, None),
        ({"team_count": 24, "group_count": 8, "playoff_qualifiers": 32}, "cannot exceed"),
        ({"team_count": 33, "group_count": 8, "playoff_qualifiers": 32}, None),
    ],
)
def test_structure_validation(overrides: dict[str, int], message: str | None) -> None:
    if message is None:
        settings(**overrides)
        return
    with pytest.raises(ValidationError, match=message):
        settings(**overrides)


@pytest.mark.parametrize(
    "overrides",
    [
        {"playoff_qualifiers": 6},
        {"playoff_qualifiers": 64},
        {"field_count": 0},
        {"match_duration_min": 0},
        {"group_to_playoff_break_min": -1},
        {"playoff_round_break_min": -1},
        {"group_count": 27},
        {"name": ""},
        {"playoff_seeding_mode": "cross_group"},
    ],
)
def test_field_validation(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        settings(**overrides)


def test_zero_breaks_allowed() -> None:
    settings(group_to_playoff_break_min=0, playoff_round_break_min=0)


def test_estimate_pro() -> None:
    # 2 groups of 7: 21 + 21 = 42 matches over 2 fields = 21 slots of 30 min.
    estimate = estimate_schedule(settings())
    assert estimate.group_sizes == [7, 7]
    assert estimate.group_match_count == 42
    assert estimate.playoff_match_count == 7
    assert estimate.total_match_count == 49
    assert estimate.group_stage_end == utc(2026, 11, 8, 1, 30, 0)
    assert estimate.playoff_start == utc(2026, 11, 8, 2, 30, 0)
    # Playoff rounds of 4, 2 and 1 matches on 2 fields: 2 + 1 + 1 slots, plus two round breaks.
    assert estimate.estimated_end == utc(2026, 11, 8, 4, 50, 0)


def test_estimate_uneven_groups() -> None:
    estimate = estimate_schedule(settings(team_count=13, playoff_qualifiers=4))
    assert estimate.group_sizes == [7, 6]
    assert estimate.group_match_count == 21 + 15
    assert estimate.playoff_match_count == 3


def test_estimate_respects_matches_per_team() -> None:
    # 1 group of 5 on 10 fields: 10 matches fit into 1 slot, but each team plays 4 matches.
    estimate = estimate_schedule(
        settings(team_count=5, group_count=1, playoff_qualifiers=2, field_count=10)
    )
    assert estimate.group_stage_end == utc(2026, 11, 7, 17, 0, 0)


def test_estimate_normal() -> None:
    estimate = estimate_schedule(
        settings(team_count=80, group_count=16, playoff_qualifiers=32, field_count=8)
    )
    assert estimate.group_match_count == 160
    assert estimate.playoff_match_count == 31
    # 160 matches / 8 fields = 20 slots = 10 hours.
    assert estimate.group_stage_end == utc(2026, 11, 8, 1, 0, 0)


@pytest.mark.parametrize(
    ("a", "b", "home"), [(1, 2, 1), (2, 1, 1), (1, 3, 3), (2, 5, 2), (4, 6, 6)]
)
def test_home_slot(a: int, b: int, home: int) -> None:
    assert home_slot(a, b) == home


@pytest.mark.parametrize("size", range(2, 11))
def test_home_slot_balances_every_group_size(size: int) -> None:
    home_counts = dict.fromkeys(range(1, size + 1), 0)
    for a, b in combinations(range(1, size + 1), 2):
        home_counts[home_slot(a, b)] += 1
    matches_per_team = size - 1
    expected = {matches_per_team // 2, (matches_per_team + 1) // 2}
    assert set(home_counts.values()) <= expected
