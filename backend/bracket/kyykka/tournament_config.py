"""Kyykkä tournament configuration (spec section 2): settings, presets, validation and estimate.

Everything here is pure (no database), so the rules can be unit tested directly.
Pro/Normal/Business are presets, i.e. default values for the form, not hard-coded series types.
"""

import math
from typing import Literal, Self

from heliclockter import datetime_utc, timedelta
from pydantic import BaseModel, Field, model_validator

TIMEZONE = "Europe/Helsinki"
PLAYOFF_SIZES = (2, 4, 8, 16, 32)
MAX_GROUPS = 26  # Groups are named with letters A-Z.

KyykkaTournamentStatus = Literal["draft", "running", "finished"]
# Only manual seeding until the seeding rules are decided (spec section 7, [AVOIN]).
PlayoffSeedingMode = Literal["manual"]
# How teams sign up (spec section 9, decided 2026-11-01): one team per sign-up, or a contact
# person (e.g. a company) signs up several teams at once. Decides how the CSV import reads rows.
RegistrationFormat = Literal["single_team", "multi_team"]


class KyykkaPreset(BaseModel):
    key: str
    label: str
    team_count: int
    group_count: int
    playoff_qualifiers: int
    registration_format: RegistrationFormat


PRESETS = [
    KyykkaPreset(
        key="pro",
        label="Pro",
        team_count=14,
        group_count=2,
        playoff_qualifiers=8,
        registration_format="single_team",
    ),
    KyykkaPreset(
        key="normal",
        label="Normal",
        team_count=80,
        group_count=16,
        playoff_qualifiers=32,
        registration_format="single_team",
    ),
    KyykkaPreset(
        key="business",
        label="Business",
        team_count=40,
        group_count=8,
        playoff_qualifiers=16,
        registration_format="multi_team",
    ),
]


class KyykkaTournamentSettings(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    team_count: int = Field(ge=2, le=128)
    group_count: int = Field(ge=1, le=MAX_GROUPS)
    playoff_qualifiers: Literal[2, 4, 8, 16, 32]
    playoff_seeding_mode: PlayoffSeedingMode = "manual"
    field_count: int = Field(ge=1, le=32)
    match_duration_min: int = Field(ge=1, le=240)
    first_match_start: datetime_utc
    group_to_playoff_break_min: int = Field(ge=0, le=24 * 60)
    playoff_round_break_min: int = Field(ge=0, le=24 * 60)
    registration_format: RegistrationFormat = "single_team"

    @model_validator(mode="after")
    def check_structure(self) -> Self:
        smallest_group = self.team_count // self.group_count
        if smallest_group < 2:
            raise ValueError("Every group needs at least 2 teams")
        if self.playoff_qualifiers > self.team_count:
            raise ValueError("Playoff qualifiers cannot exceed the number of teams")
        # Uneven distribution of qualifiers over groups is an open decision (spec section 13.6).
        # With an even split and qualifiers <= teams, no group has fewer teams than qualifiers.
        if self.playoff_qualifiers % self.group_count != 0:
            raise ValueError("Playoff qualifiers must divide evenly over the groups")
        return self


class KyykkaTournamentEstimate(BaseModel):
    group_sizes: list[int]
    group_match_count: int
    playoff_match_count: int
    total_match_count: int
    group_stage_end: datetime_utc
    playoff_start: datetime_utc
    estimated_end: datetime_utc


def split_into_groups(team_count: int, group_count: int) -> list[int]:
    """Group sizes differ by at most one, larger groups first: 13 teams / 2 groups = [7, 6]."""
    base, extra = divmod(team_count, group_count)
    return [base + 1 if i < extra else base for i in range(group_count)]


def group_name(index: int) -> str:
    return f"Lohko {chr(ord('A') + index)}"


def home_slot(slot_a: int, slot_b: int) -> int:
    """
    Home team of a group match by group slot numbers (spec section 5).

    For slots i < j, i is home when i + j is odd, otherwise j. Every team in an odd-sized group
    gets exactly as many home as away matches; in an even-sized group they differ by one.
    """
    low, high = sorted((slot_a, slot_b))
    return low if (low + high) % 2 == 1 else high


def round_robin_match_count(team_count: int) -> int:
    return team_count * (team_count - 1) // 2


def estimate_schedule(settings: KyykkaTournamentSettings) -> KyykkaTournamentEstimate:
    """
    Optimistic estimate of the schedule (spec sections 2 and 8).

    Assumes the fields are used in parallel without idle time, so the real end can be later.
    A team plays at most one match at a time, so the group stage takes at least as many slots
    as the largest group has matches per team.
    """
    duration = timedelta(minutes=settings.match_duration_min)
    fields = settings.field_count

    group_sizes = split_into_groups(settings.team_count, settings.group_count)
    group_match_count = sum(round_robin_match_count(size) for size in group_sizes)
    group_slots = max(math.ceil(group_match_count / fields), max(group_sizes) - 1)
    group_stage_end = settings.first_match_start + group_slots * duration

    playoff_start = group_stage_end + timedelta(minutes=settings.group_to_playoff_break_min)
    round_break = timedelta(minutes=settings.playoff_round_break_min)
    round_end = playoff_start
    matches_in_round = settings.playoff_qualifiers // 2
    first_round = True
    while matches_in_round >= 1:
        round_start = round_end if first_round else round_end + round_break
        round_end = round_start + math.ceil(matches_in_round / fields) * duration
        matches_in_round //= 2
        first_round = False

    playoff_match_count = settings.playoff_qualifiers - 1
    return KyykkaTournamentEstimate(
        group_sizes=group_sizes,
        group_match_count=group_match_count,
        playoff_match_count=playoff_match_count,
        total_match_count=group_match_count + playoff_match_count,
        group_stage_end=group_stage_end,
        playoff_start=playoff_start,
        estimated_end=round_end,
    )
