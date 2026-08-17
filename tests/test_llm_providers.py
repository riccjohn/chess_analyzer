"""Tests for the LLM provider abstraction under ``chess_analyzer/llm/``.

Architectural contract under test (see docs/superpowers/specs/2026-08-16-tui-app-design.md
-> "LLM provider abstraction"):

- ``chess_analyzer.llm.base`` defines a single-method ``Provider`` protocol
  (``generate(prompt, system=None) -> str``) and a ``ProviderError``
  exception. Both concrete providers must raise ``ProviderError`` on
  failure -- never a raw SDK/HTTP exception -- so callers can catch one
  type regardless of which provider is configured.
- ``chess_analyzer.llm.anthropic_provider.AnthropicProvider`` wraps the
  Anthropic Python SDK. It is expected to do a module-level ``import
  anthropic`` and construct ``anthropic.Anthropic(...)``, so tests patch
  ``chess_analyzer.llm.anthropic_provider.anthropic.Anthropic``. The API
  key comes from the ``ANTHROPIC_API_KEY`` environment variable only.
- ``chess_analyzer.llm.ollama_provider.OllamaProvider`` wraps a plain HTTP
  POST (via the ``requests`` library) to a local Ollama server's
  ``/api/generate`` endpoint. Tests patch
  ``chess_analyzer.llm.ollama_provider.requests.post``.

No test in this file hits a real network endpoint -- the transport layer
(Anthropic SDK client / the HTTP call to Ollama) is mocked entirely.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# AnthropicProvider
# ---------------------------------------------------------------------------


def test_anthropic_provider_generate_returns_response_text(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-key")

    from chess_analyzer.llm.anthropic_provider import AnthropicProvider

    fake_response = SimpleNamespace(
        content=[SimpleNamespace(type="text", text="Great game overall.")]
    )
    mock_client = MagicMock()
    mock_client.messages.create.return_value = fake_response

    with patch(
        "chess_analyzer.llm.anthropic_provider.anthropic.Anthropic",
        return_value=mock_client,
    ):
        provider = AnthropicProvider(model="claude-sonnet-5")
        result = provider.generate("Analyze this PGN", system="You are a coach")

    assert result == "Great game overall."


def test_anthropic_provider_generate_sends_no_tools_or_streaming(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-key")

    from chess_analyzer.llm.anthropic_provider import AnthropicProvider

    fake_response = SimpleNamespace(content=[SimpleNamespace(type="text", text="ok")])
    mock_client = MagicMock()
    mock_client.messages.create.return_value = fake_response

    with patch(
        "chess_analyzer.llm.anthropic_provider.anthropic.Anthropic",
        return_value=mock_client,
    ):
        provider = AnthropicProvider(model="claude-sonnet-5")
        provider.generate("Analyze this PGN", system="You are a coach")

    assert mock_client.messages.create.call_count == 1
    _, kwargs = mock_client.messages.create.call_args
    assert "tools" not in kwargs
    assert not kwargs.get("stream")
    assert kwargs.get("model") == "claude-sonnet-5"
    assert kwargs.get("system") == "You are a coach"


def test_anthropic_provider_missing_api_key_raises_provider_error(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    from chess_analyzer.llm.anthropic_provider import AnthropicProvider
    from chess_analyzer.llm.base import ProviderError

    mock_client_cls = MagicMock()

    with patch(
        "chess_analyzer.llm.anthropic_provider.anthropic.Anthropic",
        mock_client_cls,
    ):
        provider = AnthropicProvider(model="claude-sonnet-5")
        with pytest.raises(ProviderError):
            provider.generate("Analyze this PGN")

    # Missing the key is a precondition failure -- no network/SDK call.
    mock_client_cls.assert_not_called()


def test_anthropic_provider_non_2xx_response_raises_provider_error(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-key")

    import anthropic

    from chess_analyzer.llm.anthropic_provider import AnthropicProvider
    from chess_analyzer.llm.base import ProviderError

    class _FakeAPIStatusError(anthropic.APIStatusError):
        """A minimal, constructor-safe stand-in for a real SDK status error.

        Bypasses ``APIStatusError.__init__`` (which needs a real
        ``httpx.Response``) while remaining an ``isinstance`` match for
        ``anthropic.APIStatusError``, so implementation code that does
        ``except anthropic.APIStatusError:`` still catches it.
        """

        def __init__(self, message):
            Exception.__init__(self, message)
            self.status_code = 500
            self.message = message

    mock_client = MagicMock()
    mock_client.messages.create.side_effect = _FakeAPIStatusError(
        "500 Internal Server Error"
    )

    with patch(
        "chess_analyzer.llm.anthropic_provider.anthropic.Anthropic",
        return_value=mock_client,
    ):
        provider = AnthropicProvider(model="claude-sonnet-5")
        with pytest.raises(ProviderError) as exc_info:
            provider.generate("Analyze this PGN")

    # The caller sees our clear, catchable error -- not the raw SDK type.
    assert not isinstance(exc_info.value, anthropic.APIStatusError)


# ---------------------------------------------------------------------------
# OllamaProvider
# ---------------------------------------------------------------------------


def test_ollama_provider_generate_returns_response_text():
    from chess_analyzer.llm.ollama_provider import OllamaProvider

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "response": "Great game overall.",
        "done": True,
    }
    mock_response.raise_for_status = MagicMock()

    with patch(
        "chess_analyzer.llm.ollama_provider.requests.post",
        return_value=mock_response,
    ) as mock_post:
        provider = OllamaProvider(model="llama3", host="http://localhost:11434")
        result = provider.generate("Analyze this PGN", system="You are a coach")

    assert result == "Great game overall."
    mock_post.assert_called_once()


def test_ollama_provider_generate_sends_no_tools_or_streaming():
    from chess_analyzer.llm.ollama_provider import OllamaProvider

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"response": "ok", "done": True}
    mock_response.raise_for_status = MagicMock()

    with patch(
        "chess_analyzer.llm.ollama_provider.requests.post",
        return_value=mock_response,
    ) as mock_post:
        provider = OllamaProvider(model="llama3", host="http://localhost:11434")
        provider.generate("Analyze this PGN", system="You are a coach")

    assert mock_post.call_count == 1
    _, kwargs = mock_post.call_args
    payload = kwargs.get("json") or {}
    assert "tools" not in payload
    assert not payload.get("stream")
    assert payload.get("model") == "llama3"


def test_ollama_provider_connection_failure_raises_provider_error():
    import requests

    from chess_analyzer.llm.base import ProviderError
    from chess_analyzer.llm.ollama_provider import OllamaProvider

    with patch(
        "chess_analyzer.llm.ollama_provider.requests.post",
        side_effect=requests.exceptions.ConnectionError("Connection refused"),
    ):
        provider = OllamaProvider(model="llama3", host="http://localhost:11434")
        with pytest.raises(ProviderError) as exc_info:
            provider.generate("Analyze this PGN")

    assert not isinstance(exc_info.value, requests.exceptions.ConnectionError)


def test_ollama_provider_non_2xx_response_raises_provider_error():
    import requests

    from chess_analyzer.llm.base import ProviderError
    from chess_analyzer.llm.ollama_provider import OllamaProvider

    mock_response = MagicMock()
    mock_response.status_code = 500
    mock_response.raise_for_status.side_effect = requests.exceptions.HTTPError(
        "500 Server Error"
    )

    with patch(
        "chess_analyzer.llm.ollama_provider.requests.post",
        return_value=mock_response,
    ):
        provider = OllamaProvider(model="llama3", host="http://localhost:11434")
        with pytest.raises(ProviderError) as exc_info:
            provider.generate("Analyze this PGN")

    assert not isinstance(exc_info.value, requests.exceptions.HTTPError)
