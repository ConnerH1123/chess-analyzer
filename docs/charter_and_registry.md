# System Charter and Artifact Registry — Phase 2

## Charter

- **Eventual objective:** Accept one user-supplied chess game and surface candidate tactical opportunities for the player to assess.
- **Current status:** Phase 1 source baseline retained. Phase 2 adds a separate Stockfish-screened `noTactic` game-stream pool. No tactic model or single-game review application is implemented.
- **Data boundary:** Preserve immutable compressed raw sources, frozen samples, and normalized source records. Puzzle themes describe puzzle records; they are not reviewed labels for individual board positions. The Phase 2 pool is a heuristic negative set, not human-verified position truth.
- **Rating semantics:** Puzzle difficulty `Rating` and game-player `Elo` remain distinct. Game Elo bands describe sampled source players only and do not establish chess strength or a player comparison.
- **Authority:** Any future system may offer candidates for review; the player retains decision authority. Accuracy and helpfulness criteria remain to be designed.
- **Owner and review date:** [TODO: project owner to complete].

## Current artifact registry

| Artifact | Purpose | Status |
|---|---|---|
| `data/frozen/puzzles.csv` | Bounded puzzle source records | Retained |
| `data/frozen/games.pgn` | Bounded game sample from a compressed source prefix | Retained; prefix scope must remain explicit |
| `data/processed/project.sqlite` | Normalized `puzzle`, `puzzle_theme`, `game`, and `game_move` tables | Retained; source-normalized schema only |
| `data/processed/puzzle_theme_matrix.csv` | Wide puzzle-by-theme representation | Retained; derived descriptive view |
| `data/processed/provenance_manifest.json` | Source, filter, scan, and count provenance | Retained and refreshed for the current schema |
| `data/derived/no_tactic_positions.csv` | Puzzle-shaped game streams screened for no clear tactic | Phase 2 derived examples; `noTactic` only |
| `data/derived/no_tactic_provenance.json` | Engine, source-game groups, selected plies, and screening provenance | Phase 2 run record; not a model evaluation report |
| `artifacts/phase1_codebase_data_audit.md` and `.json` | Repository/data audit and reset verification | Current Phase 1 outputs |
| `artifacts/exploratory_audit.md` and `.json` | Descriptive frozen-data audit | Retained |

Model and game-review artifacts are absent. The Phase 2 negative pool remains separate from source records and the SQLite database. Future position labels, splits, models, and evaluations require their own design and provenance.
