"""Audit frozen Lichess slices and write reproducible evidence artifacts.

PGN parsing uses python-chess's documented ``chess.pgn.read_game`` API.
The source schemas and puzzle field semantics follow https://database.lichess.org/.
"""
from __future__ import annotations

import csv
import json
import re
import statistics
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import chess.pgn


PUZZLE_FIELDS = [
    "PuzzleId", "FEN", "Moves", "Rating", "RatingDeviation", "Popularity",
    "NbPlays", "Themes", "GameUrl", "OpeningTags", "DailyDate",
]
GAME_HEADERS = ["Date", "WhiteElo", "BlackElo", "TimeControl", "Result", "Event", "ECO"]
FOCAL_THEMES = ["quietMove", "endgame", "defensiveMove"]


def _missing(value: Any) -> bool:
    return value is None or not str(value).strip()


def _numeric_summary(values: list[int]) -> dict[str, int | float | None]:
    if not values:
        return {"n": 0, "min": None, "median": None, "max": None}
    return {
        "n": len(values),
        "min": min(values),
        "median": statistics.median(values),
        "max": max(values),
    }


def _valid_pgn_date(value: str) -> date | None:
    if not re.fullmatch(r"\d{4}\.\d{2}\.\d{2}", value):
        return None
    try:
        return datetime.strptime(value, "%Y.%m.%d").date()
    except ValueError:
        return None


