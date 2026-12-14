"""Stream public Lichess archives into small reproducible project slices.

Schema references: https://database.lichess.org/ and
https://lichess.org/training/themes. PGN access uses python-chess's
chess.pgn.read_game visitor API (including SkipType from end_headers);
compression uses zstandard's stream_reader.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import random
import shutil
import sqlite3
import sys
import time
import urllib.request
import urllib.error
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

import chess
import chess.pgn
import zstandard

PUZZLE_COLUMNS = ["PuzzleId", "FEN", "Moves", "Rating", "RatingDeviation", "Popularity", "NbPlays", "Themes", "GameUrl", "OpeningTags", "DailyDate"]
PUZZLE_DEFAULT = Path(r"D:\chess_data\raw\lichess_db_puzzle.csv.zst")
PGN_DEFAULT = Path(r"D:\chess_data\raw\lichess_db_standard_rated_2026-11.pgn.zst")
PUZZLE_URL = "https://database.lichess.org/lichess_db_puzzle.csv.zst"
PLAYER_BANDS = [(n, n + 99) for n in range(1200, 1901, 100)]


def download_source(url: str, destination: Path, progress=None) -> dict[str, Any]:
    """Download a requested source with streaming progress and resumable partial output."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(destination.name + ".partial")
    size = partial.stat().st_size if partial.exists() else 0
    digest = hashlib.sha256()
    if size:
        with partial.open("rb") as existing:
            for block in iter(lambda: existing.read(1024 * 1024), b""):
                digest.update(block)
    started = time.monotonic()
    request = urllib.request.Request(url, headers={"Range": f"bytes={size}-"} if size else {})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            if destination.exists():
                return {"url": url, "path": str(destination), "status": "existing_source_preserved",
                        "bytes": destination.stat().st_size, "elapsed_seconds": round(time.monotonic() - started, 3)}
            if size and response.status != 206:
                # Server ignored Range; restart instead of corruptly appending a full response.
                size = 0
                digest = hashlib.sha256()
            with partial.open("ab" if size else "wb") as out:
                while True:
                    block = response.read(1024 * 1024)
                    if not block:
                        break
                    out.write(block); digest.update(block); size += len(block)
                    elapsed = time.monotonic() - started
                    if progress:
                        progress(size, elapsed)
        partial.replace(destination)
        return {"url": url, "path": str(destination), "bytes": size, "sha256": digest.hexdigest(),
                "hash_scope": "full", "status": "complete", "elapsed_seconds": round(time.monotonic() - started, 3)}
    except (TimeoutError, urllib.error.URLError, OSError) as exc:
        return {"url": url, "path": str(destination), "bytes_downloaded": size,
                "sha256": digest.hexdigest(), "hash_scope": "partial", "status": "partial_or_failed",
                "error": str(exc), "elapsed_seconds": round(time.monotonic() - started, 3), "partial_path": str(partial)}


