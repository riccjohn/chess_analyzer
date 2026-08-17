"""`/config` orchestration flow.

Pure orchestration that delegates all config.toml reading/writing to
``chess_analyzer.config`` (``load_config()`` / ``save_config()``)
rather than reimplementing TOML I/O itself.
"""
from __future__ import annotations

from dataclasses import dataclass

from chess_analyzer import config


@dataclass
class ConfigResult:
    status: str
    config: config.Config


def run_config(
    provider: str | None = None,
    model: str | None = None,
    ollama_host: str | None = None,
) -> ConfigResult:
    if provider is not None:
        config.save_config(provider=provider, model=model, ollama_host=ollama_host)

    return ConfigResult(status="ok", config=config.load_config())
