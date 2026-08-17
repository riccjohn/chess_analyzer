"""Tests for ``chess_analyzer/config.py`` (see docs/superpowers/specs/
2026-08-16-tui-app-design.md -> "Config").

Architectural contract under test:

- Config lives at ``~/.config/chess-analyzer/config.toml`` and has exactly
  three fields: ``provider``, ``model``, ``ollama_host``. No secret/API-key
  field is ever read from or written to this file -- the Anthropic API key
  comes from the ``ANTHROPIC_API_KEY`` environment variable only (see
  ``chess_analyzer/llm/anthropic_provider.py`` and
  ``tests/test_llm_providers.py``).
- ``chess_analyzer.config`` exposes:
  - ``get_config_path() -> Path`` -- resolves ``Path.home() / ".config" /
    "chess-analyzer" / "config.toml"`` at call time (not cached at import
    time), so it can be redirected in tests by monkeypatching
    ``Path.home``.
  - ``load_config() -> Config`` -- reads the TOML file if present,
    otherwise returns defaults. Never raises for a missing file or a
    missing ``ANTHROPIC_API_KEY``; instead it surfaces a ``needs_setup``
    flag the first-run wizard checks.
  - ``save_config(provider, model=None, ollama_host=..., **kwargs) ->
    None`` -- writes only the three known fields to TOML. Any other
    keyword arguments (e.g. an ``api_key`` passed by mistake) are
    silently dropped, never persisted.
  - ``Config`` -- a simple value object with ``.provider``, ``.model``,
    ``.ollama_host``, ``.needs_setup`` attributes.

Every test monkeypatches ``Path.home`` to a pytest ``tmp_path`` so none of
this ever touches the real ``~/.config/chess-analyzer/``.
"""

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _fake_home(tmp_path, monkeypatch):
    """Redirect Path.home() to an isolated tmp dir for every test in this
    file, so config.py's path resolution never touches the real
    ~/.config/chess-analyzer/ directory on the machine running the tests.
    """
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    return tmp_path


def test_load_config_no_file_returns_defaults_without_creating_file(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    from chess_analyzer.config import get_config_path, load_config

    config = load_config()

    assert config.provider == "anthropic"
    assert config.model is None
    assert not get_config_path().exists()


def test_save_then_load_round_trips_provider_model_host():
    from chess_analyzer.config import load_config, save_config

    save_config(
        provider="ollama",
        model="llama3",
        ollama_host="http://localhost:11434",
    )

    config = load_config()

    assert config.provider == "ollama"
    assert config.model == "llama3"
    assert config.ollama_host == "http://localhost:11434"


def test_save_config_never_writes_api_key_field():
    import tomllib

    from chess_analyzer.config import get_config_path, save_config

    save_config(
        provider="anthropic",
        model="claude-sonnet-5",
        ollama_host="http://localhost:11434",
        # Passed by mistake -- must never be persisted.
        api_key="sk-ant-super-secret-should-not-be-saved",
    )

    raw = get_config_path().read_text()
    assert "sk-ant-super-secret-should-not-be-saved" not in raw

    with open(get_config_path(), "rb") as f:
        data = tomllib.load(f)

    assert set(data.keys()) == {"provider", "model", "ollama_host"}
    for key in data:
        assert "key" not in key.lower()
        assert "secret" not in key.lower()
        assert "token" not in key.lower()


def test_load_config_anthropic_no_api_key_flags_needs_setup(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    from chess_analyzer.config import load_config, save_config

    save_config(
        provider="anthropic",
        model="claude-sonnet-5",
        ollama_host="http://localhost:11434",
    )

    config = load_config()

    # Must flag setup as needed rather than raise -- the wizard/main
    # screen decides what to do with it.
    assert config.needs_setup


def test_load_config_anthropic_with_api_key_does_not_need_setup(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-key")

    from chess_analyzer.config import load_config, save_config

    save_config(
        provider="anthropic",
        model="claude-sonnet-5",
        ollama_host="http://localhost:11434",
    )

    config = load_config()

    assert not config.needs_setup
