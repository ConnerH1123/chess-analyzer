# System Report — Phase 3 data preparation

## Decision

The repository is ready for model implementation, not for model use. The prior position-labeling and training workflow has been removed. Phase 3 now derives weak-label solver-position bags and group-safe splits outside the source database. The system does not predict tactics or analyze a user game.

## Data boundary

The frozen puzzle and game slices remain, along with their normalized source records and puzzle-theme matrix. SQLite contains only `puzzle`, `puzzle_theme`, `game`, and `game_move`. Puzzle themes remain source puzzle-level labels, not position-level truth.

The puzzle source hash is full-file. The game archive is 30,885,485,643 bytes, while the current PGN scan and hash cover 536,883,200 compressed bytes of a prefix. This is not a full-source hash or representative monthly sample.

## Current evidence and limitations

The Phase 1 audit records source counts, the inspected SQLite schema, prior derived-table removal, and the repository reset. Phase 3 records the split and feature provenance, but it does not establish trustworthy per-position reference labels. No current training run, heldout model evaluation, or game-position validation exists.

## Next decision

The next phase can implement model training and evaluation against the Phase 3 split artifacts. Defining and validating what counts as a helpful tactic remains necessary before making tactical-accuracy claims. This report is AI-drafted and requires project-owner verification.
