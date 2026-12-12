# 6. Simulation, Alternatives, and Decision Package

**File Purpose:** Addresses the rubric's simulation/alternatives criterion: represented world, verification/validation, sensitivity, objectives, constraints, trade-offs, recommendation, and decision authority.

## Represented world and purpose

- **Consequential question:** Given one chess game, to what extent can the prototype surface candidate tactical strengths and possible weaknesses by presenting tactic-label hypotheses alongside Stockfish move analysis, so the player can identify areas for further chess improvement?
- **Input and states:** One PGN mainline. Each analyzed state is the board before a ply, with ply number, side to move, played move, and optional PGN player/rating metadata.
- **Output:** Candidate tactic label(s), uncalibrated model score(s), legal candidate move(s), played move context, and abstention/unsupported reason. The user decides whether a flag is tactically meaningful.
- **Assumptions:** Puzzle solution moves are operational puzzle answers, not proof of best play elsewhere. Puzzle and auto-filled position tags are weak labels. The current hybrid model scored 17.4% exact-set accuracy against held-out auto-labels, below both the sequence model (18.0%) and position-label prevalence baseline (19.5%). No reliable game-position accuracy has been established.
- **Out of scope:** Rating conversions, player-band aggregates, cross-game reports, study recommendations, causal claims, and definitive claims that a tactic was missed or that an engine move is objectively best.

## Verification, validation, and replication

| Activity | Procedure | Result / acceptance condition |
|---|---|---|
| Input handling | Parse first PGN mainline; validate move legality; retain each pre-move board and played move | Implemented; 16 tests passed; 8-ply demo produced 8 position records |
| Tactic screening | Run saved detector with minimum and relative score cutoffs; abstain below score floor | Implemented; model comparison is below weak-label prevalence baseline, so not validated |
| Candidate moves | Generate Stockfish MultiPV lines and analyze played move at configured depth | Implemented through python-chess UCI API; Stockfish binary must be installed separately and supplied/on PATH |
| End-to-end review | Check known puzzle cases, at least one supplied-game position, and a no-supported-tactic/abstention case | Engine-backed demo completed with Stockfish 19; no independently adjudicated game sample or known human-verified negative case yet |
| Sensitivity / replication | Vary model score cutoff, Stockfish depth, MultiPV; repeat on independently selected games | Not completed; demo uses only cutoff 0.12, depth 12, MultiPV 3, and one game |
| Reproducibility | Record model artifact path, thresholds, engine version, depth/line count in invocation/report | Model path, cutoffs, Stockfish 19 binary path, depth, and MultiPV are recorded; engine binary hash and clean-machine reproduction are not recorded |

## Alternatives and trade-offs

| Option | Benefit | Cost / risk | Fit for deadline |
|---|---|---|---|
| Model-only position flags | Fastest integration with existing classifier | Current accuracy is weak; no move-to-tactic verification | Use only as exploratory candidate screening with abstention |
| Model flags plus engine lines | Gives the player concrete options to inspect | Engine lines do not establish that a tactic applies; binary dependency/settings | Implemented MVP; label engine output clearly |
| Human-only review worksheet | Avoids presenting weak model predictions as conclusions | Manual effort; less automated | Safest fallback if model integration cannot be validated in time |

## Objectives and constraints

- **Objective:** Produce a useful, inspectable shortlist of game positions for player study while preserving board/move traceability.
- **Constraints:** One PGN mainline; existing 41-label detector; no independent labeled game set; local Stockfish dependency; deadline-sized review; no remote upload, player ranking, or causal learning claim.
- **Trade-off:** Candidate coverage is favored over a demonstrated false-positive/false-negative optimum. The demo's seven-of-eight flagged positions and repeated `fork` label show that this choice is currently too permissive for any strength/weakness conclusion.

## Recommendation and decision authority

- **Recommendation:** Use the working one-game PGN CLI as a study-navigation aid. It surfaces model hypotheses and engine comparisons but does not validate tactical strengths or weaknesses. Avoid rating advice and definitive missed-tactic judgments.
- **Decision authority:** The player decides whether a report suggests a real tactical strength or improvement area. Accountable project owner/reviewer: student submitter, name and review sign-off to be completed.
- **Revise or withdraw when:** PGN parsing is unreliable, candidate moves are illegal, known positive cases are consistently missed, no-tactic positions produce unmanageable false positives, or users interpret scores as calibrated confidence or objective best-move claims.
