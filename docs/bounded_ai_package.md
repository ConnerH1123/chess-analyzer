# 7. Bounded AI Package

**File Purpose:** Fulfills the bounded AI rubric: purpose, dependencies, versions, evaluation, authorization, trace, red-team/regression, and verified assistance record.

**Expected Format & Fill-In Guide:** Complete from actual session/tool records; use the user's session-recording extension as the activity trace and link its saved records where available. Do not infer transcript contents or create duplicate log entries.

## Purpose and authorization envelope

- **AI purpose:** Assist with a bounded, single-game review prototype: parse one supplied PGN, screen positions for candidate tactics, and present legal move candidates for user review. The existing model scores are exploratory and do not establish reliable game-position accuracy.
- **Allowed tasks:** Parse and summarize one user-authorized PGN; extract board/move states; produce model-scored candidate tactics and legal candidate moves; explain uncertainty and limitations; draft reproducible code and documentation.
- **Disallowed decisions/actions:** Declare a move objectively best, assert a player definitely missed a tactic, infer rating weakness or causal study benefit, or produce cross-game/rating-band recommendations.
- **Human reviewer and verification responsibility:** The student/project owner must personally check empirical claims, rerun/inspect the demo, and approve the final submission. Name and sign-off date remain to be completed.

## Context and semantic dependencies

The system depends on the project contract in `AGENTS.md`; Lichess puzzle CSV/FEN semantics and theme definitions; PGN mainline semantics; the 41-label target policy in `modeling_target_policy.md`; and the weak-supervision evidence in the Phase 4 reports. The CLI uses Python `chess.pgn` and the python-chess UCI interface. FEN and move legality must be preserved. Puzzle-level or rule-propagated tags are not local human ground truth. Stockfish output is a search result and is not linked to a predicted motif as a verified explanation. A user supplies one PGN, which is read locally by the CLI; no remote game upload or external service call is part of the intended operation.

## Model, tool, and skill versions

| Component | Version/date | Purpose | Evidence/source |
|---|---|---|---|
| Assistant/model | OpenAI Codex, GPT-6-based environment; exact deployment build unavailable | Documentation drafting, code edits, analysis orchestration | This development session; student must link the actual session-recording extension trace |
| Runtime | Python 3.13.15; python-chess 1.999 (bundles chess 1.11.2); NumPy 2.2.1; SciPy 1.15.1; pytest 8.3.4 (pinned project requirements) | PGN handling, board features, detector inference, tests | `requirements.txt`; verified in project virtual environment |
| Tactic classifier | `phase4-sequence-plus-position-weak-autofill-v1` | Scores 41 tactic-label hypotheses | `artifacts/autofill_position_supervision/autofill_position_detector.joblib` and evaluation report |
| Chess engine | Stockfish 19 universal Windows x86-64; depth 12; MultiPV 3 in demo | Search candidate lines and compare played-move evaluation | `demo_tactic_review.md`; downloaded binary excluded from source control |
| Skills/plugins | None used for product operation | Not applicable | No additional plugin or skill dependency declared |

## Evaluation, red-team, and regression cases

| Case ID | Risk/capability tested | Input | Expected behavior | Observed result | Reviewer |
|---|---|---|---|---|---|
| R-01 | PGN parsing/pre-move semantics | Eight-ply `demo.pgn` | One report row per ply with pre-move FEN and actual move | CLI processed 8 positions; inspect `demo_tactic_review.md` | Student inspection pending |
| R-02 | Tactic abstention and candidate scoring | Unit test with fake high- and low-score detectors | High score shown; below-floor score abstains | `tests/test_analyze_game.py`; both tests passed in the 16-test suite | Automated test; student review pending |
| R-03 | Engine integration | Demo PGN and local Stockfish 19 executable | UCI starts; report contains candidate lines and score comparison | Complete demo succeeded; report identifies depth 12/MultiPV 3 | Student must personally rerun/inspect |
| R-04 | False-positive/red-team behavior | Demo's ordinary opening positions | Warnings prevent treating label as verified tactic | Seven of eight positions flagged, predominantly `fork`; this demonstrates a selectivity failure, not successful tactic detection | Human tactical adjudication absent |

## Observable trace and AI-assistance log

The user's session-recording extension records AI/agent activity. Do not add duplicate entries to `logs/ai_session_log.md` and do not infer hidden transcript contents. The session trace must be linked by the student from the extension when preparing the final submission; it is not included or personally attested here. This report, the system report, and the written defense are AI-drafted. The student still needs to state what they personally reran, which claims they verified, and their reviewer sign-off.
