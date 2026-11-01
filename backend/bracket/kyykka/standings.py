"""Group standings and tie-breaks (spec section 6).

Pure functions without a database, so every rule can be unit tested directly.

1. Series points: win 2, draw 1, loss 0. Only final results count.
2. Two teams level on points: the head-to-head match decides; if it was a draw, OKA.
3. Three or more teams level on points: OKA, the average of a team's game points (round 1 +
   round 2) over its group matches. Smaller is better. If OKA leaves exactly two of them level,
   their head-to-head match decides (decided 2026-11-01).
4. Anything still level is an unresolved tie. The system never draws lots: the admin orders the
   teams. A decision is needed only when the tie touches a playoff place, i.e. who advances or
   in which position (decided 2026-11-01). Lower ties are shown as a shared position.
"""

from collections.abc import Sequence
from fractions import Fraction
from typing import Literal

from pydantic import BaseModel

from bracket.utils.id_types import TeamId

DecidedBy = Literal["points", "head_to_head", "oka", "admin"]
GroupStatus = Literal["in_progress", "complete", "needs_admin_decision"]


class GroupMatch(BaseModel):
    home_team_id: TeamId
    away_team_id: TeamId
    # Game points (round 1 + round 2) once the result is final; None before that.
    home_points: int | None
    away_points: int | None

    @property
    def is_final(self) -> bool:
        return self.home_points is not None and self.away_points is not None


class StandingRow(BaseModel):
    team_id: TeamId
    position: int  # 1-based; teams in an unresolved tie share the position of the first of them
    shared: bool
    played: int
    wins: int
    draws: int
    losses: int
    points: int
    game_points: int
    # Average game points per match; None before the first final match.
    oka: float | None
    # What put the team in this place relative to the teams level with it on points.
    decided_by: DecidedBy


class GroupStanding(BaseModel):
    status: GroupStatus
    rows: list[StandingRow]
    # Unresolved ties the admin has to order before the playoffs can be formed.
    ties_to_decide: list[list[TeamId]]


class _Stats:
    def __init__(self) -> None:
        self.played = 0
        self.wins = 0
        self.draws = 0
        self.losses = 0
        self.game_points = 0

    @property
    def points(self) -> int:
        return 2 * self.wins + self.draws

    @property
    def oka(self) -> Fraction | None:
        return Fraction(self.game_points, self.played) if self.played else None


def _statistics(team_ids: Sequence[TeamId], matches: Sequence[GroupMatch]) -> dict[TeamId, _Stats]:
    stats = {team_id: _Stats() for team_id in team_ids}
    for match in matches:
        if match.home_points is None or match.away_points is None:
            continue
        for team, own, other in (
            (match.home_team_id, match.home_points, match.away_points),
            (match.away_team_id, match.away_points, match.home_points),
        ):
            if team not in stats:
                continue
            team_stats = stats[team]
            team_stats.played += 1
            team_stats.game_points += own
            if own < other:
                team_stats.wins += 1
            elif own == other:
                team_stats.draws += 1
            else:
                team_stats.losses += 1
    return stats


def _head_to_head(
    first: TeamId, second: TeamId, matches: Sequence[GroupMatch]
) -> list[TeamId] | None:
    """The two teams in order if their final match had a winner, otherwise None."""
    for match in matches:
        if {match.home_team_id, match.away_team_id} != {first, second} or not match.is_final:
            continue
        assert match.home_points is not None and match.away_points is not None
        if match.home_points < match.away_points:
            return [match.home_team_id, match.away_team_id]
        if match.away_points < match.home_points:
            return [match.away_team_id, match.home_team_id]
        return None
    return None


# A block is a run of teams in standing order; more than one team means an unresolved tie.
Block = tuple[list[TeamId], DecidedBy]


def _one_by_one(teams: list[TeamId], decided_by: DecidedBy) -> list[Block]:
    """Teams in a decided order, each in its own place."""
    return [([team], decided_by) for team in teams]


