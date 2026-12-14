"""Build a separate, engine-screened pool of puzzle-shaped no-tactic examples."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import sqlite3
import sys
import time
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import chess
import chess.engine

from src.prepare_data import PUZZLE_COLUMNS


ROOT = Path(__file__).resolve().parents[1]
DATABASE_DEFAULT = ROOT / "data" / "processed" / "project.sqlite"
MANIFEST_DEFAULT = ROOT / "data" / "processed" / "provenance_manifest.json"
OUTPUT_DEFAULT = ROOT / "data" / "derived" / "no_tactic_positions.csv"
PROVENANCE_DEFAULT = ROOT / "data" / "derived" / "no_tactic_provenance.json"
STOCKFISH_DEFAULT = ROOT / "stockfish" / "stockfish-windows-x86-64-universal.exe"

NO_TACTIC_THEME = "noTactic"
NO_TACTIC_DISPLAY_NAME = "No tactic"
ANALYSIS_TIME_SECONDS = 0.05
MULTIPV = 2
THREADS = 1
HASH_MIB = 16
AMBIGUOUS_GAP_CP = 100
CLEAR_ADVANTAGE_GAP_CP = 200
NATURAL_MOVE_GAP_CP = 250

MOTIF_THEMES = (
    "attraction",
    "capturingDefender",
    "clearance",
    "collinearMove",
    "defensiveMove",
    "deflection",
    "discoveredAttack",
    "discoveredCheck",
    "doubleCheck",
    "fork",
    "hangingPiece",
    "interference",
    "intermezzo",
    "pin",
    "quietMove",
    "sacrifice",
    "skewer",
    "trappedPiece",
    "xRayAttack",
)
MATE_PATTERN_THEMES = (
    "anastasiaMate",
    "arabianMate",
    "backRankMate",
    "balestraMate",
    "blindSwineMate",
    "bodenMate",
    "cornerMate",
    "dovetailMate",
    "epauletteMate",
    "hookMate",
    "killBoxMate",
    "morphysMate",
    "operaMate",
    "pillsburysMate",
    "smotheredMate",
    "swallowstailMate",
    "triangleMate",
    "vukovicMate",
)
TARGET_THEMES = tuple(sorted((*MOTIF_THEMES, *MATE_PATTERN_THEMES)))
EXPECTED_TABLES = {"puzzle", "puzzle_theme", "game", "game_move"}
EXPECTED_COLUMNS = {
    "puzzle": {
        "puzzle_id", "fen", "moves_uci", "rating", "rating_deviation",
        "popularity", "plays", "game_url", "opening_tags", "daily_date",
    },
    "puzzle_theme": {"puzzle_id", "theme"},
    "game": {"game_id", "headers_json", "pgn"},
    "game_move": {
        "game_id", "ply", "side", "player_name", "player_rating",
        "player_rating_band", "uci", "san", "fen_before", "fen_after",
    },
}


@dataclass(frozen=True)
class MoveRecord:
    ply: int
    side: str
    player_name: str | None
    player_rating: int
    player_rating_band: str
    uci: str
    san: str
    fen_before: str
    fen_after: str
    is_capture: bool
    previous_capture_square: int | None


@dataclass(frozen=True)
class GameRecord:
    game_id: int
    headers: dict[str, str]
    moves: tuple[MoveRecord, ...]


@dataclass(frozen=True)
class ScreenResult:
    accepted: bool
    reason: str
    best_move_uci: str | None
    best_score_cp: int | None
    best_mate_in: int | None
    second_move_uci: str | None
    second_score_cp: int | None
    score_gap_cp: int | None


@dataclass(frozen=True)
class Candidate:
    game_id: int
    start_index: int
    solver_index: int
    line_plies: int
    fen: str
    moves_uci: tuple[str, ...]
    piece_positions: frozenset[str]
    side: str
    player_name: str
    player_rating: int
    player_rating_band: str
    phase: str
    eval_band: str
    castling_rights: str
    opening: str
    eco_family: str
    first_screen: ScreenResult
    screened_turns: tuple[tuple[int, ScreenResult], ...]


@dataclass(frozen=True)
class SourceData:
    puzzles: tuple[tuple[str, str, str], ...]
    puzzle_position_keys: frozenset[str]
    puzzle_line_lengths: tuple[int, ...]
    theme_counts: dict[str, int]
    games: tuple[GameRecord, ...]
    game_rows_total: int
    games_without_moves: tuple[int, ...]
    database_sha256: str


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _piece_placement(fen: str) -> str:
    try:
        return chess.Board(fen).board_fen()
    except ValueError as exc:
        raise ValueError(f"Invalid FEN in processed source data: {fen!r}") from exc


def _target_theme_counts(conn: sqlite3.Connection) -> dict[str, int]:
    placeholders = ",".join("?" for _ in TARGET_THEMES)
    counts = {
        theme: count
        for theme, count in conn.execute(
            f"""
            SELECT theme, COUNT(DISTINCT puzzle_id)
            FROM puzzle_theme
            WHERE theme IN ({placeholders})
            GROUP BY theme
            """,
            TARGET_THEMES,
        )
    }
    return {theme: counts.get(theme, 0) for theme in TARGET_THEMES}


def _load_puzzle_data(
    conn: sqlite3.Connection,
) -> tuple[tuple[tuple[str, str, str], ...], frozenset[str], tuple[int, ...]]:
    puzzle_rows: list[tuple[str, str, str]] = []
    position_keys: set[str] = set()
    line_lengths: list[int] = []
    for puzzle_id, fen, moves_uci in conn.execute(
        "SELECT puzzle_id, fen, moves_uci FROM puzzle ORDER BY puzzle_id"
    ):
        board = chess.Board(fen)
        position_keys.add(board.board_fen())
        moves = moves_uci.split()
        if not moves:
            raise ValueError(f"Puzzle {puzzle_id!r} has an empty move line")
        for uci in moves:
            move = chess.Move.from_uci(uci)
            if move not in board.legal_moves:
                raise ValueError(f"Puzzle {puzzle_id!r} has illegal move {uci!r}")
            board.push(move)
            position_keys.add(board.board_fen())
        puzzle_rows.append((puzzle_id, fen, moves_uci))
        line_lengths.append(len(moves))
    if not puzzle_rows:
        raise ValueError("The processed database contains no puzzles")
    if any(length < 2 or length % 2 for length in line_lengths):
        raise ValueError("Puzzle lines must contain an opponent setup move and at least one solver move")
    return tuple(puzzle_rows), frozenset(position_keys), tuple(line_lengths)


def _load_games(conn: sqlite3.Connection) -> tuple[tuple[GameRecord, ...], tuple[int, ...]]:
    headers_by_game: dict[int, dict[str, str]] = {}
    for game_id, headers_json in conn.execute(
        "SELECT game_id, headers_json FROM game ORDER BY game_id"
    ):
        headers = json.loads(headers_json)
        if not isinstance(headers, dict):
            raise ValueError(f"Game {game_id} has invalid headers_json")
        headers_by_game[game_id] = headers

    moves_by_game: dict[int, list[MoveRecord]] = {game_id: [] for game_id in headers_by_game}
    boards: dict[int, chess.Board] = {}
    for game_id, headers in headers_by_game.items():
        variant = headers.get("Variant", "Standard")
        if variant.lower() not in {"standard", "chess"}:
            raise ValueError(f"Game {game_id} uses unsupported chess variant {variant!r}")
        boards[game_id] = chess.Board(headers["FEN"]) if headers.get("FEN") else chess.Board()
    capture_squares: dict[int, int | None] = {game_id: None for game_id in headers_by_game}
    rows = conn.execute(
        """
        SELECT game_id, ply, side, player_name, player_rating,
               player_rating_band, uci, san, fen_before, fen_after
        FROM game_move
        ORDER BY game_id, ply
        """
    )
    for row in rows:
        game_id, ply, side, player_name, rating, rating_band, uci, san, fen_before, fen_after = row
        if game_id not in boards:
            raise ValueError(f"Move references unknown game_id {game_id}")
        board = boards[game_id]
        if ply != len(moves_by_game[game_id]) + 1:
            raise ValueError(f"Game {game_id} has a missing or unordered ply at {ply}")
        if board.fen() != fen_before:
            raise ValueError(f"Game {game_id}, ply {ply} has an inconsistent fen_before")
        expected_side = "white" if board.turn == chess.WHITE else "black"
        if side != expected_side:
            raise ValueError(f"Game {game_id}, ply {ply} has side {side!r}, expected {expected_side!r}")
        move = chess.Move.from_uci(uci)
        if move not in board.legal_moves:
            raise ValueError(f"Game {game_id}, ply {ply} has illegal move {uci!r}")
        is_capture = board.is_capture(move)
        previous_capture_square = capture_squares[game_id]
        board.push(move)
        if board.fen() != fen_after:
            raise ValueError(f"Game {game_id}, ply {ply} has an inconsistent fen_after")
        if is_capture:
            capture_squares[game_id] = move.to_square
        else:
            capture_squares[game_id] = None
        moves_by_game[game_id].append(
            MoveRecord(
                ply=ply,
                side=side,
                player_name=player_name,
                player_rating=rating,
                player_rating_band=rating_band,
                uci=uci,
                san=san,
                fen_before=fen_before,
                fen_after=fen_after,
                is_capture=is_capture,
                previous_capture_square=previous_capture_square,
            )
        )
    games = []
    games_without_moves = []
    for game_id, headers in headers_by_game.items():
        moves = tuple(moves_by_game[game_id])
        if not moves:
            games_without_moves.append(game_id)
            continue
        games.append(GameRecord(game_id, headers, moves))
    return tuple(games), tuple(games_without_moves)


def load_source_data(database: Path, manifest_path: Path | None = None) -> tuple[SourceData, dict[str, Any] | None]:
    """Load and validate source-only records without opening the database for writes."""
    if not database.is_file():
        raise FileNotFoundError(f"Processed SQLite database not found: {database}")
    db_uri = f"{database.resolve().as_uri()}?mode=ro"
    with sqlite3.connect(db_uri, uri=True) as conn:
        conn.execute("PRAGMA query_only=ON")
        tables = {
            row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        if tables != EXPECTED_TABLES:
            raise ValueError(f"Unexpected processed database tables: {sorted(tables)}")
        for table, expected_columns in EXPECTED_COLUMNS.items():
            columns = {row[1] for row in conn.execute(f'PRAGMA table_info("{table}")')}
            if columns != expected_columns:
                raise ValueError(f"Unexpected {table} columns: {sorted(columns)}")
        integrity = conn.execute("PRAGMA integrity_check").fetchone()
        if integrity != ("ok",):
            raise ValueError(f"Processed database integrity check failed: {integrity!r}")
        puzzle_rows, puzzle_positions, line_lengths = _load_puzzle_data(conn)
        theme_counts = _target_theme_counts(conn)
        games, games_without_moves = _load_games(conn)

    manifest: dict[str, Any] | None = None
    if manifest_path is not None:
        if not manifest_path.is_file():
            raise FileNotFoundError(f"Source provenance manifest not found: {manifest_path}")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        declared_hash = manifest.get("database_schema", {}).get("sha256")
        actual_hash = _sha256_file(database)
        if declared_hash != actual_hash:
            raise ValueError(
                "Processed SQLite hash does not match provenance_manifest.json "
                f"({actual_hash} != {declared_hash})"
            )
    else:
        actual_hash = _sha256_file(database)

    return (
        SourceData(
            puzzles=puzzle_rows,
            puzzle_position_keys=puzzle_positions,
            puzzle_line_lengths=line_lengths,
            theme_counts=theme_counts,
            games=games,
            game_rows_total=len(games) + len(games_without_moves),
            games_without_moves=games_without_moves,
            database_sha256=actual_hash,
        ),
        manifest,
    )


def screen_position(
    engine: chess.engine.SimpleEngine,
    board: chess.Board,
    actual_move_uci: str,
    previous_capture_square: int | None,
    time_limit: float = ANALYSIS_TIME_SECONDS,
) -> ScreenResult:
    """Classify a position using a brief, side-to-move MultiPV comparison."""
    legal_count = board.legal_moves.count()
    if legal_count == 0:
        return ScreenResult(False, "terminal_position", None, None, None, None, None, None)

    lines = engine.analyse(
        board,
        chess.engine.Limit(time=time_limit),
        multipv=MULTIPV,
    )
    if isinstance(lines, dict):
        lines = [lines]
    if not lines or not lines[0].get("pv") or not lines[0].get("score"):
        return ScreenResult(False, "incomplete_engine_result", None, None, None, None, None, None)

    best = lines[0]
    best_move = best["pv"][0]
    best_score = best["score"].pov(board.turn)
    best_mate = best_score.mate()
    best_cp = best_score.score(mate_score=100_000)
    best_uci = best_move.uci()
    if best_mate is not None and best_mate > 0:
        return ScreenResult(False, "forcing_mate_available", best_uci, best_cp, best_mate, None, None, None)
    if best_mate is not None and best_mate < 0:
        return ScreenResult(True, "already_losing", best_uci, best_cp, best_mate, None, None, None)

    if legal_count == 1:
        return ScreenResult(True, "only_legal_move", best_uci, best_cp, best_mate, None, None, None)

    if len(lines) < 2 or not lines[1].get("pv") or not lines[1].get("score"):
        return ScreenResult(False, "incomplete_multipv", best_uci, best_cp, best_mate, None, None, None)

    second = lines[1]
    second_move = second["pv"][0]
    second_score = second["score"].pov(board.turn)
    second_mate = second_score.mate()
    second_cp = second_score.score(mate_score=100_000)
    if second_mate is not None and second_mate > 0:
        return ScreenResult(
            True, "forced_defense", best_uci, best_cp, best_mate,
            second_move.uci(), second_cp, None,
        )
    if best_cp is None or second_cp is None:
        return ScreenResult(
            False, "incomplete_score", best_uci, best_cp, best_mate,
            second_move.uci(), second_cp, None,
        )

    gap = max(0, best_cp - second_cp)
    actual_move = chess.Move.from_uci(actual_move_uci)
    routine_recapture = (
        actual_move == best_move
        and previous_capture_square is not None
        and best_move.to_square == previous_capture_square
        and board.is_capture(best_move)
    )
    routine_queen_promotion = (
        actual_move == best_move and best_move.promotion == chess.QUEEN
    )
    if routine_recapture and gap <= NATURAL_MOVE_GAP_CP:
        reason = "routine_recapture"
        accepted = True
    elif routine_queen_promotion and gap <= NATURAL_MOVE_GAP_CP:
        reason = "routine_queen_promotion"
        accepted = True
    elif gap <= AMBIGUOUS_GAP_CP:
        reason = "no_clear_best_move"
        accepted = True
    elif gap < CLEAR_ADVANTAGE_GAP_CP:
        reason = "ambiguous_move_gap"
        accepted = False
    else:
        reason = "clearly_superior_move"
        accepted = False
    return ScreenResult(
        accepted, reason, best_uci, best_cp, best_mate,
        second_move.uci(), second_cp, gap,
    )


def _phase(board: chess.Board) -> str:
    material_phase = (
        4 * len(board.pieces(chess.QUEEN, chess.WHITE) | board.pieces(chess.QUEEN, chess.BLACK))
        + 2 * len(board.pieces(chess.ROOK, chess.WHITE) | board.pieces(chess.ROOK, chess.BLACK))
        + len(board.pieces(chess.BISHOP, chess.WHITE) | board.pieces(chess.BISHOP, chess.BLACK))
        + len(board.pieces(chess.KNIGHT, chess.WHITE) | board.pieces(chess.KNIGHT, chess.BLACK))
    )
    if board.fullmove_number <= 20 and material_phase >= 16:
        return "opening"
    if material_phase <= 8:
        return "endgame"
    return "middlegame"


def _evaluation_band(result: ScreenResult) -> str:
    if result.best_mate_in is not None and result.best_mate_in < 0:
        return "losing"
    score = result.best_score_cp
    if score is None:
        return "unknown"
    if score >= 200:
        return "winning"
    if score <= -200:
        return "losing"
    return "roughly_equal"


def _candidate_streams(
    game: GameRecord,
    side: str,
    desired_line_plies: int,
    screens: dict[int, ScreenResult],
    forbidden_positions: frozenset[str],
) -> list[Candidate]:
    candidates: list[Candidate] = []
    max_line_plies = max(2, desired_line_plies)
    eco = game.headers.get("ECO", "")
    if eco == "?":
        eco = ""
    opening = game.headers.get("Opening", "")
    if opening == "?":
        opening = ""
    if not opening:
        opening = eco or "unknown"
    eco_family = eco[:1] if eco else "unknown"
    for solver_index, move in enumerate(game.moves):
        if move.side != side or solver_index == 0:
            continue
        first_screen = screens[move.ply]
        if not first_screen.accepted:
            continue
        start_index = solver_index - 1
        safe_solver_indexes = [solver_index]
        next_index = solver_index + 2
        while next_index < len(game.moves) and len(safe_solver_indexes) * 2 < max_line_plies:
            next_move = game.moves[next_index]
            result = screens.get(next_move.ply)
            if next_move.side != side or result is None or not result.accepted:
                break
            safe_solver_indexes.append(next_index)
            next_index += 2
        available_line_plies = len(safe_solver_indexes) * 2
        line_plies = min(desired_line_plies, available_line_plies)
        if line_plies < 2:
            continue
        line_moves = game.moves[start_index:start_index + line_plies]
        if len(line_moves) != line_plies or line_moves[-1].side != side:
            continue
        position_keys = {
            _piece_placement(line_move.fen_before) for line_move in line_moves
        }
        position_keys.add(_piece_placement(line_moves[-1].fen_after))
        if position_keys & forbidden_positions:
            continue
        selected_turns = tuple(
            (game.moves[index].ply, screens[game.moves[index].ply])
            for index in safe_solver_indexes
            if game.moves[index].ply <= line_moves[-1].ply
        )
        board = chess.Board(move.fen_before)
        candidates.append(
            Candidate(
                game_id=game.game_id,
                start_index=start_index,
                solver_index=solver_index,
                line_plies=line_plies,
                fen=game.moves[start_index].fen_before,
                moves_uci=tuple(line_move.uci for line_move in line_moves),
                piece_positions=frozenset(position_keys),
                side=side,
                player_name=move.player_name or f"unknown-{game.game_id}-{side}",
                player_rating=move.player_rating,
                player_rating_band=move.player_rating_band,
                phase=_phase(board),
                eval_band=_evaluation_band(first_screen),
                castling_rights=board.castling_xfen() or "-",
                opening=opening,
                eco_family=eco_family,
                first_screen=first_screen,
                screened_turns=selected_turns,
            )
        )
    return candidates


def _candidate_selection_key(
    candidate: Candidate,
    counts: dict[str, Counter[str]],
    selected_players: set[str],
    rng: random.Random,
) -> tuple[int, int, int, int, int, int, int, int, float]:
    return (
        int(candidate.player_name in selected_players),
        counts["phase"][candidate.phase],
        counts["eval_band"][candidate.eval_band],
        counts["rating_band"][candidate.player_rating_band],
        counts["side"][candidate.side],
        counts["castling_rights"][candidate.castling_rights],
        counts["eco_family"][candidate.eco_family],
        counts["opening"][candidate.opening],
        rng.random(),
    )


def _select_candidates(
    candidates_by_game: dict[int, list[Candidate]],
    target_count: int,
    forbidden_positions: frozenset[str],
    seed: int,
) -> list[Candidate]:
    rng = random.Random(seed)
    game_ids = list(candidates_by_game)
    rng.shuffle(game_ids)
    game_ids.sort(key=lambda game_id: len(candidates_by_game[game_id]))
    used_positions = set(forbidden_positions)
    selected_players: set[str] = set()
    counts: dict[str, Counter[str]] = {
        key: Counter() for key in (
            "phase", "eval_band", "rating_band", "side", "castling_rights", "eco_family", "opening"
        )
    }
    selected: list[Candidate] = []
    for game_id in game_ids:
        if len(selected) >= target_count:
            break
        available = [
            candidate for candidate in candidates_by_game[game_id]
            if candidate.piece_positions.isdisjoint(used_positions)
        ]
        if not available:
            continue
        chosen = min(
            available,
            key=lambda candidate: _candidate_selection_key(candidate, counts, selected_players, rng),
        )
        selected.append(chosen)
        selected_players.add(chosen.player_name)
        used_positions.update(chosen.piece_positions)
        counts["phase"][chosen.phase] += 1
        counts["eval_band"][chosen.eval_band] += 1
        counts["rating_band"][chosen.player_rating_band] += 1
        counts["side"][chosen.side] += 1
        counts["castling_rights"][chosen.castling_rights] += 1
        counts["eco_family"][chosen.eco_family] += 1
        counts["opening"][chosen.opening] += 1
    return selected


def _sample_rows(candidates: list[Candidate], games: dict[int, GameRecord]) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    rows: list[dict[str, str]] = []
    provenance: list[dict[str, Any]] = []
    for candidate in sorted(candidates, key=lambda item: (item.game_id, item.start_index)):
        game = games[candidate.game_id]
        sample_id = f"NT{candidate.game_id:04d}P{game.moves[candidate.start_index].ply:03d}"
        row = {field: "" for field in PUZZLE_COLUMNS}
        row.update(
            {
                "PuzzleId": sample_id,
                "FEN": candidate.fen,
                "Moves": " ".join(candidate.moves_uci),
                "Themes": NO_TACTIC_THEME,
                "GameUrl": game.headers.get("Site", ""),
            }
        )
        rows.append(row)
        provenance.append(
            {
                "PuzzleId": sample_id,
                "source_game_id": candidate.game_id,
                "source_game_url": game.headers.get("Site", ""),
                "source_game_group": str(candidate.game_id),
                "start_ply": game.moves[candidate.start_index].ply,
                "first_player_ply": game.moves[candidate.solver_index].ply,
                "line_plies_including_setup": candidate.line_plies,
                "player_side": candidate.side,
                "player_name": candidate.player_name,
                "player_elo": candidate.player_rating,
                "player_rating_band": candidate.player_rating_band,
                "opening": candidate.opening,
                "eco": game.headers.get("ECO", ""),
                "phase": candidate.phase,
                "castling_rights_at_player_turn": candidate.castling_rights,
                "evaluation_band_from_player_perspective": candidate.eval_band,
                "screened_turns": [
                    {
                        "ply": ply,
                        **asdict(result),
                    }
                    for ply, result in candidate.screened_turns
                ],
            }
        )
    return rows, provenance


def _atomic_write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(path.name + ".tmp")
    with temp_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=PUZZLE_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    temp_path.replace(path)


def _atomic_write_json(path: Path, content: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(path.name + ".tmp")
    temp_path.write_text(json.dumps(content, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp_path.replace(path)


def _distribution(values: list[str]) -> dict[str, int]:
    return dict(sorted(Counter(values).items()))


def _source_game_provenance(manifest: dict[str, Any] | None) -> dict[str, Any] | None:
    if manifest is None:
        return None
    source = next(
        (row for row in manifest.get("sources", []) if row.get("path", "").endswith(".pgn.zst")),
        None,
    )
    return {
        "game_sample_scope": manifest.get("game_scan", {}).get("sample_scope"),
        "game_scan_capped": manifest.get("game_scan", {}).get("scan_capped"),
        "game_source": source,
    }


def build_no_tactic_positions(
    database: Path = DATABASE_DEFAULT,
    manifest_path: Path | None = MANIFEST_DEFAULT,
    output_path: Path = OUTPUT_DEFAULT,
    provenance_path: Path = PROVENANCE_DEFAULT,
    stockfish_path: Path = STOCKFISH_DEFAULT,
    seed: int = 1800,
    time_limit: float = ANALYSIS_TIME_SECONDS,
    max_games: int | None = None,
    engine: chess.engine.SimpleEngine | None = None,
) -> dict[str, Any]:
    """Analyze selected-side game positions and write a separate puzzle-shaped pool."""
    if not stockfish_path.is_file() and engine is None:
        raise FileNotFoundError(f"Stockfish executable not found: {stockfish_path}")
    if not 0 < time_limit < 1:
        raise ValueError("time_limit must be greater than zero and less than one second")
    if max_games is not None and max_games < 1:
        raise ValueError("max_games must be positive when provided")
    if output_path.resolve() == provenance_path.resolve():
        raise ValueError("CSV output and provenance output must be different files")
    protected_paths = {
        database.resolve(),
        ROOT / "data" / "frozen" / "puzzles.csv",
        ROOT / "data" / "frozen" / "games.pgn",
        ROOT / "data" / "processed" / "project.sqlite",
        ROOT / "data" / "processed" / "puzzle_theme_matrix.csv",
        ROOT / "data" / "processed" / "provenance_manifest.json",
        Path(r"D:\chess_data\raw\lichess_db_puzzle.csv.zst"),
        Path(r"D:\chess_data\raw\lichess_db_standard_rated_2026-11.pgn.zst"),
    }
    if manifest_path is not None:
        protected_paths.add(manifest_path.resolve())
    protected_paths = {path.resolve() for path in protected_paths}
    for destination in (output_path.resolve(), provenance_path.resolve()):
        if destination in protected_paths:
            raise ValueError(f"Refusing to overwrite an immutable or source file: {destination}")

    source, source_manifest = load_source_data(database, manifest_path)
    source_hash = source.database_sha256
    rng = random.Random(seed)
    all_games = list(source.games)
    rng.shuffle(all_games)
    if max_games is not None:
        all_games = all_games[:max_games]
    all_games.sort(key=lambda game: game.game_id)
    target_theme = min(TARGET_THEMES, key=lambda theme: (-source.theme_counts[theme], theme))
    max_theme_count = source.theme_counts[target_theme]
    target_count = min(max_theme_count, len(all_games))
    if target_count < 1:
        raise ValueError("No sampled puzzles have any of the configured motif or mate-pattern themes")

    side_plan = ["white"] * ((len(all_games) + 1) // 2) + ["black"] * (len(all_games) // 2)
    rng.shuffle(side_plan)
    desired_lengths = [rng.choice(source.puzzle_line_lengths) for _ in all_games]
    if desired_lengths and 2 in source.puzzle_line_lengths:
        desired_lengths[0] = 2
    multi_move_lengths = [length for length in source.puzzle_line_lengths if length > 2]
    if len(desired_lengths) > 1 and multi_move_lengths:
        desired_lengths[1] = rng.choice(multi_move_lengths)
    candidates_by_game: dict[int, list[Candidate]] = {}
    screen_reason_counts: Counter[str] = Counter()
    positions_screened = 0
    engine_calls = 0
    started = time.monotonic()
    owns_engine = engine is None
    if engine is None:
        engine = chess.engine.SimpleEngine.popen_uci(str(stockfish_path.resolve()))
        engine.configure({"Threads": THREADS, "Hash": HASH_MIB})
    engine_identity = dict(engine.id)
    try:
        for game_index, (game, side, desired_length) in enumerate(
            zip(all_games, side_plan, desired_lengths),
            start=1,
        ):
            screens: dict[int, ScreenResult] = {}
            for move in game.moves:
                if move.side != side:
                    continue
                board = chess.Board(move.fen_before)
                result = screen_position(
                    engine,
                    board,
                    move.uci,
                    move.previous_capture_square,
                    time_limit,
                )
                screens[move.ply] = result
                screen_reason_counts[result.reason] += 1
                positions_screened += 1
                engine_calls += 1
                if engine_calls % 250 == 0:
                    elapsed = time.monotonic() - started
                    print(
                        f"Analyzed {engine_calls:,} positions across {game_index:,}/{len(all_games):,} games "
                        f"({elapsed:,.0f}s elapsed)",
                        file=sys.stderr,
                        flush=True,
                    )
            candidates = _candidate_streams(
                game,
                side,
                desired_length,
                screens,
                source.puzzle_position_keys,
            )
            if candidates:
                candidates_by_game[game.game_id] = candidates
    finally:
        if owns_engine:
            engine.quit()

    selected = _select_candidates(
        candidates_by_game,
        target_count,
        source.puzzle_position_keys,
        seed,
    )
    games_by_id = {game.game_id: game for game in all_games}
    rows, sample_provenance = _sample_rows(selected, games_by_id)
    if not rows:
        raise RuntimeError("Stockfish screening produced no unique no-tactic streams")
    if _sha256_file(database) != source_hash:
        raise RuntimeError("Processed source database changed during generation")

    phase_values = [candidate.phase for candidate in selected]
    eval_values = [candidate.eval_band for candidate in selected]
    rating_values = [candidate.player_rating_band for candidate in selected]
    side_values = [candidate.side for candidate in selected]
    opening_values = [candidate.opening for candidate in selected]
    castling_values = [candidate.castling_rights for candidate in selected]
    selected_lengths = [str(candidate.line_plies) for candidate in selected]
    started_utc = datetime.now(timezone.utc).isoformat()
    result: dict[str, Any] = {
        "phase": 2,
        "status": "complete" if len(selected) == target_count else "below_target",
        "generated_at_utc": started_utc,
        "seed": seed,
        "source_database": {
            "path": str(database),
            "sha256": source_hash,
            "schema_tables": sorted(EXPECTED_TABLES),
            "puzzle_rows": len(source.puzzles),
            "game_rows_available": source.game_rows_total,
            "game_rows_without_moves": len(source.games_without_moves),
            "game_rows_analyzed": len(all_games),
            "game_source_provenance": _source_game_provenance(source_manifest),
        },
        "target_policy": {
            "included_themes": list(TARGET_THEMES),
            "excluded_categories": ["context", "outcome", "length", "origin", "special move", "positional motif", "mixed motif/context"],
            "theme_counts": source.theme_counts,
            "most_frequent_theme": target_theme,
            "most_frequent_theme_puzzle_count": max_theme_count,
            "target_stream_count": target_count,
            "cap_reason": "At most one stream is selected per saved game.",
            "no_tactic_theme_token": NO_TACTIC_THEME,
            "no_tactic_display_name": NO_TACTIC_DISPLAY_NAME,
        },
        "screening": {
            "engine": engine_identity,
            "time_limit_seconds_per_position": time_limit,
            "multipv": MULTIPV,
            "threads": THREADS,
            "hash_mib": HASH_MIB,
            "ambiguous_gap_cp": AMBIGUOUS_GAP_CP,
            "clear_advantage_gap_cp": CLEAR_ADVANTAGE_GAP_CP,
            "natural_move_gap_cp": NATURAL_MOVE_GAP_CP,
            "explanation": (
                "A position is accepted when the brief side-to-move MultiPV search finds no clear "
                "separation between the top moves, or the game move is a matching routine recapture/"
                "queen promotion within the natural-move bound. Forced single legal moves and already-lost "
                "positions are accepted; a positive forced mate is rejected. Gaps in the ambiguity band "
                "are skipped. This is an engine-screening heuristic, not verified ground truth."
            ),
            "positions_screened": positions_screened,
            "engine_calls": engine_calls,
            "screen_results_by_reason": dict(sorted(screen_reason_counts.items())),
        },
        "selection": {
            "selected_streams": len(selected),
            "shortfall": target_count - len(selected),
            "one_stream_per_game": True,
            "deduplication": (
                "Piece-placement FEN field only, ignoring side to move, castling rights, en-passant "
                "state, and move counters. Every position along a stream is checked against source "
                "puzzle lines and all previously selected streams."
            ),
            "game_phase_heuristic": (
                "Opening: move <=20 and material phase >=16; endgame: material phase <=8; otherwise middlegame."
            ),
            "selected_line_plies_including_setup": _distribution(selected_lengths),
            "game_phase": _distribution(phase_values),
            "evaluation_band_from_player_perspective": _distribution(eval_values),
            "player_rating_bands": _distribution(rating_values),
            "side_to_move": _distribution(side_values),
            "castling_rights": _distribution(castling_values),
            "distinct_selected_players": len({candidate.player_name for candidate in selected}),
            "distinct_openings": len(set(opening_values)),
            "opening_families": _distribution(
                [candidate.eco_family for candidate in selected]
            ),
        },
        "output": {
            "puzzle_compatible_csv": str(output_path),
            "provenance_json": str(provenance_path),
            "puzzle_columns": PUZZLE_COLUMNS,
            "puzzle_specific_metadata": (
                "Rating, RatingDeviation, Popularity, NbPlays, OpeningTags, and DailyDate are empty "
                "rather than fabricated. Game-time Elo remains in the separate provenance JSON."
            ),
            "samples": sample_provenance,
        },
        "elapsed_seconds": round(time.monotonic() - started, 3),
    }
    _atomic_write_csv(output_path, rows)
    result["output"]["csv_sha256"] = _sha256_file(output_path)
    _atomic_write_json(provenance_path, result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build a separate Stockfish-screened No tactic pool from saved games."
    )
    parser.add_argument("--database", type=Path, default=DATABASE_DEFAULT)
    parser.add_argument("--manifest", type=Path, default=MANIFEST_DEFAULT)
    parser.add_argument("--output", type=Path, default=OUTPUT_DEFAULT)
    parser.add_argument("--provenance", type=Path, default=PROVENANCE_DEFAULT)
    parser.add_argument("--stockfish", type=Path, default=STOCKFISH_DEFAULT)
    parser.add_argument("--seed", type=int, default=1800)
    parser.add_argument("--time-limit", type=float, default=ANALYSIS_TIME_SECONDS,
                        help="Stockfish time limit per analyzed position; must be below one second")
    parser.add_argument("--max-games", type=int,
                        help="Optional deterministic game cap for smoke tests")
    args = parser.parse_args()
    result = build_no_tactic_positions(
        database=args.database,
        manifest_path=args.manifest,
        output_path=args.output,
        provenance_path=args.provenance,
        stockfish_path=args.stockfish,
        seed=args.seed,
        time_limit=args.time_limit,
        max_games=args.max_games,
    )
    print(json.dumps({key: value for key, value in result.items() if key != "output"}, indent=2))


if __name__ == "__main__":
    main()
