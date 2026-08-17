"""`/analyze` orchestration flow.

Pure orchestration: this module never talks to Stockfish or an LLM
directly. It delegates to ``chess_analyzer.engine.engine_eval.analyze_game``
for per-move cp-loss data, ``chess_analyzer.analysis.key_moments`` for
deterministic key-moment selection, an injected ``Provider`` for the two
LLM calls (analysis body, then profile-update prose), and
``chess_analyzer.storage`` for every edit to ``profile.md``.

See docs/superpowers/specs/2026-08-16-tui-app-design.md ->
"Analyze flow (commands/analyze.py)" for the behavioral spec.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import chess.pgn

from chess_analyzer import storage
from chess_analyzer.analysis.key_moments import select_key_moments
from chess_analyzer.engine import engine_eval
from chess_analyzer.llm.base import Provider, ProviderError

ANALYSIS_SYSTEM_PROMPT = (
    "You are a chess coach writing a plain-English analysis of a beginner's "
    "game for a rolling player profile. Use the provided PGN, the "
    "pre-selected key moments (with centipawn loss and classification), and "
    "the current player profile to avoid over- or under-explaining concepts "
    "already introduced. Structure the response as Markdown with a title, "
    "color/result summary, a 'Key moments' section discussing only the "
    "user's own moves, and a 'Takeaways for next game' section."
)

PROFILE_UPDATE_SYSTEM_PROMPT = (
    "You maintain a rolling chess player profile (profile.md). Given the "
    "current profile and the analysis just written for a new game, return "
    "only the updated prose for the sections that changed, each introduced "
    "by its '## Heading' line (e.g. '## Recurring weaknesses', "
    "'## Strengths', '## Opening tendencies', '## Concepts explained'). Do "
    "not include the '## Game log' or '## Player identity' sections, and do "
    "not repeat sections that have nothing new to add."
)

@dataclass
class AnalyzeResult:
    status: str
    message: str
    pgn_path: Path | None
    analysis_path: Path | None
    profile_warning: str | None = None


def _slugify(name: str) -> str:
    slug = name.strip().lower().replace(" ", "-")
    return re.sub(r"[^a-z0-9-]", "", slug)


def _parse_sections(text: str) -> dict[str, str]:
    """Split LLM prose of the form '## Heading\\nbody\\n\\n## Heading2\\n...'
    into a {heading: body} dict for storage.merge_profile_sections().
    """
    sections: dict[str, str] = {}
    for heading, chunk in storage.split_sections(text):
        if heading is None:
            continue
        _, _, body = chunk.partition("\n")
        sections[heading] = body.strip("\n")
    return sections


def _build_analysis_prompt(
    pgn_text: str,
    key_moments: list[dict],
    profile_text: str,
    user_color: str,
    result: str,
    today: date,
) -> str:
    moments_lines = "\n".join(
        f"- Move {m['move_number']} ({m['color']}) {m['san']}: "
        f"cp_loss={m['cp_loss']}, classification={m['classification']}, "
        f"best_move={m['best_move_san']}"
        for m in key_moments
    )
    return (
        f"User played: {user_color}\n"
        f"Result: {result}\n"
        f"Date: {today.isoformat()}\n\n"
        f"Game PGN:\n{pgn_text}\n\n"
        f"Selected key moments:\n{moments_lines}\n\n"
        f"Current player profile (profile.md):\n{profile_text}\n"
    )


def _build_profile_update_prompt(profile_text: str, analysis_body: str) -> str:
    return (
        f"Current player profile (profile.md):\n{profile_text}\n\n"
        f"Analysis just written for the new game:\n{analysis_body}\n"
    )


def run_analyze(
    pgn_text: str,
    *,
    user_color: str,
    provider: Provider,
    data_dir: Path,
    depth: int = 16,
    today: date | None = None,
) -> AnalyzeResult:
    if today is None:
        today = date.today()

    game = chess.pgn.read_game(io.StringIO(pgn_text))
    headers = game.headers if game is not None else {}
    white = headers.get("White", "")
    black = headers.get("Black", "")
    result = headers.get("Result", "*")
    opponent = black if user_color == "white" else white
    slug = _slugify(opponent)

    games_dir = data_dir / "games"
    games_dir.mkdir(exist_ok=True)
    pgn_path = games_dir / f"{today.isoformat()}-{slug}.pgn"
    pgn_path.write_text(pgn_text)

    move_records = engine_eval.analyze_game(str(pgn_path), depth=depth)

    if not move_records:
        pgn_path.unlink()
        return AnalyzeResult(
            status="nothing_to_analyze",
            message="No moves found in the PGN; nothing to analyze.",
            pgn_path=None,
            analysis_path=None,
            profile_warning=None,
        )

    key_moments = select_key_moments(move_records, user_color)

    profile_path = data_dir / "profile.md"
    profile_text = profile_path.read_text()

    analysis_prompt = _build_analysis_prompt(
        pgn_text, key_moments, profile_text, user_color, result, today
    )
    analysis_body = provider.generate(analysis_prompt, system=ANALYSIS_SYSTEM_PROMPT)

    analysis_path = games_dir / f"{today.isoformat()}-{slug}-analysis.md"
    analysis_path.write_text(analysis_body)

    storage.append_game_log_row(
        profile_path,
        date=today.isoformat(),
        color=user_color.capitalize(),
        result=result,
        opponent=opponent,
        notes_file=f"games/{analysis_path.name}",
    )

    profile_warning = None
    try:
        profile_update_prompt = _build_profile_update_prompt(profile_text, analysis_body)
        profile_update_text = provider.generate(
            profile_update_prompt, system=PROFILE_UPDATE_SYSTEM_PROMPT
        )
        updates = _parse_sections(profile_update_text)
        storage.merge_profile_sections(profile_path, updates)
    except ProviderError as exc:
        profile_warning = f"Profile update skipped: {exc}"

    return AnalyzeResult(
        status="ok",
        message="Analysis complete.",
        pgn_path=pgn_path,
        analysis_path=analysis_path,
        profile_warning=profile_warning,
    )
