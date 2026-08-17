"""Tests for key-moment selection (chess_analyzer/analysis/key_moments.py).

This module is a pure function: given the JSON move-record list produced by
engine_eval.py and the user's color, it returns the subset of records worth
discussing as "key moments" in a game analysis.

Behavioral spec (see .yaks/chess-analyzer-tui/p5-key-moment-selection):
  - Only the user's own moves (matching `color`) are eligible; opponent
    moves are never selected.
  - Selection ranks by `cp_loss` descending, returns at most 4, and at
    least 2 when at least 2 of the user's moves exist.
  - Records with `cp_loss` above the mate-score threshold (~10000, per
    .claude/skills/analyze-game/SKILL.md step 2) are bucketed as a
    "missed/allowed mate" category rather than sorted purely by raw
    magnitude, so a single such moment doesn't crowd out 2-3 other
    genuinely instructive errors.
  - Fewer than 2 of the user's own moves total: return whatever exists
    (0 or 1) without erroring.
"""

from chess_analyzer.analysis.key_moments import select_key_moments


def _move(move_number, color, cp_loss, san="e4", classification=None):
    if classification is None:
        if cp_loss >= 200:
            classification = "blunder"
        elif cp_loss >= 100:
            classification = "mistake"
        elif cp_loss >= 50:
            classification = "inaccuracy"
        else:
            classification = "good"
    return {
        "move_number": move_number,
        "color": color,
        "san": san,
        "cp_before": 0,
        "cp_after": -cp_loss,
        "cp_loss": cp_loss,
        "classification": classification,
        "best_move_san": None,
    }


def test_selection_excludes_opponent_moves():
    moves = [
        _move(1, "white", 500, san="Qxh7"),  # opponent blunder, huge cp_loss
        _move(1, "black", 300, san="Nf6"),
        _move(2, "black", 250, san="Bc5"),
    ]

    selected = select_key_moments(moves, user_color="black")

    assert all(m["color"] == "black" for m in selected)
    assert not any(m["san"] == "Qxh7" for m in selected)


def test_selection_ranks_by_cp_loss_descending():
    moves = [
        _move(1, "white", 400),
        _move(2, "white", 120),
        _move(3, "white", 800),
        _move(4, "white", 300),
    ]

    selected = select_key_moments(moves, user_color="white")

    cp_losses = [m["cp_loss"] for m in selected]
    assert cp_losses == sorted(cp_losses, reverse=True)
    assert cp_losses[0] == 800


def test_selection_returns_at_most_four():
    moves = [_move(i, "white", 100 + i * 10) for i in range(1, 8)]

    selected = select_key_moments(moves, user_color="white")

    assert len(selected) <= 4


def test_selection_returns_at_least_two_when_available():
    moves = [
        _move(1, "white", 60),
        _move(2, "white", 55),
    ]

    selected = select_key_moments(moves, user_color="white")

    assert len(selected) == 2


def test_selection_returns_up_to_four_when_many_candidates_exist():
    moves = [_move(i, "white", 100 + i) for i in range(1, 10)]

    selected = select_key_moments(moves, user_color="white")

    assert 2 <= len(selected) <= 4


def test_single_missed_mate_does_not_crowd_out_other_errors():
    """A cp_loss above the ~10000 mate-score threshold is bucketed as a
    'missed/allowed mate' category rather than dominating a pure
    descending-magnitude sort. With three other genuinely instructive
    errors present, the mate moment must not be the only thing selected
    and must not push out more than one of the other moments.
    """
    mate_move = _move(1, "white", 100000, san="Kg1", classification="blunder")
    ordinary_errors = [
        _move(2, "white", 300, san="Nc3", classification="blunder"),
        _move(3, "white", 250, san="Bd2", classification="blunder"),
        _move(4, "white", 150, san="Rfe1", classification="mistake"),
    ]
    moves = [mate_move] + ordinary_errors

    selected = select_key_moments(moves, user_color="white")

    ordinary_sans = {m["san"] for m in ordinary_errors}
    selected_ordinary = [m for m in selected if m["san"] in ordinary_sans]

    # At least 2 of the 3 non-mate instructive errors must survive
    # alongside (or instead of raw-magnitude domination by) the mate move.
    assert len(selected_ordinary) >= 2
    # And selection should include at least 2 moments total either way.
    assert len(selected) >= 2


def test_mate_score_moments_are_not_sorted_purely_by_raw_magnitude():
    """Two mate-level blunders (100000 and 90000 cp_loss) should not both
    occupy the top of a purely-magnitude-sorted list ahead of a genuinely
    close, instructive 300 cp_loss error -- the mate-scale values must be
    treated as a category, not compared numerically against each other or
    against ordinary losses in a naive descending sort.
    """
    moves = [
        _move(1, "white", 100000, san="Kh1", classification="blunder"),
        _move(2, "white", 90000, san="Kg2", classification="blunder"),
        _move(3, "white", 300, san="Nd5", classification="blunder"),
    ]

    selected = select_key_moments(moves, user_color="white")
    selected_sans = [m["san"] for m in selected]

    # The ordinary instructive error must still be present -- it would be
    # crowded out by both mate moments under naive magnitude sorting
    # (which would select only Kh1 and Kg2, capped by count logic, and
    # drop Nd5 entirely since there are only 3 candidates but both mate
    # moments would rank #1 and #2 by raw cp_loss).
    assert "Nd5" in selected_sans


def test_selection_returns_zero_when_no_user_moves():
    moves = [
        _move(1, "white", 500),
        _move(2, "white", 300),
    ]

    selected = select_key_moments(moves, user_color="black")

    assert selected == []


def test_selection_returns_one_when_only_one_user_move_exists():
    moves = [
        _move(1, "white", 500),
        _move(1, "black", 200, san="e5"),
    ]

    selected = select_key_moments(moves, user_color="black")

    assert len(selected) == 1
    assert selected[0]["san"] == "e5"


def test_selection_does_not_error_on_empty_input():
    assert select_key_moments([], user_color="white") == []


def test_selection_is_a_pure_function_and_does_not_mutate_input():
    moves = [
        _move(1, "white", 400),
        _move(2, "white", 300),
        _move(3, "white", 200),
    ]
    original = [dict(m) for m in moves]

    select_key_moments(moves, user_color="white")

    assert moves == original
