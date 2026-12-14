# Phase 1 Codebase and Data Audit

**Status:** Complete — clean source-data baseline established on 2026-12-14.  
**Scope:** Read-only inspection of source provenance and SQLite schema, removal of retired derived/model resources, and verification of the retained source tables. No raw archive was scanned or modified for this audit.

## Decision

The project now contains the frozen puzzle/game sample and the four normalized source tables only. The previous position-sequence, position-linked label, split, training, and game-review implementation has been removed. No tactic model or game-review application is available. The next modeling method remains undecided.

## Current code and data flow

- `src/cli.py` invokes deterministic bounded preparation in `src/prepare_data.py`.
- Preparation streams compressed sources, writes frozen slices, normalizes puzzle/game records into SQLite, and writes the wide theme matrix and provenance manifest.
- `build_representations` now creates only `puzzle`, `puzzle_theme`, `game`, and `game_move`. It rejects unexpected tables before rebuilding rather than allowing unknown derived tables to enter the new baseline.
- `src/audit_data.py` audits the frozen puzzle/game slices and writes the exploratory audit and its manifest summary.
- `tests/test_pipeline.py` checks deterministic sampling, filters, source-only schema output, and rejection of an unexpected existing table without modifying it.
- The game-review CLI, annotation tools, position-sequence/split builders, model trainers, their tests, and their derived artifacts have been removed from the current tree. Git history was not rewritten.

## Source provenance and limits

| Source | Original size | Bytes hashed | Hash scope | SHA-256 |
|---|---:|---:|---|---|
| `D:\chess_data\raw\lichess_db_puzzle.csv.zst` | 311,006,374 | 311,006,374 | Full | `5ca83388981ff2f480ebc2e18f532bef820ec89312ec0583cd5c19a9d52ef12a` |
| `D:\chess_data\raw\lichess_db_standard_rated_2026-11.pgn.zst` | 30,885,485,643 | 536,883,200 | Compressed prefix | `878bb2c052cc09c34146d65305b6ab27162af1970a39c19fb02e9ceee99c9fb5` |

The frozen sample contains 8,000 puzzle rows and 1,000 PGN games. The PGN scan and hash cover a capped 512 MiB compressed prefix, not the full monthly archive; neither the digest nor sample represents the full file. No full PGN decompression was performed. Raw sources remain immutable on the SD card.

## SQLite schema before cleanup

The inspected pre-cleanup database had nine tables. Source-table row counts were preserved. The five removed derived tables contained:

| Removed table | Rows before cleanup |
|---|---:|
| `puzzle_position` | 39,398 |
| `puzzle_position_tactic` | 19,075 |
| `puzzle_sequence` | 8,000 |
| `puzzle_sequence_error` | 0 |
| `puzzle_split` | 8,000 |

The prior `puzzle_position_tactic` rows were weak puzzle-theme links; they were not human-reviewed position labels. All derived rows and structures were removed from the working database as requested.

## Retained SQLite schema

The live database has exactly four tables. `PRAGMA integrity_check` returned `ok`; `PRAGMA foreign_key_check` returned no rows.

| Table | Rows | Primary key | Nullability and foreign-key summary |
|---|---:|---|---|
| `puzzle` | 8,000 | `puzzle_id TEXT PRIMARY KEY` | `fen`, `moves_uci`, `rating` are `NOT NULL`; metadata fields `rating_deviation`, `popularity`, `plays`, `game_url`, `opening_tags`, `daily_date` are nullable. SQLite reports the text primary-key column with `notnull=0`; all retained IDs are populated. |
| `puzzle_theme` | 35,509 | (`puzzle_id`, `theme`) | Both columns `NOT NULL`; `puzzle_id` references `puzzle(puzzle_id)`. |
| `game` | 1,000 | `game_id INTEGER PRIMARY KEY` | `headers_json` and `pgn` are `NOT NULL`. |
| `game_move` | 66,347 | (`game_id`, `ply`) | `game_id`, `ply`, `side`, `player_rating`, `player_rating_band`, `uci`, `san`, `fen_before`, and `fen_after` are `NOT NULL`; `player_name` is nullable. `game_id` references `game(game_id)`. |

No additional `CHECK` constraints exist on these four source-normalized tables. Exact DDL, full `PRAGMA table_info` output, indexes, and foreign-key metadata are in `phase1_codebase_data_audit.json`.

## Label, identity, and time semantics

The frozen puzzle `Themes` values are source puzzle-level tags and can overlap. They do not label individual positions or prove that a tactic is helpful. Puzzle `Rating` is a difficulty measure; PGN player Elo is game-time rating metadata and is not interchangeable with it. Puzzle FEN is before the opponent setup move, with `Moves[0]` as that setup move. The retained normalized database does not expand puzzle lines into position rows.

Puzzle IDs are source keys. `game_id` is a local sequential key; `ply` is one-based and runs across both sides. The matrix representation has 72 observed theme columns and preserves puzzle-theme membership, but not move/game relational structure.

## Verification and remaining boundary

The preparation path no longer imports or invokes a position-sequence builder. It writes the `source-normalized-v1` schema and records its SQLite SHA-256 in the manifest. Focused tests cover this schema boundary and ensure unsupported tables are rejected before writes.

This audit makes no claim about model accuracy, tactical validity, or game-position transfer. The next phase must define the training target, reference standard, helpfulness criteria, and evaluation split before generating derived labels or model outputs.
