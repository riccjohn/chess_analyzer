"""Tests for `/games` (``chess_analyzer/commands/games.py``, not yet
implemented as of this test file -- see
.yaks/chess-analyzer-tui/p7-remaining-commands and
docs/superpowers/specs/2026-08-16-tui-app-design.md -> "Commands
(commands/)": "/games -- lists the game-log table entries with quick
reference to reopen an analysis file.").

Architectural contract under test:

- ``chess_analyzer.commands.games`` exposes:
  - ``run_games(data_dir) -> GamesResult`` -- pure orchestration over a
    ``data_dir: Path`` passed in by the caller (mirrors
    ``storage.get_data_dir()``'s return value, same convention as
    ``commands/analyze.py``'s ``run_analyze``).
  - ``GamesResult`` -- a value object with (at least) ``.status`` and
    ``.rows`` attributes. ``.rows`` is a sequence of row objects, each
    exposing ``.date``, ``.color``, ``.result``, ``.opponent``, and
    ``.notes_file`` -- matching the ``## Game log`` table columns
    (``Date | Color | Result | Opponent | Notes file``) already defined
    in ``profile.md`` (see ``chess_analyzer/storage.py``'s
    ``append_game_log_row``).
- Rows are parsed from ``<data_dir>/profile.md``'s ``## Game log``
  table and returned **in table order** (i.e. the same order
  ``append_game_log_row`` appended them in -- oldest first, since that
  function only ever appends).
- A profile.md with no game-log rows yet (the empty template) returns
  an empty ``.rows`` list, not an error.
- A missing profile.md must not raise.

Every test uses a ``tmp_path``-derived ``data_dir`` -- the real
``~/.local/share/chess-analyzer/`` is never touched.
"""
from __future__ import annotations

import pytest


def _profile_with_rows(template: str, rows: list[str]) -> str:
    header = "|------|-------|--------|----------|------------|\n"
    return template.replace(header, header + "".join(rows))


def test_run_games_empty_log_returns_no_rows(tmp_path, profile_template):
    from chess_analyzer.commands import games

    d = tmp_path / "data"
    d.mkdir()
    (d / "profile.md").write_text(profile_template)

    result = games.run_games(d)

    assert result.rows == []


def test_run_games_returns_single_row_with_all_fields(tmp_path, profile_template):
    from chess_analyzer.commands import games

    seeded = _profile_with_rows(
        profile_template,
        ["| 2026-08-10 | White | 1-0 | Magnus | games/2026-08-10-magnus-analysis.md |\n"],
    )
    d = tmp_path / "data"
    d.mkdir()
    (d / "profile.md").write_text(seeded)

    result = games.run_games(d)

    assert len(result.rows) == 1
    row = result.rows[0]
    assert row.date == "2026-08-10"
    assert row.color == "White"
    assert row.result == "1-0"
    assert row.opponent == "Magnus"
    assert row.notes_file == "games/2026-08-10-magnus-analysis.md"


def test_run_games_returns_multiple_rows_in_table_order(tmp_path, profile_template):
    from chess_analyzer.commands import games

    seeded = _profile_with_rows(
        profile_template,
        [
            "| 2026-08-10 | Black | 0-1 | Anna | games/2026-08-10-anna-analysis.md |\n",
            "| 2026-08-17 | White | 1-0 | Magnus | games/2026-08-17-magnus-analysis.md |\n",
            "| 2026-08-20 | White | 1/2-1/2 | Bobby | games/2026-08-20-bobby-analysis.md |\n",
        ],
    )
    d = tmp_path / "data"
    d.mkdir()
    (d / "profile.md").write_text(seeded)

    result = games.run_games(d)

    assert [row.opponent for row in result.rows] == ["Anna", "Magnus", "Bobby"]
    assert [row.date for row in result.rows] == ["2026-08-10", "2026-08-17", "2026-08-20"]


def test_run_games_reports_ok_status(tmp_path, profile_template):
    from chess_analyzer.commands import games

    d = tmp_path / "data"
    d.mkdir()
    (d / "profile.md").write_text(profile_template)

    result = games.run_games(d)

    assert result.status == "ok"


def test_run_games_missing_profile_does_not_raise(tmp_path):
    from chess_analyzer.commands import games

    d = tmp_path / "data"
    d.mkdir()

    result = games.run_games(d)

    assert result.rows == []


def test_run_games_does_not_include_header_or_separator_as_a_row(
    tmp_path, profile_template
):
    """Sanity check against a naive "every | line is a row" parser --
    the header row ("Date | Color | ...") and the "---" separator line
    must never show up as a game entry.
    """
    from chess_analyzer.commands import games

    seeded = _profile_with_rows(
        profile_template,
        ["| 2026-08-10 | White | 1-0 | Magnus | games/2026-08-10-magnus-analysis.md |\n"],
    )
    d = tmp_path / "data"
    d.mkdir()
    (d / "profile.md").write_text(seeded)

    result = games.run_games(d)

    assert len(result.rows) == 1
    assert all(row.date != "Date" for row in result.rows)
    assert all("---" not in row.date for row in result.rows)
