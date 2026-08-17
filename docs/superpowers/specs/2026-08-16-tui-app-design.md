# Chess Analyzer TUI — Design

## Purpose

Turn the chess coaching workflow from a Claude Code skill (which only
works inside Claude Code, using Claude Code's own model as the brain)
into a standalone, installable terminal application. The app owns its
own LLM calls — configurable to use the Anthropic API or a local Ollama
model — and Stockfish integration, so it works for anyone who installs
it, with no dependency on Claude Code at runtime.

This replaces `.claude/skills/analyze-game` entirely; that skill is
removed once the TUI covers its workflow.

## Success criteria

- `pip install -e .` then running `chess-analyzer` launches a working
  TUI with no Claude Code involved.
- On first run with no config, a wizard walks the user through picking
  a provider (Anthropic or Ollama) and confirms it can reach that
  provider before continuing.
- `/analyze <path>` (or pasting PGN text) reproduces today's skill
  behavior: saves the PGN, runs Stockfish analysis, writes a
  beginner-friendly analysis file, and updates the rolling profile —
  now done by the app's own LLM call instead of Claude Code.
- `/fresh-start` fully resets game history and profile after typed
  confirmation, with no way to trigger it accidentally.
- Switching provider (Anthropic ↔ Ollama) requires no code changes —
  just `/config` or editing the config file.
- Existing data (2 already-analyzed games, `profile.md`) is usable
  after migrating to the new data directory — nothing is lost.

## Out of scope (this spec)

- The interactive board walkthrough (step through key moments with a
  rendered board, actual vs. best move) — phase 2. The board-widget
  interface is stubbed so it can be added later without rework, but no
  board rendering ships in this phase.
- Moving `profile.md`/`games/`/`resources/recommended.md` off markdown
  onto structured storage (JSON/SQLite) — tracked as a follow-up
  GitHub issue, not built here.
- Publishing to PyPI (local/editable install only for now).
- Multi-user support, cloud sync, or anything beyond a single local
  user's data directory.

## Architecture

A single Python package, `chess_analyzer`, packaged with `pyproject.toml`
and a `chess-analyzer` console-script entry point (`pip install -e .`
for development). The TUI is built with [Textual](https://textual.textualize.io/)
as a full-screen app rather than a REPL-style chat loop, specifically so
a future board-rendering widget can be dropped in as a live-updating
panel alongside commentary — a REPL can only print a static board
diagram into scrollback.

```
chess_analyzer/
├── pyproject.toml
├── chess_analyzer/
│   ├── __main__.py          # `chess-analyzer` entry point
│   ├── tui/
│   │   ├── app.py           # Textual App, screen routing
│   │   ├── main_screen.py   # command input + scrollable output log
│   │   ├── wizard_screen.py # first-run provider setup
│   │   └── board_widget.py  # stub interface only (phase 2 implements it)
│   ├── engine/
│   │   └── engine_eval.py   # moved from .claude/skills/analyze-game/scripts/, unchanged logic
│   ├── llm/
│   │   ├── base.py          # Provider protocol: generate(prompt, system) -> str
│   │   ├── anthropic_provider.py
│   │   └── ollama_provider.py
│   ├── config.py            # load/save ~/.config/chess-analyzer/config.toml
│   ├── storage.py           # profile.md / games/ / resources/recommended.md read-write
│   └── commands/
│       ├── analyze.py
│       ├── profile.py
│       ├── games.py
│       ├── config_cmd.py
│       └── fresh_start.py
└── tests/
    ├── test_engine_eval.py           # existing, unchanged
    ├── test_llm_providers.py
    ├── test_storage.py
    └── test_fresh_start.py
```

## Components

### LLM provider abstraction (`chess_analyzer/llm/`)

A minimal `Provider` protocol with a single method:

```python
class Provider(Protocol):
    def generate(self, prompt: str, system: str | None = None) -> str: ...
```

- `AnthropicProvider` wraps the Anthropic SDK, model name from config,
  API key from the `ANTHROPIC_API_KEY` environment variable only — the
  key is never written to or read from the config file.
- `OllamaProvider` wraps calls to a local Ollama server (default
  `http://localhost:11434`, host overridable in config) using its
  generate endpoint, model name from config.
- Both are single-shot, non-streaming, no tool use. This keeps behavior
  predictable across a frontier model and a small local model, which
  is the reason Approach A (deterministic Python + prose-only LLM
  calls) was chosen over an agentic tool-use loop: tool-calling
  reliability varies too much across small local models to trust it
  with direct file edits.

### Config (`chess_analyzer/config.py`)

TOML file at `~/.config/chess-analyzer/config.toml`:

```toml
provider = "anthropic"   # or "ollama"
model = "claude-sonnet-5"
ollama_host = "http://localhost:11434"
```

First-run wizard (`wizard_screen.py`) runs when this file doesn't
exist: prompts for provider, model, and (for Ollama) host; for
Anthropic, checks `ANTHROPIC_API_KEY` is set and explains how to set it
if missing, but never persists it. Writes the resulting config and
proceeds to the main screen. `/config` reopens the same flow later to
change settings.

### Data storage (`chess_analyzer/storage.py`)

Data root moves to `~/.local/share/chess-analyzer/` (XDG data dir) —
`profile.md`, `games/`, `resources/recommended.md` — so the installed
CLI behaves the same regardless of launch directory. On first run, if
`./profile.md` or `./games/` exist in the current directory (the old
repo-relative location), the app offers a one-time migration: copy them
into the new data root, leaving the originals in place. File formats
and structure (headings in `profile.md`, the game-log table, PGN +
`-analysis.md` pairing in `games/`) are unchanged from today.

### Analyze flow (`commands/analyze.py`)

1. Save PGN to `<data_root>/games/YYYY-MM-DD-<slug>.pgn` (slug logic
   unchanged from the current skill: opponent name, sanitized to
   `[a-z0-9-]`).
2. Run `engine/engine_eval.py` for per-move cp-loss JSON (unchanged
   Stockfish logic).
3. Python selects key moments deterministically — highest `cp_loss`
   among the user's own moves, applying the existing mate-score
   bucketing rule (treat `cp_loss` > ~10000 as a category, not a raw
   magnitude, so one missed-mate moment doesn't crowd out other
   lessons). No LLM involved in this step.
4. One `Provider.generate()` call, given the PGN, the selected key
   moments, and the current `profile.md`, returns the analysis
   markdown body (ported from the existing `SKILL.md` prose
   instructions into a system prompt embedded in `analyze.py`).
5. A second `Provider.generate()` call returns just the prose updates
   for `profile.md`'s sections (recurring weaknesses / strengths /
   opening tendencies / concepts explained). Python merges these into
   the existing heading structure via string templating — it does not
   let the LLM rewrite the whole file, so a malformed response can't
   wipe out unrelated sections. The game-log table row is appended by
   Python, not the LLM.
6. Both files are written; a summary is printed to the TUI log.

### Commands (`commands/`)

- `/analyze <path>` or pasting PGN text — flow above.
- `/profile` — prints current `profile.md` contents in the TUI.
- `/games` — lists the game-log table entries with quick reference to
  reopen an analysis file.
- `/config` — reopens the provider/model setup flow.
- `/fresh-start` — deletes `<data_root>/games/*`, resets `profile.md`
  to its empty template, and clears `resources/recommended.md`.
  Requires typing `yes` (not a single keypress) before running —
  there's no way to trigger this from an accidental Enter.

### Error handling

Surfaced as inline messages in the TUI's output log, not crashes:

- Stockfish binary not found on PATH → message pointing at
  `brew install stockfish`.
- Missing/invalid Anthropic API key → message pointing at `/config`
  and the env var name.
- Ollama unreachable → message with the configured host and a hint to
  check it's running.
- Malformed/empty LLM response in the profile-update step (step 5
  above) → the analysis file from step 4 is still written and kept;
  the profile update is skipped with a warning rather than partially
  corrupting `profile.md`.

## Testing

- `tests/test_engine_eval.py` — kept as-is (moved import path only).
- `tests/test_llm_providers.py` — provider classes tested against a
  mocked HTTP layer (no real API/Ollama calls in CI).
- `tests/test_storage.py` — `profile.md` merge logic, migration from
  repo-relative to XDG data dir.
- `tests/test_fresh_start.py` — confirms `/fresh-start` only executes
  after typed `yes`, and that it clears exactly the files specified.
- Textual screens get minimal coverage using `textual`'s own testing
  utilities (`Pilot`) — enough to confirm the wizard and main screen
  render and route commands, not full snapshot coverage.

## Migration / cleanup

- Remove `.claude/skills/analyze-game/` once the TUI's `/analyze`
  reaches parity with it.
- `docs/superpowers/specs/2026-08-14-chess-analyzer-design.md` and its
  matching plan stay as historical record of the original skill-based
  design; this doc supersedes it for how the app actually works going
  forward.
- File a GitHub issue on `riccjohn/chess_analyzer` for the future
  markdown → structured-storage migration (deferred per the storage
  decision above, not built in this phase).

## Phasing

**Phase 1 (this spec):** everything above — installable TUI, provider
abstraction, config wizard, all five commands, data migration.

**Phase 2 (future, not planned here):** interactive board walkthrough
using the stubbed `board_widget.py` interface — render the board at a
key moment, step through it, show actual vs. engine-recommended move.
