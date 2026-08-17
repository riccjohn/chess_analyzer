"""Tests for the `/analyze` orchestration flow
(``chess_analyzer/commands/analyze.py``, not yet implemented as of this
test file -- see .yaks/chess-analyzer-tui/p6-analyze-command and
docs/superpowers/specs/2026-08-16-tui-app-design.md -> "Analyze flow
(commands/analyze.py)").

Architectural contract under test:

- ``chess_analyzer.commands.analyze`` exposes:
  - ``run_analyze(pgn_text, *, user_color, provider, data_dir, depth=16,
    today=None) -> AnalyzeResult`` -- pure orchestration. It never talks
    to Stockfish or an LLM directly; it delegates to
    ``chess_analyzer.engine.engine_eval.analyze_game`` (per-move cp-loss
    JSON), ``chess_analyzer.analysis.key_moments.select_key_moments``
    (deterministic, no LLM), the injected ``Provider.generate()`` (two
    calls: analysis body, then profile-update prose), and
    ``chess_analyzer.storage`` (``merge_profile_sections`` /
    ``append_game_log_row``) for every edit to ``profile.md`` -- never a
    raw ``profile_path.write_text(...)`` of the whole file.
  - ``AnalyzeResult`` -- a value object with (at least) ``.status``,
    ``.message``, ``.pgn_path``, ``.analysis_path``, and
    ``.profile_warning`` attributes.
  - The module does its own file I/O for the PGN and ``-analysis.md``
    files (there's no ``storage.py`` helper for those -- only
    ``profile.md`` edits are required to go through ``storage.py``), but
    resolves the data root via ``data_dir`` -- a plain ``Path`` passed in
    by the caller (mirrors ``storage.get_data_dir()``'s return value; no
    test here touches the real home directory).
  - It imports ``chess_analyzer.engine.engine_eval`` as a module (not
    ``from ... import analyze_game``), matching the patch-the-module
    convention already used by
    ``chess_analyzer/llm/anthropic_provider.py`` (see
    ``tests/test_llm_providers.py``) -- so tests here patch
    ``chess_analyzer.commands.analyze.engine_eval.analyze_game`` rather
    than hitting a real Stockfish binary.

Behavioral contract under test (see the phase's Agent Context):

1. Happy path: given a PGN and a fake ``Provider`` returning canned
   analysis/profile-update text, ``run_analyze`` writes the PGN file,
   the ``-analysis.md`` file, and merges updates into ``profile.md`` --
   all three exist with expected content afterward.
2. If the fake ``Provider`` raises on its *second* call (the
   profile-update step) but succeeds on the first (the analysis body),
   the analysis file is still written and kept, and the result reports
   a profile-update warning instead of the call raising.
3. A PGN with zero moves (``engine_eval.analyze_game`` returns ``[]``)
   short-circuits to an explicit "nothing to analyze" result, with no
   files written and the ``Provider`` never invoked.
4. The prompt sent to ``Provider.generate()`` for the analysis-body call
   includes the PGN text, the selected key moments (something derived
   from key-moment selection, not just incidentally present in the raw
   PGN), and the current ``profile.md`` content.

No test in this file hits Stockfish or a real LLM: ``engine_eval.analyze_game``
is monkeypatched and ``Provider`` is a small fake, per the phase's
"Inject a fake Provider implementation -- no real LLM/network calls"
constraint. Every test uses a ``tmp_path``-derived ``data_dir`` (the
Phase P4 ``storage.py`` interfaces' style) -- the real
``~/.local/share/chess-analyzer/`` is never touched.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from chess_analyzer.llm.base import ProviderError

PROFILE_MD_PATH = Path(__file__).resolve().parent.parent / "profile.md"


# ---------------------------------------------------------------------------
# Shared fixtures / fakes
# ---------------------------------------------------------------------------


@pytest.fixture()
def data_dir(tmp_path, profile_template) -> Path:
    """An isolated data directory, seeded with a real profile.md, that
    stands in for ``storage.get_data_dir()``'s return value. Never the
    real home directory.
    """
    d = tmp_path / "data"
    d.mkdir()
    (d / "profile.md").write_text(profile_template)
    return d


class FakeProvider:
    """A fake ``Provider`` (see chess_analyzer/llm/base.py) that returns
    canned responses in order and never makes a network call. Records
    every ``generate()`` invocation for assertions.
    """

    def __init__(self, responses):
        self._responses = list(responses)
        self.calls: list[dict] = []

    def generate(self, prompt: str, system: str | None = None) -> str:
        self.calls.append({"prompt": prompt, "system": system})
        if not self._responses:
            raise AssertionError(
                "FakeProvider.generate() called more times than the test "
                "supplied canned responses for"
            )
        response = self._responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


SAMPLE_PGN = (
    '[Event "Casual Game"]\n'
    '[Site "?"]\n'
    '[Date "2026.08.10"]\n'
    '[Round "?"]\n'
    '[White "TestUser"]\n'
    '[Black "Magnus"]\n'
    '[Result "1-0"]\n'
    "\n"
    "1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0\n"
)

EMPTY_PGN = (
    '[Event "Casual Game"]\n'
    '[Site "?"]\n'
    '[Date "2026.08.10"]\n'
    '[Round "?"]\n'
    '[White "TestUser"]\n'
    '[Black "Magnus"]\n'
    '[Result "*"]\n'
    "\n"
    "*\n"
)

# One JSON move-record per half-move of SAMPLE_PGN, in the exact shape
# chess_analyzer.engine.engine_eval.analyze_game() produces. White's Qh5
# is the standout blunder among the user's own (white) moves.
FAKE_MOVE_RECORDS = [
    {
        "move_number": 1,
        "color": "white",
        "san": "e4",
        "cp_before": 30,
        "cp_after": 25,
        "cp_loss": 5,
        "classification": "good",
        "best_move_san": None,
    },
    {
        "move_number": 1,
        "color": "black",
        "san": "e5",
        "cp_before": 25,
        "cp_after": 30,
        "cp_loss": 0,
        "classification": "best",
        "best_move_san": None,
    },
    {
        "move_number": 2,
        "color": "white",
        "san": "Qh5",
        "cp_before": 30,
        "cp_after": -220,
        "cp_loss": 250,
        "classification": "blunder",
        "best_move_san": "Nf3",
    },
    {
        "move_number": 2,
        "color": "black",
        "san": "Nc6",
        "cp_before": -220,
        "cp_after": -215,
        "cp_loss": 5,
        "classification": "good",
        "best_move_san": None,
    },
    {
        "move_number": 3,
        "color": "white",
        "san": "Bc4",
        "cp_before": -215,
        "cp_after": -210,
        "cp_loss": 5,
        "classification": "good",
        "best_move_san": None,
    },
    {
        "move_number": 3,
        "color": "black",
        "san": "Nf6",
        "cp_before": -210,
        "cp_after": 100000,
        "cp_loss": 100210,
        "classification": "blunder",
        "best_move_san": "g6",
    },
    {
        "move_number": 4,
        "color": "white",
        "san": "Qxf7#",
        "cp_before": 100000,
        "cp_after": 100000,
        "cp_loss": 0,
        "classification": "best",
        "best_move_san": None,
    },
]

CANNED_ANALYSIS_BODY = (
    "# Game Analysis — 2026-08-10\n\n"
    "**Color played:** White\n"
    "**Result:** 1-0\n\n"
    "## Key moments\n"
    "### Move 2: Qh5\n"
    "Bringing the queen out on move 2 invites tempo-gaining developing "
    "moves from Black.\n\n"
    "## Takeaways for next game\n"
    "- Develop knights and bishops before the queen\n"
)

CANNED_PROFILE_UPDATE = (
    "## Recurring weaknesses\n"
    "- Brings the queen out too early\n\n"
    "## Strengths\n"
    "- Converts a won position into checkmate\n"
)


class _FakeEngineEval:
    """Stand-in for chess_analyzer.engine.engine_eval.analyze_game --
    records every call and returns canned move records without ever
    invoking Stockfish.
    """

    def __init__(self, records):
        self._records = records
        self.calls: list[dict] = []

    def __call__(self, pgn_path, depth=16):
        self.calls.append({"pgn_path": pgn_path, "depth": depth})
        return self._records


@pytest.fixture()
def analyze_command(monkeypatch):
    """Import the module under test and patch its engine_eval.analyze_game
    to a no-Stockfish fake by default (individual tests may re-patch with
    their own fake to assert on call args / return different records).
    """
    from chess_analyzer.commands import analyze as analyze_command

    fake_engine = _FakeEngineEval(FAKE_MOVE_RECORDS)
    monkeypatch.setattr(analyze_command.engine_eval, "analyze_game", fake_engine)
    analyze_command._fake_engine = fake_engine  # stash for tests that want it
    return analyze_command


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


def test_run_analyze_writes_pgn_analysis_and_profile_files(analyze_command, data_dir):
    provider = FakeProvider([CANNED_ANALYSIS_BODY, CANNED_PROFILE_UPDATE])

    result = analyze_command.run_analyze(
        SAMPLE_PGN,
        user_color="white",
        provider=provider,
        data_dir=data_dir,
        today=date(2026, 8, 10),
    )

    assert result.status == "ok"

    pgn_path = data_dir / "games" / "2026-08-10-magnus.pgn"
    analysis_path = data_dir / "games" / "2026-08-10-magnus-analysis.md"

    assert pgn_path.exists()
    assert pgn_path.read_text() == SAMPLE_PGN

    assert analysis_path.exists()
    assert analysis_path.read_text().strip() == CANNED_ANALYSIS_BODY.strip()

    assert result.pgn_path == pgn_path
    assert result.analysis_path == analysis_path

    profile_text = (data_dir / "profile.md").read_text()
    assert "Brings the queen out too early" in profile_text
    assert "Converts a won position into checkmate" in profile_text
    # Untouched sections must survive the merge byte-identical to the
    # template -- this is the whole point of routing edits through
    # storage.merge_profile_sections() instead of a raw file overwrite.
    assert "## Opening tendencies\n(none yet)\n" in profile_text
    assert (
        "## Player identity\n"
        "(not yet set — ask the user for their chess.com/lichess username(s) "
        "or name on first use, and record here)\n"
    ) in profile_text


def test_run_analyze_appends_game_log_row(analyze_command, data_dir):
    provider = FakeProvider([CANNED_ANALYSIS_BODY, CANNED_PROFILE_UPDATE])

    analyze_command.run_analyze(
        SAMPLE_PGN,
        user_color="white",
        provider=provider,
        data_dir=data_dir,
        today=date(2026, 8, 10),
    )

    profile_text = (data_dir / "profile.md").read_text()
    game_log_section = profile_text.split("## Game log", 1)[1]

    assert "2026-08-10" in game_log_section
    assert "White" in game_log_section
    assert "1-0" in game_log_section
    assert "Magnus" in game_log_section
    assert "games/2026-08-10-magnus-analysis.md" in game_log_section


def test_run_analyze_calls_provider_generate_exactly_twice(analyze_command, data_dir):
    provider = FakeProvider([CANNED_ANALYSIS_BODY, CANNED_PROFILE_UPDATE])

    analyze_command.run_analyze(
        SAMPLE_PGN,
        user_color="white",
        provider=provider,
        data_dir=data_dir,
        today=date(2026, 8, 10),
    )

    assert len(provider.calls) == 2


def test_run_analyze_passes_depth_through_to_engine_eval(analyze_command, data_dir):
    provider = FakeProvider([CANNED_ANALYSIS_BODY, CANNED_PROFILE_UPDATE])

    analyze_command.run_analyze(
        SAMPLE_PGN,
        user_color="white",
        provider=provider,
        data_dir=data_dir,
        depth=20,
        today=date(2026, 8, 10),
    )

    fake_engine = analyze_command._fake_engine
    assert len(fake_engine.calls) == 1
    assert fake_engine.calls[0]["depth"] == 20


# ---------------------------------------------------------------------------
# Profile-update step fails but analysis is kept
# ---------------------------------------------------------------------------


def test_run_analyze_keeps_analysis_file_when_profile_update_raises(
    analyze_command, data_dir
):
    provider = FakeProvider([CANNED_ANALYSIS_BODY, ProviderError("model unavailable")])

    result = analyze_command.run_analyze(
        SAMPLE_PGN,
        user_color="white",
        provider=provider,
        data_dir=data_dir,
        today=date(2026, 8, 10),
    )

    # Must not propagate the ProviderError -- reaching this line at all is
    # part of the assertion.
    analysis_path = data_dir / "games" / "2026-08-10-magnus-analysis.md"
    assert analysis_path.exists()
    assert analysis_path.read_text().strip() == CANNED_ANALYSIS_BODY.strip()

    pgn_path = data_dir / "games" / "2026-08-10-magnus.pgn"
    assert pgn_path.exists()

    assert result.status == "ok"
    assert result.profile_warning
    assert isinstance(result.profile_warning, str)

    # Both calls were attempted (the second one raised).
    assert len(provider.calls) == 2


def test_run_analyze_profile_update_failure_does_not_raise(analyze_command, data_dir):
    provider = FakeProvider([CANNED_ANALYSIS_BODY, ProviderError("model unavailable")])

    # The assertion here *is* that this doesn't raise.
    analyze_command.run_analyze(
        SAMPLE_PGN,
        user_color="white",
        provider=provider,
        data_dir=data_dir,
        today=date(2026, 8, 10),
    )


# ---------------------------------------------------------------------------
# Zero-move PGN
# ---------------------------------------------------------------------------


def test_run_analyze_zero_moves_returns_nothing_to_analyze(monkeypatch, data_dir):
    from chess_analyzer.commands import analyze as analyze_command

    empty_engine = _FakeEngineEval([])
    monkeypatch.setattr(analyze_command.engine_eval, "analyze_game", empty_engine)

    provider = FakeProvider([])  # generate() must never be called

    result = analyze_command.run_analyze(
        EMPTY_PGN,
        user_color="white",
        provider=provider,
        data_dir=data_dir,
        today=date(2026, 8, 10),
    )

    assert result.status == "nothing_to_analyze"
    assert result.pgn_path is None
    assert result.analysis_path is None
    assert provider.calls == []


def test_run_analyze_zero_moves_writes_no_files(monkeypatch, data_dir, profile_template):
    from chess_analyzer.commands import analyze as analyze_command

    empty_engine = _FakeEngineEval([])
    monkeypatch.setattr(analyze_command.engine_eval, "analyze_game", empty_engine)

    provider = FakeProvider([])

    analyze_command.run_analyze(
        EMPTY_PGN,
        user_color="white",
        provider=provider,
        data_dir=data_dir,
        today=date(2026, 8, 10),
    )

    games_dir = data_dir / "games"
    assert not games_dir.exists() or not any(games_dir.iterdir())

    # profile.md must be completely untouched -- byte-for-byte identical
    # to what it was before the call.
    assert (data_dir / "profile.md").read_text() == profile_template


# ---------------------------------------------------------------------------
# Prompt contents for the analysis-body Provider.generate() call
# ---------------------------------------------------------------------------


def test_analysis_prompt_includes_pgn_key_moments_and_profile(monkeypatch, tmp_path):
    from chess_analyzer.commands import analyze as analyze_command

    fake_engine = _FakeEngineEval(FAKE_MOVE_RECORDS)
    monkeypatch.setattr(analyze_command.engine_eval, "analyze_game", fake_engine)

    marker = "PROFILE-CONTENT-MARKER-9f3a2c"
    seeded_profile = PROFILE_MD_PATH.read_text().replace(
        "No games analyzed yet.", f"No games analyzed yet. {marker}"
    )
    d = tmp_path / "data"
    d.mkdir()
    (d / "profile.md").write_text(seeded_profile)

    provider = FakeProvider([CANNED_ANALYSIS_BODY, CANNED_PROFILE_UPDATE])

    analyze_command.run_analyze(
        SAMPLE_PGN,
        user_color="white",
        provider=provider,
        data_dir=d,
        today=date(2026, 8, 10),
    )

    assert len(provider.calls) == 2
    analysis_prompt = provider.calls[0]["prompt"]

    # The PGN itself.
    assert "Qh5" in analysis_prompt
    assert "e4 e5" in analysis_prompt

    # Something derived from key-moment *selection* -- not just
    # incidentally present because it's a SAN token in the raw PGN.
    # Qh5's cp_loss (250) / "blunder" classification only exist in the
    # engine_eval move records, so their presence proves the selected
    # key moments (not just the raw PGN) were included.
    assert "250" in analysis_prompt or "blunder" in analysis_prompt

    # The current profile.md content.
    assert marker in analysis_prompt
