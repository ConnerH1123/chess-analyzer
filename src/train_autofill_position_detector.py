"""Train a hybrid tactic detector with weak position auto-label supervision.

The existing puzzle-level sequence loss is retained so every target tactic is
represented in training. Auto-filled position labels add a second supervised
signal only on training-partition positions. Evaluation compares both models
on the same held-out positions with auto-filled labels.
"""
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

import joblib
import numpy as np

try:
    from .puzzle_positions import TACTIC_THEMES
    from .train_tactic_detector import (
        DEFAULT_POSITION_THRESHOLD, FEATURE_NAMES, SequenceMILClassifier, _features,
    )
except ImportError:
    from puzzle_positions import TACTIC_THEMES
    from train_tactic_detector import (
        DEFAULT_POSITION_THRESHOLD, FEATURE_NAMES, SequenceMILClassifier, _features,
    )


MODEL_VERSION = "phase4-sequence-plus-position-weak-autofill-v1"
DEFAULT_SEED = 1800


def _sha256(path: Path) -> str:
    """Return a file's SHA-256 digest."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _metrics(actual: list[set[str]], predicted: list[set[str]],
             top1: list[str], classes: list[str]) -> dict[str, Any]:
    """Compute exact-set, top-1, micro, and supported-label macro metrics."""
    exact = sum(truth == guess for truth, guess in zip(actual, predicted))
    tp = sum(len(truth & guess) for truth, guess in zip(actual, predicted))
    fp = sum(len(guess - truth) for truth, guess in zip(actual, predicted))
    fn = sum(len(truth - guess) for truth, guess in zip(actual, predicted))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    label_metrics = {}
    supported_f1 = []
    for label in classes:
        label_tp = sum(label in truth and label in guess for truth, guess in zip(actual, predicted))
        label_fp = sum(label not in truth and label in guess for truth, guess in zip(actual, predicted))
        label_fn = sum(label in truth and label not in guess for truth, guess in zip(actual, predicted))
        support = label_tp + label_fn
        label_precision = label_tp / (label_tp + label_fp) if label_tp + label_fp else 0.0
        label_recall = label_tp / support if support else 0.0
        f1 = (2 * label_precision * label_recall / (label_precision + label_recall)
              if label_precision + label_recall else 0.0)
        label_metrics[label] = {"support": support, "tp": label_tp, "fp": label_fp,
                                "fn": label_fn, "precision": label_precision,
                                "recall": label_recall, "f1": f1}
        if support:
            supported_f1.append(f1)
    return {
        "positions": len(actual),
        "exact_set_accuracy": exact / len(actual) if actual else 0.0,
        "exact_set_correct": exact,
        "top1_in_set_accuracy": (sum(label in truth for label, truth in zip(top1, actual))
                                 / len(actual) if actual else 0.0),
        "micro_precision": precision,
        "micro_recall": recall,
        "micro_f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
        "macro_f1_supported_labels": float(np.mean(supported_f1)) if supported_f1 else 0.0,
        "supported_label_count": len(supported_f1),
        "per_label": label_metrics,
    }


def _bootstrap_accuracy_delta(records: list[dict[str, Any]], seed: int,
                              replicates: int = 500) -> dict[str, Any]:
    """Bootstrap paired exact-set accuracy differences by leakage group."""
    by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        by_group[record["group_id"]].append(record)
    groups = sorted(by_group)
    if len(groups) < 2:
        return {"method": "paired leakage-group bootstrap", "replicates": 0,
                "delta_exact_set_accuracy_95_ci": None, "group_count": len(groups)}
    rng = np.random.default_rng(seed)
    deltas = []
    for _ in range(replicates):
        sampled = rng.choice(groups, size=len(groups), replace=True)
        sample = [row for group in sampled for row in by_group[str(group)]]
        if not sample:
            continue
        old_accuracy = np.mean([row["truth"] == row["sequence_prediction"] for row in sample])
        new_accuracy = np.mean([row["truth"] == row["position_model_prediction"] for row in sample])
        deltas.append(float(new_accuracy - old_accuracy))
    interval = np.quantile(deltas, [0.025, 0.975]).tolist() if deltas else None
    return {"method": "paired leakage-group bootstrap", "replicates": len(deltas),
            "delta_exact_set_accuracy_95_ci": interval, "group_count": len(groups)}


def train_and_compare(database_path: Path, auto_labels_path: Path,
                      sequence_scores_path: Path, output_dir: Path,
                      seed: int = DEFAULT_SEED,
                      position_loss_weight: float = 0.5) -> dict[str, Any]:
    """Fit the hybrid model and compare against the saved sequence model.

    Args:
        database_path: Processed SQLite database with the official grouped split.
        auto_labels_path: Database-wide weak position-label CSV.
        sequence_scores_path: Held-out scores from the existing sequence model.
        output_dir: Directory for the new model and evaluation artifacts.
        seed: Deterministic optimizer/bootstrap seed.
        position_loss_weight: Fraction of the combined objective assigned to
            balanced direct position-label loss; remaining weight is sequence loss.

    Returns:
        Evaluation report written to JSON and Markdown.
    """
    for path in (database_path, auto_labels_path, sequence_scores_path):
        if not path.is_file():
            raise FileNotFoundError(f"Required model-comparison input missing: {path}")
    if not 0 < position_loss_weight < 1:
        raise ValueError("position_loss_weight must be between 0 and 1")
    output_dir.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(database_path) as conn:
        conn.row_factory = sqlite3.Row
        sequences = conn.execute("""
            SELECT s.puzzle_id, s.tactic_labels_json, s.puzzle_rating_band,
                   s.solver_position_count, s.sequence_status,
                   sp.group_id, sp.partition
            FROM puzzle_sequence s JOIN puzzle_split sp USING (puzzle_id)
            ORDER BY s.puzzle_id
        """).fetchall()
        positions = conn.execute("""
            SELECT puzzle_id, move_index, fen_before, puzzle_rating_band
            FROM puzzle_position WHERE is_solver_decision = 1
            ORDER BY puzzle_id, move_index
        """).fetchall()

    sequence_by_id = {row["puzzle_id"]: row for row in sequences}
    positions_by_puzzle: dict[str, list[sqlite3.Row]] = defaultdict(list)
    for position in positions:
        positions_by_puzzle[position["puzzle_id"]].append(position)
    auto_labels: dict[tuple[str, int], set[str]] = {}
    for row in csv.DictReader(auto_labels_path.open(encoding="utf-8-sig", newline="")):
        key = (row["puzzle_id"], int(row["move_index_zero_based"]))
        if key in auto_labels:
            raise ValueError(f"Duplicate auto-label row for {key}")
        labels = set(filter(None, row["reviewed_tactics"].split(";")))
        if not labels or not labels.issubset(TACTIC_THEMES):
            raise ValueError(f"Invalid or empty target labels for {key}: {sorted(labels)}")
        auto_labels[key] = labels

    target_classes = sorted(TACTIC_THEMES)
    class_index = {label: index for index, label in enumerate(target_classes)}
    train_puzzles = {
        row["puzzle_id"] for row in sequences
        if row["partition"] == "train" and row["solver_position_count"] > 0
        and row["sequence_status"] != "invalid_sequence"
        and json.loads(row["tactic_labels_json"])
    }
    train_features: list[np.ndarray] = []
    train_bag_ids: list[int] = []
    train_bag_targets: list[np.ndarray] = []
    train_bag_weights: list[float] = []
    direct_targets: list[np.ndarray] = []
    training_sequence_tag_counts: Counter[str] = Counter()
    direct_position_label_counts: Counter[str] = Counter()

    for bag_index, puzzle_id in enumerate(sorted(train_puzzles)):
        sequence = sequence_by_id[puzzle_id]
        tags = set(json.loads(sequence["tactic_labels_json"]))
        if not tags.issubset(TACTIC_THEMES):
            raise ValueError(f"Unknown sequence labels for {puzzle_id}: {sorted(tags - TACTIC_THEMES)}")
        bag_target = np.zeros(len(target_classes), dtype=np.float64)
        for tag in tags:
            bag_target[class_index[tag]] = 1.0
            training_sequence_tag_counts[tag] += 1
        train_bag_targets.append(bag_target)
        train_bag_weights.append(1.0 / len(tags))
        for position in positions_by_puzzle[puzzle_id]:
            train_features.append(_features(position["fen_before"]))
            train_bag_ids.append(bag_index)
            labels = auto_labels.get((puzzle_id, position["move_index"]))
            target = np.full(len(target_classes), np.nan, dtype=np.float64)
            if labels is not None:
                target[:] = 0.0
                for label in labels:
                    target[class_index[label]] = 1.0
                    direct_position_label_counts[label] += 1
            direct_targets.append(target)

    missing_sequence_classes = sorted(TACTIC_THEMES - set(training_sequence_tag_counts))
    if missing_sequence_classes:
        raise ValueError(f"Grouped training split is missing target classes: {missing_sequence_classes}")
    if not train_features:
        raise ValueError("No training solver positions found")

    train_matrix = np.vstack(train_features)
    position_target_matrix = np.vstack(direct_targets)
    model = SequenceMILClassifier(target_classes, c=1.0, max_iter=1000)
    model.fit_sequences(
        train_matrix, np.asarray(train_bag_ids, dtype=np.int32),
        np.vstack(train_bag_targets), np.asarray(train_bag_weights, dtype=np.float64),
        position_targets=position_target_matrix,
        position_loss_weight=position_loss_weight,
    )
    model.model_version_ = MODEL_VERSION

    old_scores = {}
    for row in csv.DictReader(sequence_scores_path.open(encoding="utf-8", newline="")):
        key = (row["puzzle_id"], int(row["move_index"]))
        old_scores[key] = {
            "group_id": row["group_id"],
            "predicted": set(json.loads(row["predicted_tactics_json"])),
            "top": row["top_tactic"],
        }

    heldout_auto_rows = []
    for key, labels in sorted(auto_labels.items()):
        puzzle_id, move_index = key
        sequence = sequence_by_id.get(puzzle_id)
        if sequence is None or sequence["partition"] != "heldout":
            continue
        score = old_scores.get(key)
        if score is None:
            raise ValueError(f"Existing sequence-model scores missing held-out auto-labeled position {key}")
        if score["group_id"] != sequence["group_id"]:
            raise ValueError(f"Leakage group mismatch for held-out position {key}")
        position = next((row for row in positions_by_puzzle[puzzle_id]
                         if row["move_index"] == move_index), None)
        if position is None:
            raise ValueError(f"Database position missing for auto-label row {key}")
        heldout_auto_rows.append({"key": key, "truth": labels, "sequence": sequence,
                                  "position": position, "sequence_prediction": score["predicted"],
                                  "sequence_top": score["top"]})
    if not heldout_auto_rows:
        raise ValueError("No held-out auto-labeled solver positions available for comparison")

    heldout_features = np.vstack([_features(row["position"]["fen_before"])
                                  for row in heldout_auto_rows])
    heldout_scores = model.predict_proba(heldout_features)
    heldout_predictions = model.predict_tactics(heldout_features, DEFAULT_POSITION_THRESHOLD)
    majority_label_counts: Counter[str] = Counter()
    training_direct_row_count = 0
    for target in position_target_matrix:
        if np.isfinite(target).all():
            training_direct_row_count += 1
            majority_label_counts.update(label for label, value in zip(target_classes, target) if value)
    mean_training_labels_per_auto_position = (
        sum(majority_label_counts.values()) / training_direct_row_count
        if training_direct_row_count else 0.0)
    majority_k = max(1, int(round(mean_training_labels_per_auto_position)))
    majority_labels = set(sorted(target_classes,
        key=lambda label: (-majority_label_counts[label], label))[:majority_k])
    majority_predictions = [set(majority_labels) for _ in heldout_auto_rows]

    actual = [row["truth"] for row in heldout_auto_rows]
    sequence_predictions = [row["sequence_prediction"] for row in heldout_auto_rows]
    position_prediction_sets = [set(labels) for labels in heldout_predictions]
    position_top = [target_classes[int(np.argmax(scores))] for scores in heldout_scores]
    sequence_top = [row["sequence_top"] for row in heldout_auto_rows]
    majority_top = [sorted(majority_labels,
        key=lambda label: (-majority_label_counts[label], label))[0] for _ in heldout_auto_rows]

    predictions_path = output_dir / "autofill_position_heldout_scores.csv"
    with predictions_path.open("w", encoding="utf-8-sig", newline="") as handle:
        fields = ["puzzle_id", "move_index", "group_id", "auto_fill_rule",
                  "weak_position_labels_json", "sequence_model_prediction_json",
                  "position_supervised_prediction_json", "top_position_supervised_label",
                  "position_supervised_top_score", "score_map_json"]
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        # Retain rule provenance from the generated auto-label file.
        rule_by_key = {}
        for row in csv.DictReader(auto_labels_path.open(encoding="utf-8-sig", newline="")):
            rule_by_key[(row["puzzle_id"], int(row["move_index_zero_based"]))] = row["auto_fill_rule"]
        for index, row in enumerate(heldout_auto_rows):
            score_map = {label: float(heldout_scores[index, class_index[label]])
                         for label in target_classes}
            writer.writerow({
                "puzzle_id": row["key"][0], "move_index": row["key"][1],
                "group_id": row["sequence"]["group_id"],
                "auto_fill_rule": rule_by_key[row["key"]],
                "weak_position_labels_json": json.dumps(sorted(row["truth"])),
                "sequence_model_prediction_json": json.dumps(sorted(row["sequence_prediction"])),
                "position_supervised_prediction_json": json.dumps(sorted(heldout_predictions[index])),
                "top_position_supervised_label": position_top[index],
                "position_supervised_top_score": f"{float(heldout_scores[index].max()):.8f}",
                "score_map_json": json.dumps(score_map, separators=(",", ":")),
            })

    report = {
        "model_version": MODEL_VERSION,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "seed": seed,
        "database": {"path": str(database_path), "sha256": _sha256(database_path)},
        "position_auto_labels": {"path": str(auto_labels_path), "sha256": _sha256(auto_labels_path),
                                 "training_rows": training_direct_row_count,
                                 "heldout_rows": len(heldout_auto_rows),
                                 "training_direct_label_support": dict(sorted(direct_position_label_counts.items()))},
        "sequence_model_baseline_predictions": {
            "path": str(sequence_scores_path), "sha256": _sha256(sequence_scores_path),
            "decoder_threshold_percent": DEFAULT_POSITION_THRESHOLD,
        },
        "split": {"source": "existing puzzle_split; all positions and leak-linked puzzles remain in their partition",
                  "train_puzzles": len(train_puzzles),
                  "heldout_puzzles": sum(row["partition"] == "heldout" for row in sequences),
                  "train_solver_positions": len(train_features),
                  "heldout_solver_positions_total": sum(
                      len(positions_by_puzzle[row["puzzle_id"]]) for row in sequences
                      if row["partition"] == "heldout"),
                  "heldout_auto_labeled_positions_evaluated": len(heldout_auto_rows),
                  "training_sequence_tactic_coverage": len(training_sequence_tag_counts)},
        "training": {"features": list(FEATURE_NAMES),
                     "sequence_objective": "Existing inverse-tag-count weighted noisy-OR puzzle-level binary cross-entropy, retained for all 41 classes.",
                     "position_objective": "Class-balanced independent binary cross-entropy on auto-labeled training positions only; unlabeled positions are masked, and classes without positive auto-label examples receive no direct loss.",
                     "position_loss_weight": position_loss_weight,
                     "class_balance": "Within each class with positive and negative position examples, positive and negative samples each contribute half of that class loss.",
                     "optimizer": "SciPy L-BFGS-B; same linear independent sigmoid architecture and board features as the sequence baseline.",
                     "optimization": model.optimization_,
                     "direct_position_label_class_coverage": len(direct_position_label_counts),
                     "sequence_label_class_coverage": len(training_sequence_tag_counts)},
        "evaluation": {
            "reference_standard": "Weak labels produced by deterministic puzzle-level auto-fill policies; not locally human-verified tactics.",
            "population": "Held-out solver positions that received auto-filled labels; predictions from both models are compared on these same positions.",
            "decoder": f"At least {DEFAULT_POSITION_THRESHOLD:.0f}% of the position's highest class score; multiple labels allowed.",
            "metrics": {
                "sequence_model_on_same_positions": _metrics(actual, sequence_predictions, sequence_top, target_classes),
                "hybrid_position_supervised_model": _metrics(actual, position_prediction_sets,
                                                               position_top, target_classes),
                "position_label_prevalence_baseline": _metrics(actual, majority_predictions, majority_top, target_classes),
            },
            "paired_group_bootstrap": _bootstrap_accuracy_delta([
                {"group_id": row["sequence"]["group_id"], "truth": actual[i],
                 "sequence_prediction": sequence_predictions[i],
                 "position_model_prediction": set(heldout_predictions[i])}
                for i, row in enumerate(heldout_auto_rows)
            ], seed),
            "unseen_heldout_tactic_types": sorted({label for label in TACTIC_THEMES
                if not any(label in truth for truth in actual)}),
        },
        "artifacts": {},
    }
    model_path = output_dir / "autofill_position_detector.joblib"
    state = model.to_state()
    state["model_version"] = MODEL_VERSION
    state["feature_names"] = list(FEATURE_NAMES)
    joblib.dump(state, model_path, compress=3)
    report["artifacts"][model_path.name] = {
        "path": str(model_path), "bytes": model_path.stat().st_size, "sha256": _sha256(model_path)}
    report["artifacts"][predictions_path.name] = {
        "path": str(predictions_path), "bytes": predictions_path.stat().st_size,
        "sha256": _sha256(predictions_path)}

    report_path = output_dir / "autofill_position_training_evaluation.json"
    markdown_path = output_dir / "autofill_position_training_evaluation.md"
    _write_markdown(report, markdown_path)
    report["artifacts"][markdown_path.name] = {
        "path": str(markdown_path), "bytes": markdown_path.stat().st_size,
        "sha256": _sha256(markdown_path)}
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def _write_markdown(report: dict[str, Any], path: Path) -> None:
    """Write the concise model comparison report."""
    metrics = report["evaluation"]["metrics"]
    sequence = metrics["sequence_model_on_same_positions"]
    hybrid = metrics["hybrid_position_supervised_model"]
    baseline = metrics["position_label_prevalence_baseline"]
    delta = hybrid["exact_set_accuracy"] - sequence["exact_set_accuracy"]
    ci = report["evaluation"]["paired_group_bootstrap"]["delta_exact_set_accuracy_95_ci"]
    lines = [
        "# Weak position-label supervision comparison", "",
        "## Decision result", "",
        f"On {hybrid['positions']:,} held-out auto-labeled solver positions, the hybrid position-supervised model achieved "
        f"{hybrid['exact_set_correct']:,}/{hybrid['positions']:,} exact tag-set matches ({hybrid['exact_set_accuracy']:.1%}), "
        f"compared with {sequence['exact_set_correct']:,}/{sequence['positions']:,} ({sequence['exact_set_accuracy']:.1%}) "
        f"for the existing sequence model. The change was {delta * 100:+.1f} percentage points.", "",
        f"Top-1 label-in-set accuracy was {hybrid['top1_in_set_accuracy']:.1%} for the hybrid model and "
        f"{sequence['top1_in_set_accuracy']:.1%} for the sequence model. Micro-F1 was {hybrid['micro_f1']:.3f} "
        f"versus {sequence['micro_f1']:.3f}; supported-label macro-F1 was "
        f"{hybrid['macro_f1_supported_labels']:.3f} versus {sequence['macro_f1_supported_labels']:.3f}.", "",
        f"The position-label prevalence baseline exact-set accuracy was {baseline['exact_set_accuracy']:.1%}. "
        f"Paired leakage-group bootstrap 95% interval for the exact-set accuracy change: "
        f"[{ci[0] * 100:+.1f}, {ci[1] * 100:+.1f}] percentage points." if ci else
        f"The position-label prevalence baseline exact-set accuracy was {baseline['exact_set_accuracy']:.1%}. "
        "A paired leakage-group bootstrap interval was unavailable.", "",
        "## Interpretation and limits", "",
        "The reference labels are deterministic weak auto-fills derived from puzzle-level tags and sequence structure. "
        "This comparison tests whether the model learns those assignments on held-out puzzle groups; it does not "
        "measure independently verified local tactic accuracy, chess optimality, or transfer to ordinary games.", "",
        "The hybrid model retains the original puzzle-level noisy-OR objective so all 41 tactics are seen in training, "
        "and adds class-balanced direct loss only for auto-labeled training positions. Unlabeled positions receive no "
        "direct position loss. The split is the existing leakage-group split, and the sequence baseline and hybrid "
        "model are evaluated on the same held-out auto-labeled positions.", "",
        "## Metrics", "",
        "| Model | Exact set | Top-1 in set | Micro-F1 | Supported-label macro-F1 |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, metric in (("Sequence model", sequence), ("Hybrid position-supervised", hybrid),
                         ("Position-label prevalence baseline", baseline)):
        lines.append(f"| {name} | {metric['exact_set_accuracy']:.1%} | {metric['top1_in_set_accuracy']:.1%} "
                     f"| {metric['micro_f1']:.3f} | {metric['macro_f1_supported_labels']:.3f} |")
    lines.extend(["", "Per-label support and metrics are in the JSON report. The model and held-out position scores are adjacent artifacts."])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    """Train the position-supervised model and compare held-out accuracy."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path("data/processed/project.sqlite"))
    parser.add_argument("--auto-labels", type=Path,
                        default=Path("data/annotation/database_autofill/database_autofill_positions.csv"))
    parser.add_argument("--sequence-scores", type=Path, default=Path("artifacts/heldout_position_scores.csv"))
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/autofill_position_supervision"))
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--position-loss-weight", type=float, default=0.5)
    args = parser.parse_args()
    report = train_and_compare(args.database, args.auto_labels, args.sequence_scores,
                               args.output_dir, args.seed, args.position_loss_weight)
    metrics = report["evaluation"]["metrics"]
    print(json.dumps({
        "heldout_auto_labeled_positions": report["split"]["heldout_auto_labeled_positions_evaluated"],
        "sequence_model_exact_set_accuracy": metrics["sequence_model_on_same_positions"]["exact_set_accuracy"],
        "hybrid_model_exact_set_accuracy": metrics["hybrid_position_supervised_model"]["exact_set_accuracy"],
        "position_label_baseline_exact_set_accuracy": metrics["position_label_prevalence_baseline"]["exact_set_accuracy"],
        "hybrid_micro_f1": metrics["hybrid_position_supervised_model"]["micro_f1"],
        "sequence_micro_f1": metrics["sequence_model_on_same_positions"]["micro_f1"],
        "paired_group_bootstrap_delta_ci": report["evaluation"]["paired_group_bootstrap"]["delta_exact_set_accuracy_95_ci"],
        "output_dir": str(args.output_dir),
    }, indent=2))


if __name__ == "__main__":
    main()
