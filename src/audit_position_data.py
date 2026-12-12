"""Audit puzzle position sequences and assign deterministic grouped partitions."""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from .puzzle_positions import POSITION_SCHEMA_VERSION, TACTIC_THEMES
except ImportError:  # Supports direct execution as `python src/audit_position_data.py`.
    from puzzle_positions import POSITION_SCHEMA_VERSION, TACTIC_THEMES


def _stable_tie(seed: int, group_id: str) -> str:
    """Return a repeatable tie-break key independent of Python hash randomization."""
    return hashlib.sha256(f"{seed}:{group_id}".encode("utf-8")).hexdigest()


class _DisjointSet:
    """Union-find for puzzle leakage groups."""

    def __init__(self, items: list[str]) -> None:
        self.parent = {item: item for item in items}
        self.rank = {item: 0 for item in items}

    def find(self, item: str) -> str:
        parent = self.parent[item]
        if parent != item:
            self.parent[item] = self.find(parent)
        return self.parent[item]

    def union(self, left: str, right: str) -> None:
        left_root, right_root = self.find(left), self.find(right)
        if left_root == right_root:
            return
        if self.rank[left_root] < self.rank[right_root]:
            left_root, right_root = right_root, left_root
        self.parent[right_root] = left_root
        if self.rank[left_root] == self.rank[right_root]:
            self.rank[left_root] += 1


def _make_groups(conn: sqlite3.Connection) -> tuple[dict[str, dict[str, Any]], dict[str, str], dict[str, set[str]]]:
    """Union puzzles sharing a source game or a tactical-position key."""
    sequences = conn.execute(
        "SELECT puzzle_id, source_game_key, puzzle_rating_band, tactic_labels_json, "
        "tactic_label_count, solver_position_count, empty_tactic_set, "
        "target_count_exceeds_solver_positions, exact_set_eligible, sequence_status "
        "FROM puzzle_sequence ORDER BY puzzle_id"
    ).fetchall()
    puzzle_ids = [row[0] for row in sequences]
    dsu = _DisjointSet(puzzle_ids)
    puzzles_by_game: dict[str, list[str]] = defaultdict(list)
    puzzles_by_position: dict[str, list[str]] = defaultdict(list)
    for row in sequences:
        puzzle_id, game_key = row[0], row[1]
        if game_key:
            puzzles_by_game[game_key].append(puzzle_id)
    for position_key, puzzle_id in conn.execute(
        "SELECT DISTINCT position_key, puzzle_id FROM puzzle_position "
        "ORDER BY position_key, puzzle_id"
    ):
        puzzles_by_position[position_key].append(puzzle_id)

    for puzzle_group in puzzles_by_game.values():
        anchor = puzzle_group[0]
        for puzzle_id in puzzle_group[1:]:
            dsu.union(anchor, puzzle_id)
    for puzzle_group in puzzles_by_position.values():
        if len(puzzle_group) < 2:
            continue
        anchor = puzzle_group[0]
        for puzzle_id in puzzle_group[1:]:
            dsu.union(anchor, puzzle_id)

    members_by_root: dict[str, list[str]] = defaultdict(list)
    for puzzle_id in puzzle_ids:
        members_by_root[dsu.find(puzzle_id)].append(puzzle_id)
    puzzle_to_group: dict[str, str] = {}
    groups: dict[str, dict[str, Any]] = {}
    row_by_puzzle = {row[0]: row for row in sequences}
    for members in members_by_root.values():
        members.sort()
        group_id = "grp_" + hashlib.sha256("\n".join(members).encode("utf-8")).hexdigest()[:16]
        for puzzle_id in members:
            puzzle_to_group[puzzle_id] = group_id
        group_rows = [row_by_puzzle[puzzle_id] for puzzle_id in members]
        band_counts = Counter(row[2] for row in group_rows)
        label_set = {
            label for row in group_rows for label in json.loads(row[3])
        }
        groups[group_id] = {
            "puzzles": members,
            "band_counts": dict(band_counts),
            "labels": label_set,
            "source_game_keys": {
                row[1] for row in group_rows if row[1]
            },
            "has_shared_game": False,
            "has_shared_position": False,
        }
    for puzzle_group in puzzles_by_game.values():
        if len(set(puzzle_group)) > 1:
            groups[puzzle_to_group[puzzle_group[0]]]["has_shared_game"] = True
    for ids in puzzles_by_position.values():
        if len(set(ids)) > 1:
            group_id = puzzle_to_group[ids[0]]
            groups[group_id]["has_shared_position"] = True
    return groups, puzzle_to_group, {key: set(values) for key, values in puzzles_by_position.items()}


