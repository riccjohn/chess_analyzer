"""Main screen: a text input + scrollable output log.

Architectural boundary: this module only parses ``/command args`` input
and dispatches to ``chess_analyzer/commands/`` -- it never reimplements
any of the analyze/profile/games/config/fresh-start business logic
itself. Every command handler below is a thin adapter: parse input,
call the matching ``commands.*`` module, render the returned result
object into the log.

Command modules and ``chess_analyzer.config``/``chess_analyzer.storage``
are imported as modules (not ``from ... import name``) so tests can
monkeypatch e.g. ``main_screen.analyze_cmd.run_analyze`` -- the same
patch-the-module convention used throughout ``commands/`` and its
tests (see ``tests/test_config_command.py``).
"""
from __future__ import annotations

import shlex
from pathlib import Path

from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.screen import Screen
from textual.widgets import Footer, Header, Input, Static

from chess_analyzer import config as config_module
from chess_analyzer import storage
from chess_analyzer import llm
from chess_analyzer.commands import analyze as analyze_cmd
from chess_analyzer.commands import config_cmd
from chess_analyzer.commands import fresh_start as fresh_start_cmd
from chess_analyzer.commands import games as games_cmd
from chess_analyzer.commands import profile as profile_cmd
from chess_analyzer.llm.base import ProviderError

WELCOME_MESSAGE = (
    "chess-analyzer ready. Commands:\n"
    "  /analyze <pgn-path> <white|black>  -- analyze a game\n"
    "  /profile                           -- show your player profile\n"
    "  /games                             -- list analyzed games\n"
    "  /config [provider] [model] [host]  -- show or update settings\n"
    "  /fresh-start                       -- wipe all data (asks to confirm)"
)

STOCKFISH_HINT = (
    "Stockfish was not found on PATH. Install it (e.g. `brew install "
    "stockfish`) and try again."
)


class MainScreen(Screen):
    """Command input + scrollable output log."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._log_lines: list[str] = []
        self._pending_confirmation: str | None = None
        self.data_dir = storage.get_data_dir()

    def compose(self) -> ComposeResult:
        yield Header()
        yield VerticalScroll(Static("", id="output"), id="output-scroll")
        yield Input(placeholder="/command args", id="command-input")
        yield Footer()

    def on_mount(self) -> None:
        self._write(WELCOME_MESSAGE)
        self.query_one("#command-input", Input).focus()

    def _write(self, text: str) -> None:
        self._log_lines.append(text)
        output = self.query_one("#output", Static)
        output.update("\n\n".join(self._log_lines))
        scroll = self.query_one("#output-scroll", VerticalScroll)
        scroll.scroll_end(animate=False)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        text = event.value
        input_widget = self.query_one("#command-input", Input)
        input_widget.value = ""

        if self._pending_confirmation is not None:
            self._resolve_confirmation(text)
            return

        stripped = text.strip()
        if not stripped:
            return
        if not stripped.startswith("/"):
            self._write(f"Unknown input '{stripped}'. Commands start with /.")
            return

        try:
            parts = shlex.split(stripped[1:])
        except ValueError as exc:
            self._write(f"Could not parse command: {exc}")
            return
        if not parts:
            self._write("Empty command.")
            return

        name, args = parts[0], parts[1:]
        handler = {
            "analyze": self._handle_analyze,
            "profile": self._handle_profile,
            "games": self._handle_games,
            "config": self._handle_config,
            "fresh-start": self._handle_fresh_start,
        }.get(name)

        if handler is None:
            self._write(f"Unknown command '/{name}'. {WELCOME_MESSAGE}")
            return

        handler(args)

    # -- /profile ---------------------------------------------------
    def _handle_profile(self, args: list[str]) -> None:
        result = profile_cmd.run_profile(self.data_dir)
        self._write(result.content)

    # -- /games -----------------------------------------------------
    def _handle_games(self, args: list[str]) -> None:
        result = games_cmd.run_games(self.data_dir)
        if not result.rows:
            self._write("No games analyzed yet.")
            return
        lines = ["Games:"]
        for row in result.rows:
            lines.append(
                f"  {row.date}  {row.color:5s}  {row.result:5s}  "
                f"vs {row.opponent}  ({row.notes_file})"
            )
        self._write("\n".join(lines))

    # -- /config ------------------------------------------------------
    def _handle_config(self, args: list[str]) -> None:
        if not args:
            result = config_cmd.run_config()
        else:
            provider = args[0]
            model = args[1] if len(args) > 1 else None
            ollama_host = args[2] if len(args) > 2 else None
            result = config_cmd.run_config(
                provider=provider, model=model, ollama_host=ollama_host
            )
        cfg = result.config
        self._write(
            "Config:\n"
            f"  provider: {cfg.provider}\n"
            f"  model: {cfg.model}\n"
            f"  ollama_host: {cfg.ollama_host}\n"
            f"  needs_setup: {cfg.needs_setup}"
        )

    # -- /fresh-start -------------------------------------------------
    def _handle_fresh_start(self, args: list[str]) -> None:
        if args and args[0] == "yes":
            self._run_fresh_start("yes")
            return
        self._pending_confirmation = "fresh-start"
        self._write(
            "This deletes ALL games, resets your profile, and clears "
            "recommended resources. Type 'yes' to confirm, or anything "
            "else to cancel."
        )

    def _resolve_confirmation(self, text: str) -> None:
        confirmation_kind = self._pending_confirmation
        self._pending_confirmation = None
        if confirmation_kind == "fresh-start":
            self._run_fresh_start(text)

    def _run_fresh_start(self, confirmation: str) -> None:
        result = fresh_start_cmd.run_fresh_start(confirmation, data_dir=self.data_dir)
        self._write(result.message)

    # -- /analyze -----------------------------------------------------
    def _handle_analyze(self, args: list[str]) -> None:
        if len(args) < 2:
            self._write(
                "Usage: /analyze <pgn-path> <white|black>"
            )
            return

        path_arg, color = args[0], args[1].lower()
        if color not in ("white", "black"):
            self._write("Color must be 'white' or 'black'.")
            return

        pgn_path = Path(path_arg).expanduser()
        if not pgn_path.exists():
            self._write(f"File not found: {pgn_path}")
            return

        pgn_text = pgn_path.read_text()

        try:
            provider = llm.create_provider(config_module.load_config())
        except ProviderError as exc:
            self._write(str(exc))
            return

        try:
            result = analyze_cmd.run_analyze(
                pgn_text,
                user_color=color,
                provider=provider,
                data_dir=self.data_dir,
            )
        except RuntimeError:
            self._write(STOCKFISH_HINT)
            return
        except ValueError as exc:
            self._write(f"Could not analyze that PGN: {exc}")
            return
        except ProviderError as exc:
            self._write(str(exc))
            return

        if result.status == "nothing_to_analyze":
            self._write(result.message)
            return

        message = f"{result.message}\nAnalysis written to {result.analysis_path}"
        if result.profile_warning:
            message += f"\n{result.profile_warning}"
        self._write(message)
