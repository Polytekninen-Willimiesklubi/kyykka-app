"""The admin's timetable (spec section 8): manual placement of matches and its warnings.

A match stays exactly where the admin puts it; nothing else moves. Problems are reported as
warnings and never block saving, because the organizers may know better.
"""

import itertools
from collections import defaultdict
from typing import Any, Literal

from fastapi import HTTPException
from heliclockter import datetime_utc, timedelta
from pydantic import BaseModel, Field
from starlette import status

from bracket.database import database
from bracket.kyykka.audit import ADMIN, write_audit
from bracket.logic.planning.conflicts import handle_conflicts
from bracket.sql.stages import get_full_tournament_details
from bracket.utils.id_types import CourtId, MatchId, TournamentId

WarningType = Literal["team_overlap", "field_overlap", "phase_too_early"]


class TimetableCourt(BaseModel):
    id: CourtId
    name: str


class TimetableSide(BaseModel):
    # Short name, else team name; None while the slot is empty.
    name: str | None
    slot: int | None


class TimetableMatch(BaseModel):
    id: MatchId
    court_id: CourtId | None
    start_time: datetime_utc | None
    duration_minutes: int
    # 0 is the group stage, 1.. are the playoff rounds.
    phase: int
    group_name: str
    # Matches in the playoff round (1 = final); None in the group stage.
    round_size: int | None
    sides: list[TimetableSide]
    # A result has been entered: the match can no longer be moved.
    played: bool


class TimetableWarning(BaseModel):
    type: WarningType
    match_ids: list[MatchId]


class Breaks(BaseModel):
    group_to_playoff_break_min: int = Field(ge=0, le=24 * 60)
    playoff_round_break_min: int = Field(ge=0, le=24 * 60)


class Timetable(BaseModel):
    breaks: Breaks
    courts: list[TimetableCourt]
    matches: list[TimetableMatch]
    warnings: list[TimetableWarning]


class PlacedMatch(BaseModel):
    """What the warnings need to know about a match with a court and a time."""

    id: int
    court_id: int
    start: datetime_utc
    duration: timedelta
    phase: int
    # Identifies the teams (or their still empty slots).
    participants: frozenset[str]

    @property
    def end(self) -> datetime_utc:
        return self.start + self.duration


def find_warnings(
    matches: list[PlacedMatch], group_break: timedelta, round_break: timedelta
) -> list[TimetableWarning]:
    warnings: list[TimetableWarning] = []

    def warn(kind: WarningType, *match_ids: int) -> None:
        warnings.append(TimetableWarning(type=kind, match_ids=[MatchId(i) for i in match_ids]))

    for first, second in itertools.combinations(sorted(matches, key=lambda m: m.start), 2):
        if second.start >= first.end:
            continue
        if first.court_id == second.court_id:
            warn("field_overlap", first.id, second.id)
        if first.participants & second.participants:
            warn("team_overlap", first.id, second.id)

    phase_end: dict[int, datetime_utc] = {}
    for match in matches:
        phase_end[match.phase] = max(phase_end.get(match.phase, match.end), match.end)
    for match in matches:
        earlier = [end for phase, end in phase_end.items() if phase < match.phase]
        if earlier and match.start < max(earlier) + (
            group_break if match.phase == 1 else round_break
        ):
            warn("phase_too_early", match.id)

    return warnings


async def _rows(tournament_id: TournamentId) -> list[Any]:
    rows = await database.fetch_all(
        """
        SELECT matches.id, matches.court_id, matches.start_time, matches.duration_minutes,
            rounds.id AS round_id, stage_items.id AS stage_item_id,
            stage_items.name AS group_name, stage_items.type,
            first_input.slot AS slot1, first_input.team_id AS team1,
            COALESCE(first_profile.short_name, first_team.name) AS name1,
            matches.stage_item_input1_id AS input1,
            second_input.slot AS slot2, second_input.team_id AS team2,
            COALESCE(second_profile.short_name, second_team.name) AS name2,
            matches.stage_item_input2_id AS input2,
            COALESCE(kyykka_match.result_state, 'scheduled') <> 'scheduled' AS played
        FROM matches
        JOIN rounds ON rounds.id = matches.round_id
        JOIN stage_items ON stage_items.id = rounds.stage_item_id
        JOIN stages ON stages.id = stage_items.stage_id
        LEFT JOIN stage_item_inputs first_input ON first_input.id = matches.stage_item_input1_id
        LEFT JOIN stage_item_inputs second_input ON second_input.id = matches.stage_item_input2_id
        LEFT JOIN teams first_team ON first_team.id = first_input.team_id
        LEFT JOIN teams second_team ON second_team.id = second_input.team_id
        LEFT JOIN kyykka_team_profile first_profile ON first_profile.team_id = first_team.id
        LEFT JOIN kyykka_team_profile second_profile ON second_profile.team_id = second_team.id
        LEFT JOIN kyykka_match ON kyykka_match.match_id = matches.id
        WHERE stages.tournament_id = :tournament_id
        ORDER BY stage_items.name, rounds.id, matches.id
        """,
        values={"tournament_id": tournament_id},
    )
    return [row._mapping for row in rows]


