"""Stockfish-backed PGN analysis for the chess analyzer skill."""
from __future__ import annotations


def classify_move(cp_loss: int, is_best_move: bool) -> str:
    """Classify a move by centipawn loss from the mover's point of view.

    cp_loss is (eval before the move) - (eval after the move), both from
    the mover's perspective, in centipawns, using python-chess's mate-score
    conversion so missed/allowed mates naturally produce a large cp_loss.
    """
    if is_best_move:
        return "best"
    if cp_loss >= 200:
        return "blunder"
    if cp_loss >= 100:
        return "mistake"
    if cp_loss >= 50:
        return "inaccuracy"
    return "good"
