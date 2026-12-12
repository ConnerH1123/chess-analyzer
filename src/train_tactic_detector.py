"""Train and evaluate the Phase 4 weakly supervised tactic detector.

Puzzle theme sets supervise sequences through a differentiable noisy-OR
multi-instance objective. Board parsing and square semantics use python-chess;
optimization uses SciPy's ``minimize`` API:
https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.minimize.html.
"""
from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import chess
import joblib
import numpy as np
from scipy.optimize import minimize

try:
    from .puzzle_positions import POSITION_SCHEMA_VERSION, TACTIC_THEMES
except ImportError:
    from puzzle_positions import POSITION_SCHEMA_VERSION, TACTIC_THEMES

MODEL_VERSION = "phase4-sequence-multilabel-noisy-or-v3"
BOOTSTRAP_REPLICATES = 300
DEFAULT_POSITION_THRESHOLD = 75.0
FEATURE_NAMES = tuple(
    [f"square_{square}_{piece}" for square in chess.SQUARE_NAMES
     for piece in ("empty", "P", "N", "B", "R", "Q", "K", "p", "n", "b", "r", "q", "k")]
    + ["turn_white", "turn_black", "check", "castle_white_kingside",
       "castle_white_queenside", "castle_black_kingside", "castle_black_queenside"]
    + [f"ep_file_{file}" for file in "abcdefgh"]
    + [f"piece_count_{piece}" for piece in "PNBRQKpnbrqk"]
)


def _features(fen: str) -> np.ndarray:
    """Encode occupancy by square plus side, check, rights, en-passant and counts."""
    board = chess.Board(fen)
    values = np.zeros(len(FEATURE_NAMES), dtype=np.float32)
    piece_codes = {None: 0}
    for idx, symbol in enumerate("PNBRQKpnbrqk", start=1):
        piece_codes[chess.Piece.from_symbol(symbol)] = idx
    for square in chess.SQUARES:
        piece = board.piece_at(square)
        values[square * 13 + piece_codes[piece]] = 1.0
    offset = 64 * 13
    values[offset + int(board.turn == chess.WHITE)] = 1.0
    values[offset + 2] = float(board.is_check())
    for index, right in enumerate((chess.BB_H1, chess.BB_A1, chess.BB_H8, chess.BB_A8)):
        values[offset + 3 + index] = float(bool(board.castling_rights & right))
    if board.ep_square is not None:
        values[offset + 7 + chess.square_file(board.ep_square)] = 1.0
    offset += 15
    for piece_index, symbol in enumerate("PNBRQKpnbrqk"):
        values[offset + piece_index] = float(len(board.pieces(chess.Piece.from_symbol(symbol).piece_type,
                                                               chess.Piece.from_symbol(symbol).color)))
    return values


