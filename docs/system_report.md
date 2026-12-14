# System Report — Phase 1 clean baseline

## Decision

The repository is ready for a new modeling design, not for model use. The prior position-labeling and training workflow has been removed. The retained system prepares and audits bounded source data; it does not predict tactics or analyze a user game.

## Data boundary

The frozen puzzle and game slices remain, along with their normalized source records and puzzle-theme matrix. SQLite contains only `puzzle`, `puzzle_theme`, `game`, and `game_move`. Puzzle themes remain source puzzle-level labels, not position-level truth.

The puzzle source hash is full-file. The game archive is 30,885,485,643 bytes, while the current PGN scan and hash cover 536,883,200 compressed bytes of a prefix. This is not a full-source hash or representative monthly sample.

## Current evidence and limitations

The Phase 1 audit records source counts, the inspected SQLite schema, prior derived-table removal, and the repository reset. No current training run, heldout model evaluation, or game-position validation exists. A future model must first define “helpfully applied,” establish trustworthy reference labels, and lock grouped train/validation/test procedures.

## Next decision

The next phase should design the model target and Stockfish/human reference strategy before generating labels or training code. This report is an AI-drafted status summary and requires project-owner verification.
