"""Provider protocol and shared error type for LLM backends."""
from __future__ import annotations

from typing import Protocol


class ProviderError(Exception):
    """Raised by a Provider when generation fails, regardless of backend."""


class Provider(Protocol):
    """Backend-agnostic interface for a single-turn text generation call."""

    def generate(self, prompt: str, system: str | None = None) -> str:
        """Generate a response to prompt, optionally guided by a system prompt."""
        ...
