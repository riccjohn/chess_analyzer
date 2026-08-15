# Chess Analyzer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a working chess game analyzer: a Stockfish-backed Python
script, a Claude Code skill that uses it to produce beginner-friendly
game feedback, and the file structure (`profile.md`, `games/`,
`resources/`) that lets Claude track the user's progress across games.

**Architecture:** A pure-data Python script (`engine_eval.py`) drives
Stockfish via `python-chess` and emits per-move JSON (eval, centipawn
loss, classification). A Claude Code skill (`analyze-game`) calls that
script, then writes the English analysis, updates the rolling profile,
and logs resource suggestions — all as markdown files in the repo.

**Tech Stack:** Python 3 (venv), `python-chess`, Stockfish (via
Homebrew), `pytest`, Claude Code project skills (markdown + frontmatter).

**Spec:** `docs/superpowers/specs/2026-08-14-chess-analyzer-design.md`

## Global Constraints

- Stockfish is invoked via `python-chess`'s UCI interface; production
  default search depth is 16 (parameterized via `--depth`).
- Classification thresholds, computed as centipawn loss (`cp_loss =
  eval_before - eval_after`, both from the mover's point of view, using
  python-chess's `mate_score` conversion so missed/allowed mates
  naturally produce large `cp_loss` values): `blunder` ≥ 200,
  `mistake` 100–199, `inaccuracy` 50–99, otherwise `good`; if the played
  move exactly matches the engine's top line, classification is `best`
  regardless of `cp_loss`.
- `engine_eval.py` only produces structured data (JSON). It contains no
  English-language explanation logic — that is the skill's job.
- Game files live at `games/YYYY-MM-DD-<slug>.pgn` with a matching
  `games/YYYY-MM-DD-<slug>-analysis.md`.
- `profile.md` keeps stable section headings (`## Snapshot`,
  `## Recurring weaknesses`, `## Strengths`, `## Opening tendencies`,
  `## Game log`) and is rewritten in place each game, except the
  `Game log` table, which is append-only.
- `resources/recommended.md` is append-only.

---

## Task 1: Environment Setup

**Files:**
- Create: `requirements.txt`
- Create: `.gitignore`

- [ ] **Step 1: Install Stockfish via Homebrew**

Run: `brew install stockfish`
Expected: installs successfully with no error.

- [ ] **Step 2: Verify Stockfish is on PATH**

Run: `which stockfish`
Expected: prints a path (e.g. `/opt/homebrew/bin/stockfish`).

- [ ] **Step 3: Write `requirements.txt`**

```
python-chess>=1.10.0
pytest>=8.0.0
```

- [ ] **Step 4: Create the Python virtual environment**

Run: `python3 -m venv .venv`
Expected: creates a `.venv/` directory.

- [ ] **Step 5: Install dependencies into the venv**

Run: `.venv/bin/pip install -r requirements.txt`
Expected: installs `python-chess` and `pytest` with no error.

- [ ] **Step 6: Verify `python-chess` is importable**

Run: `.venv/bin/python -c "import chess; import chess.engine; import chess.pgn; print('ok')"`
Expected: prints `ok`.

- [ ] **Step 7: Write `.gitignore`**

```
.venv/
__pycache__/
*.pyc
.DS_Store
```

- [ ] **Step 8: Commit**

```bash
git add requirements.txt .gitignore
git commit -m "chore: set up Python venv and Stockfish dependency"
```

---

## Task 2: `classify_move` — pure classification logic

**Files:**
- Create: `.claude/skills/analyze-game/scripts/engine_eval.py`
- Test: `tests/test_engine_eval.py`

**Interfaces:**
- Produces: `classify_move(cp_loss: int, is_best_move: bool) -> str`,
  returning one of `"best"`, `"good"`, `"inaccuracy"`, `"mistake"`,
  `"blunder"`. Consumed by `analyze_game` in Task 3.

- [ ] **Step 1: Write the failing test**

Create `tests/test_engine_eval.py`:

