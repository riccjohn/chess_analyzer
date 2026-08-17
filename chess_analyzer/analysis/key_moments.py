"""Pure selection of "key moments" from a game's move-record list.

See .yaks/chess-analyzer-tui/p5-key-moment-selection and
.claude/skills/analyze-game/SKILL.md step 2 for the behavioral spec.
"""

MATE_SCORE_THRESHOLD = 10000
MAX_MOMENTS = 4


def select_key_moments(moves, user_color):
    """Return the subset of `moves` worth discussing as key moments.

    `moves` is the JSON move-record list produced by engine_eval.py.
    `user_color` is "white" or "black". Only records whose `color`
    matches `user_color` are eligible. The input list is never mutated.
    """
    user_moves = [m for m in moves if m["color"] == user_color]

    mate_moments = sorted(
        (m for m in user_moves if m["cp_loss"] > MATE_SCORE_THRESHOLD),
        key=lambda m: m["cp_loss"],
        reverse=True,
    )
    ordinary = sorted(
        (m for m in user_moves if m["cp_loss"] <= MATE_SCORE_THRESHOLD),
        key=lambda m: m["cp_loss"],
        reverse=True,
    )

    selected = []
    if mate_moments:
        selected.append(mate_moments[0])

    remaining_slots = MAX_MOMENTS - len(selected)
    selected.extend(ordinary[:remaining_slots])

    return selected
