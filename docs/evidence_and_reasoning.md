# 5. Evidence and Reasoning Package

**File Purpose:** Records current puzzle-model evidence and the implementation/limits of the pivoted single-game review. Existing evaluations concern weak puzzle/auto-fill labels; game-position validation remains incomplete.

**Expected Format & Fill-In Guide:** Use decision-first claims, exact sample sizes, source paths, and evidence artifacts. Do not treat descriptive puzzle/game differences as causal findings.

## Decision-first finding

The deliverable is a working CLI for one user-supplied PGN game. `src/analyze_game.py` parses the first mainline, screens each selected pre-move position with the saved detector, and writes a Markdown report with board context and Stockfish analysis when the executable is available. Existing puzzle and game corpora are supporting material; rating-band analysis and a study guide are out of scope.

Current model evidence argues for a cautious candidate-screening demo, not a validated tactic detector. On 1,558 held-out positions labeled by policy-generated auto-tags, the hybrid model scored 17.4% exact tag-set accuracy, versus 18.0% for the sequence-only model and 19.5% for the prevalence baseline. The paired group-bootstrap interval for the hybrid-minus-sequence difference was -1.9 to +0.5 percentage points. These labels are weak and do not establish game-position accuracy. The historical exploratory audit below describes an earlier data snapshot; regenerate it only if current corpus summaries are needed.

## Exploratory audit and baseline

Reproducible audit code: `src/audit_data.py`. Machine-readable and rendered outputs: `artifacts/exploratory_audit.json` and `artifacts/exploratory_audit.md`. The audit reads frozen data and records a summary and explicit limits in `data/processed/provenance_manifest.json`.

**Snapshot warning:** The table below reproduces the earlier audit snapshot (5,000 puzzles rated 1800–2000, and a 5,000 MiB PGN prefix). Do not treat these counts as the current frozen-data audit. The current manifest records the expanded puzzle bands and a 512 MiB game scan; regenerate the audit to produce comparable current evidence.

| Check/metric | Definition | Result | N/denominator | Evidence artifact |
|---|---|---:|---:|---|
| Frozen puzzle schema | Exact 11 expected CSV fields | Pass | 5,000 rows | `artifacts/exploratory_audit.json` |
| Puzzle rating | Min / median / max | 1,800 / 1,905 / 2,000 | 5,000 | same |
| Puzzle field missingness | Empty `OpeningTags`; empty `DailyDate`; all other fields complete | 4,041; 4,989; 0 respectively | 5,000 each | same |
| Puzzle theme coverage | Unique tags and multi-label links | 68 tags; 22,297 links | 5,000 puzzles | same |
| `quietMove` baseline | Number tagged; themes can overlap | 296 (5.92%) | 5,000 puzzles | same |
| `endgame` baseline | Number tagged; themes can overlap | 2,289 (45.78%) | 5,000 puzzles | same |
| `defensiveMove` baseline | Number tagged; themes can overlap | 477 (9.54%) | 5,000 puzzles | same |
| Player Elo ranges | White / Black min, median, max | White: 1,100 / 1,263 / 1,400; Black: 1,100 / 1,261 / 1,400 | 1,000 games each | same |
| Game rating filter | Both ratings present and in 1100–1400 | Pass | 1,000 games | same |
| Selected PGN header missingness | Date, both Elos, TimeControl, Result, Event, ECO | 0 missing in each field | 1,000 games each | same |
| Game date coverage | Valid dates and distinct days in sample | 1,000 dates; 6 days; Nov 1–6, 2026 | 1,000 games | same |
| Source-prefix scan | Scanned games / qualifying games / retained sample | 16,085,688 / 1,778,136 / 1,000 | 5,000 MiB compressed prefix | provenance manifest |

The most frequent puzzle tags are `middlegame` (2,498), `crushing` (2,448), and `endgame` (2,289). These are descriptive tag frequencies, not estimates of the frequency of mistakes in full games. The overlap between tags means theme percentages do not sum to 100%.