class SequenceMILClassifier:
    """Linear independent sigmoid outputs trained with sequence-level noisy-OR loss."""

    def __init__(self, classes: list[str], c: float = 1.0, max_iter: int = 1000) -> None:
        self.classes_ = np.asarray(classes)
        self.c = c
        self.max_iter = max_iter
        self.coef_: np.ndarray | None = None
        self.optimization_: dict[str, Any] = {}
        self.prediction_threshold_percent = DEFAULT_POSITION_THRESHOLD

    @staticmethod
    def _augment(features: np.ndarray) -> np.ndarray:
        """Append a bias feature to each position vector."""
        return np.column_stack((features, np.ones(features.shape[0], dtype=np.float64)))

    def fit_sequences(self, features: np.ndarray, bag_ids: np.ndarray,
                      bag_targets: np.ndarray, bag_weights: np.ndarray,
                      position_targets: np.ndarray | None = None,
                      position_loss_weight: float = 0.0) -> "SequenceMILClassifier":
        """Fit puzzle-sequence loss, optionally adding weak position labels.

        Position targets must use NaN for positions without an assigned local
        weak label. The direct position loss is class-balanced and combined
        with the sequence loss using ``position_loss_weight``.
        """
        x = self._augment(features.astype(np.float64, copy=False))
        n_bags, n_classes = bag_targets.shape
        weight_sum = float(bag_weights.sum())
        epsilon = 1e-8
        n_features = x.shape[1]
        if not 0.0 <= position_loss_weight < 1.0:
            raise ValueError("position_loss_weight must be in [0, 1)")
        direct_x = np.empty((0, n_features), dtype=np.float64)
        direct_y = np.empty((0, n_classes), dtype=np.float64)
        direct_weights = np.empty((0, n_classes), dtype=np.float64)
        active_direct_classes = 0
        if position_targets is not None:
            if position_targets.shape != (features.shape[0], n_classes):
                raise ValueError("position_targets must match features by class dimensions")
            labeled = np.isfinite(position_targets).all(axis=1)
            direct_x = x[labeled]
            direct_y = position_targets[labeled].astype(np.float64, copy=False)
            if direct_y.size:
                positives = direct_y.sum(axis=0)
                negatives = direct_y.shape[0] - positives
                active = (positives > 0) & (negatives > 0)
                active_direct_classes = int(active.sum())
                direct_weights = np.zeros_like(direct_y)
                for class_index in np.flatnonzero(active):
                    direct_weights[:, class_index] = np.where(
                        direct_y[:, class_index] > 0.5,
                        0.5 / positives[class_index],
                        0.5 / negatives[class_index],
                    )
            if position_loss_weight and not active_direct_classes:
                raise ValueError("No position-labeled classes have both positive and negative examples")
        elif position_loss_weight:
            raise ValueError("position_loss_weight requires position_targets")

        def objective(flat_parameters: np.ndarray) -> tuple[float, np.ndarray]:
            coefficients = flat_parameters.reshape(n_features, n_classes)
            logits = np.clip(x @ coefficients, -40.0, 40.0)
            probabilities = 1.0 / (1.0 + np.exp(-logits))
            probabilities = np.clip(probabilities, epsilon, 1.0 - epsilon)
            log_not = np.log1p(-probabilities)
            bag_log_not = np.zeros((n_bags, n_classes), dtype=np.float64)
            np.add.at(bag_log_not, bag_ids, log_not)
            bag_probabilities = -np.expm1(bag_log_not)
            clipped_bag_probabilities = np.clip(bag_probabilities, epsilon, 1.0 - epsilon)
            loss_terms = -(bag_targets * np.log(clipped_bag_probabilities)
                           + (1.0 - bag_targets) * np.log1p(-clipped_bag_probabilities))
            sequence_loss = float(np.sum(bag_weights[:, None] * loss_terms) / weight_sum)

            dloss_dq = (clipped_bag_probabilities - bag_targets) / (
                clipped_bag_probabilities * (1.0 - clipped_bag_probabilities))
            dloss_dp = dloss_dq[bag_ids] * np.exp(bag_log_not[bag_ids] - log_not)
            dloss_dp *= bag_weights[bag_ids, None] / weight_sum
            dloss_dz = dloss_dp * probabilities * (1.0 - probabilities)
            gradient = x.T @ dloss_dz
            loss = (1.0 - position_loss_weight) * sequence_loss
            gradient *= 1.0 - position_loss_weight

            if position_loss_weight and direct_x.shape[0]:
                direct_logits = np.clip(direct_x @ coefficients, -40.0, 40.0)
                direct_probabilities = np.clip(
                    1.0 / (1.0 + np.exp(-direct_logits)), epsilon, 1.0 - epsilon)
                direct_terms = -(direct_y * np.log(direct_probabilities)
                                 + (1.0 - direct_y) * np.log1p(-direct_probabilities))
                position_loss = float(np.sum(direct_weights * direct_terms)
                                      / active_direct_classes)
                direct_gradient = direct_x.T @ (
                    direct_weights * (direct_probabilities - direct_y) / active_direct_classes)
                loss += position_loss_weight * position_loss
                gradient += position_loss_weight * direct_gradient

            regularization = 0.5 / self.c * float(np.sum(coefficients[:-1] ** 2))
            loss += regularization
            gradient[:-1] += coefficients[:-1] / self.c
            return loss, gradient.ravel()

        result = minimize(objective, np.zeros(n_features * n_classes, dtype=np.float64),
                          method="L-BFGS-B", jac=True,
                          options={"maxiter": self.max_iter, "ftol": 1e-8, "maxls": 30})
        self.coef_ = result.x.reshape(n_features, n_classes).T
        self.optimization_ = {"success": bool(result.success), "status": int(result.status),
                              "message": str(result.message), "iterations": int(result.nit),
                              "objective": float(result.fun), "gradient_evaluations": int(result.nfev)}
        self.position_supervision_ = {
            "position_rows": int(direct_x.shape[0]),
            "classes_with_positive_and_negative_examples": active_direct_classes,
            "loss_weight": position_loss_weight,
            "class_balancing": "positive and negative samples each receive half of each active class loss",
        }
        return self

    def predict_proba(self, features: np.ndarray) -> np.ndarray:
        """Return normalized tactic scores for each individual position."""
        if self.coef_ is None:
            raise ValueError("Model must be fitted before prediction")
        logits = np.clip(self._augment(features.astype(np.float64, copy=False)) @ self.coef_.T,
                         -40.0, 40.0)
        return 1.0 / (1.0 + np.exp(-logits))

    def predict_tactics(self, features: np.ndarray,
                        threshold_percent: float | None = None) -> list[list[str]]:
        """Return labels scoring at least a fraction of the best score per position."""
        threshold = (self.prediction_threshold_percent if threshold_percent is None
                     else threshold_percent) / 100.0
        probabilities = self.predict_proba(features)
        predictions: list[list[str]] = []
        for row in probabilities:
            relative_cutoff = float(row.max()) * threshold
            selected = [str(self.classes_[index]) for index, score in enumerate(row)
                        if score >= relative_cutoff]
            if not selected:
                selected = [str(self.classes_[int(np.argmax(row))])]
            predictions.append(selected)
        return predictions

    def to_state(self) -> dict[str, Any]:
        """Return a portable state dictionary instead of pickling this class."""
        if self.coef_ is None:
            raise ValueError("Model must be fitted before serialization")
        return {"model_version": getattr(self, "model_version_", MODEL_VERSION),
                "classes": self.classes_.tolist(),
                "coefficients": self.coef_, "c": self.c, "max_iter": self.max_iter,
                "prediction_threshold_percent": self.prediction_threshold_percent,
                "optimization": self.optimization_, "feature_names": list(FEATURE_NAMES),
                "position_supervision": getattr(self, "position_supervision_", None)}