def _daily_date_utc(value: str) -> date | None:
    """Convert Lichess DailyDate Unix epoch milliseconds to a UTC calendar date.

    Field semantics reference: https://waqarkalim.com/blog/lichess-puzzle-database
    (the Lichess CSV field is named DailyDate; values are milliseconds since epoch).
    """
    try:
        timestamp_ms = int(value)
        return datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc).date()
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def audit_data(frozen_dir: Path = Path("data/frozen"),
               manifest_path: Path = Path("data/processed/provenance_manifest.json"),
               artifact_dir: Path = Path("artifacts")) -> dict[str, Any]:
    """Audit frozen puzzle/game records and write JSON, Markdown, and manifest updates."""
    puzzle_path = frozen_dir / "puzzles.csv"
    game_path = frozen_dir / "games.pgn"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    with puzzle_path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != PUZZLE_FIELDS:
            raise ValueError(f"Unexpected frozen puzzle columns: {reader.fieldnames!r}")
        puzzle_rows = list(reader)

    missing_puzzle_fields = {
        field: sum(_missing(row.get(field)) for row in puzzle_rows)
        for field in PUZZLE_FIELDS
    }
    puzzle_ratings = [int(row["Rating"]) for row in puzzle_rows if not _missing(row.get("Rating"))]
    theme_counts: Counter[str] = Counter()
    for row in puzzle_rows:
        theme_counts.update(filter(None, row.get("Themes", "").split()))
    daily_dates = [row["DailyDate"].strip() for row in puzzle_rows if not _missing(row.get("DailyDate"))]
    daily_utc_dates = [parsed for value in daily_dates if (parsed := _daily_date_utc(value)) is not None]
    malformed_daily_dates = len(daily_dates) - len(daily_utc_dates)

    white_elos: list[int] = []
    black_elos: list[int] = []
    missing_game_headers = Counter()
    valid_game_dates: list[date] = []
    invalid_or_unknown_dates = 0
    games_scanned = 0
    game_days: Counter[str] = Counter()
    time_controls: Counter[str] = Counter()
    with game_path.open(encoding="utf-8", errors="replace") as stream:
        while game := chess.pgn.read_game(stream):
            games_scanned += 1
            headers = game.headers
            for field in GAME_HEADERS:
                if _missing(headers.get(field)):
                    missing_game_headers[field] += 1
            for field, target in (("WhiteElo", white_elos), ("BlackElo", black_elos)):
                try:
                    target.append(int(headers[field]))
                except (KeyError, ValueError, TypeError):
                    pass
            raw_date = headers.get("Date", "")
            parsed_date = _valid_pgn_date(raw_date)
            if parsed_date is None:
                invalid_or_unknown_dates += 1
            else:
                valid_game_dates.append(parsed_date)
                game_days[parsed_date.isoformat()] += 1
            control = headers.get("TimeControl", "").strip()
            if control:
                time_controls[control] += 1

    game_scan = manifest.get("game_scan", {})
    puzzle_rating_range = manifest.get("filters", {}).get("puzzle_rating")
    game_elo_range = manifest.get("filters", {}).get("game_both_elo")
    puzzle_range_valid = (
        isinstance(puzzle_rating_range, list)
        and len(puzzle_rating_range) == 2
        and all(isinstance(value, int) for value in puzzle_rating_range)
    )
    game_range_valid = (
        isinstance(game_elo_range, list)
        and len(game_elo_range) == 2
        and all(isinstance(value, int) for value in game_elo_range)
    )
    game_source = next(
        (source for source in manifest.get("sources", []) if source.get("path", "").endswith(".pgn.zst")),
        {},
    )
    result: dict[str, Any] = {
        "audit_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "inputs": {
            "puzzles": str(puzzle_path),
            "games": str(game_path),
            "manifest": str(manifest_path),
        },
        "manifest_summary": {
            "seed": manifest.get("seed"),
            "puzzle_filter": manifest.get("filters", {}).get("puzzle_rating"),
            "game_both_elo_filter": manifest.get("filters", {}).get("game_both_elo"),
            "game_sample_scope": game_scan.get("sample_scope"),
            "game_scan_limit_mib": game_scan.get("scan_limit_mib"),
            "game_scan_capped": game_scan.get("scan_capped"),
            "games_scanned_from_source": game_scan.get("games_scanned"),
            "qualifying_games_in_scanned_prefix": game_scan.get("qualifying_games"),
            "game_source_hash_scope": game_source.get("hash_scope"),
            "game_source_bytes_hashed": game_source.get("bytes_hashed"),
            "game_source_total_bytes": game_source.get("bytes"),
        },
        "puzzles": {
            "rows": len(puzzle_rows),
            "rating": _numeric_summary(puzzle_ratings),
            "rating_within_requested_range": (
                all(puzzle_rating_range[0] <= rating <= puzzle_rating_range[1] for rating in puzzle_ratings)
                if puzzle_range_valid and puzzle_ratings else None
            ),
            "missing_or_empty_fields": missing_puzzle_fields,
            "unique_theme_count": len(theme_counts),
            "theme_links": sum(theme_counts.values()),
            "focal_theme_counts": {theme: theme_counts[theme] for theme in FOCAL_THEMES},
            "top_20_themes": [{"theme": theme, "puzzles": count} for theme, count in theme_counts.most_common(20)],
            "daily_date": {
                "nonempty_rows": len(daily_dates),
                "missing_or_empty_rows": len(puzzle_rows) - len(daily_dates),
                "malformed_values": malformed_daily_dates,
                "distinct_utc_dates": len(set(daily_utc_dates)),
                "min_utc_date": min(daily_utc_dates).isoformat() if daily_utc_dates else None,
                "max_utc_date": max(daily_utc_dates).isoformat() if daily_utc_dates else None,
            },
        },
        "games": {
            "rows": games_scanned,
            "white_elo": _numeric_summary(white_elos),
            "black_elo": _numeric_summary(black_elos),
            "ratings_within_requested_range": (
                len(white_elos) == games_scanned and len(black_elos) == games_scanned
                and game_range_valid
                and all(game_elo_range[0] <= value <= game_elo_range[1]
                        for value in white_elos + black_elos)
            ),
            "missing_or_empty_headers": {field: missing_game_headers[field] for field in GAME_HEADERS},
            "date_coverage": {
                "valid_dates": len(valid_game_dates),
                "unknown_or_invalid_dates": invalid_or_unknown_dates,
                "distinct_days": len(game_days),
                "min": min(valid_game_dates).isoformat() if valid_game_dates else None,
                "max": max(valid_game_dates).isoformat() if valid_game_dates else None,
                "games_by_day": dict(sorted(game_days.items())),
            },
            "top_time_controls": [{"time_control": value, "games": count} for value, count in time_controls.most_common(10)],
        },
        "baseline_and_limits": [
            "Puzzle theme counts are descriptive multi-label counts; one puzzle may contribute to several themes.",
            "Puzzle rating and game player Elo describe different populations and are not paired skill measurements.",
            "The game sample is a seeded reservoir from the scanned compressed source prefix, not the complete monthly archive.",
            "The game-source SHA-256 is a prefix hash unless the manifest explicitly says hash_scope=full.",
            "This audit does not label game positions as quiet, defensive, or endgame decisions and does not estimate study effects.",
        ],
    }

    artifact_dir.mkdir(parents=True, exist_ok=True)
    json_path = artifact_dir / "exploratory_audit.json"
    markdown_path = artifact_dir / "exploratory_audit.md"
    json_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    markdown_path.write_text(_render_markdown(result), encoding="utf-8")
    manifest["exploratory_audit"] = {
        "json_artifact": str(json_path),
        "markdown_artifact": str(markdown_path),
        "puzzle_rows_audited": len(puzzle_rows),
        "game_rows_audited": games_scanned,
        "game_sample_scope": result["manifest_summary"]["game_sample_scope"],
        "limitations": result["baseline_and_limits"],
    }
    temp_manifest = manifest_path.with_suffix(".json.tmp")
    temp_manifest.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    temp_manifest.replace(manifest_path)
    return result


