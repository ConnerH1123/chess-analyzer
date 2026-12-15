# Bounded AI Package — Phase 1 status

## Current status

The source tables remain at the clean Phase 1 baseline. Phase 2 provides a separate Stockfish-screened `noTactic` game-stream pool, but it is a heuristic negative set rather than human-verified position truth. Phase 3 prepares weak-label solver-position bags and group-safe splits outside the source database. No tactic model or model-driven game-review feature is active. No model/tool version, inference authorization, or model evaluation cases have been selected for a future implementation.

## Authorization boundary

Future AI-assisted development must use only the user-authorized source records and explicitly approved derived datasets. Source puzzle themes are puzzle-level metadata; they must not be silently promoted to position-level labels. Raw archives are immutable and remain on the SD card. Do not decompress the full PGN archive to disk.

The Phase 2 pool and Phase 3 bags/splits are stored outside `project.sqlite`. Phase 3 groups by source game identity and repeated board placements; its split artifacts are not model-performance evidence. Describe the Phase 2 labels as Stockfish-screened rather than ground truth.

The player's decision authority and the model's permitted role will be specified after the new target definition and evaluation protocol are approved. Do not present future candidate scores as established chess truth without evidence.

## Trace and verification

The session-recording extension is the authoritative record of AI/agent activity. Do not reproduce hidden transcripts or create duplicate entries in `logs/ai_session_log.md`. Future model work must record model/tool versions, configuration, run inputs, evaluation cases, and human verification in its own run artifacts.