```python
import sys
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).parent.parent / ".claude/skills/analyze-game/scripts")
)

from engine_eval import classify_move


def test_classify_move_best_move_overrides_cp_loss():
    assert classify_move(cp_loss=0, is_best_move=True) == "best"


def test_classify_move_blunder():
    assert classify_move(cp_loss=250, is_best_move=False) == "blunder"


def test_classify_move_mistake():
    assert classify_move(cp_loss=150, is_best_move=False) == "mistake"


def test_classify_move_inaccuracy():
    assert classify_move(cp_loss=75, is_best_move=False) == "inaccuracy"


def test_classify_move_good():
    assert classify_move(cp_loss=10, is_best_move=False) == "good"


def test_classify_move_boundary_values_use_lower_bucket():
    assert classify_move(cp_loss=200, is_best_move=False) == "blunder"
    assert classify_move(cp_loss=100, is_best_move=False) == "mistake"
    assert classify_move(cp_loss=50, is_best_move=False) == "inaccuracy"
```

- [ ] **Step 2: Create the scripts directory**

Run: `mkdir -p .claude/skills/analyze-game/scripts`

- [ ] **Step 3: Run the test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_engine_eval.py -v`
Expected: FAIL/ERROR — `engine_eval.py` does not exist yet
(`ModuleNotFoundError` or `FileNotFoundError`).

- [ ] **Step 4: Write the minimal implementation**

Create `.claude/skills/analyze-game/scripts/engine_eval.py`:

```python
"""Stockfish-backed PGN analysis for the chess analyzer skill."""
from __future__ import annotations


def classify_move(cp_loss: int, is_best_move: bool) -> str:
    """Classify a move by centipawn loss from the mover's point of view.

    cp_loss is (eval before the move) - (eval after the move), both from
    the mover's perspective, in centipawns, using python-chess's mate-score
    conversion so missed/allowed mates naturally produce a large cp_loss.
    """
    if is_best_move:
        return "best"
    if cp_loss >= 200:
        return "blunder"
    if cp_loss >= 100:
        return "mistake"
    if cp_loss >= 50:
        return "inaccuracy"
    return "good"
```

- [ ] **Step 5: Run the test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_engine_eval.py -v`
Expected: 6 passed.

- [ ] **Step 6: Commit**

```bash
git add .claude/skills/analyze-game/scripts/engine_eval.py tests/test_engine_eval.py
git commit -m "feat: add move classification logic for chess analyzer"
```

---

## Task 3: `analyze_game` — Stockfish integration and CLI

**Files:**
- Modify: `.claude/skills/analyze-game/scripts/engine_eval.py`
- Modify: `tests/test_engine_eval.py`
- Create: `tests/fixtures/scholars_mate.pgn`

**Interfaces:**
- Consumes: `classify_move(cp_loss: int, is_best_move: bool) -> str` from
  Task 2.
- Produces: `analyze_game(pgn_path: str, depth: int = 16) -> list[dict]`,
  where each dict has keys `move_number` (int), `color` (`"white"` or
  `"black"`), `san` (str), `cp_before` (int), `cp_after` (int),
  `cp_loss` (int, ≥ 0), `classification` (str), `best_move_san`
  (str or `None`). Also produces a CLI: `python engine_eval.py
  <pgn_path> [--depth N]`, printing that same list as JSON to stdout.
  Consumed by the `analyze-game` skill (Task 4) and the end-to-end
  verification (Task 5).

- [ ] **Step 1: Create the fixture PGN**

Create `tests/fixtures/scholars_mate.pgn`:

```
[Event "Fixture"]
[Site "?"]
[Date "????.??.??"]
[Round "?"]
[White "White"]
[Black "Black"]
[Result "1-0"]

1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0
```

This is the classic "Scholar's Mate" trap: Black's 3rd move (`Nf6`)
allows immediate mate, so it's a reliable, obvious blunder for the
engine to flag even at low search depth.

- [ ] **Step 2: Write the failing tests**

Append to `tests/test_engine_eval.py`:

```python
import json
import subprocess

FIXTURE = Path(__file__).parent / "fixtures" / "scholars_mate.pgn"
SCRIPT = (
    Path(__file__).parent.parent
    / ".claude/skills/analyze-game/scripts/engine_eval.py"
)


def test_analyze_game_flags_the_scholars_mate_blunder():
    from engine_eval import analyze_game

    results = analyze_game(str(FIXTURE), depth=10)

    blunder_move = next(
        r for r in results if r["move_number"] == 3 and r["color"] == "black"
    )
    assert blunder_move["san"] == "Nf6"
    assert blunder_move["classification"] == "blunder"


def test_cli_outputs_valid_json():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(FIXTURE), "--depth", "10"],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(result.stdout)
    assert isinstance(data, list)
    assert len(data) == 7  # 7 half-moves in the fixture game
    assert all("classification" in move for move in data)
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_engine_eval.py -v`
Expected: FAIL — `analyze_game` does not exist yet
(`ImportError`/`AttributeError`), and the CLI test fails since the
script has no `__main__` entry point yet.

- [ ] **Step 4: Implement `analyze_game` and the CLI**

Replace the contents of
`.claude/skills/analyze-game/scripts/engine_eval.py` with:

```python
"""Stockfish-backed PGN analysis for the chess analyzer skill."""
from __future__ import annotations

import argparse
import json
import shutil

import chess
import chess.engine
import chess.pgn

MATE_SCORE = 100000


def classify_move(cp_loss: int, is_best_move: bool) -> str:
    """Classify a move by centipawn loss from the mover's point of view.

    cp_loss is (eval before the move) - (eval after the move), both from
    the mover's perspective, in centipawns, using python-chess's mate-score
    conversion so missed/allowed mates naturally produce a large cp_loss.
    """
    if is_best_move:
        return "best"
    if cp_loss >= 200:
        return "blunder"
    if cp_loss >= 100:
        return "mistake"
    if cp_loss >= 50:
        return "inaccuracy"
    return "good"


def _find_stockfish() -> str:
    path = shutil.which("stockfish")
    if path is None:
        raise RuntimeError(
            "stockfish not found on PATH. Install it with `brew install stockfish`."
        )
    return path


def analyze_game(pgn_path: str, depth: int = 16) -> list[dict]:
    with open(pgn_path) as f:
        game = chess.pgn.read_game(f)
    if game is None:
        raise ValueError(f"No game found in {pgn_path}")

    engine = chess.engine.SimpleEngine.popen_uci(_find_stockfish())
    try:
        board = game.board()
        results = []
        for move in game.mainline_moves():
            mover_color = board.turn
            move_number = board.fullmove_number

            info_before = engine.analyse(board, chess.engine.Limit(depth=depth))
            cp_before = info_before["score"].pov(mover_color).score(
                mate_score=MATE_SCORE
            )
            pv = info_before.get("pv") or []
            best_move = pv[0] if pv else None
            best_move_san = board.san(best_move) if best_move else None
            is_best_move = best_move is not None and move == best_move

            san = board.san(move)
            board.push(move)

            info_after = engine.analyse(board, chess.engine.Limit(depth=depth))
            cp_after = info_after["score"].pov(mover_color).score(
                mate_score=MATE_SCORE
            )

            cp_loss = max(0, cp_before - cp_after)

            results.append(
                {
                    "move_number": move_number,
                    "color": "white" if mover_color == chess.WHITE else "black",
                    "san": san,
                    "cp_before": cp_before,
                    "cp_after": cp_after,
                    "cp_loss": cp_loss,
                    "classification": classify_move(cp_loss, is_best_move),
                    "best_move_san": None if is_best_move else best_move_san,
                }
            )
        return results
    finally:
        engine.quit()


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze a PGN game with Stockfish.")
    parser.add_argument("pgn_path", help="Path to the .pgn file to analyze")
    parser.add_argument("--depth", type=int, default=16, help="Stockfish search depth")
    args = parser.parse_args()

    results = analyze_game(args.pgn_path, depth=args.depth)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_engine_eval.py -v`