def load_detector(model_path: Path) -> SequenceMILClassifier:
    """Load the portable model state into the Phase 4 classifier implementation."""
    state = joblib.load(model_path)
    supported_versions = {MODEL_VERSION, "phase4-sequence-plus-position-weak-autofill-v1"}
    if not isinstance(state, dict) or state.get("model_version") not in supported_versions:
        raise ValueError(f"Unsupported tactic detector artifact: {model_path}")
    if state.get("feature_names") != list(FEATURE_NAMES):
        raise ValueError("Saved tactic detector feature schema does not match this implementation")
    model = SequenceMILClassifier(state["classes"], c=state["c"], max_iter=state["max_iter"])
    model.coef_ = np.asarray(state["coefficients"], dtype=np.float64)
    model.optimization_ = state["optimization"]
    model.prediction_threshold_percent = float(state["prediction_threshold_percent"])
    return model


def _binary_metrics(actual: list[set[str]], predicted: list[set[str]], label: str) -> dict[str, Any]:
    """Calculate puzzle-level one-vs-rest metrics for one tactic label."""
    tp = sum(label in truth and label in guess for truth, guess in zip(actual, predicted))
    fp = sum(label not in truth and label in guess for truth, guess in zip(actual, predicted))
    fn = sum(label in truth and label not in guess for truth, guess in zip(actual, predicted))
    tn = len(actual) - tp - fp - fn
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"support": tp + fn, "predicted_support": tp + fp, "tp": tp, "fp": fp,
            "fn": fn, "tn": tn, "precision": precision, "recall": recall, "f1": f1}


def _set_metrics(actual: list[set[str]], predicted: list[set[str]]) -> dict[str, float]:
    """Compute aggregate tag-set recovery and exact set equality."""
    exact = sum(truth == guess for truth, guess in zip(actual, predicted))
    tp = sum(len(truth & guess) for truth, guess in zip(actual, predicted))
    fp = sum(len(guess - truth) for truth, guess in zip(actual, predicted))
    fn = sum(len(truth - guess) for truth, guess in zip(actual, predicted))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    return {"puzzle_count": len(actual), "exact_set_accuracy": exact / len(actual) if actual else 0.0,
            "exact_set_correct": exact, "micro_precision": precision,
            "micro_recall": recall,
            "micro_f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
            "macro_f1": float(np.mean([_binary_metrics(actual, predicted, label)["f1"]
                                         for label in sorted(TACTIC_THEMES)])) if actual else 0.0}


def _bootstrap_intervals(records: list[dict[str, Any]], labels: list[str], seed: int) -> dict[str, Any]:
    """Bootstrap held-out metrics by leakage group, preserving group clusters."""
    by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        by_group[record["group_id"]].append(record)
    group_ids = sorted(by_group)
    if not group_ids:
        return {"method": "group bootstrap", "replicates": 0, "macro_f1_95_ci": None,
                "exact_set_accuracy_95_ci": None}
    rng = np.random.default_rng(seed)
    macro_values, exact_values = [], []
    for _ in range(BOOTSTRAP_REPLICATES):
        sampled = rng.choice(group_ids, size=len(group_ids), replace=True)
        replicate = [item for group_id in sampled for item in by_group[str(group_id)]]
        actual = [item["truth"] for item in replicate]
        predicted = [item["predicted"] for item in replicate]
        metrics = _set_metrics(actual, predicted)
        macro_values.append(metrics["macro_f1"])
        exact_values.append(metrics["exact_set_accuracy"])
    def interval(values: list[float]) -> list[float]:
        return [float(np.quantile(values, 0.025)), float(np.quantile(values, 0.975))]
    return {"method": "percentile bootstrap resampling leakage groups with replacement",
            "replicates": BOOTSTRAP_REPLICATES,
            "macro_f1_95_ci": interval(macro_values),
            "exact_set_accuracy_95_ci": interval(exact_values)}


