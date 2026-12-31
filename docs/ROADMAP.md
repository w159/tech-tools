# Roadmap

Newest activity on top. Items move from Backlog -> In Progress -> Done.

---

## Done

- [done 2026-12-31] atlas 19.10.0: `/atlas-settings` on Pi (statusline, themes, Bratty settings), costs only for billed usage, and clicked answers that count as approval. Evidence: `pi/settings.test.ts`, `pi/line.test.ts`, `pi/spend.test.ts`, `plugins/atlas/hooks/test_no_ask.py`.
- [done 2026-12-30] atlas 19.9.0: a badge for every phase, step, gate, check and reply on Pi, one line of each kind. Evidence: `pi/badge.test.ts`, `pi/steps.test.ts`.
- [done 2026-12-30] atlas 19.8.0: a finished request on Pi is one colored line above its answer, `Optimize` is always at hand with its own undo, and Home shows the version. Evidence: `docs/audits/2026-12-30_pi-clean-flow.md`.
- [done 2026-12-29] atlas 19.4.4: a new interface on Pi (one side panel and buttons that follow the work, in place of 19 widgets), and what Atlas learns changes what it does in each project (checks, files that go together, commands, quick buttons), and what is about the machine holds in all of them. Evidence: `docs/audits/2026-12-29_pi-tui-redesign.md`, `docs/audits/2026-12-29_pi-learning-per-project.md`.
- [done 2026-12-29] atlas 19.3.0: a learning loop that turns repeated failures into rules, tests each against sessions without it and keeps or drops it, with a screen on Pi. Evidence: `docs/audits/2026-12-29_pi-learning-loop.md`.
- [done 2026-12-25] atlas 19.0.0: one main agent loop by default; nine roles are methods the main agent loads, the verifier and the browser tester stay subagents, teams start for a stated reason, `ATLAS_MODE=team` keeps the 18.x rules. Evidence: `docs/audits/2026-12-25_atlas-19.0.0-single-loop/README.md`.
- [done 2026-12-23] Atlas phase gates (added 2026-12-21): phase ledger, capture, PreToolUse gate, Stop rule x, status surfaces, docs, integration and the full gate (`scripts/gate.sh full` exit 0), per `docs/plans/2026-12-21_phase-gates.md`. Evidence: `docs/CHANGELOG.md`, Unreleased 2026-12-23. Reference: `docs/architecture/phase-gates.md`. omp coverage done 2026-12-23 (released in 18.10.0; limits: `docs/architecture/phase-gates.md`, On omp).
- [done 2026-11-16] atlas 17.28.0: simple task inline with no denial (`ATLAS_INLINE_SIMPLE`), every in-process working dispatch routed to a tmux team, role colour on every worker row, completion lines pending until a refused Stop, run-scoped tripwire and routing rows, stale board rows archived, decision model and Ollama plugin settings (`atlas_settings.py`).

## In Progress

### Dashboard redesign (withdrawn 2026-10-22)

- [deferred] Dashboard redesign: withdrawn 2026-10-22; any new attempt starts from a user-approved mockup and a real-browser acceptance pass at 1024 and 1440 with the default landing state.

### Command Center next (added 2026-10-22, after 13.0.0)

Branch `worker/w3-polish` is in flight for the first four; none is verified yet. Source: `.atlas/.run/cc-w1-runtime.md`, `cc-w3-runtime.md`.

- [in-progress] `plugins/atlas/scripts/dashboard_ui/js/channel-sync.js:16` throws `Illegal invocation` when SSE is not live (`timers.set(tick, fallbackMs)` calls `setInterval` with `this = timers`), so the 30 s fallback poll never starts. Suggested fix in the report: default `timers = { set: (f,ms)=>setInterval(f,ms), clear: (i)=>clearInterval(i) }`. Awaiting verification.
- [in-progress] Roster has no Stop, Kill, Pause, Resume or Cancel buttons (only "Open terminal" per row); the confirm dialog and runtime-not-running card paths are unexercised. Awaiting verification.
- [in-progress] Agents header says "No agents running" while the roster lists working members (header counts the runtime fleet only). Awaiting verification.
- [in-progress] Settings status text stays on the old `not saved` error after the value is restored. Awaiting verification.
- [planned] W1 unverified: websocket `101` count on `term/ws`, scroll restoration after leaving an enlarged seat, and the 700 px mobile width (the resize did not apply in the run).
- [planned] W3 unverified: the "Enlarged seat" state after Open terminal, and the fleet drawer (needs the agent runtime running).

- [in-progress] Claude Code native parity research (2026-10-09): research-only
  sweep behind the mod build above, mapping what Claude Code natively provides
  (agent view, dynamic workflows, cloud Projects, routines, model/persona
  config, caching, skills, MCP) against the atlas mod, colony, mux, inbox and
  gate surfaces before any further source edit. Live surface pinned: Claude
  Code v2.1.296 (live `claude --version`), docs fetched at ~v2.1.29x. Done
  this run: agent://NativeSurfaces/report fetched the agent-view, workflows,
  claude-projects and routines docs in full: agent dispatch (`claude --bg`,
  `claude agents --json` state, supervisor daemon, `worktree.bgIsolation`),
  ultracode workflows agent()/pipeline()/parallel()/phase() with a default cap
  of 16 concurrent agents (`CLAUDE_CODE_WORKFLOW_MAX_CONCURRENT_AGENTS`),
  cloud Project threads, routines triggers and hourly caps;
  agent://NativeModelsPersonas/report fetched model-config, env-vars, costs,
  prompt-caching, output-styles, skills, memory, MCP, claude-directory and
  errors: model precedence (/model > --model > ANTHROPIC_MODEL > settings >
  ANTHROPIC_DEFAULT_MODEL), effort levels and resolution, alias version gates
  v2.1.284/280/293, `CLAUDE_CODE_SUBAGENT_MODEL(_FORCE)`,
  `subagentPromptCacheTtl` 5m|1h, output styles are the persona mechanism but
  not applied in subagents. Done additionally this run: the hooks/settings
  slice returned a documented negative result (`artifact://752:1204`): no
  `TeammateIdle`/`TaskCreated`/inbound-request hook events exist, the
  documented hook list ends at `SubagentStop`, all hook inputs are single
  objects, and the `teamInboundRequest*` settings keys do not exist; the mod
  core corpus is substantially fetched (`agent://NativeModCore/report`:
  register/on/matcher contract, reload semantics, ES-module/top-level-`$`
  scanner rules, `claude plugin validate` and `claude-code/testing` kit,
  events incl. `session.start`, `tool.call`, `command.run`, `ui.render`,
  `session.receive`, `model.complete`, `engine.create`, noun contracts; the
  30-minute subagent cap cut its tails). Lost to that cap with no output and
  still open (re-run scoped smaller): messaging discovery + idle
  notifications; the native inbox socket; channels/remote-control/cloud/
  self-hosted. Done further this run: worktrees/interactive-mode/
  terminal-config fetched in full (`agent://NativeWorktreeDisplay`:
  `--worktree`/EnterWorktree/ExitWorktree, the four isolation checks incl.
  git -C/GIT_DIR interdiction, `worktree.baseRef` fresh|head, sweep/locks;
  `batched-commands.md` is 404); the mods UI/testing corpus fetched and
  preserved at `.atlas/.run/mods-docs-corpus-2026-10-09.md`
  (`agent://NativeModSurfaces`: plugins/mods/{reference,interface,test,
  troubleshoot}.md); public Anthropic mod source recorded
  (`agent://NativeModSource`: built-in mods sec-default/diff/telemetry/
  agents-md, `mods/README.md` test protocol + testing API, `mods/types/
  claude-code.d.ts`, mod-tests CI workflow; no playground dir exists).
  Open: the hooks permissions/managed-settings remainder (beyond the
  documented negative); the plugins/mods admin/gallery pages (budget cut);
  seed-link crawl 2 levels + `llms.txt` (partially superseded by the
  corpora); atlas
  mapping with file:line (colony/mux/IRC/inbox/gates; mod/types/UI/
  models/personas/worktree/loop/remote equivalents); as-is baseline;
  independent coverage cross-check; docs/plans/2026-10-10_claude-code-native-parity.md
  (one row per capability) + composition decision tree and target routing;
  rank gaps impact/effort, then present them for confirmation (DONE this
  run: plan written, critic-checked, and the user confirmed; shipped 2026-10-10:
  S1 claude-bg default dispatch, S2 env-gated native wake
  (`ATLAS_LEAD_AGENT`), S3 `ATLAS_GATE_BLOCK_LOOP` knob (clamp 1-7), S4
  frontmatter persona pins (spawn rewrite removed), S6 agents-json fleet
  rows; R3/R4 live-confirmed, R2 records-resolved; S5 (teams task-list
  mirror) shipped 2026-10-10 as the opt-in `ATLAS_TASKS_MIRROR` brief
  paragraph, atlas ledger still the source of truth; S2's native wake is
  set only when `ATLAS_LEAD_AGENT` is populated lead-side (plumbing
  shipped; population/lead-side pinning is the open half;
  R3/R4/S1/S6 evidence:
  `.atlas/evidence/parity-r3r4-2026-10-10/probes.md`); R1 animated-band
  check is user-run and remains the
  11.0.0 gate). Mod state
  (verified live this run): all three tsc errors fixed (`routing.ts:87` hook
  now a turn.step generator; `collab.tsx:107` stray key prop dropped;
  `colony.tsx:922` Colony converted to the plain default-exported-function
  pattern); `claude plugin validate --json plugins/atlas` succeeds with 0
  errors and 0 warnings (after the dead `$.atlasMod` contract removal:
  `plugins/atlas/types/index.d.ts` deleted, the `types` key dropped from
  `plugin.json`; notify wired with a `reason: 'answer'` matcher beside routing's
  un-matchered drift counter; `hooks.json` module path corrected to
  `../mod/register.ts`; the entrypoint no longer binds the `$.fs` noun; all
  `Client` mounts are literal module paths); on the plugin test host
  (`claude plugin test plugins/atlas`) all 17 mod test files load and pass —
  215 pass / 0 fail (full plugin walk: 384 tests / 186 files, 215 pass /
  169 fail; every failure is a `plugins/atlas/colony/**` or
  `plugins/atlas/omp/**` file importing `bun:test`, which the host forbids —
  documented expected residual, those suites stay on `bun test`).
  Remaining before 11.0.0: only
  the live-session stage-0 observation (animated `Client` band in iTerm2,
  per-subagent `turn.step` effort); the entrypoint at
  `plugins/atlas/mod/register.ts` (~399 lines) is written, tested and
  validated. Gate:
  the implementation phase (implement/verify/record/confirm) starts only
  after ranked gaps are presented to and confirmed by the user via
  docs/plans/2026-10-10_claude-code-native-parity.md; the mod ships as atlas 11.0.0 only
  after its stage-0 live checks.