def _render_markdown(result: dict[str, Any]) -> str:
    puzzles, games = result["puzzles"], result["games"]
    lines = [
        "# Exploratory Data Audit",
        "",
        f"Generated: {result['audit_timestamp_utc']}",
        "",
        "## Sample and provenance summary",
        "",
        f"- Puzzles audited: {puzzles['rows']:,}",
        f"- Games audited: {games['rows']:,}",
        f"- Game scan cap: {result['manifest_summary']['game_scan_limit_mib']} MiB; capped: {result['manifest_summary']['game_scan_capped']}",
        f"- Matching games found in scanned prefix: {result['manifest_summary']['qualifying_games_in_scanned_prefix']:,}",
        f"- PGN source hash scope: {result['manifest_summary']['game_source_hash_scope']} ({result['manifest_summary']['game_source_bytes_hashed']:,} of {result['manifest_summary']['game_source_total_bytes']:,} bytes hashed)",
        "",
        "## Puzzle audit",
        "",
        f"- Rating min / median / max: {puzzles['rating']['min']} / {puzzles['rating']['median']} / {puzzles['rating']['max']}",
        f"- All puzzle ratings within requested range {result['manifest_summary']['puzzle_filter']}: {puzzles['rating_within_requested_range']}",
        f"- Distinct themes: {puzzles['unique_theme_count']}; theme links: {puzzles['theme_links']:,} (multi-label)",
        f"- DailyDate nonempty: {puzzles['daily_date']['nonempty_rows']:,}/{puzzles['rows']:,}; UTC date range: {puzzles['daily_date']['min_utc_date']} to {puzzles['daily_date']['max_utc_date']} ({puzzles['daily_date']['malformed_values']} malformed)",
        "",
        "### Focal theme counts",
        "",
        "| Theme | Puzzle rows tagged (% of sample) |",
        "|---|---:|",
    ]
    lines.extend(
        f"| {theme} | {count:,} ({count / puzzles['rows']:.1%}) |"
        for theme, count in puzzles["focal_theme_counts"].items()
    )
    lines.extend(["", "### Most frequent themes", "", "| Theme | Puzzle rows tagged |", "|---|---:|"])
    lines.extend(f"| {row['theme']} | {row['puzzles']:,} |" for row in puzzles["top_20_themes"])
    lines.extend(["", "### Empty puzzle fields", "", "| Field | Empty rows |", "|---|---:|"])
    lines.extend(f"| {field} | {count:,} |" for field, count in puzzles["missing_or_empty_fields"].items())
    lines.extend([
        "", "## Game audit", "",
        f"- White Elo min / median / max: {games['white_elo']['min']} / {games['white_elo']['median']} / {games['white_elo']['max']}",
        f"- Black Elo min / median / max: {games['black_elo']['min']} / {games['black_elo']['median']} / {games['black_elo']['max']}",
        f"- All available player ratings within requested range {result['manifest_summary']['game_both_elo_filter']} with both present: {games['ratings_within_requested_range']}",
        f"- Valid dates: {games['date_coverage']['valid_dates']:,}; unknown/invalid: {games['date_coverage']['unknown_or_invalid_dates']:,}; distinct days: {games['date_coverage']['distinct_days']}",
        f"- Observed date range: {games['date_coverage']['min']} to {games['date_coverage']['max']}",
        "", "### Missing game headers", "", "| Header | Missing rows |", "|---|---:|",
    ])
    lines.extend(f"| {field} | {count:,} |" for field, count in games["missing_or_empty_headers"].items())
    lines.extend(["", "### Most common time controls", "", "| Time control | Games |", "|---|---:|"])
    lines.extend(f"| {row['time_control']} | {row['games']:,} |" for row in games["top_time_controls"])
    lines.extend(["", "## Baseline interpretation and limitations", ""])
    lines.extend(f"- {item}" for item in result["baseline_and_limits"])
    lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    audit = audit_data()
    print(json.dumps({
        "puzzles": audit["puzzles"]["rows"],
        "games": audit["games"]["rows"],
        "artifacts": ["artifacts/exploratory_audit.json", "artifacts/exploratory_audit.md"],
    }, indent=2))
