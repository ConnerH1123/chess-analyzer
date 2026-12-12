"""Apply documented weak annotation rules to every puzzle in project.sqlite."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from .annotation_autofill import labels_for_position
except ImportError:
    from annotation_autofill import labels_for_position


POSITION_FIELDS = [
    "puzzle_id", "puzzle_rating", "puzzle_rating_band", "puzzle_move_count",
    "position_number_in_solution", "move_index_zero_based", "side_to_move",
    "fen_before_solver_move", "correct_next_move_uci", "correct_next_move_san",
    "puzzle_tactic_tags_context_only", "review_status", "reviewed_tactics",
    "auto_fill_rule",
]
COVERAGE_FIELDS = [
    "tactic", "distinct_positions", "distinct_puzzles",
    "at_least_two_positions", "at_least_two_puzzles",
]


def _sha256(path: Path) -> str:
    """Return a file's SHA-256 digest."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_csv(path: Path, fields: list[str], rows: list[dict[str, Any]]) -> None:
    """Write a deterministic UTF-8 CSV artifact."""
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def apply_database_autofill(database_path: Path, output_dir: Path) -> dict[str, Any]:
    """Generate pre-tagged solver positions and per-tactic support counts.

    Auto-filled labels are weak puzzle-sequence labels, not position-level
    human review. The SQLite input is read only and remains unchanged.

    Args:
        database_path: Processed project SQLite database.
        output_dir: Directory for generated CSV and JSON artifacts.

    Returns:
        Summary information written to the generated manifest.

    Raises:
        FileNotFoundError: If the SQLite database is missing.
        ValueError: If required database tables or fields are unavailable.
    """
    if not database_path.is_file():
        raise FileNotFoundError(f"Project database not found: {database_path}")

    output_dir.mkdir(parents=True, exist_ok=True)
    positions_path = output_dir / "database_autofill_positions.csv"
    coverage_path = output_dir / "database_autofill_coverage.csv"
    manifest_path = output_dir / "database_autofill_manifest.json"

    try:
        connection = sqlite3.connect(f"file:{database_path.resolve().as_posix()}?mode=ro", uri=True)
        connection.row_factory = sqlite3.Row
        puzzles = connection.execute("""
            SELECT p.puzzle_id, p.rating, p.moves_uci, s.puzzle_rating_band,
                   s.tactic_labels_json, s.sequence_status
            FROM puzzle p JOIN puzzle_sequence s USING (puzzle_id)
            ORDER BY p.puzzle_id
        """).fetchall()
        positions_by_puzzle: dict[str, list[sqlite3.Row]] = defaultdict(list)
        for position in connection.execute("""
            SELECT puzzle_id, move_index, side_to_move, fen_before, uci, san
            FROM puzzle_position
            WHERE is_solver_decision = 1
            ORDER BY puzzle_id, move_index
        """):
            positions_by_puzzle[position["puzzle_id"]].append(position)
        source_position_count = connection.execute(
            "SELECT count(*) FROM puzzle_position WHERE is_solver_decision = 1"
        ).fetchone()[0]
        connection.close()
    except sqlite3.Error as exc:
        raise ValueError(f"Could not read puzzle sequence tables in {database_path}: {exc}") from exc

    target_tags = sorted({
        tag for puzzle in puzzles for tag in json.loads(puzzle["tactic_labels_json"])
    })
    rows: list[dict[str, Any]] = []
    tag_positions: dict[str, set[tuple[str, int]]] = defaultdict(set)
    tag_puzzles: dict[str, set[str]] = defaultdict(set)
    rule_puzzle_counts: Counter[str] = Counter()
    skipped_empty_tags = 0
    skipped_no_positions = 0
    applicable_puzzles = 0

    for puzzle in puzzles:
        tags = tuple(sorted(set(json.loads(puzzle["tactic_labels_json"]))))
        positions = positions_by_puzzle[puzzle["puzzle_id"]]
        if not tags:
            skipped_empty_tags += 1
            continue
        if not positions:
            skipped_no_positions += 1
            continue

        puzzle_rows: list[dict[str, Any]] = []
        applied_rule: str | None = None
        move_count = len(puzzle["moves_uci"].split())
        for position_number, position in enumerate(positions, start=1):
            labels, rule = labels_for_position(tags, len(positions), position_number)
            if not labels or rule is None:
                continue
            if applied_rule is not None and applied_rule != rule:
                raise ValueError(f"Inconsistent auto-fill rule for puzzle {puzzle['puzzle_id']}")
            applied_rule = rule
            puzzle_rows.append({
                "puzzle_id": puzzle["puzzle_id"],
                "puzzle_rating": puzzle["rating"],
                "puzzle_rating_band": puzzle["puzzle_rating_band"],
                "puzzle_move_count": move_count,
                "position_number_in_solution": position_number,
                "move_index_zero_based": position["move_index"],
                "side_to_move": position["side_to_move"],
                "fen_before_solver_move": position["fen_before"],
                "correct_next_move_uci": position["uci"],
                "correct_next_move_san": position["san"],
                "puzzle_tactic_tags_context_only": ";".join(tags),
                "review_status": "weak_auto_labeled",
                "reviewed_tactics": ";".join(labels),
                "auto_fill_rule": rule,
            })
            for tag in labels:
                tag_positions[tag].add((puzzle["puzzle_id"], position["move_index"]))
                tag_puzzles[tag].add(puzzle["puzzle_id"])
        if puzzle_rows:
            applicable_puzzles += 1
            rule_puzzle_counts[applied_rule or "unknown"] += 1
            rows.extend(puzzle_rows)

    coverage_rows = [{
        "tactic": tag,
        "distinct_positions": len(tag_positions[tag]),
        "distinct_puzzles": len(tag_puzzles[tag]),
        "at_least_two_positions": len(tag_positions[tag]) >= 2,
        "at_least_two_puzzles": len(tag_puzzles[tag]) >= 2,
    } for tag in target_tags]

    _write_csv(positions_path, POSITION_FIELDS, rows)
    _write_csv(coverage_path, COVERAGE_FIELDS, coverage_rows)
    database_bytes = database_path.stat().st_size
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_database": {
            "path": str(database_path),
            "bytes": database_bytes,
            "sha256": _sha256(database_path),
            "scope_note": "The project SQLite database contains the processed 8,000-puzzle sample, not the full public Lichess puzzle archive.",
        },
        "semantics": {
            "position_labels": "Weak labels generated by the documented puzzle-sequence propagation rules; not locally human-verified.",
            "support_measure": "Distinct solver-decision positions, with distinct puzzle counts also reported to expose clustered support.",
            "minimum_requested_support": 2,
            "rules": {
                "single_position_all_tags": "All target tags on a puzzle with one solver position are assigned to that position.",
                "mate_only_all_positions": "If every target tag is a mate pattern, every such tag is assigned to every solver position.",
                "single_tag_all_positions": "One target tag is assigned to every solver position.",
                "attraction_sacrifice_mate_two_positions": "For exactly attraction, sacrifice, and one mate pattern across two positions, all three are assigned to position 1 and only the mate pattern to position 2.",
                "sacrifice_mate_two_positions": "For other two-position puzzles with sacrifice and at least one mate pattern, all mate patterns are assigned to both positions and sacrifice to position 1.",
            },
        },
        "database_counts": {
            "puzzles_with_sequences": len(puzzles),
            "solver_decision_positions": source_position_count,
            "target_tactic_types": len(target_tags),
            "puzzles_without_target_tags": skipped_empty_tags,
            "puzzles_without_solver_positions": skipped_no_positions,
            "puzzles_with_auto_fill": applicable_puzzles,
            "pretagged_positions": len(rows),
            "auto_fill_puzzles_by_rule": dict(sorted(rule_puzzle_counts.items())),
        },
        "support_summary": {
            "tags_with_at_least_two_positions": sum(row["at_least_two_positions"] for row in coverage_rows),
            "tags_below_two_positions": [row["tactic"] for row in coverage_rows if not row["at_least_two_positions"]],
            "tags_with_at_least_two_puzzles": sum(row["at_least_two_puzzles"] for row in coverage_rows),
            "tags_below_two_puzzles": [row["tactic"] for row in coverage_rows if not row["at_least_two_puzzles"]],
        },
        "artifacts": {},
    }
    for artifact in (positions_path, coverage_path):
        report["artifacts"][artifact.name] = {
            "path": str(artifact), "bytes": artifact.stat().st_size, "sha256": _sha256(artifact)
        }
    manifest_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> None:
    """Run the database-wide annotation propagation report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path("data/processed/project.sqlite"),
                        help="Processed project SQLite database")
    parser.add_argument("--output-dir", type=Path,
                        default=Path("data/annotation/database_autofill"),
                        help="Directory for generated weak-label and coverage artifacts")
    args = parser.parse_args()
    report = apply_database_autofill(args.database, args.output_dir)
    print(json.dumps({
        "puzzles_with_auto_fill": report["database_counts"]["puzzles_with_auto_fill"],
        "pretagged_positions": report["database_counts"]["pretagged_positions"],
        "target_tactic_types": report["database_counts"]["target_tactic_types"],
        "tags_with_at_least_two_positions": report["support_summary"]["tags_with_at_least_two_positions"],
        "tags_below_two_positions": report["support_summary"]["tags_below_two_positions"],
        "tags_with_at_least_two_puzzles": report["support_summary"]["tags_with_at_least_two_puzzles"],
        "tags_below_two_puzzles": report["support_summary"]["tags_below_two_puzzles"],
        "output_dir": str(args.output_dir),
    }, indent=2))


if __name__ == "__main__":
    main()