- [planned] Hook friction consolidation (added 2026-10-13, after atlas 12.0.0): the Partial 2026-12-16: plan doc exists; landed formatter crash/timeout friction row dedupe per (session, category, ext). Payload control-char tolerance already present (strict=False in all stdin loads). Remaining: gate_block_loop denial text (completion_gate_core.py) (test: cd plugins/atlas/hooks && python3.14 -m pytest test_format_after_edit.py -q -p no:cacheprovider -> 64 passed (new test f).
  dashboard-ensure non-blocking lock, the format_after_edit cwd guard and the
  hookstate 7-day sweep (all `plugins/atlas/CHANGELOG.md` 11.1.6/11.1.7) each
  silence one source of hook-fault/friction-row noise independently; no pass
  has looked at `friction_events` and hook-fault rows as one population to
  find the next-largest remaining source the way the 468-of-478
  "formatter skipped: missing" finding (11.1.7) did. The other half of todo
  teca63cae (control-character tolerance in hook payload parsing, beyond the
  dashboard-ensure timeout already shipped) is still open and belongs in the
  same pass. Needs a plan doc under `docs/plans/` before implementation: pull
  a fresh `friction_events`/hook-fault count from a live install, rank
  sources, and decide fix-at-source vs. suppress-the-row per source.
- [removed 2026-12-07] Colony rebuild on herdr (2026-10-07, atlas 10.1.2): the vendored herdr-web-ui, herdr transport, `atlas_remote.py` and `session_boot.ensure_colony` were deleted on 2026-12-07; see `docs/architecture/atlas-colony.md`. Teams run on tmux.
- [in-progress] atlas 9.5.1 is verified in source, but source/installed parity is
  only enforced opportunistically: `InstalledParityContract`
  (`hooks/test_atlas_contract.py:579`) skips while the installed plugin cache is not
  at the manifest version and re-arms after a reinstall.
- [in-progress] Gate conditions (i) and (j) are verified against fixtures and
  mutation-checked, but never against a live payload: this session's toolset has
  no `TodoWrite`, so no real TodoWrite tool_use has passed through `_open_todos`,
  and no real `isolation: "worktree"` dispatch has passed through the tripwire.
  To close: after reinstall, run one orchestration task that writes a todo list
  and dispatches an isolated writer, then `Stop`. Expected: the gate blocks with
  "(i) Todo list not drained" until the list is completed, and with "(j) N git
  worktree(s) from this run are still on disk" until the trees are merged and
  removed. The durable-board/LEDGER drain fallback is fixture-verified as of
  5.26.0 (`TodoBoardDrainTest`, 7 cases, `hooks/test_completion_gate.py:1999`); a live TodoWrite payload through
  `_open_todos` is still pending.
- [done 2026-12-16; plugins/atlas/scripts/doctor_plugin_checks.py:661 check_mcp_servers, test_atlas_doctor_mcp.py] `atlas_doctor` has no check that verifies claude-mem,
  context-mode, ponytail, or lean-ctx are actually *registered as MCP
  servers* -- `context-tooling` (added 2026-09-28) only checks that a
  project's `AGENTS.md` carries the routing block that tells agents to use
  them, not that the servers themselves are reachable. `session_boot.py`'s
  existing `has_cmd()`/`detect_dep()` proxy (checks `$PATH` and importable
  Python modules) was considered and rejected as the basis for a new check:
  live on this machine, `which claude-mem` and `which ponytail` both return
  nothing even though claude-mem shows 145 real `tool_calls` across 88
  sessions in `~/.atlas/atlas.db` over the last ~6 months -- it *is*
  registered and working as an MCP server, it just has no CLI binary on
  `$PATH` here. Extending that same proxy to lean-ctx would risk
  exactly the false-"ABSENT" noise it already produces for claude-mem. A
  real check needs to read whatever config surface Claude Code actually
  uses to register user-scope MCP servers (not `$PATH`); that surface was
  not identified in this pass. `--fix` still cannot remediate a missing
  registration for any of the five tools either way (`repair.md` documents
  this explicitly as of 2026-09-28) -- the repair today is the manual
  install command from `install.md` Stage 1.
- [in-progress] `atlas_doctor.py --fix` on a genuinely empty `~/.claude`
  (no `installed_plugins.json`, no `known_marketplaces.json`) reports
  "FIX: cannot fix: context incomplete" rather than bootstrapping a
  first-time install. Verified live (temp `HOME`, empty `.claude/`):
  `CHECK` fails `config-readable` before any other check can run, and
  `--fix` correctly declines rather than guessing at a marketplace
  registration it cannot construct from nothing. This is arguably correct
  behavior (there is no source of truth to fix *from* on a truly first-run
  machine -- the marketplace add + `/plugin install` step has to happen
  once, by a human, before `atlas_doctor` has anything to verify), but it
  means "reproduce the behavior in any and all new installs" still has a
  manual first step that `atlas-setup`'s `install.md` documents in prose
  but no script currently automates end-to-end from a bare machine.

- [in-progress] Vendored upstream clones (aider/, claude-code/, cline/, codex/, cursor/,
  gemini-cli/, github-copilot/, pi/, windsurf/, frameworks/, vendors/) still live in docs/.
  Decision needed: move to `reference/` at repo root, or keep in docs/ as reference material.
  These carry their own nested .git dirs and are not project documentation.

### Atlas 19.3.0 follow-ups (added 2026-12-29)

- [planned] After some weeks of real work, read `/atlas-learn` on Jerry's Mac: which rules were kept with a real model, and whether one way of writing them wins.
- [planned] Try Pi's virtual models with paid models: a cheap one for reading, a strong one for edits, compared on the same tasks.
- [planned] Try `cache_warming_decision` with real billing: cost of keeping the cache warm against cold starts after a pause.
- [planned] Check the learning loop in a real omp and a real Claude Code session.

### Atlas 18.13.0 follow-ups (added 2026-12-26)

Shipped in `plugins/atlas/CHANGELOG.md` (18.13.0); audit: `docs/audits/2026-12-26_atlas-mods-rewrite.md`. The rewrite deleted the band, HUD, lanes, side pane and omp widget, so open items about them in the 17.x and 18.x sections below no longer apply.

- [planned] Look at the card and the board on Jerry's Mac: Pi in full-screen mode with a real theme, and the Code tab of the desktop app. Verified so far in a Linux terminal with a scripted model.
- [planned] `python3 plugins/atlas/scripts/atlas_mod_gate.py --live --require-live` on a machine that allows mods in `claude plugin test`; it reads `NOT RUN` in a cloud session.
- [planned] Run `/atlas-loop` with a real model on real work and compare rounds, time and cost with the same task without a loop.

### Atlas 18.0.0 follow-ups (added 2026-12-15)

- [done 2026-12-16; python3.14 -m pytest test_atlas_trials.py test_lesson_trials_wiring.py -q -> passed] Per-lesson targeted outcomes: credit a lesson against the outcome it is about (for example a test-ratchet lesson against ratchet blocks) instead of the one clean flag for the whole session.
- [planned] Use the lesson trials engine for gate ablation: put each gate condition on the same randomized on and off trial and retire a condition that shows no effect. Today the engine trials lessons only and never touches a gate. Partial 2026-12-16: engine gate_on existed; wired only condition (e) via opt-in ATLAS_GATE_ABLATION=on (default off keeps test_completion_gate.py, owned by another worker, green); other letters and a CLI report remain (test: python3.14 -m pytest test_gate_ablation.py test_completion_gate.py test_atlas_contract.py -q -> pass (gate_on engine alr).
- [done 2026-12-16; cd plugins/atlas/scripts && python3.14 -m pytest test_atlas_trials.py -q -p no:cacheprovider -> 48 passed (3 new LiftReportTest tests red fi] A live lift report after 50 counted sessions: on and off clean rates per lesson and for the whole set, from `.atlas/memory/trials.json`.

### Atlas context-diet follow-ups (added 2026-11-21)

Shipped in `plugins/atlas/CHANGELOG.md` (Unreleased); measurements: `docs/audits/2026-11-21_atlas-context-footprint-audit.md`

- [planned] The user's claude.ai connectors cannot be withheld from a plugin agent file (only whole server names can), about 33,000 tokens per turn on the audited machine; only the user can change this in their own settings.

### Atlas 17.29.0 follow-ups (added 2026-11-18)

Shipped in `plugins/atlas/CHANGELOG.md` (17.29.0); audit and per-finding status: `docs/audits/2026-11-18_atlas-contract-header-mod-audit.md`, section 7.

- [planned] S3: whether the host skips atlas's `classic.Stop` handlers cannot be seen from repo code; only the session-start "not confirmed active" notice (H5) is possible. Needs a host-side signal.
- [removed 2026-12-07] Command Center iframe token prompt: the bare herdr URL frame no longer exists.
- [planned] Live-host checks of the mod (need a live session): mod load, clicks, omp parity, `claude --bg` provider env, the render after `/clear`, the 256-colour mapping in a real 256-colour terminal, and the phase emoji width at 80 columns.
- [planned] Pins for published benchmark numbers: crew benchmarks, hook latency and verifier catch rates have no pinning test (the router score is pinned in `hooks/test_prompt_optimizer.py`). Needs a decision on which published numbers are the pinned values. Partial 2026-12-16: design choice: pinned the verifier catch rates (count/15, percent and Wilson interval recomputed) in the seeded-eval audit; crew benchmarks and hook latency are model and machine dependent so left unpinned; the pin passed on the unmodified doc, so it guards future edits and has no pre-change (test: python3.14 -m pytest test_published_numbers.py -q -> 3 passed (first run failed on a wrong cell count, fixed)).
- [closed 2026-12-16] Full CI typecheck of the mod: `.github/workflows/tests.yml` gates only unresolved relative imports because the host types are not in a checkout (890 `error TS` lines locally, 369 from the missing host types). Needs a decision: `tests.yml` states only the attribution check runs on GitHub by design. Not done 2026-12-16 (skipped): owner decision the ROADMAP asks for: Needs a decision: tests.yml states only the attribution check runs on GitHub by design. Local error-count ceiling already landed by w7-tests (scripts/tsc_baseline.py). Decided 2026-12-16: leave as is; the local git hooks stay the test gate.

### Atlas 17.24.0 follow-ups (added 2026-11-15)

Shipped in `plugins/atlas/CHANGELOG.md` (17.24.0); audits: `docs/audits/2026-11-15_atlas-round4-expert-gaps.md`, `docs/audits/2026-11-15_atlas-round4-post-review.md`.

- [planned] First paid run of the history bench (`tools/atlas-lab/scripts/atlas_history_bench.py`): 17 tasks from this repo plus the owner's local tasks, `control` against `candidate` or `plain` against `atlas`. Needs the owner's go-ahead because it spends money; `run --dry-run` prints the worst case. Run `preflight` first: each arm uses a scratch CLAUDE_CONFIG_DIR, so sign-in must be proven on the target machine. Design: `docs/architecture/agent-evals.md`.
- [planned] Calibrate the run judge: 10 human labels per scorer (`atlas_run_eval.py label`), then `calibrate`. Until then every report says `uncalibrated`.
- [planned] A real Ollama run: the decision protocol and the provider bench have only met a stub that follows the documented API; no model has answered.
- [planned] Learned or outcome-fed model routing per seat: seats still use the fixed models in `contracts/scope-matrix.json`. Partial 2026-12-16: added `record <role> <model> ok|fail` and `learn` CLI (outcomes jsonl -> routing file); remaining: nothing calls `record` automatically after a seat verdict, and scope-matrix.json stays unchanged (test: python3.14 -m pytest test_atlas_resolve*.py -q -> 13 passed).
- [planned] Best-of-N attempts in worktrees, chosen by tests and the verifier (worktree isolation exists; N attempts do not). Partial 2026-12-16: first slice: spawn-team --attempts N (expand_attempts clones the one editor into N worktree attempts) and pick-attempt subcommand; remaining: automatic collection of tests_pass/verified/diff_lines per attempt and merging the winner (test: python3.14 -m pytest test_atlas_mux_attempts.py test_atlas_mux.py -q -> 235 passed).
- [planned] Gate ablation: run the same tasks with each group of gate conditions off and drop any condition that shows no effect.
- [planned] A public benchmark (SWE-bench Verified subset or Terminal-Bench) when its hosts are reachable from the build environment.
- [planned] More real unsupported-claim rows for the done-claim corpus: only 3 exist, so real-world recall of the blocking path is measured on n=3 (real rows n=131 TP 1 FP 0 FN 2) and most blocking true positives are seeded.
- [planned] Per-agent identity for in-process dispatches: an in-process verifier still stamps as `lead`, so gate (b) credit depends on the dispatch row and a lead can pair a real verifier dispatch with a self-stamped row. Partial 2026-12-16: Stamp identity is now enforced automatically once the host recorded any stamper identity in the session; with none recorded a verifier dispatch row alone still credits (ATLAS_STAMP_IDENTITY=strict stays opt-in). Default-strict for sessions without a recorded identity not done (test: cd plugins/atlas/hooks && python3.14 -m pytest test_completion_gate.py test_atlas_contract.py -q -p no:cacheprovider -> ).
- [done 2026-12-16; python3.14 -m pytest test_atlas_finding_worker_token.py + 4 finding test files -q -> 45 passed (2 failed before the change)] `ATLAS_WORKER_NAME` trust: the process environment can set it, so a worker name used as `stamped_by` is not proof of identity.
- [planned] Run the isolation measurement through `spawn-team` with real workers; the current bench is a simulation (shared tree modeled with Edit semantics) and 6 same-line conflicts stay on kept branches for the lead.
- [planned] Run the verifier held-out tier on haiku and opus; only sonnet was run (30/30 false claims caught, 2/30 false refutes).
- [planned] Show the doctor fix on a fresh install: the SessionStart "gates are INERT" warning still comes from the installed copy.

### Atlas 17.25.0 follow-ups (added 2026-11-15)

Shipped in `plugins/atlas/CHANGELOG.md` (17.25.0); audit: `docs/audits/2026-11-15_atlas-mods-expert-rounds.md`.

- [planned] The critic scores did not reach the mean-8 target: Atlas 5.33 in a fresh session and 5.75 in a seeded one, against btop 7.75 and htop 6.53 (btop itself averages about 7.8 on this panel). The audit has the per-round table.
- [planned] Control idioms: the critics still count more than one (chips, `▸` toggles, `›` suffixes, the `[-]` host mark beside the band). Partial 2026-12-16: first slice (one chip or suffix per row, idioms.test.ts) already landed; merging the toggle, [-] host mark and HUD title chip changes band_120_rich/150 goldens and hud.ts is edited by another worker (file in use), so not started (test: none run).
- [done 2026-12-16; cd plugins/atlas && bun test mod -> 4067 pass, 0 fail (new tab-reflow.test.ts 22 pass and chart-encoding.test.ts 4 pass, both failed first)] Sparse tabs in a fresh session: team, channel, core and board show a header, one line and the shared sections; with no history they read thin.
- [done 2026-12-16; cd plugins/atlas && bun test mod -> 4067 pass, 0 fail (new tab-reflow.test.ts 22 pass and chart-encoding.test.ts 4 pass, both failed first)] Section reflow between states: sections still change count and order between idle, working and done.
- [planned] Chart encoding: the ACTIVITY chart's bucket, axis and prev marker are still read as unclear by the critics, and the spark flattens after about 40 seconds. Partial 2026-12-16: budget: spark-flatten cause not reproduced; band spark (band-frame.ts:183-186) is 8 x 7.5s scaled with min m.scale from the ACTIVITY bucket, a mismatch candidate, but changing it shifts band goldens (band-frames.test.ts) and needs a failing test first (test: none run (prev marker already pinned by view/hud/chart-encoding.test.ts, status-frame.ts:193-195)).
- [planned] Card collapse at 110 columns has not been tested with a real click: the capture's click landed on the `+N more ›` chip and opened the panel instead.

### Atlas 17.23.0 follow-ups (added 2026-11-15)

Shipped in `plugins/atlas/CHANGELOG.md` (17.23.0); audit: `docs/audits/2026-11-14_idle-health.md`.

- [planned] The `ATLAS` pill on the band is kept as it was; whether it should say more at idle is undecided.
- [planned] Host-drawn, not changeable from the plugin: tmux PgUp/PgDn scrolling and the weekly-limit line under the band.

### Atlas 17.22.0 follow-ups (added 2026-11-14)

Shipped in `plugins/atlas/CHANGELOG.md` (17.22.0); evidence: `docs/audits/2026-11-14_atlas-round3-decision-models-ollama.md`.

- [done 2026-12-16; python3.14 -m pytest test_done_claim.py -q -> passed] Calibrate the done-claim check (completion gate letter `v`) from the `decision.verify.*` counters before `ATLAS_DECISION_VERIFY=block` becomes the default; today it only records.
- [planned] Run the real Ollama benchmark (`atlas_provider.py bench`, commands in the audit) on Jerry's machine; no real Ollama model ran in development.
- [done 2026-12-16; plugins/atlas/scripts/atlas_provider.py CLOUD_ENV_KEYS, test_atlas_provider.py] Add the Claude Platform on AWS and Bedrock Mantle env names to the Ollama worker strip list once the Claude Code docs name them.
- [done 2026-12-16; python3.14 -m pytest test_atlas_channels.py test_atlas_todo_fail_closed.py test_atlas_mux.py -q -> 286 passed] Mux failover for a worker that authenticates only through `ATLAS_WORKER_FORWARD_ENV`: the pane unsets the token, so the relaunch on Claude cannot authenticate. Needs a decision (credential forwarding to a Claude relaunch); it already fails visibly (`atlas_mux.py`).
- [planned] Check the first runs of the `atlas-mod-gate` and `mod-gate` CI jobs and the `oven-sh/setup-bun` SHA mapping.

### Atlas 17.15.0 follow-ups (added 2026-11-13)

The shipped change is in `plugins/atlas/CHANGELOG.md` (17.15.0).

- [done 2026-12-16; plugins/atlas/mod/view/band/mission-layout.ts:359 (reason kept at 110 and 100 cols, bar and slab forms); locked by hud-band-reason.test.ts] Band at 110 columns drops the blocked reason (`· stop refused`, `· 1 failed`), so a blocked band reads only `▲ blocked 0:48`.
- [planned] SUBAGENTS folds to its title at 110 columns while agents run; the rows should stay while a worker runs. Partial 2026-12-16: Pinned: merged and unmerged HUD at 110 cols keeps a row for every running worker from 8 rows up. Below 8 rows (HUD_MAX_ROWS=6 cannot hold plan box plus a SUBAGENTS row) fitRows still folds to the title; hud-overflow-row.test.ts:126 and band goldens assert that fold, so lifting it is a row-budget (test: bun test mod/view/hud/hud-agents-stay.test.ts -> 1 pass 0 fail).
- [done 2026-12-16; cd plugins/atlas && bun test mod/view/hud/hud-last-shell.test.ts mod/view/hud/hud.test.ts mod/view/hud/hud-agents-grid.test.ts -> 67 pass 0] SUBAGENTS `LAST` content quality: some rows still show a shell command stub (`run a`) instead of a useful verb and target.
- [planned] SUBAGENTS `FN` detection is text-based (it reads the worker's report); a worker that states no function count shows `-`. Partial 2026-12-16: file in use: plugins/atlas/mod/view/hud/hud.ts (functionsIn) carries another worker's uncommitted edit. A structured FN count also needs a new HudAgent field from the host's tool events, which the contract does not carry; text detection already covers echoes, counts, number words and named (test: none run).
- [planned] Host-drawn items the plugin cannot change: the `[-]` handle, the tip-row jump under the band, the side-panel reflow when the panel opens, and the 153-column divider.
- [done 2026-12-16; cd plugins/atlas && bun test mod/view/hud/hud-surface.test.ts -> 59 pass 0 fail] `contracts/hud-golden.ts` holds the older `agentRows` form (`AGENT STATE TASK LAST RESULT`); the table `hudLines` draws (`agentTable`: `AGENT STATE TIME CALLS FN LAST`) has no golden file. Add one generated from `mod/view/hud/hud-surface.ts`.

### Atlas 17.4.3 follow-ups (added 2026-11-10)

The shipped change is in `plugins/atlas/CHANGELOG.md` (17.4.3, unreleased); plan: `docs/plans/2026-11-10_colony-routing-enforcement.md`.

- [planned] Live terminal check after reinstall: the `dispatch_denied:team` deny on a 2nd in-process working dispatch, the arming nudge text, and the ROUTE pane (`route: class/effort -> seats -> model`, transport per row, `no team this session`). Covered so far only by hook and mod unit tests.
- [done 2026-11-14, atlas 17.22.0] Move `classify_scope` (`hooks/prompt_optimizer_core.py`) to the local decision model with the keyword heuristic as the fallback; "do not audit, just implement x" now classifies as implement (`docs/audits/2026-11-14_atlas-round3-decision-models-ollama.md`).
- [planned] Prune `.atlas/.run/atlas-scope/*.json`: one file is stored per session by the arming nudge and nothing removes old ones.
- [done 2026-12-16; plugins/atlas/scripts/atlas_irc.py:1709, plugins/atlas/scripts/atlas_statusline.py:931] `NO_COLOR` support is not built (see also the ANSI-without-TTY item below). Partly done 2026-12-16: `atlas_irc.py tail` prints color only on a TTY and honors NO_COLOR (`atlas_irc.py:1707` `_color_on`, `test_atlas_irc_core.py`); `atlas_statusline.py` still has no TTY or NO_COLOR check.

### Atlas 17.4.1 follow-ups (added 2026-11-10)

The shipped fixes are in `plugins/atlas/CHANGELOG.md` (17.4.1 and 17.4.2).

- [planned] Observe the `/clear` fix on an installed build: band, todo board and `/atlas-cc` pane after `/clear`. Verified so far only with the mod test kit. The same live check covers the 17.4.2 surfaces: `finished` cards, the every-reply header gate and the session-start doctor line.
- [planned] `scripts/atlas_irc.py` and `scripts/atlas_statusline.py` print ANSI color without a TTY check. Partly done 2026-12-16: `atlas_irc.py tail` prints color only on a TTY and honors NO_COLOR (`atlas_irc.py:1707` `_color_on`, `test_atlas_irc_core.py`); `atlas_statusline.py` still has no TTY or NO_COLOR check.
- [planned] `bench_hooks.py --bytes` does not measure the worker inbox wrapper, `docs_drift_watch`, `nudge` or `connector_credential_watch`; they need live board, drift or connector state the bench does not build. Partly done 2026-12-16: `connector_credential_watch` is measured (`bench_hooks.py:154` "connector auth failure", `test_bench_hooks.py`); the worker inbox wrapper, `docs_drift_watch` and `nudge` still need live state. Partial 2026-12-16: docs_drift_watch now measured (docs drift edit, 178 bytes, scratch <cwd>-drift repo with docs/ and a staged file); worker inbox wrapper and nudge still need live board and orchestrating-session state (test: python3.14 -m pytest test_bench_hooks.py -q -> 21 passed (new docs-drift row test failed first)).
- [planned] Completion gate (r) returns before the other conditions are evaluated, so a blocked `done` reply hides other failing letters. An (r) block also restarts the (n) loop count. Partial 2026-12-16: Fixed the (r) block restarting the (n) loop count (own marker gate-loop-<session>.r). Not done: (r) still returns before the other letters are evaluated, so a blocked done reply hides other failing letters; needs restructuring _main (test: cd plugins/atlas/hooks && python3.14 -m pytest test_gate_r_loop_count.py test_completion_gate.py -q -p no:cacheprovider ).
- [planned] Dashboard page helpers that `fallow dupes` reports as duplicated (802 lines) were left in place by the 17.4.2 dead-code pass.
- [done 2026-12-16; plugins/atlas/scripts/doctor_layout.py `_canonical_archive_base`, test_atlas_doctor_layout.py] Doctor layout: a stray whose archive destination would sit inside the stray itself is reported but never archived by `--fix`. Decide its archive base.
- [planned] Worker card head row overflows: `plugins/atlas/mod/view/transcript/cards.tsx` `headRow` (about lines 125-127) fits the meta text against a fixed pad of 24 and does not fit the name chip. Proof: name `implementer-root-cause-2` in a 40-column card gives row widths 45/40/40. Below about 15 columns the label rows are left unfitted as well.
- [planned] Wide-character table: `plugins/atlas/mod/design/theme.ts` (about line 172) counts U+2705 and U+26A0 U+FE0F as one cell each, so a row that contains either is one cell too wide.
- [planned] A running worker can read as ended: `plugins/atlas/mod/view/transcript/outcome.ts` (about lines 22 and 78) shows `finished` when `agent.list()` throws, when the worker's row is absent, or when its status is `idle`.

### Atlas 17.0.0 follow-ups (added 2026-11-05)

Source: `docs/audits/2026-11-05_atlas-17.0.0-feature-review.md`. The release itself is in `plugins/atlas/CHANGELOG.md`.

- [planned] Run atlas hooks, skills and agents inside a live Codex model turn (needs a Codex login); until then Codex parity is verified at payload level only.
- [done 2026-11-05] Telemetry receiver is deployed on Vercel with a private Blob store (`https://atlas-telemetry.vercel.app`); the report workflow reads the schema endpoint, so `ATLAS_TELEMETRY_URL` is optional.
- [planned] Add a model-based skill routing eval; the current numbers are a lexical proxy.
- [closed 2026-12-16] Add a `tsc --noEmit` step for the omp sources (no type check runs in CI). Needs a decision: `tests.yml` states only the attribution check runs on GitHub by design. Not done 2026-12-16 (skipped): owner decision the ROADMAP asks for: Needs a decision: tests.yml states only the attribution check runs on GitHub by design. A tsc step reverses that CI policy; host types are absent in a checkout. Decided 2026-12-16: leave as is; the local git hooks stay the test gate.
- [planned] Confirm the scorecard IRC loss probe on live tmux panes.

### Proposal follow-ups (2026-10-23)

Twelve shipped changes are in `docs/CHANGELOG.md` (2026-10-23) with evidence in `docs/audits/2026-10-23_atlas-proposal-evidence.md`.

- [blocked] 1.1 per-seat env on OpenRig seats: OpenRig is an external runtime reached through `atlas_rig.py`, and `atlas_rig.py:369` documents that `env` and `focus` are ignored, so it cannot be done in this repo. herdr was removed on 2026-12-07.
- [done 2026-12-16; plugins/atlas/hooks/worker_inbox.py:1-12 (PostToolUse drain pushes board notes into the worker); atlas_dashboard.py:2367 SSE_TOPICS has todo] 3.1 worker-side push of board notes: the dashboard side already streams `irc`, `herd` and `todos` topics over SSE (`/api/v2/stream`, `scripts/atlas_dashboard.py:2249`). Worker-side push is a hook design change and was not done.
- [planned] 4.1 optional fleet capture over SSE: only the fleet text view polls `herd/capture` (`scripts/dashboard_ui/js/fleet.js:16-21`). The terminal page already uses a WebSocket. Adding another hand-rolled WebSocket is ruled out by the project rules, so this stays optional.
- [planned] Run a UI check of the 4.2 project selector against a dashboard served from this repo. The dashboard on 127.0.0.1:7421 serves the installed plugin cache copy, so it did not reflect these commits.

### State examination follow-ups (2026-10-26)

Source: `docs/audits/2026-10-26_atlas-state-examination.md`.

- [done 2026-12-16; cd plugins/atlas && bun test mod/view/band/band-design.test.ts -> 24 pass 0 fail] Band parity below 120 columns and the START lane text ("working" vs "starting") are not covered by the golden rows.
- [planned] `format_after_edit` reformatted whole files on a one-line Edit (the P4 worker saw a 1500-line diff and had to re-apply its edits by script): format only the edited range, or skip files whose formatting differs from the repo's.
- [dropped 2026-12-14] Local scoring hits a 2048-token context limit: trim the input. Obsolete: the turn scorer was removed in 17.50.0.
- [closed 2026-12-16] Global projects table cleanup: 346 non-canonical rows. Needs a decision and a copy-first run: it modifies the global `~/.atlas/atlas.db`. Not done 2026-12-16 (skipped): ROADMAP.md:309 says 'Needs a decision and a copy-first run: it modifies the global ~/.atlas/atlas.db' (owner decision, and the target is outside this tree). Decided 2026-12-16: not run.
- [planned] 34 global memory entries stay in `~/.atlas/memory/MEMORY.md` because their tag names a non-project folder (hooks, frontend, local) or matches several old project copies; review by hand or drop.
- [done 2026-12-16; (2) tripwire_dispatch_spec.py:126,236 HOLD_SECS=300 keeps an open slot past the burst window; (5) test_tripwire_worker_env.py; (6) atlas_mux] Parity-round verifier holes deferred: (2) long workers fall out of the 10 s burst window, (5) tripwire tests inherit `ATLAS_*` in worker panes, (6) a member without a section gets only the shared text.
- [planned] `recall_gate` costs 159 ms per tool call: move the marker check ahead of the plugin-dir walk.

## Backlog

### Follow-ups: one main loop (added 2026-12-25)

- [planned] Repeat the fold cases on long, hard tasks and in a signed-in Claude Code with the Atlas hooks loaded; the 19.0.0 numbers come from small tasks without them.
- [planned] Measure `atlas:ui-runtime-tester` folded and separate where a browser is available; it was kept unmeasured.
- [planned] Run the `main-loop` scenario of `atlas_pi_rig.py` in a real Pi and the omp side of `atlas_phase_rig.py` in a real omp.
- [planned] Check with real sessions whether 120,000 tokens is the right size for the context note (`ATLAS_LOOP_CONTEXT_AT`).

### Follow-ups: audit fixes (added 2026-10-23)

Source: `docs/audits/2026-10-23_atlas-deep-dive.md`, section "Status after implementation". Shipped items moved to `plugins/atlas/CHANGELOG.md`, `plugins/armada/CHANGELOG.md` and `docs/CHANGELOG.md` (Unreleased). What remains:

- [planned] Config and data extensions exempt from the delegation mandate (m), so a single `package.json` edit needs no dispatch. The owner declined this for now.
- [planned] Retention for the `messages` table (scheduled purge with a row cap or TTL) and not storing thinking text. The owner declined both for now.
- [planned] Review the plugin names (from the first audit).
- [planned] Review the licensing of the book content that programmer ships.

### Follow-ups: atlas 12.1.0 and 12.2.0 (added 2026-10-13)

Shipped in 12.1.0 and no longer open: channel reaper and `SubagentStop` finish (the old "nothing prunes the registry" limit), scope resolver, branded band, omp widget header. Shipped in 12.2.0: SCOPE deny on `atlas:*` dispatches, real gate status in the omp widget (replaces the todo-based proxy). See `docs/CHANGELOG.md`.

- [planned] The mod pane's Tab key has no engine action, so Tab does not cycle tabs; only `r t c g` and the arrow-key focus ring switch views.
- [planned] A foreground Claude `Agent` call may not carry an `agentId`, so `SubagentStop` cannot map it to a member; the age-based reaper (trigger A at channel open, trigger B at omp lead shutdown) covers those members. Confirm with a live foreground dispatch.

### Follow-ups: atlas 12.3.0 (added 2026-10-13)

- [planned] The engine folds 2+ background dispatches into one "N background agents launched" row that plugins cannot restyle; batch results show on the notification rows instead.

### Follow-ups: atlas 12.3.1 (added 2026-10-13)


### Follow-ups: atlas 12.4.6 (added 2026-10-14)

Closed in 12.4.6 in source (see `docs/CHANGELOG.md`): `atlas-testing` skill (taxonomy of 44 testing types, per-language and per-area references, gap selection with regulated-data floors, `testscope.py` detect/gaps/commands with 17 tests), `atlas:test-engineer` agent, and the scope-matrix `test` class. Unreleased: commit, push and plugin reinstall pending.


### Follow-ups: atlas 12.4.0 (added 2026-10-14)

Closed in 12.4.0 (see `docs/CHANGELOG.md`): omp lane role and tool, omp worker pane feed, claude team worker timestamps and sparklines, `atlas_mux.py status` per-pane listing, lean-ctx read-only classification, inline-op counter reset, Stop hook merge (5 -> 2 processes).

- [done 2026-12-16; 311 passed, 3 skipped on test_no_tmp_marker, test_atlas_finding, test_atlas_db, test_atlas_contract] Pre-existing environment-dependent test failures, re-measured 2026-10-14 on the unreleased tree (`pytest plugins/atlas/scripts plugins/atlas/hooks`): exactly four remain: `test_atlas_contract InstalledParityContract::test_installed_hook_files_match_repo` (clears on reinstall), `test_atlas_db UncoveredPathsTest::test_sentinel_stays_at_cwd_without_any_marker`, `test_atlas_finding AtlasFindingCli::test_no_project_root_fails_loudly`, `test_no_tmp_marker TmpRootMarkerTest::test_no_marker_in_temp_roots`. The earlier list is stale: the two `test_dispatch_tripwire` absolute-path failures were test pollution from `test_atlas_doctor` (fixed), `test_sweep_state` and `test_completion_gate condition_g` no longer fail, and the brief-bytes and hook-parity notes from the 12.4.1 colony repair are closed.
- [in-progress] omp Mission Control fixes (unreleased, test-verified, finding omp-widget-reap-verify): live check in an omp session after reinstall is open. Open follow-ups: omp payload shapes for a sub's final text (yield result, agent_end messages) are assumed, not seen live; board items cannot store phase `done`, so "Deliver" items stay phase-less on the board; atlas_mux team reap was not changed; 8 stale members in gwh-firstrespondersapp channels.json (lead-01a117, lead-01a136) predate reap-on-report and stay until cleared; board mirror lag (widget 1/7 vs omp 2/7) not root-caused.
- [planned] completion_gate fixes: (a) `_check_evidence` only counts top-level files in `.atlas/evidence/` (completion_gate_core.py:189), not subfolders; (i) `_ledger_open_todos` counts the example `LEDGER | 3/5` line from the injected output style as open todos.
- [planned] dispatch_tripwire 30% speedup not met (sqlite is about 1.5 ms; per-call recompile at about 8 ms is the lever). PostToolUse Edit latency is unchanged (real ruff run plus DB). Partial 2026-12-16: recompile lever already gone: thin entry, no re.compile in the core (warm run 20-30 ms, interpreter+json+re imports dominate); 30% target not reachable beyond the earlier tempfile slice; pin test added, passed on first run (test: python3.14 -m pytest test_tripwire_window.py test_payload_guards.py -q -> 10 passed, 36 subtests passed in 1.85s).
- [done 2026-12-16; plugins/atlas/hooks/crew_worker.py:374 strict=False; plugins/atlas/omp/mandates.ts:267-273 gitSubcommands handles sh -c/eval; mandates.test.] Hooks tolerate raw control characters in every payload (todo t417c7495); port the `sh -c` git parse fix to the omp/mandates.ts twin.
- [blocked] Workers with extended thinking disabled: not possible on Sonnet 5.5 per Claude Code docs (costs, env-vars, sub-agents pages); low effort is the only lever. Platform limit.
- [planned] Richer gamified characters and animations beyond the 3-cell faces (larger sprites, speech bubbles from mod/sprites).
- [in-progress] Live verification on merged main of band controls, the `o` toggle, mouse clicks in the default inline mode (verified only under tmux with CLAUDE_CODE_NO_FLICKER=1), the board panel and characters in a real session. Awaiting verification.
- [planned] Live team run measuring colony channel messages (20-23 projected, not measured).
- [done 2026-12-16; python3.14 -m pytest test_atlas_mux_attempts.py test_atlas_mux.py -q -> 235 passed] Lead step loop is a contract line only; no automation ends a worker and spawns the next.
- [blocked] Per-turn real token count in the turn receipt: the engine exposes none.
- [planned] SessionStart context target <= 2000 bytes (about 3400 now; a test pins the full-path team commands). Output style <= 7000 bytes and agent definitions -25% were missed. Partial 2026-12-16: file in use: hooks/session_boot_core.py and an untracked test_session_boot_budget.py already carry another worker's uncommitted R091 slice (test: none run).
- [dropped 2026-12-16] Full scorecard diff vs the 12.3.1 baseline, and an independent verifier review of the W15 probe expectation changes (recall_gate counts any claude-mem call; inline Bash redirect writes are allowed by design: confirm policy). Not done 2026-12-16 (skipped): needs a 12.3.1 baseline scorecard run and an independent verifier review of W15 policy (owner policy confirmation requested by ROADMAP: confirm policy); not a code change. Dropped 2026-12-16 by owner decision: obsolete.
- [planned] Before/after report HTML with live captures and metrics. Needs live captures and a running session.
- [planned] Decide whether to restore original wording in historical docs records the skill-merge rename rewrote (`docs/audits`, `docs/superpowers`).
- [planned] Carry forward unchanged: the engine folds 2+ background dispatches into one row; the mod pane Tab key has no engine action; foreground Agent agentId mapping for SubagentStop.

### Missed requests (added 2026-10-14 from the 48h transcript audit)

- [planned] Show full role names ("Lead Agent"), not two-letter initials ("LE"), wherever subagents are labelled (requested 2026-10-12). Role characters (a8b8f393) shipped, but the label still truncates.
- [planned] Message any colony member directly (DM or `/msg`) from the mod or omp surface (requested 2026-10-12). Partial 2026-12-16: mod surface done: /atlas-msg <member> <text> posts through the sidebar note intent (fail-first: msg.test.ts failed on missing ./msg). Sidebar DM already existed. omp surface has no /msg command; remaining. The command.run handler itself is only covered by the parser test, not a host-engine run (test: cd plugins/atlas && bun test mod/input mod/host/usage.test.ts mod/host/register-agents.test.ts ->  166 pass  0 fail ).
- [planned] Merge and deduplicate skills, agents, scripts and hooks to remove repeated text and wasted context (requested 2026-10-14). The Matt Pocock loop changes shipped; the deduplication pass did not. Overlaps the SessionStart <= 2000 bytes item above. Partial 2026-12-16: first slice: one canonical contract-fallback sentence across all skills, pinned by a contract test; remaining: dedupe of agents, scripts, hooks, other repeated skill text, SessionStart byte budget (test: python3.14 -m pytest test_atlas_contract.py -q -p no:cacheprovider -> 147 passed, 3 skipped (new test failed first)).
- [in-progress] Release 12.4.2: bump version, commit and push the omp Mission Control fixes, the OpenRig seat backend and the current working-tree changes (requested 2026-10-14). Changelogs are titled 12.4.2; the version bump, commit and push follow.
- [in-progress] `atlas_doctor` orchestration-wiring false alarm: `check_orchestration_wiring` read only the 12.4.1 `dispatch_tripwire.py` shim, not `dispatch_tripwire_core.py`, so every SessionStart flagged a healthy install. Addressed in source (check now reads `dispatch_tripwire_core.py`); unreleased; live check pending.
- [in-progress] The 8 ghost workers in gwh-firstrespondersapp `channels.json` (lead-01a117, lead-01a136): reap_channels now treats a dead recorded pid as stale and applies a 2h lead idle TTL, so reap covers them once the fix is reinstalled. Unreleased; live check pending.

### OpenRig seat backend (2026-10-14)

Ships as atlas 12.4.2 (2026-10-14), verified live (finding `openrig-backend-2026-10-14`; evidence `.atlas/evidence/openrig-spike.md`, `.atlas/evidence/openrig-adapter-live.md`; suite at the four documented failures, 3380 passed, omp 443, dashboard 47). Design: `docs/architecture/atlas-colony.md`, "Seat backend".

- [in-progress] Reinstall after the 12.4.2 release so the running Claude Code and omp caches pick up the seat backend; until then live sessions run the older cache.
- [removed 2026-12-07] Remove the herdr backend, `colony/herdr-web-ui`, `atlas_herdr.py` and the herdr-specific `atlas_integrations.py` surfaces: done 2026-12-07; teams run on tmux (fallback claude-bg).
- [removed 2026-12-07] Rename the internal transport label `herdr`: the herdr transport was deleted with herdr.
- [done 2026-12-16; plugins/atlas/scripts/atlas_paths.py:20-47 (_marketplace_root via sanitize); atlas_todo.py:132-143 (_resolve_base); atlas_mux.py:2928-2931 (] Find and fix the writer that created `plugins/atlas/skills/.atlas/.run/channels.json` on 2026-10-14 15:03 (a channel registry written relative to cwd, not the repo marker). The stray was removed; the three `DocsMatchCodeContract` count tests fail whenever it reappears.
- [planned] OpenRig pin policy: `RIG_VERSION` in `atlas_rig.py` pins 0.6.10; bumps need the spike rerun (install, `--no-kernel` daemon, terminal seat, `rig send --raw`, `rig add`) because the project is pre-1.0 with weekly releases and its docs lag the release.
- [planned] `claude-code` seats (OpenRig-managed Claude sessions with `permission_policy: builtin:yolo`, activity telemetry) once OpenRig supports per-seat env vars; today `ATLAS_*` pins require terminal seats.
- [done 2026-12-16; python3.14 -m pytest test_atlas_rig_more.py test_atlas_rig.py -q -p no:cacheprovider -> 83 passed (new test failed before the change)] `rig capture` of a seat whose process has exited returns only the shell; `agents()` reports terminal seats as `unknown` activity. Map exit status from the board notes instead.

### Command Center and colony repair (2026-10-14)

- [planned] SonicWall connector follow-ups (shipped 12.7.0 without hardware): live validation against an appliance (`sonicwall_status` under real `SONICWALL_*` credentials, expect `session.loggedIn: true`), TFA/CHAP login, VPN writes.
- [planned] Live TUI check under tmux if the verifier reports gaps.
- [removed 2026-12-07] herdr transport attach from the TUI.
- [planned] Re-run one W1 explorer brief on haiku to validate the tier (an ASSUMED item in `docs/plans/2026-10-20_atlas-tiering-design.md`).

Unreleased, test-verified in source (see `docs/CHANGELOG.md` Unreleased). The reap and tmux items below were verified live during the OpenRig work; the rest keep their live check pending.

- [removed 2026-12-07] herdr auto-start at session boot and the dashboard "Start herdr" button; the autostart, `ATLAS_HERDR_AUTOSTART` and the button were deleted with herdr.
- [in-progress] Board and colony hygiene: carry-over expiry (24h or 2 carries), dead-pid and 2h idle TTL reap (`ATLAS_LEAD_IDLE_TTL`), reap at session boot and every 5 min from the dashboard.
- [in-progress] tmux team hardening in `atlas_mux.py`: `remain-on-exit` set with `new-session`, dead-at-spawn errors, explicit brief arguments, dead-pane wait, `.atlas/.run/logs/atlas_mux.log`.
- [in-progress] SubagentStop fallback member match by `<role>-` name.
- [in-progress] Self-fix: 5s live-launch confirmation, finished-worker detection, 24h aging skip for `recurring_friction`, transport-neutral Improve text.
- [in-progress] Dashboard noise: legacy formatter fault rows, regression dedupe, Stop-breaker warn, KPI window hints.
- [in-progress] `classify_error` environment and model_misuse mappings.
- [in-progress] Health and Overview actions: Dismiss and Restore, info tone, Open in Improve, Copy session id, stale omp install fix text.
- [in-progress] omp worker-report non-object `outputSchema` tolerance; Settings shows Firstmate as "not installed (optional)".
- [planned] Live spawn-team run with a failing worker.
- [planned] `route_projects` `failures_7d` still counts dismissed items.
- [done 2026-12-16; plugins/atlas/scripts/dashboard_ui/js/pages/health.test.js:263-280, overview.test.js:228-234] The Dismissed/Restore list and the Overview dismiss refresh have no automated test.
- [done 2026-12-16; python3.14 -m pytest test_atlas_selffix*.py -q -> 239 passed] Self-fix DONE detection is a heuristic (no explicit DONE signal). Needs a design decision: an explicit DONE signal protocol across the worker report format.
- [done 2026-12-16; plugins/atlas/scripts/atlas_dashboard.py:3222-3225; test_atlas_dashboard.py:1965 test_reap_tick_keeps_the_named_lead_channel] `reap_tick` runs without `keep=`; it relies on live-pid and the 2h TTL. Needs a decision: the dashboard has no lead identity to pass as `keep=`.
- [removed 2026-12-07] 3 pre-existing failures in the vendored herdr-web-ui tests (the vendored tree was deleted).
- [in-progress] Ships in 12.4.2 (see the Missed requests item above).

### Deferred backlog: atlas 10.5.0 wave (added 2026-10-10)

- Hook payload parsing tolerates raw control characters in all remaining hooks (split from todo teca63cae; the dashboard ensure half, the non-blocking singleton lock and the recorded boot timeout, shipped in atlas 11.1.7).
- [done 2026-12-16; python3.14 -m pytest test_atlas_db_wave_ledger.py test_atlas_db.py -q -p no:cacheprovider -> 146 passed] Per-wave cost/token ledger + rollup (persona P2).
- `atlas-release` changelog assembly from merged PRs (P6).
- [done 2026-12-16; python3.14 -m pytest test_sweep_duplicates.py test_sweep_state.py -q -> passed (202 across 4 files)] Sweep historical-duplicate detection + contributor reply kit (P6).
- Signed audit-pack export + read-only connector profile across 11 connectors (P4). Not done 2026-12-16 (skipped): spans 11 servers plus a signing design; no server has node_modules (npm install not authorized) and rebuild_armada_bundles.mjs needs Node 22 (host has 24), so no TS test or bundle can run.
- Telemetry gaps 1-7 of findings.json mapping (friction_events, verifications, error_clusters, skill_usage, insights report, pattern_miner) (obs #26593). Partial 2026-12-16: file in use: atlas_db.py has uncommitted edits from another worker; gaps 1-4 already landed earlier (friction_rank, error_clusters, verifier_coverage), insights report and pattern_miner remain (test: none run).
- Headless per-stage orchestration loop for `context_limit_exceeded`. Partial 2026-12-16: loop (atlas_stage_loop.py) now documented in the orchestrate tuning reference with a pointer test (failed first); remaining: live claude -p run untested, no auto-invoke from the orchestrate loop (test: python3.14 -m pytest test_atlas_tuning.py test_atlas_stage_loop.py -q -p no:cacheprovider -> 8 passed).
- Worktree isolation: worktree live-dispatch gate exercise.
- `hooks/todo_capture.py` dead-hook root cause (TodoWrite load failure).
- Compound-packs follow-up audit.
- Colony tmux transport live parity test.
- `atlas_dashboard.py` monolith extraction.
- Friction-event stream + findings dedupe (F15). Partial 2026-12-16: file in use: git status shows plugins/atlas/scripts/atlas_db.py modified (arm_precision, error_clusters) by another worker minutes earlier; stream + findings dedupe not started (test: none run).
- Review fleet mode + session handoff registry + onboard-team mode (P5). Not done 2026-12-16 (skipped): no spec or check: ROADMAP line 427 names three P5 features (review fleet mode, session handoff registry, onboard-team mode) with no definition and no existing code in plugins/atlas or docs; too large and undefined to land a tested slice in budget.

### Follow-ups: atlas 10.4.3 harness parity and channel view (added 2026-10-09)

Done 2026-10-09 (source tree, see `plugins/atlas/CHANGELOG.md`): omp Command Center settings (`applyAtlasStoreEnv`), live omp channel widget (`omp/channel-view.ts`), doctor `install-content`/`omp-content` drift (`check_content_drift`), omp model-role fallbacks (`ATLAS_TIER_DEFAULTS`), `${user_config.*}` on omp (`mcp/_env/load.*`). Not live until committed, pushed and updated in both harnesses.

- [done 2026-12-16; loader fallback order already in plugins/armada/mcp/_env/load.py:158-166 and test_env_loaders.py:123] Migrate vendor credentials out of `pluginConfigs` into `~/.config/atlas/atlas.env` (chmod 600); regulated credentials under GLBA / FTC Safeguards. The loaders' `pluginConfigs` read is a fallback only.
- [done 2026-12-16; cd plugins/atlas/scripts && python3.14 -m pytest test_atlas_doctor.py -q -p no:cacheprovider -> 230 passed, 14 subtests passed (new test red] `atlas_doctor.py` `apply_fixes` still copies into the Claude plugin cache on a version mismatch. Needs a product decision: the cache copy and `installed_plugins.json` write are the repair feature itself.
- Claude Code has no equivalent of the omp terminal channel view. The atlas Claude Code mod is implemented in the source tree: `plugins/atlas/mod/`, wired by the `modules` entry in `hooks/hooks.json`, documented in `docs/architecture/atlas-mod.md` (Command Center redesign shipped as atlas 12.0.0, see `plugins/atlas/CHANGELOG.md` 12.0.0 and `docs/CHANGELOG.md` 12.0.0 for the current surface).
- Unaddressed P1s from the review: `atlas_mux` report truncation at 600 chars; transport re-decision; selffix metric verification; `dispatch_tripwire.py` `_CLAUSE_START` ReDoS; `completion_gate.py` test-runner regex. Partial 2026-12-16: file in use: dispatch_tripwire_core.py shows uncommitted changes I did not make; report truncation clause already absent; transport re-decision, selffix metric and completion_gate regex untouched (test: none).
- fallow at 10.4.3: the real complexity findings and the introduced duplicate were refactored. The CRAP-only findings (cyclomatic < 12, cognitive <= 15, no coverage data) are accepted in `fallow-baselines/health.json`. Adding dashboard JS coverage would retire them.

### Residuals: atlas 10.4.0 channel repair (added 2026-10-08)

- Note `owner` is self-asserted. A process that knows a registered member's name can post as it and the note is delivered to the lead; the guard (`atlas_todo.may_post`, `worker_inbox.drain`) blocks unregistered names, not impersonation of a registered member. Fix would need an identity the poster cannot choose (for example a per-worker token minted at registration).
- Workers started outside `atlas_launch`, `atlas_mux spawn` or a dispatch are not registered (`_register_worker` self-registration was removed). Their notes land on the main channel and never reach a lead or clear completion gate (p). Register such workers through the lead side if they must take part.
- omp `InstalledParityContract` (`hooks/test_atlas_contract.py`, three tests) skips with "atlas not installed at the manifest version" until atlas 10.4.2 is installed; it compares the repo hooks (`completion_gate.py`, `dispatch_tripwire.py`, `worker_inbox.py`) with the installed copy once it is. Users must update or reinstall atlas from the marketplace and restart the session; until then a live session keeps the old inbox and gate behavior.
- [done 2026-12-16; python3.14 -m pytest test_atlas_channels.py test_atlas_todo_fail_closed.py test_atlas_mux.py -q -> 286 passed] Colony pid identity (10.4.2) compares `ps` `lstart` (1 s resolution): a pid reused within the same second as the member's start would still match and be signalled by Kill. Needs a design choice (a second identity token at spawn); `_proc_start` uses `ps lstart`, 1 s resolution.
- Worker exemption (10.4.1) trusts `ATLAS_WORKER_NAME`: a session that sets it itself escapes the dispatch tripwire and arming, the same trust model as the omp leaf marker. Closing it needs a worker identity the process cannot choose (see the note-owner residual above).

### Atlas 9.0.0 follow-ups (added 2026-10-05)

- [done 2026-12-16; single copies under plugins/atlas/skills; atlas-audit/references/workflow-template.md:3-4 is a pointer stub] Four duplicate reference-file pairs found during the skills best-practices
  pass were reported but not merged: `workflow-template.md` x2 (identical),
  `graphify-wiring.md` x2 (identical), `self-telemetry.md` x2 (differ by 3
  lines), `docs-ssot.md` x2 (differ by 61 lines). Decide whether to merge to
  one canonical copy per pair or keep both with a documented reason.
- The 9.0.0 omp fixes (`atlas_mux.py` `FORWARDED_ENV` widening (tmux-era;
  as of 2026-10-09 claude workers run native `claude --bg` by default
  (tmux panes via `ATLAS_COLONY_TRANSPORT` opt-in) and `FORWARDED_ENV` is
  applied by `pane_env`/`pane_command`, see `docs/architecture/atlas-colony.md`), omp
  plugin-enablement detection via `omp-plugins.lock.json`, the
  `outputStyle`/`TodoWrite`-gating fixes in `omp/style.ts` and
  `hooks/session_boot.py`) were verified by `bun test` (245 pass, 0 fail) and
  pytest only. Live-omp verification of the 9.0.0 fixes is still needed; omp now
  has atlas 9.5.1 installed (lock + node_modules), so the fixes can be checked in a
  live session. Re-run the paired Claude Code / omp
  benchmark in `docs/architecture/atlas-harness-parity.md` against a live 9.0.0 omp
  install once upgraded.
- Evaluate the 47 rewritten SKILL.md descriptions for trigger accuracy against
  Anthropic's testing checklist (https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices):
  run realistic prompts through Haiku, Sonnet, and Opus and confirm each
  skill is selected on relevant prompts and skipped on irrelevant ones. Not
  done in the 9.0.0 release; descriptions were rewritten to the structural
  checklist (third person, "Use when ...", length limits) but not behaviorally
  evaluated against multiple models.
- [done 2026-12-16; plugins/atlas/skills/EVAL_PROMPTS.json, scripts/test_skill_eval_prompts.py; prompts not yet run against a model] Write at least three realistic evaluation prompts per skill (per the same
  Anthropic checklist) to catch description regressions going forward. Not
  done in the 9.0.0 release.
- Pay down the findings recorded in `fallow-baselines/` (added with 9.0.0 so the Partial 2026-12-16: dupes baseline re-saved 130 -> 121 groups and a ratchet test pins it; dead-code baseline already empty; health baseline not re-saved: fallow health exits 1 with 14 new keys from concurrent edits, real refactors remain (test: python3.14 -m pytest scripts/test_fallow_baselines.py scripts/test_tsc_baseline.py -q -p no:cacheprovider -> 4 passed (r).
  fallow commit/push gate stops failing on code this release does not author).
  The baselines are WHOLE-REPO, not only the 8.7.x omp code. Dead-code: 165
  entries (141 `mcp_servers/*`, 21 `plugins/atlas`, 2 `mcp_node/*`). Health: 145 files (113 `mcp_servers/*`, 21
  `plugins/atlas`, 10 `mcp_node/*`, plus `test-mcp-tools.mjs`). Everything in
  them is exempt from the gate until fixed. The omp part: 30 complexity
  findings, led by `omp/hook-bridge.ts` `loadBridgedHooksFor` (cyclomatic 32)
  and `omp/stop-bridge.ts` `discard` (17), `runStateArgv` in `run-state.ts`
  (9); 8 unused exports (`TURN_EVENTS`, `loadUnderscoredServers`, `hookEnv`,
  `TRANSCRIPT_SCRIPT`, `MAX_INGEST_PER_SESSION`, `REBASELINE_BUDGET_MS`,
  `DETACHED_SCRIPT`, and the `FrozenBlocks` type in `style.ts`); and duplicate
  groups in `hook-bridge.ts`. One of those groups (`hook-bridge.ts` 545-561
  vs 579-595) still shows as a `warn` in the gate's default audit. Refactor or
  remove them, then re-save each baseline with `fallow dead-code|health|dupes
  --save-baseline fallow-baselines/<name>.json` so the files only shrink.

### Bug: dashboard credential save never reaches the installed plugin for sensitive fields (found 2026-09-01)

`atlas_dashboard.py` writes connector credentials to settings.json `pluginConfigs`
and the repo `plugins/atlas/.env`. Sensitive userConfig fields (`sensitive: true`
in `plugin.json`, e.g. `vanta_client_secret`) are read by Claude Code from secure
storage (macOS Keychain item `Claude Code-credentials`, `pluginSecrets`), and the
installed plugin cache ships no `.env`, so neither write is seen by a running
connector. Evidence and the ThreatLocker case are in `docs/CHANGELOG.md`
(2026-09-01, ThreatLocker 440) and `.atlas/.run/findings.json` S8. Fix options:
have the dashboard call the plugin configure flow, or write `pluginSecrets`
directly, and in either case stop writing a repo `.env` that only a dev checkout
reads. Until then the dashboard note must say sensitive values go through the
plugin configure prompt.

### Atlas self-improvement follow-ups (added 2026-08-05)

Chronicle/insights schema and `atlas-doctor` skill shipped this date (see CHANGELOG). One
gap remains; the other two closed in 5.6.0 (2026-08-06):

- [closed 2026-08-06] Gate-block persistence: `completion_gate.py` now writes a
  `friction_events` row per block and `chronicle_facet.py` counts it into
  `facets.gate_block_count`. Also fixed the unscoped friction delete that was erasing those
  rows. See CHANGELOG 2026-08-06 (5.6.0).
- [closed, was never open] The memory-drop test was already written:
  `test_unstorable_lesson_is_recorded_not_dropped` in `hooks/test_memory_capture.py:192`
  asserts a refused `atlas_memory.add()` lands in `friction_events`. This entry was stale,
  not a real gap. 33 tests pass in that file.
- Anonymized feedback exporter: `atlas_feedback.py` was built, then deleted at the user's
  direction after an adversarial verifier proved it leaked the user's vendor stack (MCP
  connector UUIDs, vendor tool names, internal skill codenames) into what was meant to be a
  shareable export. See `docs/decisions/no-anonymized-feedback-exporter-without-designed-in-redaction.md`.
  Facets/findings data keeps accumulating, so this can be rebuilt later with anonymization
  designed in from the start rather than retrofitted.
- [closed 2026-08-06] Phase 1 facet enrichment had no deterministic entry point.
  `atlas_doctor.py --enrich-facet <session_id> '<json>'` now validates against
  `atlas_db.FACET_COLUMNS` and writes the LLM-judged columns; the judgment stays the
  model's, the write is testable.

### Extract MCP connector servers into standalone repos (approved 2026-07-31)

Goal: deliver each of the MCP connector servers (10 when approved; `mcp_servers/` now also holds `panos-mcp`) via
`npx -y git+https://github.com/w159/<vendor>-mcp.git` instead of as folders inside this
monorepo. Approved as a follow-on target; not started. Four independent blockers confirmed
this session:

1. All 10 are folders in this monorepo, not standalone repos. `git -C mcp_servers/<name>
   rev-parse --show-toplevel` returns the tech-tools root for every one; single remote
   `https://github.com/w159/tech-tools.git`; no `.gitmodules`, no nested `.git`. npm git URLs
   have no subdirectory form, so a git+ URL today would install the whole monorepo, not one
   server.
2. 6 of 10 (counted 2026-12-23; re-count with `grep -l 'file:../../mcp_node' mcp_servers/*/package.json` before restating) depend on local `file:../../mcp_node/node-*` paths and cannot install standalone:
   kaseya-spanning-backup-mcp, ninjaone-mcp, panos-mcp, paylocity-mcp, sonicwall-mcp, vanta-mcp.
3. `dist/` is gitignored for all 10, and only 1 of 10 (cipp; re-count with `grep -L prepare mcp_servers/*/package.json`) have a
   `prepare` script. npm runs `prepare` (not `build`) on git installs, so the other 9 would
   install as empty packages.
4. None of the servers were published to npm (checked at approval). All names are unscoped (auvik-mcp,
   cipp-mcp, connectwise-manage-mcp, kaseya-spanning-backup-mcp, knowbe4-mcp, ninjaone-mcp,
   paylocity-mcp, vanta-mcp).

What would unblock it, in order:
- Publish the `mcp_node/node-*` client libraries to npm.
- Replace the 6 `file:` dependencies with published npm versions.
- Add `prepare` scripts to the 7 servers lacking them, or commit `dist/`.
- Extract each server to its own repo (`w159/<vendor>-mcp`). Only `w159/atlas-connectwise`
  exists today and it is unrelated.

Interim decision (approved 2026-07-31): vendor the built servers directly into
`plugins/atlas/mcp/<server-key>/` (since moved to `plugins/armada/mcp/<server-key>/`) and launch them with `node` against
`${CLAUDE_PLUGIN_ROOT}`, which works today with no registry or repo work. The npx-from-git
delivery above remains the eventual target, not the current mechanism. Vendoring work itself
is in progress and unverified as of this entry - not recorded here as done.

### Atlas v3.1.0 follow-ups (added 2026-07-09)

- Post-release smoke test: reload plugins (installed cache is still 3.0.2), open a
  fresh session, confirm the ATLAS output-style header appears without /config
  selection and the arm/deny behavior engages live. Everything shipped is verified
  at the code/test level but [unverified live] until the reload.
- [done 2026-12-16; cd plugins/atlas/scripts && python3.14 -m pytest test_session_ingest.py -q -p no:cacheprovider -> 142 passed, 20 subtests passed (new CodexT] Codex token fidelity: persist all token_count deltas, not just the one nearest
  each stored message (~59% of events currently discarded -> systematic
  undercount; see `plugins/atlas/skills/atlas-audit/SKILL.md:270-280`).
- [done 2026-12-16; plugins/atlas/scripts/atlas_db.py:2167 `context_tool_health(conn, agent=None)`, test_atlas_db.py] `context_tool_health()` agent filter: totals currently blend claude and codex
  token regimes once codex rows exist (`plugins/atlas/scripts/atlas_db.py:846-854`).
- [done 2026-12-16; python3.14 -m pytest test_atlas_db_wave_ledger.py test_atlas_db.py -q -p no:cacheprovider -> all passed (arm_precision tests failed first: n] Classifier arm-precision monitoring: use sextant (runs.orchestrating vs actual
  dispatches) to measure real-world false-arm rate of the accepted dual-use-verb
  residual (audit/investigate/debug/profile/harden).
- [resolved 2026-07-29] atlas_doctor `marketplace-source`/`clone-remote` FAILs: this
  was never a marketplace-source mismatch or a fork - the GitHub repo was renamed
  `w159/atlas` -> `w159/tech-tools`, and the `atlas` plugin's own `repository` field
  (which `atlas_doctor.py` reads to derive its expected repo) still carried the
  pre-rename URL. Fixed by repointing that field, and the marketplace catalog name
  itself, to `tech-tools`; see CHANGELOG 2026-07-29.
- Improvement #28 (user-gated): one-line global CLAUDE.md rule that the Skill tool
  is only for listed skills (34 historical Skill(bash/read/write) misfires, 100%
  error rate).

### Atlas context/cost tuning recommendations (carried from Phase 3) Partial 2026-12-16: atlas_tuning.py documented in the tuning reference; atlas-doctor wiring skipped, file in use (atlas_doctor.py has another worker's change) (test: python3.14 -m pytest test_atlas_tuning.py test_atlas_stage_loop.py -q -p no:cacheprovider -> 8 passed).

Surface autocompact and thinking-token budgets plus model routing as recommend-then-confirm options
(modeled on ECC), opt-in only. Not yet implemented.

### Tech debt: error-envelope DRY divergence (re-scoped again 2026-07-17, commit adace06)

Commit `adace06` restored a top-level `mcp_servers/_shared/` (see CHANGELOG), but this is a
restore, not the per-server consolidation this item originally asked for.
Resolved: all six servers import `mcp_servers/_shared/` through the `@shared/*` alias
(`<svc>-mcp/tsconfig.json`); no per-server error-envelope copies remain. Close this item.

### Bug: vitest 4 globs into node_modules.nosync.noindex symlink target during npm test (found 2026-07-17)

The repo's `node_modules -> node_modules.nosync.noindex` symlink convention (iCloud
hygiene) is not excluded by vitest 4's default test glob, so `npm test` picks up test
files belonging to vendored packages. Reproduced 2026-07-17: `cd
mcp_servers/threatlocker-mcp && npm test -- --run` -> 15 of 184 test files fail, all
under `node_modules.nosync.noindex/zod/src/v4/classic/tests/*.test.ts` (missing
optional peer deps `recheck`, `@web-std/file`, `@seriousme/openapi-schema-validator`)
and `node_modules.nosync.noindex/node-threatlocker/tests/unit/computers.test.ts` (a
different project's tests reached through the symlink). Real test count for the
project itself: 1882 passed, 3 failed on an unrelated live-HTTP-440 issue.
Fixed: `mcp_servers/threatlocker-mcp/vitest.config.ts:12` excludes `node_modules.nosync.noindex`. Check the other projects' `vitest.config.ts` and close the item for those that match. The fix needed
an explicit `test.exclude` (or `test.dir` scoping to `tests/` and `src/`) added to
each project's `vitest.config.ts` bumped to vitest 4 in the 2026-07-17 dependency
remediation. Out of scope for that remediation (package.json/lockfile only).

### Tech debt: tool-description polish pass on cipp / connectwise / ninjaone / paylocity Partial 2026-12-16: 11 ninjaone descriptions given a Returns clause; ~18 more ninjaone descriptions lack Returns and cipp, connectwise, paylocity are untouched; bundle rebuild blocked (needs Node 22, host has 24) so plugins/armada/mcp/ninjaone/server.mjs is stale (test: cd plugins/atlas/scripts && python3.14 -m pytest test_connector_descriptions.py -q -p no:cacheprovider -> 1 passed (fail).

cipp-mcp, connectwise-manage-mcp, ninjaone-mcp, and paylocity-mcp still have tool
descriptions that do not fully satisfy the quality contract (verb-first sentence, explicit
"returns X", "when an agent should call it" clause). A targeted rewrite pass similar to
the 2026-06-22 auvik pass is needed for each server.

### Tech debt: repo-wide implicit-any in .map() callbacks (TS7006)

A latent `item => ...` pattern throughout the server sources produces TS7006 implicit-any
warnings that tsup does not surface during builds. A repo-wide pass to add explicit
parameter types would catch type drift earlier and make the linter clean.

### Verify: knowbe4-mcp inlined-client error shape vs classifier

knowbe4-mcp uses an inlined HTTP client whose error shape may not match the
`{ statusCode, response }` structure the classifier now expects. Confirm a real 403 from
Status: [done 2026-12-16; mcp_servers/knowbe4-mcp/src/utils/client.ts:159 carries `.status` on the Error, `src/__tests__/client.test.ts`] vitest not run here (no node_modules); the same assertions ran under node and classified 401/403/404/429 as FORBIDDEN/FORBIDDEN/NOT_FOUND/RATE_LIMITED. Run `npm test` in knowbe4-mcp after install.

KnowBe4 is recognized as FORBIDDEN rather than falling through to INTERNAL_ERROR.

### Tech debt: root .gitignore fails its own zero-trust validator (found 2026-07-17)

`bash plugins/atlas/skills/atlas-setup/scripts/validate_gitignore.sh .gitignore` FAILs
on "banned Unicode (em/en dash, curly quotes, or ellipsis) present." Root cause: about 20
pre-existing comment lines (`.gitignore:30-377`, e.g. lines 30-36, 43-55, 132-202, 260-306,
377) use em dashes in prose. Unrelated to the 2026-07-17 canonical-structure change (which
added only ASCII allowlist lines for `.atlas/findings/`, `.atlas/decisions/`,
`.atlas/archive/`, `.atlas/understand-anything/`, `.atlas/graphify/`,
`.atlas/self-improvement/`, `.atlas/memory/`, `.atlas/nudge/`, `.atlas/CLAUDE.md`,
`.atlas/AGENTS.md` - the missing allowlist entries that had been silently gitignoring those
dated/durable subfolders). The validator also exits on the first failing check, so whether
the structural (pairing) and runtime (`git check-ignore`) checks pass is unverified until
this Unicode sweep lands. Needs an ASCII sweep of `.gitignore` comment prose (em dash ->
hyphen/comma/rewrite) followed by a clean validator run.

### Audit and testing proof follow-ups (2026-10-26)

- [planned] Decide whether to vendor graphify into `plugins/atlas/skills` or keep it optional (today optional with a git-churn/fan-in fallback; the unregistered root `skills/graphify/` copy was removed on 2026-11-17).
- [done 2026-12-16; plugins/atlas/skills/atlas-testing/scripts/testscope.py:366 `uncovered_unittest_dirs`, test_testscope.py] `testscope detect --root .` hides unittest suites when a pytest config is present at the root; plugins/atlas suites show only with `--root plugins/atlas/<dir>`.
- [planned] Raise the `testscope.py` mutation score above 31.0%; survivors concentrate in `command_rows`, `detect_misc_files`, `_collect`, `baseline_rows`, `detect_terraform`, `detect_workflows`.
- [planned] Decide whether the 10 skills without the operating-contract fence should carry it: atlas-audit (now fenced), atlas-orchestrate, atlas-prompt, atlas-run-watch, atlas-setup, atlas-status, atlas-ux-test, atlas-wiki.
- [planned] Run the full atlas-audit swarm once on a small repo to prove Phases 2-4 live; only Phase 1 fallbacks, `build_hub.py` and the act-mode listing were proven on 2026-10-26.
