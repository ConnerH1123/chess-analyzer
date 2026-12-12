# Phase 1: Modeling Target Policy

**Status:** This document defines the existing puzzle-training targets. The pivoted product is a one-game PGN review that uses the current detector only to screen candidate positions; the move-execution model and game-position validation are not implemented. The primary Phase 4 v3 model uses puzzle-level sequence supervision. A separate hybrid experiment adds policy-generated position tags, which are also weak labels. Neither training target constitutes human-verified local tactic ground truth. See the evaluation reports before interpreting candidates.

**Date recorded:** 2026-12-11  
**Inputs:** User's Phase 1 design decisions, the sourced theme glossary in `docs/data_dictionary.md`, and the Lichess puzzle FEN/move semantics documented in `docs/observation_semantics_representation.md`.

## 1. Training tasks and product scope

The training pipeline distinguishes two targets, but the time-bounded product is only a single-game candidate review. Position labels and move predictions in a supplied game remain unvalidated hypotheses:

1. **Tactic-at-position:** predict one or more tactic classes for a solver-decision position. In this project, “tactic” means a theme classified in the data dictionary as a **motif** or **mate pattern**.
2. **Tactic-use-by-move:** score a legal move at a position for whether it uses the predicted tactic. A puzzle solution move is an operational accepted move for that puzzle line. This does not establish objective best play in another position.

Puzzle difficulty rating remains metadata. It is not a player rating and does not identify a puzzle solver's strength.

## 2. Target vocabulary

Include every theme in the current glossary whose **kind classification** is Motif, Motif/context, Positional motif, or Mate pattern. Do not select a label merely because the descriptive sentence uses the word “motif”; for example, origin labels explicitly say they are not motifs. Exclude themes classified only as context, special move, outcome, length, or origin. Those fields may remain available as metadata but are not tactic targets.

The current target vocabulary is:

`advancedPawn`, `anastasiaMate`, `arabianMate`, `attackingF2F7`, `attraction`, `backRankMate`, `balestraMate`, `blindSwineMate`, `bodenMate`, `capturingDefender`, `clearance`, `collinearMove`, `cornerMate`, `defensiveMove`, `deflection`, `discoveredAttack`, `discoveredCheck`, `doubleCheck`, `dovetailMate`, `epauletteMate`, `exposedKing`, `fork`, `hangingPiece`, `hookMate`, `interference`, `intermezzo`, `killBoxMate`, `morphysMate`, `operaMate`, `pillsburysMate`, `pin`, `quietMove`, `sacrifice`, `skewer`, `smotheredMate`, `swallowstailMate`, `trappedPiece`, `triangleMate`, `vukovicMate`, `xRayAttack`, `zugzwang`.

This list has 41 target themes under the current glossary classification. If the glossary's classification changes or new themes appear, regenerate the list from the documented kind decisions and review the change. Do not include `mate`, `mateIn1`–`mateIn5`, `underPromotion`, `master`, `masterVsMaster`, `superGM`, or phase/outcome tags solely because their names or descriptions mention mate or tactics; they are classified as outcome, special move, length, context, or origin rather than motif/mate-pattern labels.

## 3. Position and move units

- Source puzzle FEN is before the opponent's setup move. Apply `Moves[0]` to reach the initial solver position.
- Create a training position immediately before each solver decision in the provided line. Given the setup move at index 0, solver moves are the subsequent alternating solver plies (normally UCI indices 1, 3, 5, ...). Keep opponent replies in the sequence as context, but do not treat them as solver tactic-use decisions.
- Do not create a tactic-decision row for the pre-setup FEN or a terminal board after the final solution move: neither is a solver-to-move decision position.
- A solver-decision position may receive multiple tactic labels. Return an independent score for each target class; scores need not sum to 100. The Phase 4 decoder selects every class scoring at least 75% of that position's highest score, guaranteeing at least the highest-scoring class. These are model-score percentages, not calibrated probabilities. Puzzle tags alone do not identify the local tactic labels.
- Each solver move in the source solution is marked as an **operational accepted solution move** for that puzzle line. The setup move and opponent replies are not solver-move positives. A move's exact tactic class is not independently known from the puzzle-level theme list.

## 4. Puzzle-level weak supervision and verification

For puzzle `p`, define its tactic set `T(p)` as the intersection of its source `Themes` with the 41 target themes above. Attach this set to the puzzle and link it to each solver-decision position and solver solution move as **weak puzzle-level supervision**. Do not describe that link as a verified position- or move-specific label.

The model may emit one or more selected tactics per solver-decision position. For a puzzle, define `P(p)` as the union of selected tactic classes across its solver-decision positions. The puzzle-level verification checks:

1. every expected solver-decision position has at least one selected class;
2. `P(p) == T(p)` for puzzles with a nonempty target set and at least one solver position; and
3. for each predicted position-tactic link, whether that tactic belongs to `T(p)` (weak puzzle-tag compatibility).

These checks assess coverage and recovery/compatibility with puzzle-level tags. They **do not** verify that the class is the correct tactic at that specific position. Position-level accuracy requires separately annotated position labels. Move-level tactic accuracy likewise requires reviewed position–move–tactic annotations. Report puzzle-level tag recovery separately from any future local-label accuracy.

If `T(p)` is empty, retain the puzzle and its metadata, but do not use it as a positive tactic puzzle under this policy. The Phase 2 `target_count_exceeds_solver_positions` flag records puzzles that were impossible to evaluate under the earlier one-class-per-position rule. With multi-label positions, those puzzles are included in Phase 4 training and tag-set evaluation when they have at least one solver position. Do not erase the historical flag or omit these records from provenance counts.

