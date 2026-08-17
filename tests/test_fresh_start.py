"""Tests for `/fresh-start` (``chess_analyzer/commands/fresh_start.py``,
not yet implemented as of this test file -- see
.yaks/chess-analyzer-tui/p7-remaining-commands and
docs/superpowers/specs/2026-08-16-tui-app-design.md -> "Commands
(commands/)" / "Testing").

Architectural contract under test:

- ``chess_analyzer.commands.fresh_start`` exposes:
  - ``run_fresh_start(confirmation, *, data_dir) -> FreshStartResult`` --
    pure orchestration over a ``data_dir: Path`` passed in by the caller
    (mirrors ``storage.get_data_dir()``'s return value, same convention
    as ``commands/analyze.py``'s ``run_analyze`` -- no test here touches
    the real home directory).
  - ``FreshStartResult`` -- a value object with (at least) ``.status``
    and ``.message`` attributes. ``.status`` is ``"cancelled"`` when the
    confirmation didn't match, ``"ok"`` when the reset ran.
  - The confirmation gate requires the *exact literal string* ``"yes"``
    -- not a boolean flag, not a truthy value, not a single keypress, not
    case-insensitive/whitespace-tolerant matching. Anything else --
    ``"Yes"``, ``"y"``, ``"yes "``, ``True``, ``""`` -- must be treated
    as a cancellation with zero filesystem side effects.
  - On confirmed reset: every file under ``<data_dir>/games/`` is
    deleted, ``<data_dir>/profile.md`` is reset to the empty template
    (the same content as this repo's own ``profile.md``, which is
    itself the pristine, no-games-yet template -- see
    ``tests/test_storage.py``'s and ``tests/test_analyze_command.py``'s
    identical use of that file as the baseline), and
    ``<data_dir>/resources/recommended.md`` is cleared back to its
    header-only content (matching this repo's own
    ``resources/recommended.md``, which has never had a resource logged
    against it). No other file anywhere under ``data_dir`` is touched.

Every test uses a ``tmp_path``-derived ``data_dir`` -- the real
``~/.local/share/chess-analyzer/`` is never touched.
"""
from __future__ import annotations

from pathlib import Path

import pytest

PROFILE_MD_PATH = Path(__file__).resolve().parent.parent / "profile.md"
RECOMMENDED_MD_PATH = (
    Path(__file__).resolve().parent.parent / "resources" / "recommended.md"
)


@pytest.fixture()
def recommended_template() -> str:
    """The repo's actual resources/recommended.md content -- itself
    already in the "cleared" state (header only, no resources logged) --
    used as the expected post-clear content.
    """
    return RECOMMENDED_MD_PATH.read_text()


@pytest.fixture()
def dirty_data_dir(tmp_path, profile_template, recommended_template) -> Path:
    """A data_dir that looks like a real, used installation: a non-empty
    profile.md (game log row + filled-in sections), a games/ directory
    with PGN + analysis file pairs, and a resources/recommended.md with a
    logged suggestion -- so a passing test can't be explained by the
    directory already being empty.
    """
    d = tmp_path / "data"
    d.mkdir()

    dirty_profile = profile_template.replace(
        "## Recurring weaknesses\n(none yet)\n",
        "## Recurring weaknesses\n- Hangs pieces in the opening\n",
    ).replace(
        "|------|-------|--------|----------|------------|\n",
        "|------|-------|--------|----------|------------|\n"
        "| 2026-08-10 | White | 1-0 | Magnus | games/2026-08-10-magnus-analysis.md |\n",
    )
    (d / "profile.md").write_text(dirty_profile)

    games_dir = d / "games"
    games_dir.mkdir()
    (games_dir / "2026-08-10-magnus.pgn").write_text('[Event "?"]\n')
    (games_dir / "2026-08-10-magnus-analysis.md").write_text("# Analysis\n")

    resources_dir = d / "resources"
    resources_dir.mkdir()
    dirty_recommended = recommended_template + "\n- [Some Book](https://example.com)\n"
    (resources_dir / "recommended.md").write_text(dirty_recommended)

    return d


# ---------------------------------------------------------------------------
# Confirmation gate -- literal "yes" required
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "confirmation",
    ["", "Yes", "YES", "y", "yes ", " yes", "yeah", "no", "true"],
)
def test_wrong_confirmation_text_is_cancelled(dirty_data_dir, confirmation):
    from chess_analyzer.commands import fresh_start

    result = fresh_start.run_fresh_start(confirmation, data_dir=dirty_data_dir)

    assert result.status == "cancelled"


def test_boolean_true_is_not_accepted_as_confirmation(dirty_data_dir):
    """The architectural constraint is a literal string, not a boolean
    flag -- passing True (not the string "yes") must not confirm.
    """
    from chess_analyzer.commands import fresh_start

    result = fresh_start.run_fresh_start(True, data_dir=dirty_data_dir)  # noqa: FBT003

    assert result.status == "cancelled"


