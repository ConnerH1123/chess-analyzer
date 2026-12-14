# Chess Analyzer — Phase 2 negative-position curation

The Phase 1 cleanup removed the previous position-labeling workflow, position-sequence tables, model trainers, saved models, and single-game review implementation. Phase 2 adds a separate Stockfish-screened `noTactic` pool from the retained games. No tactic model or game-review CLI is currently available.

The project goal remains a single-game chess review that can surface candidate tactical opportunities for user assessment. The training method, local helpfulness criterion, and evaluation protocol have not yet been selected. Puzzle themes are source puzzle-level metadata; they are not position-level labels.

## Preserved data

- `data/frozen/puzzles.csv`: bounded puzzle records from the immutable Lichess puzzle archive.
- `data/frozen/games.pgn`: bounded games sampled from the compressed PGN source prefix.
- `data/processed/project.sqlite`: source-normalized `puzzle`, `puzzle_theme`, `game`, and `game_move` tables only.
- `data/processed/puzzle_theme_matrix.csv`: a wide puzzle-by-theme representation for descriptive use.
- `data/processed/provenance_manifest.json`: source hashes, scan scope, filters, and source-table counts.

The raw archives remain on the SD card at the documented `D:\chess_data\raw\` paths. Preparation streams compressed inputs and never writes a decompressed copy of the full PGN archive. The current PGN sample/hash covers only a 512 MiB compressed prefix and is not representative of the full monthly archive; its prefix hash must not be described as a full-file hash.

## Environment and source preparation

Python 3.11 or newer is required. From PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

To reproduce the bounded frozen sample, with the original compressed archives available:

```powershell
python src\cli.py --seed 1800 --puzzles-per-band 1000 --game-limit 1000 --games-per-band 125 --game-scan-mib 512
```

Override source paths with `--puzzle-source` and `--pgn-source` if needed. The default game scan is capped at 512 MiB of compressed input. `--game-scan-mib 0` scans the full compressed PGN stream; `--hash-full-game-source` computes a full-file hash but does not decompress the archive to disk.

Preparation writes the frozen puzzle/game slices, normalized source tables, puzzle-theme matrix, and provenance manifest. It does not construct position-level labels, sequences, or train/heldout splits. If an existing processed database contains tables outside the four documented source-normalized tables, preparation stops with an actionable error instead of using or silently preserving them.

## Audits and current status

The Phase 1 code/data audit is in `artifacts/phase1_codebase_data_audit.md` and `.json`. Field types, keys, provenance, source-table nullability, and rating semantics are documented in `docs/data_dictionary.md`.

Run the source-data audit with:

```powershell
python src\audit_data.py
```

Run the focused checks with:

```powershell
python -m pytest
```

The Phase 1 audit records what was inspected and removed. Model implementation and evaluation remain future work; the Phase 2 engine-screened negative pool is not position-level ground truth and makes no performance claim.

## Phase 2: screened no-tactic examples

The Phase 2 builder creates a separate, puzzle-shaped pool tagged with the single machine-readable theme token `noTactic` (display name: “No tactic”). It uses the retained `game_move` positions and the local Stockfish binary at `stockfish\stockfish-windows-x86-64-universal.exe`; it does not modify frozen files or `project.sqlite`.

Run the full deterministic pass from PowerShell:

```powershell
python -m src.build_no_tactic_positions
```

By default, the builder processes every saved game with moves, selects at most one stream per game, and writes:

- `data/derived/no_tactic_positions.csv` — puzzle-compatible columns and actual game moves.
- `data/derived/no_tactic_provenance.json` — source-game groups, engine decisions/configuration, selection coverage, and hashes.

The default per-position engine limit is 0.05 seconds. The examples use the actual game continuation, with the FEN before the opponent setup move and that move first in `Moves`. Puzzle-only metadata such as `Rating` and `NbPlays` stays blank; game-player Elo is retained separately in provenance. The theme is a shallow Stockfish-screening result, not verified ground truth. Read the Phase 2 section of `docs/data_dictionary.md` for target themes, thresholds, uniqueness, quota, and limitations.

For a bounded smoke run, use `--max-games` and write to separate test paths, for example:

```powershell
python -m src.build_no_tactic_positions --max-games 8 --output data\derived\smoke_positions.csv --provenance data\derived\smoke_provenance.json
```
