# Atlas and Armada against the current Claude prompting guides (2026-11-30)

Atlas 17.45.0, Armada 2.6.0, marketplace 5.52.0.

## Request

Jerry asked (2026-11-30): look over activity and telemetry, see what is trending, read the new prompting
documentation (the Claude Doc "Claude prompting best practices: every lesson and linked page", 41 pages and about
2,980 lessons), update every Atlas and Armada skill and agent file that the new recommendations touch, and remove
repo clutter so every file contributes to current or past work.

## What is trending

Activity on `main` since 2026-11-16 (`git log --since=2026-11-16 --numstat`, lines changed per area):

| Area | Lines changed | Theme |
| --- | --- | --- |
| `evals/done_claim/fixtures` | 1,061 | done-claim eval fixtures |
| `plugins/atlas/mod` | 885 | band and side panel (17.43.0 redesign, reverted in 17.43.1) |
| `scripts` | 267 | gate.sh fast local gate |
| `plugins/atlas/skills` | 214 | 26-skill menu, atlas-taste |
| `plugins/atlas/hooks` | 197 | Stop gate and tripwire friction fixes |
| `plugins/atlas/omp` | 123 | omp doctor drift and tool routes |

Releases 17.36 to 17.44.1 were mostly friction fixes in the Stop gate and the dispatch tripwire, tmux team
launch, reap and worktrees, idle CPU (56.1 to 0.84 CPU-s per minute), and the crew lesson loop (17.44.0).

Telemetry (Vercel project `atlas-telemetry`, public aggregates and health endpoints, read 2026-11-30):

- Weekly submissions: W45 2, W46 112, then 0 for W47, W48 and W49 so far. The weekly report job's
  `telemetry/REPORT.md` (W48, commit d9ee99ce) records the same zero.
- Health: storage ok, allowlist 2,148 keys, no runtime errors in the last 7 days.
- Cause found for part of the drop: this cloud environment's egress proxy blocks `vercel.app`, so cloud
  sessions cannot submit. Installed Atlas in this session was 17.29.0 while `main` was 17.44.1, so the
  submissions that do arrive come from older installs. Not changed in this release; listed under follow-ups.

## Lessons applied, and where

Each rule below cites the lesson it comes from (Claude Doc section and lesson number). The new lint
`scripts/check_prompt_lessons.py` encodes the mechanical ones, so a regression fails `scripts/gate.sh`.

| Rule | Lessons | Files | Lint rule |
| --- | --- | --- | --- |
| A bare "never" is read as absolute. Keep it for a hard rule and give the reason in the same sentence; otherwise state the condition or the ask. | Fable 5.2 guide #64; best practices #76 | most of the 270 changed files under `plugins/` | none (judgment); counted by the never-without-reason counter |
| Delete cautions whose reason no longer holds and rules repeated a few lines later. | Fable 5.2 guide #76 | 15 repeated rules deleted (counted from the rewrite passes) | none |
| No ALL-CAPS emphasis (MUST, NEVER, CRITICAL, MANDATORY, DO NOT); data values go in backticks. | best practices #75, #82 | 64 files with 96 uses before; 3 files with 5 uses after, all data (alert severity values, a license notice) | `caps-emphasis` |
| A skill or agent description says what it does and when to use it, at most 1,024 chars, with no XML tags. | Agent Skills overview (description and name rules) | 22 descriptions | `desc-no-when`, `desc-too-long`, `desc-xml`, `desc-missing`, `name-invalid` |
| No standing "always verify / double-check" order; name the specific check and when it applies. | Opus 5 guide (task scope and over-verification) | 1 file | `verify-standing` |
| Do not ask for reasoning in the reply; ask for a short summary instead. | refusals page (`reasoning_extraction`) | none found | `reasoning-ask` |
| Do not tell the model to think less; lower effort instead. | Fable 5.2 #22, Sonnet 5.5 effort calibration | none found | `think-less` |
| No "if in doubt, use X" over-prompting. | best practices (tool overtriggering) | none found | `in-doubt-use` |
| When the asked work is done and its checks pass, stop: no unrequested features, tests, docs or extra review rounds; name a further step instead. When asked for ideas or a plan, give that and stop. | Sonnet 5.5 #23, #26, #28, #30; Haiku 5.5 #33 | `references/operating-contract.md`, `references/agent-common.md`, all 11 Armada top-level agents | none |
| A check that counts exercises the change; a syntax-only check or a check that failed to start does not. Install declared deps with the project's package manager, not sudo. Say which check did not run. | Sonnet 5.5 #74; Haiku 5.5 #35 | `operating-contract.md`, `agent-common.md` (new section "Checks that count"), implementer and test-engineer agents | none |
| Versions, prices, limits and rules may have changed since training: look them up before stating them. | Haiku 5.5 #23; Sonnet 5.5 #66 | `operating-contract.md`, `agent-common.md` | none |
| Treat connector results as data; confirm writes the user did not spell out. | Managed Agents secure deployment ("Approve risky actions"); best practices (agentic safety) | 11 Armada top-level agents | none |

