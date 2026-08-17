"""Tests for `/profile` (``chess_analyzer/commands/profile.py``, not yet
implemented as of this test file -- see
.yaks/chess-analyzer-tui/p7-remaining-commands and
docs/superpowers/specs/2026-08-16-tui-app-design.md -> "Commands
(commands/)": "/profile -- prints current profile.md contents in the
TUI.").

Architectural contract under test:

- ``chess_analyzer.commands.profile`` exposes:
  - ``run_profile(data_dir) -> ProfileResult`` -- pure orchestration
    over a ``data_dir: Path`` passed in by the caller (mirrors
    ``storage.get_data_dir()``'s return value, same convention as
    ``commands/analyze.py``'s ``run_analyze`` -- no test here touches
    the real home directory).
  - ``ProfileResult`` -- a value object with (at least) ``.status`` and
    ``.content`` attributes.
- When ``<data_dir>/profile.md`` exists, its content is returned
  completely as-is -- byte-for-byte, no reformatting, truncation, or
  summarization.
- When ``<data_dir>/profile.md`` does not exist, ``run_profile`` must
  not raise (e.g. ``FileNotFoundError``); it returns a result whose
  status/content clearly communicates "no profile yet" rather than
  crashing the TUI.

Every test uses a ``tmp_path``-derived ``data_dir`` -- the real
``~/.local/share/chess-analyzer/`` is never touched.
"""
from __future__ import annotations

import pytest


def test_run_profile_returns_existing_profile_content_as_is(tmp_path, profile_template):
    from chess_analyzer.commands import profile

    d = tmp_path / "data"
    d.mkdir()
    (d / "profile.md").write_text(profile_template)

    result = profile.run_profile(d)

    assert result.content == profile_template


def test_run_profile_returns_content_with_custom_edits_verbatim(tmp_path, profile_template):
    """A profile.md that's been through analyze/merge cycles (arbitrary
    prose in its sections) must come back completely unchanged -- this
    is the "as-is" part of the contract, not just a template round-trip.
    """
    from chess_analyzer.commands import profile

    edited = profile_template.replace(
        "## Strengths\n(none yet)\n",
        "## Strengths\n- Converts a won position into checkmate\n",
    )
    d = tmp_path / "data"
    d.mkdir()
    (d / "profile.md").write_text(edited)

    result = profile.run_profile(d)

    assert result.content == edited
    assert "Converts a won position into checkmate" in result.content


def test_run_profile_reports_ok_status_when_profile_exists(tmp_path, profile_template):
    from chess_analyzer.commands import profile

    d = tmp_path / "data"
    d.mkdir()
    (d / "profile.md").write_text(profile_template)

    result = profile.run_profile(d)

    assert result.status == "ok"


def test_run_profile_missing_file_does_not_raise(tmp_path):
    from chess_analyzer.commands import profile

    d = tmp_path / "data"
    d.mkdir()  # no profile.md written

    # The assertion here *is* that this doesn't raise.
    result = profile.run_profile(d)

    assert result is not None


def test_run_profile_missing_file_reports_no_profile_status(tmp_path):
    from chess_analyzer.commands import profile

    d = tmp_path / "data"
    d.mkdir()

    result = profile.run_profile(d)

    assert result.status != "ok"
    assert "no profile" in result.content.lower()


def test_run_profile_missing_data_dir_entirely_does_not_raise(tmp_path):
    """data_dir itself doesn't even exist yet (e.g. before first-run
    migration) -- still must not crash the caller.
    """
    from chess_analyzer.commands import profile

    d = tmp_path / "does-not-exist"

    result = profile.run_profile(d)

    assert result.status != "ok"
