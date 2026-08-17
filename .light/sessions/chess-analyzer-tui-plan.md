# Chess Analyzer TUI - Implementation Plan

**Date:** 2026-08-16
**Status:** Plan - Ready for Review
**Tracker:** yaks
**Yaks Epic:** chess-analyzer-tui

## Context

Today the chess coaching workflow is a Claude Code skill
(`.claude/skills/analyze-game/SKILL.md`): Claude Code itself reads a
PGN, shells out to `.claude/skills/analyze-game/scripts/engine_eval.py`
(Stockfish via `python-chess`, outputs per-move centipawn-loss JSON),
then Claude writes the plain-English analysis and updates `profile.md`
by following the skill's prose instructions. There is no standalone
app and no LLM client code — Claude Code's own model is the "brain."

Full design is in `docs/superpowers/specs/2026-08-16-tui-app-design.md`
(read for rationale; this plan is self-contained and doesn't require
re-reading it). Key decisions from that spec:

- Standalone, pip-installable `chess-analyzer` CLI, full-screen
  **Textual** TUI (not a REPL) so a future board-rendering widget can
  slot in as a live panel.
- LLM backend is pluggable: Anthropic API or local Ollama, via a
  single-method `Provider.generate(prompt, system) -> str` protocol.
  Single-shot, no tool use — reliability must hold on small local
  models, not just Claude.
- Deterministic Python owns all file I/O and key-moment selection;
  the LLM is called only for prose (analysis body, profile.md section
  updates), merged into files by template — never lets the LLM rewrite
  whole files.
- Config at `~/.config/chess-analyzer/config.toml` (provider, model,
  ollama_host). API keys are **never** written to config — Anthropic
  reads `ANTHROPIC_API_KEY` from the environment only.
- User data moves from repo-relative paths to
  `~/.local/share/chess-analyzer/` (XDG data dir), with a one-time
  migration from the old repo-relative `profile.md`/`games/` if found.
- `/fresh-start` requires typing `yes` (not a keypress) before wiping
  `games/`, `profile.md`, and `resources/recommended.md`.
- Board walkthrough (phase 2) is out of scope here — only a stub
  interface for `board_widget.py` is created.
- The `.claude/skills/analyze-game` skill is removed once `/analyze`
  reaches parity with it.

## Goal

Replace the Claude Code skill with a standalone, installable Textual
TUI that owns its own LLM calls (Anthropic or Ollama) and reproduces
today's analyze/profile-tracking workflow via `/analyze`, plus new
`/profile`, `/games`, `/config`, and `/fresh-start` commands.

## Acceptance Criteria

- [ ] `pip install -e .` then `chess-analyzer` launches the TUI with no
      Claude Code involved.
- [ ] First run with no config file shows a wizard that collects
      provider/model/host and validates reachability before continuing.
- [ ] `/analyze <path>` saves the PGN, runs Stockfish analysis via the
      relocated `engine_eval.py`, writes a beginner-friendly analysis
      file, and updates `profile.md` — using the app's own LLM call.
- [ ] `/profile` and `/games` render current profile/game-log data in
      the TUI without errors.
- [ ] `/config` reopens provider/model setup and persists changes.
- [ ] `/fresh-start` only executes after typing `yes`; it deletes
      `games/*`, resets `profile.md` to its empty template, and clears
      `resources/recommended.md` — and nothing else.
- [ ] Switching `provider` in config.toml between `anthropic` and
      `ollama` requires no code changes.
- [ ] Existing data (`profile.md`, `games/` at repo root) migrates into
      `~/.local/share/chess-analyzer/` on first run without data loss.
- [ ] Missing Stockfish, missing/invalid API key, unreachable Ollama,
      and malformed LLM profile-update responses all surface as inline
      TUI messages, not crashes.
- [ ] `.claude/skills/analyze-game/` is removed once `/analyze` is
      verified at parity.

## Files to Create

### Core Layer (pure logic, no I/O)
- `chess_analyzer/llm/base.py` - `Provider` protocol
- `chess_analyzer/llm/anthropic_provider.py` - Anthropic SDK-backed provider
- `chess_analyzer/llm/ollama_provider.py` - Ollama HTTP-backed provider
- `chess_analyzer/analysis/key_moments.py` - deterministic key-moment
  selection from `engine_eval.py`'s JSON output (moved out of prose
  instructions into code)

