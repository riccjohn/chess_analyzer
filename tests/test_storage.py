"""Tests for ``chess_analyzer/storage.py`` (see docs/superpowers/specs/
2026-08-16-tui-app-design.md -> "Data storage").

Architectural contract under test:

- ``get_data_dir() -> Path`` resolves ``Path.home() / ".local" / "share" /
  "chess-analyzer"`` at call time (not cached at import time), so it can
  be redirected in tests by monkeypatching ``Path.home`` -- same pattern
  as ``chess_analyzer.config.get_config_path``.
- ``migrate_legacy_data(source_dir=None, data_dir=None) -> MigrationResult``
  -- one-time, non-destructive migration from the old repo-relative
  location (``./profile.md``, ``./games/``) into the XDG data dir.
  ``source_dir`` defaults to ``Path.cwd()`` and ``data_dir`` defaults to
  ``get_data_dir()``, but both are accepted as explicit keyword
  arguments so tests never need to touch the real cwd or home dir --
  every test in this file passes ``tmp_path``-derived directories
  explicitly.
  - If the source has ``profile.md`` and the data dir does not yet have
    one, it's copied in. The source file is left in place.
  - If the source has a ``games/`` directory and the data dir does not
    yet have one, it's copied in (recursively). The source directory is
    left in place.
  - If the data dir already has a ``profile.md`` (or already has a
    ``games/`` directory), that item is left alone -- migration must
    never overwrite existing/newer data in the data dir with stale
    repo-relative copies.
- ``merge_profile_sections(profile_path, updates) -> list[str]`` --
  read-modify-write merge of a mapping of section heading (e.g.
  ``"Recurring weaknesses"``, matching the ``## Recurring weaknesses``
  heading text exactly, without the ``##``) to new section body text.
  Only the targeted sections' bodies are replaced; every other heading
  and its body is preserved byte-for-byte, including the ``## Game
  log`` table. Returns a list of warning strings -- empty when every
  update applied cleanly. A falsy/blank update value for a section is
  treated as malformed: that section is left completely untouched and
  a warning describing the skipped section is added to the returned
  list, rather than the merge raising or corrupting the file.
- ``append_game_log_row(profile_path, date, color, result, opponent,
  notes_file) -> None`` -- appends exactly one
  ``| date | color | result | opponent | notes_file |`` row to the
  ``## Game log`` table (columns per the table header already in
  ``profile.md``: ``Date | Color | Result | Opponent | Notes file``).
  Every other section is left untouched.

Every test uses ``tmp_path`` for both the "repo-relative" source
directory and the XDG-style destination directory -- the real
``~/.local/share/chess-analyzer/`` is never touched. The autouse
fixture additionally monkeypatches ``Path.home`` for the one test that
checks the *default* resolution of ``get_data_dir()``.
"""

from pathlib import Path

import pytest

@pytest.fixture(autouse=True)
def _fake_home(tmp_path, monkeypatch):
    """Redirect Path.home() to an isolated tmp dir for every test in this
    file, so storage.py's default path resolution never touches the real
    ~/.local/share/chess-analyzer/ directory on the machine running the
    tests -- even for tests that don't exercise that default directly.
    """
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    return tmp_path


# ---------------------------------------------------------------------------
# get_data_dir
# ---------------------------------------------------------------------------


def test_get_data_dir_resolves_to_xdg_default_location(tmp_path):
    from chess_analyzer.storage import get_data_dir

    data_dir = get_data_dir()

    assert data_dir == tmp_path / "home" / ".local" / "share" / "chess-analyzer"


def test_get_data_dir_does_not_create_directory(tmp_path):
    from chess_analyzer.storage import get_data_dir

    data_dir = get_data_dir()

    assert not data_dir.exists()


# ---------------------------------------------------------------------------
# migrate_legacy_data
# ---------------------------------------------------------------------------


def test_migrate_copies_profile_md_into_empty_data_dir(tmp_path):
    from chess_analyzer.storage import migrate_legacy_data

    source_dir = tmp_path / "repo"
    source_dir.mkdir()
    (source_dir / "profile.md").write_text("# Chess Progress Profile\n\nlegacy\n")

    data_dir = tmp_path / "data"

    migrate_legacy_data(source_dir=source_dir, data_dir=data_dir)

    assert (data_dir / "profile.md").read_text() == "# Chess Progress Profile\n\nlegacy\n"


