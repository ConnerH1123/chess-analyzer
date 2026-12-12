# 4.1 Data Dictionary: Frozen and Processed Lichess Data

**File Purpose:** Defines the rows, columns, keys, units, missing-value conventions, and derived fields in the frozen and processed project data. It is the field-level companion to `docs/observation_semantics_representation.md`.

**Scope:** This describes the currently generated files under `data/frozen/`, `data/processed/`, and the audit artifacts under `artifacts/`. Raw source field meanings and puzzle-position rules follow the [Lichess Open Database documentation](https://database.lichess.org/); theme labels follow [Lichess Puzzle Themes](https://lichess.org/training/themes).

## 1. Data files and row units

| Path | Format | What one row/record represents | Current size/count |
|---|---|---|---:|
| `data/frozen/puzzles.csv` | CSV | One Lichess tactical puzzle record retained by the 1200–1999 rating and quality filters | 8,000 rows |
| `data/frozen/games.pgn` | PGN text | One standard rated chess game, encoded as tag-pair headers plus movetext | 1,000 games |
| `data/processed/project.sqlite` | SQLite | Normalized puzzle/game records, Phase 2 sequences, and Phase 3 grouped split | 8,000 puzzles; 35,509 theme links; 39,398 puzzle states; 19,699 solver positions; 19,075 weak tactic links; 8,000 split rows |
| `artifacts/position_sequence_audit.json` / `.md` | JSON / Markdown | Coverage, leakage groups, split counts, and target-label support | One current report pair |
| `artifacts/tactic_detector.joblib` | Joblib | Portable coefficient and class-order state for the Phase 4 independent-sigmoid model | One model; seed 1800 |
| `artifacts/heldout_position_scores.csv` | CSV | One row per held-out solver position, with independent score per tactic, predicted tactic set, and puzzle weak-tag context | 3,943 held-out solver positions |
| `artifacts/tactic_detector_evaluation.json` / `.md` | JSON / Markdown | Model settings, baseline, weak tag-set metrics, per-label support, group-bootstrap intervals, and limits | One current report pair |
| `artifacts/autofill_position_supervision/autofill_position_detector.joblib` | Joblib | Hybrid sequence-plus-position weak-label detector | One seed-1800 model; sequence supervision retains all 41 classes |
| `artifacts/autofill_position_supervision/autofill_position_heldout_scores.csv` | CSV | Hybrid predictions paired with sequence-model predictions on held-out auto-labeled positions | 1,558 positions |
| `artifacts/autofill_position_supervision/autofill_position_training_evaluation.json` / `.md` | JSON / Markdown | Position weak-label training configuration, accuracy/F1 comparison, per-label support, and group-bootstrap interval | Hybrid exact-set 17.4%; sequence 18.0%; position prevalence baseline 19.5% |
| `data/annotation/solver_position_annotations.csv` | CSV | Editable human annotation template, one row per solver-decision position, with the puzzle's correct next move in SAN and UCI | 152 positions from 74 puzzles |
| `data/annotation/selected_puzzles.csv` | CSV | Selected puzzle inventory and source-tag context | 74 puzzles |
| `data/annotation/tactic_coverage.csv` | CSV | Selected puzzle IDs and coverage count for each of the 41 tactic labels | 41 tactic rows; at least 3 puzzles each |
| `data/annotation/supplemental_raw_puzzles.csv` | CSV | Four valid rare-theme puzzle records copied from the local immutable raw puzzle archive | 4 puzzles |
| `data/annotation/annotation_manifest.json` / `ANNOTATION_GUIDE.md` | JSON / Markdown | Selection provenance, checksums, and instructions for completing the worksheet | One manifest and guide |
| `data/annotation/database_autofill/database_autofill_positions.csv` | CSV | Weak sequence-derived tactic labels for every database solver position covered by an auto-fill policy | 7,995 positions across 3,262 puzzles |
| `data/annotation/database_autofill/database_autofill_coverage.csv` | CSV | Distinct pre-tagged position and puzzle support for each tactic type | 41 tactic rows; 40 have at least 2 positions |
| `data/annotation/database_autofill/database_autofill_manifest.json` | JSON | Input database fingerprint, policy semantics, generated artifact checksums, and support summary | 1 manifest; 8,000-puzzle source database |
| `src/annotate_positions.py` | Python CLI | Displays solver-position boards, validates multi-label responses, and saves each annotation to the worksheet | One interactive command |
| `src/analyze_game.py` | Python CLI | Parses the first game in a user-supplied PGN, screens pre-move positions, and calls Stockfish UCI when configured | One Markdown report per input game |
| `<PGN stem>_tactic_review.md` | Markdown | One report row per analyzed ply with board/FEN, played move, tactic hypotheses/scores, and optional Stockfish lines/evaluation | Generated beside the PGN unless `--output` is supplied; private game content stays local |
| `demo.pgn` | PGN text | One selected public Lichess game used to demonstrate the one-game CLI | 8 plies; 4 full moves |
| `demo_tactic_review.md` | Markdown | Stockfish-backed review of the demo PGN, with position context, model hypotheses, candidate lines, and played-move comparisons | 8 analyzed positions; Stockfish 19, depth 12, MultiPV 3 |
| `data/processed/puzzle_theme_matrix.csv` | CSV matrix | One row per puzzle, with binary columns for theme membership | 8,000 rows; 73 columns including `PuzzleId` |
| `data/processed/provenance_manifest.json` | JSON | One project-run record describing filters, sources, hashes, outputs, counts, scan scope, and audit references | One JSON object |
| `artifacts/exploratory_audit.json` | JSON | One audit summary object with nested puzzle/game summaries and limitations | One JSON object |
| `artifacts/exploratory_audit.md` | Markdown | Human-readable rendering of the same audit | One report |

The puzzle CSV and matrix are comma-separated with a header row. Empty CSV cells are empty strings. The PGN file is a sequence of games separated by blank lines; a game's tag-pair header and movetext together form one record. PGN headers are variable tags, not a fixed rectangular schema. Lichess documents the source puzzle CSV schema, the FEN/move relationship, popularity, opening-tag condition, and `DailyDate` units in its [database page](https://database.lichess.org/). The standard rated monthly PGN archive is a month-specific export; its documented sample shows the PGN header and movetext format, Glicko-2 Elo tags, and clock comments.

## 2. Frozen puzzle CSV: `data/frozen/puzzles.csv`

One row is one puzzle, identified by `PuzzleId`. The row keeps the source CSV field names and source values. The current puzzle sample was filtered to `1200 <= Rating <= 1999`, `Popularity >= 80`, and `NbPlays >= 10`; it contains 1,000 puzzles in each 100-point band. The script parses each retained FEN and checks setup and solution UCI move legality. The FEN is **before the opponent's setup move**. Apply `Moves[0]` to get the position shown to the solver; the solution begins at `Moves[1]`.

| Column | Type in frozen CSV | Unit/domain | Meaning and interpretation | Missing convention in this sample |
|---|---|---|---|---|
| `PuzzleId` | string | Lichess puzzle identifier | Stable source identity for the puzzle record | No empty values |
| `FEN` | string | Forsyth–Edwards Notation | Board state immediately before the opponent's move that sets up the puzzle | No empty values; accepted rows were parsed as chess positions |
| `Moves` | string | Space-separated UCI moves | First move is the opponent setup move; remaining moves are the puzzle solution sequence | No empty values; accepted sequence moves were checked for legality |
| `Rating` | integer-like string | Puzzle rating points | Lichess puzzle difficulty rating. It is not the Elo of a player in the sampled game. | No empty values; observed 1,200–1,999, median 1,599.5 |
| `RatingDeviation` | integer-like string | Rating points | Rating-deviation measure attached to the puzzle rating; it represents rating uncertainty/stability, not the spread of human playing strength | No empty values |
| `Popularity` | integer-like string | -100 to 100 | Lichess puzzle vote/popularity score; Lichess defines the score from weighted upvotes and downvotes. Higher values indicate stronger positive feedback. | No empty values; filter minimum is 80 |
| `NbPlays` | integer-like string | Number of puzzle attempts | Recorded number of times the puzzle was played | No empty values; filter minimum is 10 |
| `Themes` | string | Space-separated Lichess theme names | One or more labels automatically assigned to the puzzle. Labels may overlap: each puzzle can count toward multiple themes. Definitions are maintained on [Lichess Puzzle Themes](https://lichess.org/training/themes). | No empty values in the retained sample |
| `GameUrl` | string | Lichess game URL, often with side/move fragment | Link to the source game and puzzle position | No empty values in this sample |
| `OpeningTags` | string | Space-separated opening names | Opening classification when the puzzle begins before move 20; Lichess says this field is only set for puzzles that start before move 20 | Empty for 6,368 of 8,000 rows; empty means no opening tag supplied |
| `DailyDate` | integer-like string | Unix epoch milliseconds | If present, timestamp for when the puzzle was featured as the Lichess daily puzzle. Convert milliseconds to UTC for calendar dates. | Empty for 7,996 of 8,000 rows; four values present |

Lichess specifies that `Popularity` ranges from 100 (best) to -100 (worst), describes its weighted vote calculation, states that `OpeningTags` is set only for puzzles starting before move 20, and defines `DailyDate` as a Unix timestamp in milliseconds. See its [puzzle CSV notes](https://database.lichess.org/). Puzzle theme labels are not mutually exclusive and should not be interpreted as a partition.

## 3. Frozen game PGN: `data/frozen/games.pgn`

One PGN game record represents one retained standard rated game. The current filter requires both `WhiteElo` and `BlackElo` in 1200–1999 and a project-estimated 40-move clock budget of at least 180 seconds. The PGN retains the source headers and move text. The following headers were observed in the earlier audited 1,000-game snapshot; their presence can vary across PGN exports and games. Regenerate the audit to refresh current header coverage.

| PGN tag/header | Type | Unit/domain | Meaning | Missing convention in this sample |
|---|---|---|---|---|
| `Event` | string | Event/tournament label | Event name associated with the game | Present in all audited games |
| `Site` | string | URL/string | Lichess game location | Present in all sampled records observed; not part of required audit header set |
| `Date` | string | `YYYY.MM.DD` | Game date in the PGN date field | Present and valid in all 1,000 games |
| `Round` | string | Round label | Round value supplied by the PGN export, often `-` for online games | May be `-`; that is a literal source value, not an empty field |
| `White` | string | Public player handle | White player's Lichess handle as included in the public PGN | Present in observed sample; public identifier, not needed for the core Elo filters |
| `Black` | string | Public player handle | Black player's Lichess handle as included in the public PGN | Present in observed sample; public identifier, not needed for the core Elo filters |
| `Result` | string | `1-0`, `0-1`, `1/2-1/2`, or `*` | Game result from White's perspective; `*` means unfinished/unknown result in PGN convention | Present in all audited games |
| `UTCDate` | string | `YYYY.MM.DD` | Game date in UTC | Present in observed sample |
| `UTCTime` | string | `HH:MM:SS` | Game start time in UTC | Present in observed sample |
| `WhiteElo` | integer-like string | Glicko-2 rating points | White player's rating at game time; Lichess states these Elo tags contain Glicko-2 ratings | Current filter is 1200–1999; inspect regenerated audit for exact coverage |
| `BlackElo` | integer-like string | Glicko-2 rating points | Black player's rating at game time | Current filter is 1200–1999; inspect regenerated audit for exact coverage |
| `WhiteRatingDiff` | signed integer-like string | Rating points | Rating change associated with White's game | Present in observed sample; may be absent in other PGN records |
| `BlackRatingDiff` | signed integer-like string | Rating points | Rating change associated with Black's game | Present in observed sample; may be absent in other PGN records |
| `ECO` | string | ECO opening code | Encyclopaedia of Chess Openings classification | Present in all audited games |
| `Opening` | string | Opening name/variation | Text label for the opening classification | Present in observed sample |
| `TimeControl` | string | PGN clock notation, e.g. `300+0` | Initial clock seconds plus increment seconds per move in the common single-period format. The project's filter estimates a 40-move budget as base + 40 × increment. | Present in all audited games; actual values are retained as strings |
| `Termination` | string | Result/termination reason | Source label for why the game ended, such as time forfeit or resignation | Present in observed sample |

The **movetext** after the headers is not a column: it is the ordered move sequence in standard algebraic notation, followed by the result marker. Comments may contain clock annotations such as `[%clk 0:04:58]`; if evaluation comments exist, they are annotations, not an analyzed position table. Lichess documents the PGN example format, says `WhiteElo` and `BlackElo` contain Glicko-2 ratings, and describes `%clk` comments in its [standard game archive documentation](https://database.lichess.org/).

The game subset is a seeded reservoir sample from a 512 MiB compressed **source prefix**, not from the whole monthly file. The current manifest reports 1,000 retained games and 66,347 moves, with the source-prefix scan capped. Do not describe this as full-month coverage. The source file is 30,885,485,643 bytes, but only 536,883,200 bytes were hashed; the PGN digest in the manifest is a prefix hash, not a complete-source SHA-256. The audit artifacts currently document an earlier run; regenerate them before citing game-date or header summaries for this sample.

## 6. Puzzle labels and position-sequence schema

### 6.1 Theme glossary

This glossary covers the **72 distinct labels observed in the current 8,000-row frozen puzzle sample**. Definitions and category meanings are summarized from the [Lichess Puzzle Themes reference](https://lichess.org/training/themes), checked on 2026-12-11. Position cues are schematic verbal examples to help interpret each label; they are not extracted or validated example positions, and no board images are included here.

The implemented Phase 1 target policy, including which glossary kinds count as tactics and how puzzle-level tags supervise solver-position sequences, is documented in [`modeling_target_policy.md`](modeling_target_policy.md).

Lichess assigns labels to puzzles, not independently to every move in a puzzle's solution. Multiple labels can describe one puzzle. “Motif” means a tactical pattern that can often be tied to a move; “context” describes the phase or strategic setting; “outcome,” “length,” and “origin” describe puzzle attributes rather than a tactic to play. The Phase 1 policy defines target inclusion and weak sequence supervision; this does not verify local position/move assignments. A label or cue does not establish that a move is objectively best in another position.

| Lichess label | Meaning and kind | Schematic position cue (not a diagram) |
|---|---|---|
| `advancedPawn` | Motif/context: a pawn has penetrated deep into the opponent's position, often with promotion threats. | A supported pawn is on the sixth or seventh rank and is difficult to stop. |
| `advantage` | Outcome: solution reaches a decisive advantage (Lichess evaluation 200–600 centipawns). | A tactic wins material or creates a lasting attack, short of a forced mate. |
| `anastasiaMate` | Mate pattern: rook or queen and knight trap the king between the board edge and a friendly piece. | The king is confined on an edge; a knight covers flight squares while rook/queen mates. |
| `arabianMate` | Mate pattern: rook and knight checkmate a king trapped in a corner. | The king is in a corner; the knight covers its flight square and rook delivers mate. |
| `attackingF2F7` | Motif/context: attack focuses on f2 or f7, often early in the game. | A bishop or queen aims at f2/f7 while few pieces defend that pawn. |
| `attraction` | Motif: sacrifice or exchange draws an enemy piece to a square where a follow-up tactic works. | A sacrifice lures the king onto a mating square or a defender away from a target. |
| `backRankMate` | Mate pattern: king is checkmated on its home rank, trapped by its own pieces. | A rook or queen checks along the back rank while the king's pawns block escape. |
| `balestraMate` | Mate pattern: bishop delivers mate while queen blocks the king's remaining escape squares. | Queen controls flight squares and bishop gives the final check. |
| `bishopEndgame` | Context: endgame with bishops and pawns, as categorized by Lichess. | Most pieces are gone; bishops and pawns remain. |
| `blindSwineMate` | Mate pattern: two rooks cooperate to mate the king in a 2-by-2 area. | Rooks occupy nearby ranks/files and cover the confined king's escape squares. |
| `bodenMate` | Mate pattern: two bishops on crossing diagonals mate a king obstructed by its own pieces. | Bishops attack along crossing diagonals while friendly pieces limit king flight. |
| `capturingDefender` | Motif: remove a piece guarding another target so that target becomes capturable. | A defender is removed; a previously protected queen or rook can then be taken. |
| `castling` | Special move/context: castling moves king to safety and brings a rook into play. | King and rook are on original squares and intervening squares are clear. |
| `clearance` | Motif: move a piece, often with tempo, to clear a square, file, or diagonal for a follow-up. | A piece moves with check, opening a rook or bishop line toward the king. |
| `collinearMove` | Motif: two opposing pieces face along a line and one slides on that line without capture. | An aligned piece moves to another square on the same rook, bishop, or queen line. |
| `cornerMate` | Mate pattern: rook or queen confines king in a corner and knight delivers mate. | Rook/queen controls corner escape squares while a knight gives checkmate. |
| `crushing` | Outcome: solution exploits a blunder for a large advantage (Lichess evaluation at least 600 centipawns). | A fork or forced attack leaves a decisive material or king-safety loss. |
| `defensiveMove` | Motif: precise move or sequence is needed to avoid losing material or another advantage. | A countercheck, interposition, or only move saves a major piece under attack. |
| `deflection` | Motif: distract an enemy piece from another duty, such as guarding a key square. | A sacrifice pulls a rook from the back rank or a queen from a mating square. |
| `discoveredAttack` | Motif: move a piece that blocked an attack by a farther-reaching piece. | A knight moves and reveals a rook attack on the queen behind it. |
| `discoveredCheck` | Motif: move a piece to reveal check from a previously blocked attacker. | A bishop moves off a diagonal and exposes a rook/bishop check on the king. |
| `doubleCheck` | Motif: two pieces check at once, typically the moving piece and revealed attacker. | The moved piece and newly unblocked line both check, preventing a single block. |
| `dovetailMate` | Mate pattern: queen mates an adjacent king whose two escape squares are blocked by friendly pieces. | Queen checks beside the king; friendly pieces occupy its two diagonal flight squares. |
| `enPassant` | Special move: capture a pawn that just advanced two squares as though it moved one. | Capturing pawn is beside the just-advanced enemy pawn and en-passant is available. |
| `endgame` | Context: tactic during the last phase of the game. | Few pieces remain; active kings and pawns or a few pieces decide the result. |
| `epauletteMate` | Mate pattern: two adjacent escape squares of the checked king are occupied by its own pieces. | Friendly pieces box in the king while an enemy queen gives mate. |
| `equality` | Outcome: solution restores a draw or balanced position (Lichess evaluation at most 200 centipawns). | Perpetual check or a tactical exchange prevents the opponent retaining a winning edge. |
| `exposedKing` | Motif/context: king with few defenders is vulnerable to a tactic, often mate. | Open lines point toward a king with few nearby defenders or safe flight squares. |
| `fork` | Motif: one move attacks two or more opposing pieces simultaneously. | A knight checks the king while also attacking an undefended queen. |
| `hangingPiece` | Motif: an undefended or inadequately defended enemy piece can be captured. | A queen, rook, or minor piece is attacked and cannot be safely recaptured. |
| `hookMate` | Mate pattern: rook, knight, and pawn cooperate; an enemy pawn blocks king escape. | Rook mates, knight covers flight squares, and a pawn hems in the king. |
| `interference` | Motif: insert a piece between two enemy pieces so one or both lose protection/coordination. | A knight lands between two defending rooks and breaks their shared defense. |
| `intermezzo` | Motif: play an unexpected forcing move before the expected reply; also called zwischenzug. | Instead of recapturing, give check or attack the queen, then return to the exchange. |
| `killBoxMate` | Mate pattern: rook and queen trap king in a 3-by-3 “kill box”; queen controls exits. | Rook checks beside king while queen covers surrounding escape squares. |
| `kingsideAttack` | Context: attack on opponent's king after it castled kingside. | Several pieces converge on a castled king whose pawn shield is weakened. |
| `knightEndgame` | Context: endgame with knights and pawns, as categorized by Lichess. | Most pieces are gone; knights and pawns remain. |
| `long` | Length: a three-move-to-win puzzle in Lichess's puzzle-length grouping. | A forcing move, opponent reply, and further winning move form the line. |
| `master` | Origin: puzzle comes from a game played by a titled player; not a motif. | A position from a recorded master game, regardless of its tactical pattern. |
| `masterVsMaster` | Origin: puzzle comes from a game between two titled players; not a motif. | A position from a recorded game with titled players on both sides. |
| `mate` | Outcome: solution checkmates the opponent. | The checked king has no legal escape, capture of checker, or block. |
| `mateIn1` | Length/outcome: checkmate can be delivered in one move. | A legal solver move immediately checkmates. |
| `mateIn2` | Length/outcome: force checkmate within two solver moves along the puzzle line. | A forcing move compels a reply, followed by mate. |
| `mateIn3` | Length/outcome: force checkmate within three solver moves along the puzzle line. | Checks or threats restrict the king until the third solver move mates. |
| `mateIn4` | Length/outcome: force checkmate within four solver moves along the puzzle line. | Forcing moves remove flight squares before the fourth solver move mates. |
| `mateIn5` | Length/outcome: long mating sequence; Lichess groups this as mate in five or more. | A multi-move forced attack ends in mate after at least five solver moves. |
| `middlegame` | Context: tactic during the second phase of the game. | Many pieces remain developed, with kings generally brought to safety. |
| `morphysMate` | Mate pattern: bishop gives mate while rook helps confine the king. | Bishop delivers check; rook controls escape squares, rank, or file. |
| `oneMove` | Length: puzzle solution is only one move long. | A single solver move completes the task, such as winning material or mating. |
| `opening` | Context: tactic during the first phase of the game. | Pieces are developing and the position is near the opening, often before move 20. |
| `operaMate` | Mate pattern: rook checks while a bishop protects the rook. | Rook invades near king; bishop defends it and king cannot capture or escape. |
| `pawnEndgame` | Context: endgame with only pawns besides the kings. | Only kings and pawns remain; promotion races or opposition decide the result. |
| `pillsburysMate` | Mate pattern: rook gives mate while bishop helps confine the king. | Rook delivers final check and bishop controls key escape squares. |
| `pin` | Motif: piece cannot move without exposing a higher-value piece or its king. | Bishop attacks a knight in front of the queen or king along one line. |
| `promotion` | Special move: advance a pawn to the last rank and promote, usually to a queen. | Pawn is one step from last rank and can promote safely or with check. |
| `queenEndgame` | Context: endgame with queens and pawns, as categorized by Lichess. | Most other pieces are gone; queens and pawns remain. |
| `queenRookEndgame` | Context: endgame with queens, rooks, and pawns, as categorized by Lichess. | Minor pieces are gone; queens, rooks, and pawns remain. |
| `queensideAttack` | Context: attack on opponent's king after it castled queenside. | Attacking pieces converge on the queenside-castled king along open lines. |
| `quietMove` | Motif: non-checking, non-capturing move that prepares a hidden unavoidable threat. | A calm move creates a subtle threat that cannot be stopped next. |
| `rookEndgame` | Context: endgame with only rooks and pawns, as categorized by Lichess. | Bishops, knights, and queens are gone; rooks and pawns remain. |
| `sacrifice` | Motif: give up material short term to gain an advantage after a forced sequence. | Offered piece can be accepted only at the cost of mate or a larger material loss. |
| `short` | Length: two-move puzzle in Lichess's puzzle-length grouping. | A brief forcing line resolves the puzzle within the short category. |
| `skewer` | Motif: attack a high-value piece that moves, exposing a lower-value piece behind it; inverse of pin. | A rook checks the king on a file; after the king moves, a rook behind it is won. |
| `smotheredMate` | Mate pattern: knight checkmates a king immobilized by its own surrounding pieces. | Friendly pieces box in the king while a knight gives the final check. |
| `superGM` | Origin: puzzle comes from a game played by a super grandmaster; not a motif. | A position from a super-GM game; this says provenance, not tactic. |
| `swallowstailMate` | Mate pattern: piece arrangement resembles a swallow's tail or V shape. | The king's adjacent escapes are blocked in a V-like mating arrangement. |
| `trappedPiece` | Motif: piece has too few escape squares and cannot avoid capture. | A bishop or queen is boxed in by attacks and has no safe retreat. |
| `triangleMate` | Mate pattern: queen and rook sit near king on same rank/file, separated by one square, forming a triangle. | Queen and rook coordinate beside king; one checks as the other controls escape. |
| `underPromotion` | Special move: promote to rook, bishop, or knight instead of queen. | Knight promotion gives a necessary check/fork or avoids queen stalemate. |
| `veryLong` | Length: puzzle requires four or more moves to win in Lichess's grouping. | A longer forced line has several solver moves before the win or mate. |
| `vukovicMate` | Mate pattern: rook and knight cooperate; rook mates, knight blocks escape, third piece supports rook. | Rook checks near king, knight covers flight squares, and another piece supports rook. |
| `xRayAttack` | Motif: piece attacks or defends a square through an intervening enemy piece. | Rook behind an enemy bishop also targets the queen farther down the file. |
| `zugzwang` | Positional motif: opponent must move, but every available move worsens their position. | In a pawn ending, moving the king abandons a key square or allows a pawn through. |

Motif descriptions follow the Lichess theme text; context, length, outcome, and origin categories follow its corresponding groupings. Position cues are explanatory paraphrases, not additional Lichess definitions. Rare mate patterns can be hard to distinguish without the full move sequence; report uncertainty instead of treating a cue as a complete recognition rule.

### 6.2 Position-sequence schema

The intended derived position sequence expands a puzzle's FEN and ordered UCI move list into successive board states. Keep the initial pre-setup state, setup move, solver-to-move states, move index/ply, side to move, applied move, resulting state, puzzle ID, original labels, puzzle rating band, and train/held-out assignment. The Phase 1 mapping policy is documented in [`modeling_target_policy.md`](modeling_target_policy.md): one solver-decision position before each solver move; one or more predicted tactic classes per position; and puzzle-level tags used as weak sequence supervision rather than verified local labels. Do not imply that a puzzle label has been independently verified for every position or solution move.

For the pivoted game review, retain the supplied game identity, every analyzed ply, mover/side, pre-move position, played move, and resulting position. Preserve any source rating as optional metadata only. Rating-band assignment and Chess.com-to-Lichess conversion are outside the single-game product scope.

## 4. SQLite relational representation: `data/processed/project.sqlite`

The database has nine tables: four source/normalized tables (`puzzle`, `puzzle_theme`, `game`, `game_move`), four Phase 2 puzzle-sequence tables (`puzzle_sequence`, `puzzle_position`, `puzzle_position_tactic`, `puzzle_sequence_error`), and the Phase 3 `puzzle_split` table. Puzzle CSV source fields are normalized: themes are moved from a space-separated cell into the link table; field names use snake_case. `game_id` is a local sequential surrogate key, not a source-provided Lichess game ID. The preparation CLI creates a `game_move` row for each mainline ply, linking the player/side and that player's game-time rating band to the move and pre-move FEN. The Phase 2 builder adds role-tagged puzzle line states and weak puzzle-tactic links without changing source puzzle records. The Phase 3 audit adds one grouped partition assignment per puzzle.

### `puzzle` 

One row is one frozen puzzle, keyed by `puzzle_id` (8,000 rows).

| Column | SQLite type / nullability | Meaning |
|---|---|---|
| `puzzle_id` | `TEXT NOT NULL`, primary key | Source `PuzzleId` |
| `fen` | `TEXT NOT NULL` | Source FEN before opponent setup move |
| `moves_uci` | `TEXT NOT NULL` | Source UCI sequence, including the setup move first |
| `rating` | `INTEGER NOT NULL` | Source puzzle rating |
| `rating_deviation` | `INTEGER`, nullable | Source rating deviation |
| `popularity` | `INTEGER`, nullable | Source puzzle popularity score |
| `plays` | `INTEGER`, nullable | Source `NbPlays` count |
| `game_url` | `TEXT`, nullable | Source game link |
| `opening_tags` | `TEXT`, nullable | Source opening-tag string; empty source values are inserted as empty strings by this pipeline |
| `daily_date` | `TEXT`, nullable | Source epoch-millisecond string; empty values are inserted as empty strings by this pipeline |

### `puzzle_theme`

One row is one puzzle-theme membership (35,509 rows). Composite primary key: (`puzzle_id`, `theme`). `puzzle_id` is a foreign key to `puzzle.puzzle_id`.

| Column | SQLite type / nullability | Meaning |
|---|---|---|
| `puzzle_id` | `TEXT NOT NULL`, composite primary key and foreign key | Puzzle with this theme |
| `theme` | `TEXT NOT NULL`, composite primary key | Exact Lichess theme string, e.g. `quietMove` or `endgame` |

### `game`

One row is one retained PGN game (1,000 rows).

| Column | SQLite type / nullability | Meaning |
|---|---|---|
| `game_id` | `INTEGER`, primary key | Local insertion-order identifier generated by SQLite; not a Lichess identity |
| `headers_json` | `TEXT NOT NULL` | JSON object containing PGN header names and their string values, including player handles and rating tags |
| `pgn` | `TEXT NOT NULL` | PGN serialization of the game's headers and movetext |

### `game_move`

One row is one mainline move in one retained game, keyed by (`game_id`, `ply`). Ply 1 is White's first move. Player identity comes from the corresponding PGN header; the stored rating is that side's game-time rating, even if the opponent's rating is in a different band.

| Column | SQLite type / nullability | Meaning |
|---|---|---|
| `game_id` | `INTEGER NOT NULL`, foreign key | Local game surrogate key |
| `ply` | `INTEGER NOT NULL` | 1-based move index across both sides |
| `side` | `TEXT NOT NULL` | `white` or `black`, indicating the mover |
| `player_name` | `TEXT`, nullable | Corresponding `White` or `Black` PGN header |
| `player_rating` | `INTEGER NOT NULL` | Corresponding `WhiteElo` or `BlackElo` value |
| `player_rating_band` | `TEXT NOT NULL` | 100-point band calculated from the mover's rating, e.g. `1200-1299` |
| `uci` | `TEXT NOT NULL` | Played move in UCI form |
| `san` | `TEXT NOT NULL` | Played move in standard algebraic notation |
| `fen_before` | `TEXT NOT NULL` | Board state immediately before this move |
| `fen_after` | `TEXT NOT NULL` | Board state immediately after this move |

### Puzzle sequence tables (Phase 2)

`src/build_puzzle_positions.py` builds these tables from the normalized puzzle records. The preparation CLI also rebuilds them as part of a complete data preparation run. The first source UCI move is the opponent's setup move; solver-decision move indices are normally 1, 3, 5, and so on. The row before each solver move is a model input. Setup and opponent-reply rows preserve the full line as context but are not tactic-decision examples. There is no terminal-state row after the last move.

#### `puzzle_sequence`

One row per puzzle, including puzzles with no target motif/mate-pattern labels. `sequence_status` is `ready`, `empty_tactic_set`, `target_set_exceeds_solver_positions`, `no_solver_positions`, or `invalid_sequence`.

| Column | SQLite type / nullability | Meaning |
|---|---|---|
| `puzzle_id` | `TEXT NOT NULL`, primary key and foreign key | Source puzzle identity |
| `source_game_key` | `TEXT`, nullable | Normalized source-game URL without fragment/query; a grouping aid, not a game identity guarantee |
| `puzzle_rating_band` | `TEXT NOT NULL` | Puzzle difficulty band, e.g. `1200-1299` |
| `tactic_labels_json` | `TEXT NOT NULL` | Sorted JSON array of source puzzle themes intersected with Phase 1's 41-theme target vocabulary |
| `tactic_label_count` | `INTEGER NOT NULL` | Number of distinct target themes in that puzzle |
| `solver_position_count` | `INTEGER NOT NULL` | Number of solver-decision positions in the legal line |
| `empty_tactic_set` | `INTEGER NOT NULL` | 1 when the puzzle has no theme in the target vocabulary |
| `no_solver_positions` | `INTEGER NOT NULL` | 1 when the legal line contains no solver decision |
| `target_count_exceeds_solver_positions` | `INTEGER NOT NULL` | 1 when one-label-per-position exact set coverage would be impossible; retained as a historical structural flag even though Phase 4 multi-label positions can represent these puzzle tag sets |
| `exact_set_eligible` | `INTEGER NOT NULL` | 1 when target set is nonempty and can fit within the solver-position count |
| `sequence_status` | `TEXT NOT NULL` | Summary status; see statuses above |

#### `puzzle_position`

One row per source UCI move, recording the position immediately before that move. Composite primary key: (`puzzle_id`, `move_index`). `move_index` is zero-based and matches the token index in source `Moves`. `position_key` hashes piece placement, side to move, castling rights, and en-passant square; it excludes FEN move counters and repetition history. `fen_before` and `fen_after` retain full generated FEN state.

| Column | SQLite type / nullability | Meaning |
|---|---|---|
| `puzzle_id` | `TEXT NOT NULL`, foreign key | Source puzzle identity |
| `move_index` | `INTEGER NOT NULL` | Zero-based source UCI token index |
| `move_role` | `TEXT NOT NULL` | `setup`, `solver`, or `opponent_reply` |
| `is_solver_decision` | `INTEGER NOT NULL` | 1 only when the position is before a solver move |
| `side_to_move` | `TEXT NOT NULL` | `white` or `black` before the recorded move |
| `fen_before` | `TEXT NOT NULL` | Board state before the recorded move |
| `uci` | `TEXT NOT NULL` | Source move token |
| `san` | `TEXT NOT NULL` | Move in standard algebraic notation |
| `fen_after` | `TEXT NOT NULL` | Board state after the recorded move |
| `position_key` | `TEXT NOT NULL` | Deterministic hash used to find duplicate tactical states |
| `source_game_key` | `TEXT`, nullable | Normalized source-game grouping aid |
| `puzzle_rating_band` | `TEXT NOT NULL` | Puzzle difficulty band |
| `is_accepted_solution_move` | `INTEGER NOT NULL` | 1 for solver moves in the puzzle's provided solution line; not an objective best-move claim elsewhere |

#### `puzzle_position_tactic`

One row per weak puzzle-tag link to a solver-decision position. Composite primary key: (`puzzle_id`, `move_index`, `theme`). These are puzzle-level labels linked to each solver position and its move, not verified local tactic annotations.

| Column | SQLite type / nullability | Meaning |
|---|---|---|
| `puzzle_id`, `move_index` | `TEXT` / `INTEGER`, composite foreign key | Solver-decision position receiving the weak label link |
| `theme` | `TEXT NOT NULL`, foreign key with `puzzle_id` | Target motif/mate-pattern theme from the source puzzle |
| `label_scope` | `TEXT NOT NULL` | `puzzle_weak` for current generated links; reserved `position_reviewed` for future reviewed local labels |

#### `puzzle_sequence_error`

One row per puzzle whose FEN or UCI sequence could not be expanded. The source puzzle row is preserved and no partial position rows are committed for that puzzle.

| Column | SQLite type / nullability | Meaning |
|---|---|---|
| `puzzle_id` | `TEXT NOT NULL`, primary key and foreign key | Puzzle with a sequence-build failure |
| `error_code` | `TEXT NOT NULL` | `invalid_fen`, `empty_move_sequence`, or `invalid_move_sequence` |
| `error_message` | `TEXT NOT NULL` | Actionable parsing/legality detail |
| `move_index` | `INTEGER`, nullable | Zero-based move token index when failure occurred on a move |

### `puzzle_split` (Phase 3)

One row per puzzle. Grouping is by connected components of puzzles that share a normalized source-game key or tactical-position key; all rows from one puzzle stay in one group. Partition assignments are group-wide. The target is 80/20 within each puzzle-rating band, while keeping groups intact and ensuring each observed target tactic is represented in training. See `artifacts/position_sequence_audit.md` for achieved counts and rare-label support.

| Column | SQLite type / nullability | Meaning |
|---|---|---|
| `puzzle_id` | `TEXT NOT NULL`, primary key and foreign key | Puzzle assigned to a partition |
| `group_id` | `TEXT NOT NULL` | Stable hash of sorted puzzle IDs in the leakage group |
| `partition` | `TEXT NOT NULL` | `train` or `heldout` |
| `puzzle_rating_band` | `TEXT NOT NULL` | Puzzle difficulty band used for stratification/reporting |
| `group_reasons_json` | `TEXT NOT NULL` | Sorted reasons: shared source game, shared tactical position, or standalone puzzle group |
| `assignment_seed` | `INTEGER NOT NULL` | Seed used for deterministic group tie-breaking |
| `heldout_fraction` | `REAL NOT NULL` | Requested held-out fraction (0.2 in the current run) |

## 5. Binary theme matrix: `data/processed/puzzle_theme_matrix.csv`

Each row is one puzzle, keyed by the first column `PuzzleId`. There are 72 additional columns, one for every distinct theme appearing in the current frozen puzzle sample. The exact current column names are:

`advancedPawn`, `advantage`, `anastasiaMate`, `arabianMate`, `attackingF2F7`, `attraction`, `backRankMate`, `balestraMate`, `bishopEndgame`, `blindSwineMate`, `bodenMate`, `capturingDefender`, `castling`, `clearance`, `collinearMove`, `cornerMate`, `crushing`, `defensiveMove`, `deflection`, `discoveredAttack`, `discoveredCheck`, `doubleCheck`, `dovetailMate`, `enPassant`, `endgame`, `epauletteMate`, `equality`, `exposedKing`, `fork`, `hangingPiece`, `hookMate`, `interference`, `intermezzo`, `killBoxMate`, `kingsideAttack`, `knightEndgame`, `long`, `master`, `masterVsMaster`, `mate`, `mateIn1`, `mateIn2`, `mateIn3`, `mateIn4`, `mateIn5`, `middlegame`, `morphysMate`, `oneMove`, `opening`, `operaMate`, `pawnEndgame`, `pillsburysMate`, `pin`, `promotion`, `queenEndgame`, `queenRookEndgame`, `queensideAttack`, `quietMove`, `rookEndgame`, `sacrifice`, `short`, `skewer`, `smotheredMate`, `superGM`, `swallowstailMate`, `trappedPiece`, `triangleMate`, `underPromotion`, `veryLong`, `vukovicMate`, `xRayAttack`, `zugzwang`.

For each theme column, `1` means the puzzle's `Themes` cell contains that exact tag and `0` means it does not. These are multi-hot indicators: a row can contain many ones. A zero means “tag absent,” not “theme unknown.” Each label's chess meaning is defined by Lichess's [theme reference](https://lichess.org/training/themes). This representation drops the original ordering of labels and does not carry puzzle attributes other than the `PuzzleId` join key and theme membership.

## 6. Provenance manifest: `data/processed/provenance_manifest.json`

One JSON object describes the generated run. Its top-level keys and meanings are:

| Key | Meaning |
|---|---|
| `seed` | Integer seed for deterministic puzzle and game reservoir sampling |
| `filters` | Puzzle rating/popularity/play constraints, both-player Elo range, and project clock-budget filter |
| `game_scan` | Scan method and scope, byte cap, compressed bytes consumed during scan, number of games scanned, number passing header filters, cap flag, and whether a full-file PGN SHA-256 was computed |
| `sources` | Array of immutable-source records: path, full source size in bytes, digest, digest scope (`full` or `prefix`), and number of bytes actually hashed |
| `acquisitions` | Optional records for explicitly requested downloads, including public URL, destination path, downloaded size/hash and complete/partial status; existing local files are recorded as preserved rather than overwritten |
| `outputs` | Paths to frozen puzzle CSV, PGN files, and the SQLite database containing derived position sequences |
| `counts` | Generated puzzle/theme/game/move counts, puzzle counts by difficulty band, player appearances by game-time Elo band, and configured per-band targets |
| `completion` | Complete/partial status, whether each scan completed, elapsed seconds, and puzzle/player-rating band coverage gaps. A scan-capped result remains usable partial output and is not reported as complete coverage. |
| `exploratory_audit` | Audit artifact paths, audited row counts, sample scope, and recorded interpretation limits |
| `position_sequence_build` | Position schema version, sequence/weak-label semantics, and note that grouped split assignment is deferred |
| `position_split` | Grouping and assignment rules, seed, achieved puzzle counts, and tactic-coverage checks |
| `phase4_tactic_detector` | Model version, seed, eligible train/held-out counts, exact-set results, artifact paths, and weak-label status |

For the current run, the puzzle source has a full-file hash. The PGN source is explicitly marked `hash_scope: "prefix"`; never cite that digest as a full-file checksum.

Current Phase 2 counts in the manifest are 39,398 pre-move states: 8,000 setup states, 19,699 solver-decision states, and 11,699 opponent-reply states. All 8,000 puzzle sequences expanded successfully. Of the 8,000 puzzles, 3,157 have no target-vocabulary theme; 162 have more tactic themes than solver-decision positions and were structurally ineligible under the original one-label-per-position rule; 4,681 were eligible under that original rule. Phase 4 multi-label training now includes those 162 when they have solver positions.

Phase 3 assigned all 8,000 puzzles to 7,999 leakage groups: 6,400 train and 1,600 held out. Every puzzle-rating band has exactly 800 train and 200 held-out puzzles. The groups include one pair sharing a tactical-position key; no normalized source-game key linked multiple puzzles. All 41 target themes occur in the sample and in training, and no held-out theme is unseen in training. `dovetailMate` occurs in one indivisible group, so its puzzle is in training and it has no held-out estimate. These are split and coverage counts, not model performance or locally verified position labels. The JSON and Markdown audit artifacts include per-theme support and limits.

Phase 4 v3 trained on 10,060 solver positions from 3,882 training puzzles, including 130 previously structurally ineligible puzzles, using independent sigmoid outputs and a sequence-level noisy-OR objective. It scored all 3,943 held-out solver positions, including 32 previously structurally ineligible puzzles; 961 nonempty held-out puzzles were eligible for tag-set evaluation. At the default relative threshold of 75%, exact puzzle-tag set recovery was 106/961 (11.03%) versus 123/961 (12.80%) for the prevalence baseline. Model tag-set micro-F1 was 0.222 and macro-F1 was 0.023; baseline micro-F1 was 0.176 and macro-F1 was 0.009. The group-bootstrap 95% interval for exact recovery was 9.16%–13.17%, overlapping the baseline point estimate. Multiple tags were predicted for 535/2,517 (21.3%) eligible held-out positions. Scores are weak puzzle-tag results, not verified local tactic accuracy. `dovetailMate` had no positive support in the eligible held-out set.

In the manual annotation packet, each row includes `puzzle_move_count`, the number of UCI move tokens in the complete puzzle line, including the opponent setup move and all later solver and opponent moves. The annotation CLI displays this count and all puzzle tactic tags by default. For every puzzle with exactly one solver position, all its target tactic tags are assigned to that position; keep it reviewed only if its existing labels already match all source tags, otherwise mark it `weak_auto_labeled`. For puzzles whose target tags are all mate patterns (theme names ending in `Mate`), all those tags are assigned to every position. For puzzles with one target tag and multiple positions, that tag is copied weakly to every position. For puzzles with exactly two solver positions, `sacrifice`, and one or more mate-pattern tags (themes ending in `Mate`), every mate-pattern tag is assigned to both positions and `sacrifice` is also assigned to position 1. Existing reviewed rows are preserved unless overridden by the more specific case of exactly three tags (`attraction`, `sacrifice`, and one mate pattern) across two positions: assign all three to position 1 and only the mate pattern to position 2. Reclassified rows are marked `weak_auto_labeled`. These are weak sequence-derived labels, not human-verified local annotations; other multi-tag puzzles are not auto-propagated unless covered by a documented policy.

The database-wide worksheet is generated by `src/apply_database_autofill.py`. It applies the same propagation rules to all target-tagged puzzles and their solver positions in `data/processed/project.sqlite`, without modifying that source database or the editable manual worksheet. The coverage CSV reports both distinct position support and distinct puzzle support, since multiple positions from one puzzle are clustered evidence. Results are specific to the processed 8,000-puzzle sample and do not establish locally verified tactics.

## 7. Audit artifacts

`exploratory_audit.json` contains one object with these sections: `audit_timestamp_utc` (when the audit ran), `inputs` (paths audited), `manifest_summary` (filters and source/scan scope), `puzzles` (row count, rating summary, missingness, theme counts, and DailyDate coverage), `games` (row count, Elo summaries, missing headers, date coverage, and time-control counts), and `baseline_and_limits` (plain-language limitations).

`exploratory_audit.md` is a rendered report of those results; it has no independent row-level observations. Rerun it with `python src\audit_data.py` after regenerating or changing the frozen sample.

## 8. References and interpretation cautions

- [Lichess Open Database](https://database.lichess.org/): source CSV schema, puzzle field notes, monthly PGN export, sample PGN tags, Glicko-2 Elo note, and CC0 release terms.
- [Lichess Puzzle Themes](https://lichess.org/training/themes): theme names and descriptions.
- The same source documentation explains that puzzle FEN is before the opponent's setup move, the first UCI move is the setup move, and the presented position is after that move. These semantics are preserved in this dictionary.
- Puzzle rating is a puzzle attribute; `WhiteElo` and `BlackElo` are player ratings. They are not interchangeable and do not form a paired observation of the same person.
