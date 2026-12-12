# Solver-position tactic annotation

This packet contains **74 puzzles** and **152 solver positions**. Every one of the 41 target tactics appears in at least three selected puzzles. In the 25 puzzles with exactly one tactic tag, that tag was copied to each still-pending position as `weak_auto_labeled`; this affected 36 rows. For two-position puzzles tagged with `sacrifice` and one or more mate patterns, mate-pattern tag(s) are assigned to both positions and `sacrifice` to position 1 (21 additional rows). For every single-position puzzle, all source target tags are assigned to its sole position. If every tag in a puzzle is a mate pattern, every mate tag is assigned to every position in that puzzle. A reviewed row stays reviewed only if its labels already match all source target tags; otherwise it is marked `weak_auto_labeled`. These are weak sequence-derived labels, not human-verified local position labels. In the exact three-tag combination `attraction`, `sacrifice`, and one mate pattern, all three go on position 1 and only the mate pattern goes on position 2. The editable file is `solver_position_annotations.csv`; use `selected_puzzles.csv` for the puzzle-level index and `tactic_coverage.csv` to find examples for each label.

## Fill in the annotation sheet

Open `solver_position_annotations.csv` in Excel, LibreOffice Calc, or another spreadsheet editor. Each row is one position immediately before the solver's listed solution move. The FEN already reflects the opponent's setup move.

Each row includes `puzzle_move_count`, the number of UCI moves in the full puzzle line including the opponent's setup move, plus `correct_next_move_san` and `correct_next_move_uci`. The latter are the puzzle's solver move immediately following the displayed position; this is the operational puzzle answer for annotation context, not proof that the move is objectively best in a different position.

You can also annotate interactively in a terminal from the project root:

```powershell
python src\annotate_positions.py
```

The CLI draws the board with Unicode chess-piece symbols, shows the correct next puzzle move, validates tactic names, and saves each answer to the CSV immediately. All puzzle tactic tags are displayed by default with each position, along with the full puzzle-line move count. These source tags are context, not confirmed local labels. Enter one or more tactic labels separated by semicolons. Enter `n` for no supported tactic, `u` for uncertain, `?` to list the 41 allowed labels, `s` to skip, or `q` to save and quit. Close the CSV in Excel or another editor while the CLI is running. The manifest checksum and progress counts update after each saved answer.

- Leave `review_status` as `pending` until you review the row. A `weak_auto_labeled` row contains labels propagated by a documented puzzle-sequence policy; it is not human-verified locally.
- If one or more tactics apply to this exact position and move, set `review_status` to `reviewed` and enter the exact label names in `reviewed_tactics`, separated by semicolons (for example, `fork;pin`).
- To review or correct a weak auto-label, run `python src\annotate_positions.py --include-auto-labeled`.
- If no supported tactic applies, set `review_status` to `no_supported_tactic` and leave `reviewed_tactics` blank.
- If the position is unclear, set `review_status` to `uncertain` and describe why in `reviewer_notes`.
- Do not change puzzle IDs, move indices, FENs, or source fields. `puzzle_tactic_tags_context_only` repeats the source puzzle tags. Single-position all-tags, single-tag, and two-position sacrifice-plus-mate propagation rules are documented in `annotation_manifest.json`; other multi-target puzzle tags remain context only unless covered by these policies.

The annotation vocabulary is the 41 tactic names in `docs/data_dictionary.md` under the motif and mate-pattern glossary. Multiple labels per position are allowed. Keep labels lowercase/camelCase exactly as shown there.

## Selected sample

The set was selected from the current frozen puzzle sample plus 4 valid puzzle records from the local raw Lichess archive. Selection is limited to puzzle ratings 1200–1999, popularity at least 80, and at least 10 plays. Puzzle rating is difficulty, not player rating. Source puzzle labels are only hints for selecting a diverse packet; the position-level annotation is yours to review.

The position FEN can be copied into a chess analysis board to inspect the diagram. The listed SAN/UCI move is the source solution move for context.

`annotation_manifest.json` records selection coverage, source provenance, and checksums. Keep a copy of the completed annotation CSV before regenerating this packet; the builder refuses to overwrite an existing annotation sheet.