def test_migrate_leaves_source_profile_md_in_place(tmp_path):
    from chess_analyzer.storage import migrate_legacy_data

    source_dir = tmp_path / "repo"
    source_dir.mkdir()
    original_text = "# Chess Progress Profile\n\nlegacy\n"
    (source_dir / "profile.md").write_text(original_text)

    data_dir = tmp_path / "data"

    migrate_legacy_data(source_dir=source_dir, data_dir=data_dir)

    # Non-destructive: the repo-relative original must still exist,
    # untouched.
    assert (source_dir / "profile.md").read_text() == original_text


def test_migrate_copies_games_dir_into_empty_data_dir(tmp_path):
    from chess_analyzer.storage import migrate_legacy_data

    source_dir = tmp_path / "repo"
    games_dir = source_dir / "games"
    games_dir.mkdir(parents=True)
    (games_dir / "2026-08-10-magnus.pgn").write_text("[Event \"?\"]\n")
    (games_dir / "2026-08-10-magnus-analysis.md").write_text("# Analysis\n")

    data_dir = tmp_path / "data"

    migrate_legacy_data(source_dir=source_dir, data_dir=data_dir)

    assert (data_dir / "games" / "2026-08-10-magnus.pgn").exists()
    assert (data_dir / "games" / "2026-08-10-magnus-analysis.md").exists()
    # Non-destructive: originals still present in the source games/ dir.
    assert (games_dir / "2026-08-10-magnus.pgn").exists()
    assert (games_dir / "2026-08-10-magnus-analysis.md").exists()


def test_migrate_is_noop_when_source_has_no_legacy_data(tmp_path):
    from chess_analyzer.storage import migrate_legacy_data

    source_dir = tmp_path / "repo"
    source_dir.mkdir()  # no profile.md, no games/

    data_dir = tmp_path / "data"

    migrate_legacy_data(source_dir=source_dir, data_dir=data_dir)

    assert not (data_dir / "profile.md").exists()
    assert not (data_dir / "games").exists()


def test_migrate_does_not_overwrite_existing_profile_md_in_data_dir(tmp_path):
    from chess_analyzer.storage import migrate_legacy_data

    source_dir = tmp_path / "repo"
    source_dir.mkdir()
    (source_dir / "profile.md").write_text("stale repo-relative copy\n")

    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "profile.md").write_text("newer data-dir profile, keep me\n")

    migrate_legacy_data(source_dir=source_dir, data_dir=data_dir)

    # Data dir already had data -- migration must be a no-op for this
    # file, not overwrite it with the stale repo-relative copy.
    assert (data_dir / "profile.md").read_text() == "newer data-dir profile, keep me\n"


def test_migrate_does_not_touch_existing_games_dir_in_data_dir(tmp_path):
    from chess_analyzer.storage import migrate_legacy_data

    source_dir = tmp_path / "repo"
    source_games = source_dir / "games"
    source_games.mkdir(parents=True)
    (source_games / "stale-game.pgn").write_text("stale\n")

    data_dir = tmp_path / "data"
    data_games = data_dir / "games"
    data_games.mkdir(parents=True)
    (data_games / "existing-game.pgn").write_text("existing\n")

    migrate_legacy_data(source_dir=source_dir, data_dir=data_dir)

    # Data dir already had a games/ directory -- migration must leave it
    # exactly as-is, not merge in the stale repo-relative games.
    assert sorted(p.name for p in data_games.iterdir()) == ["existing-game.pgn"]


def test_migrate_never_touches_real_home_directory(tmp_path):
    """Calling migrate_legacy_data with no explicit source_dir/data_dir
    must still only resolve against monkeypatched Path.home()/Path.cwd(),
    never the real filesystem locations -- guarded here by asserting the
    call doesn't raise and doesn't create anything outside tmp_path.
    """
    import os

    from chess_analyzer.storage import migrate_legacy_data

    fake_cwd = tmp_path / "cwd"
    fake_cwd.mkdir()

    real_cwd = os.getcwd()
    try:
        os.chdir(fake_cwd)
        migrate_legacy_data()
    finally:
        os.chdir(real_cwd)

    # No profile.md/games in the fake cwd, and Path.home() is
    # monkeypatched to tmp_path/"home" by the autouse fixture -- so
    # nothing should have been created there either.
    assert not (tmp_path / "home" / ".local" / "share" / "chess-analyzer" / "profile.md").exists()


