# Project Instructions

## Objective and current phase

The eventual product is a single-game chess review that accepts one user-supplied PGN and presents candidate tactical opportunities for user assessment. Puzzle difficulty `Rating` and game-player `Elo` are distinct and must never be conflated.

The source tables remain at the clean Phase 1 baseline. Phase 2 provides a separate builder for heuristic Stockfish-screened `noTactic` game streams; these are not human-verified position labels. Phase 3 prepares puzzle-level weak-label bags, 38 target outputs, board encodings, and group-safe splits as derived artifacts; it does not add annotation tables to SQLite or train a model. No tactic model or game-review CLI is active. Do not restore the retired annotation schema or game-review implementation. Model architecture beyond the Phase 3 input/pooling contract and later inference policy remain future work.

## Data sources and handling

Immutable raw inputs are on the SD card:

- `D:\chess_data\raw\lichess_db_puzzle.csv.zst`
- `D:\chess_data\raw\lichess_db_standard_rated_2026-11.pgn.zst`

Never modify these inputs or decompress the full PGN archive to disk. Use streaming decompression and record source size, hash, and hash scope. The current PGN sample/hash is from a capped compressed prefix; never present it as a full-archive sample or full-file hash.

Preserve the frozen slices and normalized source records. `data/processed/project.sqlite` contains only `puzzle`, `puzzle_theme`, `game`, and `game_move`. Source puzzle themes are puzzle-level metadata, not human-verified position labels. Do not add position-linked labels or training artifacts to this database without an explicit design decision.

## Engineering standards

- Make small, typed, testable changes and preserve existing source-data semantics.
- Keep generated artifacts under documented `data/` or `artifacts/` locations.
- Use deterministic seeds and pinned dependencies for reproducible sampling/training.
- Add focused pytest coverage for new behavior and schema contracts.
- Surface missing-source, schema, and malformed-record failures clearly.
- Do not claim that puzzle tags, engine analysis, or exploratory game scores establish tactical accuracy or chess strength.
- Update directly related documentation when behavior changes.

## Collaboration and evidence

- Before editing, provide a concise plan naming affected files and outputs.
- Do not duplicate AI session entries in `logs/ai_session_log.md`; the session-recording extension is authoritative.
- Mark AI-drafted material and do not claim user verification of empirical findings.
- `AGENTS.md` is the canonical project-specific agent guidance.
