"""First-run setup wizard.

Shown by ``chess_analyzer.tui.app.ChessAnalyzerApp`` when
``chess_analyzer.config.get_config_path()`` doesn't exist yet. Collects
provider/model/host, does a *lightweight* validation pass (checks
``ANTHROPIC_API_KEY`` is set for Anthropic; a short connectivity probe
for Ollama -- never a full ``generate()`` call), writes the config via
``chess_analyzer.config.save_config()``, and hands off to the main
screen.

Per docs/superpowers/specs/2026-08-16-tui-app-design.md -> "Config":
a missing key/unreachable host is *explained*, not fatal here -- the
wizard still writes the config and proceeds; the main screen surfaces
the same problem again (with the same explanation) the moment the user
actually tries to use the LLM.
"""
from __future__ import annotations

import os

import requests
from textual.app import ComposeResult
from textual.containers import Vertical
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Input, RadioButton, RadioSet, Static

from chess_analyzer import config as config_module
from chess_analyzer.llm import DEFAULT_MODELS, DEFAULT_OLLAMA_HOST

CONNECTIVITY_TIMEOUT_SECONDS = 2


class WizardScreen(Screen):
    """Collects provider/model/host on first run and writes config.toml."""

    def compose(self) -> ComposeResult:
        yield Header()
        yield Vertical(
            Static(
                "Welcome to chess-analyzer. Pick an LLM backend to get "
                "started -- you can change this later with /config.",
                id="wizard-intro",
            ),
            RadioSet(
                RadioButton(
                    "Anthropic (Claude API -- reads ANTHROPIC_API_KEY from "
                    "the environment)",
                    id="provider-anthropic",
                    value=True,
                ),
                RadioButton("Ollama (local model)", id="provider-ollama"),
                id="provider-select",
            ),
            Input(
                placeholder="Model name (e.g. claude-sonnet-5, or llama3 for Ollama)",
                id="model-input",
            ),
            Input(
                placeholder=f"Ollama host (default {DEFAULT_OLLAMA_HOST})",
                id="host-input",
            ),
            Button("Continue", id="continue-button", variant="primary"),
            Static("", id="wizard-status"),
            id="wizard-body",
        )
        yield Footer()

    def _selected_provider(self) -> str:
        radio_set = self.query_one("#provider-select", RadioSet)
        pressed = radio_set.pressed_button
        if pressed is None or pressed.id == "provider-anthropic":
            return "anthropic"
        return "ollama"

    def _check_anthropic(self) -> str | None:
        if os.environ.get("ANTHROPIC_API_KEY"):
            return None
        return (
            "ANTHROPIC_API_KEY is not set in your environment. Set it "
            "(e.g. `export ANTHROPIC_API_KEY=sk-ant-...`) before running "
            "/analyze -- you can still continue setup now."
        )

    def _check_ollama(self, host: str) -> str | None:
        try:
            requests.get(host, timeout=CONNECTIVITY_TIMEOUT_SECONDS)
        except requests.exceptions.RequestException:
            return (
                f"Could not reach Ollama at {host}. Make sure it's running "
                "(`ollama serve`) -- you can still continue setup now."
            )
        return None

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id != "continue-button":
            return
        self._submit()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self._submit()

    def _submit(self) -> None:
        provider = self._selected_provider()
        model = self.query_one("#model-input", Input).value.strip() or None
        host = self.query_one("#host-input", Input).value.strip() or None

        status = self.query_one("#wizard-status", Static)
        warning: str | None = None

        if provider == "anthropic":
            warning = self._check_anthropic()
        else:
            host = host or DEFAULT_OLLAMA_HOST
            warning = self._check_ollama(host)

        if model is None:
            model = DEFAULT_MODELS[provider]

        config_module.save_config(provider=provider, model=model, ollama_host=host)

        if warning:
            status.update(f"[yellow]{warning}[/yellow]\nContinuing to the main screen...")
        else:
            status.update("Configuration saved. Continuing to the main screen...")

        self._go_to_main_screen()

    def _go_to_main_screen(self) -> None:
        from chess_analyzer.tui.main_screen import MainScreen

        self.app.switch_screen(MainScreen())
