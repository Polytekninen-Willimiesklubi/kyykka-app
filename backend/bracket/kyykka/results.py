"""Kyykkä match results (spec sections 3 and 5): the result model, validation and the winner.

Pure functions, no database. A game is two rounds per team; the smaller total wins. In a playoff
match a tie after two rounds is decided by a quick replay (1/0) or, in the series final, by
extra rounds that count towards the total, until the totals differ.
"""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

SCORE_MIN = -999
SCORE_MAX = 999  # Typo guard only, not a kyykkä rule (spec section 3.3).
ROUND_START_POINTS = 80  # A higher round value is allowed, but the form asks for confirmation.

Score = int


class MatchKind(StrEnum):
    GROUP = "group"
    PLAYOFF = "playoff"
    FINAL = "final"


class ResultState(StrEnum):
    SCHEDULED = "scheduled"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    DISPUTED = "disputed"
    FINAL = "final"


Outcome = Literal["home", "away", "draw"]


class ExtraRound(BaseModel):
    home_points: Score = Field(ge=SCORE_MIN, le=SCORE_MAX)
    away_points: Score = Field(ge=SCORE_MIN, le=SCORE_MAX)


class KyykkaResult(BaseModel):
    home_r1: Score = Field(ge=SCORE_MIN, le=SCORE_MAX)
    home_r2: Score = Field(ge=SCORE_MIN, le=SCORE_MAX)
    away_r1: Score = Field(ge=SCORE_MIN, le=SCORE_MAX)
    away_r2: Score = Field(ge=SCORE_MIN, le=SCORE_MAX)
    # Quick replay of a tied playoff match (not the final): exactly one 1 and one 0.
    tiebreak_home: Literal[0, 1] | None = None
    tiebreak_away: Literal[0, 1] | None = None
    # Extra rounds of a tied series final, rounds 3, 4, ... in order.
    extra_rounds: list[ExtraRound] = Field(default_factory=list, max_length=20)

    def home_total(self) -> int:
        return self.home_r1 + self.home_r2 + sum(r.home_points for r in self.extra_rounds)

    def away_total(self) -> int:
        return self.away_r1 + self.away_r2 + sum(r.away_points for r in self.extra_rounds)


class InvalidResult(ValueError):
    """The result does not fit the match (e.g. a tied playoff match without a tiebreak)."""


def _has_tiebreak(result: KyykkaResult) -> bool:
    return result.tiebreak_home is not None or result.tiebreak_away is not None


def validate_result(result: KyykkaResult, kind: MatchKind) -> None:
    """Raise InvalidResult unless the result is complete and unambiguous for this kind of match."""
    base_tied = result.home_r1 + result.home_r2 == result.away_r1 + result.away_r2

    if kind is MatchKind.GROUP:
        if _has_tiebreak(result) or result.extra_rounds:
            raise InvalidResult("A group match has no tiebreak or extra rounds")
        return

    if kind is MatchKind.PLAYOFF:
        if result.extra_rounds:
            raise InvalidResult("Only the series final has extra rounds")
        if not base_tied:
            if _has_tiebreak(result):
                raise InvalidResult("A tiebreak is only played when the match is tied")
            return
        if {result.tiebreak_home, result.tiebreak_away} != {0, 1}:
            raise InvalidResult("A tied playoff match needs a tiebreak: exactly one 1 and one 0")
        return

    # Series final: extra rounds until the totals differ, and no more after that.
    if _has_tiebreak(result):
        raise InvalidResult("The series final is decided by extra rounds, not a tiebreak")
    home = result.home_r1 + result.home_r2
    away = result.away_r1 + result.away_r2
    for extra in result.extra_rounds:
        if home != away:
            raise InvalidResult("Extra rounds are only played while the final is tied")
        home += extra.home_points
        away += extra.away_points
    if home == away:
        raise InvalidResult("The final is still tied: enter the next extra round")


def outcome(result: KyykkaResult, kind: MatchKind) -> Outcome:
    """Winner of a valid result. The smaller total wins (spec section 3.1)."""
    home, away = result.home_total(), result.away_total()
    if home < away:
        return "home"
    if away < home:
        return "away"
    if kind is MatchKind.PLAYOFF:
        return "home" if result.tiebreak_home == 1 else "away"
    return "draw"


def bracket_scores(winner: Outcome) -> tuple[int, int]:
    """
    Scores written to Bracket's match (input 1 = home) once a result is final.

    Bracket treats the higher score as the winner and 0-0 as not played, so the outcome is
    encoded as 1-0, 0-1 or 1-1 (draw). The real round scores live in the Kyykkä tables.
    """
    return {"home": (1, 0), "away": (0, 1), "draw": (1, 1)}[winner]
