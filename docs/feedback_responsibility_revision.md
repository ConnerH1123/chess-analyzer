# 8. Feedback, Responsibility, and Revision Plan

**File Purpose:** Fulfills the feedback/responsibility/revision rubric with consequences, monitoring, contestability, ownership, escalation, correction, supersession, and retirement.

**Expected Format & Fill-In Guide:** Name accountable people/roles and operational thresholds; use `[TODO: ...]` until agreed and verified.

## Expected consequences

The player may use candidate flags to inspect a single game more closely. False positives can waste study time; false negatives can create false reassurance. The model is not validated on game positions and did not beat its weak-label prevalence baseline. The report therefore presents hypotheses and scores for review, not a definitive assessment. No user feedback has yet been collected.

## Monitoring and contestability

| Signal/complaint | Collection method | Frequency | Threshold/action | Owner |
|---|---|---|---|---|
| False-positive tactic label | Player/reviewer records PGN identity, ply, FEN, model label/score, and disagreement in a local review note | Per analyzed game during prototype use | Any disputed label is marked unverified and excluded from claims until independently reviewed | Student/project owner (name to fill) |
| Possible missed tactic | Player/reviewer records position and independently identified candidate move | Per analyzed game during prototype use | Treat as a model miss; retain it for future evaluation, do not use absence of flags as evidence no tactic exists | Student/project owner (name to fill) |
| Input/engine failure | CLI stderr and generated report status; user preserves command and error | Every run | Stop interpretation if PGN parsing, legal move sequence, or UCI startup fails | Student/project owner (name to fill) |

- **How a player can challenge a result:** This prototype has no feedback submission UI. The player can preserve a local copy of the PGN/report and annotate the disputed ply, FEN, label, score, played move, and reason for challenge.
- **How disputes are reviewed and answered:** Proposed manual process: project owner reviews the board and engine settings, records a correction note without overwriting the generated report, and links the corrected assessment and date. No operational service or response-time commitment exists.

## Ownership, stop/escalation, and correction

- **Accountable owner:** Student/project submitter; personal name and reviewer must be added before submission.
- **Stop conditions:** Stop using output for interpretation if position/move alignment is wrong, the PGN has parse/legality errors, Stockfish failed to launch where engine claims are being made, or a reader treats scores as calibrated/validated. Do not interpret no candidate flag as proof that a tactic was absent.
- **Escalation contact/process:** The local prototype has no support channel. Disputes go to the named course project owner/reviewer after they are identified; until then, pause claims that rely on the disputed result.
- **Correction procedure and audit trail:** Preserve the original PGN and generated report; append the disputed ply, reviewer, date, correction rationale, engine/version/settings, and corrected interpretation in a separate local note. If code/model changes, generate a new report and version record rather than silently replacing the old output. This procedure is documented but not automated.

## Version supersession and retirement

- **Versioning/change log:** The registry identifies the current CLI and model artifacts. Future changes should record date, code/model hash, thresholds, engine version/settings, and report output. No automated versioned release log currently exists.
- **Supersession notice and migration:** Mark a previous report superseded when its parser, model, thresholds, engine, or source game changes; preserve it and create a replacement with the updated settings. No migration tool is implemented.
- **Retirement triggers and data disposition:** Retire this prototype if board/move alignment cannot be trusted, independent validation shows unusable false-positive/miss rates, or users cannot distinguish hypotheses from findings. Delete local user PGNs/reports when no longer needed; the CLI does not transmit them or provide a retention manager.