### Features Layer (orchestration/use cases)
- `chess_analyzer/config.py` - load/save `config.toml`, env var API
  key check, defaults
- `chess_analyzer/storage.py` - data dir resolution + migration,
  `profile.md` read/merge/write, `games/` read/write,
  `resources/recommended.md` read/write
- `chess_analyzer/commands/analyze.py` - orchestrates
  save-PGN → engine_eval → key_moments → 2x `Provider.generate()` →
  storage writes
- `chess_analyzer/commands/profile.py` - `/profile` read
- `chess_analyzer/commands/games.py` - `/games` read
- `chess_analyzer/commands/config_cmd.py` - `/config` read/write flow
- `chess_analyzer/commands/fresh_start.py` - typed-confirmation wipe

### Shell Layer (Textual TUI, packaging)
- `chess_analyzer/tui/app.py` - Textual `App`, screen routing, command
  dispatch to `commands/`
- `chess_analyzer/tui/main_screen.py` - command input + scrollable log
- `chess_analyzer/tui/wizard_screen.py` - first-run provider setup
- `chess_analyzer/tui/board_widget.py` - stub only (raises
  `NotImplementedError`; phase 2 implements it)
- `chess_analyzer/__main__.py` - `chess-analyzer` entry point
- `pyproject.toml` - package metadata, `chess-analyzer` console script

### Tests
- `tests/test_llm_providers.py` - provider contract tests (mocked HTTP)
- `tests/test_key_moments.py` - key-moment selection invariants
- `tests/test_config.py` - config load/save, missing-file defaults
- `tests/test_storage.py` - `profile.md` merge, data-dir migration
- `tests/test_analyze_command.py` - analyze orchestration behavior
  (mocked `Provider`)
- `tests/test_fresh_start.py` - typed-confirmation gate, exact wipe scope
- `tests/test_tui_smoke.py` - Textual `Pilot`-based smoke test for app
  launch, wizard, command routing

## Files to Modify

- `tests/test_engine_eval.py` - update import path after relocation
- `.claude/skills/analyze-game/` - removed in the final phase (not
  modified earlier, so the existing skill keeps working until parity
  is verified)

## Implementation Phases

### Phase 1: Project Scaffolding & Engine Relocation
**Goal:** Establish the installable package shape and move the existing
Stockfish integration into it unchanged.

**Tasks:**
1. Create `pyproject.toml` with package metadata and a `chess-analyzer`
   console-script entry point (stub `__main__.py` that just prints a
   placeholder for now — real wiring happens in Phase 7).
2. Move `.claude/skills/analyze-game/scripts/engine_eval.py` to
   `chess_analyzer/engine/engine_eval.py`. Logic is unchanged — only
   the import path moves.
3. Update `tests/test_engine_eval.py`'s import to the new path.
4. `pip install -e .` and confirm `tests/test_engine_eval.py` still
   passes from the new location.

**Verification:**
- [ ] `pip install -e .` succeeds
- [ ] `pytest tests/test_engine_eval.py` passes against the relocated file

#### Agent Context
- **Files to create/modify:** `pyproject.toml`, `chess_analyzer/__init__.py`, `chess_analyzer/engine/__init__.py`, `chess_analyzer/engine/engine_eval.py` (moved), `tests/test_engine_eval.py` (import path only)
- **Commands to run:** `pip install -e .`, `pytest tests/test_engine_eval.py`
- **Acceptance gate:** package installs; existing engine tests pass unmodified in behavior, only import path changed
- **Architectural constraints:** do not change `engine_eval.py`'s logic or output format — downstream phases depend on its JSON shape being identical to today's

---

### Phase 2: LLM Provider Abstraction (Core Layer, L3)
**Goal:** A pluggable, single-shot LLM interface that behaves the same
whether backed by the Anthropic API or a local Ollama server.