def _group_reasons(groups: dict[str, dict[str, Any]]) -> dict[str, set[str]]:
    """Describe the linkage type that created each component."""
    reasons = {group_id: set() for group_id in groups}
    for group_id, group in groups.items():
        if group["has_shared_game"]:
            reasons[group_id].add("shared_source_game")
        if group["has_shared_position"]:
            reasons[group_id].add("shared_tactical_position")
        if not reasons[group_id]:
            reasons[group_id].add("single_puzzle_group")
    return reasons


def _split_groups(groups: dict[str, dict[str, Any]], puzzle_to_group: dict[str, str],
                  seed: int, heldout_fraction: float) -> dict[str, str]:
    """Assign indivisible groups while covering observed labels in training.

    Every observed target label is represented in training. Labels supported by
    more than one group are preferentially represented in heldout as well. A
    deterministic greedy heuristic accepts further groups when they reduce
    normalized per-band heldout-count deviation; it is not a global optimizer.
    """
    label_groups: dict[str, set[str]] = defaultdict(set)
    band_totals: Counter[str] = Counter()
    for group_id, group in groups.items():
        for label in group["labels"]:
            label_groups[label].add(group_id)
        band_totals.update(group["band_counts"])

    training: set[str] = set()
    for label, supported_groups in label_groups.items():
        if len(supported_groups) == 1:
            training.update(supported_groups)

    # Greedy set cover for any label not already represented in training.
    all_labels = set(label_groups)
    while True:
        covered = {label for group_id in training for label in groups[group_id]["labels"]}
        missing = all_labels - covered
        if not missing:
            break
        candidates = [group_id for group_id in groups if group_id not in training]
        if not candidates:
            break
        selected = max(
            candidates,
            key=lambda group_id: (
                len(groups[group_id]["labels"] & missing),
                -len(groups[group_id]["puzzles"]),
                _stable_tie(seed, group_id),
            ),
        )
        training.add(selected)

    labels_in_training = {label for group_id in training for label in groups[group_id]["labels"]}
    candidates = set(groups) - training
    heldout: set[str] = set()
    heldout_labels_needed = {
        label for label, supported_groups in label_groups.items()
        if len(supported_groups) > 1
    }

    # Prefer at least one heldout component for each label with more than one
    # independent group, without ever moving its only training support out.
    while heldout_labels_needed:
        uncovered = heldout_labels_needed - {
            label for group_id in heldout for label in groups[group_id]["labels"]
        }
        if not uncovered:
            break
        candidate_ids = [
            group_id for group_id in candidates
            if groups[group_id]["labels"] & uncovered
            and groups[group_id]["labels"] <= labels_in_training
        ]
        if not candidate_ids:
            break
        selected = max(
            candidate_ids,
            key=lambda group_id: (
                len(groups[group_id]["labels"] & uncovered),
                -len(groups[group_id]["puzzles"]),
                _stable_tie(seed, group_id),
            ),
        )
        heldout.add(selected)
        candidates.remove(selected)

    bands = sorted(band_totals)
    targets = {band: band_totals[band] * heldout_fraction for band in bands}

    heldout_band_counts: Counter[str] = Counter()
    for group_id in heldout:
        heldout_band_counts.update(groups[group_id]["band_counts"])

    def deviation(counts: Counter[str]) -> float:
        return sum(
            ((counts[band] - targets[band]) / max(targets[band], 1.0)) ** 2
            for band in bands
        )

    # Visit compact, single-band groups first. For the common one-puzzle group,
    # this reaches the exact band targets in one pass; cross-band groups are
    # considered afterward and accepted only when they improve total balance.
    current_deviation = deviation(heldout_band_counts)
    candidate_order = sorted(
        candidates,
        key=lambda group_id: (
            len(groups[group_id]["band_counts"]) > 1,
            max(groups[group_id]["band_counts"].values(), default=0),
            len(groups[group_id]["puzzles"]),
            tuple(sorted(groups[group_id]["band_counts"])),
            _stable_tie(seed, group_id),
        ),
    )
    for group_id in candidate_order:
        trial_deviation = current_deviation
        for band, increment in groups[group_id]["band_counts"].items():
            target = max(targets[band], 1.0)
            before = (heldout_band_counts[band] - targets[band]) / target
            after = (heldout_band_counts[band] + increment - targets[band]) / target
            trial_deviation += after * after - before * before
        if trial_deviation < current_deviation:
            heldout.add(group_id)
            heldout_band_counts.update(groups[group_id]["band_counts"])
            current_deviation = trial_deviation

    return {group_id: ("heldout" if group_id in heldout else "train") for group_id in groups}


