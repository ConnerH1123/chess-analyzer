"""Prepare solver-position bags and leakage-aware splits for Phase 3."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import sqlite3
from contextlib import closing
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence
from urllib.parse import urlsplit

import chess

from src.build_no_tactic_positions import (
    EXPECTED_COLUMNS,
    EXPECTED_TABLES,
    NO_TACTIC_THEME,
    TARGET_THEMES,
)
from src.prepare_data import PUZZLE_COLUMNS


ROOT = Path(__file__).resolve().parents[1]
DATABASE_DEFAULT = ROOT / "data" / "processed" / "project.sqlite"
MANIFEST_DEFAULT = ROOT / "data" / "processed" / "provenance_manifest.json"
NO_TACTIC_CSV_DEFAULT = ROOT / "data" / "derived" / "no_tactic_positions.csv"
NO_TACTIC_PROVENANCE_DEFAULT = ROOT / "data" / "derived" / "no_tactic_provenance.json"
OUTPUT_DIR_DEFAULT = ROOT / "data" / "derived" / "phase3"

SCHEMA_VERSION = "phase3-bag-v1"
BOARD_CHANNELS = (
    "solver_pawn",
    "solver_knight",
    "solver_bishop",
    "solver_rook",
    "solver_queen",
    "solver_king",
    "opponent_pawn",
    "opponent_knight",
    "opponent_bishop",
    "opponent_rook",
    "opponent_queen",
    "opponent_king",
    "solver_kingside_castling",
    "solver_queenside_castling",
    "opponent_kingside_castling",
    "opponent_queenside_castling",
    "en_passant_square",
)
BOARD_SHAPE = (len(BOARD_CHANNELS), 8, 8)
POSITION_BYTES = math.prod(BOARD_SHAPE)
LABELS = tuple(sorted((*TARGET_THEMES, NO_TACTIC_THEME)))
NO_TACTIC_INDEX = LABELS.index(NO_TACTIC_THEME)
POOLING_BETA = 4.0
HOLDOUT_FRACTION = 0.20
CV_FOLDS = 5
BASELINE_TOP_K = (3, 4, 5)
EXPECTED_TYPES = {
    "puzzle": {
        "puzzle_id": "TEXT", "fen": "TEXT", "moves_uci": "TEXT", "rating": "INTEGER",
        "rating_deviation": "INTEGER", "popularity": "INTEGER", "plays": "INTEGER",
        "game_url": "TEXT", "opening_tags": "TEXT", "daily_date": "TEXT",
    },
    "puzzle_theme": {"puzzle_id": "TEXT", "theme": "TEXT"},
    "game": {"game_id": "INTEGER", "headers_json": "TEXT", "pgn": "TEXT"},
    "game_move": {
        "game_id": "INTEGER", "ply": "INTEGER", "side": "TEXT", "player_name": "TEXT",
        "player_rating": "INTEGER", "player_rating_band": "TEXT", "uci": "TEXT",
        "san": "TEXT", "fen_before": "TEXT", "fen_after": "TEXT",
    },
}
EXPECTED_PRIMARY_KEYS = {
    "puzzle": {"puzzle_id": 1},
    "puzzle_theme": {"puzzle_id": 1, "theme": 2},
    "game": {"game_id": 1},
    "game_move": {"game_id": 1, "ply": 2},
}
EXPECTED_NOT_NULL = {
    "puzzle": {"fen", "moves_uci", "rating"},
    "puzzle_theme": {"puzzle_id", "theme"},
    "game": {"headers_json", "pgn"},
    "game_move": {
        "game_id", "ply", "side", "player_rating", "player_rating_band",
        "uci", "san", "fen_before", "fen_after",
    },
}
EXPECTED_FOREIGN_KEYS = {
    "puzzle": set(),
    "puzzle_theme": {("puzzle_id", "puzzle", "puzzle_id")},
    "game": set(),
    "game_move": {("game_id", "game", "game_id")},
}


@dataclass(frozen=True)
class Phase3Example:
    example_id: str
    source_type: str
    source_id: str
    source_groups: tuple[str, ...]
    leakage_group: str
    positions: tuple[bytes, ...]
    fens: tuple[str, ...]
    position_keys: tuple[str, ...]
    targets: tuple[int, ...]
    target_tags: tuple[str, ...]


@dataclass(frozen=True)
class CollatedBatch:
    """C-order uint8 buffers ready to be viewed as framework tensors."""

    boards: bytes
    step_mask: bytes
    targets: bytes
    batch_size: int
    max_steps: int

    @property
    def board_shape(self) -> tuple[int, int, int, int, int]:
        return (self.batch_size, self.max_steps, *BOARD_SHAPE)

    @property
    def mask_shape(self) -> tuple[int, int]:
        return (self.batch_size, self.max_steps)

    @property
    def target_shape(self) -> tuple[int, int]:
        return (self.batch_size, len(LABELS))


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def encode_board(board: chess.Board) -> bytes:
    """Encode a board as 17 binary planes with the solver canonicalized as White."""
    canonical = board.mirror() if board.turn == chess.BLACK else board.copy()
    planes = [bytearray(64) for _ in BOARD_CHANNELS]

    for square, piece in canonical.piece_map().items():
        color_offset = 0 if piece.color == chess.WHITE else 6
        channel = color_offset + piece.piece_type - 1
        row = 7 - chess.square_rank(square)
        column = chess.square_file(square)
        planes[channel][row * 8 + column] = 1

    castling_rights = (
        canonical.has_kingside_castling_rights(chess.WHITE),
        canonical.has_queenside_castling_rights(chess.WHITE),
        canonical.has_kingside_castling_rights(chess.BLACK),
        canonical.has_queenside_castling_rights(chess.BLACK),
    )
    for plane_index, available in enumerate(castling_rights, start=12):
        if available:
            planes[plane_index][:] = b"\x01" * 64

    if canonical.ep_square is not None:
        row = 7 - chess.square_rank(canonical.ep_square)
        column = chess.square_file(canonical.ep_square)
        planes[16][row * 8 + column] = 1

    return b"".join(planes)


def _board_placement(board: chess.Board) -> str:
    return board.board_fen()


def _game_url_group(game_url: str | None) -> str | None:
    if game_url is None:
        return None
    if not isinstance(game_url, str):
        raise ValueError("game URL must be a string")
    if not game_url.strip():
        return None
    value = game_url.strip()
    parsed = urlsplit(value)
    if parsed.scheme and parsed.netloc:
        path = parsed.path.rstrip("/")
        if not path:
            return None
        value = f"{parsed.netloc.lower()}{path}"
    else:
        value = value.split("#", 1)[0].split("?", 1)[0].rstrip("/")
    return f"game-url:{value}" if value else None


def _replay_puzzle(
    fen: str | None,
    moves_uci: str | None,
) -> tuple[tuple[bytes, ...], tuple[str, ...], tuple[str, ...]]:
    if not fen or not fen.strip():
        raise ValueError("missing puzzle FEN")
    if not moves_uci or not moves_uci.strip():
        raise ValueError("missing puzzle move line")
    try:
        board = chess.Board(fen)
    except ValueError as exc:
        raise ValueError(f"invalid puzzle FEN: {exc}") from exc
    if not board.is_valid():
        raise ValueError(f"invalid puzzle board status: {board.status()}")

    moves = moves_uci.split()
    if len(moves) < 2 or len(moves) % 2:
        raise ValueError(
            "puzzle line must contain the setup move and at least one solver move "
            "with alternating opponent/solver plies"
        )

    positions: list[bytes] = []
    fens: list[str] = []
    keys: list[str] = []
    for index, uci in enumerate(moves):
        if index % 2 == 1:
            position_fen = board.fen()
            fens.append(position_fen)
            positions.append(encode_board(chess.Board(position_fen)))
            keys.append(_board_placement(board))
        try:
            move = chess.Move.from_uci(uci)
        except ValueError as exc:
            raise ValueError(f"invalid UCI move at ply {index + 1}: {uci!r}") from exc
        if move not in board.legal_moves:
            raise ValueError(f"illegal UCI move at ply {index + 1}: {uci!r}")
        board.push(move)

    return tuple(positions), tuple(fens), tuple(keys)


def collate_bags(examples: Sequence[Phase3Example]) -> CollatedBatch:
    """Pad bags to the batch maximum and return a boolean-compatible step mask."""
    if not examples:
        raise ValueError("cannot collate an empty batch")
    if any(not example.positions for example in examples):
        raise ValueError("every bag must contain at least one solver position")
    if any(len(example.targets) != len(LABELS) for example in examples):
        raise ValueError(f"every target vector must have width {len(LABELS)}")
    if any(value not in (0, 1) for example in examples for value in example.targets):
        raise ValueError("target values must be binary")
    if any(any(len(position) != POSITION_BYTES for position in example.positions) for example in examples):
        raise ValueError(f"each encoded position must contain exactly {POSITION_BYTES} bytes")

    batch_size = len(examples)
    max_steps = max(len(example.positions) for example in examples)
    boards = bytearray(batch_size * max_steps * POSITION_BYTES)
    step_mask = bytearray(batch_size * max_steps)
    targets = bytearray(batch_size * len(LABELS))

    for batch_index, example in enumerate(examples):
        for step_index, position in enumerate(example.positions):
            board_offset = (batch_index * max_steps + step_index) * POSITION_BYTES
            boards[board_offset : board_offset + POSITION_BYTES] = position
            step_mask[batch_index * max_steps + step_index] = 1
        target_offset = batch_index * len(LABELS)
        targets[target_offset : target_offset + len(LABELS)] = bytes(example.targets)

    return CollatedBatch(
        boards=bytes(boards),
        step_mask=bytes(step_mask),
        targets=bytes(targets),
        batch_size=batch_size,
        max_steps=max_steps,
    )


def length_normalized_logsumexp(
    step_logits: Sequence[Sequence[float]],
    step_mask: Sequence[bool],
    beta: float = POOLING_BETA,
) -> tuple[float, ...]:
    """Pool [steps, labels] logits using masked, length-normalized LogSumExp."""
    if beta <= 0 or not math.isfinite(beta):
        raise ValueError("beta must be a finite positive number")
    if len(step_logits) != len(step_mask) or not step_logits:
        raise ValueError("logit rows and step mask must have equal, nonzero length")
    valid_rows = [row for row, is_valid in zip(step_logits, step_mask) if is_valid]
    if not valid_rows:
        raise ValueError("a bag must contain at least one unmasked position")
    label_count = len(valid_rows[0])
    if label_count == 0 or any(len(row) != label_count for row in valid_rows):
        raise ValueError("valid logit rows must have the same nonzero label width")
    if any(not math.isfinite(value) for row in valid_rows for value in row):
        raise ValueError("valid logits must be finite")

    pooled: list[float] = []
    for label_index in range(label_count):
        scaled = [beta * row[label_index] for row in valid_rows]
        if any(not math.isfinite(value) for value in scaled):
            raise ValueError("scaled logits must remain finite")
        maximum = max(scaled)
        log_mean_exp = maximum + math.log(
            sum(math.exp(value - maximum) for value in scaled) / len(valid_rows)
        )
        pooled.append(log_mean_exp / beta)
    return tuple(pooled)


def _validate_source_schema(conn: sqlite3.Connection) -> None:
    tables = {
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    }
    if tables != EXPECTED_TABLES:
        raise ValueError(f"Unexpected processed database tables: {sorted(tables)}")
    for table, expected_columns in EXPECTED_COLUMNS.items():
        info = list(conn.execute(f'PRAGMA table_info("{table}")'))
        columns = {row[1] for row in info}
        if columns != expected_columns:
            raise ValueError(f"Unexpected {table} columns: {sorted(columns)}")
        column_types = {row[1]: row[2].upper() for row in info}
        if column_types != EXPECTED_TYPES[table]:
            raise ValueError(f"Unexpected {table} column types: {column_types}")
        primary_keys = {row[1]: row[5] for row in info if row[5]}
        if primary_keys != EXPECTED_PRIMARY_KEYS[table]:
            raise ValueError(f"Unexpected {table} primary key: {primary_keys}")
        not_null_columns = {row[1] for row in info if row[3]}
        if not_null_columns != EXPECTED_NOT_NULL[table]:
            raise ValueError(f"Unexpected {table} nullability: {sorted(not_null_columns)}")
        foreign_keys = {
            (row[3], row[2], row[4])
            for row in conn.execute(f'PRAGMA foreign_key_list("{table}")')
        }
        if foreign_keys != EXPECTED_FOREIGN_KEYS[table]:
            raise ValueError(f"Unexpected {table} foreign keys: {foreign_keys}")
    integrity = conn.execute("PRAGMA integrity_check").fetchone()
    if integrity != ("ok",):
        raise ValueError(f"Processed source database integrity check failed: {integrity!r}")
    foreign_key_errors = list(conn.execute("PRAGMA foreign_key_check"))
    if foreign_key_errors:
        raise ValueError(f"Processed source database has foreign-key errors: {foreign_key_errors[:5]!r}")


def _load_source(
    database: Path,
    manifest_path: Path | None,
) -> tuple[
    list[tuple[str | None, str | None, str | None, str]],
    dict[str, set[str]],
    dict[tuple[int, int], tuple[str, str, str]],
    str,
    dict[str, Any] | None,
]:
    if not database.is_file():
        raise FileNotFoundError(f"Processed SQLite database not found: {database}")
    source_hash = _sha256_file(database)
    manifest: dict[str, Any] | None = None
    if manifest_path is not None:
        if not manifest_path.is_file():
            raise FileNotFoundError(f"Source provenance manifest not found: {manifest_path}")
        try:
            parsed_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid source provenance manifest: {exc}") from exc
        if not isinstance(parsed_manifest, dict):
            raise ValueError("Source provenance manifest must be a JSON object")
        manifest = parsed_manifest
        database_schema = manifest.get("database_schema")
        if not isinstance(database_schema, dict):
            raise ValueError("Provenance manifest has no database schema object")
        if database_schema.get("version") != "source-normalized-v1":
            raise ValueError("Unsupported source database schema version in provenance manifest")
        if set(database_schema.get("tables", [])) != EXPECTED_TABLES:
            raise ValueError("Provenance manifest does not describe the four source tables")
        if database_schema.get("sha256") != source_hash:
            raise ValueError(
                "Processed SQLite hash does not match provenance_manifest.json "
                f"({source_hash} != {database_schema.get('sha256')})"
            )

    db_uri = f"{database.resolve().as_uri()}?mode=ro"
    with closing(sqlite3.connect(db_uri, uri=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        _validate_source_schema(conn)
        puzzles = [
            (
                None if puzzle_id is None else str(puzzle_id),
                None if fen is None else str(fen),
                None if moves_uci is None else str(moves_uci),
                "" if game_url is None else str(game_url),
            )
            for puzzle_id, fen, moves_uci, game_url in conn.execute(
                "SELECT puzzle_id, fen, moves_uci, game_url FROM puzzle ORDER BY puzzle_id"
            )
        ]
        themes: dict[str, set[str]] = defaultdict(set)
        for puzzle_id, theme in conn.execute(
            "SELECT puzzle_id, theme FROM puzzle_theme ORDER BY puzzle_id, theme"
        ):
            themes[str(puzzle_id)].add(str(theme))
        game_moves = {
            (int(game_id), int(ply)): (str(uci), str(fen_before), str(side))
            for game_id, ply, uci, fen_before, side in conn.execute(
                """
                SELECT game_id, ply, uci, fen_before, side
                FROM game_move
                ORDER BY game_id, ply
                """
            )
        }

    if manifest is not None:
        counts = manifest.get("counts", {})
        if counts.get("puzzles") != len(puzzles):
            raise ValueError("Puzzle row count does not match provenance_manifest.json")
        missing_target_themes = set(TARGET_THEMES) - {
            theme for puzzle_themes in themes.values() for theme in puzzle_themes
        }
        if missing_target_themes:
            raise ValueError(f"Configured target themes absent from source: {sorted(missing_target_themes)}")
    return puzzles, themes, game_moves, source_hash, manifest


def _load_no_tactic_rows(
    csv_path: Path,
    provenance_path: Path,
    source_database_hash: str,
) -> tuple[list[tuple[dict[str, str], dict[str, Any]]], dict[str, Any]]:
    if not csv_path.is_file():
        raise FileNotFoundError(f"Phase 2 no-tactic CSV not found: {csv_path}")
    if not provenance_path.is_file():
        raise FileNotFoundError(f"Phase 2 no-tactic provenance not found: {provenance_path}")
    try:
        parsed_provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid Phase 2 provenance JSON: {exc}") from exc
    if not isinstance(parsed_provenance, dict):
        raise ValueError("Phase 2 provenance must be a JSON object")
    provenance = parsed_provenance
    output_metadata = provenance.get("output")
    source_metadata = provenance.get("source_database")
    if not isinstance(output_metadata, dict) or not isinstance(source_metadata, dict):
        raise ValueError("Phase 2 provenance is missing output or source database metadata")
    csv_hash = _sha256_file(csv_path)
    expected_hash = output_metadata.get("csv_sha256")
    if not expected_hash or expected_hash != csv_hash:
        raise ValueError("Phase 2 CSV hash does not match its provenance sidecar")
    if source_metadata.get("sha256") != source_database_hash:
        raise ValueError("Phase 2 pool was generated from a different source database")

    samples = output_metadata.get("samples")
    if not isinstance(samples, list):
        raise ValueError("Phase 2 provenance has no output sample records")
    sample_by_id: dict[str, dict[str, Any]] = {}
    for sample in samples:
        if not isinstance(sample, dict):
            raise ValueError("Phase 2 provenance contains a non-object sample record")
        sample_id = sample.get("PuzzleId")
        if not isinstance(sample_id, str) or not sample_id or sample_id in sample_by_id:
            raise ValueError("Phase 2 provenance has a missing or duplicate PuzzleId")
        sample_by_id[sample_id] = sample

    with csv_path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != PUZZLE_COLUMNS:
            raise ValueError(f"Unexpected Phase 2 CSV columns: {reader.fieldnames!r}")
        rows = list(reader)
    if len(rows) != len(sample_by_id):
        raise ValueError("Phase 2 CSV row count does not match its provenance sidecar")

    paired: list[tuple[dict[str, str], dict[str, Any]]] = []
    seen: set[str] = set()
    for row in rows:
        sample_id = row.get("PuzzleId", "")
        if not sample_id or sample_id in seen or sample_id not in sample_by_id:
            raise ValueError("Phase 2 CSV has a missing, duplicate, or unprovenanced PuzzleId")
        seen.add(sample_id)
        if row.get("Themes") != NO_TACTIC_THEME:
            raise ValueError(f"Unexpected Phase 2 label for {sample_id}: {row.get('Themes')!r}")
        paired.append((row, sample_by_id[sample_id]))
    return paired, provenance


def _make_no_tactic_example(
    row: dict[str, str],
    sample: dict[str, Any],
    source_game_moves: dict[tuple[int, int], tuple[str, str, str]],
) -> Phase3Example:
    sample_id = row["PuzzleId"]
    if not sample_id:
        raise ValueError("missing no-tactic example ID")
    if not row.get("FEN") or not row.get("Moves"):
        raise ValueError("missing no-tactic FEN or move line")
    try:
        board = chess.Board(row["FEN"])
    except ValueError as exc:
        raise ValueError(f"invalid FEN: {exc}") from exc
    if not board.is_valid():
        raise ValueError(f"invalid board status: {board.status()}")

    moves = row["Moves"].split()
    if len(moves) < 2 or len(moves) % 2:
        raise ValueError("no-tactic line must contain setup and player moves in alternating plies")
    start_ply = sample.get("start_ply")
    first_player_ply = sample.get("first_player_ply")
    player_side = sample.get("player_side")
    source_game_group = sample.get("source_game_group")
    source_game_id = sample.get("source_game_id")
    if (
        type(start_ply) is not int
        or first_player_ply != start_ply + 1
        or type(source_game_id) is not int
    ):
        raise ValueError("invalid setup/player ply provenance")
    if player_side not in {"white", "black"}:
        raise ValueError("invalid player side provenance")
    if not isinstance(source_game_group, str) or source_game_group != str(source_game_id):
        raise ValueError("missing source game leakage group")
    source_groups = [f"game:{source_game_group}"]
    source_game_url = sample.get("source_game_url")
    if source_game_url is not None and not isinstance(source_game_url, str):
        raise ValueError("invalid source game URL provenance")
    game_url_group = _game_url_group(source_game_url)
    if game_url_group is not None:
        source_groups.append(game_url_group)

    first_source_move = source_game_moves.get((source_game_id, start_ply))
    if first_source_move is None or first_source_move[1] != row["FEN"]:
        raise ValueError("FEN does not match the source game's setup-move position")
    first_player_fen = ""
    first_player_key = ""
    first_player_tensor = b""
    for index, uci in enumerate(moves):
        source_move = source_game_moves.get((source_game_id, start_ply + index))
        if source_move is None or source_move[0] != uci:
            raise ValueError(f"move at line ply {index + 1} does not match the source game")
        if index == 1:
            side = "white" if board.turn == chess.WHITE else "black"
            if side != player_side or source_move[2] != player_side:
                raise ValueError("side to move after setup does not match provenance")
            first_player_fen = source_move[1]
            if first_player_fen != board.fen():
                raise ValueError("solver FEN does not match the source game's player-turn FEN")
            first_player_key = _board_placement(board)
            first_player_tensor = encode_board(chess.Board(first_player_fen))
        try:
            move = chess.Move.from_uci(uci)
        except ValueError as exc:
            raise ValueError(f"invalid UCI move at ply {index + 1}: {uci!r}") from exc
        if move not in board.legal_moves:
            raise ValueError(f"illegal UCI move at ply {index + 1}: {uci!r}")
        board.push(move)

    if not first_player_tensor:
        raise ValueError("no solver decision position found after setup")
    targets = tuple(int(label == NO_TACTIC_THEME) for label in LABELS)
    return Phase3Example(
        example_id=f"noTactic:{sample_id}",
        source_type="no_tactic",
        source_id=sample_id,
        source_groups=tuple(source_groups),
        leakage_group="",
        positions=(first_player_tensor,),
        fens=(first_player_fen,),
        position_keys=(first_player_key,),
        targets=targets,
        target_tags=(NO_TACTIC_THEME,),
    )


class _UnionFind:
    def __init__(self, values: Sequence[str]) -> None:
        self.parent = {value: value for value in values}
        self.rank = {value: 0 for value in values}

    def find(self, value: str) -> str:
        parent = self.parent[value]
        if parent != value:
            self.parent[value] = self.find(parent)
        return self.parent[value]

    def union(self, first: str, second: str) -> None:
        root_first = self.find(first)
        root_second = self.find(second)
        if root_first == root_second:
            return
        if self.rank[root_first] < self.rank[root_second]:
            root_first, root_second = root_second, root_first
        self.parent[root_second] = root_first
        if self.rank[root_first] == self.rank[root_second]:
            self.rank[root_first] += 1


def assign_leakage_groups(examples: Sequence[Phase3Example]) -> list[Phase3Example]:
    """Keep source-game examples and repeated piece placements in one component."""
    ids = [example.example_id for example in examples]
    if len(ids) != len(set(ids)):
        raise ValueError("example IDs must be unique before grouping")
    if any(
        not example.source_groups
        or len(example.positions) != len(example.fens)
        or len(example.positions) != len(example.position_keys)
        for example in examples
    ):
        raise ValueError("every example needs source groups and aligned position metadata")
    union_find = _UnionFind(ids)
    source_owner: dict[str, str] = {}
    position_owner: dict[str, str] = {}

    for example in examples:
        for source_group in example.source_groups:
            owner = source_owner.setdefault(source_group, example.example_id)
            union_find.union(owner, example.example_id)
        for position_key in set(example.position_keys):
            position_owner_id = position_owner.setdefault(position_key, example.example_id)
            union_find.union(position_owner_id, example.example_id)

    component_sources: dict[str, set[str]] = defaultdict(set)
    for example in examples:
        component_sources[union_find.find(example.example_id)].update(example.source_groups)
    component_names = {
        root: "group-" + hashlib.sha256(
            "\n".join(sorted(source_groups)).encode("utf-8")
        ).hexdigest()[:16]
        for root, source_groups in component_sources.items()
    }
    return [
        replace(example, leakage_group=component_names[union_find.find(example.example_id)])
        for example in examples
    ]


def _label_counts(examples: Sequence[Phase3Example]) -> dict[str, int]:
    return {
        label: sum(example.targets[index] for example in examples)
        for index, label in enumerate(LABELS)
    }


def _group_summary(
    examples: Sequence[Phase3Example],
) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[Phase3Example]] = defaultdict(list)
    for example in examples:
        grouped[example.leakage_group].append(example)
    summary: dict[str, dict[str, Any]] = {}
    for group_id, members in grouped.items():
        counts = [sum(example.targets[index] for example in members) for index in range(len(LABELS))]
        summary[group_id] = {
            "examples": members,
            "size": len(members),
            "label_counts": counts,
            "labels_present": {index for index, count in enumerate(counts) if count},
        }
    return summary


def _stratified_group_folds(
    groups: dict[str, dict[str, Any]],
    fold_count: int,
    seed: int,
    preserve_labels_in_development: bool = False,
) -> list[list[str]]:
    if fold_count < 2 or len(groups) < fold_count:
        raise ValueError(
            f"Need at least {fold_count} leakage groups for {fold_count}-fold assignment; "
            f"found {len(groups)}"
        )
    rng = random.Random(seed)
    group_ids = list(groups)
    rng.shuffle(group_ids)
    label_group_support = [
        sum(index in group["labels_present"] for group in groups.values())
        for index in range(len(LABELS))
    ]
    group_ids.sort(
        key=lambda group_id: (
            -sum(
                1 / label_group_support[index]
                for index in groups[group_id]["labels_present"]
                if label_group_support[index]
            ),
            -groups[group_id]["size"],
        )
    )

    total_examples = sum(group["size"] for group in groups.values())
    total_labels = [
        sum(group["label_counts"][index] for group in groups.values())
        for index in range(len(LABELS))
    ]
    target_size = total_examples / fold_count
    target_labels = [count / fold_count for count in total_labels]
    folds: list[list[str]] = [[] for _ in range(fold_count)]
    fold_sizes = [0] * fold_count
    fold_labels = [[0] * len(LABELS) for _ in range(fold_count)]
    fold_label_groups = [[0] * len(LABELS) for _ in range(fold_count)]

    for group_id in group_ids:
        group = groups[group_id]
        candidate_folds = list(range(fold_count))
        rng.shuffle(candidate_folds)
        if preserve_labels_in_development:
            candidate_folds = [
                fold_index
                for fold_index in candidate_folds
                if fold_index != 0
                or all(
                    fold_label_groups[fold_index][index] + 1 < label_group_support[index]
                    for index in group["labels_present"]
                )
            ]
        if not candidate_folds:
            raise RuntimeError("Unable to preserve rare labels in the development partition")

        def projected_cost(fold_index: int) -> float:
            total_cost = 0.0
            for candidate_index in range(fold_count):
                projected_size = fold_sizes[candidate_index]
                projected_labels = fold_labels[candidate_index]
                if candidate_index == fold_index:
                    projected_size += group["size"]
                total_cost += (
                    (projected_size - target_size) / max(target_size, 1)
                ) ** 2
                label_cost = 0.0
                active_labels = 0
                for index, total in enumerate(total_labels):
                    if total == 0:
                        continue
                    active_labels += 1
                    after = projected_labels[index]
                    if candidate_index == fold_index:
                        after += group["label_counts"][index]
                    target = target_labels[index]
                    label_cost += ((after - target) / max(target, 1)) ** 2
                if active_labels:
                    total_cost += label_cost / active_labels
            return total_cost

        selected_fold = min(candidate_folds, key=projected_cost)
        folds[selected_fold].append(group_id)
        fold_sizes[selected_fold] += group["size"]
        for index, count in enumerate(group["label_counts"]):
            fold_labels[selected_fold][index] += count
            if count:
                fold_label_groups[selected_fold][index] += 1

    if any(not fold for fold in folds):
        raise RuntimeError("Group stratification produced an empty fold")
    return folds


def _baseline_labels(
    examples: Sequence[Phase3Example],
    training_ids: set[str],
) -> dict[str, list[str]]:
    frequencies = Counter()
    for example in examples:
        if example.example_id not in training_ids:
            continue
        for index, label in enumerate(LABELS):
            if label != NO_TACTIC_THEME and example.targets[index]:
                frequencies[label] += 1
    ordered = sorted(
        (label for label in TARGET_THEMES if frequencies[label]),
        key=lambda label: (-frequencies[label], label),
    )
    return {
        str(k): ordered[:k]
        for k in BASELINE_TOP_K
    }


def _assert_split_integrity(
    examples: Sequence[Phase3Example],
    holdout_ids: set[str],
    development_ids: set[str],
    folds: Sequence[dict[str, Any]],
) -> None:
    all_ids = {example.example_id for example in examples}
    if holdout_ids & development_ids or holdout_ids | development_ids != all_ids:
        raise RuntimeError("Final holdout and development examples are not a disjoint partition")
    by_id = {example.example_id: example for example in examples}
    holdout_groups = {by_id[example_id].leakage_group for example_id in holdout_ids}
    development_groups = {by_id[example_id].leakage_group for example_id in development_ids}
    if holdout_groups & development_groups:
        raise RuntimeError("A leakage group crosses the final holdout boundary")
    holdout_positions = {
        key for example_id in holdout_ids for key in by_id[example_id].position_keys
    }
    development_positions = {
        key for example_id in development_ids for key in by_id[example_id].position_keys
    }
    if holdout_positions & development_positions:
        raise RuntimeError("A piece placement crosses the final holdout boundary")

    validation_group_occurrences: Counter[str] = Counter()
    for fold in folds:
        validation_ids = set(fold["validation_example_ids"])
        training_ids = set(fold["training_example_ids"])
        if validation_ids & training_ids or validation_ids | training_ids != development_ids:
            raise RuntimeError(f"Cross-validation fold {fold['fold']} is not a development partition")
        validation_groups = {
            by_id[example_id].leakage_group for example_id in validation_ids
        }
        training_groups = {
            by_id[example_id].leakage_group for example_id in training_ids
        }
        if validation_groups & training_groups:
            raise RuntimeError(f"A leakage group crosses CV fold {fold['fold']}")
        validation_group_occurrences.update(validation_groups)
        validation_positions = {
            key for example_id in validation_ids for key in by_id[example_id].position_keys
        }
        training_positions = {
            key for example_id in training_ids for key in by_id[example_id].position_keys
        }
        if validation_positions & training_positions:
            raise RuntimeError(f"A piece placement crosses CV fold {fold['fold']}")
    if any(count != 1 for count in validation_group_occurrences.values()):
        raise RuntimeError("A development leakage group appears in multiple CV validation folds")
    if set(validation_group_occurrences) != development_groups:
        raise RuntimeError("CV validation folds do not cover every development leakage group")


def _make_split_manifest(
    examples: Sequence[Phase3Example],
    seed: int,
) -> dict[str, Any]:
    if any(not example.leakage_group for example in examples):
        examples = assign_leakage_groups(examples)
    grouped = _group_summary(examples)
    outer_folds = _stratified_group_folds(
        grouped,
        fold_count=5,
        seed=seed,
        preserve_labels_in_development=True,
    )
    holdout_groups = set(outer_folds[0])
    development_groups = set().union(*(set(fold) for fold in outer_folds[1:]))
    holdout_examples = [example for example in examples if example.leakage_group in holdout_groups]
    development_examples = [example for example in examples if example.leakage_group in development_groups]
    if not holdout_examples or not development_examples:
        raise RuntimeError("Group split produced an empty final holdout or development set")

    development_summary = _group_summary(development_examples)
    cv_folds = _stratified_group_folds(
        development_summary,
        fold_count=CV_FOLDS,
        seed=seed + 1,
    )
    development_ids = {example.example_id for example in development_examples}
    holdout_ids = {example.example_id for example in holdout_examples}
    folds: list[dict[str, Any]] = []
    for fold_index, validation_group_ids in enumerate(cv_folds):
        validation_groups = set(validation_group_ids)
        validation_ids = {
            example.example_id
            for example in development_examples
            if example.leakage_group in validation_groups
        }
        training_ids = development_ids - validation_ids
        validation_examples = [
            example for example in development_examples
            if example.example_id in validation_ids
        ]
        training_examples = [
            example for example in development_examples
            if example.example_id in training_ids
        ]
        if not validation_ids or not training_ids:
            raise RuntimeError(f"Cross-validation fold {fold_index} has an empty partition")
        folds.append(
            {
                "fold": fold_index,
                "validation_group_ids": sorted(validation_groups),
                "training_group_ids": sorted(development_groups - validation_groups),
                "validation_example_ids": sorted(validation_ids),
                "training_example_ids": sorted(training_ids),
                "training_example_count": len(training_ids),
                "validation_example_count": len(validation_ids),
                "training_label_counts": _label_counts(training_examples),
                "validation_label_counts": _label_counts(validation_examples),
                "top_k_constant_positive_baselines": _baseline_labels(examples, training_ids),
            }
        )

    no_tactic_examples = [
        example for example in examples
        if example.targets[NO_TACTIC_INDEX]
    ]
    if not no_tactic_examples:
        raise ValueError("Phase 2 no-tactic examples are required")
    if not any(example.example_id in holdout_ids for example in no_tactic_examples):
        raise RuntimeError("Final holdout does not contain a no-tactic example")
    for fold in folds:
        validation_no_tactic = any(
            example.example_id in set(fold["validation_example_ids"])
            for example in no_tactic_examples
        )
        training_no_tactic = any(
            example.example_id in set(fold["training_example_ids"])
            for example in no_tactic_examples
        )
        if not validation_no_tactic:
            raise RuntimeError(f"Validation fold {fold['fold']} has no no-tactic examples")
        if not training_no_tactic:
            raise RuntimeError(f"Training fold {fold['fold']} has no no-tactic examples")
    _assert_split_integrity(examples, holdout_ids, development_ids, folds)

    return {
        "strategy": "20_percent_group_holdout_plus_5_fold_group_cv",
        "seed": seed,
        "holdout_target_fraction": HOLDOUT_FRACTION,
        "holdout_actual_fraction": len(holdout_ids) / len(examples),
        "final_holdout_group_ids": sorted(holdout_groups),
        "final_holdout_example_ids": sorted(holdout_ids),
        "final_holdout_example_count": len(holdout_ids),
        "final_holdout_label_counts": _label_counts(holdout_examples),
        "development_group_ids": sorted(development_groups),
        "development_example_ids": sorted(development_ids),
        "development_example_count": len(development_ids),
        "final_holdout_top_k_constant_positive_baselines": _baseline_labels(
            examples, development_ids
        ),
        "cross_validation": {
            "fold_count": CV_FOLDS,
            "folds": folds,
        },
    }


def _atomic_write_bytes(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(content)
    temporary.replace(path)


def _atomic_write_json(path: Path, content: dict[str, Any]) -> None:
    _atomic_write_bytes(
        path,
        (json.dumps(content, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
    )


def build_phase3_dataset(
    database: Path = DATABASE_DEFAULT,
    manifest_path: Path | None = MANIFEST_DEFAULT,
    no_tactic_csv: Path = NO_TACTIC_CSV_DEFAULT,
    no_tactic_provenance: Path = NO_TACTIC_PROVENANCE_DEFAULT,
    output_dir: Path = OUTPUT_DIR_DEFAULT,
    seed: int = 1800,
) -> dict[str, Any]:
    """Create encoded bags, group splits, and a provenance manifest."""
    if not math.isfinite(HOLDOUT_FRACTION) or not 0 < HOLDOUT_FRACTION < 1:
        raise ValueError("HOLDOUT_FRACTION must be between zero and one")
    puzzles, themes_by_puzzle, source_game_moves, database_hash, source_manifest = _load_source(
        database,
        manifest_path,
    )
    no_tactic_rows, no_tactic_metadata = _load_no_tactic_rows(
        no_tactic_csv,
        no_tactic_provenance,
        database_hash,
    )

    malformed: list[dict[str, str]] = []
    unlabeled_puzzle_ids: list[str] = []
    examples: list[Phase3Example] = []
    target_theme_set = set(TARGET_THEMES)

    for puzzle_id, fen, moves_uci, game_url in puzzles:
        if not puzzle_id:
            malformed.append(
                {"source_type": "puzzle", "source_id": "<missing>", "reason": "missing puzzle ID"}
            )
            continue
        try:
            positions, fens, keys = _replay_puzzle(fen, moves_uci)
            game_url_group = _game_url_group(game_url)
        except ValueError as exc:
            malformed.append(
                {"source_type": "puzzle", "source_id": puzzle_id, "reason": str(exc)}
            )
            continue
        selected_themes = themes_by_puzzle.get(puzzle_id, set()) & target_theme_set
        if not selected_themes:
            unlabeled_puzzle_ids.append(puzzle_id)
            continue
        targets = tuple(int(label in selected_themes) for label in LABELS)
        source_groups = [f"puzzle:{puzzle_id}"]
        if game_url_group is not None:
            source_groups.append(game_url_group)
        examples.append(
            Phase3Example(
                example_id=f"puzzle:{puzzle_id}",
                source_type="puzzle",
                source_id=puzzle_id,
                source_groups=tuple(source_groups),
                leakage_group="",
                positions=positions,
                fens=fens,
                position_keys=keys,
                targets=targets,
                target_tags=tuple(label for label in TARGET_THEMES if label in selected_themes),
            )
        )

    for row, sample in no_tactic_rows:
        try:
            examples.append(_make_no_tactic_example(row, sample, source_game_moves))
        except ValueError as exc:
            malformed.append(
                {
                    "source_type": "no_tactic",
                    "source_id": row.get("PuzzleId", ""),
                    "reason": str(exc),
                }
            )

    validation_report = {
        "malformed_records": malformed,
        "malformed_record_count": len(malformed),
        "unlabeled_puzzle_ids": unlabeled_puzzle_ids,
        "unlabeled_puzzle_count": len(unlabeled_puzzle_ids),
        "source_puzzle_count": len(puzzles),
        "accepted_puzzle_count": sum(example.source_type == "puzzle" for example in examples),
        "accepted_no_tactic_count": sum(example.source_type == "no_tactic" for example in examples),
        "policy": (
            "Malformed FENs, illegal moves, invalid line structure, and invalid Phase 2 provenance "
            "are reported and excluded. Puzzles with no selected tactic theme are excluded from training."
        ),
    }

    if not examples:
        output_dir.mkdir(parents=True, exist_ok=True)
        validation_path = output_dir / "validation_report.json"
        _atomic_write_json(validation_path, validation_report)
        raise ValueError(
            "No valid labeled puzzle or no-tactic examples remain; "
            f"see {validation_path}"
        )
    if not any(example.targets[NO_TACTIC_INDEX] for example in examples):
        output_dir.mkdir(parents=True, exist_ok=True)
        validation_path = output_dir / "validation_report.json"
        _atomic_write_json(validation_path, validation_report)
        raise ValueError(
            "No valid Phase 2 no-tactic examples remain; "
            f"see {validation_path}"
        )

    examples = assign_leakage_groups(examples)
    split_manifest = _make_split_manifest(examples, seed)
    output_dir.mkdir(parents=True, exist_ok=True)
    boards_path = output_dir / "boards.u8"
    examples_path = output_dir / "examples.jsonl"
    splits_path = output_dir / "splits.json"
    validation_path = output_dir / "validation_report.json"
    manifest_path_out = output_dir / "manifest.json"

    board_buffer = bytearray()
    example_lines: list[str] = []
    position_offset = 0
    for example in examples:
        for position in example.positions:
            board_buffer.extend(position)
        record = {
            "example_id": example.example_id,
            "source_type": example.source_type,
            "source_id": example.source_id,
            "source_groups": list(example.source_groups),
            "leakage_group": example.leakage_group,
            "position_offset": position_offset,
            "step_count": len(example.positions),
            "solver_fens": list(example.fens),
            "target_indices": [
                index for index, value in enumerate(example.targets) if value
            ],
            "target_tags": list(example.target_tags),
            "targets": list(example.targets),
        }
        example_lines.append(json.dumps(record, ensure_ascii=False, separators=(",", ":")))
        position_offset += len(example.positions)

    _atomic_write_bytes(boards_path, bytes(board_buffer))
    _atomic_write_bytes(examples_path, ("\n".join(example_lines) + "\n").encode("utf-8"))
    _atomic_write_json(splits_path, split_manifest)
    _atomic_write_json(validation_path, validation_report)

    if _sha256_file(database) != database_hash:
        raise RuntimeError("Processed source database changed during Phase 3 preparation")

    manifest = {
        "phase": 3,
        "schema_version": SCHEMA_VERSION,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "seed": seed,
        "source": {
            "database_path": str(database),
            "database_sha256": database_hash,
            "database_schema_version": "source-normalized-v1",
            "database_tables": sorted(EXPECTED_TABLES),
            "source_provenance": (
                source_manifest.get("sources", []) if source_manifest is not None else None
            ),
            "pgn_sample_scope": (
                source_manifest.get("game_scan", {}).get("sample_scope")
                if source_manifest is not None else None
            ),
            "pgn_scan_capped": (
                source_manifest.get("game_scan", {}).get("scan_capped")
                if source_manifest is not None else None
            ),
            "no_tactic_csv_path": str(no_tactic_csv),
            "no_tactic_csv_sha256": no_tactic_metadata["output"]["csv_sha256"],
            "no_tactic_provenance_path": str(no_tactic_provenance),
            "no_tactic_source_database_sha256": (
                no_tactic_metadata["source_database"]["sha256"]
            ),
        },
        "targets": {
            "labels": list(LABELS),
            "label_count": len(LABELS),
            "tactic_themes": list(TARGET_THEMES),
            "no_tactic_label": NO_TACTIC_THEME,
            "semantics": (
                "Puzzle themes are weak puzzle-level labels. A puzzle with at least one selected "
                "tactic theme receives those positive tactic targets; noTactic examples have all "
                "tactic targets zero and the explicit noTactic target one."
            ),
        },
        "encoding": {
            "shape_per_position": list(BOARD_SHAPE),
            "dtype": "uint8",
            "channel_order": list(BOARD_CHANNELS),
            "square_layout": "rank 8 is row 0; file a is column 0",
            "orientation": (
                "Black-to-move positions are vertically mirrored and colors swapped, so the solver "
                "is represented as White and moves toward decreasing row indices."
            ),
            "position_bytes": POSITION_BYTES,
            "bag_shape": "[solver_steps, 17, 8, 8]",
            "padding": "zero-filled board planes with a separate 0/1 step mask",
            "pooling": {
                "kind": "length_normalized_logsumexp",
                "beta": POOLING_BETA,
                "formula": "(log(mean(exp(beta * valid_step_logits))) / beta), per label",
                "masking": "padded step logits must be set to negative infinity before pooling",
            },
            "excluded_model_inputs": ["puzzle.rating", "player_rating", "future moves"],
        },
        "split_policy": {
            "outer_holdout_fraction_target": HOLDOUT_FRACTION,
            "development_group_cv_folds": CV_FOLDS,
            "grouping": (
                "All examples sharing a local source game ID or normalized source game URL are one group. "
                "Examples sharing any piece-placement FEN across solver states are also merged."
            ),
            "baseline_policy": (
                "Top-3, top-4, and top-5 most frequent tactic labels are selected using training "
                "examples only within each CV fold; final-holdout baselines use development examples only."
            ),
        },
        "counts": {
            "source_puzzles": len(puzzles),
            "accepted_puzzle_examples": validation_report["accepted_puzzle_count"],
            "accepted_no_tactic_examples": validation_report["accepted_no_tactic_count"],
            "total_examples": len(examples),
            "total_solver_positions": position_offset,
            "leakage_groups": len({example.leakage_group for example in examples}),
            "label_counts": _label_counts(examples),
            "solver_step_count_distribution": dict(
                sorted(Counter(str(len(example.positions)) for example in examples).items())
            ),
        },
        "outputs": {
            "boards": str(boards_path),
            "boards_sha256": _sha256_file(boards_path),
            "examples": str(examples_path),
            "examples_sha256": _sha256_file(examples_path),
            "splits": str(splits_path),
            "splits_sha256": _sha256_file(splits_path),
            "validation_report": str(validation_path),
            "validation_report_sha256": _sha256_file(validation_path),
        },
    }
    _atomic_write_json(manifest_path_out, manifest)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build Phase 3 solver-position bags and group-safe splits."
    )
    parser.add_argument("--database", type=Path, default=DATABASE_DEFAULT)
    parser.add_argument("--manifest", type=Path, default=MANIFEST_DEFAULT)
    parser.add_argument("--no-tactic-csv", type=Path, default=NO_TACTIC_CSV_DEFAULT)
    parser.add_argument(
        "--no-tactic-provenance",
        type=Path,
        default=NO_TACTIC_PROVENANCE_DEFAULT,
    )
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR_DEFAULT)
    parser.add_argument("--seed", type=int, default=1800)
    args = parser.parse_args()
    result = build_phase3_dataset(
        database=args.database,
        manifest_path=args.manifest,
        no_tactic_csv=args.no_tactic_csv,
        no_tactic_provenance=args.no_tactic_provenance,
        output_dir=args.output_dir,
        seed=args.seed,
    )
    print(json.dumps(result["counts"], indent=2))


if __name__ == "__main__":
    main()
