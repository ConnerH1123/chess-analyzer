"""Build a compact, spreadsheet-ready sample for manual position annotation.

The selection guarantees at least three puzzle examples for each of the 41
motif/mate-pattern labels. Source puzzle tags remain weak sequence context;
documented auto-label rules seed the editable position annotation columns.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import chess
import zstandard

try:
    from .annotation_autofill import labels_for_position
except ImportError:
    from annotation_autofill import labels_for_position

try:
    from .puzzle_positions import TACTIC_THEMES
except ImportError:
    from puzzle_positions import TACTIC_THEMES

PUZZLE_COLUMNS = ["PuzzleId", "FEN", "Moves", "Rating", "RatingDeviation", "Popularity",
                  "NbPlays", "Themes", "GameUrl", "OpeningTags", "DailyDate"]
TARGET_PER_THEME = 3


def _sha256(path: Path) -> str:
    """Hash a generated file for the annotation manifest."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _expand_solver_positions(fen: str, moves_text: str) -> list[dict[str, Any]]:
    """Expand a puzzle line using Lichess setup-move semantics."""
    board = chess.Board(fen)
    if not board.is_valid():
        raise ValueError("invalid source FEN")
    moves = moves_text.split()
    if not moves:
        raise ValueError("empty move list")
    solver_positions = []
    for move_index, token in enumerate(moves):
        move = chess.Move.from_uci(token)
        if move not in board.legal_moves:
            raise ValueError(f"illegal UCI move at index {move_index}: {token}")
        if move_index > 0 and move_index % 2 == 1:
            solver_positions.append({
                "move_index": move_index,
                "side_to_move": "white" if board.turn == chess.WHITE else "black",
                "fen_before": board.fen(),
                "uci": token,
                "san": board.san(move),
                "position_key": hashlib.sha256(
                    "|".join(board.fen().split()[:4]).encode("ascii")).hexdigest(),
            })
        board.push(move)
    return solver_positions


def _read_supplement(path: Path) -> list[dict[str, str]]:
    """Read cached supplemental source rows when available."""
    if not path.is_file():
        return []
    with path.open("r", newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _scan_raw_for_missing(raw_path: Path, missing: Counter[str], existing_ids: set[str],
                          cache_path: Path) -> list[dict[str, str]]:
    """Stream the immutable Lichess puzzle archive for missing rare labels."""
    if not raw_path.is_file():
        raise FileNotFoundError(
            f"Raw puzzle archive is required to reach three examples for rare themes: {raw_path}"
        )
    found: Counter[str] = Counter()
    supplements: list[dict[str, str]] = []
    with raw_path.open("rb") as compressed:
        reader = zstandard.ZstdDecompressor().stream_reader(compressed, read_across_frames=True)
        text = io.TextIOWrapper(reader, encoding="utf-8", newline="")
        for row in csv.DictReader(text):
            puzzle_id = row.get("PuzzleId", "")
            if not puzzle_id or puzzle_id in existing_ids:
                continue
            try:
                rating = int(row["Rating"])
                popularity = int(row["Popularity"])
                plays = int(row["NbPlays"])
            except (KeyError, TypeError, ValueError):
                continue
            if not (1200 <= rating <= 1999 and popularity >= 80 and plays >= 10):
                continue
            themes = set(row.get("Themes", "").split()) & TACTIC_THEMES
            needed = {theme for theme in themes if found[theme] < missing[theme]}
            if not needed:
                continue
            try:
                positions = _expand_solver_positions(row["FEN"], row["Moves"])
            except (ValueError, TypeError):
                continue
            if not positions:
                continue
            supplements.append({column: row.get(column, "") for column in PUZZLE_COLUMNS})
            existing_ids.add(puzzle_id)
            for theme in needed:
                found[theme] += 1
            if all(found[theme] >= missing[theme] for theme in missing):
                break
        text.detach()
        reader.close()
    if any(found[theme] < missing[theme] for theme in missing):
        remaining = {theme: missing[theme] - found[theme]
                     for theme in missing if found[theme] < missing[theme]}
        raise ValueError(f"Raw archive did not contain enough valid in-band puzzles: {remaining}")
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    with cache_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=PUZZLE_COLUMNS)
        writer.writeheader()
        writer.writerows(supplements)
    return supplements


