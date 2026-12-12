"""Review one PGN game for exploratory tactic candidates.

The puzzle-trained classifier supplies weak tactic hypotheses. Stockfish
provides legal principal variations and a reference evaluation; neither is
treated as proof that a tactic was available or missed.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chess
import chess.engine
import chess.pgn
import numpy as np

try:
    from .train_tactic_detector import _features, load_detector
except ImportError:
    from train_tactic_detector import _features, load_detector


DEFAULT_MODEL = Path(__file__).resolve().parents[1] / "artifacts" / "autofill_position_supervision" / "autofill_position_detector.joblib"
DEFAULT_MIN_SCORE = 0.12


@dataclass
class PlyReview:
    """Analysis fields for a single played move and its pre-move position."""

    ply: int
    fullmove: int
    side: str
    fen: str
    played_san: str
    played_uci: str
    tactics: list[tuple[str, float]]
    engine_lines: list[dict[str, Any]]
    played_score_cp: int | None
    best_score_cp: int | None


def _score_cp(info: dict[str, Any], turn: chess.Color) -> int | None:
    """Return centipawn score from the side-to-move perspective."""
    score = info.get("score")
    return score.pov(turn).score(mate_score=100_000) if score is not None else None


def _uci_path(requested: str | None) -> str | None:
    """Resolve an explicitly supplied or PATH Stockfish executable."""
    if requested:
        candidate = Path(requested).expanduser()
        if candidate.is_file():
            return str(candidate.resolve())
        found = shutil.which(requested)
        if found:
            return found
        raise FileNotFoundError(f"Stockfish executable not found: {requested}")
    return shutil.which("stockfish") or shutil.which("stockfish.exe")


def _position_tactics(detector: Any, board: chess.Board, min_score: float,
                      relative_threshold: float, max_tactics: int) -> list[tuple[str, float]]:
    """Score tactics and abstain when the best uncalibrated score is too low."""
    scores = detector.predict_proba(np.asarray([_features(board.fen())]))[0]
    order = np.argsort(scores)[::-1]
    if not len(order) or float(scores[order[0]]) < min_score:
        return []
    top_score = float(scores[order[0]])
    candidates = [(str(detector.classes_[int(index)]), float(scores[index]))
                  for index in order
                  if float(scores[index]) >= min_score
                  and float(scores[index]) >= top_score * relative_threshold]
    return candidates[:max_tactics]


def analyze_game(pgn_path: Path, model_path: Path = DEFAULT_MODEL,
                 stockfish_path: str | None = None, depth: int = 12,
                 multipv: int = 3, side: str = "both", min_score: float = 0.5,
                 relative_threshold: float = 0.75, max_tactics: int = 3) -> tuple[dict[str, str], list[PlyReview], str | None]:
    """Analyze one PGN mainline, using Stockfish when an executable is available."""
    if not pgn_path.is_file():
        raise FileNotFoundError(f"PGN file not found: {pgn_path}")
    if not model_path.is_file():
        raise FileNotFoundError(f"Tactic model not found: {model_path}")
    if depth < 1 or multipv < 1 or max_tactics < 1:
        raise ValueError("depth, multipv, and max_tactics must be positive")
    if not 0.0 <= min_score <= 1.0 or not 0.0 < relative_threshold <= 1.0:
        raise ValueError("min_score must be in [0, 1] and relative_threshold in (0, 1]")

    with pgn_path.open("r", encoding="utf-8-sig", errors="replace") as handle:
        game = chess.pgn.read_game(handle)
    if game is None:
        raise ValueError("No PGN game found in the input file")
    if game.errors:
        messages = "; ".join(str(error) for error in game.errors[:3])
        raise ValueError(f"PGN contains parse errors: {messages}")
    detector = load_detector(model_path)
    engine_executable = _uci_path(stockfish_path)
    engine = chess.engine.SimpleEngine.popen_uci(engine_executable) if engine_executable else None
    reviews: list[PlyReview] = []
    board = game.board()
    try:
        for ply, move in enumerate(game.mainline_moves(), start=1):
            if move not in board.legal_moves:
                raise ValueError(f"Illegal move at ply {ply}: {move.uci()}")
            mover = "White" if board.turn == chess.WHITE else "Black"
            fen = board.fen()
            played_san = board.san(move)
            include_side = side == "both" or (side == "white" and board.turn == chess.WHITE) or (side == "black" and board.turn == chess.BLACK)
            if include_side:
                tactics = _position_tactics(detector, board, min_score, relative_threshold, max_tactics)
                lines: list[dict[str, Any]] = []
                played_cp = best_cp = None
                if engine is not None:
                    infos = engine.analyse(board, chess.engine.Limit(depth=depth), multipv=multipv)
                    if isinstance(infos, dict):
                        infos = [infos]
                    for info in infos:
                        pv = info.get("pv", [])
                        if pv:
                            line_board = board.copy()
                            sans = []
                            for candidate_move in pv:
                                sans.append(line_board.san(candidate_move))
                                line_board.push(candidate_move)
                            lines.append({"moves": sans, "first_uci": pv[0].uci(),
                                          "score_cp": _score_cp(info, board.turn)})
                    best_cp = _score_cp(infos[0], board.turn) if infos else None
                    if any(line["first_uci"] == move.uci() for line in lines):
                        played_cp = next(line["score_cp"] for line in lines if line["first_uci"] == move.uci())
                    else:
                        played_info = engine.analyse(board, chess.engine.Limit(depth=depth), root_moves=[move])
                        played_cp = _score_cp(played_info, board.turn)
                reviews.append(PlyReview(ply, board.fullmove_number, mover, fen,
                                         played_san, move.uci(), tactics, lines,
                                         played_cp, best_cp))
            board.push(move)
    finally:
        if engine is not None:
            engine.quit()
    return dict(game.headers), reviews, engine_executable


def _render_report(headers: dict[str, str], reviews: list[PlyReview], pgn_path: Path,
                   engine_path: str | None, depth: int, multipv: int,
                   side: str, min_score: float, relative_threshold: float,
                   max_tactics: int, model_path: Path) -> str:
    """Render a self-contained Markdown game review."""
    white, black = headers.get("White", "White"), headers.get("Black", "Black")
    title = f"{white} vs {black}"
    lines = [f"# Tactic candidate review: {title}", "",
             f"- **Input:** `{pgn_path.name}`",
             f"- **Result:** {headers.get('Result', '*')}",
             f"- **Date:** {headers.get('Date', 'unknown')}",
             f"- **Positions reviewed:** {len(reviews)}",
             f"- **Model:** `{model_path}`; minimum score {min_score:.2f}, relative threshold {relative_threshold:.2f}, up to {max_tactics} labels",
             f"- **Review side:** {side}",
             f"- **Stockfish:** `{engine_path}` at depth {depth}, MultiPV {multipv}" if engine_path else "- **Stockfish:** unavailable; model screening only",
             "", "> This is an exploratory aid, not a validated tactic detector. Model scores are uncalibrated. A tactic label is not linked to a verified move, and engine lines do not prove that a tactic exists or that a played move was objectively best.", ""]
    flagged = 0
    for review in reviews:
        label = f"{review.fullmove}.{'' if review.side == 'White' else '...'}"
        lines.extend([f"## Ply {review.ply} — {review.side} to move ({label})", "",
                      f"- **Played:** `{review.played_san}` (`{review.played_uci}`)",
                      f"- **Position (FEN):** `{review.fen}`", "",
                      "```text", chess.Board(review.fen).unicode(borders=True), "```"])
        if review.tactics:
            flagged += 1
            lines.append("- **Candidate tactic labels:** " + ", ".join(
                f"`{name}` (score {score:.3f})" for name, score in review.tactics))
        else:
            lines.append("- **Candidate tactic labels:** no label passed the screening threshold (abstained)")
        if review.engine_lines:
            lines.append("- **Stockfish candidate lines:**")
            for item in review.engine_lines:
                line_text = " ".join(item["moves"])
                score = item["score_cp"]
                lines.append(f"  - `{line_text}` (evaluation {score / 100:+.2f} pawns from side-to-move perspective)")
            if review.played_score_cp is not None and review.best_score_cp is not None:
                loss = max(0, review.best_score_cp - review.played_score_cp)
                lines.append(f"- **Engine comparison for played move:** {review.played_score_cp / 100:+.2f} pawns; top-line score {review.best_score_cp / 100:+.2f}; difference {loss / 100:.2f} pawns at this search depth. This is search-dependent, not a tactic verdict.")
        lines.append("")
    lines[5] = f"- **Positions with model tactic candidates:** {flagged} / {len(reviews)}"
    lines.extend(["## How to read this report", "",
                  "The model only screens positions using patterns learned from puzzle-derived labels. A candidate label means ‘inspect this position,’ not ‘this tactic is definitely present.’ Stockfish lines show moves it searched at the stated depth and may help direct review; they are neither exhaustive nor proof of a tactic. Scores are from the side-to-move perspective. No rating or player-strength judgment is made.", ""])
    return "\n".join(lines)


def main() -> int:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description="Analyze one PGN game for exploratory tactic candidates.")
    parser.add_argument("pgn", type=Path, help="Input PGN file (first game/mainline is analyzed)")
    parser.add_argument("-o", "--output", type=Path, help="Markdown report path (default: <PGN name>_tactic_review.md)")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL, help=f"Saved detector (default: {DEFAULT_MODEL})")
    parser.add_argument("--stockfish", help="Stockfish executable path; defaults to searching PATH")
    parser.add_argument("--depth", type=int, default=12, help="Stockfish search depth (default: 12)")
    parser.add_argument("--multipv", type=int, default=3, help="Stockfish candidate lines per position (default: 3)")
    parser.add_argument("--side", choices=("both", "white", "black"), default="both", help="Which side's turns to analyze")
    parser.add_argument("--min-score", type=float, default=DEFAULT_MIN_SCORE, help=f"Minimum uncalibrated model score to flag a label (default: {DEFAULT_MIN_SCORE})")
    parser.add_argument("--relative-threshold", type=float, default=0.75, help="Also require score >= this fraction of the top score (default: 0.75)")
    parser.add_argument("--max-tactics", type=int, default=3, help="Maximum tactic labels per position (default: 3)")
    args = parser.parse_args()
    output_path = args.output or args.pgn.with_name(f"{args.pgn.stem}_tactic_review.md")
    try:
        headers, reviews, engine_path = analyze_game(args.pgn, args.model, args.stockfish,
            args.depth, args.multipv, args.side, args.min_score, args.relative_threshold,
            args.max_tactics)
        report = _render_report(headers, reviews, args.pgn, engine_path, args.depth,
                                args.multipv, args.side, args.min_score,
                                args.relative_threshold, args.max_tactics, args.model)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(report, encoding="utf-8")
    except (OSError, ValueError, chess.engine.EngineError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    print(f"Analyzed {len(reviews)} positions. Report: {output_path.resolve()}")
    if engine_path is None:
        print("Stockfish was not found. Install it or pass --stockfish PATH to include engine analysis.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
