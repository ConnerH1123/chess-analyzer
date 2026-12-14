# Evidence and Reasoning — Phase 1 baseline

## Decision-first finding

The current repository is a source-data preparation and audit baseline, not a trained tactic detector. No model-performance or tactical-validity claim is made in this phase.

## Evidence available

The retained frozen sample contains 8,000 puzzles with 35,509 source puzzle-theme links and 1,000 games with 66,347 mainline moves. The normalized SQLite database now contains only `puzzle`, `puzzle_theme`, `game`, and `game_move`. The theme matrix is a wide descriptive representation; it retains puzzle-theme membership but not relational game/move context.

The puzzle archive source has a full-file hash. The 30,885,485,643-byte compressed PGN source was scanned/hashed for 536,883,200 bytes. That digest and retained sample are prefix-scoped, not representative evidence for the entire archive and not a full-file hash.

The Phase 1 audit records the actual table schema and constraints before and after the reset, row counts, source hashes and scopes, and repository cleanup. See `artifacts/phase1_codebase_data_audit.md` and `.json`.

## Limits

Source puzzle themes are assigned to puzzles, not individually verified board states. The processed sample does not currently contain position-level target labels, an approved training/validation protocol, or game-position ground truth. No precision, recall, chess-strength, or engine-validity claim can be made from this baseline.

The next modeling phase must define its target and reference standard before it produces training labels or reports model performance. Game-player `Elo` and puzzle difficulty `Rating` must remain separate.