def _sha256_file(path: Path) -> str:
    """Hash a generated file without loading it into memory."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


@dataclass
class SourceRecord:
    path: str
    bytes: int
    sha256: str
    hash_scope: str
    bytes_hashed: int


class _StatusBar:
    """Render a compact byte and record progress indicator on stderr."""

    def __init__(self, label: str, path: Path) -> None:
        self.label = label
        self.total = path.stat().st_size
        self.started = time.monotonic()
        self.last_draw = 0.0
        self.interactive = sys.stderr.isatty()
        self.last_checkpoint = -1
        self.current = 0
        self.current_records: int | None = None
        self.last_rendered_length = 0

    def update(self, current: int, records: int | None = None, force: bool = False,
               annotation: str = "") -> None:
        self.current = current
        if records is not None:
            self.current_records = records
        now = time.monotonic()
        if not force and now - self.last_draw < 0.2:
            return
        fraction = min(current / self.total, 1.0) if self.total else 1.0
        if not self.interactive:
            # Carriage returns are often rendered as separate lines in captured
            # output, so emit bounded 5% checkpoints instead of every refresh.
            checkpoint = int(fraction * 20)
            if not force and checkpoint <= self.last_checkpoint:
                return
            self.last_checkpoint = checkpoint
        self.last_draw = now
        width = 12
        filled = int(width * fraction)
        bar = "#" * filled + " " * (width - filled)
        details = f"{current / (1024 * 1024):,.0f}/{self.total / (1024 * 1024):,.0f}MiB"
        shown_records = self.current_records
        if shown_records is not None:
            details += f" {shown_records:,} rows"
        elapsed = max(now - self.started, 0.001)
        rate = current / elapsed / (1024 * 1024)
        line = f"{self.label} [{bar}] {fraction:5.1%} {details} {rate:,.1f}MiB/s {elapsed:,.0f}s elapsed{annotation}"
        if self.interactive:
            # Keep the line narrower than the terminal so carriage return never
            # starts overwriting only the final wrapped row.
            columns = shutil.get_terminal_size(fallback=(80, 24)).columns
            line = line[:max(1, columns - 1)]
            rendered_length = max(self.last_rendered_length, len(line))
            sys.stderr.write("\r" + line + " " * (rendered_length - len(line)))
            sys.stderr.flush()
            self.last_rendered_length = rendered_length
        else:
            print(line, file=sys.stderr, flush=True)

    def finish(self, completed: bool, records: int | None = None, annotation: str = "",
               force_total: bool = True) -> None:
        if completed:
            current = self.total if force_total else self.current
            self.update(current, records, force=True, annotation=f" {annotation or 'complete'}")
        else:
            self.update(self.current, records, force=True, annotation=" stopped")
        if self.interactive:
            sys.stderr.write("\n")
            sys.stderr.flush()


class _HashingReader:
    """Hash compressed source bytes as the decompressor reads them."""

    def __init__(self, stream, progress: _StatusBar) -> None:
        self.stream = stream
        self.progress = progress
        self.digest = hashlib.sha256()
        self.bytes_read = 0
        self.records: int | None = None

    def read(self, size: int = -1) -> bytes:
        block = self.stream.read(size)
        if block:
            self.digest.update(block)
            self.bytes_read += len(block)
            self.progress.update(self.bytes_read, self.records)
        return block

    def set_records(self, records: int) -> None:
        self.records = records
        self.progress.update(self.bytes_read, self.records)

    def finish_source(self, path: Path, complete: bool = True) -> SourceRecord:
        """Optionally hash trailing bytes; report full-file size and hash scope."""
        if complete:
            for block in iter(lambda: self.stream.read(1024 * 1024), b""):
                self.digest.update(block)
                self.bytes_read += len(block)
                self.progress.update(self.bytes_read, self.records)
        file_size = path.stat().st_size
        scope = "full" if self.bytes_read == file_size else "prefix"
        return SourceRecord(str(path), file_size, self.digest.hexdigest(), scope, self.bytes_read)


def _sample(rows: Iterable[dict[str, Any]], limit: int, seed: int) -> list[dict[str, Any]]:
    """Deterministic reservoir sample with memory bounded by ``limit``."""
    rng = random.Random(seed)
    reservoir: list[dict[str, Any]] = []
    seen = 0
    for row in rows:
        seen += 1
        if len(reservoir) < limit:
            reservoir.append(row)
        elif limit:
            slot = rng.randrange(seen)
            if slot < limit:
                reservoir[slot] = row
    return reservoir


def _puzzle_rows(path: Path, minimum: int, maximum: int, min_popularity: int, min_plays: int,
                 progress: _StatusBar, source_records: list[SourceRecord]):
    with path.open("rb") as raw:
        hasher = _HashingReader(raw, progress)
        reader = zstandard.ZstdDecompressor().stream_reader(hasher, read_across_frames=True, closefd=False)
        text = io.TextIOWrapper(reader, encoding="utf-8", newline="")
        rows = csv.DictReader(text)
        if rows.fieldnames != PUZZLE_COLUMNS:
            raise ValueError(f"Unexpected puzzle columns: {rows.fieldnames!r}")
        scanned = 0
        for row in rows:
            scanned += 1
            hasher.set_records(scanned)
            try:
                rating, popularity, plays = int(row["Rating"]), int(row["Popularity"]), int(row["NbPlays"])
                # Apply cheap metadata filters before constructing a board or moves.
                if not (minimum <= rating <= maximum and popularity >= min_popularity and plays >= min_plays):
                    continue
                board = chess.Board(row["FEN"])
                moves = row["Moves"].split()
                if not moves:
                    continue
                setup = chess.Move.from_uci(moves[0])
                if setup not in board.legal_moves:
                    continue
                board.push(setup)
                # Validate the remaining UCI solution sequence against the board.
                for token in moves[1:]:
                    move = chess.Move.from_uci(token)
                    if move not in board.legal_moves:
                        break
                    board.push(move)
                else:
                    yield row
            except (ValueError, TypeError):
                continue
        text.detach()
        reader.close()
        source_records.append(hasher.finish_source(path))


def _base_seconds(control: str | None) -> float | None:
    """Return approximate 40-move clock budget; None for missing/unparseable."""
    if not control or control in {"-", "?"}:
        return None
    try:
        base, increment = control.split("+", 1)
        return float(base) + 40 * float(increment)
    except (ValueError, TypeError):
        return None


def _game_matches(headers: Any, low: int, high: int, minimum_seconds: float) -> bool:
    """Apply the project rating and clock filters to PGN headers."""
    try:
        white, black = int(headers.get("WhiteElo", "")), int(headers.get("BlackElo", ""))
    except (ValueError, TypeError):
        return False
    budget = _base_seconds(headers.get("TimeControl"))
    return low <= white <= high and low <= black <= high and budget is not None and budget >= minimum_seconds


@dataclass
class GameScanResult:
    games: list[chess.pgn.Game]
    scanned_games: int
    qualifying_games: int
    compressed_bytes_scanned: int
    scan_capped: bool
    full_source_hash_computed: bool


def _unique_sampled_games(reservoirs: dict[str, list[chess.pgn.Game | None]], limit: int,
                          seed: int) -> list[chess.pgn.Game]:
    """Deduplicate games selected into multiple player-rating strata, then cap globally."""
    unique: list[chess.pgn.Game] = []
    seen_ids: set[int] = set()
    for bucket in reservoirs.values():
        for game in bucket:
            if game is not None and id(game) not in seen_ids:
                seen_ids.add(id(game))
                unique.append(game)
    if len(unique) > limit:
        return _sample(unique, limit, seed)
    return unique


def _game_rows(path: Path, low: int, high: int, minimum_seconds: float, limit: int, seed: int,
               progress: _StatusBar, source_records: list[SourceRecord],
               max_scan_bytes: int | None = None,
               hash_full_source: bool = False,
               per_band_limit: int | None = None) -> GameScanResult:
    """Reservoir-sample games after reading headers; parse moves only if retained.

    python-chess documents ``Visitor.end_headers()`` returning ``SKIP`` as the
    fast path for consuming a PGN without constructing its move tree:
    https://python-chess.readthedocs.io/en/latest/pgn.html
    """
    rng = random.Random(seed)
    per_band_limit = per_band_limit if per_band_limit is not None else max(1, limit // 8)
    reservoirs: dict[str, list[chess.pgn.Game | None]] = {
        f"{band_low}-{band_high}": [] for band_low, band_high in PLAYER_BANDS
    }
    band_seen = {key: 0 for key in reservoirs}
    qualified = 0
    scanned = 0
    scan_capped = False
    compressed_bytes_scanned = 0

    with path.open("rb") as raw:
        hasher = _HashingReader(raw, progress)
        reader = zstandard.ZstdDecompressor().stream_reader(hasher, read_across_frames=True, closefd=False)
        text = io.TextIOWrapper(reader, encoding="utf-8", errors="replace")
        class SelectiveGameBuilder(chess.pgn.GameBuilder):
            """Skip PGN movetext unless the header qualifies and sample keeps it."""

            def __init__(self):
                super().__init__()
                self.selected_slots: list[tuple[str, int]] = []

            def end_headers(self):
                nonlocal qualified
                if not _game_matches(self.game.headers, low, high, minimum_seconds):
                    return chess.pgn.SKIP
                qualified += 1
                try:
                    rating_bands = {int(self.game.headers[key]) // 100 * 100 for key in ("WhiteElo", "BlackElo")}
                except (KeyError, ValueError):
                    return chess.pgn.SKIP
                for band_low in sorted(rating_bands):
                    key = f"{band_low}-{band_low + 99}"
                    band_seen[key] += 1
                    bucket = reservoirs[key]
                    if len(bucket) < per_band_limit:
                        slot = len(bucket)
                        bucket.append(None)
                        self.selected_slots.append((key, slot))
                    elif per_band_limit > 0:
                        slot = rng.randrange(band_seen[key])
                        if slot < per_band_limit:
                            self.selected_slots.append((key, slot))
                            bucket[slot] = None
                if not self.selected_slots:
                    return chess.pgn.SKIP

        while True:
            builder = SelectiveGameBuilder()
            game = chess.pgn.read_game(text, Visitor=lambda: builder)
            if game is None:
                break
            scanned += 1
            hasher.set_records(scanned)
            for key, slot in builder.selected_slots:
                reservoirs[key][slot] = game
            if max_scan_bytes is not None and hasher.bytes_read >= max_scan_bytes:
                scan_capped = True
                compressed_bytes_scanned = hasher.bytes_read
                progress.update(hasher.bytes_read, scanned, force=True, annotation=" scan cap reached")
                if hash_full_source:
                    # Finish the full-file checksum from raw compressed bytes only.
                    progress.label = "Hash games"
                break
        if not scan_capped:
            compressed_bytes_scanned = hasher.bytes_read
        text.detach()
        reader.close()
        source_records.append(hasher.finish_source(path, complete=not scan_capped or hash_full_source))

    return GameScanResult(
        games=_unique_sampled_games(reservoirs, limit, seed),
        scanned_games=scanned,
        qualifying_games=qualified,
        compressed_bytes_scanned=compressed_bytes_scanned,
        scan_capped=scan_capped,
        full_source_hash_computed=source_records[-1].hash_scope == "full",
    )


def _write_puzzles(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=PUZZLE_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def _write_games(path: Path, games: list[chess.pgn.Game]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        for game in games:
            print(game, file=stream, end="\n\n")


def build_representations(puzzle_path: Path, pgn_path: Path, output: Path) -> dict[str, int]:
    """Build source-normalized tables and the puzzle-theme matrix CSV."""
    output.mkdir(parents=True, exist_ok=True)
    db_path = output / "project.sqlite"
    conn = sqlite3.connect(db_path)
    expected_tables = {"puzzle", "puzzle_theme", "game", "game_move"}
    existing_tables = {
        row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    }
    unexpected_tables = existing_tables - expected_tables
    if unexpected_tables:
        conn.close()
        raise ValueError(
            "Processed database contains tables outside the source-normalized schema: "
            f"{sorted(unexpected_tables)}. Remove or replace this database before rebuilding."
        )
    conn.executescript("""
        PRAGMA foreign_keys=ON;
        DROP TABLE IF EXISTS game_move; DROP TABLE IF EXISTS puzzle_theme; DROP TABLE IF EXISTS puzzle; DROP TABLE IF EXISTS game;
        CREATE TABLE puzzle (puzzle_id TEXT PRIMARY KEY, fen TEXT NOT NULL, moves_uci TEXT NOT NULL, rating INTEGER NOT NULL, rating_deviation INTEGER, popularity INTEGER, plays INTEGER, game_url TEXT, opening_tags TEXT, daily_date TEXT);
        CREATE TABLE puzzle_theme (puzzle_id TEXT NOT NULL REFERENCES puzzle(puzzle_id), theme TEXT NOT NULL, PRIMARY KEY (puzzle_id, theme));
        CREATE TABLE game (game_id INTEGER PRIMARY KEY, headers_json TEXT NOT NULL, pgn TEXT NOT NULL);
        CREATE TABLE game_move (game_id INTEGER NOT NULL REFERENCES game(game_id), ply INTEGER NOT NULL, side TEXT NOT NULL, player_name TEXT, player_rating INTEGER NOT NULL, player_rating_band TEXT NOT NULL, uci TEXT NOT NULL, san TEXT NOT NULL, fen_before TEXT NOT NULL, fen_after TEXT NOT NULL, PRIMARY KEY (game_id, ply));
    """)
    puzzle_count = theme_count = game_count = game_move_count = 0
    puzzles: list[dict[str, str]] = []
    with puzzle_path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            puzzles.append(row)
            conn.execute("INSERT INTO puzzle VALUES (?,?,?,?,?,?,?,?,?,?)", (row["PuzzleId"], row["FEN"], row["Moves"], int(row["Rating"]), int(row["RatingDeviation"]), int(row["Popularity"]), int(row["NbPlays"]), row["GameUrl"], row["OpeningTags"], row["DailyDate"]))
            for theme in filter(None, row["Themes"].split()):
                conn.execute("INSERT INTO puzzle_theme VALUES (?,?)", (row["PuzzleId"], theme)); theme_count += 1
            puzzle_count += 1
    with pgn_path.open(encoding="utf-8", errors="replace") as stream:
        while game := chess.pgn.read_game(stream):
            game_id = game_count + 1
            headers = dict(game.headers)
            conn.execute("INSERT INTO game(game_id,headers_json,pgn) VALUES (?,?,?)", (game_id, json.dumps(headers, sort_keys=True), str(game)))
            board = game.board()
            for ply, move in enumerate(game.mainline_moves(), start=1):
                side = "white" if board.turn == chess.WHITE else "black"
                rating_key = "WhiteElo" if board.turn == chess.WHITE else "BlackElo"
                player_key = "White" if board.turn == chess.WHITE else "Black"
                rating = int(headers[rating_key])
                band_low = rating // 100 * 100
                fen_before, san, uci = board.fen(), board.san(move), move.uci()
                board.push(move)
                fen_after = board.fen()
                conn.execute("INSERT INTO game_move VALUES (?,?,?,?,?,?,?,?,?,?)",
                             (game_id, ply, side, headers.get(player_key), rating,
                              f"{band_low}-{band_low + 99}", uci, san, fen_before, fen_after))
                game_move_count += 1
            game_count += 1
    conn.commit(); conn.close()
    themes = sorted({t for row in puzzles for t in row["Themes"].split() if t})
    matrix = output / "puzzle_theme_matrix.csv"
    with matrix.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream); writer.writerow(["PuzzleId", *themes])
        for row in puzzles:
            present = set(row["Themes"].split())
            writer.writerow([row["PuzzleId"], *[int(theme in present) for theme in themes]])
    return {"puzzles": puzzle_count, "theme_links": theme_count, "games": game_count,
            "game_moves": game_move_count}


def prepare_data(puzzle_source: Path = PUZZLE_DEFAULT, pgn_source: Path = PGN_DEFAULT,
                 frozen_dir: Path = Path("data/frozen"), processed_dir: Path = Path("data/processed"),
                 puzzle_limit: int = 5000, game_limit: int = 1000, seed: int = 1800,
                 min_popularity: int = 80, min_plays: int = 10, minimum_game_seconds: int = 180,
                 game_scan_mib: int = 512, hash_full_game_source: bool = False,
                 puzzles_per_band: int | None = None, games_per_band: int | None = None,
                 acquisitions: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Create bounded slices, provenance manifest, and relational/matrix outputs."""
    for path in (puzzle_source, pgn_source):
        if not path.is_file():
            raise FileNotFoundError(f"Raw source not found: {path}")
    if game_scan_mib < 0:
        raise ValueError("game_scan_mib must be non-negative; use 0 for a full archive scan")
    if puzzle_limit < 0 or game_limit < 0:
        raise ValueError("sample limits must be non-negative")
    if puzzles_per_band is not None and puzzles_per_band < 0:
        raise ValueError("puzzles_per_band must be non-negative")
    if games_per_band is not None and games_per_band < 0:
        raise ValueError("games_per_band must be non-negative")
    run_started = time.monotonic()
    sources: list[SourceRecord] = []
    puzzle_status = _StatusBar("Puzzles", puzzle_source)
    try:
        per_band_target = puzzles_per_band if puzzles_per_band is not None else puzzle_limit // 8
        reservoirs: dict[str, list[dict[str, Any]]] = {f"{low}-{high}": [] for low, high in PLAYER_BANDS}
        seen_by_band = {key: 0 for key in reservoirs}
        rngs = {key: random.Random(seed + int(key.split("-")[0])) for key in reservoirs}
        for row in _puzzle_rows(puzzle_source, 1200, 1999, min_popularity, min_plays, puzzle_status, sources):
            low = int(row["Rating"]) // 100 * 100
            key = f"{low}-{low + 99}"
            seen_by_band[key] += 1
            reservoir = reservoirs[key]
            if len(reservoir) < per_band_target:
                reservoir.append(row)
            elif per_band_target:
                slot = rngs[key].randrange(seen_by_band[key])
                if slot < per_band_target:
                    reservoir[slot] = row
    except BaseException:
        puzzle_status.finish(completed=False)
        raise
    else:
        puzzle_status.finish(completed=True)
    # Independently reservoir-sample every puzzle difficulty band so the overall
    # sample cannot be dominated by the most common puzzle ratings.
    puzzle_bands = {band: len(rows) for band, rows in reservoirs.items()}
    puzzles = [row for rows in reservoirs.values() for row in rows]
    game_status = _StatusBar("Games", pgn_source)
    try:
        game_scan = _game_rows(
            pgn_source, 1200, 1999, minimum_game_seconds, game_limit, seed + 1,
            game_status, sources,
            max_scan_bytes=game_scan_mib * 1024 * 1024 if game_scan_mib else None,
            hash_full_source=hash_full_game_source,
            per_band_limit=games_per_band if games_per_band is not None else max(1, game_limit // 8),
        )
    except BaseException:
        game_status.finish(completed=False)
        raise
    else:
        if game_scan.scan_capped and not game_scan.full_source_hash_computed:
            game_status.finish(
                completed=True, records=game_scan.scanned_games,
                annotation="scan cap; prefix hash only", force_total=False,
            )
        else:
            game_status.finish(
                completed=True, records=game_scan.scanned_games,
                annotation="scan capped; full hash saved" if game_scan.scan_capped else "full scan and hash",
            )
    frozen_dir.mkdir(parents=True, exist_ok=True)
    puzzle_file, game_file = frozen_dir / "puzzles.csv", frozen_dir / "games.pgn"
    _write_puzzles(puzzle_file, puzzles); _write_games(game_file, game_scan.games)
    counts = build_representations(puzzle_file, game_file, processed_dir)
    game_band_counts = _game_player_band_counts(game_scan.games)
    game_band_target = games_per_band if games_per_band is not None else max(1, game_limit // 8)
    puzzle_gaps = [band for band, count in puzzle_bands.items() if count < per_band_target]
    game_gaps = [band for band, count in game_band_counts.items() if count < game_band_target]
    completion_status = ("partial_scan_cap" if game_scan.scan_capped else
                         "partial_coverage" if puzzle_gaps or game_gaps else "complete")
    manifest = {
        "seed": seed,
        "filters": {
            "puzzle_rating": [1200, 1999], "min_popularity": min_popularity, "min_plays": min_plays,
            "game_both_elo": [1200, 1999],
            "minimum_40_move_time_budget_seconds": minimum_game_seconds,
        },
        "game_scan": {
            "method": "seeded reservoir sampling stratified by each player's Elo band over scanned source prefix" if game_scan.scan_capped else "seeded reservoir sampling stratified by each player's Elo band over full archive",
            "sample_scope": "source_prefix" if game_scan.scan_capped else "full_source",
            "scan_limit_mib": game_scan_mib or None,
            "compressed_bytes_scanned": game_scan.compressed_bytes_scanned,
            "games_scanned": game_scan.scanned_games,
            "qualifying_games": game_scan.qualifying_games,
            "scan_capped": game_scan.scan_capped,
            "full_source_sha256_computed": game_scan.full_source_hash_computed,
        },
        "sources": [asdict(item) for item in sources],
        "acquisitions": acquisitions or [],
        "outputs": {"puzzles": str(puzzle_file), "games": str(game_file),
                    "project_sqlite": str(processed_dir / "project.sqlite"),
                    "theme_matrix": str(processed_dir / "puzzle_theme_matrix.csv")},
        "database_schema": {
            "version": "source-normalized-v1",
            "tables": ["puzzle", "puzzle_theme", "game", "game_move"],
            "sha256": _sha256_file(processed_dir / "project.sqlite"),
        },
        "counts": {**counts, "sampled_puzzles": len(puzzles), "sampled_games": len(game_scan.games),
                   "puzzles_by_rating_band": puzzle_bands,
                   "games_by_player_rating_band": game_band_counts,
                   "puzzle_target_per_band": per_band_target,
                   "game_target_per_band": game_band_target},
        "completion": {"status": completion_status,
                       "puzzle_scan_complete": True, "game_scan_complete": not game_scan.scan_capped,
                       "elapsed_seconds": round(time.monotonic() - run_started, 3),
                       "coverage_gaps": {"puzzles": puzzle_gaps, "games": game_gaps}},
    }
    (processed_dir / "provenance_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def _game_player_band_counts(games: list[chess.pgn.Game]) -> dict[str, int]:
    """Count sampled player appearances by their own game-time Elo band."""
    counts = {f"{low}-{high}": 0 for low, high in PLAYER_BANDS}
    for game in games:
        for key in ("WhiteElo", "BlackElo"):
            try:
                rating = int(game.headers[key])
            except (KeyError, ValueError):
                continue
            band = f"{rating // 100 * 100}-{rating // 100 * 100 + 99}"
            if band in counts:
                counts[band] += 1
    return counts
