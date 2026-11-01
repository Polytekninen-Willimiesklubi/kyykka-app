"""Group standings (spec section 6): one test per rule branch."""

from itertools import combinations

from bracket.kyykka.standings import GroupMatch, GroupStanding, group_standing
from bracket.utils.id_types import TeamId

A, B, C, D, E = (TeamId(i) for i in range(1, 6))
NAMES = {A: "A", B: "B", C: "C", D: "D", E: "E"}


def game(
    home: TeamId, away: TeamId, home_points: int | None, away_points: int | None
) -> GroupMatch:
    return GroupMatch(
        home_team_id=home, away_team_id=away, home_points=home_points, away_points=away_points
    )


def round_robin(
    teams: list[TeamId], results: dict[tuple[TeamId, TeamId], tuple[int, int]]
) -> list[GroupMatch]:
    return [game(h, a, *results[(h, a)]) for h, a in combinations(teams, 2)]


def order(standing: GroupStanding) -> list[tuple[str, int, str]]:
    return [(NAMES[row.team_id], row.position, row.decided_by) for row in standing.rows]


def test_series_points_and_statistics() -> None:
    standing = group_standing(
        [A, B, C],
        [game(A, B, 20, 30), game(B, C, 25, 25), game(C, A, -2, 10)],
        qualifiers=1,
    )
    assert standing.status == "complete"
    assert order(standing) == [("C", 1, "points"), ("A", 2, "points"), ("B", 3, "points")]
    c, a, b = standing.rows
    assert (c.played, c.wins, c.draws, c.losses, c.points, c.game_points) == (2, 1, 1, 0, 3, 23)
    assert c.oka == 11.5
    assert (a.wins, a.losses, a.points, a.game_points, a.oka) == (1, 1, 2, 30, 15.0)
    assert (b.draws, b.losses, b.points, b.oka) == (1, 1, 1, 27.5)


def test_two_level_head_to_head_decides_over_oka() -> None:
    # A and B 4 points, C and D 2 points. B has the better OKA, but A beat B; D beat C.
    matches = round_robin(
        [A, B, C, D],
        {
            (A, B): (40, 41),
            (A, C): (50, 10),
            (A, D): (50, 60),
            (B, C): (0, 10),
            (B, D): (0, 1),
            (C, D): (30, 20),
        },
    )
    standing = group_standing([A, B, C, D], matches, qualifiers=2)
    assert [r.points for r in standing.rows] == [4, 4, 2, 2]
    assert standing.rows[1].oka is not None and standing.rows[0].oka is not None
    assert standing.rows[1].oka < standing.rows[0].oka
    assert order(standing) == [
        ("A", 1, "head_to_head"),
        ("B", 2, "head_to_head"),
        ("D", 3, "head_to_head"),
        ("C", 4, "head_to_head"),
    ]
    assert standing.status == "complete"


def test_two_level_head_to_head_draw_then_oka() -> None:
    standing = group_standing(
        [A, B, C],
        [game(A, B, 30, 30), game(A, C, 20, 40), game(B, C, 10, 40)],
        qualifiers=2,
    )
    # A and B: 3 points each, their match was a draw; B has the smaller OKA (20 < 25).
    assert order(standing) == [("B", 1, "oka"), ("A", 2, "oka"), ("C", 3, "points")]
    assert standing.status == "complete"


def test_two_level_draw_and_same_oka_needs_admin() -> None:
    standing = group_standing(
        [A, B, C],
        [game(A, B, 30, 30), game(A, C, 20, 40), game(B, C, 20, 40)],
        qualifiers=1,
    )
    assert order(standing) == [("A", 1, "oka"), ("B", 1, "oka"), ("C", 3, "points")]
    assert [row.shared for row in standing.rows] == [True, True, False]
    assert standing.status == "needs_admin_decision"
    assert standing.ties_to_decide == [[A, B]]


def test_three_level_oka_ignores_head_to_head() -> None:
    # A beats B, B beats C, C beats A: all 2 points. OKA: C 25.5, A 30, B 35.
    matches = round_robin([A, B, C], {(A, B): (30, 40), (A, C): (30, 20), (B, C): (30, 31)})
    standing = group_standing([A, B, C], matches, qualifiers=2)
    assert [r.points for r in standing.rows] == [2, 2, 2]
    assert order(standing) == [("C", 1, "oka"), ("A", 2, "oka"), ("B", 3, "oka")]
    assert standing.status == "complete"


def test_three_level_two_left_after_oka_play_off_head_to_head() -> None:
    # A beat B, B beat C, C beat A: all 2 points. OKA: C 20, A 27.5, B 27.5; A beat B.
    matches = round_robin([A, B, C], {(A, B): (25, 35), (A, C): (30, 10), (B, C): (20, 30)})
    standing = group_standing([A, B, C], matches, qualifiers=3)
    assert [r.points for r in standing.rows] == [2, 2, 2]
    assert [r.oka for r in standing.rows] == [20.0, 27.5, 27.5]
    assert order(standing) == [
        ("C", 1, "oka"),
        ("A", 2, "head_to_head"),
        ("B", 3, "head_to_head"),
    ]
    assert standing.status == "complete"