# ---------------------------------------------------------------------------
# merge_profile_sections
# ---------------------------------------------------------------------------


def test_merge_profile_sections_replaces_only_targeted_section(tmp_path, profile_template):
    from chess_analyzer.storage import merge_profile_sections

    profile_path = tmp_path / "profile.md"
    profile_path.write_text(profile_template)

    warnings = merge_profile_sections(
        profile_path,
        {
            "Recurring weaknesses": "- Hangs pieces in the opening\n"
            "- Misses simple forks\n",
        },
    )

    updated = profile_path.read_text()

    assert warnings == []
    assert "Hangs pieces in the opening" in updated
    assert "Misses simple forks" in updated
    # The old placeholder content for that section is gone.
    assert "(none yet)\n\n## Strengths" not in updated


def test_merge_profile_sections_preserves_unrelated_sections_byte_for_byte(
    tmp_path, profile_template
):
    from chess_analyzer.storage import merge_profile_sections

    profile_path = tmp_path / "profile.md"
    profile_path.write_text(profile_template)

    merge_profile_sections(
        profile_path,
        {"Recurring weaknesses": "- Hangs pieces in the opening\n"},
    )

    updated = profile_path.read_text()

    # Every heading from the original template must still be present,
    # verbatim, in the same order.
    for heading in [
        "# Chess Progress Profile",
        "## Player identity",
        "## Snapshot",
        "## Recurring weaknesses",
        "## Strengths",
        "## Opening tendencies",
        "## Concepts explained",
        "## Game log",
    ]:
        assert heading in updated

    # Sections that were not part of the update must be byte-for-byte
    # identical to the original template.
    assert (
        "## Player identity\n"
        "(not yet set — ask the user for their chess.com/lichess username(s) "
        "or name on first use, and record here)\n"
    ) in updated
    assert "## Snapshot\nNo games analyzed yet.\n" in updated
    assert "## Strengths\n(none yet)\n" in updated
    assert "## Opening tendencies\n(none yet)\n" in updated
    assert (
        "## Concepts explained\n"
        "(none yet — add each chess term/concept once you've introduced it in\n"
        "an analysis, so future games don't over-explain or under-explain)\n"
    ) in updated
    assert "| Date | Color | Result | Opponent | Notes file |" in updated
    assert "|------|-------|--------|----------|------------|" in updated


def test_merge_profile_sections_can_update_multiple_sections_at_once(
    tmp_path, profile_template
):
    from chess_analyzer.storage import merge_profile_sections

    profile_path = tmp_path / "profile.md"
    profile_path.write_text(profile_template)

    warnings = merge_profile_sections(
        profile_path,
        {
            "Recurring weaknesses": "- Hangs pieces in the opening\n",
            "Strengths": "- Solid endgame technique\n",
            "Opening tendencies": "- Plays 1.e4 as White, Sicilian as Black\n",
        },
    )

    updated = profile_path.read_text()

    assert warnings == []
    assert "Hangs pieces in the opening" in updated
    assert "Solid endgame technique" in updated
    assert "Plays 1.e4 as White, Sicilian as Black" in updated


def test_merge_profile_sections_with_empty_value_is_noop_and_returns_warning(
    tmp_path, profile_template
):
    from chess_analyzer.storage import merge_profile_sections

    profile_path = tmp_path / "profile.md"
    profile_path.write_text(profile_template)

    warnings = merge_profile_sections(profile_path, {"Recurring weaknesses": ""})

    updated = profile_path.read_text()

    # File must be byte-for-byte unchanged -- malformed input must never
    # corrupt the file.
    assert updated == profile_template
    # Caller gets something truthy back to surface a warning.
    assert len(warnings) == 1
    assert "Recurring weaknesses" in warnings[0]


