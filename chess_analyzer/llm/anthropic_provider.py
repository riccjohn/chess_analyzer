"""Anthropic-backed Provider implementation."""
from __future__ import annotations

import os

import anthropic

from chess_analyzer.llm.base import ProviderError

DEFAULT_MAX_TOKENS = 4096


class AnthropicProvider:
    """Wraps the Anthropic Python SDK behind the Provider protocol."""

    def __init__(self, model: str) -> None:
        self.model = model
        self._client: anthropic.Anthropic | None = None

    def generate(self, prompt: str, system: str | None = None) -> str:
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            raise ProviderError(
                "ANTHROPIC_API_KEY is not set in the environment."
            )

        if self._client is None:
            self._client = anthropic.Anthropic(api_key=api_key)
        client = self._client

        kwargs = {
            "model": self.model,
            "max_tokens": DEFAULT_MAX_TOKENS,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system is not None:
            kwargs["system"] = system

        try:
            response = client.messages.create(**kwargs)
        except anthropic.APIStatusError as exc:
            raise ProviderError(f"Anthropic API error: {exc}") from exc

        return response.content[0].text
