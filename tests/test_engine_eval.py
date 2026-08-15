import sys
from pathlib import Path

import pytest

sys.path.insert(
    0, str(Path(__file__).parent.parent / ".claude/skills/analyze-game/scripts")
)

from engine_eval import classify_move


def test_classify_move_best_move_overrides_cp_loss():
    assert classify_move(cp_loss=0, is_best_move=True) == "best"


def test_classify_move_blunder():
    assert classify_move(cp_loss=250, is_best_move=False) == "blunder"


def test_classify_move_mistake():
    assert classify_move(cp_loss=150, is_best_move=False) == "mistake"


def test_classify_move_inaccuracy():
    assert classify_move(cp_loss=75, is_best_move=False) == "inaccuracy"


def test_classify_move_good():
    assert classify_move(cp_loss=10, is_best_move=False) == "good"


def test_classify_move_boundary_values_use_lower_bucket():
    assert classify_move(cp_loss=200, is_best_move=False) == "blunder"
    assert classify_move(cp_loss=100, is_best_move=False) == "mistake"
    assert classify_move(cp_loss=50, is_best_move=False) == "inaccuracy"


import json
import subprocess

FIXTURE = Path(__file__).parent / "fixtures" / "scholars_mate.pgn"
SCRIPT = (
    Path(__file__).parent.parent
    / ".claude/skills/analyze-game/scripts/engine_eval.py"
)


def test_analyze_game_flags_the_scholars_mate_blunder():
    from engine_eval import analyze_game

    results = analyze_game(str(FIXTURE), depth=10)

    blunder_move = next(
        r for r in results if r["move_number"] == 3 and r["color"] == "black"
    )
    assert blunder_move["san"] == "Nf6"
    assert blunder_move["classification"] == "blunder"


def test_cli_outputs_valid_json():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(FIXTURE), "--depth", "10"],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(result.stdout)
    assert isinstance(data, list)
    assert len(data) == 7  # 7 half-moves in the fixture game
    assert all("classification" in move for move in data)
    expected_keys = {
        "move_number", "color", "san", "cp_before", "cp_after",
        "cp_loss", "classification", "best_move_san",
    }
    assert all(set(move) == expected_keys for move in data)


def test_analyze_game_raises_on_malformed_pgn():
    from engine_eval import analyze_game

    malformed = Path(__file__).parent / "fixtures" / "malformed.pgn"
    with pytest.raises(ValueError):
        analyze_game(str(malformed), depth=10)


def test_analyze_game_raises_on_multi_game_pgn():
    from engine_eval import analyze_game

    two_games = Path(__file__).parent / "fixtures" / "two_games.pgn"
    with pytest.raises(ValueError):
        analyze_game(str(two_games), depth=10)