def _partition_stats(groups: dict[str, dict[str, Any]], puzzle_to_group: dict[str, str],
                     partitions: dict[str, str], sequence_rows: list[tuple]) -> dict[str, Any]:
    """Summarize puzzle, band, and tactic support by partition."""
    band_stats: dict[str, dict[str, int | float]] = defaultdict(lambda: {
        "total": 0, "train": 0, "heldout": 0,
    })
    label_stats: dict[str, dict[str, Any]] = {
        label: {"puzzles": 0, "groups": 0, "train_puzzles": 0,
                "heldout_puzzles": 0, "train_groups": 0, "heldout_groups": 0}
        for label in sorted(TACTIC_THEMES)
    }
    seen_label_puzzles: dict[str, set[str]] = defaultdict(set)
    seen_label_groups: dict[str, set[str]] = defaultdict(set)
    train_label_puzzles: dict[str, set[str]] = defaultdict(set)
    heldout_label_puzzles: dict[str, set[str]] = defaultdict(set)
    exact_eligible = Counter()
    empty_targets = Counter()
    ineligible_exact = Counter()

    for row in sequence_rows:
        puzzle_id, band, labels_json, is_exact, is_empty, status = row
        partition = partitions[puzzle_to_group[puzzle_id]]
        band_stats[band]["total"] += 1
        band_stats[band][partition] += 1
        if is_exact:
            exact_eligible[partition] += 1
        if is_empty:
            empty_targets[partition] += 1
        if not is_exact and not is_empty:
            ineligible_exact[partition] += 1
        for label in json.loads(labels_json):
            seen_label_puzzles[label].add(puzzle_id)
            seen_label_groups[label].add(puzzle_to_group[puzzle_id])
            if partition == "train":
                train_label_puzzles[label].add(puzzle_id)
            else:
                heldout_label_puzzles[label].add(puzzle_id)

    for label in label_stats:
        train_groups = {
            group_id for group_id, group in groups.items()
            if label in group["labels"] and partitions[group_id] == "train"
        }
        heldout_groups = {
            group_id for group_id, group in groups.items()
            if label in group["labels"] and partitions[group_id] == "heldout"
        }
        label_stats[label] = {
            "puzzles": len(seen_label_puzzles[label]),
            "groups": len(seen_label_groups[label]),
            "train_puzzles": len(train_label_puzzles[label]),
            "heldout_puzzles": len(heldout_label_puzzles[label]),
            "train_groups": len(train_groups),
            "heldout_groups": len(heldout_groups),
            "present_in_training": bool(train_groups),
            "heldout_unseen_in_training": bool(heldout_groups) and not bool(train_groups),
            "heldout_evaluable": bool(heldout_groups) and bool(train_groups),
        }
    return {
        "by_puzzle_rating_band": {
            band: {
                **values,
                "heldout_fraction": (values["heldout"] / values["total"] if values["total"] else None),
            }
            for band, values in sorted(band_stats.items())
        },
        "by_partition": {
            part: {
                "puzzles_exact_set_eligible": exact_eligible[part],
                "puzzles_empty_tactic_set": empty_targets[part],
                "puzzles_not_exact_set_evaluable": ineligible_exact[part],
            }
            for part in ("train", "heldout")
        },
        "by_tactic": label_stats,
    }


