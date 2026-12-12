# Portfolio Submission Map

This index maps the project files to the assignment's **ten top-level submission components**: the eight numbered portfolio packages, the written defense, and the video walkthrough. The [attached assignment document](../final_semester_project_portfolio_and_individual_defense%20%281%29.md) is treated as rubric and submission-format reference. The user's request controls this project's revised single-game question and the instruction to leave code behavior unchanged. Supporting assets are linked from the relevant package. The grading rubric has seven criteria; the crosswalk below shows where each is addressed.

## Ten top-level deliverables

| # | Assignment deliverable | Project artifact | Current status |
|---:|---|---|---|
| 1 | Reproducible project package | [README and quickstart](../README.md), [`requirements.txt`](../requirements.txt), [`src/analyze_game.py`](../src/analyze_game.py), [`tests/`](../tests/), [`demo.pgn`](../demo.pgn), [`demo_tactic_review.md`](../demo_tactic_review.md) | CLI and demo run with Python 3.13.15, python-chess, the saved model, and Stockfish 19. Requirements are pinned. The archive and executable are local and ignored by source control; the source repository has no Git metadata in this workspace. |
| 2 | Concise system report | [System report](system_report.md) | Drafted for decision-first review; AI-drafted, project-owner review pending. |
| 3 | System charter and artifact registry | [Charter and registry](charter_and_registry.md) | Updated to the single-game strengths/weaknesses question; owner and personal verification fields remain open. |
| 4 | Observation, semantics, and representation package | [Observation and representation](observation_semantics_representation.md), [Data dictionary](data_dictionary.md), [Target policy](modeling_target_policy.md), [`data/processed/project.sqlite`](../data/processed/project.sqlite), [`data/processed/puzzle_theme_matrix.csv`](../data/processed/puzzle_theme_matrix.csv) | Source, field, relational, and alternate representations are documented. The current game input is a user-supplied PGN; puzzle archives are model-training references. |
| 5 | Evidence and reasoning package | [Evidence and reasoning](evidence_and_reasoning.md), [`artifacts/autofill_position_supervision/autofill_position_training_evaluation.md`](../artifacts/autofill_position_supervision/autofill_position_training_evaluation.md), [`artifacts/tactic_detector_evaluation.md`](../artifacts/tactic_detector_evaluation.md), [`artifacts/exploratory_audit.md`](../artifacts/exploratory_audit.md) | Existing evaluations are reported with their weak-label scope and limits. The exploratory audit is an earlier snapshot; no game-position validation exists. |
| 6 | Simulation, alternatives, and decision package | [Simulation and decision](simulation_and_decision.md), [`demo_tactic_review.md`](../demo_tactic_review.md) | End-to-end engine-backed demo exists. Sensitivity and human-reviewed game validation remain limited or outstanding. |
| 7 | Bounded AI package | [Bounded AI package](bounded_ai_package.md), [`logs/ai_session_log.md`](../logs/ai_session_log.md) | Purpose and authorization are documented. The session-recording extension is the authoritative trace; this workspace does not contain a complete user-verified trace or completed red-team sign-off. |
| 8 | Feedback, responsibility, and revision plan | [Feedback and revision](feedback_responsibility_revision.md) | A local prototype plan is documented; ownership and operational feedback are not implemented. |
| 9 | 1,500–2,000 word written defense | [Written defense](written_defense.md) | AI-drafted at rubric length; the student must verify claims, add personal checks, and approve the final version. |
| 10 | Five-minute video walkthrough | [Video walkthrough script](video_walkthrough_script.md) | Script and timing prepared; recording and submission are outstanding. |

## Seven grading criteria crosswalk

| Rubric criterion | Primary evidence | Current limitation to state in the defense |
|---|---|---|
| Domain and observation (15) | Charter; provenance inventory; PGN parser/report | One demo game does not validate general game observation; source archive game hash is prefix-scoped. |
| Semantics and representation (15) | Data dictionary; target policy; SQLite and theme matrix | The theme matrix loses ordering and relational context; game report is a rendered output, not a validated tactical ground-truth table. |
| Reasoning and uncertainty (20) | Evidence package and model reports | Position-supervised exact-set accuracy (17.4%) is below sequence-only (18.0%) and prevalence baseline (19.5%) on 1,558 weakly auto-labeled positions; no independent game labels. |
| Simulation and alternatives (15) | Decision package; demo report; Stockfish lines | A single depth-12/MultiPV-3 run is illustrative, not a replication or robust engine sensitivity study. |
| Decision, action, and responsibility (15) | Charter; feedback/revision plan; report caveats | Player remains decision authority; accountable project owner, monitoring operation, feedback capture, and correction log need student completion. |
| Integration and reproducibility (10) | README; requirements; CLI; tests; demo files | No Git repository metadata is present; full backward/forward trace and portfolio-level controlled failure evidence require student review. |
| Communication and written defense (10) | System report; written defense; video script | Defense is AI-drafted and requires personal verification; video has not been recorded. |

## Submission checks still requiring the student

- Read and personally verify the system report, evidence claims, and written defense against the linked artifacts.
- Add the project owner/reviewer identity and confirm who makes the final submission decision.
- Review and, if possible, annotate more than the single demo game; record misses and false positives without presenting one example as performance validation.
- Record the five-minute video and verify that its spoken claims match the final artifacts.
- Capture or link the session-recording extension's actual trace and complete the personal AI-assistance declaration. Do not infer or recreate hidden activity records.
