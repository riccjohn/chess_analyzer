"""LLM provider abstraction for the chess analyzer."""
from __future__ import annotations

from chess_analyzer.llm.anthropic_provider import AnthropicProvider
from chess_analyzer.llm.base import Provider, ProviderError
from chess_analyzer.llm.ollama_provider import OllamaProvider

DEFAULT_MODELS = {
    "anthropic": "claude-sonnet-5",
    "ollama": "llama3",
}
DEFAULT_OLLAMA_HOST = "http://localhost:11434"


def create_provider(cfg) -> Provider:
    """Build the Provider described by a loaded Config, applying default
    model/host fallbacks. Single source of truth for provider selection --
    used by both the first-run wizard and the main screen's /analyze
    handler.
    """
    if cfg.provider == "ollama":
        host = cfg.ollama_host or DEFAULT_OLLAMA_HOST
        model = cfg.model or DEFAULT_MODELS["ollama"]
        return OllamaProvider(model=model, host=host)

    if cfg.needs_setup:
        raise ProviderError(
            "ANTHROPIC_API_KEY is not set in the environment. Set it "
            "or switch providers with /config."
        )
    model = cfg.model or DEFAULT_MODELS["anthropic"]
    return AnthropicProvider(model=model)