async def get_timetable(tournament_id: TournamentId) -> Timetable:
    breaks = await database.fetch_one(
        """
        SELECT group_to_playoff_break_min, playoff_round_break_min
        FROM kyykka_tournament_config WHERE tournament_id = :tournament_id
        """,
        values={"tournament_id": tournament_id},
    )
    if breaks is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tournament {tournament_id} has no Kyykkä configuration",
        )
    courts = await database.fetch_all(
        "SELECT id, name FROM courts WHERE tournament_id = :tournament_id ORDER BY id",
        values={"tournament_id": tournament_id},
    )
    rows = await _rows(tournament_id)

    playoff_rounds: defaultdict[int, list[int]] = defaultdict(list)
    round_sizes: defaultdict[int, int] = defaultdict(int)
    for row in rows:
        if row["type"] == "SINGLE_ELIMINATION":
            if row["round_id"] not in playoff_rounds[row["stage_item_id"]]:
                playoff_rounds[row["stage_item_id"]].append(row["round_id"])
            round_sizes[row["round_id"]] += 1

    matches: list[TimetableMatch] = []
    placed: list[PlacedMatch] = []
    for row in rows:
        playoff = row["type"] == "SINGLE_ELIMINATION"
        phase = playoff_rounds[row["stage_item_id"]].index(row["round_id"]) + 1 if playoff else 0
        match = TimetableMatch(
            id=row["id"],
            court_id=row["court_id"],
            start_time=row["start_time"],
            duration_minutes=row["duration_minutes"],
            phase=phase,
            group_name=row["group_name"],
            round_size=round_sizes[row["round_id"]] if playoff else None,
            sides=[TimetableSide(name=row[f"name{i}"], slot=row[f"slot{i}"]) for i in (1, 2)],
            played=row["played"],
        )
        matches.append(match)
        if match.court_id is not None and match.start_time is not None:
            placed.append(
                PlacedMatch(
                    id=match.id,
                    court_id=match.court_id,
                    start=match.start_time,
                    duration=timedelta(minutes=match.duration_minutes),
                    phase=phase,
                    participants=frozenset(
                        f"team{row[f'team{i}']}" if row[f"team{i}"] else f"input{row[f'input{i}']}"
                        for i in (1, 2)
                        if row[f"input{i}"]
                    ),
                )
            )

    configured = Breaks.model_validate(dict(breaks._mapping))
    return Timetable(
        breaks=configured,
        courts=[TimetableCourt.model_validate(dict(court._mapping)) for court in courts],
        matches=matches,
        warnings=find_warnings(
            placed,
            timedelta(minutes=configured.group_to_playoff_break_min),
            timedelta(minutes=configured.playoff_round_break_min),
        ),
    )


async def _movable(tournament_id: TournamentId, *match_ids: MatchId) -> list[TimetableMatch]:
    """Lock the tournament and return the matches, which must exist and be unplayed."""
    await database.execute(
        "SELECT 1 FROM kyykka_tournament_config WHERE tournament_id = :tournament_id FOR UPDATE",
        values={"tournament_id": tournament_id},
    )
    by_id = {match.id: match for match in (await get_timetable(tournament_id)).matches}
    if any(match_id not in by_id for match_id in match_ids):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Could not find match")
    if any(by_id[match_id].played for match_id in match_ids):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="timetable_match_played")
    return [by_id[match_id] for match_id in match_ids]


async def _place(match_id: MatchId, court_id: CourtId | None, start: datetime_utc | None) -> None:
    await database.execute(
        "UPDATE matches SET court_id = :court_id, start_time = :start_time WHERE id = :match_id",
        values={"court_id": court_id, "start_time": start, "match_id": match_id},
    )