def _by_oka(teams: list[TeamId], stats: dict[TeamId, _Stats]) -> list[list[TeamId]]:
    """Teams grouped by equal OKA, best (smallest) first; teams without matches come last."""
    groups: dict[Fraction | None, list[TeamId]] = {}
    for team in teams:
        groups.setdefault(stats[team].oka, []).append(team)
    ordered = sorted(oka for oka in groups if oka is not None)
    return [groups[oka] for oka in ordered] + ([groups[None]] if None in groups else [])


def _break_tie(
    teams: list[TeamId], stats: dict[TeamId, _Stats], matches: Sequence[GroupMatch]
) -> list[Block]:
    """Order teams that are level on series points (rules 2 and 3)."""
    if len(teams) == 1:
        return [(teams, "points")]
    if len(teams) == 2:
        winner_first = _head_to_head(teams[0], teams[1], matches)
        if winner_first is not None:
            return _one_by_one(winner_first, "head_to_head")

    blocks: list[Block] = []
    for level in _by_oka(teams, stats):
        if len(level) == 1:
            blocks.append((level, "oka"))
        elif len(level) == 2 and len(teams) > 2:
            # Decided 2026-11-01: two teams left level after OKA play off head-to-head.
            winner_first = _head_to_head(level[0], level[1], matches)
            if winner_first is None:
                blocks.append((level, "oka"))
            else:
                blocks += _one_by_one(winner_first, "head_to_head")
        else:
            blocks.append((level, "oka"))
    return blocks


def _apply_decisions(blocks: list[Block], decisions: Sequence[Sequence[TeamId]]) -> list[Block]:
    """An admin decision applies only to exactly the same set of tied teams."""
    by_set = {frozenset(order): list(order) for order in decisions}
    result: list[Block] = []
    for teams, decided_by in blocks:
        order = by_set.get(frozenset(teams)) if len(teams) > 1 else None
        if order is None:
            result.append((teams, decided_by))
        else:
            result += _one_by_one(order, "admin")
    return result


def group_standing(
    team_ids: Sequence[TeamId],
    matches: Sequence[GroupMatch],
    qualifiers: int,
    decisions: Sequence[Sequence[TeamId]] = (),
) -> GroupStanding:
    """
    Standing of one group.

    `team_ids` in group slot order (used for a stable order of shared positions), `qualifiers`
    is how many teams of this group advance, `decisions` are the admin's orders of tied teams.
    """
    stats = _statistics(team_ids, matches)
    by_points: dict[int, list[TeamId]] = {}
    for team in team_ids:
        by_points.setdefault(stats[team].points, []).append(team)

    blocks: list[Block] = []
    for points in sorted(by_points, reverse=True):
        blocks += _break_tie(by_points[points], stats, matches)
    blocks = _apply_decisions(blocks, decisions)

    rows: list[StandingRow] = []
    ties_to_decide: list[list[TeamId]] = []
    position = 1
    for teams, decided_by in blocks:
        if len(teams) > 1 and position <= qualifiers:
            ties_to_decide.append(teams)
        for team in teams:
            team_stats = stats[team]
            oka = team_stats.oka
            rows.append(
                StandingRow(
                    team_id=team,
                    position=position,
                    shared=len(teams) > 1,
                    played=team_stats.played,
                    wins=team_stats.wins,
                    draws=team_stats.draws,
                    losses=team_stats.losses,
                    points=team_stats.points,
                    game_points=team_stats.game_points,
                    oka=float(oka) if oka is not None else None,
                    decided_by=decided_by,
                )
            )
        position += len(teams)

    complete = bool(matches) and all(match.is_final for match in matches)
    if not complete:
        # Ties during the group stage are shown as shared positions; no decision yet.
        return GroupStanding(status="in_progress", rows=rows, ties_to_decide=[])
    status: GroupStatus = "needs_admin_decision" if ties_to_decide else "complete"
    return GroupStanding(status=status, rows=rows, ties_to_decide=ties_to_decide)