def _candidate_from_db(row: sqlite3.Row, target_tags: list[str],
                       positions: list[sqlite3.Row]) -> dict[str, Any] | None:
    """Normalize a processed puzzle and its solver-decision positions."""
    if not target_tags or not positions:
        return None
    return {"puzzle_id": row["puzzle_id"], "rating": row["rating"],
            "rating_band": f"{row['rating'] // 100 * 100}-{row['rating'] // 100 * 100 + 99}",
            "popularity": row["popularity"], "plays": row["plays"],
            "themes": set(target_tags), "all_themes": row["all_themes"],
            "fen": row["fen"], "moves": row["moves_uci"], "game_url": row["game_url"],
            "source": "frozen_processed_sample", "positions": [dict(position) for position in positions]}


def _candidate_from_supplement(row: dict[str, str]) -> dict[str, Any] | None:
    """Validate and normalize a supplemental raw puzzle."""
    tags = set(row.get("Themes", "").split()) & TACTIC_THEMES
    try:
        positions = _expand_solver_positions(row["FEN"], row["Moves"])
        rating = int(row["Rating"])
    except (ValueError, TypeError, KeyError):
        return None
    if not tags or not positions:
        return None
    return {"puzzle_id": row["PuzzleId"], "rating": rating,
            "rating_band": f"{rating // 100 * 100}-{rating // 100 * 100 + 99}",
            "popularity": int(row.get("Popularity") or 0), "plays": int(row.get("NbPlays") or 0),
            "themes": tags, "all_themes": row.get("Themes", ""),
            "fen": row["FEN"], "moves": row["Moves"], "game_url": row.get("GameUrl", ""),
            "source": "raw_archive_supplement", "positions": positions}


