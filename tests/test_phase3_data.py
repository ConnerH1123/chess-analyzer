import csv
import hashlib
import json
import random
import sqlite3
from dataclasses import replace

import chess
import pytest

from src.build_no_tactic_positions import NO_TACTIC_THEME, TARGET_THEMES
from src.prepare_data import PUZZLE_COLUMNS
from src.prepare_phase3_data import (
    BOARD_CHANNELS,
    BOARD_SHAPE,
    LABELS,
    NO_TACTIC_INDEX,
    POSITION_BYTES,
    Phase3Example,
    _game_url_group,
    _make_split_manifest,
    _replay_puzzle,
    assign_leakage_groups,
    build_phase3_dataset,
    collate_bags,
    encode_board,
    length_normalized_logsumexp,
)


def _make_line(seed):
    rng = random.Random(seed)
    board = chess.Board()
    for _ in range(10 + seed % 13):
        legal_moves = list(board.legal_moves)
        if not legal_moves:
            board = chess.Board()
            continue
        board.push(rng.choice(legal_moves))
    fen = board.fen()
    setup = rng.choice(list(board.legal_moves))
    board.push(setup)
    solver = rng.choice(list(board.legal_moves))
    return fen, f"{setup.uci()} {solver.uci()}", board.turn


def _create_source_database(path, puzzle_count=24, include_malformed=True):
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE puzzle (
            puzzle_id TEXT PRIMARY KEY, fen TEXT NOT NULL, moves_uci TEXT NOT NULL,
            rating INTEGER NOT NULL, rating_deviation INTEGER, popularity INTEGER,
            plays INTEGER, game_url TEXT, opening_tags TEXT, daily_date TEXT
        );
        CREATE TABLE puzzle_theme (
            puzzle_id TEXT NOT NULL REFERENCES puzzle(puzzle_id),
            theme TEXT NOT NULL,
            PRIMARY KEY (puzzle_id, theme)
        );
        CREATE TABLE game (
            game_id INTEGER PRIMARY KEY, headers_json TEXT NOT NULL, pgn TEXT NOT NULL
        );
        CREATE TABLE game_move (
            game_id INTEGER NOT NULL REFERENCES game(game_id), ply INTEGER NOT NULL,
            side TEXT NOT NULL, player_name TEXT, player_rating INTEGER NOT NULL,
            player_rating_band TEXT NOT NULL, uci TEXT NOT NULL, san TEXT NOT NULL,
            fen_before TEXT NOT NULL, fen_after TEXT NOT NULL,
            PRIMARY KEY (game_id, ply)
        );
        """
    )
    for index in range(puzzle_count):
        fen, moves, _ = _make_line(100 + index)
        puzzle_id = f"puzzle-{index:03d}"
        connection.execute(
            "INSERT INTO puzzle VALUES (?,?,?,?,?,?,?,?,?,?)",
            (puzzle_id, fen, moves, 1500, 50, 90, 20, "", "", ""),
        )
        theme = "fork" if index % 2 == 0 else "pin"
        connection.execute(
            "INSERT INTO puzzle_theme VALUES (?,?)",
            (puzzle_id, theme),
        )
    fen, moves, _ = _make_line(999)
    connection.execute(
        "INSERT INTO puzzle VALUES (?,?,?,?,?,?,?,?,?,?)",
        ("unlabeled-puzzle", fen, moves, 1500, 50, 90, 20, "", "", ""),
    )
    connection.execute(
        "INSERT INTO puzzle_theme VALUES (?,?)",
        ("unlabeled-puzzle", "opening"),
    )
    if include_malformed:
        connection.execute(
            "INSERT INTO puzzle VALUES (?,?,?,?,?,?,?,?,?,?)",
            ("malformed-puzzle", "not a FEN", "e2e4 e7e5", 1500, 50, 90, 20, "", "", ""),
        )
        connection.execute(
            "INSERT INTO puzzle_theme VALUES (?,?)",
            ("malformed-puzzle", "fork"),
        )
    connection.commit()
    connection.close()


def _create_no_tactic_pool(database, csv_path, provenance_path, example_count=20):
    rows = []
    samples = []
    connection = sqlite3.connect(database)
    for index in range(example_count):
        fen, moves, side_to_move_after_setup = _make_line(2000 + index)
        puzzle_id = f"NT{index:04d}P001"
        row = {column: "" for column in PUZZLE_COLUMNS}
        row.update(
            {
                "PuzzleId": puzzle_id,
                "FEN": fen,
                "Moves": moves,
                "Themes": NO_TACTIC_THEME,
            }
        )
        rows.append(row)
        game_id = 1000 + index
        connection.execute(
            "INSERT INTO game VALUES (?,?,?)",
            (game_id, json.dumps({}), ""),
        )
        board = chess.Board(fen)
        for ply, uci in enumerate(moves.split(), start=10):
            move = chess.Move.from_uci(uci)
            side = "white" if board.turn == chess.WHITE else "black"
            san = board.san(move)
            fen_before = board.fen()
            board.push(move)
            connection.execute(
                "INSERT INTO game_move VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    game_id,
                    ply,
                    side,
                    None,
                    1500,
                    "1500-1599",
                    uci,
                    san,
                    fen_before,
                    board.fen(),
                ),
            )
        samples.append(
            {
                "PuzzleId": puzzle_id,
                "source_game_id": game_id,
                "source_game_group": str(game_id),
                "start_ply": 10,
                "first_player_ply": 11,
                "player_side": (
                    "white" if side_to_move_after_setup == chess.WHITE else "black"
                ),
            }
        )
    connection.commit()
    connection.close()
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=PUZZLE_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    database_hash = hashlib.sha256(database.read_bytes()).hexdigest()
    csv_hash = hashlib.sha256(csv_path.read_bytes()).hexdigest()
    provenance_path.write_text(
        json.dumps(
            {
                "source_database": {"sha256": database_hash},
                "output": {
                    "csv_sha256": csv_hash,
                    "samples": samples,
                },
            }
        ),
        encoding="utf-8",
    )


def _example(example_id, source_group, positions, targets, keys):
    return Phase3Example(
        example_id=example_id,
        source_type="puzzle",
        source_id=example_id,
        source_groups=(source_group,),
        leakage_group="",
        positions=tuple(positions),
        fens=tuple("fen" for _ in positions),
        position_keys=tuple(keys),
        targets=tuple(targets),
        target_tags=("fork",),
    )


def test_target_vocabulary_contains_37_tactics_and_explicit_no_tactic():
    assert len(TARGET_THEMES) == 37
    assert len(LABELS) == 38
    assert LABELS[NO_TACTIC_INDEX] == NO_TACTIC_THEME


def test_board_encoding_has_17_planes_and_canonicalizes_black_to_move():
    board = chess.Board()
    encoded = encode_board(board)
    assert len(BOARD_CHANNELS) == 17
    assert BOARD_SHAPE == (17, 8, 8)
    assert len(encoded) == POSITION_BYTES
    assert encode_board(board.mirror()) == encoded

    solver_pawns = encoded[0 * 64 : 1 * 64]
    assert solver_pawns[6 * 8 : 7 * 8] == b"\x01" * 8
    assert sum(encoded[12 * 64 : 16 * 64]) == 4 * 64


def test_encoding_uses_only_en_passant_information_preserved_in_fen():
    positions, fens, _ = _replay_puzzle(
        chess.STARTING_FEN,
        "e2e4 e7e5",
    )
    fen_board = chess.Board(fens[0])

    assert fen_board.ep_square is None
    assert positions[0] == encode_board(fen_board)
    assert sum(positions[0][16 * 64 : 17 * 64]) == 0


def test_dynamic_collation_pads_bags_and_marks_valid_steps():
    first = _example("a", "puzzle:a", [b"\x01" * POSITION_BYTES] * 2, [0] * len(LABELS), ["a", "b"])
    second = _example("b", "puzzle:b", [b"\x02" * POSITION_BYTES] * 3, [0] * len(LABELS), ["c", "d", "e"])

    batch = collate_bags([first, second])

    assert batch.board_shape == (2, 3, *BOARD_SHAPE)
    assert batch.mask_shape == (2, 3)
    assert batch.target_shape == (2, len(LABELS))
    assert batch.step_mask == bytes((1, 1, 0, 1, 1, 1))
    first_padding_start = 2 * POSITION_BYTES
    assert batch.boards[first_padding_start : first_padding_start + POSITION_BYTES] == (
        b"\x00" * POSITION_BYTES
    )


def test_length_normalized_logsumexp_ignores_masked_padding_and_normalizes_length():
    pooled = length_normalized_logsumexp(
        [[2.0], [2.0], [1000.0]],
        [True, True, False],
        beta=4.0,
    )
    assert pooled == pytest.approx((2.0,))
    assert length_normalized_logsumexp([[2.0], [0.5]], [True, True], 4.0)[0] < 2.0
    with pytest.raises(ValueError, match="at least one unmasked"):
        length_normalized_logsumexp([[0.0]], [False])


def test_split_manifest_keeps_groups_disjoint_and_builds_train_only_baselines():
    examples = []
    for index in range(40):
        targets = [0] * len(LABELS)
        targets[LABELS.index("fork" if index % 2 == 0 else "pin")] = 1
        if index % 2:
            targets[NO_TACTIC_INDEX] = 1
        examples.append(
            _example(
                f"example-{index}",
                f"group-{index}",
                [bytes(POSITION_BYTES)],
                targets,
                [f"position-{index}"],
            )
        )

    split = _make_split_manifest(examples, seed=1800)
    holdout = set(split["final_holdout_example_ids"])
    development = set(split["development_example_ids"])

    assert holdout.isdisjoint(development)
    assert len(split["cross_validation"]["folds"]) == 5
    for fold in split["cross_validation"]["folds"]:
        validation = set(fold["validation_example_ids"])
        training = set(fold["training_example_ids"])
        assert validation.isdisjoint(training)
        assert validation | training == development
        assert fold["top_k_constant_positive_baselines"].keys() == {"3", "4", "5"}


def test_shared_source_game_url_merges_puzzle_and_game_examples():
    game_url_group = _game_url_group("https://lichess.org/shared-game#12")
    assert game_url_group is not None
    first = _example(
        "puzzle:1",
        "puzzle:1",
        [bytes(POSITION_BYTES)],
        [0] * len(LABELS),
        ["board-a"],
    )
    second = replace(
        first,
        example_id="noTactic:2",
        source_type="no_tactic",
        source_id="2",
        source_groups=("game:2", game_url_group),
        position_keys=("board-b",),
    )
    first = replace(
        first,
        source_groups=("puzzle:1", game_url_group),
    )

    grouped = assign_leakage_groups([first, second])

    assert grouped[0].leakage_group == grouped[1].leakage_group


def test_phase3_builder_writes_bags_splits_and_malformed_report(tmp_path):
    database = tmp_path / "source.sqlite"
    _create_source_database(database)
    no_tactic_csv = tmp_path / "no_tactic_positions.csv"
    no_tactic_provenance = tmp_path / "no_tactic_provenance.json"
    _create_no_tactic_pool(database, no_tactic_csv, no_tactic_provenance)
    output_dir = tmp_path / "phase3"
    database_hash_before = hashlib.sha256(database.read_bytes()).hexdigest()

    result = build_phase3_dataset(
        database=database,
        manifest_path=None,
        no_tactic_csv=no_tactic_csv,
        no_tactic_provenance=no_tactic_provenance,
        output_dir=output_dir,
        seed=1800,
    )

    assert result["targets"]["label_count"] == 38
    assert result["counts"]["accepted_puzzle_examples"] == 24
    assert result["counts"]["accepted_no_tactic_examples"] == 20
    assert result["counts"]["total_examples"] == 44
    assert result["counts"]["total_solver_positions"] == 44
    assert hashlib.sha256(database.read_bytes()).hexdigest() == database_hash_before
    assert (output_dir / "boards.u8").stat().st_size == 44 * POSITION_BYTES
    examples = [
        json.loads(line)
        for line in (output_dir / "examples.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert len(examples) == 44
    no_tactic = next(example for example in examples if example["source_type"] == "no_tactic")
    assert no_tactic["targets"][NO_TACTIC_INDEX] == 1
    assert sum(no_tactic["targets"]) == 1

    report = json.loads((output_dir / "validation_report.json").read_text(encoding="utf-8"))
    assert report["malformed_record_count"] == 1
    assert report["unlabeled_puzzle_count"] == 1
    manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["outputs"]["boards_sha256"]
    assert manifest["split_policy"]["development_group_cv_folds"] == 5
