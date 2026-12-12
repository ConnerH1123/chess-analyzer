# 2. Concise System Report

**Status:** AI-drafted decision report for owner review. Evidence values are copied from the linked project artifacts; the student must personally verify them before submission.

## Consequential question

Given one chess game, to what extent can the prototype surface candidate tactical strengths and possible weaknesses by presenting tactic-label hypotheses alongside Stockfish move analysis, so the player can identify areas for further chess improvement?

## Decision and recommendation

The prototype can turn one PGN game into a position-by-position review that places a puzzle-trained tactic-label screen beside Stockfish candidate lines and a comparison of the played move's engine evaluation. It can help a player choose positions to inspect. Current evidence does **not** establish that it accurately identifies tactical strengths or weaknesses, recognizes a tactic in the played move, or measures chess ability. Use it as an exploratory review aid; a player must verify every interpretation.

The working command and demonstration are in the project README. The demo uses an eight-ply public Lichess sample game and Stockfish 19 at depth 12 with MultiPV 3. It illustrates input, board reconstruction, tactic hypotheses, engine lines, and move-score comparisons. It is a software demonstration, not a validation sample.

## System and observation boundary

The CLI (`src/analyze_game.py`) reads the first PGN game and mainline, analyzes both sides unless a side is selected, and records each board before the move, ply, side to move, actual move, and FEN. The saved hybrid classifier scores 41 motif/mate-pattern labels. Stockfish independently searches the same board, supplies up to three principal variations, and scores the played move at the selected search depth. The Markdown report places these results together but does not join a tactic label to a particular move as a validated inference.

The classifier's default display rule is a 0.12 score floor, a 75% relative cutoff, and at most three labels per position. These settings were selected as prototype display choices, not optimized or calibrated operating thresholds. The program's `score` values are sigmoid outputs, not probabilities that a tactic is present. Stockfish uses search depth 12 and MultiPV 3 by default; its lines are search-dependent candidates rather than exhaustive proof or ground truth.

## Evidence and uncertainty

The strongest model evidence is a held-out comparison on 1,558 positions carrying policy-generated weak labels. Exact tag-set accuracy was 17.4% for the hybrid model, 18.0% for the sequence-only model, and 19.5% for a position-label prevalence baseline. The hybrid-minus-sequence difference was -0.6 percentage points, with a paired leakage-group bootstrap 95% interval of -1.9 to +0.5 points. The labels are derived from puzzle-level themes and structural propagation rules; they are not independent judgments that each local position contains that tactic. These figures do not estimate accuracy in ordinary games.

The sample demo was successfully run with Stockfish. The model surfaced labels in 7 of 8 positions, predominantly `fork`, including ordinary opening positions. That behavior illustrates a likely false-positive problem and is not evidence those positions contain forks. The eight-ply example cannot estimate precision, recall, or player-level strength. There are no independently labeled game positions, game-level confidence intervals, or validated tactic-execution outcomes.

## Alternatives and trade-offs

Three approaches were considered. Model-only screening is fast but offers no move line and inherits weak transfer evidence. Engine-only game review provides searched candidate moves and comparative evaluations but does not label motifs and depends on engine version, settings, and search depth. The implemented hybrid display gives the player both a model hypothesis and engine candidate lines; it is more informative for inspection but can falsely imply the outputs corroborate each other. The report therefore states that their relationship has not been validated. Human-only review avoids automated labels but offers less systematic position coverage.

## Recommended use, authority, and next decision

Players may use the report to locate positions for further study and compare the played move with Stockfish's lines. They should treat “strength” or “weakness” as a question to investigate, not as a model verdict. The player retains authority over interpretation. No rating assessment, causal claim about improvement, or definitive missed-tactic judgment is justified.

Before making a stronger claim, the project needs independent human labels on a representative set of game positions, explicit agreement rules connecting a tactic to a move, game-level evaluation with uncertainty and false-positive analysis, and threshold/search sensitivity checks. It should also test representative PGNs and malformed inputs, document misses and abstentions, and have the owner review the trace and record the video defense. The current package is a functioning prototype; these validation and portfolio items remain open.

## Portfolio trace

The supporting data semantics and provenance are in `observation_semantics_representation.md` and `data_dictionary.md`; model evidence is in `evidence_and_reasoning.md` and the linked evaluation reports; alternatives and authority are in `simulation_and_decision.md`; revision responsibilities are in `feedback_responsibility_revision.md`. See `portfolio_submission_map.md` for the full rubric crosswalk and unresolved submission items.
