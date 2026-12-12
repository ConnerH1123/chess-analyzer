"""Build linked puzzle position and solution-move records.

The target themes and weak-label semantics follow
``docs/modeling_target_policy.md``. Puzzle FEN semantics follow the Lichess
Open Database notes: the first UCI move is the setup move before the solver's
first decision. Board parsing and legal move handling use python-chess:
https://python-chess.readthedocs.io/en/latest/core.html
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import chess

POSITION_SCHEMA_VERSION = "phase2-v1"

# Themes classified as a motif, motif/context, positional motif, or mate
# pattern in docs/data_dictionary.md. Keep this synchronized with the target
# vocabulary in docs/modeling_target_policy.md.
TACTIC_THEMES = frozenset({
    "advancedPawn", "anastasiaMate", "arabianMate", "attackingF2F7",
    "attraction", "backRankMate", "balestraMate", "blindSwineMate",
    "bodenMate", "capturingDefender", "clearance", "collinearMove",
    "cornerMate", "defensiveMove", "deflection", "discoveredAttack",
    "discoveredCheck", "doubleCheck", "dovetailMate", "epauletteMate",
    "exposedKing", "fork", "hangingPiece", "hookMate", "interference",
    "intermezzo", "killBoxMate", "morphysMate", "operaMate",
    "pillsburysMate", "pin", "quietMove", "sacrifice", "skewer",
    "smotheredMate", "swallowstailMate", "trappedPiece", "triangleMate",
    "vukovicMate", "xRayAttack", "zugzwang",
})


class SequenceBuildError(ValueError):
    """A puzzle FEN or UCI line cannot be expanded into legal states."""

    def __init__(self, message: str, move_index: int | None = None) -> None:
        super().__init__(message)
        self.move_index = move_index


def _source_game_key(game_url: str | None) -> str | None:
    """Normalize a Lichess puzzle URL to its source-game identity."""
    if not game_url:
        return None
    parts = urlsplit(game_url.strip())
    if not parts.netloc or not parts.path:
        return None
    return urlunsplit(("https", parts.netloc.lower(), parts.path.rstrip("/"), "", ""))


def _position_key(board: chess.Board) -> str:
    """Hash tactical board state, excluding move counters and repetition history.

    Piece placement, side to move, castling rights, and en-passant square are
    retained. The original generated FEN is stored separately without loss.
    """
    fen_fields = board.fen().split()
    state = "|".join(fen_fields[:4])
    return hashlib.sha256(state.encode("ascii")).hexdigest()


def _create_tables(conn: sqlite3.Connection) -> None:
    """Replace Phase 2 position tables while preserving source tables."""
    conn.executescript("""
        PRAGMA foreign_keys=ON;
        DROP TABLE IF EXISTS puzzle_split;
        DROP TABLE IF EXISTS puzzle_position_tactic;
        DROP TABLE IF EXISTS puzzle_position;
        DROP TABLE IF EXISTS puzzle_sequence_error;
        DROP TABLE IF EXISTS puzzle_sequence;

        CREATE TABLE puzzle_sequence (
            puzzle_id TEXT PRIMARY KEY REFERENCES puzzle(puzzle_id),
            source_game_key TEXT,
            puzzle_rating_band TEXT NOT NULL,
            tactic_labels_json TEXT NOT NULL,
            tactic_label_count INTEGER NOT NULL CHECK (tactic_label_count >= 0),
            solver_position_count INTEGER NOT NULL CHECK (solver_position_count >= 0),
            empty_tactic_set INTEGER NOT NULL CHECK (empty_tactic_set IN (0, 1)),
            no_solver_positions INTEGER NOT NULL CHECK (no_solver_positions IN (0, 1)),
            target_count_exceeds_solver_positions INTEGER NOT NULL
                CHECK (target_count_exceeds_solver_positions IN (0, 1)),
            exact_set_eligible INTEGER NOT NULL CHECK (exact_set_eligible IN (0, 1)),
            sequence_status TEXT NOT NULL
                CHECK (sequence_status IN ('ready', 'empty_tactic_set',
                      'target_set_exceeds_solver_positions', 'no_solver_positions',
                      'invalid_sequence'))
        );

        CREATE TABLE puzzle_position (
            puzzle_id TEXT NOT NULL REFERENCES puzzle(puzzle_id),
            move_index INTEGER NOT NULL CHECK (move_index >= 0),
            move_role TEXT NOT NULL CHECK (move_role IN
                ('setup', 'solver', 'opponent_reply')),
            is_solver_decision INTEGER NOT NULL CHECK (is_solver_decision IN (0, 1)),
            side_to_move TEXT NOT NULL CHECK (side_to_move IN ('white', 'black')),
            fen_before TEXT NOT NULL,
            uci TEXT NOT NULL,
            san TEXT NOT NULL,
            fen_after TEXT NOT NULL,
            position_key TEXT NOT NULL,
            source_game_key TEXT,
            puzzle_rating_band TEXT NOT NULL,
            is_accepted_solution_move INTEGER NOT NULL
                CHECK (is_accepted_solution_move IN (0, 1)),
            PRIMARY KEY (puzzle_id, move_index)
        );

        CREATE TABLE puzzle_position_tactic (
            puzzle_id TEXT NOT NULL,
            move_index INTEGER NOT NULL,
            theme TEXT NOT NULL,
            label_scope TEXT NOT NULL DEFAULT 'puzzle_weak'
                CHECK (label_scope IN ('puzzle_weak', 'position_reviewed')),
            PRIMARY KEY (puzzle_id, move_index, theme),
            FOREIGN KEY (puzzle_id, move_index)
                REFERENCES puzzle_position(puzzle_id, move_index),
            FOREIGN KEY (puzzle_id, theme)
                REFERENCES puzzle_theme(puzzle_id, theme)
        );

        CREATE TABLE puzzle_sequence_error (
            puzzle_id TEXT PRIMARY KEY REFERENCES puzzle(puzzle_id),
            error_code TEXT NOT NULL,
            error_message TEXT NOT NULL,
            move_index INTEGER
        );

        CREATE INDEX puzzle_position_key_idx ON puzzle_position(position_key);
        CREATE INDEX puzzle_position_game_key_idx ON puzzle_position(source_game_key);
        CREATE INDEX puzzle_position_solver_idx ON puzzle_position(is_solver_decision);
    """)


def _expand_puzzle(row: sqlite3.Row) -> tuple[list[tuple], int, str | None]:
    """Expand one puzzle to pre-move states and validate every UCI move."""
    puzzle_id = row["puzzle_id"]
    game_key = _source_game_key(row["game_url"])
    rating_band = f"{row['rating'] // 100 * 100}-{row['rating'] // 100 * 100 + 99}"
    try:
        board = chess.Board(row["fen"])
    except (ValueError, TypeError) as exc:
        raise SequenceBuildError(f"Invalid source FEN: {exc}") from exc
    if not board.is_valid():
        raise SequenceBuildError("Source FEN failed python-chess board validity checks")

    moves = row["moves_uci"].split()
    if not moves:
        raise SequenceBuildError("Puzzle has an empty UCI move sequence")

    expanded: list[tuple] = []
    solver_positions = 0
    for move_index, token in enumerate(moves):
        try:
            move = chess.Move.from_uci(token)
        except (ValueError, TypeError) as exc:
            raise SequenceBuildError(f"Malformed UCI move {token!r}: {exc}", move_index) from exc
        if move not in board.legal_moves:
            raise SequenceBuildError(f"Illegal UCI move {token!r} in current position", move_index)

        if move_index == 0:
            role = "setup"
        elif move_index % 2 == 1:
            role = "solver"
            solver_positions += 1
        else:
            role = "opponent_reply"

        side = "white" if board.turn == chess.WHITE else "black"
        fen_before = board.fen()
        position_key = _position_key(board)
        san = board.san(move)
        board.push(move)
        fen_after = board.fen()
        expanded.append((
            puzzle_id, move_index, role, int(role == "solver"), side,
            fen_before, token, san, fen_after, position_key, game_key,
            rating_band, int(role == "solver"),
        ))
    return expanded, solver_positions, game_key


def build_position_sequences(database_path: Path) -> dict[str, int]:
    """Build Phase 2 SQLite tables from the normalized puzzle source tables.

    Source puzzle and theme tables are preserved. Invalid sequences receive an
    error row; partial position rows for that puzzle are never committed.
    """
    if not database_path.is_file():
        raise FileNotFoundError(f"Project database not found: {database_path}")

    conn = sqlite3.connect(database_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        existing = {row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"puzzle", "puzzle_theme"}.issubset(existing):
            raise ValueError("Database must contain puzzle and puzzle_theme tables; run data preparation first")

        _create_tables(conn)
        counters = {
            "puzzle_positions": 0,
            "puzzle_solver_positions": 0,
            "puzzle_setup_positions": 0,
            "puzzle_opponent_reply_positions": 0,
            "puzzle_position_tactic_links": 0,
            "puzzle_sequence_errors": 0,
            "puzzles_empty_tactic_set": 0,
            "puzzles_target_set_exceeds_solver_positions": 0,
            "puzzles_exact_set_eligible": 0,
            "puzzles_without_solver_positions": 0,
            "puzzle_tactic_target_themes": len(TACTIC_THEMES),
        }

        puzzles = conn.execute(
            "SELECT puzzle_id, fen, moves_uci, rating, game_url FROM puzzle ORDER BY puzzle_id"
        ).fetchall()
        theme_rows = conn.execute(
            "SELECT puzzle_id, theme FROM puzzle_theme ORDER BY puzzle_id, theme"
        ).fetchall()
        themes_by_puzzle: dict[str, list[str]] = {}
        for item in theme_rows:
            if item["theme"] in TACTIC_THEMES:
                themes_by_puzzle.setdefault(item["puzzle_id"], []).append(item["theme"])

        for row in puzzles:
            puzzle_id = row["puzzle_id"]
            labels = sorted(set(themes_by_puzzle.get(puzzle_id, [])))
            empty_target_set = not labels
            if empty_target_set:
                counters["puzzles_empty_tactic_set"] += 1
            try:
                position_rows, solver_count, game_key = _expand_puzzle(row)
            except SequenceBuildError as exc:
                error_code = "invalid_fen" if "FEN" in str(exc) else (
                    "empty_move_sequence" if "empty UCI" in str(exc) else "invalid_move_sequence"
                )
                conn.execute(
                    "INSERT INTO puzzle_sequence VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (puzzle_id, _source_game_key(row["game_url"]),
                     f"{row['rating'] // 100 * 100}-{row['rating'] // 100 * 100 + 99}",
                     json.dumps(labels), len(labels), 0, int(not labels), 0, 0, 0,
                     "invalid_sequence"),
                )
                conn.execute(
                    "INSERT INTO puzzle_sequence_error VALUES (?,?,?,?)",
                    (puzzle_id, error_code, str(exc), exc.move_index),
                )
                counters["puzzle_sequence_errors"] += 1
                continue

            no_solver_positions = solver_count == 0
            exceeds_positions = len(labels) > solver_count
            exact_set_eligible = bool(labels) and not no_solver_positions and not exceeds_positions
            if no_solver_positions:
                status = "no_solver_positions"
                counters["puzzles_without_solver_positions"] += 1
            elif empty_target_set:
                status = "empty_tactic_set"
            elif exceeds_positions:
                status = "target_set_exceeds_solver_positions"
            else:
                status = "ready"
            if exceeds_positions:
                counters["puzzles_target_set_exceeds_solver_positions"] += 1
            if exact_set_eligible:
                counters["puzzles_exact_set_eligible"] += 1

            rating_band = f"{row['rating'] // 100 * 100}-{row['rating'] // 100 * 100 + 99}"
            conn.execute(
                "INSERT INTO puzzle_sequence VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (puzzle_id, game_key, rating_band, json.dumps(labels), len(labels),
                 solver_count, int(empty_target_set), int(no_solver_positions),
                 int(exceeds_positions), int(exact_set_eligible), status),
            )
            conn.executemany(
                "INSERT INTO puzzle_position VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                position_rows,
            )
            tactic_links = [
                (puzzle_id, values[1], label, "puzzle_weak")
                for values in position_rows if values[2] == "solver"
                for label in labels
            ]
            conn.executemany(
                "INSERT INTO puzzle_position_tactic VALUES (?,?,?,?)",
                tactic_links,
            )
            counters["puzzle_position_tactic_links"] += len(tactic_links)
            counters["puzzle_positions"] += len(position_rows)
            counters["puzzle_solver_positions"] += solver_count
            counters["puzzle_setup_positions"] += sum(values[2] == "setup" for values in position_rows)
            counters["puzzle_opponent_reply_positions"] += sum(values[2] == "opponent_reply" for values in position_rows)

        conn.commit()
        return counters
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()
