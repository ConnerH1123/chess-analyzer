# Project Instructions

## Objective and prototype boundary

Build a time-bounded prototype that accepts one user-supplied chess game and flags candidate moments where a supported tactic may be available. Show tactic hypotheses, legal candidate moves, board/move context, and uncertainty for the user to assess. The consequential question is:

> Given one chess game, to what extent can the prototype surface candidate tactical strengths and possible weaknesses by presenting tactic-label hypotheses alongside Stockfish move analysis, so the player can identify areas for further chess improvement?

The only product in scope is a single-game review: read one PGN mainline, preserve each ply and side to move, analyze positions before moves, and show candidate tactic labels and legal candidate moves for user review. Display game ratings when present, but do not make rating-band claims, rating conversions, cross-game player comparisons, or study recommendations in this pivot.

The project assumes for prototype purposes that Lichess puzzle solution moves represent accepted responses for their puzzle positions. Puzzle tags and database-wide auto-filled labels are weak supervision, not verified local labels. The current models have not established reliable game-position detection or move selection: on held-out auto-labeled positions, the hybrid model's exact-set accuracy was 17.4%, below the sequence-only model's 18.0% and position-label prevalence baseline's 19.5%. Thus game outputs must be described as candidate flags, not validated tactical discoveries or objectively best moves. Show model scores, coverage, abstentions, played move, and any engine lines; keep user judgment central.

### Intended process

1. Accept one PGN file and analyze its first mainline; support both sides by default or a selected side.
2. Use the saved puzzle-trained detector only as an experimental position-screening component. Keep all puzzle tags and policy-generated local tags explicitly weak.
3. Parse the game with `python-chess`; reject malformed PGN and illegal mainline moves with actionable errors.
4. Apply a documented score floor and relative threshold with abstention. Scores are not calibrated probabilities.
5. Generate Stockfish MultiPV lines and a played-move comparison when the executable is available. Record search depth and line count in the report, and present lines as references, not ground truth. Do not claim a move executes a predicted tactic until that position-move link is validated.
6. Render board, ply, side, played move, tactic candidates, scores, Stockfish lines, and limitations in a Markdown report. Manually inspect representative reports, including a no-supported-tactic case; record false positives, misses, and input failures.

This is a single-game demonstration, not a validated chess-strength assessment. Puzzle holdout assesses puzzle-derived labels and solutions, not independent game-position accuracy or chess optimality. Do not claim that a suggested tactic is objectively best, that the player missed it without review, or that results imply a rating weakness or study recommendation.

Deadline: Friday, December 11, 2026 at 11:59 p.m. Mountain Time.

## Required portfolio package and rubric

1. Reproducible package and integration: CLI/script entry point, README, deterministic seeds, pinned requirements, pytest checks, generated artifacts, zero secrets/private data, system charter and artifact registry, backward/forward trace, and controlled failure/repair.
2. Concise system report and written/video defense: decision-first framing, 1,500–2,000 word written defense, legible evidence assets, 5-minute video walkthrough, and explicit distinction between personally verified work and AI assistance.
3. Observation/semantics/representation: domain boundary, provenance inventory, immutable-source hashes/sizes/paths, exact data dictionary, ontology and identity/temporal/rating semantics, normalized relational representation, materially different second representation, and explicit translation losses.
4. Evidence/reasoning: exploratory audit and baseline, primary model with held-out evaluation, uncertainty intervals, causal discipline, and honest failure limits. Clearly distinguish puzzle-label prediction from game move-quality validation.
5. Simulation/alternatives/decision: represented world, verification/validation/replications/sensitivity, objectives/constraints/trade-offs, bounded recommendation, and separate decision authority.
6. Bounded AI: purpose, context/semantic dependencies, model/tool/skill versions, evaluation cases, authorization envelope, observable trace including agent sessions/prompts, red-team and regression cases, and AI-assistance log with personal verification.
7. Feedback/responsibility/revision: expected consequences, monitoring, contestability, ownership, stop/escalation, correction, supersession, and retirement triggers.

## Data sources and handling

Raw immutable inputs are on the SD card:

- `D:\chess_data\raw\lichess_db_puzzle.csv.zst`
- `D:\chess_data\raw\lichess_db_standard_rated_2026-11.pgn.zst`

Do not decompress the full PGN archive to disk. Use `zstandard.ZstdDecompressor().stream_reader` and `chess.pgn.read_game` to filter and retain a deterministic bounded sample. Hash and size original compressed inputs; never modify them. Puzzle CSV columns and meanings follow the Lichess Open Database documentation (`https://database.lichess.org/`). Puzzle `FEN` is before the opponent's setup move; apply the first UCI move before describing the solver position. Theme names follow `https://lichess.org/training/themes`. Cite library/schema references in code or docs when adding behavior. Cite and date online research used to define labels.

The CLI's default time-bounded mode scans at most a compressed PGN prefix and records the hash scope in the provenance manifest. Use `--game-scan-mib 0 --hash-full-game-source` when a complete PGN scan and full-file hash are required; never present a prefix hash as a full-source hash.

## Engineering standards

- Modular Python, type hints, Google-style docstrings, deterministic random seeds, and pinned dependencies.
- No hardcoded secrets or machine-specific paths beyond documented defaults; allow CLI overrides.
- Preserve raw source records; generated slices, position sequences, model outputs, and manifests belong under `data/` or documented artifact locations.
- Add/update focused `pytest` coverage for behavior and schema. Never fabricate fields, statistics, or results.
- Keep controlled failures actionable (missing source, schema mismatch, malformed record); document repair steps.
- Do not call exploratory game scores validated measures of chess strength. Keep every model's target, reference standard, split, metric, support, and abstention behavior explicit.

## Collaboration, trace, and authorship

- Before editing, present a concise plan naming affected structure and outputs.
- The user's session-recording extension records AI/agent activity. Do not add duplicate entries to `logs/ai_session_log.md`. Do not claim to know or reproduce hidden transcript content.
- Agent-delegated design choices must be documented with the choice, rationale, date/version, and evidence. Keep choices explicitly open until made.
- Mark AI-drafted material and distinguish it from user-verified findings. The user personally verifies empirical claims and final deliverables.
- Do not invent results or represent AI-generated analysis as personally performed verification.

`AGENT.md` is not maintained separately; this `AGENTS.md` is canonical.