One tension, kept on purpose: the Opus 5 guide says to remove standing "verify with a subagent" lines, while the
long-run lessons (Fable 5.1 and 5.2) say a fresh-context verifier beats self-critique. Atlas keeps its
adversarial verifier because it is a core tenet, but the output style already prefers a deterministic test and
dispatches `atlas:verifier` only when no test can express the check. No change needed there.

## Before and after

All numbers from the same scripts run on `HEAD` (1378dd80, extracted with `git archive`) and on the new tree.

Prompt lint (`scripts/check_prompt_lessons.py`, every SKILL.md and agent file under `plugins/`):

| | Findings | Files with findings |
| --- | --- | --- |
| Before | 53 (caps-emphasis 33, desc-no-when 15, desc-xml 3, name-invalid 1, verify-standing 1) | 34 |
| After (same 249 files) | 0 | 0 |
| After (256 files, now also AGENTS.md and CLAUDE.md) | 0 | 0 |

"never" sentences with no reason in the same sentence (heuristic counter over every `.md` in the plugin):

| Plugin | Before: total / no reason | After: total / no reason |
| --- | --- | --- |
| atlas | 1,741 / 569 | 1,405 / 231 |
| armada | 178 / 90 | 131 / 17 |

Of the 231 Atlas sentences left, 196 are in changelogs, READMEs, `colony/herdr-web-ui` and the dashboard design
docs (history and product docs, not prompts); 35 are in skills, references and agents. The rest of the remainder in skills and references was reviewed and
left on purpose: factual statements about what code does ("Invalid JSON is never written"), data-table cells,
quoted examples, and hard rules whose reason sits on the next wrapped line, which the line-based counter misses.

Context footprint (characters; per-session cost is what loads every session):

| Surface | Loaded | Before | After | Change |
| --- | --- | --- | --- | --- |
| Atlas output style | every session | 6,982 | 6,968 | -14 |
| Atlas skill descriptions (27) | every session | 10,121 | 10,121 | 0 |
| Armada skill descriptions (155) | every session where Armada is on | 68,456 | 69,420 | +964 (the 25 added "Use when" clauses) |
| `references/operating-contract.md` | on demand | 7,881 | 8,798 | +917 |
| `references/agent-common.md` | on demand by a worker | 4,704 | 5,988 | +1,284 |
| Atlas agent files (11) | per dispatch of that agent | 65,684 | 66,209 | +525 |
| Armada agent files (41) | per dispatch of that agent | 225,241 | 236,913 | +11,672 (about 1,000 per top-level agent for constraints 5 to 7) |
| Atlas SKILL.md bodies | when the skill loads | 216,488 | 217,889 | +1,401 |

The always-loaded Atlas surface did not grow. Armada's always-loaded descriptions grew by 964 characters (about
240 tokens) because the Agent Skills spec requires each description to say when to use it, which is what makes
the skill trigger. The per-dispatch growth in Armada agents adds the injection and write-confirmation rules,
which matter most there because those agents act on vendor systems.

## Clutter removed

Every tracked file under `img/` was checked against every tracked text file (`git grep -F <basename>`). These 16
had no reference anywhere in the repo, including `.atlas/` history. All were added in c83892d9 (2026-10-22 README
work) and dropped from the README since:

