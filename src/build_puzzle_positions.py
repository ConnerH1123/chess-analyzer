"""Build Phase 2 puzzle position sequences from an existing project SQLite DB."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

try:
    from .puzzle_positions import POSITION_SCHEMA_VERSION, build_position_sequences
except ImportError:  # Supports direct execution as `python src/build_puzzle_positions.py`.
    from puzzle_positions import POSITION_SCHEMA_VERSION, build_position_sequences


def main() -> None:
    """Expand normalized puzzle records and refresh their provenance counts."""
    parser = argparse.ArgumentParser(
        description="Build role-tagged puzzle positions and weak tactic-label links."
    )
    parser.add_argument("--database", type=Path, default=Path("data/processed/project.sqlite"))
    parser.add_argument("--manifest", type=Path, default=Path("data/processed/provenance_manifest.json"))
    args = parser.parse_args()

    counts = build_position_sequences(args.database)
    if args.manifest.is_file():
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        manifest.setdefault("counts", {}).update(counts)
        manifest.setdefault("outputs", {})["position_sequences"] = str(args.database)
        for stale_output in ("puzzle_split", "position_sequence_audit_json",
                             "position_sequence_audit_markdown"):
            manifest["outputs"].pop(stale_output, None)
        for stale_count in ("puzzle_split_groups", "puzzles_train", "puzzles_heldout",
                            "tactic_labels_absent_from_sample",
                            "tactic_labels_missing_from_training",
                            "heldout_tactic_labels_unseen_in_training"):
            manifest.setdefault("counts", {}).pop(stale_count, None)
        manifest["position_split"] = {
            "status": "invalidated_by_position_rebuild",
            "reason": "Position keys or sequence rows changed; rerun src/audit_position_data.py.",
        }
        manifest["position_sequence_build"] = {
            "schema_version": POSITION_SCHEMA_VERSION,
            "position_rows": "one pre-move state per UCI move, role-tagged; solver decisions are the tactic inputs",
            "weak_labels": "puzzle-level target themes linked to each solver-decision position and solution move",
            "split_assignment": "deferred to grouped data audit; source-game and position keys are retained",
        }
        args.manifest.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({"database": str(args.database), "counts": counts}, indent=2))


if __name__ == "__main__":
    main()
