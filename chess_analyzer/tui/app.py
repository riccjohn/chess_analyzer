"""Textual ``App`` for chess-analyzer.

Routes to the first-run wizard when no config file exists yet, or
straight to the main command screen otherwise. Also performs the
one-time, non-destructive legacy-data migration (see
``chess_analyzer.storage.migrate_legacy_data``) before either screen is
shown.
"""
from __future__ import annotations

from textual.app import App

from chess_analyzer import config as config_module
from chess_analyzer import storage


class ChessAnalyzerApp(App):
    """The chess-analyzer TUI application."""

    TITLE = "chess-analyzer"

    def on_mount(self) -> None:
        storage.migrate_legacy_data()

        if config_module.get_config_path().exists():
            self._show_main_screen()
        else:
            self._show_wizard_screen()

    def _show_wizard_screen(self) -> None:
        from chess_analyzer.tui.wizard_screen import WizardScreen

        self.push_screen(WizardScreen())

    def _show_main_screen(self) -> None:
        from chess_analyzer.tui.main_screen import MainScreen

        self.push_screen(MainScreen())


def run() -> None:
    ChessAnalyzerApp().run()


if __name__ == "__main__":
    run()
