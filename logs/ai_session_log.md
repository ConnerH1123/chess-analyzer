# AI Session Log (Append-Only)

**File Purpose:** Observable record for the bounded AI package, linked to the user's full saved conversation transcripts.

**Expected Format & Fill-In Guide:** Append one entry per relevant agent/session. Preserve prior entries; record prompt/task summary, outputs, decisions, evidence, and personal verification. Never fabricate missing transcript details.

## Entries

### 2026-12-10 - workspace setup request

- **Agent/model/tool versions:** Codex session; exact model build [TODO: verify from session UI]; Python 3.13 available in environment.
- **Prompt/task summary:** User requested workspace structure, venv/dependencies, streaming Lichess slice pipeline, tests, AGENTS instructions, and rubric deliverable templates. Full request is in the saved conversation transcript.
- **Files/actions/outputs:** Created `AGENTS.md`, README, pinned requirements, streaming preparation and CLI scripts, tests, rubric templates under `docs/`, an evidence-register JSON template under `artifacts/`, `.gitignore`, and data folder placeholders. Created `.venv` and installed all pinned requirements successfully.
- **Decisions or assumptions:** Seeded reservoir sampling; puzzle validity filter checks all UCI moves after setup; exclude likely bullet using explicit 40-move clock budget threshold; raw compressed sources are read-only inputs.
- **Transcript reference:** [TODO: link to this saved conversation in user's transcript store.]
- **AI-drafted portions:** All scaffolds and initial implementation in this setup task.
- **Personal verification performed/by whom/date:** Not yet personally verified by the user. No empirical data run or result claimed.
- **Unverified claims and follow-up:** User should review schema/filter behavior, run pytest and the pipeline against the SD-card data, inspect generated counts/artifacts, then mark personally verified work and results. The requested tests were authored but not run. No empirical data was processed in this setup session.

### 2026-12-10 - progress display update

- **Agent/model/tool versions:** Codex session; exact model build [TODO: verify from session UI].
- **Prompt/task summary:** User asked for a terminal status bar during data loading.
- **Files/actions/outputs:** Added stderr progress bars for compressed-source hashing and the puzzle/game archive scans; updated README quickstart notes.
- **Decisions or assumptions:** Progress reports compressed bytes consumed plus records scanned; source sizes determine percentage. No new dependency added.
- **Transcript reference:** [TODO: link to this saved conversation in user's transcript store.]
- **AI-drafted portions:** Progress display implementation and documentation update.
- **Personal verification performed/by whom/date:** Not run against the large source archives; no manual user verification recorded yet.
- **Unverified claims and follow-up:** Confirm progress output and display behavior when running the CLI against the SD-card inputs.
