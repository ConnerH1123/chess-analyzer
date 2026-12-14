# System Charter and Artifact Registry — Phase 1

## Charter

- **Eventual objective:** Accept one user-supplied chess game and surface candidate tactical opportunities for the player to assess.
- **Current status:** Clean baseline only. No training method, tactic model, label-to-position mapping, or single-game review application is implemented.
- **Data boundary:** Preserve immutable compressed raw sources, frozen samples, and normalized source records. Puzzle themes describe puzzle records; they are not reviewed labels for individual board positions.
- **Rating semantics:** Puzzle difficulty `Rating` and game-player `Elo` remain distinct. Do not make rating-band claims or compare players.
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
| `artifacts/phase1_codebase_data_audit.md` and `.json` | Repository/data audit and reset verification | Current Phase 1 outputs |
| `artifacts/exploratory_audit.md` and `.json` | Descriptive frozen-data audit | Retained |

Model, position-label, and game-review artifacts are intentionally absent. Future artifacts require an approved design and must be versioned separately from source records.