async def _after_move(tournament_id: TournamentId) -> None:
    """Keep Bracket's order per court and its conflict flags in line with the new times."""
    await database.execute(
        """
        UPDATE matches SET position_in_schedule = ranked.position
        FROM (
            SELECT matches.id, row_number() OVER (
                PARTITION BY matches.court_id ORDER BY matches.start_time, matches.id
            ) - 1 AS position
            FROM matches
            JOIN rounds ON rounds.id = matches.round_id
            JOIN stage_items ON stage_items.id = rounds.stage_item_id
            JOIN stages ON stages.id = stage_items.stage_id
            WHERE stages.tournament_id = :tournament_id
                AND matches.court_id IS NOT NULL AND matches.start_time IS NOT NULL
        ) ranked
        WHERE matches.id = ranked.id
        """,
        values={"tournament_id": tournament_id},
    )
    await handle_conflicts(await get_full_tournament_details(tournament_id))


def _spot(court_id: CourtId | None, start: datetime_utc | None) -> dict[str, Any]:
    return {"court_id": court_id, "start_time": start.isoformat() if start else None}


async def move_match(
    tournament_id: TournamentId, match_id: MatchId, court_id: CourtId, start: datetime_utc
) -> None:
    async with database.transaction():
        [match] = await _movable(tournament_id, match_id)
        court = await database.fetch_one(
            "SELECT 1 FROM courts WHERE id = :court_id AND tournament_id = :tournament_id",
            values={"court_id": court_id, "tournament_id": tournament_id},
        )
        if court is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Could not find court"
            )
        await _place(match_id, court_id, start)
        await _after_move(tournament_id)
        await write_audit(
            tournament_id,
            match_id,
            ADMIN,
            None,
            "match_moved",
            _spot(match.court_id, match.start_time),
            _spot(court_id, start),
        )


async def swap_matches(tournament_id: TournamentId, first_id: MatchId, second_id: MatchId) -> None:
    async with database.transaction():
        first, second = await _movable(tournament_id, first_id, second_id)
        await _place(first_id, second.court_id, second.start_time)
        await _place(second_id, first.court_id, first.start_time)
        await _after_move(tournament_id)
        for match, other in ((first, second), (second, first)):
            await write_audit(
                tournament_id,
                match.id,
                ADMIN,
                None,
                "match_moved",
                _spot(match.court_id, match.start_time),
                _spot(other.court_id, other.start_time),
            )


async def shift_from(
    tournament_id: TournamentId, start: datetime_utc, minutes: int, court_id: CourtId | None
) -> None:
    """
    Move every unplayed match starting at `start` or later, on one field or on all of them.

    E.g. the day is running late (+10) or ahead of time (-15).
    """
    async with database.transaction():
        timetable = await get_timetable(tournament_id)
        if court_id is not None and all(court.id != court_id for court in timetable.courts):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Could not find court"
            )
        moved = await _movable(
            tournament_id,
            *[
                match.id
                for match in timetable.matches
                if not match.played
                and match.start_time is not None
                and match.start_time >= start
                and (court_id is None or match.court_id == court_id)
            ],
        )
        for match in moved:
            assert match.start_time is not None
            await _place(match.id, match.court_id, match.start_time + timedelta(minutes=minutes))
        await _after_move(tournament_id)
        await write_audit(
            tournament_id,
            None,
            ADMIN,
            None,
            "timetable_shifted",
            None,
            {
                "from": start.isoformat(),
                "minutes": minutes,
                "court_id": court_id,
                "match_count": len(moved),
            },
        )


async def update_breaks(tournament_id: TournamentId, breaks: Breaks) -> None:
    """Change the breaks. No match moves: too early playoffs show up as warnings."""
    async with database.transaction():
        before = (await get_timetable(tournament_id)).breaks
        await database.execute(
            """
            UPDATE kyykka_tournament_config
            SET group_to_playoff_break_min = :group_to_playoff_break_min,
                playoff_round_break_min = :playoff_round_break_min
            WHERE tournament_id = :tournament_id
            """,
            values={"tournament_id": tournament_id, **breaks.model_dump()},
        )
        await write_audit(tournament_id, None, ADMIN, None, "breaks_changed", before, breaks)


async def shift_all_matches(tournament_id: TournamentId, delta: timedelta) -> None:
    """The tournament's start time changed: move the whole timetable along, keeping its shape."""
    await database.execute(
        """
        UPDATE matches SET start_time = start_time + :delta
        FROM rounds, stage_items, stages
        WHERE rounds.id = matches.round_id
            AND stage_items.id = rounds.stage_item_id
            AND stages.id = stage_items.stage_id
            AND stages.tournament_id = :tournament_id
        """,
        values={"tournament_id": tournament_id, "delta": delta},
    )
