# Puzzle Position and Grouped Split Audit

Generated: 2026-12-12T02:33:14.826839+00:00

## Split summary

- Train puzzles: 6,400
- Held-out puzzles: 1,600
- Target held-out fraction: 20.0%
- Leakage groups: 7,999
- Largest group: 2 puzzles
- Tactic labels absent from sample: 0
- Observed tactic labels absent from training: 0
- Held-out tactic labels unseen in training: 0

## Puzzle-rating band partition counts

| Band | Total | Train | Held out | Held-out share |
|---|---:|---:|---:|---:|
| 1200-1299 | 1,000 | 800 | 200 | 20.0% |
| 1300-1399 | 1,000 | 800 | 200 | 20.0% |
| 1400-1499 | 1,000 | 800 | 200 | 20.0% |
| 1500-1599 | 1,000 | 800 | 200 | 20.0% |
| 1600-1699 | 1,000 | 800 | 200 | 20.0% |
| 1700-1799 | 1,000 | 800 | 200 | 20.0% |
| 1800-1899 | 1,000 | 800 | 200 | 20.0% |
| 1900-1999 | 1,000 | 800 | 200 | 20.0% |

## Tactic support and training coverage

| Tactic | Puzzles | Groups | Train puzzles | Held-out puzzles | Train groups | Held-out groups |
|---|---:|---:|---:|---:|---:|---:|
| `advancedPawn` | 573 | 573 | 457 | 116 | 457 | 116 |
| `anastasiaMate` | 10 | 10 | 8 | 2 | 8 | 2 |
| `arabianMate` | 5 | 5 | 3 | 2 | 3 | 2 |
| `attackingF2F7` | 54 | 54 | 38 | 16 | 38 | 16 |
| `attraction` | 460 | 460 | 365 | 95 | 365 | 95 |
| `backRankMate` | 51 | 51 | 43 | 8 | 43 | 8 |
| `balestraMate` | 3 | 3 | 2 | 1 | 2 | 1 |
| `blindSwineMate` | 3 | 3 | 1 | 2 | 1 | 2 |
| `bodenMate` | 2 | 2 | 1 | 1 | 1 | 1 |
| `capturingDefender` | 87 | 87 | 69 | 18 | 69 | 18 |
| `clearance` | 110 | 110 | 91 | 19 | 91 | 19 |
| `collinearMove` | 10 | 10 | 8 | 2 | 8 | 2 |
| `cornerMate` | 12 | 12 | 8 | 4 | 8 | 4 |
| `defensiveMove` | 458 | 458 | 377 | 81 | 377 | 81 |
| `deflection` | 474 | 474 | 374 | 100 | 374 | 100 |
| `discoveredAttack` | 463 | 463 | 364 | 99 | 364 | 99 |
| `discoveredCheck` | 172 | 172 | 136 | 36 | 136 | 36 |
| `doubleCheck` | 58 | 58 | 48 | 10 | 48 | 10 |
| `dovetailMate` | 1 | 1 | 1 | 0 | 1 | 0 |
| `epauletteMate` | 27 | 27 | 22 | 5 | 22 | 5 |
| `exposedKing` | 291 | 291 | 225 | 66 | 225 | 66 |
| `fork` | 1,063 | 1,063 | 854 | 209 | 854 | 209 |
| `hangingPiece` | 262 | 262 | 216 | 46 | 216 | 46 |
| `hookMate` | 13 | 13 | 10 | 3 | 10 | 3 |
| `interference` | 47 | 47 | 36 | 11 | 36 | 11 |
| `intermezzo` | 127 | 127 | 108 | 19 | 108 | 19 |
| `killBoxMate` | 7 | 7 | 6 | 1 | 6 | 1 |
| `morphysMate` | 10 | 10 | 7 | 3 | 7 | 3 |
| `operaMate` | 60 | 60 | 47 | 13 | 47 | 13 |
| `pillsburysMate` | 34 | 34 | 29 | 5 | 29 | 5 |
| `pin` | 641 | 641 | 532 | 109 | 532 | 109 |
| `quietMove` | 262 | 262 | 211 | 51 | 211 | 51 |
| `sacrifice` | 720 | 720 | 574 | 146 | 574 | 146 |
| `skewer` | 170 | 170 | 132 | 38 | 132 | 38 |
| `smotheredMate` | 18 | 18 | 13 | 5 | 13 | 5 |
| `swallowstailMate` | 4 | 4 | 3 | 1 | 3 | 1 |
| `trappedPiece` | 165 | 165 | 127 | 38 | 127 | 38 |
| `triangleMate` | 9 | 9 | 6 | 3 | 6 | 3 |
| `vukovicMate` | 2 | 2 | 1 | 1 | 1 | 1 |
| `xRayAttack` | 40 | 40 | 27 | 13 | 27 | 13 |
| `zugzwang` | 91 | 91 | 71 | 20 | 71 | 20 |

## Interpretation limits

- Puzzle tags weakly supervise each solver-position sequence; they are not verified local position labels.
- Every observed tactic label is represented in training. A label confined to one indivisible group is kept wholly in training and has no held-out estimate.
- Held-out groups are selected only when every tactic on those puzzles is represented in training. No unseen tactic class is introduced by the held-out partition.
- Group integrity takes priority over exact per-band proportions; inspect the table for deviations from the 80/20 target.
- The report describes partition support, not classifier performance.
