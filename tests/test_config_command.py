"""Tests for `/config` (``chess_analyzer/commands/config_cmd.py``, not
yet implemented as of this test file -- see
.yaks/chess-analyzer-tui/p7-remaining-commands and
docs/superpowers/specs/2026-08-16-tui-app-design.md -> "Commands
(commands/)": "/config -- reopens the provider/model setup flow.").

Architectural contract under test:

- ``chess_analyzer.commands.config_cmd`` exposes:
  - ``run_config(provider=None, model=None, ollama_host=None) ->
    ConfigResult`` -- pure orchestration that delegates every bit of
    reading/writing ``~/.config/chess-analyzer/config.toml`` to
    ``chess_analyzer.config`` (Phase P3) -- ``load_config()`` /
    ``save_config()`` -- rather than reimplementing TOML I/O itself.
  - It imports ``chess_analyzer.config`` as a module (not
    ``from chess_analyzer.config import load_config, save_config``),
    matching the patch-the-module convention already used by
    ``chess_analyzer/commands/analyze.py`` (imports ``storage`` and
    ``engine_eval`` as modules -- see ``tests/test_analyze_command.py``)
    -- so tests here can monkeypatch
    ``chess_analyzer.commands.config_cmd.config.save_config`` to prove
    delegation rather than reimplementation.
  - ``ConfigResult`` -- a value object with (at least) ``.status`` and
    ``.config`` attributes, where ``.config`` is a
    ``chess_analyzer.config.Config`` instance (``.provider``, ``.model``,
    ``.ollama_host``, ``.needs_setup``).
  - Called with no arguments (``provider=None``), it must **not** write
    anything -- it only reads and returns the current config via
    ``chess_analyzer.config.load_config()``.
  - Called with a ``provider`` (and optionally ``model``/``ollama_host``),
    it persists them via ``chess_analyzer.config.save_config()`` and
    returns the resulting (reloaded) config.

Every test monkeypatches ``Path.home`` to a pytest ``tmp_path`` (same
autouse-fixture pattern as ``tests/test_config.py``) so none of this
ever touches the real ``~/.config/chess-analyzer/``.
"""
from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _fake_home(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    return tmp_path


def test_run_config_no_args_returns_current_config_without_writing(monkeypatch, tmp_path):
    from chess_analyzer.commands import config_cmd

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    result = config_cmd.run_config()

    assert result.config.provider == "anthropic"
    assert result.config.model is None
    # No config.toml was ever written just by reading.
    config_path = tmp_path / ".config" / "chess-analyzer" / "config.toml"
    assert not config_path.exists()


def test_run_config_no_args_reflects_previously_saved_config(monkeypatch):
    from chess_analyzer import config as config_module
    from chess_analyzer.commands import config_cmd

    config_module.save_config(
        provider="ollama", model="llama3", ollama_host="http://localhost:11434"
    )

    result = config_cmd.run_config()

    assert result.config.provider == "ollama"
    assert result.config.model == "llama3"
    assert result.config.ollama_host == "http://localhost:11434"


def test_run_config_with_provider_persists_to_config_toml(tmp_path):
    from chess_analyzer.commands import config_cmd

    result = config_cmd.run_config(
        provider="ollama", model="mistral", ollama_host="http://localhost:11434"
    )

    assert result.config.provider == "ollama"
    assert result.config.model == "mistral"

    config_path = tmp_path / ".config" / "chess-analyzer" / "config.toml"
    assert config_path.exists()
    raw = config_path.read_text()
    assert "ollama" in raw
    assert "mistral" in raw


def test_run_config_with_provider_round_trips_via_load_config(tmp_path):
    from chess_analyzer import config as config_module
    from chess_analyzer.commands import config_cmd

    config_cmd.run_config(
        provider="anthropic", model="claude-sonnet-5", ollama_host=None
    )

    reloaded = config_module.load_config()
    assert reloaded.provider == "anthropic"
    assert reloaded.model == "claude-sonnet-5"


def test_run_config_delegates_persistence_to_config_module_save_config(monkeypatch):
    """Architectural boundary: config_cmd must not reimplement TOML
    writing -- it must call chess_analyzer.config.save_config().
    Patching the module attribute (not an imported name) proves the
    module-level import convention.
    """
    from chess_analyzer.commands import config_cmd

    calls = []

    def fake_save_config(provider, model=None, ollama_host=None, **kwargs):
        calls.append(
            {"provider": provider, "model": model, "ollama_host": ollama_host}
        )

    monkeypatch.setattr(config_cmd.config, "save_config", fake_save_config)

    config_cmd.run_config(provider="ollama", model="llama3", ollama_host="http://x:1")

    assert len(calls) == 1
    assert calls[0] == {
        "provider": "ollama",
        "model": "llama3",
        "ollama_host": "http://x:1",
    }


def test_run_config_no_args_delegates_to_config_module_load_config(monkeypatch):
    """Same delegation check for the read path."""
    from chess_analyzer import config as real_config
    from chess_analyzer.commands import config_cmd

    sentinel = real_config.Config(
        provider="anthropic", model="sentinel-model", ollama_host=None
    )
    calls = []

    def fake_load_config():
        calls.append(True)
        return sentinel

    monkeypatch.setattr(config_cmd.config, "load_config", fake_load_config)

    result = config_cmd.run_config()

    assert calls == [True]
    assert result.config is sentinel


def test_run_config_reports_ok_status(tmp_path):
    from chess_analyzer.commands import config_cmd

    result = config_cmd.run_config()

    assert result.status == "ok"
