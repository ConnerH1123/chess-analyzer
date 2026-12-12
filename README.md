# Chess Tactic Single-Game Review Prototype

Portfolio submission is organized against the assignment in [`docs/portfolio_submission_map.md`](docs/portfolio_submission_map.md). The decision-first report is [`docs/system_report.md`](docs/system_report.md).

## Objective and prototype boundary


> **Consequential question:** Given one chess game, to what extent can the prototype surface candidate tactical strengths and possible weaknesses by presenting tactic-label hypotheses alongside Stockfish move analysis, so the player can identify areas for further chess improvement?

The application analyzes one PGN mainline, preserving the board before each move, side to move, played move, and ply. It reports candidate tactic labels and candidate legal moves; the user decides whether a flag is tactically meaningful. Game ratings are display metadata only. Rating conversions, cross-game rating-band comparisons, general study recommendations, and claims about player ability are out of scope.

The current puzzle-trained models are exploratory. Their reference labels are puzzle-level or policy-generated weak labels, and their results do not establish local game-position accuracy. On held-out auto-labeled positions, the hybrid model scored 17.4% exact label-set accuracy, below the sequence-only model (18.0%) and the position-label prevalence baseline (19.5%). The MVP must present candidate flags and abstentions, not definitive missed tactics or best-move claims. See `artifacts/autofill_position_supervision/autofill_position_training_evaluation.md`.

### Single-game review (MVP)

Run the CLI against a PGN file. By default it reviews the first game's mainline and both players' turns, writes a Markdown report next to the PGN, screens tactic labels with the saved hybrid detector, and asks Stockfish for up to three candidate lines at depth 12 when the engine executable is available:

```powershell
python src\analyze_game.py path\to\game.pgn
```

To select a side, choose a report path, or adjust the engine/search and screening settings:

```powershell
python src\analyze_game.py path\to\game.pgn --side white --output reports\game_review.md --stockfish "C:\path\to\stockfish.exe" --depth 14 --multipv 3 --min-score 0.12
```

Use `--help` for all options. The default model is `artifacts/autofill_position_supervision/autofill_position_detector.joblib`; `--model` can point to another compatible saved detector. Each report includes the pre-move board/FEN, actual played move, candidate tactic labels and uncalibrated scores, Stockfish principal variations, and an engine score comparison for the played move. If Stockfish is not on PATH and `--stockfish` is omitted, the report still contains model screening and legal played-move context, and the CLI explains how to enable engine analysis.

### Demo game

`demo.pgn` is an 8-ply game selected from the prepared public Lichess sample. With the Stockfish archive extracted into the project root's `stockfish\` directory, run the complete demo with:

```powershell
.\.venv\Scripts\python.exe src\analyze_game.py demo.pgn --stockfish ".\stockfish\stockfish-windows-x86-64-universal.exe" --output demo_tactic_review.md
```

