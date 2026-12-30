from zoneinfo import ZoneInfo

from heliclockter import datetime_utc, timedelta

from bracket.kyykka.timetable import PlacedMatch, find_warnings

START = datetime_utc(2027, 3, 1, 8, 0, tzinfo=ZoneInfo("UTC"))


def placed(match_id: int, court: int, minute: int, teams: str, phase: int = 0) -> PlacedMatch:
    return PlacedMatch(
        id=match_id,
        court_id=court,
        start=START + timedelta(minutes=minute),
        duration=timedelta(minutes=30),
        phase=phase,
        participants=frozenset(teams),
    )


def warnings(*matches: PlacedMatch) -> list[tuple[str, list[int]]]:
    found = find_warnings(list(matches), timedelta(minutes=60), timedelta(minutes=15))
    return [(w.type, [int(i) for i in w.match_ids]) for w in found]


def test_back_to_back_is_fine() -> None:
    assert warnings(placed(1, 1, 0, "ab"), placed(2, 1, 30, "ab")) == []


def test_overlaps() -> None:
    assert warnings(placed(1, 1, 0, "ab"), placed(2, 1, 15, "cd")) == [("field_overlap", [1, 2])]
    assert warnings(placed(1, 1, 0, "ab"), placed(2, 2, 15, "bc")) == [("team_overlap", [1, 2])]


def test_playoffs_need_their_breaks() -> None:
    group = placed(1, 1, 0, "ab")
    assert warnings(group, placed(2, 1, 90, "cd", 1), placed(3, 1, 135, "ef", 2)) == []
    assert warnings(group, placed(2, 2, 75, "cd", 1)) == [("phase_too_early", [2])]
    assert warnings(group, placed(2, 1, 90, "cd", 1), placed(3, 2, 130, "ef", 2)) == [
        ("phase_too_early", [3])
    ]
