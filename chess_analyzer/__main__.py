"""Entry point for the `chess-analyzer` console script.

Launches the Textual TUI defined in ``chess_analyzer/tui/app.py``.
"""
from __future__ import annotations

from chess_analyzer.tui.app import run


def main() -> None:
    run()


if __name__ == "__main__":
    main()