def test_three_level_two_left_after_oka_draw_needs_admin() -> None:
    # A, B and C 4 points. C has the best OKA; A and B the same OKA, and they drew each other.
    matches = round_robin(
        [A, B, C, D],
        {
            (A, B): (40, 40),
            (A, C): (30, 30),
            (A, D): (20, 35),
            (B, C): (30, 30),
            (B, D): (20, 35),
            (C, D): (20, 25),
        },
    )
    standing = group_standing([A, B, C, D], matches, qualifiers=2)
    assert [r.points for r in standing.rows] == [4, 4, 4, 0]
    assert [r.oka for r in standing.rows[:3]] == [80 / 3, 30.0, 30.0]
    assert order(standing)[:3] == [("C", 1, "oka"), ("A", 2, "oka"), ("B", 2, "oka")]
    assert standing.status == "needs_admin_decision"
    assert standing.ties_to_decide == [[A, B]]


def test_three_level_same_oka_needs_admin() -> None:
    matches = round_robin([A, B, C], {(A, B): (30, 40), (A, C): (40, 30), (B, C): (30, 40)})
    standing = group_standing([A, B, C], matches, qualifiers=2)
    assert {r.oka for r in standing.rows} == {35.0}
    assert [r.position for r in standing.rows] == [1, 1, 1]
    assert standing.status == "needs_admin_decision"
    assert standing.ties_to_decide == [[A, B, C]]


def test_oka_compared_exactly() -> None:
    # A: 100 over 3 matches, B: 100 over 3: equal as fractions, not just after rounding.
    matches = [
        game(A, C, 33, 50),
        game(A, D, 33, 50),
        game(A, E, 34, 50),
        game(B, C, 33, 50),
        game(B, D, 34, 50),
        game(B, E, 33, 50),
        game(A, B, 30, 30),
        game(C, D, 1, 2),
        game(C, E, 1, 2),
        game(D, E, 1, 2),
    ]
    standing = group_standing([A, B, C, D, E], matches, qualifiers=2)
    assert order(standing)[:2] == [("A", 1, "oka"), ("B", 1, "oka")]
    assert standing.status == "needs_admin_decision"


def test_tie_below_playoff_places_needs_no_decision() -> None:
    matches = round_robin(
        [A, B, C, D],
        {
            (A, B): (10, 20),
            (A, C): (10, 20),
            (A, D): (10, 20),
            (B, C): (10, 20),
            (B, D): (10, 20),
            (C, D): (30, 30),
        },
    )
    standing = group_standing([A, B, C, D], matches, qualifiers=2)
    assert order(standing) == [
        ("A", 1, "points"),
        ("B", 2, "points"),
        ("C", 3, "oka"),
        ("D", 3, "oka"),
    ]
    assert standing.status == "complete"
    assert standing.ties_to_decide == []


def test_tie_across_the_playoff_line_needs_decision() -> None:
    matches = round_robin(
        [A, B, C, D],
        {
            (A, B): (10, 20),
            (A, C): (10, 20),
            (A, D): (10, 20),
            (B, C): (30, 30),
            (B, D): (10, 20),
            (C, D): (10, 20),
        },
    )
    standing = group_standing([A, B, C, D], matches, qualifiers=2)
    assert order(standing)[1:3] == [("B", 2, "oka"), ("C", 2, "oka")]
    assert standing.ties_to_decide == [[B, C]]
    assert standing.status == "needs_admin_decision"


def test_admin_decision_orders_the_tie() -> None:
    matches = round_robin([A, B, C], {(A, B): (30, 40), (A, C): (40, 30), (B, C): (30, 40)})
    standing = group_standing([A, B, C], matches, qualifiers=2, decisions=[[C, A, B]])
    assert order(standing) == [("C", 1, "admin"), ("A", 2, "admin"), ("B", 3, "admin")]
    assert standing.status == "complete"


def test_admin_decision_for_another_tie_is_ignored() -> None:
    # The decision was made for A and B only; after a result change all three are level.
    matches = round_robin([A, B, C], {(A, B): (30, 40), (A, C): (40, 30), (B, C): (30, 40)})
    standing = group_standing([A, B, C], matches, qualifiers=2, decisions=[[B, A]])
    assert standing.status == "needs_admin_decision"
    assert standing.ties_to_decide == [[A, B, C]]


def test_group_in_progress() -> None:
    matches = [game(A, B, 30, 30), game(A, C, None, None), game(B, C, None, None)]
    standing = group_standing([A, B, C], matches, qualifiers=1)
    assert standing.status == "in_progress"
    assert standing.ties_to_decide == []
    assert order(standing) == [("A", 1, "oka"), ("B", 1, "oka"), ("C", 3, "points")]
    assert standing.rows[2].played == 0
    assert standing.rows[2].oka is None


def test_nothing_played_yet() -> None:
    standing = group_standing([A, B], [game(A, B, None, None)], qualifiers=1)
    assert standing.status == "in_progress"
    assert [r.position for r in standing.rows] == [1, 1]


def test_negative_points_and_odd_group() -> None:
    # Five teams (an odd group, like 7 + 6 groups): everyone plays four matches.
    teams = [A, B, C, D, E]
    results = {pair: (-2, 10) for pair in combinations(teams, 2)}
    standing = group_standing(teams, round_robin(teams, results), qualifiers=2)
    assert [r.played for r in standing.rows] == [4] * 5
    assert order(standing) == [
        ("A", 1, "points"),
        ("B", 2, "points"),
        ("C", 3, "points"),
        ("D", 4, "points"),
        ("E", 5, "points"),
    ]
    assert standing.rows[0].oka == -2.0
    assert standing.status == "complete"
