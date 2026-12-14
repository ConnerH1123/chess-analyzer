import csv
import hashlib
import io
import json
import sqlite3
from dataclasses import replace

import chess
import chess.engine
import chess.pgn
import pytest

from src.build_no_tactic_positions import (
    Candidate,
    CLEAR_ADVANTAGE_GAP_CP,
    MOTIF_THEMES,
    MATE_PATTERN_THEMES,
    NO_TACTIC_DISPLAY_NAME,
    NO_TACTIC_THEME,
    ScreenResult,
    TARGET_THEMES,
    _piece_placement,
    _select_candidates,
    build_no_tactic_positions,
    load_source_data,
    screen_position,
)
from src.prepare_data import PUZZLE_COLUMNS


class FakeEngine:
    id = {"name": "Fake Stockfish", "author": "tests"}

    def __init__(self, best_cp=20, second_cp=0, best_move_uci=None):
        self.best_cp = best_cp
        self.second_cp = second_cp
        self.best_move_uci = best_move_uci

    def analyse(self, board, limit, multipv):
        legal_moves = list(board.legal_moves)
        best_move = (
            chess.Move.from_uci(self.best_move_uci)
            if self.best_move_uci
            else legal_moves[0]
        )
        second_move = next(move for move in legal_moves if move != best_move)
        return [
            {
                "pv": [best_move],
                "score": chess.engine.PovScore(chess.engine.Cp(self.best_cp), board.turn),
            },
            {
                "pv": [second_move],
                "score": chess.engine.PovScore(chess.engine.Cp(self.second_cp), board.turn),
            },
        ]


def _create_database(path):
    pgn = """[Event "Test"]
[Site "https://lichess.org/testgame"]
[White "WhitePlayer"]
[Black "BlackPlayer"]
[WhiteElo "1500"]
[BlackElo "1600"]
[ECO "C00"]
[Opening "French Defense"]

1. d4 d5 2. c4 e6 3. Nc3 Nf6 *
"""
    game = chess.pgn.read_game(io.StringIO(pgn))
    with sqlite3.connect(path) as conn:
        conn.executescript(
            """
            CREATE TABLE puzzle (
                puzzle_id TEXT PRIMARY KEY, fen TEXT NOT NULL, moves_uci TEXT NOT NULL,
                rating INTEGER NOT NULL, rating_deviation INTEGER, popularity INTEGER,
                plays INTEGER, game_url TEXT, opening_tags TEXT, daily_date TEXT
            );
            CREATE TABLE puzzle_theme (
                puzzle_id TEXT NOT NULL, theme TEXT NOT NULL,
                PRIMARY KEY (puzzle_id, theme)
            );
            CREATE TABLE game (
                game_id INTEGER PRIMARY KEY, headers_json TEXT NOT NULL, pgn TEXT NOT NULL
            );
            CREATE TABLE game_move (
                game_id INTEGER NOT NULL, ply INTEGER NOT NULL, side TEXT NOT NULL,
                player_name TEXT, player_rating INTEGER NOT NULL,
                player_rating_band TEXT NOT NULL, uci TEXT NOT NULL, san TEXT NOT NULL,
                fen_before TEXT NOT NULL, fen_after TEXT NOT NULL,
                PRIMARY KEY (game_id, ply)
            );
            """
        )
        conn.execute(
            "INSERT INTO puzzle VALUES (?,?,?,?,?,?,?,?,?,?)",
            ("puzzle-1", chess.STARTING_FEN, "e2e4 e7e5", 1500, 50, 90, 20, "", "", ""),
        )
        conn.execute("INSERT INTO puzzle_theme VALUES (?,?)", ("puzzle-1", "fork"))
        conn.execute(
            "INSERT INTO game VALUES (?,?,?)",
            (1, json.dumps(dict(game.headers)), str(game)),
        )
        board = game.board()
        for ply, move in enumerate(game.mainline_moves(), start=1):
            side = "white" if board.turn == chess.WHITE else "black"
            player_key = "White" if board.turn == chess.WHITE else "Black"
            rating_key = "WhiteElo" if board.turn == chess.WHITE else "BlackElo"
            rating = int(game.headers[rating_key])
            band = f"{rating // 100 * 100}-{rating // 100 * 100 + 99}"
            before, san = board.fen(), board.san(move)
            board.push(move)
            conn.execute(
                "INSERT INTO game_move VALUES (?,?,?,?,?,?,?,?,?,?)",
                (1, ply, side, game.headers[player_key], rating, band, move.uci(), san, before, board.fen()),
            )
    return pgn


def test_target_themes_are_motifs_and_mate_patterns_only():
    assert len(MOTIF_THEMES) == 19
    assert len(MATE_PATTERN_THEMES) == 18
    assert len(TARGET_THEMES) == 37
    assert "fork" in TARGET_THEMES
    assert "short" not in TARGET_THEMES
    assert "mateIn2" not in TARGET_THEMES
    assert NO_TACTIC_THEME == "noTactic"
    assert NO_TACTIC_DISPLAY_NAME == "No tactic"