def train_detector(database_path: Path, output_dir: Path, seed: int = 1800) -> dict[str, Any]:
    """Train the weak-label tactic detector and write reproducible artifacts."""
    if not database_path.is_file():
        raise FileNotFoundError(f"Project database not found: {database_path}")
    output_dir.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(database_path)
    conn.row_factory = sqlite3.Row
    try:
        required = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"puzzle", "puzzle_sequence", "puzzle_position", "puzzle_split"}.issubset(required):
            raise ValueError("Build Phase 2 sequences and Phase 3 splits before training")
        sequences = conn.execute("""
            SELECT s.puzzle_id, s.tactic_labels_json, s.exact_set_eligible, s.puzzle_rating_band,
                   s.target_count_exceeds_solver_positions,
                   s.solver_position_count, s.sequence_status,
                   sp.group_id, sp.partition
            FROM puzzle_sequence s JOIN puzzle_split sp USING(puzzle_id)
            ORDER BY s.puzzle_id
        """).fetchall()
        positions = conn.execute("""
            SELECT puzzle_id, move_index, fen_before, puzzle_rating_band
            FROM puzzle_position WHERE is_solver_decision=1 ORDER BY puzzle_id, move_index
        """).fetchall()
    finally:
        conn.close()

    positions_by_puzzle: dict[str, list[sqlite3.Row]] = defaultdict(list)
    for row in positions:
        positions_by_puzzle[row["puzzle_id"]].append(row)
    sequence_by_id = {row["puzzle_id"]: row for row in sequences}
    train_puzzles = {row["puzzle_id"] for row in sequences
                     if row["partition"] == "train" and row["solver_position_count"] > 0
                     and row["sequence_status"] != "invalid_sequence"
                     and json.loads(row["tactic_labels_json"])}
    target_classes = sorted(TACTIC_THEMES)
    class_index = {label: index for index, label in enumerate(target_classes)}
    train_x: list[np.ndarray] = []
    train_bag_ids: list[int] = []
    train_targets: list[np.ndarray] = []
    train_bag_weights: list[float] = []
    puzzle_weight_by_label_count: dict[str, dict[str, float]] = {}
    training_theme_counts: Counter[str] = Counter()
    for bag_index, puzzle_id in enumerate(sorted(train_puzzles)):
        row = sequence_by_id[puzzle_id]
        labels = json.loads(row["tactic_labels_json"])
        puzzle_positions = positions_by_puzzle[puzzle_id]
        per_position_weight = 1.0 / (len(labels) * len(puzzle_positions))
        summary = puzzle_weight_by_label_count.setdefault(str(len(labels)),
            {"puzzles": 0, "total_puzzle_weight": 0.0,
             "minimum_per_position_weight": per_position_weight,
             "maximum_per_position_weight": per_position_weight})
        summary["puzzles"] += 1
        summary["total_puzzle_weight"] += 1.0 / len(labels)
        summary["minimum_per_position_weight"] = min(summary["minimum_per_position_weight"],
                                                      per_position_weight)
        summary["maximum_per_position_weight"] = max(summary["maximum_per_position_weight"],
                                                      per_position_weight)
        target = np.zeros(len(target_classes), dtype=np.float64)
        for label in labels:
            target[class_index[label]] = 1.0
            training_theme_counts[label] += 1
        train_targets.append(target)
        train_bag_weights.append(1.0 / len(labels))
        for position in puzzle_positions:
            train_x.append(_features(position["fen_before"]))
            train_bag_ids.append(bag_index)
    if not train_x:
        raise ValueError("No eligible training solver positions found")
    missing_training_classes = sorted(TACTIC_THEMES - set(training_theme_counts))
    if missing_training_classes:
        raise ValueError(f"Training data do not cover all target classes: {missing_training_classes}")
    train_matrix = np.vstack(train_x)
    model = SequenceMILClassifier(target_classes, c=1.0, max_iter=1000)
    model.fit_sequences(train_matrix, np.asarray(train_bag_ids, dtype=np.int32),
                        np.vstack(train_targets), np.asarray(train_bag_weights, dtype=np.float64))
    joblib.dump(model.to_state(), output_dir / "tactic_detector.joblib", compress=3)

    heldout_rows = [row for row in sequences if row["partition"] == "heldout"]
    predictions_by_puzzle: dict[str, set[str]] = defaultdict(set)
    heldout_records: list[dict[str, Any]] = []
    score_path = output_dir / "heldout_position_scores.csv"
    with score_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["puzzle_id", "move_index", "group_id",
            "puzzle_rating_band", "puzzle_tactic_labels_json", "top_tactic", "top_score",
            "class_scores_json", "evaluation_eligible", "predicted_tactics_json",
            "threshold_fallback_used"])
        writer.writeheader()
        for sequence in heldout_rows:
            puzzle_id = sequence["puzzle_id"]
            truth = set(json.loads(sequence["tactic_labels_json"]))
            puzzle_positions = positions_by_puzzle[puzzle_id]
            if not puzzle_positions:
                continue
            matrix = np.vstack([_features(position["fen_before"]) for position in puzzle_positions])
            scores = model.predict_proba(matrix)
            for position, score_vector in zip(puzzle_positions, scores):
                best_index = int(np.argmax(score_vector))
                label = str(model.classes_[best_index])
                score_map = {str(theme): float(score_vector[class_index[theme]] * 100.0)
                             for theme in target_classes}
                relative_cutoff = max(score_map.values()) * DEFAULT_POSITION_THRESHOLD / 100.0
                predicted_tactics = {theme for theme, value in score_map.items()
                                     if value >= relative_cutoff}
                threshold_fallback = not predicted_tactics
                if threshold_fallback:
                    predicted_tactics.add(label)
                predictions_by_puzzle[puzzle_id].update(predicted_tactics)
                writer.writerow({"puzzle_id": puzzle_id, "move_index": position["move_index"],
                    "group_id": sequence["group_id"], "puzzle_rating_band": sequence["puzzle_rating_band"],
                    "puzzle_tactic_labels_json": json.dumps(sorted(truth)), "top_tactic": label,
                    "top_score": f"{float(score_vector[best_index] * 100.0):.6f}",
                    "class_scores_json": json.dumps(score_map, separators=(",", ":")),
                    "evaluation_eligible": int(bool(truth) and bool(puzzle_positions)),
                    "predicted_tactics_json": json.dumps(sorted(predicted_tactics)),
                    "threshold_fallback_used": int(threshold_fallback)})
            if truth and puzzle_positions:
                predicted = predictions_by_puzzle[puzzle_id]
                heldout_records.append({"puzzle_id": puzzle_id, "group_id": sequence["group_id"],
                                        "truth": truth, "predicted": predicted,
                                        "previously_structurally_ineligible": bool(
                                            sequence["target_count_exceeds_solver_positions"])})

    actual_sets = [record["truth"] for record in heldout_records]
    model_sets = [record["predicted"] for record in heldout_records]
    prevalence_label = sorted(TACTIC_THEMES,
                              key=lambda label: (-training_theme_counts[label], label))[0]
    average_training_tag_count = float(np.mean([
        len(json.loads(sequence_by_id[puzzle_id]["tactic_labels_json"]))
        for puzzle_id in train_puzzles]))
    prevalence_tag_count = max(1, int(round(average_training_tag_count)))
    prevalence_tags = set(sorted(TACTIC_THEMES,
                                 key=lambda label: (-training_theme_counts[label], label))[:prevalence_tag_count])
    baseline_sets = [set(prevalence_tags) for _ in heldout_records]
    single_label_baseline_sets = [{prevalence_label} for _ in heldout_records]
    model_metrics = _set_metrics(actual_sets, model_sets)
    baseline_metrics = _set_metrics(actual_sets, baseline_sets)
    single_label_baseline_metrics = _set_metrics(actual_sets, single_label_baseline_sets)
    per_label = {label: _binary_metrics(actual_sets, model_sets, label)
                 for label in sorted(TACTIC_THEMES)}
    baseline_per_label = {label: _binary_metrics(actual_sets, baseline_sets, label)
                          for label in sorted(TACTIC_THEMES)}
    intervals = _bootstrap_intervals(heldout_records, sorted(TACTIC_THEMES), seed)

    position_predictions: list[dict[str, Any]] = []
    threshold_fallback_positions = 0
    for row in csv.DictReader(score_path.open(encoding="utf-8")):
        if row["evaluation_eligible"] == "1":
            tags = set(json.loads(row["puzzle_tactic_labels_json"]))
            position_predictions.append({"puzzle_id": row["puzzle_id"], "tags": tags,
                "values": json.loads(row["class_scores_json"]),
                "predicted_tactics": set(json.loads(row["predicted_tactics_json"])),
                "fallback_used": row["threshold_fallback_used"] == "1"})
            threshold_fallback_positions += row["threshold_fallback_used"] == "1"
    threshold_results = {}
    for threshold in (25.0, 40.0, 50.0, 60.0, DEFAULT_POSITION_THRESHOLD, 85.0, 90.0):
        predictions_by_threshold: dict[str, set[str]] = defaultdict(set)
        for item in position_predictions:
            relative_cutoff = max(item["values"].values()) * threshold / 100.0
            position_tags = {label for label, score in item["values"].items()
                             if score >= relative_cutoff}
            if not position_tags:
                position_tags.add(max(item["values"], key=item["values"].get))
            predictions_by_threshold[item["puzzle_id"]].update(position_tags)
        actual_at_threshold = [record["truth"] for record in heldout_records]
        predicted_at_threshold = [predictions_by_threshold[record["puzzle_id"]]
                                  for record in heldout_records]
        metrics_at_threshold = _set_metrics(actual_at_threshold, predicted_at_threshold)
        selected_positions = [item for item in position_predictions
                              if any(value >= max(item["values"].values()) * threshold / 100.0
                                     for value in item["values"].values())]
        predicted_links = [(item, label) for item in position_predictions
                           for label, value in item["values"].items()
                           if value >= max(item["values"].values()) * threshold / 100.0]
        compatible_links = sum(label in item["tags"] for item, label in predicted_links)
        threshold_results[str(threshold)] = {
            "positions_with_at_least_one_tactic": len(selected_positions),
            "eligible_positions": len(position_predictions),
            "position_coverage": len(selected_positions) / len(position_predictions)
                                 if position_predictions else 0.0,
            "predicted_position_tactic_links": len(predicted_links),
            "weak_tag_compatible_links": compatible_links,
            "weak_tag_compatibility": compatible_links / len(predicted_links)
                                     if predicted_links else 0.0,
            "puzzle_tag_set_metrics": metrics_at_threshold,
        }
    default_position_links = [(item, label) for item in position_predictions
                              for label in item["predicted_tactics"]]
    default_compatible_links = sum(label in item["tags"] for item, label in default_position_links)
    default_positions_with_prediction = sum(bool(item["predicted_tactics"])
                                             for item in position_predictions)
    report = {
        "model_version": MODEL_VERSION,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "database": str(database_path),
        "position_schema_version": POSITION_SCHEMA_VERSION,
        "target_vocabulary": sorted(TACTIC_THEMES),
        "target_count": len(TACTIC_THEMES),
        "seed": seed,
        "split": {"partition_source": "puzzle_split", "group_integrity": "all positions kept with source puzzle and leakage group",
                  "train_puzzles_eligible": len(train_puzzles),
                  "heldout_puzzles": sum(row["partition"] == "heldout" for row in sequences),
                  "heldout_tag_set_evaluable": len(heldout_records),
                  "train_previously_structurally_ineligible_included": sum(
                      bool(sequence_by_id[puzzle_id]["target_count_exceeds_solver_positions"])
                      for puzzle_id in train_puzzles),
                  "heldout_previously_structurally_ineligible_included": sum(
                      record["previously_structurally_ineligible"] for record in heldout_records)},
        "training": {"method": "sequence-level multi-instance binary tag-presence loss with independent per-position sigmoid outputs",
                     "sequence_aggregation": "noisy-OR: 1 - product(1 - position_probability) for each tactic over all solver positions in a puzzle",
                     "optimizer": "SciPy L-BFGS-B with analytic gradients", "C": 1.0,
                     "max_iter": model.max_iter, "optimization": model.optimization_,
                     "feature_schema": list(FEATURE_NAMES), "feature_count": len(FEATURE_NAMES),
                     "training_solver_positions": len(train_x),
                     "training_theme_puzzle_counts": dict(sorted(training_theme_counts.items())),
                     "position_label_assignment": "none; puzzle theme sets supervise the sequence jointly and do not assign a target class to individual positions",
                     "weighted_loss": "Each puzzle's sequence loss is weighted by 1/tactic_label_count; no artificial position-level class weights are used.",
                     "sample_weight_by_puzzle_label_count": puzzle_weight_by_label_count,
                     "puzzle_weighting_effect": "A one-theme puzzle contributes total sequence weight 1.0; a two-theme puzzle contributes 0.5; generally total puzzle weight is the inverse of its target-theme count."},
        "baseline": {"method": "multi-label training-prevalence baseline; predict the K most frequent training puzzle themes at every position, where K is the rounded mean number of themes per eligible training puzzle",
                     "selected_labels": sorted(prevalence_tags), "selected_label_count": prevalence_tag_count,
                     "mean_training_tag_count": average_training_tag_count,
                     "metrics": baseline_metrics, "per_label": baseline_per_label,
                     "single_most_common_label_baseline": {"selected_label": prevalence_label,
                         "metrics": single_label_baseline_metrics}},
        "heldout_evaluation": {"reference_standard": "puzzle-level theme set; weak supervision, not independently verified local labels",
                               "eligibility": "nonempty target set with at least one solver decision position; multiple target themes may apply to one position",
                               "model_metrics": model_metrics, "baseline_metrics": baseline_metrics,
                               "per_label": per_label, "group_bootstrap": intervals,
                               "position_prediction_weak_tag_compatibility": {
                                   "threshold_percent": DEFAULT_POSITION_THRESHOLD,
                                   "compatible_tactic_links": default_compatible_links,
                                   "predicted_tactic_links": len(default_position_links),
                                   "link_compatibility_rate": (default_compatible_links / len(default_position_links)
                                                               if default_position_links else 0.0),
                                   "positions_with_at_least_one_prediction": default_positions_with_prediction,
                                   "eligible_positions": len(position_predictions),
                                   "position_coverage": (default_positions_with_prediction / len(position_predictions)
                                                         if position_predictions else 0.0),
                                   "threshold_fallback_positions": int(threshold_fallback_positions)},
                               "score_threshold_coverage": threshold_results,
                               "score_calibration": "independent sigmoid scores are reported as per-tactic percentages and do not sum to 100; they are not calibrated probabilities",
                               "position_prediction_threshold_percent": DEFAULT_POSITION_THRESHOLD,
                               "threshold_rule": "include every class whose score is at least this percentage of the highest class score for that position",
                               "multiple_tactics_per_position": True,
                               "minimum_tactics_per_position": 1,
                               "threshold_fallback": "if no tactic score meets the configured threshold, assign the highest-scoring tactic"},
        "exclusions_and_limits": [
            "Empty-tag puzzles remain in the database and receive held-out scores, but are excluded from positive-tag set metrics because no no-tactic target is trained.",
            "The sequence-level noisy-OR objective is an assumption about how a puzzle theme can appear across positions; puzzle tags still do not verify local position labels.",
            "Independent per-tactic outputs permit multiple tactic tags at one position; a top-score fallback guarantees at least one predicted tactic per solver position, but puzzle-level tags still do not establish local assignments.",
            "Puzzle solution move agreement and puzzle-tag recovery do not establish objective move quality or game-position transfer.",
            "Groups are the resampling unit for uncertainty; the intervals describe this held-out puzzle sample, not full chess populations.",
        ],
        "artifacts": {"model": "artifacts/tactic_detector.joblib",
                      "heldout_position_scores": "artifacts/heldout_position_scores.csv",
                      "report_json": "artifacts/tactic_detector_evaluation.json",
                      "report_markdown": "artifacts/tactic_detector_evaluation.md"},
    }
    report_path = output_dir / "tactic_detector_evaluation.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    _write_markdown(report, output_dir / "tactic_detector_evaluation.md")
    return report


