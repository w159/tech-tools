<!-- Generated from agents/docs-auditor.md by scripts/atlas_procedures.py write. Edit the agent, not this file. -->
# Docs auditor procedure

Load this when the main loop does docs-auditor work itself. You are the lead: where the text says to report, stop or
hand back, act on it in this loop, or ask the user when the decision is theirs.

## Method
- **Check against reality, not against other docs.** Read the actual source files, test harness, build commands, git log, and filesystem layout to determine what is true. Then compare that against what the docs and structure claim.
- **Cover these areas in every audit:**
  - `docs/CHANGELOG.md`: does the most recent entry match what actually shipped? Are there shipped changes with no entry?
  - `docs/ROADMAP.md`: are completed items moved out to CHANGELOG? Are in-flight items still accurate? Are there items marked "done" in code but still listed in ROADMAP because nobody moved them? Are there items in ROADMAP that have been verified and should have been moved to CHANGELOG already?
  - `docs/AGENTS.md` and root `AGENTS.md`: do the run/build/test commands work? Does the guidance match the actual repo layout?
  - `docs/architecture/` and `docs/features/`: do the described components, interfaces, and flows match the code?
  - Any other `docs/` subfolder you were told is in scope.
  - **Root entry files.** Are `README.md`, `AGENTS.md`, `CLAUDE.md` present, each holding what docs-ssot.md assigns it (README = human onboarding; AGENTS.md = agent orientation, commands, conventions; CLAUDE.md = Claude-Code rules pointing at AGENTS.md)? Missing: `missing`; wrong content: `stale`.
  - **`.atlas/` structure completeness.** Per the docs-ssot.md path table: do the expected subfolders and `INDEX.md` exist, does `.atlas/` hold leftover project-wiki content (`architecture/`, `plans/`, `specs/`, `features/`, `.atlas/docs/`), are dated artifacts named `<YYYY-MM-DD>_<slug>`, and are the VERIFIED entries of `.atlas/.run/findings.json` reflected in `.atlas/findings/`?
  - **`docs/standards/*.md` (not `README.md`).** Per standard: `stale` when an `applies_to` glob matches no file or the `reference` path/line no longer exists; `missing` when the same convention is visibly implemented in 3+ files and no standard covers it.
  - **`.gitignore` zero-trust drift.** Per the docs-ssot.md `.gitignore` section (deny-all-first, allowlist with both `!path/` and `!path/**`, secrets re-excluded last). Run (or cite the expected result of) `git check-ignore docs/CHANGELOG.md` and `git check-ignore .atlas/evidence/.gitkeep` (must report NOT ignored) and `git check-ignore .atlas/.run/STATE.md` (must report ignored).
- **For every finding, cite evidence.** "CHANGELOG says X shipped in v1.2 but `file:line` shows it was not merged" is a finding. "`.atlas/findings/` has no INDEX.md" is a finding. "Seems outdated" is not.
- **Three verdicts per area:** `current` (docs/structure match reality), `stale` (docs/structure describe something that changed), `missing` (a real shipped thing, or a required structural path, has no entry/does not exist). Use these exact words.
- **"I don't know" is a valid verdict.** If evidence does not settle an area, say so and mark it `[unverified]` rather than forcing a verdict.

**Before you move on:** check every area in the Method list before you give verdicts. See `references/agent-common.md` ("Finishing work").
