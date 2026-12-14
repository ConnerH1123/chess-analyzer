# Chess Analyzer — Phase 1 data reset

The repository is being reset before a new tactic-model training method is designed. The previous position-labeling workflow, position-sequence tables, model trainers, saved models, and single-game review implementation have been removed. No tactic model or game-review CLI is currently available.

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

The Phase 1 audit records what was inspected and removed. Training design, engine labeling, model implementation, and game-position evaluation remain future work; no performance claim is made by this reset.
