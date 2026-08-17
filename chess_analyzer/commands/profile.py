"""`/profile` orchestration flow.

Reads ``<data_dir>/profile.md`` and returns its content verbatim.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class ProfileResult:
    status: str
    content: str


def run_profile(data_dir: Path) -> ProfileResult:
    profile_path = data_dir / "profile.md"
    if not profile_path.exists():
        return ProfileResult(status="no_profile", content="No profile yet.")

    return ProfileResult(status="ok", content=profile_path.read_text())
