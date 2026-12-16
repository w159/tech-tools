# Roadmap sweep, 2026-12-16

On 2026-12-16 the ROADMAP held 165 open items. Classification, from `.atlas/.run/research/roadmap-items.json`:

| Class | Count |
|---|---|
| Finishable in code | 84 |
| Needs a live session | 33 |
| Needs outside access | 19 |
| Needs an owner decision | 17 |
| Unclear | 9 |
| Stale (already fixed) | 3 |

Result for the 84 code items, latest verdict per item from `.atlas/.run/research/roadmap-progress.jsonl` (atlas 18.2.0): not attempted 28, partial 23, done 20, already-done 7, skipped 6. Items "not attempted" were not reached in this sweep and stay open. Every `done` and `already-done` proof named below was re-run or read before ROADMAP.md was changed: the pytest and bun suites for those items passed on 2026-12-16.

## Code items

| Id | Verdict | Item | Proof or reason |
|---|---|---|---|
| R009 | partial |  Hook friction consolidation (added 2026-10-13, after atlas 12.0.0): the | plan doc exists; landed formatter crash/timeout friction row dedupe per (session, category, ext). Payload control-char tolerance already pre |
| R012 | not attempted |  `atlas_doctor` has no check that verifies claude-mem, | not attempted |
| R015 | done |  Per-lesson targeted outcomes: credit a lesson against the outcome it is about ( | python3.14 -m pytest test_atlas_trials.py test_lesson_trials_wiring.py -q -> passed |
| R016 | partial |  Use the lesson trials engine for gate ablation: put each gate condition on the  | engine gate_on existed; wired only condition (e) via opt-in ATLAS_GATE_ABLATION=on (default off keeps test_completion_gate.py, owned by anot |
| R017 | done |  A live lift report after 50 counted sessions: on and off clean rates per lesson | cd plugins/atlas/scripts && python3.14 -m pytest test_atlas_trials.py -q -p no:cacheprovider -> 48 passed (3 n |
| R021 | partial |  Pins for published benchmark numbers: crew benchmarks, hook latency and verifie | design choice: pinned the verifier catch rates (count/15, percent and Wilson interval recomputed) in the seeded-eval audit; crew benchmarks  |
| R022 | skipped |  Full CI typecheck of the mod: `.github/workflows/tests.yml` gates only unresolv | owner decision the ROADMAP asks for: Needs a decision: tests.yml states only the attribution check runs on GitHub by design. Local error-cou |
| R025 | partial |  Learned or outcome-fed model routing per seat: seats still use the fixed models | added `record <role> <model> ok/fail` and `learn` CLI (outcomes jsonl -> routing file); remaining: nothing calls `record` automatically afte |
| R026 | partial |  Best-of-N attempts in worktrees, chosen by tests and the verifier (worktree iso | first slice: spawn-team --attempts N (expand_attempts clones the one editor into N worktree attempts) and pick-attempt subcommand; remaining |
| R029 | partial |  Per-agent identity for in-process dispatches: an in-process verifier still stam | Stamp identity is now enforced automatically once the host recorded any stamper identity in the session; with none recorded a verifier dispa |
| R030 | done |  `ATLAS_WORKER_NAME` trust: the process environment can set it, so a worker name | python3.14 -m pytest test_atlas_finding_worker_token.py + 4 finding test files -q -> 45 passed (2 failed befor |
| R035 | partial |  Control idioms: the critics still count more than one (chips, `-` toggles, `-`  | first slice (one chip or suffix per row, idioms.test.ts) already landed; merging the toggle, [-] host mark and HUD title chip changes band_1 |
| R036 | done |  Sparse tabs in a fresh session: team, channel, core and board show a header, on | cd plugins/atlas && bun test mod -> 4067 pass, 0 fail (new tab-reflow.test.ts 22 pass and chart-encoding.test. |
| R037 | done |  Section reflow between states: sections still change count and order between id | cd plugins/atlas && bun test mod -> 4067 pass, 0 fail (new tab-reflow.test.ts 22 pass and chart-encoding.test. |
| R038 | partial |  Chart encoding: the ACTIVITY chart's bucket, axis and prev marker are still rea | budget: spark-flatten cause not reproduced; band spark (band-frame.ts:183-186) is 8 x 7.5s scaled with min m.scale from the ACTIVITY bucket, |
| R042 | done |  Calibrate the done-claim check (completion gate letter `v`) from the `decision. | python3.14 -m pytest test_done_claim.py -q -> passed |
| R043 | not attempted |  Add the Claude Platform on AWS and Bedrock Mantle env names to the Ollama worke | not attempted |
| R044 | done |  Mux failover for a worker that authenticates only through `ATLAS_WORKER_FORWARD | python3.14 -m pytest test_atlas_channels.py test_atlas_todo_fail_closed.py test_atlas_mux.py -q -> 286 passed |
| R046 | already-done |  Band at 110 columns drops the blocked reason (`- stop refused`, `- 1 failed`),  | plugins/atlas/mod/view/band/mission-layout.ts:359 (reason kept at 110 and 100 cols, bar and slab forms); locke |
| R047 | partial |  SUBAGENTS folds to its title at 110 columns while agents run; the rows should s | Pinned: merged and unmerged HUD at 110 cols keeps a row for every running worker from 8 rows up. Below 8 rows (HUD_MAX_ROWS=6 cannot hold pl |
| R048 | done |  SUBAGENTS `LAST` content quality: some rows still show a shell command stub (`r | cd plugins/atlas && bun test mod/view/hud/hud-last-shell.test.ts mod/view/hud/hud.test.ts mod/view/hud/hud-age |
| R049 | partial |  SUBAGENTS `FN` detection is text-based (it reads the worker's report); a worker | file in use: plugins/atlas/mod/view/hud/hud.ts (functionsIn) carries another worker's uncommitted edit. A structured FN count also needs a n |
| R050 | done |  `contracts/hud-golden.ts` holds the older `agentRows` form (`AGENT STATE TASK L | cd plugins/atlas && bun test mod/view/hud/hud-surface.test.ts -> 59 pass 0 fail |
| R052 | not attempted |  Prune `.atlas/.run/atlas-scope/*.json`: one file is stored per session by the a | not attempted |
| R053 | already-done |  `NO_COLOR` support is not built (see also the ANSI-without-TTY item below). | plugins/atlas/scripts/atlas_irc.py:1709, plugins/atlas/scripts/atlas_statusline.py:931 |
| R054 | partial |  `bench_hooks.py --bytes` does not measure the worker inbox wrapper, `docs_drift | docs_drift_watch now measured (docs drift edit, 178 bytes, scratch <cwd>-drift repo with docs/ and a staged file); worker inbox wrapper and  |
| R055 | partial |  Completion gate (r) returns before the other conditions are evaluated, so a blo | Fixed the (r) block restarting the (n) loop count (own marker gate-loop-<session>.r). Not done: (r) still returns before the other letters a |
| R056 | not attempted |  Dashboard page helpers that `fallow dupes` reports as duplicated (802 lines) we | not attempted |
| R057 | not attempted |  Doctor layout: a stray whose archive destination would sit inside the stray its | not attempted |
| R058 | not attempted |  Worker card head row overflows: `plugins/atlas/mod/view/transcript/cards.tsx` ` | not attempted |
| R059 | not attempted |  Wide-character table: `plugins/atlas/mod/design/theme.ts` (about line 172) coun | not attempted |
| R060 | not attempted |  A running worker can read as ended: `plugins/atlas/mod/view/transcript/outcome. | not attempted |
| R063 | skipped |  Add a `tsc --noEmit` step for the omp sources (no type check runs in CI). | owner decision the ROADMAP asks for: Needs a decision: tests.yml states only the attribution check runs on GitHub by design. A tsc step reve |
| R066 | already-done |  3.1 worker-side push of board notes: the dashboard side already streams `irc`,  | plugins/atlas/hooks/worker_inbox.py:1-12 (PostToolUse drain pushes board notes into the worker); atlas_dashboa |
| R069 | done |  Band parity below 120 columns and the START lane text ("working" vs "starting") | cd plugins/atlas && bun test mod/view/band/band-design.test.ts -> 24 pass 0 fail |
| R070 | not attempted |  `format_after_edit` reformatted whole files on a one-line Edit (the P4 worker s | not attempted |
| R071 | skipped |  Global projects table cleanup: 346 non-canonical rows. | ROADMAP.md:309 says 'Needs a decision and a copy-first run: it modifies the global ~/.atlas/atlas.db' (owner decision, and the target is out |
| R073 | already-done |  Parity-round verifier holes deferred: (2) long workers fall out of the 10 s bur | (2) tripwire_dispatch_spec.py:126,236 HOLD_SECS=300 keeps an open slot past the burst window; (5) test_tripwir |
| R074 | not attempted |  `recall_gate` costs 159 ms per tool call: move the marker check ahead of the pl | not attempted |
| R080 | not attempted |  Pre-existing environment-dependent test failures, re-measured 2026-10-14 on the | not attempted |
| R082 | not attempted |  completion_gate fixes: (a) `_check_evidence` only counts top-level files in `.a | not attempted |
| R083 | partial |  dispatch_tripwire 30% speedup not met (sqlite is about 1.5 ms; per-call recompi | recompile lever already gone: thin entry, no re.compile in the core (warm run 20-30 ms, interpreter+json+re imports dominate); 30% target no |
| R084 | already-done |  Hooks tolerate raw control characters in every payload (todo t417c7495); port t | plugins/atlas/hooks/crew_worker.py:374 strict=False; plugins/atlas/omp/mandates.ts:267-273 gitSubcommands hand |
| R089 | done |  Lead step loop is a contract line only; no automation ends a worker and spawns  | python3.14 -m pytest test_atlas_mux_attempts.py test_atlas_mux.py -q -> 235 passed |
| R091 | partial |  SessionStart context target <= 2000 bytes (about 3400 now; a test pins the full | file in use: hooks/session_boot_core.py and an untracked test_session_boot_budget.py already carry another worker's uncommitted R091 slice |
| R092 | skipped |  Full scorecard diff vs the 12.3.1 baseline, and an independent verifier review  | needs a 12.3.1 baseline scorecard run and an independent verifier review of W15 policy (owner policy confirmation requested by ROADMAP: conf |
| R093 | not attempted |  Before/after report HTML with live captures and metrics. | not attempted |
| R095 | not attempted |  Show full role names ("Lead Agent"), not two-letter initials ("LE"), wherever s | not attempted |
| R096 | partial |  Message any colony member directly (DM or `/msg`) from the mod or omp surface ( | mod surface done: /atlas-msg <member> <text> posts through the sidebar note intent (fail-first: msg.test.ts failed on missing ./msg). Sideba |
| R097 | partial |  Merge and deduplicate skills, agents, scripts and hooks to remove repeated text | first slice: one canonical contract-fallback sentence across all skills, pinned by a contract test; remaining: dedupe of agents, scripts, ho |
| R102 | already-done |  Find and fix the writer that created `plugins/atlas/skills/.atlas/.run/channels | plugins/atlas/scripts/atlas_paths.py:20-47 (_marketplace_root via sanitize); atlas_todo.py:132-143 (_resolve_b |
| R105 | done |  `rig capture` of a seat whose process has exited returns only the shell; `agent | python3.14 -m pytest test_atlas_rig_more.py test_atlas_rig.py -q -p no:cacheprovider -> 83 passed (new test fa |
| R118 | not attempted |  `route_projects` `failures_7d` still counts dismissed items. | not attempted |
| R119 | not attempted |  The Dismissed/Restore list and the Overview dismiss refresh have no automated t | not attempted |
| R120 | done |  Self-fix DONE detection is a heuristic (no explicit DONE signal). | python3.14 -m pytest test_atlas_selffix*.py -q -> 239 passed |
| R121 | already-done |  `reap_tick` runs without `keep=`; it relies on live-pid and the 2h TTL. | plugins/atlas/scripts/atlas_dashboard.py:3222-3225; test_atlas_dashboard.py:1965 test_reap_tick_keeps_the_name |
| R122 | done | Per-wave cost/token ledger + rollup (persona P2). | python3.14 -m pytest test_atlas_db_wave_ledger.py test_atlas_db.py -q -p no:cacheprovider -> 146 passed (new t |
| R123 | not attempted | `atlas-release` changelog assembly from merged PRs (P6). | not attempted |
| R124 | done | Sweep historical-duplicate detection + contributor reply kit (P6). | python3.14 -m pytest test_sweep_duplicates.py test_sweep_state.py -q -> passed (202 across 4 files) |
| R125 | skipped | Signed audit-pack export + read-only connector profile across 12 connectors (P4) | spans 12 servers plus a signing design; no server has node_modules (npm install not authorized) and rebuild_armada_bundles.mjs needs Node 22 |
| R126 | partial | Telemetry gaps 1-7 of findings.json mapping (friction_events, verifications, err | file in use: atlas_db.py has uncommitted edits from another worker; gaps 1-4 already landed earlier (friction_rank, error_clusters, verifier |
| R127 | partial | Headless per-stage orchestration loop for `context_limit_exceeded`. | loop (atlas_stage_loop.py) now documented in the orchestrate tuning reference with a pointer test (failed first); remaining: live claude -p  |
| R132 | not attempted | `atlas_dashboard.py` monolith extraction. | not attempted |
| R133 | partial | Friction-event stream + findings dedupe (F15). | file in use: git status shows plugins/atlas/scripts/atlas_db.py modified (arm_precision, error_clusters) by another worker minutes earlier;  |
| R134 | skipped | Review fleet mode + session handoff registry + onboard-team mode (P5). | no spec or check: ROADMAP line 427 names three P5 features (review fleet mode, session handoff registry, onboard-team mode) with no definiti |
| R135 | done | Migrate vendor credentials out of `pluginConfigs` into `~/.config/atlas/atlas.en | loader fallback order already in plugins/armada/mcp/_env/load.py:158-166 and test_env_loaders.py:123 |
| R136 | done | `atlas_doctor.py` `apply_fixes` still copies into the Claude plugin cache on a v | cd plugins/atlas/scripts && python3.14 -m pytest test_atlas_doctor.py -q -p no:cacheprovider -> 230 passed, 14 |
| R137 | partial | Unaddressed P1s from the review: `atlas_mux` report truncation at 600 chars; tra | file in use: dispatch_tripwire_core.py shows uncommitted changes I did not make; report truncation clause already absent; transport re-decis |
| R138 | not attempted | fallow at 10.4.3: the real complexity findings and the introduced duplicate were | not attempted |
| R140 | done | Colony pid identity (10.4.2) compares `ps` `lstart` (1 s resolution): a pid reus | python3.14 -m pytest test_atlas_channels.py test_atlas_todo_fail_closed.py test_atlas_mux.py -q -> 286 passed |
| R141 | not attempted | Four duplicate reference-file pairs found during the skills best-practices | not attempted |
| R144 | not attempted | Write at least three realistic evaluation prompts per skill (per the same | not attempted |
| R145 | partial | Pay down the findings recorded in `fallow-baselines/` (added with 9.0.0 so the | dupes baseline re-saved 130 -> 121 groups and a ratchet test pins it; dead-code baseline already empty; health baseline not re-saved: fallow |
| R146 | not attempted | Bug: dashboard credential save never reaches the installed plugin for sensitive  | not attempted |
| R150 | done | Codex token fidelity: persist all token_count deltas, not just the one nearest | cd plugins/atlas/scripts && python3.14 -m pytest test_session_ingest.py -q -p no:cacheprovider -> 142 passed,  |
| R151 | not attempted | `context_tool_health()` agent filter: totals currently blend claude and codex | not attempted |
| R152 | done | Classifier arm-precision monitoring: use sextant (runs.orchestrating vs actual | python3.14 -m pytest test_atlas_db_wave_ledger.py test_atlas_db.py -q -p no:cacheprovider -> all passed (arm_p |
| R154 | partial | Atlas context/cost tuning recommendations (carried from Phase 3) | atlas_tuning.py documented in the tuning reference; atlas-doctor wiring skipped, file in use (atlas_doctor.py has another worker's change) |
| R156 | not attempted | Bug: vitest 4 globs into node_modules.nosync.noindex symlink target during npm t | not attempted |
| R157 | partial | Tech debt: tool-description polish pass on cipp / connectwise / ninjaone / paylo | 11 ninjaone descriptions given a Returns clause; ~18 more ninjaone descriptions lack Returns and cipp, connectwise, paylocity are untouched; |
| R158 | not attempted | Tech debt: repo-wide implicit-any in .map() callbacks (TS7006) | not attempted |
| R159 | not attempted | Verify: knowbe4-mcp inlined-client error shape vs classifier | not attempted |
| R162 | not attempted |  `testscope detect --root .` hides unittest suites when a pytest config is prese | not attempted |
| R163 | not attempted |  Raise the `testscope.py` mutation score above 31.0%; survivors concentrate in ` | not attempted |

## Items that are not code work

### Needs a live session

- R003 (in-progress):  Roster has no Stop, Kill, Pause, Resume or Cancel buttons (only "Open terminal" per row); the confirm dialog and runtime-not-running card paths are unexercised Needs: item: "Awaiting verification" (branch worker/w3-polish, needs a browser run)
- R004 (in-progress):  Agents header says "No agents running" while the roster lists working members (header counts the runtime fleet only). Awaiting verification. Needs: item: "Awaiting verification" (branch worker/w3-polish, needs a browser run)
- R005 (in-progress):  Settings status text stays on the old `not saved` error after the value is restored. Awaiting verification. Needs: item: "Awaiting verification" (branch worker/w3-polish, needs a browser run)
- R006 (planned):  W1 unverified: websocket `101` count on `term/ws`, scroll restoration after leaving an enlarged seat, and the 700 px mobile width (the resize did not apply in  Needs: needs browser
- R007 (planned):  W3 unverified: the "Enlarged seat" state after Open terminal, and the fleet drawer (needs the agent runtime running). Needs: needs agent runtime + browser
- R008 (in-progress):  Claude Code native parity research (2026-10-09): research-only Needs: item: R1 animated-band check "is user-run"; ATLAS_LEAD_AGENT population open
- R011 (in-progress):  Gate conditions (i) and (j) are verified against fixtures and Needs: item: "after reinstall, run one orchestration task"
- R019 (planned):  S3: whether the host skips atlas's `classic.Stop` handlers cannot be seen from repo code; only the session-start "not confirmed active" notice (H5) is possible Needs: item: "Needs a host-side signal"
- R020 (planned):  Live-host checks of the mod (need a live session): mod load, clicks, omp parity, `claude --bg` provider env, the render after `/clear`, the 256-colour mapping  Needs: item: "need a live session"
- R039 (planned):  Card collapse at 110 columns has not been tested with a real click: the capture's click landed on the `+N more -` chip and opened the panel instead. Needs: needs live capture
- R051 (planned):  Live terminal check after reinstall: the `dispatch_denied:team` deny on a 2nd in-process working dispatch, the arming nudge text, and the ROUTE pane (`route: c Needs: item: "Live terminal check after reinstall"
- R064 (planned):  Confirm the scorecard IRC loss probe on live tmux panes. Needs: needs live tmux panes
- R068 (planned):  Run a UI check of the 4.2 project selector against a dashboard served from this repo. The dashboard on 127.0.0.1:7421 serves the installed plugin cache copy, s Needs: needs browser
- R081 (in-progress):  omp Mission Control fixes (unreleased, test-verified, finding omp-widget-reap-verify): live check in an omp session after reinstall is open. Open follow-ups: o Needs: item: "live check in an omp session after reinstall is open"
- R087 (in-progress):  Live verification on merged main of band controls, the `o` toggle, mouse clicks in the default inline mode (verified only under tmux with CLAUDE_CODE_NO_FLICKE Needs: item: "Awaiting verification"
- R088 (planned):  Live team run measuring colony channel messages (20-23 projected, not measured).
- R099 (in-progress):  `atlas_doctor` orchestration-wiring false alarm: `check_orchestration_wiring` read only the 12.4.1 `dispatch_tripwire.py` shim, not `dispatch_tripwire_core.py` Needs: item: "live check pending"
- R100 (in-progress):  The 8 ghost workers in gwh-firstrespondersapp `channels.json` (lead-01a117, lead-01a136): reap_channels now treats a dead recorded pid as stale and applies a 2 Needs: item: "live check pending"
- R107 (planned):  Live TUI check under tmux if the verifier reports gaps. Needs: live TUI check
- R109 (in-progress):  Board and colony hygiene: carry-over expiry (24h or 2 carries), dead-pid and 2h idle TTL reap (`ATLAS_LEAD_IDLE_TTL`), reap at session boot and every 5 min fro Needs: item: "live check pending"
- R110 (in-progress):  tmux team hardening in `atlas_mux.py`: `remain-on-exit` set with `new-session`, dead-at-spawn errors, explicit brief arguments, dead-pane wait, `.atlas/.run/lo Needs: item: "live check pending"
- R111 (in-progress):  SubagentStop fallback member match by `<role>-` name. Needs: item: "live check pending"
- R112 (in-progress):  Self-fix: 5s live-launch confirmation, finished-worker detection, 24h aging skip for `recurring_friction`, transport-neutral Improve text. Needs: item: "live check pending"
- R113 (in-progress):  Dashboard noise: legacy formatter fault rows, regression dedupe, Stop-breaker warn, KPI window hints. Needs: item: "live check pending"
- R114 (in-progress):  `classify_error` environment and model_misuse mappings. Needs: item: "live check pending"
- R115 (in-progress):  Health and Overview actions: Dismiss and Restore, info tone, Open in Improve, Copy session id, stale omp install fix text. Needs: item: "live check pending"
- R116 (in-progress):  omp worker-report non-object `outputSchema` tolerance; Settings shows Firstmate as "not installed (optional)". Needs: item: "live check pending"
- R117 (planned):  Live spawn-team run with a failing worker.
- R128 (unmarked): - Worktree isolation: worktree live-dispatch gate exercise.
- R131 (unmarked): - Colony tmux transport live parity test.
- R142 (unmarked): - The 9.0.0 omp fixes (`atlas_mux.py` `FORWARDED_ENV` widening (tmux-era;
- R149 (unverified live): at the code/test level but [unverified live] until the reload. Needs: item: "[unverified live] until the reload"
- R165 (planned):  Run the full atlas-audit swarm once on a small repo to prove Phases 2-4 live; only Phase 1 fallbacks, `build_hub.py` and the act-mode listing were proven on 20 Needs: live run on a repo

### Needs outside access

- R010 (in-progress):  atlas 9.5.1 is verified in source, but source/installed parity is Needs: needs reinstall into owner install
- R024 (planned):  A real Ollama run: the decision protocol and the provider bench have only met a stub that follows the documented API; no model has answered. Needs: needs a real Ollama model
- R027 (planned):  A public benchmark (SWE-bench Verified subset or Terminal-Bench) when its hosts are reachable from the build environment. Needs: item: "when its hosts are reachable from the build environment"
- R028 (planned):  More real unsupported-claim rows for the done-claim corpus: only 3 exist, so real-world recall of the blocking path is measured on n=3 (real rows n=131 TP 1 FP Needs: needs more real sessions
- R031 (planned):  Run the isolation measurement through `spawn-team` with real workers; the current bench is a simulation (shared tree modeled with Edit semantics) and 6 same-li Needs: real workers = spend
- R032 (planned):  Run the verifier held-out tier on haiku and opus; only sonnet was run (30/30 false claims caught, 2/30 false refutes). Needs: model spend
- R033 (planned):  Show the doctor fix on a fresh install: the SessionStart "gates are INERT" warning still comes from the installed copy. Needs: needs fresh install
- R045 (planned):  Check the first runs of the `atlas-mod-gate` and `mod-gate` CI jobs and the `oven-sh/setup-bun` SHA mapping. Needs: needs GitHub CI run
- R061 (planned):  Run atlas hooks, skills and agents inside a live Codex model turn (needs a Codex login); until then Codex parity is verified at payload level only. Needs: item: "needs a Codex login"
- R062 (planned):  Add a model-based skill routing eval; the current numbers are a lexical proxy. Needs: needs model runs
- R065 (blocked):  1.1 per-seat env on OpenRig seats: OpenRig is an external runtime reached through `atlas_rig.py`, and `atlas_rig.py:369` documents that `env` and `focus` are i Needs: item: marked [blocked]; OpenRig external runtime ignores env/focus
- R085 (blocked):  Workers with extended thinking disabled: not possible on Sonnet 5.5 per Claude Code docs (costs, env-vars, sub-agents pages); low effort is the only lever. Pla Needs: item: marked [blocked] "Platform limit"
- R090 (blocked):  Per-turn real token count in the turn receipt: the engine exposes none. Needs: item: marked [blocked] "the engine exposes none"
- R101 (in-progress):  Reinstall after the 12.4.2 release so the running Claude Code and omp caches pick up the seat backend; until then live sessions run the older cache. Needs: needs reinstall into owner caches
- R104 (planned):  `claude-code` seats (OpenRig-managed Claude sessions with `permission_policy: builtin:yolo`, activity telemetry) once OpenRig supports per-seat env vars; today Needs: OpenRig support
- R106 (planned):  SonicWall connector follow-ups (shipped 12.7.0 without hardware): live validation against an appliance (`sonicwall_status` under real `SONICWALL_*` credentials Needs: needs an appliance
- R108 (planned):  Re-run one W1 explorer brief on haiku to validate the tier (an ASSUMED item in `docs/plans/2026-10-20_atlas-tiering-design.md`). Needs: model spend
- R143 (unmarked): - Evaluate the 47 rewritten SKILL.md descriptions for trigger accuracy against Needs: model runs
- R148 (unmarked): ### Extract MCP connector servers into standalone repos (approved 2026-07-31) Needs: npm publish + new repos

### Needs an owner decision

- R001 (deferred):  Dashboard redesign: withdrawn 2026-10-22; any new attempt starts from a user-approved mockup and a real-browser acceptance pass at 1024 and 1440 with the defau Owner decision, quoted: "item: "any new attempt starts from a user-approved mockup""
- R014 (in-progress):  Vendored upstream clones (aider/, claude-code/, cline/, codex/, cursor/, Owner decision, quoted: "item: "Decision needed: move to reference/ at repo root, or keep in docs/""
- R018 (planned):  The user's claude.ai connectors cannot be withheld from a plugin agent file (only whole server names can), about 33,000 tokens per turn on the audited machine; Owner decision, quoted: "item: "only the user can change this in their own settings""
- R023 (planned):  Run the history bench (`plugins/atlas/scripts/atlas_history_bench.py`, 8 validated tasks from this repo's history): 48 runs, Atlas against plain Claude Code, s Owner decision, quoted: "item: "Needs the owner's go-ahead because it spends up to USD 40""
- R040 (planned):  The `ATLAS` pill on the band is kept as it was; whether it should say more at idle is undecided. Owner decision, quoted: "item: "whether it should say more at idle is undecided""
- R072 (planned):  34 global memory entries stay in `~/.atlas/memory/MEMORY.md` because their tag names a non-project folder (hooks, frontend, local) or matches several old proje Owner decision, quoted: "item: "review by hand or drop""
- R075 (planned):  Config and data extensions exempt from the delegation mandate (m), so a single `package.json` edit needs no dispatch. The owner declined this for now. Owner decision, quoted: "item: "The owner declined this for now.""
- R076 (planned):  Retention for the `messages` table (scheduled purge with a row cap or TTL) and not storing thinking text. The owner declined both for now. Owner decision, quoted: "item: "The owner declined both for now.""
- R077 (planned):  Review the plugin names (from the first audit). Owner decision, quoted: "item: "Review the plugin names" (product decision)"
- R078 (planned):  Review the licensing of the book content that programmer ships. Owner decision, quoted: "licensing review of book content (legal)"
- R086 (planned):  Richer gamified characters and animations beyond the 3-cell faces (larger sprites, speech bubbles from mod/sprites). Owner decision, quoted: "product design (sprites)"
- R094 (planned):  Decide whether to restore original wording in historical docs records the skill-merge rename rewrote (`docs/audits`, `docs/superpowers`). Owner decision, quoted: "item: "Decide whether to restore original wording""
- R098 (in-progress):  Release 12.4.2: bump version, commit and push the omp Mission Control fixes, the OpenRig seat backend and the current working-tree changes (requested 2026-10-1 Owner decision, quoted: "release/commit/push needs owner approval (push rule)"
- R147 (unmarked): - Anonymized feedback exporter: `atlas_feedback.py` was built, then deleted at the user's Owner decision, quoted: "rebuild "later"; designed-in redaction decision doc"
- R153 (unmarked): - Improvement #28 (user-gated): one-line global CLAUDE.md rule that the Skill tool Owner decision, quoted: "item: "(user-gated)""
- R161 (planned):  Decide whether to vendor graphify into `plugins/atlas/skills` or keep it optional (today optional with a git-churn/fan-in fallback; the unregistered root `skil Owner decision, quoted: "item: "Decide whether to vendor graphify""
- R164 (planned):  Decide whether the 10 skills without the operating-contract fence should carry it: atlas-audit (now fenced), atlas-orchestrate, atlas-prompt, atlas-run-watch,  Owner decision, quoted: "item: "Decide whether the 10 skills ... should carry it""

### Unclear

- R013 (in-progress):  `atlas_doctor.py --fix` on a genuinely empty `~/.claude` Needs: item calls current behavior "arguably correct"; missing: owner decision whether to bootstrap from bare machine
- R034 (planned):  The critic scores did not reach the mean-8 target: Atlas 5.33 in a fresh session and 5.75 in a seeded one, against btop 7.75 and htop 6.53 (btop itself average Needs: critic-score target mean 8 is subjective; missing: acceptance method
- R041 (planned):  Host-drawn, not changeable from the plugin: tmux PgUp/PgDn scrolling and the weekly-limit line under the band. Needs: host-drawn: not changeable from plugin; propose drop
- R067 (planned):  4.1 optional fleet capture over SSE: only the fleet text view polls `herd/capture` (`scripts/dashboard_ui/js/fleet.js:16-21`). The terminal page already uses a Needs: item says "stays optional"; missing: go/no-go
- R079 (planned):  The mod pane's Tab key has no engine action, so Tab does not cycle tabs; only `r t c g` and the arrow-key focus ring switch views. Needs: "no engine action": missing engine capability
- R103 (planned):  OpenRig pin policy: `RIG_VERSION` in `atlas_rig.py` pins 0.6.10; bumps need the spike rerun (install, `--no-kernel` daemon, terminal seat, `rig send --raw`, `r Needs: policy note; missing: actionable work
- R129 (unmarked): - `hooks/todo_capture.py` dead-hook root cause (TodoWrite load failure). Needs: file exists; missing: whether TodoWrite load failure still reproduces
- R130 (unmarked): - Compound-packs follow-up audit. Needs: missing: what to audit
- R139 (unmarked): - Workers started outside `atlas_launch`, `atlas_mux spawn` or a dispatch are not registered (`_register_worker` self-registration was removed). Their notes lan Needs: missing: decision to register outside workers

### Stale

- R002 (in-progress):  `plugins/atlas/scripts/dashboard_ui/js/channel-sync.js:16` throws `Illegal invocation` when SSE is not live (`timers.set(tick, fallbackMs)` calls `setInterval` Needs: channel-sync.js:7 now defaults timers to arrow wrappers (comment at :8 names the Illegal invocation); verified by reading code
- R155 (unmarked): ### Tech debt: error-envelope DRY divergence (re-scoped again 2026-07-17, commit adace06) Needs: ROADMAP L598 resolution; _shared exists (ls); not re-verified for ninjaone tsconfig alias
- R160 (unmarked): ### Tech debt: root .gitignore fails its own zero-trust validator (found 2026-07-17) Needs: validator ran: "OK: zero-trust .gitignore structure and allowlist behavior are valid."; verified
