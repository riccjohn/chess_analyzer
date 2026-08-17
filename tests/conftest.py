"""Shared pytest fixtures for the chess_analyzer test suite."""
from __future__ import annotations

from pathlib import Path

import pytest

PROFILE_MD_PATH = Path(__file__).resolve().parent.parent / "profile.md"


@pytest.fixture()
def profile_template() -> str:
    """The repo's actual profile.md content, used as the realistic
    baseline for tests so assertions match the real heading text and
    table columns rather than a redesigned format.
    """
    return PROFILE_MD_PATH.read_text()