def _select_puzzles(candidates: list[dict[str, Any]], seed: int) -> list[dict[str, Any]]:
    """Greedily select a compact, deterministic set meeting all theme quotas."""
    remaining = {candidate["puzzle_id"]: candidate for candidate in candidates}
    selected: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    bands_by_theme: dict[str, set[str]] = defaultdict(set)
    while True:
        deficits = {theme for theme in TACTIC_THEMES if counts[theme] < TARGET_PER_THEME}
        if not deficits:
            break
        ranked = []
        for candidate in remaining.values():
            useful = candidate["themes"] & deficits
            if not useful:
                continue
            diversity_bonus = sum(0.15 for theme in useful
                                  if candidate["rating_band"] not in bands_by_theme[theme])
            coverage_score = len(useful) + diversity_bonus
            position_cost = 1.0 + 0.025 * max(0, len(candidate["positions"]) - 1)
            tie = hashlib.sha256(f"{seed}:{candidate['puzzle_id']}".encode()).hexdigest()
            ranked.append((coverage_score / position_cost, -len(candidate["positions"]), tie,
                           candidate))
        if not ranked:
            missing = {theme: TARGET_PER_THEME - counts[theme] for theme in deficits}
            raise ValueError(f"Unable to meet target-theme coverage: {missing}")
        chosen = max(ranked, key=lambda item: (item[0], item[1], item[2]))[3]
        selected.append(chosen)
        remaining.pop(chosen["puzzle_id"])
        for theme in chosen["themes"]:
            counts[theme] += 1
            bands_by_theme[theme].add(chosen["rating_band"])
    return sorted(selected, key=lambda item: (item["rating"], item["puzzle_id"]))


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    """Write UTF-8 CSV with stable column order and newline handling."""
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def build_annotation_dataset(database_path: Path, output_dir: Path, raw_puzzle_path: Path,
                             seed: int = 1800) -> dict[str, Any]:
    """Create puzzle inventory, editable solver-position CSV, and selection manifest."""
    if not database_path.is_file():
        raise FileNotFoundError(f"Project database not found: {database_path}")
    position_path = output_dir / "solver_position_annotations.csv"
    if position_path.exists():
        raise FileExistsError(
            f"Refusing to overwrite the editable annotation sheet: {position_path}. "
            "Move or back up the existing sheet before rebuilding."
        )
    output_dir.mkdir(parents=True, exist_ok=True)
    supplement_path = output_dir / "supplemental_raw_puzzles.csv"
    conn = sqlite3.connect(database_path)
    conn.row_factory = sqlite3.Row
    try:
        db_puzzles = conn.execute("""
            SELECT p.puzzle_id, p.fen, p.moves_uci, p.rating, p.popularity, p.plays, p.game_url,
                   s.tactic_labels_json, s.sequence_status,
                   group_concat(t.theme, ' ') AS all_themes
            FROM puzzle p JOIN puzzle_sequence s USING(puzzle_id)
            LEFT JOIN puzzle_theme t USING(puzzle_id)
            GROUP BY p.puzzle_id ORDER BY p.puzzle_id
        """).fetchall()
        positions_by_puzzle: dict[str, list[sqlite3.Row]] = defaultdict(list)
        for position in conn.execute("""
            SELECT puzzle_id, move_index, side_to_move, fen_before, uci, san, position_key
            FROM puzzle_position WHERE is_solver_decision=1 ORDER BY puzzle_id, move_index
        """):
            positions_by_puzzle[position["puzzle_id"]].append(position)
    finally:
        conn.close()

    candidates = []
    existing_ids = {row["puzzle_id"] for row in db_puzzles}
    base_counts: Counter[str] = Counter()
    for row in db_puzzles:
        if row["sequence_status"] == "invalid_sequence":
            continue
        tags = json.loads(row["tactic_labels_json"])
        for theme in tags:
            base_counts[theme] += 1
        candidate = _candidate_from_db(row, tags, positions_by_puzzle[row["puzzle_id"]])
        if candidate:
            candidates.append(candidate)

    deficits = Counter({theme: max(0, TARGET_PER_THEME - base_counts[theme])
                        for theme in TACTIC_THEMES})
    deficits = Counter({theme: deficit for theme, deficit in deficits.items() if deficit > 0})
    supplements = _read_supplement(supplement_path)
    supplement_candidates = [candidate for row in supplements
                             if (candidate := _candidate_from_supplement(row)) is not None]
    supplement_counts = Counter(theme for candidate in supplement_candidates
                                for theme in candidate["themes"])
    deficits_after_cache = Counter({theme: max(0, need - supplement_counts[theme])
                                    for theme, need in deficits.items()})
    deficits_after_cache = Counter({theme: amount for theme, amount in deficits_after_cache.items()
                                    if amount > 0})
    if deficits_after_cache:
        # A cached supplement can overlap a puzzle already in the SQLite source.
        missing_for_scan = Counter()
        for theme, amount in deficits.items():
            unique_cached = sum(candidate["puzzle_id"] not in existing_ids
                                and theme in candidate["themes"] for candidate in supplement_candidates)
            missing_for_scan[theme] = max(0, TARGET_PER_THEME - base_counts[theme] - unique_cached)
        missing_for_scan = Counter({theme: amount for theme, amount in missing_for_scan.items() if amount > 0})
        if missing_for_scan:
            supplements = _scan_raw_for_missing(raw_puzzle_path, missing_for_scan,
                                                set(existing_ids), supplement_path)
            supplement_candidates = [candidate for row in supplements
                                     if (candidate := _candidate_from_supplement(row)) is not None]
    candidates.extend(candidate for candidate in supplement_candidates
                      if candidate["puzzle_id"] not in existing_ids)

    availability = Counter(theme for candidate in candidates for theme in candidate["themes"])
    unavailable = {theme: availability[theme] for theme in TACTIC_THEMES
                   if availability[theme] < TARGET_PER_THEME}
    if unavailable:
        raise ValueError(f"Available valid puzzles cannot meet three examples per tactic: {unavailable}")
    selected = _select_puzzles(candidates, seed)

    selected_puzzle_rows = []
    annotation_rows = []
    coverage: Counter[str] = Counter()
    puzzle_ids_by_theme: dict[str, list[str]] = defaultdict(list)
    source_counts: Counter[str] = Counter()
    for candidate in selected:
        target_tags = sorted(candidate["themes"])
        source_counts[candidate["source"]] += 1
        selected_puzzle_rows.append({
            "puzzle_id": candidate["puzzle_id"], "puzzle_rating": candidate["rating"],
            "puzzle_rating_band": candidate["rating_band"], "popularity": candidate["popularity"],
            "plays": candidate["plays"], "puzzle_tactic_tags_context_only": ";".join(target_tags),
            "all_source_themes": candidate["all_themes"], "solver_position_count": len(candidate["positions"]),
            "source_record": candidate["source"], "source_game_url": candidate["game_url"],
        })
        for theme in target_tags:
            coverage[theme] += 1
            puzzle_ids_by_theme[theme].append(candidate["puzzle_id"])
        for position_number, position in enumerate(candidate["positions"], start=1):
            auto_labels, auto_rule = labels_for_position(
                target_tags, len(candidate["positions"]), position_number)
            auto_label = ";".join(auto_labels)
            annotation_rows.append({
                "puzzle_id": candidate["puzzle_id"], "puzzle_rating": candidate["rating"],
                "puzzle_rating_band": candidate["rating_band"],
                "puzzle_move_count": len(candidate["moves"].split()),
                "position_number_in_solution": position_number,
                "move_index_zero_based": position["move_index"],
                "side_to_move": position["side_to_move"],
                "fen_before_solver_move": position["fen_before"],
                "solution_move_uci": position["uci"], "solution_move_san": position["san"],
                "correct_next_move_uci": position["uci"],
                "correct_next_move_san": position["san"],
                "position_key": position["position_key"],
                "puzzle_tactic_tags_context_only": ";".join(target_tags),
                "review_status": "weak_auto_labeled" if auto_label else "pending",
                "reviewed_tactics": auto_label,
                "reviewer_notes": (
                    f"Weak puzzle-sequence auto-label ({auto_rule}); not human-verified locally."
                    if auto_label else ""
                ),
                "source_record": candidate["source"],
            })

    inventory_path = output_dir / "selected_puzzles.csv"
    _write_csv(inventory_path, ["puzzle_id", "puzzle_rating", "puzzle_rating_band", "popularity",
        "plays", "puzzle_tactic_tags_context_only", "all_source_themes", "solver_position_count",
        "source_record", "source_game_url"], selected_puzzle_rows)
    _write_csv(position_path, ["puzzle_id", "puzzle_rating", "puzzle_rating_band",
        "puzzle_move_count",
        "position_number_in_solution", "move_index_zero_based", "side_to_move",
        "fen_before_solver_move", "solution_move_uci", "solution_move_san",
        "correct_next_move_uci", "correct_next_move_san", "position_key",
        "puzzle_tactic_tags_context_only", "review_status", "reviewed_tactics", "reviewer_notes",
        "source_record"], annotation_rows)
    summary_rows = [{"tactic": theme, "selected_puzzle_count": coverage[theme],
                     "minimum_required": TARGET_PER_THEME,
                     "puzzle_ids": ";".join(sorted(puzzle_ids_by_theme[theme]))}
                    for theme in sorted(TACTIC_THEMES)]
    summary_path = output_dir / "tactic_coverage.csv"
    _write_csv(summary_path, ["tactic", "selected_puzzle_count", "minimum_required", "puzzle_ids"],
               summary_rows)

    source_manifest_path = database_path.parent / "provenance_manifest.json"
    source_summary = {}
    if source_manifest_path.is_file():
        source_manifest = json.loads(source_manifest_path.read_text(encoding="utf-8"))
        source_summary = {"puzzle_source_records": [source for source in source_manifest.get("sources", [])
                              if "puzzle" in source.get("path", "").lower()]}
    artifacts = [inventory_path, position_path, summary_path]
    if supplement_path.exists():
        artifacts.append(supplement_path)
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "seed": seed, "minimum_puzzles_per_tactic": TARGET_PER_THEME,
        "target_tactic_count": len(TACTIC_THEMES),
        "selected_puzzle_count": len(selected), "solver_position_count": len(annotation_rows),
        "single_tactic_puzzle_count": sum(len(candidate["themes"]) == 1 for candidate in selected),
        "weak_auto_labeled_position_count": sum(row["review_status"] == "weak_auto_labeled"
                                                 for row in annotation_rows),
        "annotation_progress": {"review_status_counts": dict(sorted(Counter(
            row["review_status"] for row in annotation_rows).items())),
            "total_positions": len(annotation_rows)},
        "selected_puzzles_by_source": dict(source_counts),
        "selected_puzzles_by_rating_band": dict(sorted(Counter(
            row["puzzle_rating_band"] for row in selected_puzzle_rows).items())),
        "tactic_coverage": {theme: coverage[theme] for theme in sorted(TACTIC_THEMES)},
        "all_tactics_meet_minimum": all(coverage[theme] >= TARGET_PER_THEME for theme in TACTIC_THEMES),
        "supplemental_raw_puzzle_count": len(supplements),
        "supplemental_source_path": str(raw_puzzle_path) if supplements else None,
        "source_provenance": source_summary,
        "annotation_semantics": {
            "unit": "one row per solver-decision position before the listed solution move",
            "position_fen": "after the opponent setup move and before the solver move",
            "editable_fields": {"review_status": ["pending", "weak_auto_labeled", "reviewed", "no_supported_tactic", "uncertain"],
                                "reviewed_tactics": "semicolon-separated target labels; multiple labels allowed"},
            "single_tactic_puzzle_policy": "when a selected puzzle has exactly one target tactic tag, copy that weak puzzle tag to every solver position and mark weak_auto_labeled",
            "single_position_all_tags_policy": "when a selected puzzle has exactly one solver position, copy all of its target tactic tags to that position; keep it reviewed only if existing reviewed labels already match all tags, otherwise mark it weak_auto_labeled; this takes precedence over other propagation policies",
            "mate_only_puzzle_policy": "when every target tag in a puzzle is a mate-pattern tag, assign all of those tags to every solver position and mark generated rows weak_auto_labeled; preserve reviewed rows only when their labels already match",
            "two_position_sacrifice_mate_policy": "when a selected puzzle has exactly two solver positions, a sacrifice tag, and one or more mate-pattern tags, assign all mate-pattern tags to both positions and also assign sacrifice to position 1; mark these as weak_auto_labeled",
            "two_position_attraction_sacrifice_mate_policy": "when a selected puzzle has exactly two solver positions and exactly three target tags: attraction, sacrifice, and one mate-pattern tag, assign all three tags to position 1 and only the mate-pattern tag to position 2; this specific policy overrides the broader sacrifice-plus-mate policy",
            "puzzle_tactic_tags_context_only": "source puzzle labels; single-position all-tags, mate-only, single-tag, and documented two-position sacrifice-plus-mate policies copy tags weakly to positions, while other multi-tag puzzle labels remain context only",
            "source_solution_move": "included as context for the position annotation; it is not an independent best-move claim",
            "puzzle_move_count": "number of UCI moves in the complete puzzle line, including the opponent setup move and all subsequent solver/opponent moves",
        },
        "artifacts": {path.name: {"path": str(path), "sha256": _sha256(path), "bytes": path.stat().st_size}
                      for path in artifacts},
    }
    manifest_path = output_dir / "annotation_manifest.json"
    manifest_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    guide_path = output_dir / "ANNOTATION_GUIDE.md"
    guide_path.write_text(_guide_text(report), encoding="utf-8")
    return report


