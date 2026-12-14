# Observation, Semantics, and Representation — Phase 1

## Domain and retained observations

The project retains bounded Lichess puzzle records and standard rated PGN game records. The eventual product objective is a single-game review, but its model and review application are not part of the current clean baseline.

The puzzle CSV has one record per puzzle. Its FEN is before the opponent's setup move; the first UCI move is that setup move. Themes are puzzle-level source tags and may overlap. They do not independently label each position in a solution.

The PGN is a sequence of games with variable headers and ordered mainline moves. In SQLite, `game_id` is a local key; `game_move.ply` is a one-based move index across both sides. Each game move records side, player rating, UCI/SAN, and FEN before and after the move.

Puzzle `Rating` is a difficulty score. PGN player `WhiteElo`/`BlackElo` values are game-time ratings. They are different measures and must not be treated as paired values or interchangeable features.

## Provenance and source scope

Raw compressed sources are immutable and remain on the SD card. The puzzle archive has a full-source hash. The PGN file is 30,885,485,643 bytes; the current sample and digest cover a 536,883,200-byte compressed prefix only. The prefix hash must never be reported as a full-source hash or the sample as representative of the monthly archive.

See `data/processed/provenance_manifest.json` for paths, sizes, digests, filters, scan scope, and counts. The Phase 1 audit records the live SQLite schema and reset result.

## Representations

`data/processed/project.sqlite` is the normalized relational representation with four tables: `puzzle`, `puzzle_theme`, `game`, and `game_move`. Foreign keys connect puzzle themes to puzzles and game moves to games. The puzzle-theme matrix is a materially different wide representation: one row per puzzle and one binary column per observed source theme. It supports theme counts but drops relational move/game structure.

The data dictionary documents field types, nullability, keys, and missing-value conventions. No position-sequence, position-label, or partition representation is retained in the current database.
