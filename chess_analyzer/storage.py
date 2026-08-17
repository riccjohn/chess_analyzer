"""Persistent storage for chess-analyzer.

Data lives at ``~/.local/share/chess-analyzer/`` (``profile.md`` and a
``games/`` directory). This module handles resolving that directory,
one-time non-destructive migration from the old repo-relative location,
and merging updates into ``profile.md`` without disturbing unrelated
sections.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path


def get_data_dir() -> Path:
    return Path.home() / ".local" / "share" / "chess-analyzer"


def migrate_legacy_data(
    source_dir: Path | None = None, data_dir: Path | None = None
) -> None:
    if source_dir is None:
        source_dir = Path.cwd()
    if data_dir is None:
        data_dir = get_data_dir()

    source_profile = source_dir / "profile.md"
    dest_profile = data_dir / "profile.md"
    if source_profile.exists() and not dest_profile.exists():
        data_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_profile, dest_profile)

    source_games = source_dir / "games"
    dest_games = data_dir / "games"
    if source_games.is_dir() and not dest_games.exists():
        data_dir.mkdir(parents=True, exist_ok=True)
        shutil.copytree(source_games, dest_games)


_HEADING_RE = re.compile(r"^## (.+)\n", re.MULTILINE)


def split_sections(text: str) -> list[tuple[str | None, str]]:
    """Split profile.md text into (heading_or_None, chunk) pairs.

    The first chunk (before any ``##`` heading) has heading ``None`` and
    holds the leading ``# Title`` line. Each subsequent chunk starts with
    its own ``## Heading\n`` line and includes everything up to (but not
    including) the next ``## `` heading.

    This is the single source of truth for locating ``## Heading`` sections
    in profile.md text -- other modules that need to read or rewrite a named
    section (e.g. ``commands/analyze.py``, ``commands/games.py``) should
    call this rather than re-deriving the heading regex/split logic.
    """
    matches = list(_HEADING_RE.finditer(text))
    sections: list[tuple[str | None, str]] = []
    if not matches:
        return [(None, text)]

    sections.append((None, text[: matches[0].start()]))
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        heading = match.group(1).strip()
        sections.append((heading, text[match.start() : end]))
    return sections


def _rewrite_sections(
    profile_path: Path, transform
) -> None:
    """Read profile_path, apply transform(heading, chunk) -> new_chunk to
    each (heading, chunk) pair from split_sections, and write the result.
    """
    text = profile_path.read_text()
    new_chunks = [transform(heading, chunk) for heading, chunk in split_sections(text)]
    profile_path.write_text("".join(new_chunks))


def merge_profile_sections(profile_path: Path, updates: dict[str, str]) -> list[str]:
    warnings: list[str] = []
    applied: dict[str, str] = {}
    for heading, value in updates.items():
        if not value or not value.strip():
            warnings.append(f"Skipped blank update for section '{heading}'")
            continue
        applied[heading] = value

    def transform(heading: str | None, chunk: str) -> str:
        if heading is not None and heading in applied:
            body = applied[heading]
            if not body.endswith("\n"):
                body += "\n"
            return f"## {heading}\n{body}"
        return chunk

    _rewrite_sections(profile_path, transform)
    return warnings


def append_game_log_row(
    profile_path: Path,
    date: str,
    color: str,
    result: str,
    opponent: str,
    notes_file: str,
) -> None:
    row = f"| {date} | {color} | {result} | {opponent} | {notes_file} |"

    def transform(heading: str | None, chunk: str) -> str:
        if heading == "Game log":
            if not chunk.endswith("\n"):
                chunk += "\n"
            chunk += row + "\n"
        return chunk

    _rewrite_sections(profile_path, transform)


PROFILE_TEMPLATE = """# Chess Progress Profile

## Player identity
(not yet set — ask the user for their chess.com/lichess username(s) or name on first use, and record here)

## Snapshot
No games analyzed yet.

## Recurring weaknesses
(none yet)

## Strengths
(none yet)

## Opening tendencies
(none yet)

## Concepts explained
(none yet — add each chess term/concept once you've introduced it in
an analysis, so future games don't over-explain or under-explain)

## Game log
| Date | Color | Result | Opponent | Notes file |
|------|-------|--------|----------|------------|
"""

RECOMMENDED_TEMPLATE = """# Recommended Resources Log

Resources suggested to the user, logged here so suggestions aren't
repeated without reason.
"""