def _guide_text(report: dict[str, Any]) -> str:
    """Return concise annotation instructions for spreadsheet users."""
    return f"""# Solver-position tactic annotation

This packet contains **{report['selected_puzzle_count']} puzzles** and **{report['solver_position_count']} solver positions**. Every one of the 41 target tactics appears in at least three selected puzzles. For any puzzle with exactly one solver position, all its target tactic tags are copied to that position and marked `weak_auto_labeled`. If every tag in a puzzle is a mate pattern, all those tags are copied to every position. For puzzles with exactly one tactic tag, that tag is copied to every solver position. For two-position puzzles tagged with `sacrifice` and one or more mate patterns, mate-pattern tags are copied to both positions and `sacrifice` is added to position 1. A specific case with exactly three tags, `attraction`, `sacrifice`, and one mate pattern, assigns all three to position 1 and only the mate pattern to position 2. These sequence-derived labels are weak and not human-verified locally. The editable file is `solver_position_annotations.csv`; use `selected_puzzles.csv` for the puzzle-level index and `tactic_coverage.csv` to find examples for each label.

## Fill in the annotation sheet

Open `solver_position_annotations.csv` in Excel, LibreOffice Calc, or another spreadsheet editor. Each row is one position immediately before the solver's listed solution move. The FEN already reflects the opponent's setup move.

Each row includes `puzzle_move_count`, the number of UCI moves in the complete puzzle line including the setup move, plus `correct_next_move_san` and `correct_next_move_uci`. This is the puzzle's solver move immediately following the displayed position; it is the operational puzzle answer for annotation context, not proof that the move is objectively best in another position.

You can annotate interactively in a terminal from the project root with `python src\\annotate_positions.py`. It draws Unicode chess-piece symbols, shows all puzzle tactic tags by default, lists the complete puzzle-line move count (including the setup move), validates labels, and saves each response immediately. Use `--include-auto-labeled` to review or correct weak auto-labels.

- Leave `review_status` as `pending` until you review the row. A `weak_auto_labeled` row contains labels propagated by a documented puzzle-sequence policy; it is not human-verified locally.
- If one or more tactics apply to this exact position and move, set `review_status` to `reviewed` and enter the exact label names in `reviewed_tactics`, separated by semicolons (for example, `fork;pin`).
- To review or correct a weak auto-label, run `python src\\annotate_positions.py --include-auto-labeled`.
- If no supported tactic applies, set `review_status` to `no_supported_tactic` and leave `reviewed_tactics` blank.
- If the position is unclear, set `review_status` to `uncertain` and describe why in `reviewer_notes`.
- Do not change puzzle IDs, move indices, FENs, or source fields. `puzzle_tactic_tags_context_only` repeats source tags. The single-position all-tags, mate-only, single-tag, and two-position sacrifice-plus-mate propagation rules are documented in `annotation_manifest.json`; other multi-tactic puzzles remain context only.

The annotation vocabulary is the 41 tactic names in `docs/data_dictionary.md` under the motif and mate-pattern glossary. Multiple labels per position are allowed. Keep labels lowercase/camelCase exactly as shown there.

## Selected sample

The set was selected from the current frozen puzzle sample plus {report['supplemental_raw_puzzle_count']} valid puzzle records from the local raw Lichess archive. Selection is limited to puzzle ratings 1200–1999, popularity at least 80, and at least 10 plays. Puzzle rating is difficulty, not player rating. Source puzzle labels are only hints for selecting a diverse packet; the position-level annotation is yours to review.

The position FEN can be copied into a chess analysis board to inspect the diagram. The listed SAN/UCI move is the source solution move for context.

`annotation_manifest.json` records selection coverage, source provenance, and checksums. Keep a copy of the completed annotation CSV before regenerating this packet; the builder refuses to overwrite an existing annotation sheet.
"""


def main() -> None:
    """Parse CLI arguments and build the annotation packet."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path("data/processed/project.sqlite"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/annotation"))
    parser.add_argument("--raw-puzzles", type=Path,
                        default=Path(r"D:\chess_data\raw\lichess_db_puzzle.csv.zst"))
    parser.add_argument("--seed", type=int, default=1800)
    args = parser.parse_args()
    report = build_annotation_dataset(args.database, args.output_dir, args.raw_puzzles, args.seed)
    print(json.dumps({"puzzles": report["selected_puzzle_count"],
                      "solver_positions": report["solver_position_count"],
                      "all_tactics_have_three_examples": report["all_tactics_meet_minimum"],
                      "supplemental_puzzles": report["supplemental_raw_puzzle_count"]}, indent=2))


if __name__ == "__main__":
    main()
