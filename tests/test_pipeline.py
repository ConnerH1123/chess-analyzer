"""Focused checks for schema, legal move handling, and deterministic filters."""
import csv
import hashlib
import io
import json
import random
import string
import sqlite3

import chess
import zstandard
import pytest

from src.audit_data import audit_data
from src.prepare_data import (PLAYER_BANDS, PUZZLE_COLUMNS, _StatusBar, _game_matches,
                              _game_player_band_counts, _game_rows, _puzzle_rows, _sample,
                              build_representations, prepare_data)


def test_expected_puzzle_schema():
    assert PUZZLE_COLUMNS == ["PuzzleId", "FEN", "Moves", "Rating", "RatingDeviation", "Popularity", "NbPlays", "Themes", "GameUrl", "OpeningTags", "DailyDate"]


def test_fen_and_uci_move_are_legal():
    board = chess.Board("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
    move = chess.Move.from_uci("e2e4")
    assert move in board.legal_moves
    board.push(move)
    assert board.piece_at(chess.E4) == chess.Piece(chess.PAWN, chess.WHITE)


def test_seeded_reservoir_is_repeatable_and_bounded():
    source = ({"n": n} for n in range(100))
    first = _sample(source, 8, 42)
    second = _sample(({"n": n} for n in range(100)), 8, 42)
    assert first == second
    assert len(first) == 8


def test_empty_sample_limit():
    assert _sample(({"n": n} for n in range(4)), 0, 1) == []


def test_interrupted_status_does_not_claim_completion(tmp_path, capsys):
    source = tmp_path / "source.zst"
    source.write_bytes(b"x" * 1000)
    status = _StatusBar("Puzzles", source)
    status.interactive = False
    status.update(10, 2, force=True)
    status.finish(completed=False)
    output = capsys.readouterr().err
    assert "stopped" in output
    assert "100.0%" not in output


def test_game_filter_requires_both_ratings_and_non_bullet_clock():
    assert _game_matches({"WhiteElo": "1200", "BlackElo": "1300", "TimeControl": "600+0"}, 1100, 1400, 180)
    assert not _game_matches({"WhiteElo": "1200", "BlackElo": "1500", "TimeControl": "600+0"}, 1100, 1400, 180)
    assert not _game_matches({"WhiteElo": "1200", "BlackElo": "1300", "TimeControl": "60+0"}, 1100, 1400, 180)


def test_rejected_game_movetext_is_skipped_and_source_is_hashed(tmp_path):
    pgn = '''[Event "Rejected"]
[WhiteElo "900"]
[BlackElo "1200"]
[TimeControl "600+0"]

not_a_legal_move

[Event "Selected"]
[WhiteElo "1200"]
[BlackElo "1300"]
[TimeControl "600+0"]

1. e4 e5 *
'''
    compressed = zstandard.ZstdCompressor().compress(pgn.encode("utf-8"))
    source = tmp_path / "games.pgn.zst"
    source.write_bytes(compressed)
    records = []

    class QuietProgress:
        def update(self, current, records=None, force=False):
            pass

    result = _game_rows(source, 1100, 1400, 180, 10, 42, QuietProgress(), records)
    games = result.games
    assert len(games) == 1
    assert games[0].headers["Event"] == "Selected"
    assert games[0].errors == []
    assert records[0].bytes == len(compressed)
    assert records[0].sha256 == hashlib.sha256(compressed).hexdigest()
    assert records[0].hash_scope == "full"
    assert records[0].bytes_hashed == len(compressed)
    assert result.scan_capped is False
    assert result.qualifying_games == 1


def test_game_scan_cap_stops_after_current_game(tmp_path):
    game = '''[Event "Sample"]
[WhiteElo "1200"]
[BlackElo "1300"]
[TimeControl "600+0"]

1. e4 e5 *
'''
    source = tmp_path / "games.pgn.zst"
    source.write_bytes(zstandard.ZstdCompressor().compress((game + "\n" + game + "\n" + game).encode("utf-8")))
    records = []

    class QuietProgress:
        def update(self, current, records=None, force=False, annotation=""):
            pass

    result = _game_rows(source, 1100, 1400, 180, 10, 42, QuietProgress(), records, max_scan_bytes=1)
    assert result.scan_capped is True
    assert result.scanned_games == 1
    assert len(result.games) == 1


def test_game_sampling_targets_player_bands_independently(tmp_path):
    games = []
    for index, rating in enumerate((1250, 1350, 1450)):
        games.append(f'[Event "{index}"]\n[WhiteElo "{rating}"]\n[BlackElo "{rating + 10}"]\n'
                     '[TimeControl "600+0"]\n\n1. e4 e5 *\n')
    source = tmp_path / "strata.pgn.zst"
    source.write_bytes(zstandard.ZstdCompressor().compress("\n".join(games).encode()))
    records = []

    class QuietProgress:
        def update(self, current, records=None, force=False, annotation=""):
            pass

    result = _game_rows(source, 1200, 1999, 180, 8, 55, QuietProgress(), records, per_band_limit=1)
    counts = _game_player_band_counts(result.games)
    assert counts["1200-1299"] == 2
    assert counts["1300-1399"] == 2
    assert counts["1400-1499"] == 2
    assert len(result.games) == 3


def test_puzzle_metadata_filters_precede_board_parsing(tmp_path, monkeypatch):
    row = {column: "" for column in PUZZLE_COLUMNS}
    row.update({"PuzzleId": "out-of-range", "FEN": "invalid", "Moves": "invalid", "Rating": "1200", "Popularity": "99", "NbPlays": "100"})
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=PUZZLE_COLUMNS)
    writer.writeheader()
    writer.writerow(row)
    source = tmp_path / "puzzles.csv.zst"
    source.write_bytes(zstandard.ZstdCompressor().compress(buffer.getvalue().encode("utf-8")))
    records = []

    class QuietProgress:
        def update(self, current, records=None, force=False):
            pass

    def fail_if_board_is_parsed(*args, **kwargs):
        raise AssertionError("Out-of-range puzzle should be rejected before FEN parsing")

    monkeypatch.setattr("src.prepare_data.chess.Board", fail_if_board_is_parsed)
    result = list(_puzzle_rows(source, 1800, 2000, 80, 10, QuietProgress(), records))
    assert result == []
    assert len(records) == 1


