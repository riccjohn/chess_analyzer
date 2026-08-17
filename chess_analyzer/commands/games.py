"""`/games` orchestration flow.

Parses the ``## Game log`` table out of ``<data_dir>/profile.md`` and
returns its rows in table order (oldest first, matching
``storage.append_game_log_row``'s append-only behavior).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from chess_analyzer import storage


@dataclass
class GameRow:
    date: str
    color: str
    result: str
    opponent: str
    notes_file: str


@dataclass
class GamesResult:
    status: str
    rows: list[GameRow]


def _parse_rows(text: str) -> list[GameRow]:
    game_log_chunk = next(
        (chunk for heading, chunk in storage.split_sections(text) if heading == "Game log"),
        None,
    )
    if game_log_chunk is None:
        return []

    rows: list[GameRow] = []
    for line in game_log_chunk.splitlines()[1:]:
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if len(cells) != 5:
            continue
        date, color, result, opponent, notes_file = cells
        if date == "Date" or set(date) == {"-"}:
            continue
        rows.append(
            GameRow(
                date=date,
                color=color,
                result=result,
                opponent=opponent,
                notes_file=notes_file,
            )
        )
    return rows


def run_games(data_dir: Path) -> GamesResult:
    profile_path = data_dir / "profile.md"
    if not profile_path.exists():
        return GamesResult(status="ok", rows=[])

    return GamesResult(status="ok", rows=_parse_rows(profile_path.read_text()))
