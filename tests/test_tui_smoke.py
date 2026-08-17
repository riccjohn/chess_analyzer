"""Textual Pilot-based smoke tests for the chess-analyzer TUI.

Architectural contract under test (see .yaks/chess-analyzer-tui/
p8-tui-shell-entry-point and docs/superpowers/specs/
2026-08-16-tui-app-design.md):

- ``chess_analyzer.tui.app.ChessAnalyzerApp`` shows the first-run
  wizard (``chess_analyzer.tui.wizard_screen.WizardScreen``) when
  ``chess_analyzer.config.get_config_path()`` doesn't exist yet, and
  the main screen (``chess_analyzer.tui.main_screen.MainScreen``)
  otherwise.
- ``MainScreen`` parses ``/command args`` input and dispatches to the
  ``chess_analyzer/commands/`` modules, rendering their results into
  the on-screen log.

This is smoke coverage only (per the design spec's "Testing" section):
app launches, the wizard appears with no config, and a known slash
command routes and produces output. It is not full snapshot coverage
of every screen state, and per the phase's acceptance gate a human
still needs to manually run `chess-analyzer` and confirm the wizard
and all four command paths respond before this phase is considered
fully closed.

Every test monkeypatches ``Path.home`` to a pytest ``tmp_path`` and
``chdir``s into an isolated tmp dir, so nothing here ever touches the
real ``~/.config/chess-analyzer/``, ``~/.local/share/chess-analyzer/``,
or this repo's own ``profile.md``/``games/``.
"""
from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _isolated_environment(tmp_path, monkeypatch):
    """Redirect Path.home() and cwd to an isolated tmp dir for every test
    in this file, matching the pattern used by tests/test_config.py and
    tests/test_fresh_start.py.
    """
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.mark.asyncio
async def test_app_launches_and_shows_wizard_when_no_config_exists():
    from chess_analyzer.tui.app import ChessAnalyzerApp
    from chess_analyzer.tui.wizard_screen import WizardScreen

    app = ChessAnalyzerApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        assert isinstance(app.screen, WizardScreen)


@pytest.mark.asyncio
async def test_app_shows_main_screen_when_config_already_exists(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-key")
    from chess_analyzer import config as config_module

    config_module.save_config(provider="anthropic", model="claude-sonnet-5")

    from chess_analyzer.tui.app import ChessAnalyzerApp
    from chess_analyzer.tui.main_screen import MainScreen

    app = ChessAnalyzerApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        assert isinstance(app.screen, MainScreen)


@pytest.mark.asyncio
async def test_profile_command_routes_and_produces_output(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-key")
    from chess_analyzer import config as config_module
    from chess_analyzer import storage

    config_module.save_config(provider="anthropic", model="claude-sonnet-5")

    data_dir = storage.get_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "profile.md").write_text(
        "# Chess Progress Profile\n\n## Snapshot\nMARKER-CONTENT\n"
    )

    from chess_analyzer.tui.app import ChessAnalyzerApp
    from chess_analyzer.tui.main_screen import MainScreen
    from textual.widgets import Input, Static

    app = ChessAnalyzerApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        assert isinstance(app.screen, MainScreen)

        input_widget = app.screen.query_one("#command-input", Input)
        input_widget.value = "/profile"
        input_widget.focus()
        await pilot.press("enter")
        await pilot.pause()

        output = app.screen.query_one("#output", Static)
        rendered = str(output.content)
        assert "MARKER-CONTENT" in rendered


@pytest.mark.asyncio
async def test_unknown_command_shows_helpful_message(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-key")
    from chess_analyzer import config as config_module

    config_module.save_config(provider="anthropic", model="claude-sonnet-5")

    from chess_analyzer.tui.app import ChessAnalyzerApp
    from textual.widgets import Input, Static

    app = ChessAnalyzerApp()
    async with app.run_test() as pilot:
        await pilot.pause()

        input_widget = app.screen.query_one("#command-input", Input)
        input_widget.value = "/nonsense"
        input_widget.focus()
        await pilot.press("enter")
        await pilot.pause()

        output = app.screen.query_one("#output", Static)
        rendered = str(output.content)
        assert "Unknown command" in rendered


@pytest.mark.asyncio
async def test_fresh_start_without_yes_cancels_and_touches_no_files(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-key")
    from chess_analyzer import config as config_module
    from chess_analyzer import storage

    config_module.save_config(provider="anthropic", model="claude-sonnet-5")

    data_dir = storage.get_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    profile_path = data_dir / "profile.md"
    profile_path.write_text("# Chess Progress Profile\n\nDO-NOT-DELETE\n")

    from chess_analyzer.tui.app import ChessAnalyzerApp
    from textual.widgets import Input, Static

    app = ChessAnalyzerApp()
    async with app.run_test() as pilot:
        await pilot.pause()

        input_widget = app.screen.query_one("#command-input", Input)
        input_widget.value = "/fresh-start"
        input_widget.focus()
        await pilot.press("enter")
        await pilot.pause()

        # Now respond to the confirmation prompt with something other
        # than "yes".
        input_widget = app.screen.query_one("#command-input", Input)
        input_widget.value = "no"
        input_widget.focus()
        await pilot.press("enter")
        await pilot.pause()

        output = app.screen.query_one("#output", Static)
        rendered = str(output.content)
        assert "cancelled" in rendered.lower()

    assert profile_path.read_text() == "# Chess Progress Profile\n\nDO-NOT-DELETE\n"