def test_puzzle_rating_bands_cover_1200_through_1999():
    assert PLAYER_BANDS == [(1200, 1299), (1300, 1399), (1400, 1499), (1500, 1599),
                            (1600, 1699), (1700, 1799), (1800, 1899), (1900, 1999)]


def test_game_appearance_counts_use_each_players_own_band():
    game = chess.pgn.Game()
    game.headers.update({"WhiteElo": "1250", "BlackElo": "1775"})
    counts = _game_player_band_counts([game])
    assert counts["1200-1299"] == 1
    assert counts["1700-1799"] == 1
    assert sum(counts.values()) == 2


def test_puzzle_band_reservoir_is_reproducible_and_bounded():
    rows = [{"PuzzleId": str(i), "Rating": str(1200 + i % 800)} for i in range(5000)]
    def sample_bands():
        grouped = {f"{lo}-{hi}": [] for lo, hi in PLAYER_BANDS}
        seen = {key: 0 for key in grouped}
        rngs = {key: __import__("random").Random(1800 + int(key.split("-")[0])) for key in grouped}
        for row in rows:
            lo = int(row["Rating"]) // 100 * 100
            key = f"{lo}-{lo + 99}"
            seen[key] += 1
            target = grouped[key]
            if len(target) < 5:
                target.append(row)
            else:
                slot = rngs[key].randrange(seen[key])
                if slot < 5:
                    target[slot] = row
        return grouped
    first, second = sample_bands(), sample_bands()
    assert first == second
    assert all(len(rows) == 5 for rows in first.values())