The 11 nonempty puzzle `DailyDate` values represent 11 distinct UTC dates, from 2021-05-18 to 2026-05-05. `DailyDate` is an epoch-millisecond timestamp, not a date-formatted string; it is optional in this export. See the [field explanation](https://waqarkalim.com/blog/lichess-puzzle-database) and the Lichess [database documentation](https://database.lichess.org/).

### Baseline interpretation

These historical counts describe curated puzzle and sampled game records. They do not identify tactics in a supplied game. Puzzle themes can seed candidate labels, but game positions require human review before candidate-detection accuracy can be claimed.

### Phase 2 position-sequence build

The Phase 2 builder `src/build_puzzle_positions.py` populated the normalized SQLite database and recorded counts in `data/processed/provenance_manifest.json`. It expanded all 8,000 puzzle lines into 39,398 pre-move states: 8,000 setup states, 19,699 solver-decision positions, and 11,699 opponent-reply states. It created 19,075 puzzle-level weak tactic links and recorded zero sequence errors. Structural flags identify 3,157 puzzles with no target-vocabulary label and 162 for which the target-set size exceeds the solver-position count; 4,681 are structurally eligible for exact puzzle-tag set recovery. A SQLite foreign-key check returned no violations. These counts verify expansion and schema linkage only; they are not local position-label accuracy or model performance. The Phase 3 section records the subsequent grouped split.

### Phase 3 grouped split and support audit

`src/audit_position_data.py` grouped all positions per puzzle, then joined puzzles sharing a normalized source-game key or tactical-position key. The current 8,000 puzzles form 7,999 groups: one pair shares a tactical-position key, and no source-game key links multiple sampled puzzles. The deterministic seed-1800 split assigns 6,400 puzzles to training and 1,600 to held out, exactly 800/200 in each of the eight puzzle-rating bands. All 41 target themes occur in the sample and are represented in training; no held-out tactic label is unseen in training. `dovetailMate` has one indivisible source group, so it remains in training and has no held-out estimate. These are partition/support facts, not model metrics. Full per-label counts and evaluation limitations are in `artifacts/position_sequence_audit.md` and `.json`.

### Phase 4 weakly supervised position detector

The current detector is implemented in `src/train_tactic_detector.py` (`phase4-sequence-multilabel-noisy-or-v3`, seed 1800). Training uses 10,060 solver positions from 3,882 eligible training puzzles and all 41 classes. Independent per-position sigmoid outputs are trained through sequence-level noisy-OR tag presence, so each puzzle's tag set supervises all of its solver positions jointly and no arbitrary local labels are assigned. Each puzzle's sequence loss is weighted by the inverse of its tactic-tag count. The SciPy L-BFGS-B optimizer converged after 301 iterations. This run includes 130 puzzles previously excluded because they had more tags than solver positions. The 1,600 held-out puzzles yield 3,943 solver positions; 961 nonempty puzzles are eligible for tag-set recovery, including the 32 previously excluded by the single-label constraint.

At the default relative threshold of 75% of each position's highest class score, the model exactly recovered 106/961 held-out puzzle theme sets (11.03%) versus 123/961 (12.80%) for the multi-label training-prevalence baseline. Model tag-set micro-F1 was 0.222 versus 0.176; macro-F1 was 0.023 versus 0.009. The 300-replicate group-bootstrap 95% interval for exact-set recovery was 9.16%–13.17%, overlapping the baseline point estimate. Multiple tactics were predicted at 535/2,517 (21.3%) eligible held-out positions. At a 90% relative threshold, tag-set exact recovery was 121/961 (12.59%), with 2,737 predicted position-tactic links; this is threshold sensitivity, not a threshold selected from a separate validation set. The outputs demonstrate that multi-tag predictions are represented, but do not show that each position's tactic labels are locally correct. These results do not establish game transfer or local tactic accuracy. Full per-label metrics and settings are in `artifacts/tactic_detector_evaluation.json` and `.md`.

## Remaining validation and submission work

1. **Independent game labels:** Review multiple games and label tactic and move applicability independently; record false positives, misses, unsupported cases, and reviewer agreement.
2. **Sensitivity and portfolio:** Compare reasonable score thresholds, Stockfish depths, and MultiPV values; resample/evaluate at the game level. Complete the student-verified defense, video, trace, owner, and AI-assistance declaration as mapped in `portfolio_submission_map.md`.

The existing puzzle-rating split is training/evaluation infrastructure only. The one-game MVP makes no player-rating-band, cross-game, or study-recommendation claims.

### End-to-end demo evidence

The 8-ply `demo.pgn` was analyzed with Stockfish 19, depth 12, MultiPV 3. The CLI produced eight position reports, each with pre-move board/FEN and the played move, and the engine-backed report contains candidate lines and played-move evaluation comparisons. The model emitted at least one tactic label for seven of the eight positions, predominantly `fork`, including ordinary opening positions. This is a selectivity warning, not confirmation that the positions contain forks. This one selected game is a software integration example and contributes no independently labeled accuracy estimate. See [`demo_tactic_review.md`](../demo_tactic_review.md).

## Uncertainty and causal limits

The puzzle model reports grouped-bootstrap intervals, including the recent paired interval for the weak position-label comparison. No game-position performance interval exists because no game positions have been independently labeled or scored. Predictions within a game are dependent; future uncertainty calculations must resample by game. This project no longer makes study-effect or rating-band claims. Puzzle-solution agreement is an operational reference for puzzle evaluation, not independent proof of optimal play in a game.

## Failure limits and red flags

The following audit-specific details describe the earlier audit snapshot, not the current frozen files, unless explicitly stated otherwise. The current manifest records a 512 MiB prefix scan, 1,000 games, player-rating coverage across 1200–1999, and no full PGN hash. Regenerate the audit before using current date, header, or metric summaries.

- The earlier audited game sample is a seeded reservoir sample from the first 5,000 MiB of the compressed PGN stream. Neither that prefix sample nor the current 512 MiB prefix sample is a random sample of the full monthly archive.
- The earlier audit reports 2026-11-01 through 2026-11-06 only. Those dates must not be assumed for the current regenerated sample.
- The current PGN manifest hash covers only the first 536,883,200 bytes. The full compressed source is 30,885,485,643 bytes; the digest must not be cited as a full-file SHA-256.
- `DailyDate` and `OpeningTags` are frequently empty (99.78% and 80.82% respectively) and should not be treated as required attributes.
- The existing game sample has no independently verified tactic labels or move-quality outcomes. It cannot validate the one-game flags; the MVP must remain candidate-only and disclose this limit.