Expected: 8 passed. (Runs actual Stockfish — may take a few seconds.)

- [ ] **Step 6: Commit**

```bash
git add .claude/skills/analyze-game/scripts/engine_eval.py tests/test_engine_eval.py tests/fixtures/scholars_mate.pgn
git commit -m "feat: add Stockfish game analysis and CLI"
```

---

## Task 4: `analyze-game` skill and profile scaffolding

**Files:**
- Create: `.claude/skills/analyze-game/SKILL.md`
- Create: `profile.md`
- Create: `resources/recommended.md`

**Interfaces:**
- Consumes: the CLI from Task 3
  (`.venv/bin/python .claude/skills/analyze-game/scripts/engine_eval.py
  <pgn_path> --depth 16`, JSON on stdout).

- [ ] **Step 1: Create the `games/` and `resources/` directories**

Run: `mkdir -p games resources`

- [ ] **Step 2: Write `profile.md`**

```markdown
# Chess Progress Profile

## Snapshot
No games analyzed yet.

## Recurring weaknesses
(none yet)

## Strengths
(none yet)

## Opening tendencies
(none yet)

## Game log
| Date | Color | Result | Opponent | Notes file |
|------|-------|--------|----------|------------|
```

- [ ] **Step 3: Write `resources/recommended.md`**

```markdown
# Recommended Resources Log

Resources suggested to the user, logged here so suggestions aren't
repeated without reason.
```

- [ ] **Step 4: Write `.claude/skills/analyze-game/SKILL.md`**

```markdown
---
name: analyze-game
description: Analyze a chess game from a PGN (pasted or a file path) for a beginner. Runs Stockfish to find blunders/mistakes/inaccuracies, writes a plain-English analysis, updates the rolling player profile, and suggests resources for recurring weaknesses. Use when the user pastes a PGN and asks for feedback, analysis, or "how did I do" on a recent game.
---

# Analyze Game

Use this skill when the user provides a chess game (pasted PGN text, or
a path to a `.pgn` file) and wants feedback on it.

## Prerequisites

This skill calls a local Python script that talks to a local Stockfish
engine. Both must already be installed (see
`docs/superpowers/specs/2026-08-14-chess-analyzer-design.md` if either
is missing):

- Stockfish on PATH (`brew install stockfish`)
- A Python venv at `.venv/` with dependencies installed
  (`.venv/bin/pip install -r requirements.txt`)

## Steps

1. **Save the PGN.** If the user pasted PGN text, write it to
   `games/YYYY-MM-DD-<slug>.pgn` (today's date). Derive `<slug>` from
   the PGN headers: prefer the opponent's name (whichever side isn't
   the user) lowercased with spaces replaced by `-`; fall back to
   `white-vs-black` using the White/Black header values if no opponent
   is identifiable. If the user gave a file path instead, copy it into
   `games/` following the same naming so a copy always ends up there.

2. **Run the engine analysis.** From the project root:

   ```bash
   .venv/bin/python .claude/skills/analyze-game/scripts/engine_eval.py games/YYYY-MM-DD-<slug>.pgn --depth 16
   ```

   This prints a JSON array to stdout — one object per half-move, each
   with `move_number`, `color`, `san`, `cp_before`, `cp_after`,
   `cp_loss`, `classification` (`best`/`good`/`inaccuracy`/`mistake`/
   `blunder`), and `best_move_san`. Read this output to identify the
   moves that mattered.

3. **Write the analysis file** at
   `games/YYYY-MM-DD-<slug>-analysis.md`, using this structure:

   ```markdown
   # Game Analysis — YYYY-MM-DD

   **Color played:** White|Black
   **Result:** 1-0 | 0-1 | 1/2-1/2
   **Opponent:** <name or "unknown">
   **Time control:** <from PGN header if present, else "unknown">

   ## What went well
   - <2-3 concrete, specific observations — not generic praise>

   ## Key moments
   ### Move <N>: <SAN>
   <Plain-English explanation of what happened, why it mattered, and
   what the better move was (`best_move_san`) and why it's better.
   Avoid assuming chess vocabulary the user hasn't been introduced to
   yet — check `profile.md` for what's already been explained.>

   (repeat for each of the 2-4 moves worth discussing — prioritize the
   highest cp_loss moves, but skip ones redundant with a moment already
   covered)

   ## Takeaways for next game
   - <1-2 concrete, actionable things to focus on>
   ```

   Only discuss moves classified `mistake` or `blunder` as "key
   moments" (occasionally an `inaccuracy` if it's instructive and
   nothing worse happened in the game). Explain the chess reasoning —
   don't just restate the classification.

4. **Update `profile.md`.** Read the current file, then rewrite it in
   place, keeping the same section headings (`## Snapshot`,
   `## Recurring weaknesses`, `## Strengths`, `## Opening tendencies`,
   `## Game log`):
   - Revise the **Snapshot** to reflect the latest read on the user's
     level and trajectory (improving / plateaued / new problem).
   - Update **Recurring weaknesses**: if this game's key moments match
     an existing weakness, note the recurrence (don't duplicate the
     line); if it's a new pattern, add it.
   - Update **Strengths** similarly.
   - Update **Opening tendencies** if the game reveals something new
     about what the user plays and how it's going.
   - Append one row to the **Game log** table:
     `| YYYY-MM-DD | White/Black | Result | Opponent | games/YYYY-MM-DD-<slug>-analysis.md |`

