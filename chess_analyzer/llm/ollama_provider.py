"""Ollama-backed Provider implementation (plain HTTP)."""
from __future__ import annotations

import requests

from chess_analyzer.llm.base import ProviderError


class OllamaProvider:
    """Wraps a local Ollama server's /api/generate endpoint."""

    def __init__(self, model: str, host: str) -> None:
        self.model = model
        self.host = host

    def generate(self, prompt: str, system: str | None = None) -> str:
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
        }
        if system is not None:
            payload["system"] = system

        try:
            response = requests.post(f"{self.host}/api/generate", json=payload)
            response.raise_for_status()
        except requests.exceptions.RequestException as exc:
            raise ProviderError(f"Ollama request failed: {exc}") from exc

        return response.json()["response"]
