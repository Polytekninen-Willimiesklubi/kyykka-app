from typing import Any

import pytest
from pydantic import ValidationError

from bracket.kyykka.result_service import match_kind
from bracket.kyykka.results import (
    InvalidResult,
    KyykkaResult,
    MatchKind,
    bracket_scores,
    outcome,
    validate_result,
)


def result(home: tuple[int, int], away: tuple[int, int], **extra: Any) -> KyykkaResult:
    return KyykkaResult(home_r1=home[0], home_r2=home[1], away_r1=away[0], away_r2=away[1], **extra)


def test_smaller_total_wins_and_negative_scores() -> None:
    # Spec 3.1 example: team 1 -2, team 2 10 -> team 1 wins.
    assert outcome(result((-2, 0), (5, 5)), MatchKind.GROUP) == "home"
    assert outcome(result((30, 40), (20, 30)), MatchKind.GROUP) == "away"
    assert outcome(result((30, 40), (35, 35)), MatchKind.GROUP) == "draw"


def test_group_match_has_no_tiebreak_or_extra_rounds() -> None:
    validate_result(result((30, 40), (35, 35)), MatchKind.GROUP)
    with pytest.raises(InvalidResult):
        validate_result(
            result((30, 40), (35, 35), tiebreak_home=1, tiebreak_away=0), MatchKind.GROUP
        )
    with pytest.raises(InvalidResult):
        validate_result(
            result((30, 40), (35, 35), extra_rounds=[{"home_points": 1, "away_points": 2}]),
            MatchKind.GROUP,
        )


@pytest.mark.parametrize(
    ("tiebreak", "valid", "winner"),
    [
        ({"tiebreak_home": 1, "tiebreak_away": 0}, True, "home"),
        ({"tiebreak_home": 0, "tiebreak_away": 1}, True, "away"),
        ({}, False, None),
        ({"tiebreak_home": 1, "tiebreak_away": 1}, False, None),
        ({"tiebreak_home": 0, "tiebreak_away": 0}, False, None),
        ({"tiebreak_home": 1}, False, None),
    ],
)
def test_tied_playoff_needs_quick_replay(
    tiebreak: dict[str, int], valid: bool, winner: str | None
) -> None:
    tied = result((30, 40), (35, 35), **tiebreak)
    if not valid:
        with pytest.raises(InvalidResult):
            validate_result(tied, MatchKind.PLAYOFF)
        return
    validate_result(tied, MatchKind.PLAYOFF)
    assert outcome(tied, MatchKind.PLAYOFF) == winner


def test_untied_playoff_rejects_tiebreak_and_extra_rounds() -> None:
    validate_result(result((30, 30), (35, 35)), MatchKind.PLAYOFF)
    with pytest.raises(InvalidResult):
        validate_result(
            result((30, 30), (35, 35), tiebreak_home=1, tiebreak_away=0), MatchKind.PLAYOFF
        )
    with pytest.raises(InvalidResult):
        validate_result(
            result((30, 40), (35, 35), extra_rounds=[{"home_points": 1, "away_points": 2}]),
            MatchKind.PLAYOFF,
        )


def test_final_extra_rounds_until_decided() -> None:
    tied = result((30, 40), (35, 35))
    with pytest.raises(InvalidResult, match="still tied"):
        validate_result(tied, MatchKind.FINAL)

    third_round = result((30, 40), (35, 35), extra_rounds=[{"home_points": 10, "away_points": 12}])
    validate_result(third_round, MatchKind.FINAL)
    assert outcome(third_round, MatchKind.FINAL) == "home"

    # Third round tied too: a fourth round decides.
    with pytest.raises(InvalidResult, match="still tied"):
        validate_result(
            result((30, 40), (35, 35), extra_rounds=[{"home_points": 10, "away_points": 10}]),
            MatchKind.FINAL,
        )
    fourth_round = result(
        (30, 40),
        (35, 35),
        extra_rounds=[
            {"home_points": 10, "away_points": 10},
            {"home_points": 8, "away_points": 5},
        ],
    )
    validate_result(fourth_round, MatchKind.FINAL)
    assert outcome(fourth_round, MatchKind.FINAL) == "away"

    # No extra round after the final is decided, and no quick replay in the final.
    with pytest.raises(InvalidResult):
        validate_result(
            result((30, 40), (30, 35), extra_rounds=[{"home_points": 1, "away_points": 2}]),
            MatchKind.FINAL,
        )
    with pytest.raises(InvalidResult):
        validate_result(
            result((30, 40), (35, 35), tiebreak_home=1, tiebreak_away=0), MatchKind.FINAL
        )


@pytest.mark.parametrize("value", [-1000, 1000])
def test_score_bounds(value: int) -> None:
    with pytest.raises(ValidationError):
        result((value, 0), (0, 0))


def test_score_bounds_accept_limits() -> None:
    result((-999, 999), (0, 0))


def test_bracket_scores_encode_the_outcome() -> None:
    assert bracket_scores("home") == (1, 0)
    assert bracket_scores("away") == (0, 1)
    assert bracket_scores("draw") == (1, 1)


def test_match_kind() -> None:
    assert match_kind("ROUND_ROBIN", 5, 9) is MatchKind.GROUP
    assert match_kind("SINGLE_ELIMINATION", 5, 9) is MatchKind.PLAYOFF
    assert match_kind("SINGLE_ELIMINATION", 9, 9) is MatchKind.FINAL