5. **Consider a resource suggestion.** Compare the updated "Recurring
   weaknesses" against `resources/recommended.md`. If a weakness is
   recurring (shown up in 2+ games) and nothing already recommended
   targets it, suggest one specific, targeted resource (a puzzle
   theme, a video, a book chapter — use web search for something
   current/specific if useful). Append it to
   `resources/recommended.md`:

   ```markdown
   ## YYYY-MM-DD — <short title>
   Why: <which recurring weakness this addresses, and evidence>
   Suggestion: <specific resource, with a link if you have one>
   ```

   Skip this step if no weakness clearly warrants a new suggestion —
   don't force a recommendation every game.

6. **Summarize for the user in chat**: a short version of the
   analysis file's key moments and takeaways, plus any new resource
   suggestion. Don't just say "I've saved the analysis" — give the
   actual feedback in the conversation too.
```

- [ ] **Step 5: Verify the skill frontmatter is well-formed**

Run: `head -5 .claude/skills/analyze-game/SKILL.md`
Expected:
```
---
name: analyze-game
description: Analyze a chess game from a PGN (pasted or a file path) for a beginner. ...
---
```

- [ ] **Step 6: Commit**

```bash
git add .claude/skills/analyze-game/SKILL.md profile.md resources/recommended.md
git commit -m "feat: add analyze-game skill and profile scaffolding"
```

---

## Task 5: End-to-end verification

**Files:** none (verification only).

- [ ] **Step 1: Run the full test suite**

Run: `.venv/bin/python -m pytest -v`
Expected: all 8 tests pass.

- [ ] **Step 2: Run the exact CLI command documented in `SKILL.md`**

Run:
```bash
.venv/bin/python .claude/skills/analyze-game/scripts/engine_eval.py tests/fixtures/scholars_mate.pgn --depth 16
```
Expected: a JSON array with 7 entries printed to stdout; the entry
with `"move_number": 3, "color": "black"` has `"san": "Nf6"` and
`"classification": "blunder"`.

- [ ] **Step 3: Confirm the scaffolded files read correctly**

Run: `cat profile.md && echo --- && cat resources/recommended.md`
Expected: `profile.md` shows the five section headings from the
Global Constraints; `resources/recommended.md` shows its header line.

- [ ] **Step 4: Confirm a clean working tree**

Run: `git status`
Expected: `nothing to commit, working tree clean`.

If Step 4 shows uncommitted changes, review and commit them before
considering this plan complete.