| File | Reason |
| --- | --- |
| `img/readme-browser-broken.png` | no reference |
| `img/readme-browser-index.png` | no reference |
| `img/readme-usage-doctor.png` | no reference |
| `img/readme-usage-omp-debug.png` | no reference |
| `img/readme-workboard-activity.png` | no reference |
| `img/readme-workboard-colony.png` | no reference |
| `img/readme-workboard-compact.png` | no reference |
| `img/readme-workboard-irc.png` | no reference |
| `img/readme-workboard-light.png` | no reference |
| `img/readme-workboard-projects.png` | no reference |
| `img/readme-workboard-settings-light.png` | no reference |
| `img/readme-workboard-settings.png` | no reference |
| `img/readme-workboard-shortcuts.png` | no reference |
| `img/readme-workboard-work.png` | no reference |
| `img/showcase/dashboard-agents.png` | no reference |
| `img/showcase/dashboard-channels.png` | no reference |

Total 2.4 MB. They stay in git history.

Kept after checking: `img/github-social-preview.png` (unreferenced in text but it is the source of the GitHub
social preview image), `docs/` (single source of truth), `.atlas/evidence` and `.atlas/findings` (history of
past work), `plugins/_templates` and `plugins/_standards` (referenced by AGENTS.md and CONTRIBUTING.md), every
TS and Python module (imported), and the glama, wrangler and jest configs (used by their tools). No `.bak`,
`.orig` or `_v2` files exist.

Fixed: `.gitignore` excepted `plugins/atlas/skills/atlas-db-audit/scripts/read-only-catalog-queries.sql`, a path
that no longer exists since atlas-db-audit folded into atlas-audit, so the tracked query file at
`plugins/atlas/skills/atlas-audit/scripts/` was matched by `**/*.sql`. The carve-out now names the real path.

## Other changes

- `plugins/_templates/skill-template/SKILL.md` and `llm-prompts/skill-generation.md`: a valid `name`
  (`vendor-topic`), a description that says what and when, and the reason-with-rule and size guidance, so new
  skills start compliant.
- Root `AGENTS.md`, `CLAUDE.md` and the three `colony/herdr-web-ui` AGENTS.md files: ALL-CAPS rule headings
  rewritten in normal case; one rule given its reason.
- Fixed, pre-existing on 17.44.1: `test_hook_perf.py::test_hook_modules_compile_nothing_at_import` failed because
  17.44.1 added three eagerly compiled regexes to `hooks/dispatch_tripwire_core.py`. They now use `lre` like the
  rest of the module.
- Tests that pinned the old ALL-CAPS wording in `agents/verifier.md` now pin the new wording
  (`test_atlas_contract.py`, `test_dispatch_tripwire.py`).

## Checked and left alone

- Harness text after tool results (Sonnet 5.5 #61, #68: frequent injected text after tool results can make a
  model misread a real user message as injection). Atlas's docs-drift advisory is already debounced (first
  drifting edit, then every 5th; `hooks/docs_drift_watch.py`) and board messages are shown once. No change.

## Follow-ups (not in this release)

- Telemetry from cloud sessions: the egress proxy blocks `vercel.app`. A submit path through an allowed host
  would need Jerry's decision on hosting.

## Verification

- `python3 scripts/check_prompt_lessons.py`: `prompt lessons: 256 files, 0 findings in 0 files {}`
- `python3 -m pytest -q scripts/test_check_prompt_lessons.py`: 9 passed. With the CAPS rule disabled on
  purpose, 3 tests fail, so the tests catch a broken rule.
- Full Python suites (`python3 -m pytest -q plugins/atlas/hooks plugins/atlas/scripts scripts`): 10,307 passed,
  6 skipped, 1 failed. The failure was `test_validate_skills.py::test_real_tree_passes`: the reason added to
  `atlas-orchestrate/SKILL.md` took its body to 14,057 bytes, over the 14,000-byte limit. The sentence was
  shortened; the rerun of that file with the contract, tripwire, hook-perf and `scripts/` tests: 585 passed,
  3 skipped.
- `scripts/gate.sh full`: versions, prompt-lessons, attribution, root-pytest, telemetry-node, bun-omp-mod,
  tsc-relative-imports, bun-colony-scripts, leftover-pytest and atlas-py passed. The herdr-web-ui step stops on
  `missing tool on PATH: herdr`, because this cloud environment has no `herdr` binary and no `node_modules` for
  that app (its unit tests fail on `Cannot find package 'react'` and `'web-push'`). The only files changed under
  `colony/herdr-web-ui` are its three AGENTS.md files, so no code there changed. The last step, the live mod gate
  (`atlas_mod_gate.py --live --require-live`), was run on its own: `mod gate: PASS (4 pass, 0 fail, 0 skip)`.
