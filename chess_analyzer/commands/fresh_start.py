"""`/fresh-start` orchestration flow.

Resets a data_dir back to a pristine, no-games-yet state: every file
under ``games/`` is deleted, ``profile.md`` is reset to the empty
template, and ``resources/recommended.md`` is cleared back to its
header-only content. Nothing else under data_dir is touched.

The confirmation gate requires the exact literal string ``"yes"`` --
anything else (including a boolean ``True``) cancels with zero
filesystem side effects.
"""
from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from chess_analyzer.storage import PROFILE_TEMPLATE, RECOMMENDED_TEMPLATE


@dataclass
class FreshStartResult:
    status: str
    message: str


def run_fresh_start(confirmation: object, *, data_dir: Path) -> FreshStartResult:
    if confirmation != "yes":
        return FreshStartResult(
            status="cancelled", message="Fresh start cancelled; no changes made."
        )

    games_dir = data_dir / "games"
    if games_dir.exists():
        for entry in games_dir.iterdir():
            if entry.is_dir():
                shutil.rmtree(entry)
            else:
                entry.unlink()

    (data_dir / "profile.md").write_text(PROFILE_TEMPLATE)

    resources_dir = data_dir / "resources"
    resources_dir.mkdir(parents=True, exist_ok=True)
    (resources_dir / "recommended.md").write_text(RECOMMENDED_TEMPLATE)

    return FreshStartResult(status="ok", message="Fresh start complete.")