@pytest.mark.parametrize(
    ("best_cp", "second_cp", "accepted", "reason"),
    [
        (40, 0, True, "no_clear_best_move"),
        (150, 0, False, "ambiguous_move_gap"),
        (CLEAR_ADVANTAGE_GAP_CP, 0, False, "clearly_superior_move"),
    ],
)
def test_screen_position_uses_side_to_move_gap_and_skips_ambiguous(
    best_cp, second_cp, accepted, reason
):
    board = chess.Board()
    result = screen_position(
        FakeEngine(best_cp, second_cp),
        board,
        "e2e4",
        None,
        time_limit=0.05,
    )
    assert result.accepted is accepted
    assert result.reason == reason


def test_screen_position_allows_a_matching_routine_recapture():
    board = chess.Board("r3k3/8/8/8/8/8/8/R3K3 w - - 0 1")
    result = screen_position(
        FakeEngine(220, 0, "a1a8"),
        board,
        "a1a8",
        chess.A8,
        time_limit=0.05,
    )
    assert result.accepted is True
    assert result.reason == "routine_recapture"


def test_piece_placement_uniqueness_ignores_fen_state_fields():
    first = "8/8/8/8/8/8/4k3/4K3 w - - 0 1"
    second = "8/8/8/8/8/8/4k3/4K3 b KQ - 17 42"
    assert _piece_placement(first) == _piece_placement(second)


def test_candidate_selection_rejects_piece_placement_reuse_between_games():
    screen = ScreenResult(True, "no_clear_best_move", "e2e4", 10, None, "d2d4", 0, 10)
    first = Candidate(
        game_id=1,
        start_index=1,
        solver_index=2,
        line_plies=2,
        fen=chess.STARTING_FEN,
        moves_uci=("e7e5", "g1f3"),
        piece_positions=frozenset({"same-piece-layout"}),
        side="white",
        player_name="player-one",
        player_rating=1500,
        player_rating_band="1500-1599",
        phase="opening",
        eval_band="roughly_equal",
        castling_rights="KQkq",
        opening="C00",
        eco_family="C",
        first_screen=screen,
        screened_turns=((3, screen),),
    )
    second = replace(first, game_id=2, player_name="player-two")

    selected = _select_candidates(
        {1: [first], 2: [second]},
        target_count=2,
        forbidden_positions=frozenset(),
        seed=7,
    )

    assert len(selected) == 1


def test_source_loader_reads_and_validates_four_table_database(tmp_path):
    database = tmp_path / "source.sqlite"
    _create_database(database)
    before = hashlib.sha256(database.read_bytes()).hexdigest()

    source, manifest = load_source_data(database, manifest_path=None)

    assert manifest is None
    assert source.database_sha256 == before
    assert source.theme_counts["fork"] == 1
    assert len(source.games) == 1
    assert max(source.puzzle_line_lengths) == 2
    assert hashlib.sha256(database.read_bytes()).hexdigest() == before


def test_builder_writes_puzzle_shaped_rows_and_separate_game_provenance(tmp_path):
    database = tmp_path / "source.sqlite"
    _create_database(database)
    before = hashlib.sha256(database.read_bytes()).hexdigest()
    output = tmp_path / "derived" / "no_tactic_positions.csv"
    provenance = tmp_path / "derived" / "no_tactic_provenance.json"

    result = build_no_tactic_positions(
        database=database,
        manifest_path=None,
        output_path=output,
        provenance_path=provenance,
        stockfish_path=tmp_path / "not-used-with-fake-engine.exe",
        seed=42,
        engine=FakeEngine(),
    )

    with output.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        rows = list(reader)
        assert reader.fieldnames == PUZZLE_COLUMNS
    metadata = json.loads(provenance.read_text(encoding="utf-8"))
    assert len(rows) == 1
    assert rows[0]["Themes"] == NO_TACTIC_THEME
    assert rows[0]["Rating"] == ""
    assert rows[0]["NbPlays"] == ""
    assert metadata["output"]["samples"][0]["source_game_group"] == "1"
    assert metadata["selection"]["one_stream_per_game"] is True
    assert result["selection"]["selected_streams"] == 1
    assert hashlib.sha256(database.read_bytes()).hexdigest() == before

    board = chess.Board(rows[0]["FEN"])
    line = rows[0]["Moves"].split()
    for uci in line:
        move = chess.Move.from_uci(uci)
        assert move in board.legal_moves
        board.push(move)


def test_builder_refuses_to_overwrite_source_database(tmp_path):
    database = tmp_path / "source.sqlite"
    _create_database(database)
    before = hashlib.sha256(database.read_bytes()).hexdigest()

    with pytest.raises(ValueError, match="immutable or source file"):
        build_no_tactic_positions(
            database=database,
            manifest_path=None,
            output_path=database,
            provenance_path=tmp_path / "provenance.json",
            engine=FakeEngine(),
        )

    assert hashlib.sha256(database.read_bytes()).hexdigest() == before