**Test Spec (Behavioral):**
- Given a mocked Anthropic HTTP response, `AnthropicProvider.generate(prompt, system)` returns the response text.
- Given a mocked Ollama HTTP response, `OllamaProvider.generate(prompt, system)` returns the response text.
- Both providers raise a clear, catchable error (not a raw HTTP/library exception) on: missing `ANTHROPIC_API_KEY` (Anthropic only), connection failure (Ollama only), and non-2xx responses.
- Neither provider does retries, streaming, or tool calls — verify the request payload sent to the mocked transport has no `tools`/`stream` fields set.

**Tasks:**
1. Write tests according to spec, mocking the HTTP/SDK transport layer for each provider (RED).
2. Run tests, verify failure.
3. Implement `Provider` protocol and both provider classes (GREEN).
4. Refactor if needed.

**Verification:**
- [ ] Tests pass
- [ ] Tests verify error handling, not just the happy path

#### Agent Context
- **Files to create:** `tests/test_llm_providers.py`, `chess_analyzer/llm/base.py`, `chess_analyzer/llm/anthropic_provider.py`, `chess_analyzer/llm/ollama_provider.py`
- **Test spec:** See Test Spec above — mock the transport (Anthropic SDK client / `requests`/`httpx` call to Ollama), never hit real network in tests.
- **Test command:** `pytest tests/test_llm_providers.py`
- **RED gate:** Tests fail because `chess_analyzer/llm/` does not exist yet
- **GREEN gate:** All tests pass with minimal implementation
- **Architectural constraints:** No tool use, no streaming. `AnthropicProvider` reads the API key only from `os.environ["ANTHROPIC_API_KEY"]` — never from config. Both providers implement the same `Provider` protocol so callers are backend-agnostic.

---

### Phase 3: Config Module (Core/Features Layer, L3)
**Goal:** Load/save `~/.config/chess-analyzer/config.toml`, with safe
defaults and no secrets ever written to disk.

**Test Spec (Behavioral):**
- Loading config when no file exists returns defaults (`provider="anthropic"`, no model set) without creating the file.
- Saving config then loading it round-trips `provider`, `model`, `ollama_host`.
- Saving config never writes an API key field, even if one is passed in by mistake — the saved TOML has no key-like field.
- Loading config with `provider="anthropic"` and `ANTHROPIC_API_KEY` unset flags "needs setup" (a boolean/enum the wizard checks) rather than raising.

**Tasks:**
1. Write tests according to spec, using a temp dir for the config path (RED).
2. Run tests, verify failure.
3. Implement `config.py` (GREEN).
4. Refactor if needed.

**Verification:**
- [ ] Tests pass
- [ ] No test writes to the real `~/.config/chess-analyzer/`

#### Agent Context
- **Files to create:** `tests/test_config.py`, `chess_analyzer/config.py`
- **Test spec:** See Test Spec above. Use `tmp_path`/monkeypatched home dir — never touch the real user config path in tests.
- **Test command:** `pytest tests/test_config.py`
- **RED gate:** Tests fail because `chess_analyzer/config.py` does not exist yet
- **GREEN gate:** All tests pass
- **Architectural constraints:** Config schema is `provider`, `model`, `ollama_host` only — no secret fields, ever.

---

### Phase 4: Storage Module (Features Layer, L3)
**Goal:** Resolve the data directory, migrate old repo-relative data,
and provide read/merge/write operations for `profile.md`,
`games/`, and `resources/recommended.md`.