def _write_markdown(report: dict[str, Any], path: Path) -> None:
    """Write a concise readable evaluation report."""
    evaluation = report["heldout_evaluation"]
    metrics = evaluation["model_metrics"]
    baseline = report["baseline"]["metrics"]
    lines = ["# Phase 4: Tactic Detector Evaluation", "",
             f"Generated: {report['created_at_utc']}", "",
             "## Method", "",
             f"Trained 41 independent per-position sigmoid outputs with a sequence-level noisy-OR multi-instance loss on {report['training']['training_solver_positions']:,} solver positions from {report['split']['train_puzzles_eligible']:,} eligible training puzzles. Inputs use {report['training']['feature_count']} board features; each puzzle loss is weighted by the inverse of its tag count. Puzzle tags supervise sequence presence; no tactic is assigned to an individual training position. Optimizer converged: {report['training']['optimization']['success']} after {report['training']['optimization']['iterations']} iterations.", "",
             "## Held-out puzzle tag-set results", "",
             f"Eligible held-out puzzles: {metrics['puzzle_count']:,}. At a {report['heldout_evaluation']['position_prediction_threshold_percent']:.0f}% of the top per-position score, model exact-set recovery: {metrics['exact_set_correct']:,}/{metrics['puzzle_count']:,} ({metrics['exact_set_accuracy']:.1%}); multi-label prevalence baseline: {baseline['exact_set_correct']:,}/{baseline['puzzle_count']:,} ({baseline['exact_set_accuracy']:.1%}).",
             f"Model micro-F1: {metrics['micro_f1']:.3f}; macro-F1: {metrics['macro_f1']:.3f}. Group-bootstrap 95% intervals: macro-F1 {evaluation['group_bootstrap']['macro_f1_95_ci']}, exact-set accuracy {evaluation['group_bootstrap']['exact_set_accuracy_95_ci']}.",
             "The model is below the baseline on exact-set recovery at the default threshold. Its uncertainty interval overlaps the baseline point estimate, so this evaluation does not establish an improvement.", "",
             "These are puzzle-tag recovery results under weak sequence supervision. They are not locally verified position accuracy, objective move-quality validation, or evidence of transfer to ordinary games.", "",
             "## Multi-label threshold sensitivity", "",
             "| Relative cutoff from top position score | Predicted tactics per eligible position | Exact tag-set recovery |", "|---:|---:|---:|"]
    for threshold in (50.0, 75.0, 90.0):
        threshold_report = evaluation["score_threshold_coverage"][str(threshold)]
        per_position = threshold_report["predicted_position_tactic_links"] / threshold_report["eligible_positions"]
        threshold_metrics = threshold_report["puzzle_tag_set_metrics"]
        lines.append(f"| {threshold:.0f}% | {per_position:.2f} | {threshold_metrics['exact_set_correct']}/{threshold_metrics['puzzle_count']} ({threshold_metrics['exact_set_accuracy']:.1%}) |")
    lines.extend(["", "## Per-label metrics", "",
                  "| Tactic | Held-out puzzle support | Precision | Recall | F1 |", "|---|---:|---:|---:|---:|"])
    for label, values in report["heldout_evaluation"]["per_label"].items():
        lines.append(f"| `{label}` | {values['support']} | {values['precision']:.3f} | {values['recall']:.3f} | {values['f1']:.3f} |")
    lines.extend(["", "## Rare and unsupported labels", "",
                  "Labels with no held-out positive support: " + ", ".join(
                      f"`{label}`" for label, values in report["heldout_evaluation"]["per_label"].items()
                      if values["support"] == 0) + ".",
                  "Each tactic has an independent percentage score per position; scores do not sum to 100 and are not calibrated probabilities. The decoder threshold is relative to each position's top score and always includes at least the top tactic. Empty-tag puzzles receive scores but do not enter positive-tag set metrics.", "",
                  "## Artifacts", "",
                  "- `artifacts/tactic_detector.joblib` — fitted classifier",
                  "- `artifacts/heldout_position_scores.csv` — all held-out solver-position class scores",
                  "- `artifacts/tactic_detector_evaluation.json` — complete metrics, support, intervals, and run settings",
                  "- `artifacts/tactic_detector_evaluation.md` — this summary", ""])
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    """Parse CLI arguments and run Phase 4 training."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path("data/processed/project.sqlite"))
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts"))
    parser.add_argument("--manifest", type=Path, default=Path("data/processed/provenance_manifest.json"))
    parser.add_argument("--seed", type=int, default=1800)
    args = parser.parse_args()
    report = train_detector(args.database, args.output_dir, args.seed)
    if args.manifest.is_file():
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        metrics = report["heldout_evaluation"]["model_metrics"]
        manifest["phase4_tactic_detector"] = {
            "status": "complete", "model_version": report["model_version"], "seed": args.seed,
            "train_puzzles_eligible": report["split"]["train_puzzles_eligible"],
            "heldout_tag_set_evaluable": report["split"]["heldout_tag_set_evaluable"],
            "training_structurally_ineligible_included": report["split"]["train_previously_structurally_ineligible_included"],
            "heldout_structurally_ineligible_included": report["split"]["heldout_previously_structurally_ineligible_included"],
            "model_exact_set_accuracy": metrics["exact_set_accuracy"],
            "baseline_exact_set_accuracy": report["baseline"]["metrics"]["exact_set_accuracy"],
            "position_prediction_threshold_percent": DEFAULT_POSITION_THRESHOLD,
            "optimizer_converged": report["training"]["optimization"]["success"],
            "optimizer_iterations": report["training"]["optimization"]["iterations"],
            "artifacts": report["artifacts"],
            "position_labels": "none assigned during training; puzzle-level theme sets supervise sequence presence and do not verify local labels",
        }
        args.manifest.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"train_puzzles": report["split"]["train_puzzles_eligible"],
                      "heldout_tag_set_evaluable": report["split"]["heldout_tag_set_evaluable"],
                      "train_previously_structurally_ineligible_included": report["split"]["train_previously_structurally_ineligible_included"],
                      "heldout_previously_structurally_ineligible_included": report["split"]["heldout_previously_structurally_ineligible_included"],
                      "model_exact_set_accuracy": report["heldout_evaluation"]["model_metrics"]["exact_set_accuracy"],
                      "baseline_exact_set_accuracy": report["baseline"]["metrics"]["exact_set_accuracy"]}, indent=2))


if __name__ == "__main__":
    main()
