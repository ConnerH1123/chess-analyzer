# Chess Analyzer — Phase 3 data preparation

The Phase 1 cleanup removed the previous position-labeling workflow, annotation tables, model trainers, saved models, and single-game review implementation. Phase 2 adds a separate Stockfish-screened `noTactic` pool from retained games. Phase 3 prepares weak-label solver-position bags and leakage-safe splits as separate derived artifacts. No tactic model or game-review CLI is currently available.

The project goal remains a single-game chess review that can surface candidate tactical opportunities for user assessment. Phase 3 defines the data representation and split protocol; model training, a local helpfulness criterion, threshold calibration, and performance evaluation remain future work. Puzzle themes are weak puzzle-level labels, not position-level ground truth.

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

Phase 1 source preparation writes the frozen puzzle/game slices, normalized source tables, puzzle-theme matrix, and provenance manifest. That source-preparation command does not construct training bags or splits. If an existing processed database contains tables outside the four documented source-normalized tables, preparation stops with an actionable error instead of using or silently preserving them.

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

## Phase 3: solver-position bags and leakage-safe splits

Phase 3 derives variable-length bags of solver-to-move positions from the retained puzzle records and combines them with the separate Phase 2 `noTactic` examples. The source SQLite database remains read-only and retains only its four source-normalized tables. Puzzle themes stay weak puzzle-level labels; the Phase 3 artifacts do not claim per-position ground truth or train a model.

Run the deterministic preparation with:

```powershell
python -m src.prepare_phase3_data
```

The builder validates the source database schema and hash, the Phase 2 CSV hash and provenance, and each Phase 2 move line against `game_move`. It replays puzzle lines and keeps the board before each solver move, excluding the opponent setup and reply positions. Puzzles with no selected tactic theme are excluded; malformed rows are listed and excluded.

The target vector is 38-dimensional: the 37 Phase 2 motif/mate-pattern themes plus an explicit `noTactic` output. Source puzzle examples have one or more tactic targets; Phase 2 negative examples have all tactic targets off and `noTactic` on. A board is encoded as 17 binary planes with the side to move canonicalized as the solver. Dynamic collation pads only within a batch and provides a step mask. Length-normalized LogSumExp uses beta 4.0; padded step logits must be masked to negative infinity before pooling.

Groups are kept together by local source game ID, normalized source game URL, and any repeated piece-placement state across solver positions. The default split reserves a 20% group-stratified final holdout and applies five-fold group cross-validation to the remaining development data. Top-3, top-4, and top-5 constant-positive baselines use label frequencies from each training fold only. No-tactic examples retain their natural prevalence; they are not oversampled.

Outputs are stored under `data/derived/phase3/`:

- `boards.u8` — concatenated C-order uint8 position tensors, each shaped `(17, 8, 8)`.
- `examples.jsonl` — example IDs, source/leakage groups, tensor offsets, solver FENs, and 38-element targets.
- `splits.json` — final holdout IDs, development folds, per-partition counts, and fold-specific baselines.
- `validation_report.json` — malformed rows and unlabeled-target puzzles that were excluded.
- `manifest.json` — label/channel order, split policy, source provenance, counts, and artifact hashes.

This phase creates inputs and split definitions only; it does not fit thresholds, train a model, or evaluate tactical accuracy. The retained puzzle sample has at most eight solver decision positions per bag, although the representation supports longer bags.
