"""Apply the Kyykkä scheduling rules (`scheduling.py`) to Bracket's matches."""

from collections.abc import Mapping, Sequence
from typing import Any

from heliclockter import datetime_utc, timedelta

from bracket.database import database
from bracket.kyykka.scheduling import (
    GroupMatch,
    Placement,
    TimelineMatch,
    retime,
    schedule_group_stage,
    schedule_playoffs,
)
from bracket.models.db.match import MatchWithDetails, MatchWithDetailsDefinitive
from bracket.models.db.stage_item import StageType
from bracket.models.db.tournament import Tournament
from bracket.models.db.util import StageWithStageItems
from bracket.sql.courts import get_all_courts_in_tournament
from bracket.sql.matches import sql_reschedule_match
from bracket.utils.id_types import CourtId, TournamentId
from bracket.utils.types import assert_some

AnyMatch = MatchWithDetails | MatchWithDetailsDefinitive


async def get_kyykka_breaks(tournament_id: TournamentId) -> tuple[timedelta, timedelta] | None:
    """The configured breaks, or None when this is not a Kyykkä tournament."""
    row = await database.fetch_one(
        """
        SELECT group_to_playoff_break_min, playoff_round_break_min
        FROM kyykka_tournament_config
        WHERE tournament_id = :tournament_id
        """,
        values={"tournament_id": tournament_id},
    )
    if row is None:
        return None
    values: Mapping[str, Any] = row._mapping
    return (
        timedelta(minutes=values["group_to_playoff_break_min"]),
        timedelta(minutes=values["playoff_round_break_min"]),
    )


def _phases(
    stages: list[StageWithStageItems],
) -> tuple[list[list[GroupMatch]], list[list[AnyMatch]], dict[int, tuple[AnyMatch, int]]]:
    """Split the matches into groups and playoff rounds, and remember each match's phase."""
    groups: list[list[GroupMatch]] = []
    playoff_rounds: list[list[AnyMatch]] = []
    matches: dict[int, tuple[AnyMatch, int]] = {}

    for stage in sorted(stages, key=lambda s: s.id):
        for stage_item in sorted(stage.stage_items, key=lambda s: s.name):
            rounds = sorted(stage_item.rounds, key=lambda r: r.id)
            if stage_item.type == StageType.SINGLE_ELIMINATION:
                for phase, round_ in enumerate(rounds, start=1):
                    round_matches = sorted(round_.matches, key=lambda m: m.id)
                    playoff_rounds.append(list(round_matches))
                    matches |= {m.id: (m, phase) for m in round_matches}
                continue

            group: list[GroupMatch] = []
            for round_index, round_ in enumerate(rounds):
                for match in sorted(round_.matches, key=lambda m: m.id):
                    matches[match.id] = (match, 0)
                    # Empty group slots are teams too: they are filled after scheduling.
                    team1, team2 = match.stage_item_input1_id, match.stage_item_input2_id
                    group.append(GroupMatch(match.id, round_index, (team1, team2)))
            groups.append(group)

    return groups, playoff_rounds, matches


async def _save(
    match: AnyMatch,
    court_id: CourtId,
    start_time: datetime_utc,
    position: int,
    tournament: Tournament,
) -> None:
    await sql_reschedule_match(
        match.id,
        court_id,
        start_time,
        position,
        match.custom_duration_minutes or tournament.duration_minutes,
        match.custom_margin_minutes
        if match.custom_margin_minutes is not None
        else tournament.margin_minutes,
        match.custom_duration_minutes,
        match.custom_margin_minutes,
        match.stage_item_input1_conflict,
        match.stage_item_input2_conflict,
    )


async def schedule_kyykka_matches(
    tournament: Tournament,
    stages: list[StageWithStageItems],
    breaks: tuple[timedelta, timedelta],
) -> None:
    """
    Schedule the matches that have no time yet.

    Matches that already have a time are never moved (they may have been placed by hand or even
    played); the rest are added after the last of them.
    """
    courts = sorted(await get_all_courts_in_tournament(tournament.id), key=lambda c: c.id)
    groups, playoff_rounds, matches = _phases(stages)
    scheduled = [match for match, _ in matches.values() if match.start_time is not None]
    unscheduled = {match_id for match_id, (m, _) in matches.items() if m.start_time is None}
    if not courts or not unscheduled:
        return

    groups = [[m for m in group if m.match_id in unscheduled] for group in groups]
    groups = [group for group in groups if group]
    playoff_ids = [[m.id for m in round_ if m.id in unscheduled] for round_ in playoff_rounds]
    start = max(
        (
            assert_some(m.start_time) + timedelta(minutes=m.duration_minutes + m.margin_minutes)
            for m in scheduled
        ),
        default=tournament.start_time,
    )

    group_break, round_break = breaks
    duration = timedelta(minutes=tournament.duration_minutes + tournament.margin_minutes)
    placements = schedule_group_stage(groups, len(courts), start, duration)
    group_end = max((p.start + duration for p in placements.values()), default=start)
    placements |= schedule_playoffs(
        [round_ for round_ in playoff_ids if round_],
        len(courts),
        group_end,
        duration,
        group_break if groups else timedelta(),
        round_break,
    )

    court_index = {court.id: i for i, court in enumerate(courts)}
    next_position: dict[int, int] = {}
    for match in scheduled:
        if match.court_id in court_index:
            index = court_index[match.court_id]
            position = assert_some(match.position_in_schedule) + 1
            next_position[index] = max(next_position.get(index, 0), position)

    def by_time(item: tuple[int, Placement]) -> tuple[datetime_utc, int]:
        return item[1].start, item[1].field

    for match_id, placement in sorted(placements.items(), key=by_time):
        position = next_position.get(placement.field, 0)
        next_position[placement.field] = position + 1
        await _save(
            matches[match_id][0], courts[placement.field].id, placement.start, position, tournament
        )


async def retime_kyykka_matches(
    tournament: Tournament,
    moved: Sequence[tuple[AnyMatch, float]],
    stages: list[StageWithStageItems],
    breaks: tuple[timedelta, timedelta],
) -> None:
    """Recompute all start times; `moved` holds the scheduled matches with their wanted order."""
    _, _, matches = _phases(stages)
    by_id: dict[int, AnyMatch] = {match.id: match for match, _ in moved}
    timeline = [
        TimelineMatch(
            match_id=match.id,
            field=match.court_id,
            position=position,
            phase=matches[match.id][1],
            duration=timedelta(
                minutes=match.custom_duration_minutes or tournament.duration_minutes
            ),
            margin=timedelta(
                minutes=match.custom_margin_minutes
                if match.custom_margin_minutes is not None
                else tournament.margin_minutes
            ),
        )
        for match, position in moved
        if match.court_id is not None
    ]

    for entry, start_time, position in retime(timeline, tournament.start_time, *breaks):
        await _save(by_id[entry.match_id], CourtId(entry.field), start_time, position, tournament)
