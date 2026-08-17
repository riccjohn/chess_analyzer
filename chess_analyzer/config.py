"""User configuration for chess-analyzer.

Config lives at ``~/.config/chess-analyzer/config.toml`` and has exactly
three fields: ``provider``, ``model``, ``ollama_host``. No secret/API-key
field is ever read from or written to this file -- the Anthropic API key
comes from the ``ANTHROPIC_API_KEY`` environment variable only.
"""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PROVIDER = "anthropic"


@dataclass
class Config:
    provider: str
    model: str | None
    ollama_host: str | None

    @property
    def needs_setup(self) -> bool:
        return self.provider == "anthropic" and not os.environ.get(
            "ANTHROPIC_API_KEY"
        )


def get_config_path() -> Path:
    return Path.home() / ".config" / "chess-analyzer" / "config.toml"


def load_config() -> Config:
    path = get_config_path()
    if not path.exists():
        return Config(provider=DEFAULT_PROVIDER, model=None, ollama_host=None)

    with open(path, "rb") as f:
        data = tomllib.load(f)

    return Config(
        provider=data.get("provider", DEFAULT_PROVIDER),
        model=data.get("model"),
        ollama_host=data.get("ollama_host"),
    )


def _toml_line(key: str, value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'{key} = "{escaped}"'


def save_config(
    provider: str,
    model: str | None = None,
    ollama_host: str | None = None,
    **kwargs,
) -> None:
    path = get_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    lines = [_toml_line("provider", provider)]
    if model is not None:
        lines.append(_toml_line("model", model))
    if ollama_host is not None:
        lines.append(_toml_line("ollama_host", ollama_host))
    path.write_text("\n".join(lines) + "\n")
