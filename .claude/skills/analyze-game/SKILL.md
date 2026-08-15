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