The generated report is `demo_tactic_review.md`. The extracted `stockfish\` directory and downloaded ZIP are listed in `.gitignore` so the 100 MB engine is not accidentally added to a source repository; keep the ZIP as a local backup.

The classifier always ranks the 41 supported labels, so the CLI abstains when the best uncalibrated score is below 0.12; it then includes up to three labels above both that floor and 75% of the top score. This cutoff is a display choice, not a validated decision threshold. In the 8-ply demo it surfaced labels on 7/8 positions, predominantly `fork`; this is a warning about model usefulness, not evidence that those positions contain forks. Stockfish's best lines are move candidates, not proof that the associated tactic is present. The model has not been validated on ordinary game positions and did not beat the weak-label prevalence baseline; use every flag as a prompt for human review.

The frozen puzzle database, split, models, and auto-label artifacts already exist; the pivot does not require scanning the full PGN archive or adding rating-band data.

The current chess rules and PGN toolkit is [python-chess](https://python-chess.readthedocs.io/en/latest/); its PGN API reads games and mainlines and its UCI engine API talks to a Stockfish executable. The Phase 4 prototype uses NumPy and SciPy's [L-BFGS-B optimizer](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.minimize.html) for the sequence-level noisy-OR objective. The [Stockfish documentation](https://official-stockfish.github.io/docs/stockfish-wiki/Stockfish-FAQ.html) describes `MultiPV` candidate lines and cautions that search depth does not guarantee every move was examined. [Download Stockfish](https://stockfishchess.org/download/) separately from the project dependencies and pass its executable path with `--stockfish` if it is not on PATH.

## Quickstart

Requires Python 3.11 or newer. In PowerShell from the repository root:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Raw archives stay on the SD card at `D:\chess_data\raw\`. The preparation code streams the Zstandard inputs and writes bounded slices to `data/frozen/`; it never writes a decompressed copy of the PGN archive.

## Reproduce the background training/reference sample (optional for the one-game MVP)

The one-game review can use the existing prepared artifacts. Run this section only when reproducing or refreshing the training/reference corpus.

```powershell
python src\cli.py --seed 1800 --puzzles-per-band 1000 --game-limit 1000 --games-per-band 125 --game-scan-mib 512
```

Override source paths with `--puzzle-source` and `--pgn-source` if the SD card uses another drive letter. Local archives are preferred. `--download-puzzles` acquires the public Lichess puzzle archive only when explicitly requested. To download a game archive, provide both `--download-games --download-games-url URL`; full monthly PGNs are very large, so use the local compressed archive whenever possible. Downloads stream to a `.partial` file, print byte/elapsed progress, and preserve that partial file on failure so a later run can resume where the server supports HTTP Range.

Preparation has no wall-clock cutoff. Its work remains bounded by `--puzzles-per-band`, `--game-limit`, and `--game-scan-mib` (512 MiB default); progress includes elapsed time. Puzzle extraction streams the source and uses a bounded reservoir independently in each 100-point puzzle-difficulty band from 1200–1299 through 1900–1999. The default target is 1,000 puzzles per band (8,000 total), enough to create a nominal 80/20 split later, but availability is not guaranteed. Games are streamed from compressed PGN, with headers checked before move trees are built; both players must have game-time ratings within 1200–1999 and the estimated 40-move time budget must be at least 180 seconds. Game reservoirs are stratified by each player's own 100-point band, so cross-band games contribute to both players' bands. Each sampled PGN retains the original game headers, sides, ratings, and move sequence. SQLite also contains one `game_move` row per played move with game ID, ply, side, player name, game-time rating and 100-point band, UCI/SAN, and the pre-move FEN. Player appearance counts use each player's own band, regardless of the opponent's band. `--games-per-band` records the desired player-appearance count per band (default 125); this is a coverage target, not a promise. The manifest reports actual counts and any gaps.

Set `--game-scan-mib 0` to scan the full compressed archive; this can take a long time. By default the PGN hash covers only the compressed prefix read during filtering; `--hash-full-game-source` reads the remaining bytes solely to complete the full-file hash and can add substantial time. The manifest always distinguishes `full` and `prefix` hash scope, records full source size, scan cap and bytes, filters, seed, band counts, elapsed time, and completion status. If a bounded PGN scan stops before reaching target counts, increase `--game-scan-mib` and rerun with the same seed; outputs are regenerated from immutable sources. If a download is partial, rerun the same explicit download command and inspect whether the server resumes the `.partial` transfer. Puzzle FEN semantics are retained: validation applies the first UCI move as the opponent's setup move before the solver's position. Puzzle source rows preserve rating and all labels/themes.

Current outputs:

- `data/frozen/puzzles.csv` and `data/frozen/games.pgn`: bounded reproducible slices.
- `data/processed/project.sqlite`: normalized source tables, move-level game records, and Phase 2 role-tagged puzzle positions, solution moves, weak tactic links, and sequence errors.
- `data/processed/puzzle_theme_matrix.csv`: binary puzzle-by-theme view; see the data dictionary for translation losses.
- `data/processed/provenance_manifest.json`: source fingerprints, filters, seed, and counts.
- `artifacts/position_sequence_audit.json` and `.md`: position coverage, grouped split, and tactic-label support report.

Preparation builds the Phase 2 puzzle sequence tables automatically. To rebuild only those tables from an existing normalized database, run:

```powershell
python src\build_puzzle_positions.py --database data\processed\project.sqlite --manifest data\processed\provenance_manifest.json
```

The builder preserves source puzzle tables, emits one pre-move state per source UCI move, marks setup/solver/opponent-reply roles, and weakly links each puzzle's tactic tags to its solver-decision rows. It retains source-game and duplicate-position keys for the later grouped split. Empty target sets, puzzles that exceeded the original one-tag-per-position capacity, missing solver decisions, and invalid sequences are counted and recorded explicitly.

To audit the position sequences and assign leakage-controlled train/held-out partitions, run:

```powershell
python src\audit_position_data.py --database data\processed\project.sqlite --manifest data\processed\provenance_manifest.json --output-dir artifacts --seed 1800 --heldout-fraction 0.2
```

The Phase 3 split keeps all records from a puzzle together and joins puzzles sharing a normalized source-game or tactical-position key. It prioritizes having every observed tactic type represented in training, then aims for an 80/20 split by puzzle-rating band. The audit reports achieved counts, rare labels without held-out support, and any labels absent from the frozen sample.

Train the Phase 4 tactic detector and evaluate puzzle-level tag recovery with:

```powershell
python src\train_tactic_detector.py --database data\processed\project.sqlite --output-dir artifacts --manifest data\processed\provenance_manifest.json --seed 1800
```

Phase 4 trains independent sigmoid scores for all 41 tactics using a sequence-level noisy-OR multi-instance loss. The full puzzle theme set supervises the combined solver-position predictions; training assigns no tactic label to an individual position. Positions may receive multiple tags. The decoder includes all tags scoring at least 75% of that position's top score, with the top score always included. Each puzzle's loss is weighted inversely by its number of target tags. The model is compared with a multi-label training-prevalence baseline, evaluated on held-out puzzle tag recovery, and accompanied by uncertainty intervals from leakage-group bootstrap. It also includes puzzles previously excluded because they had more tags than positions: 130 in training and 32 held out. Scores are independent per-tactic percentages and do not sum to 100. At the default threshold, exact-set recovery is 11.03% versus the baseline's 12.80%; micro-F1 is 0.222 versus 0.176. Puzzle tags remain weak sequence-level reference labels. Read the report's caveats before interpreting the scores.

An additional experiment trains with the generated position auto-tags while retaining the sequence loss so all 41 classes remain represented. Run it with `python src\train_autofill_position_detector.py`. On 1,558 held-out positions labeled by the auto-fill rules, exact tag-set accuracy was **17.4%** for the hybrid model, **18.0%** for the sequence-only model, and **19.5%** for a position-label prevalence baseline. The hybrid model's change versus sequence-only was **-0.6 percentage points**; its paired leakage-group bootstrap interval was **[-1.9, +0.5] points**, including zero. This run did not improve exact-set accuracy. These scores measure recovery of weak, policy-generated position labels—not independently verified tactic accuracy. See `artifacts/autofill_position_supervision/autofill_position_training_evaluation.md` and its JSON for support, per-label metrics, and limitations.

## Manually annotate tactic positions

The annotation packet is in `data/annotation/`. It has 74 puzzles with 152 solver-decision positions; each of the 41 tactics appears in at least three selected puzzles. In 25 single-tactic puzzles, the source tag was copied to each still-pending position as `weak_auto_labeled` (36 rows). In two-position puzzles tagged with `sacrifice` and one or more mate patterns, mate-pattern tags were assigned to both positions and `sacrifice` to position 1 (21 additional rows). Previously reviewed rows are preserved unless a more specific requested policy overrides them; an overridden row is marked `weak_auto_labeled`. These are weak sequence-derived labels, not verification of the local positions. For the exact three-tag combination `attraction`, `sacrifice`, and one mate pattern in a two-position puzzle (2 puzzles here), all three go on position 1 and only the mate pattern goes on position 2. Other multi-tag puzzle labels remain context only unless covered by these policies. The editable spreadsheet file is `solver_position_annotations.csv`, with one row per position and fields for reviewed tactics and notes. Multiple tactic names can be entered with semicolons. Set `review_status` to `reviewed`, `no_supported_tactic`, or `uncertain` as appropriate. Open `data/annotation/ANNOTATION_GUIDE.md` for instructions and `tactic_coverage.csv` to find puzzle examples for a theme. Four rare-theme puzzles supplement the frozen sample from the local raw Lichess puzzle archive. The packet manifest records counts and checksums. The builder will refuse to overwrite the editable sheet.

To annotate one position at a time in the terminal, run `python src\annotate_positions.py`. It draws the board with Unicode chess-piece symbols, displays all puzzle tactic tags and the complete puzzle-line move count by default, shows the correct next move, validates labels, and saves each response immediately to the annotation CSV. The move count includes the opponent's setup move. Use `--include-auto-labeled` to review or correct weak auto-labels. Enter `?` at the prompt to list allowed labels, `n` for no supported tactic, `u` for uncertain, `s` to skip, or `q` to quit. Keep the CSV closed in spreadsheet software while annotating so the CLI can safely update it.

To apply the documented weak auto-fill rules to every applicable puzzle in the processed database and count position support per tactic, run `python src\apply_database_autofill.py`. The generated files are under `data/annotation/database_autofill/`. This is a separate machine-generated worksheet; it does not overwrite the hand-annotation sheet. The current 8,000-puzzle processed sample yields 7,995 pre-tagged positions across 3,262 puzzles. **40 of 41 tactic types have at least two pre-tagged positions**; `blindSwineMate` has one. Considering distinct puzzle support, 38 of 41 have at least two puzzles; `blindSwineMate`, `dovetailMate`, and `vukovicMate` do not. These remain weak sequence-derived labels, and the SQLite database is a processed sample rather than the full public Lichess archive.

The prepared rated-game sample is background data only. The pivoted MVP takes one user-supplied game and does not need another archive scan.

## Development and deliverables

The Lichess label glossary and training-target semantics are in `docs/data_dictionary.md` and `docs/modeling_target_policy.md`. The one-game PGN parser, detector screening, Stockfish integration, and Markdown report are implemented in `src/analyze_game.py`. Remaining work is a human review of representative reports and completion of the portfolio defense/rubric items. Do not extend this pivot into rating-band or study-guide analysis. Run focused checks with `python -m pytest` when validating code changes. Rubric documentation is under `docs/`. AI and agent activity is recorded by the user's session-recording extension; do not add duplicate entries to `logs/ai_session_log.md`.

## Audit the frozen sample

After data preparation, run `python src\audit_data.py`. This writes `artifacts/exploratory_audit.md` and `.json`, checks puzzle themes/ratings/missingness and game Elo/date/header coverage, and adds audit scope and limitations to `data/processed/provenance_manifest.json`. The audit and PGN date/hash scope describe the background corpus, not the one-game product input.

Primary deliverable guides: `docs/charter_and_registry.md`, `docs/observation_semantics_representation.md`, `docs/data_dictionary.md`, `docs/evidence_and_reasoning.md`, `docs/simulation_and_decision.md`, `docs/bounded_ai_package.md`, `docs/feedback_responsibility_revision.md`, and `docs/written_defense_outline.md`.

The Phase 1 target policy is `docs/modeling_target_policy.md`; it defines the target vocabulary, position/move units, weak label checks, and unresolved implementation choices for later phases.