def _write_split_table(conn: sqlite3.Connection, puzzle_to_group: dict[str, str],
                       partitions: dict[str, str], reasons: dict[str, set[str]],
                       seed: int, heldout_fraction: float) -> None:
    """Persist one deterministic partition assignment per puzzle."""
    conn.execute("DROP TABLE IF EXISTS puzzle_split")
    conn.execute("""CREATE TABLE puzzle_split (
            puzzle_id TEXT PRIMARY KEY REFERENCES puzzle(puzzle_id),
            group_id TEXT NOT NULL,
            partition TEXT NOT NULL CHECK (partition IN ('train', 'heldout')),
            puzzle_rating_band TEXT NOT NULL,
            group_reasons_json TEXT NOT NULL,
            assignment_seed INTEGER NOT NULL,
            heldout_fraction REAL NOT NULL
        )""")
    conn.execute("CREATE INDEX puzzle_split_group_idx ON puzzle_split(group_id)")
    conn.execute("CREATE INDEX puzzle_split_partition_band_idx ON puzzle_split(partition, puzzle_rating_band)")
    sequence_rows = conn.execute(
        "SELECT puzzle_id, puzzle_rating_band FROM puzzle_sequence ORDER BY puzzle_id"
    ).fetchall()
    conn.executemany(
        "INSERT INTO puzzle_split VALUES (?,?,?,?,?,?,?)",
        [
            (puzzle_id, puzzle_to_group[puzzle_id], partitions[puzzle_to_group[puzzle_id]],
             band, json.dumps(sorted(reasons[puzzle_to_group[puzzle_id]])),
             seed, heldout_fraction)
            for puzzle_id, band in sequence_rows
        ],
    )