**Test Spec (Behavioral):**
- Data dir resolves to `~/.local/share/chess-analyzer/` by default.
- If `./profile.md` or `./games/` exist in the current directory and the XDG data dir doesn't yet have them, migration copies them into the data dir and leaves the originals in place (non-destructive).
- If the XDG data dir already has data, migration is a no-op (doesn't overwrite newer data with stale repo-relative copies).
- Merging a set of section updates (e.g. new "Recurring weaknesses" bullets) into an existing `profile.md` preserves all headings and unrelated sections byte-for-byte, replacing only the targeted sections.
- Appending a game-log row adds exactly one row to the `## Game log` table without disturbing other sections.
- Merging with malformed/empty section content is a no-op for that section (doesn't corrupt the file) and returns a value the caller can use to show a warning.

**Tasks:**
1. Write tests according to spec, using temp dirs for both "repo-relative" and "XDG data dir" locations (RED).
2. Run tests, verify failure.
3. Implement `storage.py` (GREEN).
4. Refactor if needed.

**Verification:**
- [ ] Tests pass
- [ ] Migration tests cover both "old data exists" and "no old data" cases

#### Agent Context
- **Files to create:** `tests/test_storage.py`, `chess_analyzer/storage.py`
- **Test spec:** See Test Spec above. Use `tmp_path` for both source (repo-relative) and destination (XDG) directories; never touch the real `~/.local/share/chess-analyzer/`.
- **Test command:** `pytest tests/test_storage.py`
- **RED gate:** Tests fail because `chess_analyzer/storage.py` does not exist yet
- **GREEN gate:** All tests pass
- **Architectural constraints:** File formats (`profile.md` headings, game-log table columns, PGN + `-analysis.md` pairing) must exactly match the current format in the repo's existing `profile.md` — read it for the exact heading text before implementing the merge logic.

---

### Phase 5: Key-Moment Selection (Core Layer, L3)
**Goal:** Deterministically pick the 2-4 key moments from
`engine_eval.py`'s JSON output — porting the selection logic that today
lives as prose in `SKILL.md` into testable code.

**Test Spec (Behavioral):**
- Given a list of per-move records, selection returns only records where `color` matches the user's color (opponent moves never selected).
- Selection ranks by `cp_loss` descending and returns at most 4, at least 2 when that many exist.
- Records with `cp_loss` above the mate-score threshold (~10000) are bucketed as "missed/allowed mate" category rather than sorted purely by raw magnitude, so a single such moment doesn't crowd out 2-3 other genuinely instructive errors (this mirrors today's `SKILL.md` guidance — read it in `.claude/skills/analyze-game/SKILL.md` step 2 for the exact rule before implementing).
- Given fewer than 2 of the user's own moves total, selection returns whatever exists (0 or 1) rather than erroring.

**Tasks:**
1. Write tests according to spec (RED).
2. Run tests, verify failure.
3. Implement `key_moments.py` (GREEN).
4. Refactor if needed.

**Verification:**
- [ ] Tests pass
- [ ] Tests validate the mate-score bucketing rule, not just top-N-by-cp_loss

#### Agent Context
- **Files to create:** `tests/test_key_moments.py`, `chess_analyzer/analysis/key_moments.py`
- **Test spec:** See Test Spec above.
- **Test command:** `pytest tests/test_key_moments.py`
- **RED gate:** Tests fail because `chess_analyzer/analysis/key_moments.py` does not exist yet
- **GREEN gate:** All tests pass
- **Architectural constraints:** Pure function — takes the JSON list + user's color, returns the selected subset. No I/O, no LLM calls.

---

### Phase 6: Analyze Command Orchestration (Features Layer, L3)
**Goal:** Wire engine_eval → key_moments → Provider → storage into the
full `/analyze` flow, with the LLM calls mocked in tests.

**Test Spec (Behavioral):**
- Given a PGN and a mocked `Provider` returning canned analysis/profile-update text, running analyze writes the PGN file, the `-analysis.md` file, and updates `profile.md` — verify all three exist with expected content after the call.
- Given a mocked `Provider` that raises on the second call (profile-update step) but succeeds on the first (analysis body), the analysis file is still written and kept, and the returned result signals a profile-update warning rather than raising.
- Given a PGN with zero moves, analyze returns an explicit "nothing to analyze" result without writing any files.
- The prompts sent to `Provider.generate()` include the PGN, the selected key moments, and the current `profile.md` content (assert on the mocked call's arguments).

**Tasks:**
1. Write tests according to spec, with a fake `Provider` implementation and temp storage dir (RED).
2. Run tests, verify failure.
3. Implement `commands/analyze.py`, porting the analysis-body and profile-update system prompts from `.claude/skills/analyze-game/SKILL.md` (GREEN).
4. Refactor if needed.

**Verification:**
- [ ] Tests pass
- [ ] Tests cover the partial-failure case (analysis written, profile-update skipped)

#### Agent Context
- **Files to create:** `tests/test_analyze_command.py`, `chess_analyzer/commands/analyze.py`
- **Test spec:** See Test Spec above. Inject a fake `Provider` (implementing the Phase 2 protocol) — no real LLM/network calls.
- **Test command:** `pytest tests/test_analyze_command.py`
- **RED gate:** Tests fail because `chess_analyzer/commands/analyze.py` does not exist yet
- **GREEN gate:** All tests pass
- **Architectural constraints:** Orchestration only — delegates to `engine_eval`, `key_moments`, `Provider`, and `storage`; no direct file writes outside of calling `storage.py`'s functions. Read `.claude/skills/analyze-game/SKILL.md` in full before writing the system prompts so tone/structure carries over.

---

### Phase 7: Remaining Commands (Features Layer)
**Goal:** `/profile`, `/games`, `/config`, `/fresh-start`.

**Test Spec (Behavioral):**
- `/profile` returns the current `profile.md` content as-is (or a "no profile yet" message if none exists).
- `/games` returns the game-log table rows in order.
- `/config` with no arguments returns the current config; with valid provider/model/host arguments, persists them (delegates to Phase 3's `config.py`).
- `/fresh-start` without the exact confirmation text `yes` makes no filesystem changes and returns a "cancelled" result.
- `/fresh-start` with confirmation `yes` deletes every file under `games/`, resets `profile.md` to the empty template, and clears `resources/recommended.md` — and verifiably touches no other files in the data dir.

**Tasks:**
1. Write tests according to spec, using temp storage dirs (RED).
2. Run tests, verify failure.
3. Implement the four command modules (GREEN).
4. Refactor if needed.

**Verification:**
- [ ] Tests pass
- [ ] `/fresh-start` tests explicitly assert on the exact set of files touched

#### Agent Context
- **Files to create:** `tests/test_fresh_start.py` (plus profile/games/config coverage can live in this file or be split — agent's call, keep it small), `chess_analyzer/commands/profile.py`, `chess_analyzer/commands/games.py`, `chess_analyzer/commands/config_cmd.py`, `chess_analyzer/commands/fresh_start.py`
- **Test spec:** See Test Spec above.
- **Test command:** `pytest tests/test_fresh_start.py`
- **RED gate:** Tests fail because the command modules don't exist yet
- **GREEN gate:** All tests pass
- **Architectural constraints:** `fresh_start.py` must require the literal string `"yes"` as input, not a boolean flag or single keypress — this is a deliberate friction point, not a UX shortcut to remove later.

---

### Phase 8: Textual TUI Shell & Entry Point
**Goal:** Wire everything into an actual running app: main screen,
first-run wizard, command routing, real `chess-analyzer` entry point.

**Tasks:**
1. Implement `tui/wizard_screen.py`: first-run flow using Phase 3's `config.py` — collects provider/model/host, validates Anthropic key presence or Ollama reachability (a lightweight connectivity check, not a full generate call), writes config, transitions to main screen.
2. Implement `tui/main_screen.py`: text input + scrollable output log; parses `/command args` input and dispatches to the Phase 6/7 command modules; renders their results (including inline error messages per the spec's error-handling section) into the log.
3. Implement `tui/board_widget.py` as a stub: a class with the expected constructor/render interface that raises `NotImplementedError` when actually rendered — not wired into any screen yet.
4. Implement `tui/app.py`: Textual `App` subclass, routes to wizard screen on first run (no config file) or main screen otherwise.
5. Implement `__main__.py` and wire the real `chess-analyzer` console-script entry point (replacing Phase 1's placeholder) to launch `tui/app.py`.
6. Write a Textual `Pilot`-based smoke test: app launches, first-run wizard appears when no config exists, typing a recognized command (e.g. `/profile`) routes to its handler and output appears in the log.

**Verification:**
- [ ] `chess-analyzer` launches the TUI from a clean install
- [ ] Smoke test passes
- [ ] Manually run `chess-analyzer` in the terminal and confirm the wizard appears on first run, `/profile`, `/games`, `/config`, and `/fresh-start` (cancel path only, to avoid destroying real data during manual testing) all respond

#### Agent Context
- **Files to create:** `chess_analyzer/tui/app.py`, `chess_analyzer/tui/main_screen.py`, `chess_analyzer/tui/wizard_screen.py`, `chess_analyzer/tui/board_widget.py`, `tests/test_tui_smoke.py`
- **Files to modify:** `chess_analyzer/__main__.py`, `pyproject.toml` (entry point target, if it changes)
- **Test spec:** Textual `Pilot`-driven smoke coverage only (app launches; wizard shows with no config; a known slash command routes and produces output) — not full snapshot testing of every screen state.
- **Test command:** `pytest tests/test_tui_smoke.py`
- **Acceptance gate:** Smoke test passes; manual `chess-analyzer` run confirmed by a human (this phase includes a UI, so automated tests alone don't close it out — flag for manual verification per the project's UI-testing norm)
- **Architectural constraints:** `main_screen.py` only parses input and dispatches — no business logic duplicated from `commands/`. `board_widget.py` stays an unused stub; do not wire it into any screen.

---

### Phase 9: Full Integration & Skill Removal
**Goal:** Confirm the whole app works end-to-end against real data, then
retire the old Claude Code skill.

**Tasks:**
1. Run the full test suite.
2. Manually run `chess-analyzer`, let it migrate the repo's real `profile.md`/`games/` (2 existing games) into the XDG data dir, and confirm the migrated content matches the originals.
3. Manually run `/analyze` against one of the existing PGNs (`games/*.pgn`) with a real provider configured (Anthropic or Ollama, tester's choice) and confirm output quality is comparable to the existing `-analysis.md` files.
4. Delete `.claude/skills/analyze-game/` (both `SKILL.md` and `scripts/`).
5. File a GitHub issue on `riccjohn/chess_analyzer` for the deferred markdown→structured-storage migration (per the design spec's storage decision).

**Verification:**
- [ ] All tests pass (full suite)
- [ ] All acceptance criteria from this plan verified
- [ ] Migration verified against real data (not just test fixtures)
- [ ] `.claude/skills/analyze-game/` removed
- [ ] GitHub issue filed

#### Agent Context
- **Test command:** `pytest`
- **Acceptance gate:** All acceptance criteria from the top of this plan verified; migration checked against the repo's real `profile.md` and `games/` (2 games) with no data loss

## Constraints & Considerations

### Architectural
- The LLM is never given file-write access or tool use — all file I/O
  is deterministic Python (Approach A from the design spec). This is
  the load-bearing decision that makes the app behave consistently
  across a frontier API model and a small local Ollama model.
- `profile.md`'s exact heading structure and the game-log table's exact
  columns must match what's already in the repo's `profile.md` today —
  read it before implementing Phase 4 and Phase 6.

### Testing
- No test hits a real Anthropic/Ollama endpoint or writes to the real
  `~/.config/chess-analyzer/` or `~/.local/share/chess-analyzer/` —
  every phase uses temp dirs and mocked transports/providers.
- `tests/test_engine_eval.py` stays behaviorally unchanged (Phase 1
  only touches its import path).

### Security
- `ANTHROPIC_API_KEY` is read from the environment only, never written
  to or read from `config.toml`. Tests in Phase 3 explicitly assert no
  key-like field is ever serialized.

## Out of Scope

- Interactive board walkthrough (phase 2 of the design spec) — only a
  stub `board_widget.py` interface is created here.
- Markdown → structured storage migration — deferred; a GitHub issue is
  filed in Phase 9 to track it, not built.
- Publishing to PyPI.
- Streaming LLM output in the TUI (single-shot `generate()` calls only).

## Approval Checklist

- [x] All files to create/modify listed
- [x] Implementation phases have clear boundaries
- [x] Each phase has an Agent Context block with file paths, test spec, test command, and gates
- [x] Test specs are behavioral descriptions (not tool-specific code)
- [x] Acceptance criteria are testable
- [x] Constraints documented
- [x] Out of scope items noted

## Next Steps

After human review and approval:
1. Run `/implement` to execute — dispatches agents from the task graph
2. Each TDD phase: Agent 1 writes failing tests → Agent 2 implements → Agent 3 validates
3. Phase 8 (TUI shell) closes with a manual verification step, not automated tests alone
4. If interrupted, `/implement` picks up where it left off via readiness computation