def test_merge_profile_sections_with_whitespace_only_value_is_noop_and_warns(
    tmp_path, profile_template
):
    from chess_analyzer.storage import merge_profile_sections

    profile_path = tmp_path / "profile.md"
    profile_path.write_text(profile_template)

    warnings = merge_profile_sections(profile_path, {"Strengths": "   \n  \n"})

    updated = profile_path.read_text()

    assert updated == profile_template
    assert len(warnings) == 1
    assert "Strengths" in warnings[0]


def test_merge_profile_sections_partial_failure_still_applies_good_sections(
    tmp_path, profile_template
):
    from chess_analyzer.storage import merge_profile_sections

    profile_path = tmp_path / "profile.md"
    profile_path.write_text(profile_template)

    warnings = merge_profile_sections(
        profile_path,
        {
            "Recurring weaknesses": "- Hangs pieces in the opening\n",
            "Strengths": "",
        },
    )

    updated = profile_path.read_text()

    # The valid section update still applies...
    assert "Hangs pieces in the opening" in updated
    # ...while the malformed one is skipped, left at its original value.
    assert "## Strengths\n(none yet)\n" in updated
    # ...and a warning is reported for the skipped section only.
    assert len(warnings) == 1
    assert "Strengths" in warnings[0]


# ---------------------------------------------------------------------------
# append_game_log_row
# ---------------------------------------------------------------------------


def test_append_game_log_row_adds_one_row_to_table(tmp_path, profile_template):
    from chess_analyzer.storage import append_game_log_row

    profile_path = tmp_path / "profile.md"
    profile_path.write_text(profile_template)

    append_game_log_row(
        profile_path,
        date="2026-08-17",
        color="White",
        result="1-0",
        opponent="Magnus",
        notes_file="games/2026-08-17-magnus-analysis.md",
    )

    updated = profile_path.read_text()
    game_log_section = updated.split("## Game log", 1)[1]
    data_rows = [
        line
        for line in game_log_section.splitlines()
        if line.startswith("|") and "------" not in line and "Date" not in line
    ]

    assert len(data_rows) == 1
    assert data_rows[0] == (
        "| 2026-08-17 | White | 1-0 | Magnus | games/2026-08-17-magnus-analysis.md |"
    )


def test_append_game_log_row_twice_adds_exactly_two_rows(tmp_path, profile_template):
    from chess_analyzer.storage import append_game_log_row

    profile_path = tmp_path / "profile.md"
    profile_path.write_text(profile_template)

    append_game_log_row(
        profile_path,
        date="2026-08-10",
        color="Black",
        result="0-1",
        opponent="Anna",
        notes_file="games/2026-08-10-anna-analysis.md",
    )
    append_game_log_row(
        profile_path,
        date="2026-08-17",
        color="White",
        result="1-0",
        opponent="Magnus",
        notes_file="games/2026-08-17-magnus-analysis.md",
    )

    updated = profile_path.read_text()
    game_log_section = updated.split("## Game log", 1)[1]
    data_rows = [
        line
        for line in game_log_section.splitlines()
        if line.startswith("|") and "------" not in line and "Date" not in line
    ]

    assert len(data_rows) == 2
    assert "Anna" in data_rows[0]
    assert "Magnus" in data_rows[1]


def test_append_game_log_row_does_not_disturb_other_sections(tmp_path, profile_template):
    from chess_analyzer.storage import append_game_log_row

    profile_path = tmp_path / "profile.md"
    profile_path.write_text(profile_template)

    append_game_log_row(
        profile_path,
        date="2026-08-17",
        color="White",
        result="1-0",
        opponent="Magnus",
        notes_file="games/2026-08-17-magnus-analysis.md",
    )

    updated = profile_path.read_text()

    assert (
        "## Player identity\n"
        "(not yet set — ask the user for their chess.com/lichess username(s) "
        "or name on first use, and record here)\n"
    ) in updated
    assert "## Snapshot\nNo games analyzed yet.\n" in updated
    assert "## Recurring weaknesses\n(none yet)\n" in updated
    assert "## Strengths\n(none yet)\n" in updated
    assert "## Opening tendencies\n(none yet)\n" in updated
