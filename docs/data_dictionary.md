# Data Dictionary: Frozen and Processed Lichess Data

**Purpose:** Defines the source fields, normalized source tables, theme representation, missing-value conventions, and provenance for the retained Lichess sample. Source records are kept separate from future derived model artifacts.

**Source references:** Lichess Open Database schema and puzzle FEN semantics follow the [Lichess database documentation](https://database.lichess.org/); theme names and descriptions follow [Lichess Puzzle Themes](https://lichess.org/training/themes).

## 1. Data files and row units

| Path | Format | Record unit | Current contents |
|---|---|---|---:|
| `data/frozen/puzzles.csv` | CSV | One retained Lichess puzzle | 8,000 rows |
| `data/frozen/games.pgn` | PGN | One retained standard-rated game | 1,000 games |
| `data/processed/project.sqlite` | SQLite | Source-normalized puzzle/game tables only | 8,000 puzzles; 35,509 theme links; 1,000 games; 66,347 moves |
| `data/processed/puzzle_theme_matrix.csv` | CSV | One puzzle row with one binary column per observed theme | 8,000 rows; 72 theme columns |
| `data/processed/provenance_manifest.json` | JSON | Source hashes/scopes, filters, sample counts, and schema version | One current manifest |
| `artifacts/phase1_codebase_data_audit.md` / `.json` | Markdown / JSON | Phase 1 code/data inventory and cleanup record | One report pair |
| `artifacts/exploratory_audit.md` / `.json` | Markdown / JSON | Descriptive audit of frozen puzzle/game slices | One current report pair |

The puzzle CSV and theme matrix are comma-separated with a header row. The PGN file contains records of tag-pair headers and movetext; PGN headers vary by game. Frozen files are retained sample records, not the complete raw archives.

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

The **movetext** after the headers is not a column: it is the ordered move sequence in standard algebraic notation, followed by the result marker. Comments may contain clock values such as `[%clk 0:04:58]`; evaluation comments, if present, remain PGN comments rather than normalized columns. Lichess documents the PGN example format, says `WhiteElo` and `BlackElo` contain Glicko-2 ratings, and describes `%clk` comments in its [standard game archive documentation](https://database.lichess.org/).

The game subset is a seeded reservoir sample from a 512 MiB compressed **source prefix**, not from the whole monthly file. The current manifest reports 1,000 retained games and 66,347 moves, with the source-prefix scan capped. Do not describe this as full-month coverage. The source file is 30,885,485,643 bytes, but only 536,883,200 bytes were hashed; the PGN digest in the manifest is a prefix hash, not a complete-source SHA-256. The exploratory audit was regenerated for this frozen sample on 2026-12-14.

## 4. Source theme glossary

This glossary covers the **72 distinct labels observed in the current 8,000-row frozen puzzle sample**. Definitions and category meanings are summarized from the [Lichess Puzzle Themes reference](https://lichess.org/training/themes), checked on 2026-12-11. Position cues are schematic verbal examples to help interpret each label; they are not extracted or validated example positions, and no board images are included here.

This glossary describes source theme semantics. The project has not selected or implemented a new model target policy; source puzzle themes remain puzzle-level metadata.

Lichess assigns labels to puzzles, not independently to every move in a puzzle's solution. Multiple labels can describe one puzzle. “Motif” means a tactical pattern that can often be tied to a move; “context” describes the phase or strategic setting; “outcome,” “length,” and “origin” describe puzzle attributes rather than a tactic to play. A source label or cue does not establish that a move is objectively best in another position.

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


## 5. SQLite source-normalized representation: `data/processed/project.sqlite`

The database contains exactly four source-normalized tables: `puzzle`, `puzzle_theme`, `game`, and `game_move`. Puzzle CSV fields are normalized: themes are represented in a link table and field names use snake_case. `game_id` is a local sequential surrogate key, not a Lichess game identifier. Preparation creates one `game_move` row per mainline ply, linking mover, game-time rating, move, and before/after FEN. No position-label or split tables belong in this database.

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


## 6. Binary theme matrix: `data/processed/puzzle_theme_matrix.csv`

Each row is one puzzle, keyed by the first column `PuzzleId`. There are 72 additional columns, one for every distinct theme appearing in the current frozen puzzle sample. The exact current column names are:

`advancedPawn`, `advantage`, `anastasiaMate`, `arabianMate`, `attackingF2F7`, `attraction`, `backRankMate`, `balestraMate`, `bishopEndgame`, `blindSwineMate`, `bodenMate`, `capturingDefender`, `castling`, `clearance`, `collinearMove`, `cornerMate`, `crushing`, `defensiveMove`, `deflection`, `discoveredAttack`, `discoveredCheck`, `doubleCheck`, `dovetailMate`, `enPassant`, `endgame`, `epauletteMate`, `equality`, `exposedKing`, `fork`, `hangingPiece`, `hookMate`, `interference`, `intermezzo`, `killBoxMate`, `kingsideAttack`, `knightEndgame`, `long`, `master`, `masterVsMaster`, `mate`, `mateIn1`, `mateIn2`, `mateIn3`, `mateIn4`, `mateIn5`, `middlegame`, `morphysMate`, `oneMove`, `opening`, `operaMate`, `pawnEndgame`, `pillsburysMate`, `pin`, `promotion`, `queenEndgame`, `queenRookEndgame`, `queensideAttack`, `quietMove`, `rookEndgame`, `sacrifice`, `short`, `skewer`, `smotheredMate`, `superGM`, `swallowstailMate`, `trappedPiece`, `triangleMate`, `underPromotion`, `veryLong`, `vukovicMate`, `xRayAttack`, `zugzwang`.

For each theme column, `1` means the puzzle's `Themes` cell contains that exact tag and `0` means it does not. These are multi-hot indicators: a row can contain many ones. A zero means “tag absent,” not “theme unknown.” Each label's chess meaning is defined by Lichess's [theme reference](https://lichess.org/training/themes). This representation drops the original ordering of labels and does not carry puzzle attributes other than the `PuzzleId` join key and theme membership.


## 7. Provenance manifest: `data/processed/provenance_manifest.json`

The manifest records the seed and filters, immutable source paths and sizes, SHA-256 values and hash scopes, scan scope, completion state, output paths, and counts for the frozen inputs and four normalized database tables. The current schema marker is `source-normalized-v1`; its table list is `puzzle`, `puzzle_theme`, `game`, and `game_move`.

The puzzle source has a full-file hash. The compressed PGN source is 30,885,485,643 bytes, but the current sample and hash cover only 536,883,200 bytes of a compressed prefix. The PGN hash is not a full-file digest, and the sample is not representative of the full monthly archive. Raw compressed sources remain immutable on the SD card. Never decompress the full PGN archive to disk.

The manifest's source counts describe frozen/normalized records only. Derived model outputs and evaluation results must be recorded separately and must not be added as source fields or tables.

## 8. Audit artifacts

`artifacts/exploratory_audit.json` contains descriptive coverage and missingness summaries for frozen puzzle and game inputs; its Markdown companion is a rendered report. `artifacts/phase1_codebase_data_audit.json` records the inspected source schema, source counts, provenance scope, and resulting clean-slate schema; its Markdown companion explains the code/data boundary and cleanup. Neither report supplies local tactic ground truth or model-performance evidence.

## 9. References and interpretation cautions

- [Lichess Open Database](https://database.lichess.org/): source CSV schema, puzzle field notes, monthly PGN export, sample PGN tags, Glicko-2 Elo note, and CC0 release terms.
- [Lichess Puzzle Themes](https://lichess.org/training/themes): theme names and descriptions.
- The same source documentation explains that puzzle FEN is before the opponent's setup move, the first UCI move is the setup move, and the presented position is after that move. These semantics are preserved in this dictionary.
- Puzzle rating is a puzzle attribute; `WhiteElo` and `BlackElo` are player ratings. They are not interchangeable and do not form a paired observation of the same person.
