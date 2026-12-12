"""Tests for the single-game review CLI."""
from __future__ import annotations

import numpy as np

from src import analyze_game


class FakeDetector:
    """Small deterministic stand-in for the saved classifier."""

    classes_ = np.asarray(["fork", "mateIn1"])

    def predict_proba(self, features: np.ndarray) -> np.ndarray:
        assert features.shape[0] == 1
        return np.asarray([[0.82, 0.2]])


def test_analyze_game_extracts_pre_move_context_and_tactic(tmp_path, monkeypatch):
    """The report review row refers to the board before the played move."""
    pgn_path = tmp_path / "sample.pgn"
    pgn_path.write_text(
        '[Event "Test"]\n[White "Alice"]\n[Black "Bob"]\n[Result "1-0"]\n\n1. e4 1-0\n',
        encoding="utf-8",
    )
    model_path = tmp_path / "model.joblib"
    model_path.write_bytes(b"model placeholder")
    monkeypatch.setattr(analyze_game, "load_detector", lambda _: FakeDetector())

    headers, reviews, engine_path = analyze_game.analyze_game(
        pgn_path, model_path=model_path, stockfish_path=None, min_score=0.5
    )

    assert headers["White"] == "Alice"
    assert engine_path is None
    assert len(reviews) == 1
    assert reviews[0].ply == 1
    assert reviews[0].side == "White"
    assert reviews[0].played_san == "e4"
    assert reviews[0].fen == "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    assert reviews[0].tactics == [("fork", 0.82)]


def test_abstains_below_minimum_score(tmp_path, monkeypatch):
    """Low model scores produce an explicit empty tactic candidate list."""
    pgn_path = tmp_path / "sample.pgn"
    pgn_path.write_text("1. e4 *\n", encoding="utf-8")
    model_path = tmp_path / "model.joblib"
    model_path.write_bytes(b"model placeholder")

    class LowScoreDetector(FakeDetector):
        def predict_proba(self, features: np.ndarray) -> np.ndarray:
            return np.asarray([[0.2, 0.1]])

    monkeypatch.setattr(analyze_game, "load_detector", lambda _: LowScoreDetector())
    _, reviews, _ = analyze_game.analyze_game(pgn_path, model_path=model_path)
    assert reviews[0].tactics == []

