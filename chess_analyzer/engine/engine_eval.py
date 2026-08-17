"""Stockfish-backed PGN analysis for the chess analyzer skill."""
from __future__ import annotations

import argparse
import json
import shutil

import chess
import chess.engine
import chess.pgn

MATE_SCORE = 100000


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


def _find_stockfish() -> str:
    path = shutil.which("stockfish")
    if path is None:
        raise RuntimeError(
            "stockfish not found on PATH. Install it with `brew install stockfish`."
        )
    return path


def analyze_game(pgn_path: str, depth: int = 16) -> list[dict]:
    with open(pgn_path) as f:
        game = chess.pgn.read_game(f)
        if game is None:
            raise ValueError(f"No game found in {pgn_path}")
        if game.errors:
            raise ValueError(f"PGN parse errors in {pgn_path}: {game.errors}")
        if chess.pgn.read_game(f) is not None:
            raise ValueError(
                f"{pgn_path} contains more than one game; this script "
                "analyzes a single game per file — split the file or "
                "pass a single-game PGN."
            )

    with chess.engine.SimpleEngine.popen_uci(_find_stockfish()) as engine:
        board = game.board()
        results = []
        for move in game.mainline_moves():
            mover_color = board.turn
            move_number = board.fullmove_number

            info_before = engine.analyse(board, chess.engine.Limit(depth=depth))
            cp_before = info_before["score"].pov(mover_color).score(
                mate_score=MATE_SCORE
            )
            pv = info_before.get("pv") or []
            best_move = pv[0] if pv else None
            best_move_san = board.san(best_move) if best_move else None
            is_best_move = best_move is not None and move == best_move

            san = board.san(move)
            board.push(move)

            info_after = engine.analyse(board, chess.engine.Limit(depth=depth))
            cp_after = info_after["score"].pov(mover_color).score(
                mate_score=MATE_SCORE
            )

            cp_loss = max(0, cp_before - cp_after)

            results.append(
                {
                    "move_number": move_number,
                    "color": "white" if mover_color == chess.WHITE else "black",
                    "san": san,
                    "cp_before": cp_before,
                    "cp_after": cp_after,
                    "cp_loss": cp_loss,
                    "classification": classify_move(cp_loss, is_best_move),
                    "best_move_san": None if is_best_move else best_move_san,
                }
            )
        return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze a PGN game with Stockfish.")
    parser.add_argument("pgn_path", help="Path to the .pgn file to analyze")
    parser.add_argument("--depth", type=int, default=16, help="Stockfish search depth")
    args = parser.parse_args()

    results = analyze_game(args.pgn_path, depth=args.depth)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
