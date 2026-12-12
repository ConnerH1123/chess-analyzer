# 4. Observation, Semantics, and Representation Package

## Domain and observation

The product is a single-game PGN review. For each position before a move, the prototype screens for supported tactic labels and presents Stockfish candidate moves/evaluations with enough board and move context for the user to inspect. The consequential question is: given one chess game, to what extent can the prototype surface candidate tactical strengths and possible weaknesses by presenting tactic-label hypotheses alongside Stockfish move analysis, so the player can identify areas for further chess improvement?

The existing puzzle corpus, grouped split, and tactic models are supporting assets, not proof of game-position accuracy. Puzzle and policy-generated position labels are weak references. The recent hybrid model reached 17.4% exact tag-set accuracy on held-out auto-labeled positions, below the sequence model at 18.0% and the position-label prevalence baseline at 19.5%. The single-game output therefore remains exploratory, requires human judgment, and must not present suggestions as definitive missed tactics or best moves.

The user supplies one PGN mainline. Analyze both sides by default unless a side is selected, retain each pre-move board, side to move, played move, and ply, and report the candidate labels, legal candidate moves, scores, and abstentions. Ratings can be displayed if present but do not drive evaluation or recommendations. Rating conversion, player-band comparison, cross-game aggregation, and study-guide outputs are outside the pivot scope.

## Provenance inventory and immutable-source record

| Source | Publisher/version/date | Original path | Full source bytes | SHA-256 and scope | Bytes hashed | Collection/transfer date | License/terms |
|---|---|---|---:|---|---:|---|---|
| Puzzle archive | Lichess Open Database | `D:\chess_data\raw\lichess_db_puzzle.csv.zst` | 311,006,374 | `5ca83388981ff2f480ebc2e18f532bef820ec89312ec0583cd5c19a9d52ef12a` (full) | 311,006,374 | Not recorded | Public database; see [Lichess database documentation](https://database.lichess.org/) |
| Rated PGN archive | Lichess Open Database, November 2026 | `D:\chess_data\raw\lichess_db_standard_rated_2026-11.pgn.zst` | 30,885,485,643 | `878bb2c052cc09c34146d65305b6ab27162af1970a39c19fb02e9ceee99c9fb5` (prefix only) | 536,883,200 | Not recorded | Public database; see [Lichess database documentation](https://database.lichess.org/) |

The current game slice sampled 1,000 games from 698,243 qualifying games encountered while scanning 1,642,436 games in a 512 MiB compressed prefix. See `data/processed/provenance_manifest.json`; the PGN digest is not a full-file hash. The existing exploratory audit reports date coverage for an earlier sample and should not be used as the date summary for this run.

## Ontology, identity, time, and rating semantics

- `PuzzleId` is the source puzzle key. Themes are non-unique labels linked through `(puzzle_id, theme)`. Current SQLite game IDs are local sequential keys. For the product, one user-supplied PGN is the game identity; retain ply, side to move, board, and move.
- PGN `Date` is a calendar date; `DailyDate` is an optional Unix epoch-millisecond value interpreted as UTC.
- Puzzle rating is a solving-difficulty measure. `WhiteElo` and `BlackElo` are game-time Lichess player ratings. Do not treat puzzle and player ratings as interchangeable or connected.
- For the one-game report, preserve ply, side to move, pre-move position, played move, and game identity. Ratings are optional display metadata only; do not aggregate or convert them.
- A game record must retain every analyzed ply, mover/side, pre-move position, played move, resulting position, and input-file identity. Ratings and player names are optional display metadata.

## Units, target ontology, and position/move semantics

Lichess puzzle FEN is before the opponent's setup move. Apply the first UCI move to reach the solver's initial position, then apply the remaining solution moves in order. The intended model input is an array/sequence of board positions generated across the full move sequence, preserving side to move and the distinction between setup and solver moves.

The sourced glossary of observed Lichess labels is in `docs/data_dictionary.md`; target inclusion and position/move semantics are set in `docs/modeling_target_policy.md`. The 41 motif/mate-pattern themes are the tactic vocabulary. A puzzle's set of these tags weakly supervises its sequence, but does not establish a local correct label for every solver position or move. Context labels such as kingside attack remain metadata. Do not assume every move in the solution demonstrates every puzzle label.

### Existing model and one-game inference boundaries

1. **Tactic screening:** The existing classifier scores a board against the 41 motif/mate-pattern classes. Puzzle and policy-generated position labels are weak training/evaluation references. Current models did not beat the position-label prevalence baseline; use scores as candidate flags and support abstentions.
2. **Candidate moves:** For flagged positions, generate only legal moves. A model-to-move tactic link is not validated yet. If Stockfish is available, display its fixed-version/settings MultiPV lines as comparison candidates, not proof of the tactic or objectively best move.
3. **One-game check:** Parse one PGN mainline, preserve each pre-move state, ply, side, and move, and manually inspect known puzzle examples plus a small game sample including no-supported-tactic. Report malformed input, unsupported labels, low scores, and abstentions.

Use `python-chess` for PGN parsing, position transitions, and legal candidate generation. Existing puzzle holdout evaluates weak puzzle-derived targets, not arbitrary game positions. The single-game MVP must not produce rating-band summaries, rating conversions, cross-game aggregation, or general study recommendations. Engine analysis remains a reference only.

## Relational and alternate representations; translation losses

`data/processed/project.sqlite` is the normalized representation: puzzle rows, puzzle-theme links, game/move rows, the Phase 2 tables `puzzle_sequence`, `puzzle_position`, `puzzle_position_tactic`, `puzzle_sequence_error`, and the Phase 3 `puzzle_split` table. The position table preserves move index/role, side to move, before/after FEN, UCI/SAN, source-game key, and duplicate-position key. The tactic-link table records puzzle-level weak labels only. `puzzle_split` assigns every puzzle to a leakage group and a train/held-out partition. The existing `puzzle_theme_matrix.csv` is a second, wide binary representation with one row per puzzle and one column per theme. It preserves puzzle identity and theme membership but loses theme ordering and puzzle/game relational context. It is suitable for theme summaries, not move sequence or position-level learning.

See `docs/data_dictionary.md` for field-level schema semantics and `artifacts/exploratory_audit.md` for current sample coverage. Both require updates as expanded samples and position-level outputs are generated.