## 5. Negative examples and move acceptance

- At puzzle level, a target theme absent from `T(p)` is a **weak negative** for that puzzle. It is not proof that the tactic is absent from every position in the puzzle.
- A position prediction outside `T(p)` is a negative for weak puzzle-tag compatibility; a missed member of `T(p)` is a negative for tag recovery. Neither is a verified position-level false positive/negative without a local annotation.
- Every solver move in the provided solution line is accepted for the prototype's puzzle move target. Do not label unplayed legal alternatives as negative by default; a puzzle may have multiple valid continuations.
- A model that omits a tactic or whose selected class is outside `T(p)` fails the corresponding weak puzzle-level check. Confidence thresholds, calibration requirements, and abstention rules remain for later phases; until specified, do not count an abstention as a valid prediction.
- A “no supported tactic” class for ordinary game positions is not available from the curated puzzle tags alone. Define and label such cases in the separate game-transfer sample before measuring game-position detection.

## 6. Split and deferred choices

Phase 2 records source-game keys and duplicate-position keys. The implemented Phase 3 audit keeps all positions and moves from a puzzle together, groups puzzles sharing a tactical-position key or normalized source-game key, and assigns each group to one partition. It uses deterministic seed 1800 and aims for an 80/20 split within each puzzle-rating band. Every observed tactic type is required in training; held-out groups are selected only when their tactic labels also occur in training. Group integrity takes precedence if a group/band constraint prevents exact proportions; report achieved band counts. Current assignments are in `puzzle_split` and `artifacts/position_sequence_audit.md`.

Phase 4 v3 records these implementation choices: the position classifier uses 41 independent sigmoid outputs over piece occupancy by square, side to move, check, castling rights, en-passant file, and piece counts. Training aggregates each tactic's per-position scores into a puzzle-presence score with noisy-OR, `1 - product(1 - p(position, tactic))`, then minimizes weighted binary cross-entropy against the puzzle theme set. Each puzzle's sequence loss receives weight inverse to its tactic count; there are no fabricated position labels or additional class weights. SciPy L-BFGS-B optimizes the coefficients with an analytic gradient and L2 regularization (`C=1.0`). The decoder includes tags scoring at least 75% of the best score on that position, so it can emit multiple tags; a top-score fallback guarantees at least one. The prevalence baseline assigns the top `K` training themes to each position, with `K` equal to the rounded average number of training tags per eligible puzzle. Held-out primary results are puzzle-level theme-set recovery and per-theme puzzle metrics; uncertainty resamples leakage groups. Output scores are independent per-tactic percentages, do not sum to 100, and are not calibrated probabilities. Empty-tag puzzles are retained and scored but excluded from positive-tag set metrics; puzzles with more tags than positions are now included.

Still open for later phases: reviewed local position labels, a “no supported tactic” game-position label, improved weak-supervision objectives, rare-label handling beyond reporting support, score calibration and an operational abstention threshold, accepted-alternative move policy, engine version/settings, human-review protocol, and game-position label schema. These choices do not change the target vocabulary or puzzle-level weak-supervision rule above.

### Position-label training comparison

The separate `phase4-sequence-plus-position-weak-autofill-v1` experiment reuses the same board features, grouped split, independent sigmoid architecture, and 75% relative decoder. Its objective combines the original inverse-tag-count sequence noisy-OR loss (weight 0.5) with class-balanced binary cross-entropy (weight 0.5) on auto-labeled training positions only. Positions without an auto-fill are masked from the direct loss; classes without direct positive auto-labels receive no direct class loss. Sequence supervision remains active for all 41 tactic types. Evaluation uses exact set, top-1 label-in-set, micro-F1, and supported-label macro-F1 on held-out positions with auto-filled tags, comparing the existing sequence model and hybrid on the same positions. Uncertainty resamples leakage groups. The seed-1800 run produced 17.4% exact-set accuracy for the hybrid, 18.0% for sequence-only, and 19.5% for a position-label prevalence baseline over 1,558 held-out positions. The hybrid-minus-sequence difference was -0.6 percentage points (paired group-bootstrap 95% interval [-1.9, +0.5]), so this run does not establish an improvement. The reference labels are deterministic weak assignments from puzzle tags and sequence structure. Only 40 tactic labels had held-out positive support and only 39 had direct position-label positives in training; sequence supervision covered all 41. See `artifacts/autofill_position_supervision/autofill_position_training_evaluation.md` and `.json`.

## 7. Required training-data implementation outputs

Phase 2 must produce linked puzzle, role-tagged pre-move state, solver-position, and solver-move records containing source puzzle ID, source FEN, zero-based move index, side to move, board state before/after, applied move, target-vocabulary tag set, target provenance (`puzzle_weak` or later `position_reviewed`), puzzle band, source-game key, and duplicate-position key. It must emit explicit flags for empty target sets, sequences with no solver decisions, and puzzles whose target-set size exceeds their solver-position count. Split assignment is deferred to the grouped data-audit phase. No result should claim verified local tactic labels until reviewed local annotations exist.

## 8. One-game product boundary

The application accepts one PGN mainline and analyzes positions before each move. It may show the existing detector's candidate tactic scores and legal candidate moves, with abstentions and board context. The detector did not beat its weak position-label prevalence baseline, and the move-to-tactic relationship has not been validated. Do not claim a definite tactic opportunity, a missed tactic, or a best move. Rating-band summaries, player comparisons, and study recommendations are excluded from the pivot.