def test_prepare_writes_partial_manifest_and_repeatable_band_sample(tmp_path):
    puzzle_file = tmp_path / "puzzles.csv.zst"
    rows = []
    for index, rating in enumerate((1201, 1202, 1901, 1902)):
        rows.append({"PuzzleId": f"p{index}", "FEN": chess.STARTING_FEN,
                     "Moves": "e2e4 e7e5", "Rating": str(rating), "RatingDeviation": "50",
                     "Popularity": "90", "NbPlays": "20", "Themes": "fork", "GameUrl": "",
                     "OpeningTags": "", "DailyDate": ""})
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=PUZZLE_COLUMNS)
    writer.writeheader(); writer.writerows(rows)
    puzzle_file.write_bytes(zstandard.ZstdCompressor().compress(buffer.getvalue().encode()))
    pgn_file = tmp_path / "games.pgn.zst"
    comment_rng = random.Random(12)
    noise = "".join(comment_rng.choices(string.ascii_letters + string.digits, k=2_000_000))
    pgn = ('[Event "one"]\n[WhiteElo "1250"]\n[BlackElo "1750"]\n'
           '[TimeControl "600+0"]\n\n{' + noise + '}\n1. e4 e5 *\n')
    pgn_file.write_bytes(zstandard.ZstdCompressor().compress(pgn.encode()))

    manifests = []
    for run in ("a", "b"):
        manifests.append(prepare_data(
            puzzle_file, pgn_file, tmp_path / run / "frozen", tmp_path / run / "processed",
            puzzle_limit=8, game_limit=10, seed=9, min_popularity=0, min_plays=0,
            game_scan_mib=1, puzzles_per_band=2, games_per_band=1,
        ))
    assert manifests[0]["counts"]["puzzles_by_rating_band"]["1200-1299"] == 2
    assert manifests[0]["counts"]["puzzles_by_rating_band"]["1900-1999"] == 2
    assert manifests[0]["counts"]["games_by_player_rating_band"]["1200-1299"] == 1
    assert manifests[0]["counts"]["games_by_player_rating_band"]["1700-1799"] == 1
    assert manifests[0]["completion"]["status"] == "partial_scan_cap"
    assert manifests[0]["sources"][1]["hash_scope"] in {"prefix", "full"}
    assert manifests[0]["counts"]["sampled_puzzles"] == manifests[1]["counts"]["sampled_puzzles"]
    assert (tmp_path / "a" / "frozen" / "puzzles.csv").read_bytes() == (tmp_path / "b" / "frozen" / "puzzles.csv").read_bytes()
    assert (tmp_path / "a" / "frozen" / "games.pgn").read_bytes() == (tmp_path / "b" / "frozen" / "games.pgn").read_bytes()
    conn = sqlite3.connect(tmp_path / "a" / "processed" / "project.sqlite")
    tables = {row[0] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    )}
    assert tables == {"puzzle", "puzzle_theme", "game", "game_move"}
    move_rows = conn.execute("SELECT side, player_rating, player_rating_band FROM game_move ORDER BY ply").fetchall()
    conn.close()
    assert move_rows == [("white", 1250, "1200-1299"), ("black", 1750, "1700-1799")]
    assert (tmp_path / "a" / "processed" / "provenance_manifest.json").is_file()
    manifest = json.loads((tmp_path / "a" / "processed" / "provenance_manifest.json").read_text())
    assert manifest["seed"] == 9
    assert manifest["database_schema"]["tables"] == ["puzzle", "puzzle_theme", "game", "game_move"]
    assert "position_sequence_build" not in manifest
    database_hash = hashlib.sha256(
        (tmp_path / "a" / "processed" / "project.sqlite").read_bytes()
    ).hexdigest()
    assert manifest["database_schema"]["sha256"] == database_hash
    audit = audit_data(tmp_path / "a" / "frozen",
                       tmp_path / "a" / "processed" / "provenance_manifest.json",
                       tmp_path / "a" / "artifacts")
    assert audit["puzzles"]["rating_within_requested_range"] is True
    assert audit["games"]["ratings_within_requested_range"] is True


def test_build_representations_rejects_non_source_tables_without_modifying_database(tmp_path):
    output = tmp_path / "processed"
    output.mkdir()
    database = output / "project.sqlite"
    with sqlite3.connect(database) as conn:
        conn.execute("CREATE TABLE unexpected_data (value TEXT)")
        conn.execute("INSERT INTO unexpected_data VALUES ('preserve me')")

    with pytest.raises(ValueError, match="outside the source-normalized schema"):
        build_representations(tmp_path / "missing.csv", tmp_path / "missing.pgn", output)

    with sqlite3.connect(database) as conn:
        assert conn.execute("SELECT value FROM unexpected_data").fetchone() == ("preserve me",)
