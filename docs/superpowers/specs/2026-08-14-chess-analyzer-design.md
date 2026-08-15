# Chess Game Analyzer — Design

## Purpose

A personal chess coaching system for a total beginner. The user pastes a
PGN of a recently played game; Claude analyzes it (with engine backing),
explains what went well and what went wrong in plain language, tracks
progress across games over time, and recommends resources targeted at
the user's actual recurring weaknesses.

## Success criteria

- Pasting a PGN and asking for analysis produces a beginner-friendly
  write-up identifying the 2-4 moments that mattered most, in plain
  English, not just eval numbers.
- After several games, Claude can answer "how am I improving?" by
  reading `profile.md` rather than re-reading every game.
- Resource suggestions are targeted at real recurring patterns (e.g.
  hanging pieces, missing back-rank threats) and don't repeat
  previously-suggested resources without reason.

## Directory structure

```
chess_analyzer/
├── .claude/skills/analyze-game/
│   ├── SKILL.md
│   └── scripts/
│       └── engine_eval.py       # calls Stockfish, outputs eval per move + flags
├── profile.md                    # rolling summary of the user's progress
├── games/
│   ├── YYYY-MM-DD-<slug>.pgn
│   └── YYYY-MM-DD-<slug>-analysis.md
└── resources/
    └── recommended.md            # log of suggested resources + why + when
```

## Components

### 1. `scripts/engine_eval.py`

A small script the skill invokes via Bash. Input: a PGN file path.
Output: structured (JSON) per-move data — eval before/after each move,
classification (blunder / mistake / inaccuracy / good / best), and the
engine's best line where the played move differed significantly.

- Uses the `python-chess` library to parse the PGN and drive Stockfish
  via UCI.
- Analysis depth: fixed low-medium depth (e.g. depth 16-18, or a short
  movetime like 0.5s/move) — enough to reliably catch beginner-level
  blunders without long wait times. Not tuned for GM-level precision.
- Classification thresholds (centipawn loss), roughly:
  - Blunder: eval swing ≥ 200cp (or a mate missed/allowed)
  - Mistake: 100-200cp
  - Inaccuracy: 50-100cp
- This script is a pure data-generation tool. It does not write
  English explanations — that's Claude's job, informed by this output.

### 2. `analyze-game` skill

Triggered when the user provides a PGN (pasted or a file path) and asks
for analysis/feedback. Steps the skill encodes:

1. Save the PGN to `games/YYYY-MM-DD-<opponent-or-slug>.pgn`. If the
   user doesn't give an opponent name, derive a slug from the PGN
   headers (Black/White/Result) or ask.
2. Run `scripts/engine_eval.py` on the saved PGN to get structured
   move-by-move data.
3. Claude reads the engine output plus the PGN and writes
   `games/<same-slug>-analysis.md` containing:
   - Quick header: date, color played, result, opponent (if known),
     time control.
   - What went well (2-3 concrete things, not generic praise).
   - Key moments (2-4 moves) — what happened, why it mattered, what
     the better move was and why, explained for a beginner (no
     assumed knowledge of tactical vocabulary beyond what's
     introduced in prior sessions per `profile.md`).
   - One or two takeaways to focus on next game.
4. Claude updates `profile.md` (read-modify-write, not append-only):
   - Recurring mistake patterns, with rough frequency/recency.
   - Strengths that are showing up consistently.
   - Opening tendencies (what the user plays, how it's going).
   - A short trajectory note (improving / plateaued / new problem
     emerging) — Claude's qualitative judgment, revisited each game.
5. Claude cross-references the updated `profile.md` weaknesses against
   `resources/recommended.md` (to avoid duplicates) and, if a targeted
   resource fits, appends a suggestion with a one-line rationale. Not
   every game needs a new resource suggestion — only when there's a
   clear match.

### 3. `profile.md`

Free-form markdown, structured with stable headings so Claude can
reliably update sections rather than append indefinitely:

```markdown
# Chess Progress Profile

## Snapshot
(1-2 sentence current read on where the user is at)

## Recurring weaknesses
- ...

## Strengths
- ...

## Opening tendencies
- ...

## Game log
| Date | Color | Result | Opponent | Notes file |
```

The "Game log" table is the one append-only part — a lightweight index
into `games/`.

### 4. `resources/recommended.md`

Append-only log:

```markdown
## 2026-08-14 — Puzzle theme: back-rank tactics
Why: back-rank vulnerability showed up in games on 2026-08-10 and
2026-08-14.
Suggestion: [Lichess back-rank puzzle set / specific link]
```

## Setup

- Install Stockfish via Homebrew: `brew install stockfish`.
- Install `python-chess` (via pip, in a venv or with `--user`) for PGN
  parsing and UCI communication in `engine_eval.py`.
- Git repo initialized in `chess_analyzer/` so history of games and
  profile evolution is itself tracked (also gives the user a diff view
  of how `profile.md` changes over time).

## Out of scope (v1)

- Auto-generating custom puzzles from the user's own missed tactics
  (nice future extension, not needed to start).
- Opening-repertoire building/tracking beyond noting tendencies.
- Any UI beyond markdown files + chat interaction.
- Support for other game formats (e.g. FEN-only positions, non-PGN
  inputs).