def audit_and_split(database_path: Path, manifest_path: Path, output_dir: Path,
                    seed: int = 1800, heldout_fraction: float = 0.2) -> dict[str, Any]:
    """Audit sequence coverage, assign grouped partitions, and write reports."""
    if not database_path.is_file():
        raise FileNotFoundError(f"Project database not found: {database_path}")
    if not 0.0 < heldout_fraction < 1.0:
        raise ValueError("heldout_fraction must be greater than zero and less than one")

    conn = sqlite3.connect(database_path)
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        required = {"puzzle", "puzzle_sequence", "puzzle_position"}
        existing = {row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if not required.issubset(existing):
            raise ValueError("Run Phase 2 position construction before the Phase 3 audit")

        groups, puzzle_to_group, _ = _make_groups(conn)
        reasons = _group_reasons(groups)
        partitions = _split_groups(groups, puzzle_to_group, seed, heldout_fraction)
        sequence_rows = conn.execute(
            "SELECT puzzle_id, puzzle_rating_band, tactic_labels_json, exact_set_eligible, "
            "empty_tactic_set, sequence_status FROM puzzle_sequence ORDER BY puzzle_id"
        ).fetchall()
        split_rows = [tuple(row) for row in sequence_rows]
        stats = _partition_stats(groups, puzzle_to_group, partitions, split_rows)

        all_puzzles = len(sequence_rows)
        train_puzzles = sum(len(group["puzzles"]) for group_id, group in groups.items()
                            if partitions[group_id] == "train")
        heldout_puzzles = all_puzzles - train_puzzles
        observed_labels = {
            label for group in groups.values() for label in group["labels"]
        }
        target_labels_missing = sorted(TACTIC_THEMES - observed_labels)
        unseen_heldout_labels = sorted(
            label for label, data in stats["by_tactic"].items()
            if data["heldout_unseen_in_training"]
        )
        train_missing_labels = sorted(
            label for label, data in stats["by_tactic"].items()
            if data["puzzles"] > 0 and not data["present_in_training"]
        )

        conn.execute("BEGIN")
        _write_split_table(conn, puzzle_to_group, partitions, reasons, seed, heldout_fraction)
        if conn.execute("PRAGMA foreign_key_check").fetchall():
            raise sqlite3.IntegrityError("Foreign-key check failed after writing puzzle_split")
        conn.commit()

        group_sizes = sorted((len(group["puzzles"]) for group in groups.values()), reverse=True)
        shared_game_groups = sum("shared_source_game" in why for why in reasons.values())
        shared_position_groups = sum("shared_tactical_position" in why for why in reasons.values())
        report = {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "schema_version": POSITION_SCHEMA_VERSION,
            "database": str(database_path),
            "split": {
                "seed": seed,
                "heldout_fraction_target": heldout_fraction,
                "grouping_rule": [
                    "all rows for a puzzle stay together",
                    "puzzles sharing normalized source_game_key are unioned",
                    "puzzles sharing position_key are unioned",
                ],
                "assignment_rule": "deterministic greedy group allocation; target-label groups are present in training; heldout label coverage is preferred where independent groups permit; additional groups are accepted when they reduce normalized per-band heldout-count deviation; not guaranteed globally optimal",
                "train_puzzles": train_puzzles,
                "heldout_puzzles": heldout_puzzles,
                "heldout_unseen_tactic_labels": unseen_heldout_labels,
                "tactic_labels_missing_from_training": train_missing_labels,
                "tactic_labels_absent_from_sample": target_labels_missing,
            },
            "grouping": {
                "groups": len(groups),
                "largest_group_puzzles": max(group_sizes, default=0),
                "median_group_puzzles": (group_sizes[len(group_sizes) // 2] if group_sizes else 0),
                "groups_linked_by_source_game": shared_game_groups,
                "groups_linked_by_duplicate_position": shared_position_groups,
            },
            "sequence_coverage": {
                "puzzles": all_puzzles,
                "position_states": conn.execute("SELECT count(*) FROM puzzle_position").fetchone()[0],
                "solver_positions": conn.execute("SELECT count(*) FROM puzzle_position WHERE is_solver_decision=1").fetchone()[0],
                "weak_tactic_links": conn.execute("SELECT count(*) FROM puzzle_position_tactic").fetchone()[0],
                "sequence_errors": conn.execute("SELECT count(*) FROM puzzle_sequence_error").fetchone()[0],
                "empty_tactic_set": conn.execute("SELECT count(*) FROM puzzle_sequence WHERE empty_tactic_set=1").fetchone()[0],
                "target_count_exceeds_solver_positions": conn.execute("SELECT count(*) FROM puzzle_sequence WHERE target_count_exceeds_solver_positions=1").fetchone()[0],
                "exact_set_eligible": conn.execute("SELECT count(*) FROM puzzle_sequence WHERE exact_set_eligible=1").fetchone()[0],
            },
            "partition_stats": stats,
            "limitations": [
                "Tactic targets remain puzzle-level weak supervision, not verified local position labels.",
                "Labels with support in only one indivisible group are kept in training and have no held-out estimate.",
                "Exact 80/20 proportions can deviate because related puzzles are not split across partitions.",
                "The deterministic greedy allocation is a heuristic and is not guaranteed to find a globally optimal per-band balance.",
                "The source-game grouping key is normalized from GameUrl; it is a grouping aid, not proof of game identity.",
            ],
        }
        output_dir.mkdir(parents=True, exist_ok=True)
        json_path = output_dir / "position_sequence_audit.json"
        markdown_path = output_dir / "position_sequence_audit.md"
        json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        markdown_path.write_text(_render_markdown(report), encoding="utf-8")

        if manifest_path.is_file():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        else:
            manifest = {}
        manifest.setdefault("outputs", {}).update({
            "puzzle_split": str(database_path),
            "position_sequence_audit_json": str(json_path),
            "position_sequence_audit_markdown": str(markdown_path),
        })
        manifest.setdefault("counts", {}).update({
            "puzzle_split_groups": len(groups),
            "puzzles_train": train_puzzles,
            "puzzles_heldout": heldout_puzzles,
            "tactic_labels_absent_from_sample": len(target_labels_missing),
            "tactic_labels_missing_from_training": len(train_missing_labels),
            "heldout_tactic_labels_unseen_in_training": len(unseen_heldout_labels),
        })
        manifest["position_split"] = {
            "status": "complete",
            "seed": seed,
            "heldout_fraction_target": heldout_fraction,
            "grouping": report["split"]["grouping_rule"],
            "assignment_rule": report["split"]["assignment_rule"],
            "train_puzzles": train_puzzles,
            "heldout_puzzles": heldout_puzzles,
            "heldout_unseen_tactic_labels": unseen_heldout_labels,
            "tactic_labels_missing_from_training": train_missing_labels,
            "tactic_labels_absent_from_sample": target_labels_missing,
        }
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        return report
    finally:
        conn.close()


def _render_markdown(report: dict[str, Any]) -> str:
    """Render a compact audit report from the machine-readable object."""
    split = report["split"]
    lines = [
        "# Puzzle Position and Grouped Split Audit",
        "",
        f"Generated: {report['generated_at_utc']}",
        "",
        "## Split summary",
        "",
        f"- Train puzzles: {split['train_puzzles']:,}",
        f"- Held-out puzzles: {split['heldout_puzzles']:,}",
        f"- Target held-out fraction: {split['heldout_fraction_target']:.1%}",
        f"- Leakage groups: {report['grouping']['groups']:,}",
        f"- Largest group: {report['grouping']['largest_group_puzzles']:,} puzzles",
        f"- Tactic labels absent from sample: {len(split['tactic_labels_absent_from_sample'])}",
        f"- Observed tactic labels absent from training: {len(split['tactic_labels_missing_from_training'])}",
        f"- Held-out tactic labels unseen in training: {len(split['heldout_unseen_tactic_labels'])}",
        "",
        "## Puzzle-rating band partition counts",
        "",
        "| Band | Total | Train | Held out | Held-out share |",
        "|---|---:|---:|---:|---:|",
    ]
    for band, stats in report["partition_stats"]["by_puzzle_rating_band"].items():
        lines.append(
            f"| {band} | {stats['total']:,} | {stats['train']:,} | {stats['heldout']:,} | "
            f"{stats['heldout_fraction']:.1%} |"
        )
    lines.extend([
        "",
        "## Tactic support and training coverage",
        "",
        "| Tactic | Puzzles | Groups | Train puzzles | Held-out puzzles | Train groups | Held-out groups |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ])
    for label, stats in report["partition_stats"]["by_tactic"].items():
        if stats["puzzles"]:
            lines.append(
                f"| `{label}` | {stats['puzzles']:,} | {stats['groups']:,} | "
                f"{stats['train_puzzles']:,} | {stats['heldout_puzzles']:,} | "
                f"{stats['train_groups']:,} | {stats['heldout_groups']:,} |"
            )
    lines.extend([
        "",
        "## Interpretation limits",
        "",
        "- Puzzle tags weakly supervise each solver-position sequence; they are not verified local position labels.",
        "- Every observed tactic label is represented in training. A label confined to one indivisible group is kept wholly in training and has no held-out estimate.",
        "- Held-out groups are selected only when every tactic on those puzzles is represented in training. No unseen tactic class is introduced by the held-out partition.",
        "- Group integrity takes priority over exact per-band proportions; inspect the table for deviations from the 80/20 target.",
        "- The report describes partition support, not classifier performance.",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    """Run Phase 3 grouped audit and write partition outputs."""
    parser = argparse.ArgumentParser(
        description="Audit puzzle position coverage and assign leakage-controlled train/held-out groups."
    )
    parser.add_argument("--database", type=Path, default=Path("data/processed/project.sqlite"))
    parser.add_argument("--manifest", type=Path, default=Path("data/processed/provenance_manifest.json"))
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts"))
    parser.add_argument("--seed", type=int, default=1800)
    parser.add_argument("--heldout-fraction", type=float, default=0.2)
    args = parser.parse_args()
    report = audit_and_split(args.database, args.manifest, args.output_dir,
                             args.seed, args.heldout_fraction)
    print(json.dumps({
        "puzzles": report["sequence_coverage"]["puzzles"],
        "groups": report["grouping"]["groups"],
        "train": report["split"]["train_puzzles"],
        "heldout": report["split"]["heldout_puzzles"],
        "unseen_heldout_tactics": report["split"]["heldout_unseen_tactic_labels"],
    }, indent=2))


if __name__ == "__main__":
    main()
