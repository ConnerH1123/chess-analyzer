"""Command-line entry point for deterministic data preparation."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from prepare_data import PGN_DEFAULT, PUZZLE_DEFAULT, PUZZLE_URL, download_source, prepare_data


def main() -> None:
    run_started = time.monotonic()
    parser = argparse.ArgumentParser(description="Stream and freeze bounded Lichess data slices.")
    parser.add_argument("--puzzle-source", type=Path, default=PUZZLE_DEFAULT)
    parser.add_argument("--pgn-source", type=Path, default=PGN_DEFAULT)
    parser.add_argument("--frozen-dir", type=Path, default=Path("data/frozen"))
    parser.add_argument("--processed-dir", type=Path, default=Path("data/processed"))
    parser.add_argument("--game-limit", type=int, default=1000)
    parser.add_argument("--puzzles-per-band", type=int, default=1000,
                        help="Maximum selected puzzles in each difficulty band (1200-1299 through 1900-1999)")
    parser.add_argument("--games-per-band", type=int, default=125,
                        help="Coverage target per player Elo band; games are still sampled by game count")
    parser.add_argument(
        "--game-scan-mib",
        type=int,
        default=512,
        help="Maximum compressed PGN prefix to scan in MiB (default: 512; 0 scans the full archive)",
    )
    parser.add_argument(
        "--hash-full-game-source",
        action="store_true",
        help="Read the unscanned compressed PGN tail to compute a full-file SHA-256 (may take substantial time)",
    )
    parser.add_argument("--seed", type=int, default=1800)
    parser.add_argument("--download-puzzles", action="store_true",
                        help="Acquire the public Lichess puzzle archive to --puzzle-source before preparation")
    parser.add_argument("--download-games-url", help="Explicit public PGN archive URL to acquire before preparation")
    parser.add_argument("--download-games", action="store_true",
                        help="Download the full PGN URL supplied by --download-games-url; large archives are not downloaded by default")
    args = parser.parse_args()
    acquisitions = []
    if args.download_puzzles:
        status = ({"url": PUZZLE_URL, "path": str(args.puzzle_source), "bytes": args.puzzle_source.stat().st_size,
                   "status": "existing_source_preserved"} if args.puzzle_source.is_file() else
                  download_source(PUZZLE_URL, args.puzzle_source,
                                 lambda size, elapsed: print(f"Puzzle download: {size / 1048576:,.1f} MiB; {elapsed:,.0f}s elapsed", file=sys.stderr, flush=True)))
        acquisitions.append(status)
        if status["status"] not in {"complete", "existing_source_preserved"}:
            _write_acquisition_failure(args.processed_dir, acquisitions, run_started)
            return
    if args.download_games:
        if not args.download_games_url:
            parser.error("--download-games requires --download-games-url")
        status = ({"url": args.download_games_url, "path": str(args.pgn_source), "bytes": args.pgn_source.stat().st_size,
                   "status": "existing_source_preserved"} if args.pgn_source.is_file() else
                  download_source(args.download_games_url, args.pgn_source,
                                 lambda size, elapsed: print(f"Game download: {size / 1048576:,.1f} MiB; {elapsed:,.0f}s elapsed", file=sys.stderr, flush=True)))
        acquisitions.append(status)
        if status["status"] not in {"complete", "existing_source_preserved"}:
            _write_acquisition_failure(args.processed_dir, acquisitions, run_started)
            return
    result = prepare_data(
        args.puzzle_source, args.pgn_source, args.frozen_dir, args.processed_dir,
        args.puzzles_per_band * 8, args.game_limit, args.seed,
        game_scan_mib=args.game_scan_mib,
        hash_full_game_source=args.hash_full_game_source,
        puzzles_per_band=args.puzzles_per_band,
        games_per_band=args.games_per_band,
        acquisitions=acquisitions,
    )
    print(json.dumps(result, indent=2))


def _write_acquisition_failure(processed_dir: Path, acquisitions: list[dict], started: float) -> None:
    """Save a truthful manifest when an explicitly requested download fails."""
    manifest = {"acquisitions": acquisitions, "completion": {
        "status": "acquisition_incomplete", "preparation_started": False,
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "coverage_gaps": "not_measured"}}
    processed_dir.mkdir(parents=True, exist_ok=True)
    (processed_dir / "provenance_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
