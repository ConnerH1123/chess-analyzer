# Phase 4: Tactic Detector Evaluation

Generated: 2026-12-12T03:49:19.310291+00:00

## Method

Trained 41 independent per-position sigmoid outputs with a sequence-level noisy-OR multi-instance loss on 10,060 solver positions from 3,882 eligible training puzzles. Inputs use 859 board features; each puzzle loss is weighted by the inverse of its tag count. Puzzle tags supervise sequence presence; no tactic is assigned to an individual training position. Optimizer converged: True after 301 iterations.

## Held-out puzzle tag-set results

Eligible held-out puzzles: 961. At a 75% relative cutoff from the top per-position score, model exact-set recovery: 106/961 (11.0%); multi-label prevalence baseline: 123/961 (12.8%).
Model micro-F1: 0.222; macro-F1: 0.023. Group-bootstrap 95% intervals: macro-F1 [0.02034029675094125, 0.02568663198087988], exact-set accuracy [0.09157127991675339, 0.13165972944849114].
The model is below the baseline on exact-set recovery at the default threshold. Its uncertainty interval overlaps the baseline point estimate, so this evaluation does not establish an improvement.

These are puzzle-tag recovery results under weak sequence supervision. They are not locally verified position accuracy, objective move-quality validation, or evidence of transfer to ordinary games.

## Multi-label threshold sensitivity

| Relative cutoff from top position score | Predicted tactics per eligible position | Exact tag-set recovery |
|---:|---:|---:|
| 50% | 2.96 | 2/961 (0.2%) |
| 75% | 1.24 | 106/961 (11.0%) |
| 90% | 1.09 | 121/961 (12.6%) |

At the 75% default threshold, 535/2,517 (21.3%) of eligible positions receive multiple predicted tactics. The threshold comparison is sensitivity reporting, not a threshold selected from a separate validation set.

## Per-label metrics

| Tactic | Held-out puzzle support | Precision | Recall | F1 |
|---|---:|---:|---:|---:|
| `advancedPawn` | 116 | 0.309 | 0.621 | 0.413 |
| `anastasiaMate` | 2 | 0.000 | 0.000 | 0.000 |
| `arabianMate` | 2 | 0.000 | 0.000 | 0.000 |
| `attackingF2F7` | 16 | 0.000 | 0.000 | 0.000 |
| `attraction` | 95 | 0.000 | 0.000 | 0.000 |
| `backRankMate` | 8 | 0.000 | 0.000 | 0.000 |
| `balestraMate` | 1 | 0.000 | 0.000 | 0.000 |
| `blindSwineMate` | 2 | 0.000 | 0.000 | 0.000 |
| `bodenMate` | 1 | 0.000 | 0.000 | 0.000 |
| `capturingDefender` | 18 | 0.000 | 0.000 | 0.000 |
| `clearance` | 19 | 0.000 | 0.000 | 0.000 |
| `collinearMove` | 2 | 0.000 | 0.000 | 0.000 |
| `cornerMate` | 4 | 0.000 | 0.000 | 0.000 |
| `defensiveMove` | 81 | 0.286 | 0.123 | 0.172 |
| `deflection` | 100 | 0.000 | 0.000 | 0.000 |
| `discoveredAttack` | 99 | 0.000 | 0.000 | 0.000 |
| `discoveredCheck` | 36 | 0.000 | 0.000 | 0.000 |
| `doubleCheck` | 10 | 0.000 | 0.000 | 0.000 |
| `dovetailMate` | 0 | 0.000 | 0.000 | 0.000 |
| `epauletteMate` | 5 | 0.000 | 0.000 | 0.000 |
| `exposedKing` | 66 | 0.000 | 0.000 | 0.000 |
| `fork` | 209 | 0.222 | 1.000 | 0.363 |
| `hangingPiece` | 46 | 0.000 | 0.000 | 0.000 |
| `hookMate` | 3 | 0.000 | 0.000 | 0.000 |
| `interference` | 11 | 0.000 | 0.000 | 0.000 |
| `intermezzo` | 19 | 0.000 | 0.000 | 0.000 |
| `killBoxMate` | 1 | 0.000 | 0.000 | 0.000 |
| `morphysMate` | 3 | 0.000 | 0.000 | 0.000 |
| `operaMate` | 13 | 0.000 | 0.000 | 0.000 |
| `pillsburysMate` | 5 | 0.000 | 0.000 | 0.000 |
| `pin` | 109 | 0.000 | 0.000 | 0.000 |
| `quietMove` | 51 | 0.000 | 0.000 | 0.000 |
| `sacrifice` | 146 | 0.000 | 0.000 | 0.000 |
| `skewer` | 38 | 0.000 | 0.000 | 0.000 |
| `smotheredMate` | 5 | 0.000 | 0.000 | 0.000 |
| `swallowstailMate` | 1 | 0.000 | 0.000 | 0.000 |
| `trappedPiece` | 38 | 0.000 | 0.000 | 0.000 |
| `triangleMate` | 3 | 0.000 | 0.000 | 0.000 |
| `vukovicMate` | 1 | 0.000 | 0.000 | 0.000 |
| `xRayAttack` | 13 | 0.000 | 0.000 | 0.000 |
| `zugzwang` | 20 | 0.000 | 0.000 | 0.000 |

## Rare and unsupported labels

Labels with no held-out positive support: `dovetailMate`.
Each tactic has an independent percentage score per position; scores do not sum to 100 and are not calibrated probabilities. Threshold sensitivity, position coverage, and weak tag compatibility are available in the JSON report. Empty-tag puzzles receive scores but do not enter positive-tag set metrics.

## Artifacts

- `artifacts/tactic_detector.joblib` — fitted classifier
- `artifacts/heldout_position_scores.csv` — all held-out solver-position class scores
- `artifacts/tactic_detector_evaluation.json` — complete metrics, support, intervals, and run settings
- `artifacts/tactic_detector_evaluation.md` — this summary