def test_wrong_confirmation_makes_no_filesystem_changes(dirty_data_dir, profile_template):
    from chess_analyzer.commands import fresh_start

    original_profile = (dirty_data_dir / "profile.md").read_text()
    original_games = sorted(p.name for p in (dirty_data_dir / "games").iterdir())
    original_recommended = (dirty_data_dir / "resources" / "recommended.md").read_text()

    fresh_start.run_fresh_start("no", data_dir=dirty_data_dir)

    assert (dirty_data_dir / "profile.md").read_text() == original_profile
    assert (
        sorted(p.name for p in (dirty_data_dir / "games").iterdir()) == original_games
    )
    assert (
        dirty_data_dir / "resources" / "recommended.md"
    ).read_text() == original_recommended
    # Sanity: the dirty fixture really was dirty (not already reset).
    assert original_profile != profile_template


def test_empty_string_confirmation_makes_no_filesystem_changes(dirty_data_dir):
    from chess_analyzer.commands import fresh_start

    original_profile = (dirty_data_dir / "profile.md").read_text()

    fresh_start.run_fresh_start("", data_dir=dirty_data_dir)

    assert (dirty_data_dir / "profile.md").read_text() == original_profile
    assert (dirty_data_dir / "games" / "2026-08-10-magnus.pgn").exists()


# ---------------------------------------------------------------------------
# Confirmed reset -- exact "yes"
# ---------------------------------------------------------------------------


def test_confirmed_reset_reports_ok_status(dirty_data_dir):
    from chess_analyzer.commands import fresh_start

    result = fresh_start.run_fresh_start("yes", data_dir=dirty_data_dir)

    assert result.status == "ok"


def test_confirmed_reset_deletes_every_file_under_games_dir(dirty_data_dir):
    from chess_analyzer.commands import fresh_start

    fresh_start.run_fresh_start("yes", data_dir=dirty_data_dir)

    games_dir = dirty_data_dir / "games"
    # Either the directory is gone entirely, or it exists and is empty --
    # either way, no PGN/analysis files survive.
    assert not games_dir.exists() or not any(games_dir.iterdir())


def test_confirmed_reset_resets_profile_md_to_empty_template(
    dirty_data_dir, profile_template
):
    from chess_analyzer.commands import fresh_start

    fresh_start.run_fresh_start("yes", data_dir=dirty_data_dir)

    assert (dirty_data_dir / "profile.md").read_text() == profile_template


def test_confirmed_reset_clears_recommended_resources_md(
    dirty_data_dir, recommended_template
):
    from chess_analyzer.commands import fresh_start

    fresh_start.run_fresh_start("yes", data_dir=dirty_data_dir)

    resources_path = dirty_data_dir / "resources" / "recommended.md"
    assert resources_path.read_text() == recommended_template


def test_confirmed_reset_touches_no_other_files_in_data_dir(dirty_data_dir):
    """Beyond games/, profile.md, and resources/recommended.md, nothing
    else under data_dir may be created, deleted, or modified.
    """
    from chess_analyzer.commands import fresh_start

    extra_file = dirty_data_dir / "unrelated.txt"
    extra_file.write_text("do not touch me\n")
    extra_dir = dirty_data_dir / "unrelated_dir"
    extra_dir.mkdir()
    (extra_dir / "keep.md").write_text("keep\n")

    before_extra = extra_file.read_text()
    before_extra_dir_file = (extra_dir / "keep.md").read_text()

    fresh_start.run_fresh_start("yes", data_dir=dirty_data_dir)

    assert extra_file.exists()
    assert extra_file.read_text() == before_extra
    assert (extra_dir / "keep.md").exists()
    assert (extra_dir / "keep.md").read_text() == before_extra_dir_file

    # And the known paths that must have changed are exactly: profile.md
    # (rewritten), games/ (emptied), resources/recommended.md (rewritten).
    # No new top-level entries beyond what already existed plus these.
    top_level_after = {p.name for p in dirty_data_dir.iterdir()}
    assert top_level_after <= {
        "profile.md",
        "games",
        "resources",
        "unrelated.txt",
        "unrelated_dir",
    }


def test_confirmed_reset_is_reported_via_dataclass_result_with_message(dirty_data_dir):
    from chess_analyzer.commands import fresh_start

    result = fresh_start.run_fresh_start("yes", data_dir=dirty_data_dir)

    assert isinstance(result.message, str)
    assert result.message


def test_run_fresh_start_never_raises_when_games_dir_missing(tmp_path, profile_template):
    """A data_dir that has a profile.md but no games/ directory yet (e.g.
    a brand-new install) must not raise when confirmed -- the reset is
    still a success, just with nothing to delete under games/.
    """
    from chess_analyzer.commands import fresh_start

    d = tmp_path / "data"
    d.mkdir()
    (d / "profile.md").write_text(profile_template)

    result = fresh_start.run_fresh_start("yes", data_dir=d)

    assert result.status == "ok"
