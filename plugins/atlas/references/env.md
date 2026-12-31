# Environment variables

Every `ATLAS_*` variable the shipped plugin reads, one row each. Unset means the default. Toggles accept `off`, `0`, `false` or `no` to turn off unless a row says otherwise. `file:line` points at a read site; many names have several.

A contract test (`hooks/test_atlas_contract.py`, `EnvDocContract`) fails when non-test Python under `hooks/` or `scripts/` mentions an `ATLAS_*` name that is not in this file. The omp and mod TypeScript names are listed by hand and are not covered by that test.

Defaults for toggles come from the knob registry in `scripts/atlas_control.py` (the dashboard Settings tab). Names marked "set by the crew launcher" are written into worker environments by `scripts/atlas_crew.py` and `scripts/atlas_launch.py`; set them by hand only to debug a worker.

## Paths and state

| Name | Default | Values | Effect |
|---|---|---|---|
| `ATLAS_CLAUDE_SETTINGS` | ~/.claude/settings.json | file path, or off | Claude settings file the dashboard and doctor read; off/0/false stops SessionStart drift reporting (scripts/atlas_claude_settings.py:278, scripts/atlas_dashboard.py:257). |
| `ATLAS_CONTRACT_GATE_DIR` | state dir default | directory path | Where the completion-gate contract markers are written (hooks/completion_gate_core.py:3689). |
| `ATLAS_DB` | $ATLAS_HOME/atlas.db | file path | Telemetry sqlite file every hook writes and the dashboard reads (scripts/atlas_db.py:160). |
| `ATLAS_DOCTOR_STATE` | state dir default | file path | atlas-doctor state file (scripts/atlas_doctor.py:34). |
| `ATLAS_HINDSIGHT` | config (off) | on, off | Hindsight long-term memory for this session: per-prompt recall and the Stop-time save. Overrides `enabled` in `$ATLAS_HOME/hindsight.json`, which `atlas_hindsight.py enable` writes (scripts/atlas_hindsight.py). |
| `ATLAS_HINDSIGHT_URL` | http://127.0.0.1:8888 | URL | Hindsight server; loopback only unless `ATLAS_HINDSIGHT_ALLOW_REMOTE=1` and https (scripts/atlas_hindsight.py). |
| `ATLAS_HINDSIGHT_ALLOW_REMOTE` | off | 1 | Lets `ATLAS_HINDSIGHT_URL` name a non-loopback https host (scripts/atlas_hindsight.py). |
| `ATLAS_HINDSIGHT_API_KEY` | unset | token | Sent as a Bearer token to a Hindsight server that needs one (scripts/atlas_hindsight.py). |
| `ATLAS_HINDSIGHT_BANK` | atlas-<name>-<hash> | bank id | Pins the Hindsight bank instead of one per project (scripts/atlas_hindsight.py). |
| `ATLAS_HINDSIGHT_RECALL_K` | 4 | 1 to 12 | Recalled notes added per prompt (scripts/atlas_hindsight.py). |
| `ATLAS_HINDSIGHT_RECALL_CHARS` | 900 | 200 to 6000 | Cap on the recalled block per prompt (scripts/atlas_hindsight.py). |
| `ATLAS_HINDSIGHT_TIMEOUT_S` | 2.5 | seconds | Per-prompt recall timeout (scripts/atlas_hindsight.py). |
| `ATLAS_HINDSIGHT_SYNC_MAX` | 40 | 1 to 500 | Records saved per Stop; the rest go at the next Stop (scripts/atlas_hindsight.py). |
| `ATLAS_HOME` | ~/.atlas | directory path | Atlas state directory: atlas.db, memory/, settings.json, crew seals, provider-health.json. Read in hooks/session_boot_core.py and most scripts. |
| `ATLAS_HOOKSTATE_DIR` | derived from state dir | directory path | Overrides where hook-guard state files live (scripts/atlas_hook_guard.py:78). |
| `ATLAS_OMP_PLUGINS_DIR` | omp plugins dir | directory path | Where atlas-doctor looks for omp plugins (scripts/atlas_doctor.py:990). |
| `ATLAS_PLUGINS_DIR` | Claude plugins dir | directory path | Where atlas-doctor looks for installed Claude plugins (scripts/atlas_doctor.py:29). |
| `ATLAS_PROJECT_ROOT` | cwd | directory path | Project root for board and mux commands; set for workers by the launcher (scripts/atlas_todo.py:137, scripts/atlas_mux.py:396). |
| `ATLAS_REPORT_GATE_DIR` | state dir default | directory path | Where the worker report gate keeps its markers (hooks/worker_report_gate_core.py:75). |
| `ATLAS_SCRATCH_ROOTS` | /tmp and similar | path list | Extra scratch roots where gates stay disarmed (scripts/atlas_scope.py:114). |
| `ATLAS_SKILLS_DIR` | plugin skills dir | directory path | Skills directory override; listed as a path knob in scripts/atlas_control.py:582, no other read found. |
| `ATLAS_SOURCE` | unset | path | Source tree override for atlas-doctor checks (scripts/atlas_doctor.py:1729). |

## Harness

| Name | Default | Values | Effect |
|---|---|---|---|
| `ATLAS_HARNESS` | auto-detected | claude, omp, codex | Forces the host harness; several gates branch on omp (scripts/atlas_harness.py:34, hooks/session_boot_core.py). |
| `ATLAS_SESSION_ID` | unset | session id string | Fallback lead session id after CLAUDE_CODE_SESSION_ID and CLAUDE_SESSION_ID (scripts/atlas_mux.py:2643). |
| `ATLAS_TOOLKIT_LOAD` | unset | omp | Set to omp when the toolkit is loaded by omp; changes tripwire routing (hooks/dispatch_tripwire_core.py:916). |

## Gates

| Name | Default | Values | Effect |
|---|---|---|---|
| `ATLAS_AUTONAME` | on | on, off | Give a subagent dispatch that has no name one, instead of denying it. Off turns the missing-name case into a denial. Read at hooks/dispatch_tripwire_core.py:1398. |
| `ATLAS_BUILTIN_AGENT_NUDGE` | on | on, off | Deny a built-in agent type dispatch in orchestration sessions; off also exempts built-ins from the team route. Read at hooks/tripwire_agent_naming.py, hooks/tripwire_dispatch_spec.py. |
| `ATLAS_BURST_SECS` | 30 | number | Window in which several dispatches count as one burst for the burst advisory. 0 or less disables the advisory. Read at hooks/dispatch_tripwire_core.py:480; default BURST_SECS = 30. |
| `ATLAS_DECISION_VERIFY` | unset | legacy alias | Legacy alias of ATLAS_DONE_CLAIM (hooks/completion_gate_core.py:3952). |
| `ATLAS_DONE_CLAIM` | auto | auto, block, shadow, off | Done-claim check against the turn's tool results; records findings by default, blocks only with block (hooks/completion_gate_core.py:3953). |
| `ATLAS_ENGINE_ARM` | on | on, off | Classify each prompt and arm the orchestration run up front, so substantive work is nudged toward dispatch before the first inline edit. |
| `ATLAS_FALLOW` | on | on, off | On git commit/push, run `fallow audit` and deny when the verdict is fail. Skipped when the fallow CLI is missing. |
| `ATLAS_ROUTING_FILE` | .atlas/routing.json | path | JSON file of per-role model overrides read by scripts/atlas_resolve.py; ignored when absent or malformed. |
| `ATLAS_STAMP_IDENTITY` | unset | strict | With strict, a verifier stamp counts only when the host-recorded identity backs it (hooks/gate_evidence.py); otherwise the identity is recorded but not required. |
| `ATLAS_FOOTPRINT_FILES` | 3 | number | Distinct code files an unflagged run may touch before the tripwire treats it as orchestration. 0 disables. Read at hooks/dispatch_tripwire_core.py:1611. |
| `ATLAS_GATE` | on | on, off | Blocks a 'done' claim that has no verified finding, and flags source changes with no matching docs/ update. Off removes atlas's main evidence guarantee and also disables the worker report gate. Unset also means on. |
| `ATLAS_GATES` | auto | auto, always, off | auto arms the orchestration gates in real projects only, always arms them in scratch directories too, off disarms them everywhere. Any value other than always or off behaves as auto. Read at scripts/atlas_scope.py:70. |
| `ATLAS_GATE_BLOCK_LOOP` | 3 | number | How many identical consecutive blocks the completion gate issues before it lets the Stop through. Clamped to 1-7. Keeps the gate's own breaker below Claude Code's 8-block Stop cap. Read at hooks/completion_gate_core.py:1579. |
| `ATLAS_GATE_DONE` | on | on, off | Block a reply headed `done` while a dispatched agent is running or a todo is open. Off skips that one completion-gate check. Read at hooks/completion_gate_core.py (_done_claim_reason). |
| `ATLAS_GATE_HEADER` | on | on, off | Require a final reply to start with the ATLAS status header line. Off skips that one completion-gate check. Read at hooks/completion_gate_core.py:2010. |
| `ATLAS_GATE_PHASES` | on | on, off | After code shipped, require the board to cover the required todo phases. Off skips that one completion-gate check. Read at hooks/completion_gate_core.py:2011. |
| `ATLAS_GATE_REPORT` | on | on, off | Block a worker's final message when it is not the fixed report container. Read at hooks/worker_report_gate_core.py:324. |
| `ATLAS_GATE_RERUN` | on | off disables | Completion gate re-runs the test command itself; off restores trusting the transcript. Plain variables in front of the command (`NO_COLOR=1`, `CI=1`, `env -u NO_COLOR`, `ATLAS_*`) are kept (hooks/gate_rerun.py:49). |
| `ATLAS_GATE_RERUN_TIMEOUT` | 90 | seconds | Cap on the gate's test re-run (hooks/gate_rerun.py:50). |
| `ATLAS_GATE_WATCH` | on | off disables | Gate (w): blocks while a running team is unwatched (hooks/completion_gate_core.py:3705). |
| `ATLAS_GIT_AUTOCLEAN` | on | on, off | Let session start launch a detached local git clean when the last clean is older than the policy auto_clean_hours. It never runs git itself and never cleans remotes. Off disables only that boot-time clean; ATLAS_GIT_GUARD=off is the separate guard switch. Read at hooks/session_boot_core.py. |
| `ATLAS_GIT_GUARD` | on | off disables | Git guard hook and prune at session start (hooks/git_guard.py:376, hooks/session_boot_core.py). |
| `ATLAS_INLINE_SIMPLE` | on | off gates it | `ATLAS_MODE=team` only. Lets the lead do simple inline work without a dispatch (hooks/dispatch_tripwire_core.py:841). |
| `ATLAS_INLINE_READ_LIMIT` | 12 | number, 0 disables | `ATLAS_MODE=team` only. How many read-only inline calls (Read, Grep, Glob, read-only shell) the lead may make since its last dispatch before the next is denied with a spawn-an-explorer-seat route. docs/, .atlas/, git, atlas scripts and test runs never count (hooks/dispatch_tripwire_core.py `_read_limit`). |
| `ATLAS_MANDATES` | on | on, off | Remind the session to recall prior work and nudge once before a git commit. Off silences both. Read at hooks/bash_advisor.py:283. |
| `ATLAS_MODE` | unset | team, solo | Unset: one main loop; the main agent does the work and calls a subagent only for a stated reason (`WHY:` line). `team`: every working role goes to a subagent or tmux team, with the inline limits below (the default before Atlas 19). `solo`: the main loop, plus one real test run pairs an implementer dispatch at Stop (g). Read by scripts/atlas_loop.py and omp/knobs.ts. |
| `ATLAS_LOOP_CONTEXT_AT` | 120000 | tokens, 0 disables | Main loop only: once per run, when this conversation holds this many tokens, a note suggests sending the next bulky read to one atlas:explorer (hooks/dispatch_tripwire_core.py `_context_note`). |
| `ATLAS_NATIVE_POLICY` | on | off disables | Native-tool routing policy in the tripwire (hooks/dispatch_tripwire_core.py:2905). |
| `ATLAS_PRUNE` | on | off, 0, false | Branch and worktree prune at session start (scripts/atlas_prune.py:133). |
| `ATLAS_QUIET` | on | on, off | Print only what needs the user: the Stop nudge speaks once and only after non-docs changes, and board acknowledgements and progress pings stay on the board. Off restores the old chatter. Read at hooks/nudge.py and hooks/worker_inbox.py. |
| `ATLAS_RECALL_GATE` | advisory | deny | deny blocks tool calls until a claude-mem recall happens; any other value reminds once (hooks/recall_gate.py:357). |
| `ATLAS_FORMAT_MAX_LINES` | 40 | a line count, 0 | format_after_edit restores the pre-format file when the formatter changed more than this many lines; 0 always keeps the whole-file format (hooks/format_after_edit.py). |
| `ATLAS_SCOPE_GATE` | on | on, off | Deny a dispatch whose SCOPE line is missing or wrong. Off downgrades it to advice. Read at hooks/dispatch_tripwire_core.py:504. |
| `ATLAS_TEAM_GATE` | on | off disables | Team gate: under tmux every in-process working dispatch (atlas working roles, user-level and built-in agent types) is routed to a tmux team (hooks/tripwire_dispatch_spec.py, scripts/atlas_hook_guard.py). |
| `ATLAS_TRIALS` | on | on, off | Put each model-inferred lesson on a randomized trial against run outcomes (hooks inject a random half, promote or retire by result). Off injects every lesson as before. scripts/atlas_trials.py. |
| `ATLAS_TRIALS_SLOT_CHARS` | 900 | number, 380 or more | Size of the lessons slot at session start while trials are on; the boot text limit (3500) grows by the same extra over the 17.x slot of 380, so up to 520 chars (about 130 tokens) longer. 0, a bad value or one under 380 means 380. Ignored with ATLAS_TRIALS=off, in worker seats and without a session id. |
| `ATLAS_GATE_ABLATION` | off | on, off | Put a failing completion-gate condition (today (e), README) on the lesson-trials on/off split: the off arm passes instead of blocking, and a condition with no measured effect retires. Off always enforces. hooks/completion_gate_core.py `_ablate`. |
| `ATLAS_TRIALS_HOLDOUT` | 0.10 | number 0-1 | Share of sessions that hold a proven lesson out so it keeps being checked. |
| `ATLAS_TRIALS_MAX_RUNS` | 40 | number | Total counted runs at which a lesson on trial with p_better below ATLAS_TRIALS_FUTILE_BELOW is retired as no measured lift; one at or above it stays on trial until ATLAS_TRIALS_HARD_MAX. |
| `ATLAS_TRIALS_FUTILE_BELOW` | 0.50 | number 0-1 | p_better under this at ATLAS_TRIALS_MAX_RUNS retires a lesson as no measured lift. Set 1 to restore the flat cap. |
| `ATLAS_TRIALS_HARD_MAX` | 3 x MAX_RUNS (120) | number | Total counted runs after which any lesson still on trial is retired as no measured lift. |
| `ATLAS_TRIALS_PROMOTE_AT` | 0.99 | number 0-1 | p_better a lesson needs to be promoted to proven. 0.99 held false promotions under 1 per run in the bench. |
| `ATLAS_TRIALS_RETIRE_AT` | 0.01 | number 0-1 | p_better at or under this (after ATLAS_TRIALS_MIN_RUNS in each arm) retires a lesson as harmful. As strict as the promote side: 0.25 retired a null lesson as harmful by chance. |
| `ATLAS_TRIALS_DEMOTE_BELOW` | 0.60 | number 0-1 | p_better under this sends a proven lesson back on trial. |
| `ATLAS_TRIALS_MIN_RUNS` | 8 | number | Counted runs needed in each arm before a lesson can be promoted or retired as harmful. |
| `ATLAS_TRIPWIRE` | on | on, off | Coaches a session back toward dispatching subagents when it does too much work inline. Controls the advisory messages only. Blocking is the separate switch below. |
| `ATLAS_TRIPWIRE_HARD` | on | on, off | Allow the tripwire to deny a tool call instead of only advising. Off disables the deny tier: no 'dispatch required' denials, and no denial of native Read/Grep/Glob/Bash in docs/ projects that have lean-ctx tools. Advisory messages remain. |
| `ATLAS_TRIPWIRE_THRESHOLD` | 4 | number | `ATLAS_MODE=team` only. How many inline operations an armed orchestration run may do before the tripwire acts. |
| `ATLAS_WT_GATE` | on | on, off | Block completion while worker/* branches have unmerged commits or a dirty worktree. Off, 0 or false disables it; it fails open. Read at hooks/completion_gate_core.py:838. |

## Team and mux

| Name | Default | Values | Effect |
|---|---|---|---|
| `ATLAS_CHANNEL` | unset | channel name | Colony channel for a worker or lead (hooks/worker_inbox.py:439, scripts/atlas_mux.py:1557). |
| `ATLAS_CHANNELS` | on | on, off | Steer subagent dispatches onto a colony channel. Read at hooks/dispatch_tripwire_core.py:2116. |
| `ATLAS_COLONY_LIVE_WINDOW` | 1800 | number | Seconds an agent counts as live in the colony roster after its last activity. Read at scripts/atlas_colony_model.py:48. |
| `ATLAS_COLONY_TRANSPORT` | tmux | tmux, claude-bg | How colony workers are launched. The default is tmux when installed, else claude-bg. Read at scripts/atlas_mux.py:257. |
| `ATLAS_GATE_COLONY` | on | on, off | Require a run with two or more workers to have used its colony channel. Off skips that one completion-gate check. Read at hooks/completion_gate_core.py:2012. |
| `ATLAS_IRC_CHANNEL` | #team | channel name | Default IRC bus channel (scripts/atlas_irc.py:596). |
| `ATLAS_ISOLATION` | auto | auto, shared, worktree | Per-team isolation mode; auto and shared keep a team with two or more editors in one checkout with file leases, worktree gives each editor a worktree and branch (scripts/atlas_mux.py resolve_isolation). |
| `ATLAS_TEAM_ID` | unset | team id | Set by atlas_mux run-worker in each team worker; with `ATLAS_WORKER_NAME` it turns on the team file-lease guard (hooks/team_lease_guard.py). |
| `ATLAS_TMUX_BIN` | unset | path to tmux, off | tmux to use when it is not on PATH; otherwise the usual install folders are searched; `off` looks on PATH only (scripts/atlas_env.py find_tmux). |
| `ATLAS_LEAD_AGENT` | unset | any non-empty | Marks the lead agent for the mux tasks mirror (scripts/atlas_mux.py:1249). |
| `ATLAS_LEAD_IDLE_TTL` | 7200 | number | A lead channel with no exit code and no activity for this long is treated as a crashed session. Read at scripts/atlas_todo.py:1245; default LEAD_IDLE_TTL_S = 7200. |
| `ATLAS_LEAD_NAME` | unset | name | Lead's board name; set by the launcher (scripts/atlas_launch.py:133, scripts/atlas_mux.py:1284). |
| `ATLAS_MAX_TEAM` | built-in cap | integer | Maximum workers in one team (scripts/atlas_mux.py:2148). |
| `ATLAS_MUX` | on | on, tmux, off | Multi-worker teams run through atlas_mux spawn-team (tmux panes, one task per member) by default; the in-process Agent panel is for one bounded worker. off disables mux and turns the concurrent-dispatch deny into advice. Only off is special. Without tmux the workers fall back to claude-bg. Read at scripts/atlas_mux.py:586 and hooks/dispatch_tripwire_core.py (_burst_note). |
| `ATLAS_MUX_OMP_CONFIG` | ~/.omp/agent/config.yml | text | omp config file the colony reads model roles from. Read at scripts/atlas_mux.py:378. |
| `ATLAS_MUX_OMP_EXTENSION` | unset | text | omp extension path passed to colony workers. Blank passes none. Read at scripts/atlas_mux.py:1135. |
| `ATLAS_MUX_WORKER_CMD` | built-in command | shell command | Replaces the worker launch command (scripts/atlas_mux.py:1457). |
| `ATLAS_PACKS_CACHE_ROOT` | unset | text | Where the packs git cache lives. Blank uses <repo>/.atlas/.run/packs-cache. Read at scripts/atlas_packs.py:230. |
| `ATLAS_PACKS_GIT_TIMEOUT` | 60 | number | Seconds before a packs git operation is abandoned. Read at scripts/atlas_packs.py:60. |
| `ATLAS_SEAT_BACKEND` | auto | auto, rig, off | Which backend holds worker seats: rig, or off for none. auto prefers rig when available. Any other value behaves as auto. Read at scripts/atlas_seats.py:42. |
| `ATLAS_TASKS_MIRROR` | off | on, off | Tell workers to mirror the board item they claim into the session task list. Read at scripts/atlas_mux.py:973. The board stays the source of truth. |
| `ATLAS_TERM_IDLE_S` | 900 | number | The dashboard closes a terminal session after this long with no client. Read each loop at scripts/atlas_dash_term.py:532. |
| `ATLAS_WAIT_KILL` | unset | 1 | Makes mux wait kill workers on timeout, same as --kill-on-timeout (scripts/atlas_mux.py:3253). |
| `ATLAS_TASK_MAX_CHARS` | 8000 | characters, 0 disables | Longest member task `spawn-team` accepts; a longer one is refused with the split instruction (scripts/atlas_mux.py:2369). |
| `ATLAS_WORKER_BUDGET_MIN` | 30 | minutes, 0 disables | Wall-clock budget per worker before warn, grace and salvage (scripts/atlas_mux.py:2269). |
| `ATLAS_WORKER_FORWARD_ENV` | unset | comma list of env names | Extra environment variables forwarded to workers (scripts/atlas_mux.py:138). |
| `ATLAS_WORKER_GRACE_S` | 120 | seconds | Grace period after the budget warning before the worker is killed (scripts/atlas_mux.py:1725). |
| `ATLAS_LEAD_SESSION` | unset | session id | The lead's session id on Pi workers: set by the lead's Pi extension, `atlas_agent` and tmux seats (scripts/atlas_mux.py); read by pi/hooks.ts. |
| `ATLAS_PI_AGENT` | unset | agent name | Which agent a Pi worker is, set by `atlas_agent` and tmux seats (scripts/atlas_mux.py); the report gate reads it through pi/hooks.ts. |
| `ATLAS_PI_AGENT_TIMEOUT_S` | 900 | seconds | How long one `atlas_agent` run may take (pi/agents.ts). |
| `ATLAS_PI_CONNECTORS` | unset | all, none, or a comma list | Which Armada connectors start in Pi, instead of the ones with credentials (pi/connectors.ts). Set to none for Pi seats whose role withholds Armada. |
| `ARMADA_PI_SERVERS` | unset | comma list of asana, clickup, fireflies, pdf | Keyless servers turned on in Pi; written by `/armada-config` (pi/connectors.ts). |
| `ATLAS_BILLION_CONTEXT` | auto | auto, on, off | Pi only: when billion-context joins a session. auto joins at 50,000 tokens or 40% of a small window (pi/context.ts). |
| `ATLAS_BILLION_CONTEXT_AT` | 50000 | tokens | Pi only: the size at which auto joins (pi/context.ts). |
| `ATLAS_PI_NAME` | unset | worker name | The name an `atlas_agent` worker has on the board, so its report closes its own row (pi/agents.ts, pi/hooks.ts). |
| `ATLAS_PI_WORKER` | unset | 1 | Set on Pi seats; stops the atlas Pi extension from registering its agent tool in a worker (scripts/atlas_mux.py). |
| `ATLAS_TEAM_ID` | unset | team id | Set on Pi seats to the id of the team that started them (scripts/atlas_mux.py). |
| `ATLAS_WORKER_NAME` | unset | name | Worker's board name; its presence marks a worker process (hooks/worker_inbox.py:61, scripts/atlas_finding.py:112). |

## Crew workers (set by the crew launcher)

| Name | Default | Values | Effect |
|---|---|---|---|
| `ATLAS_CREW_CHECK` | unset | shell command | Per-worker check command run at Stop (hooks/crew_worker.py:116). |
| `ATLAS_CREW_EARLY_CHECK` | unset | shell command | Early check run before the full check (scripts/atlas_irc.py:1506). |
| `ATLAS_CREW_MAX_BLOCKS` | 3 | integer | Stop blocks before a crew worker is let go (hooks/crew_worker.py:321). |
| `ATLAS_CREW_NEEDS` | unset | space or comma list | Workers this one waits on (scripts/atlas_irc.py:1554). |
| `ATLAS_CREW_NEEDS_ALL` | unset | space or comma list | Full dependency closure (scripts/atlas_irc.py:1380). |
| `ATLAS_CREW_OWNERS` | {} | JSON map | Path to owner map (scripts/atlas_irc.py:744). |
| `ATLAS_CREW_OWNS` | [] | JSON list | Paths this worker owns (scripts/atlas_irc.py:706). |
| `ATLAS_CREW_PEER_OWNS` | unset | JSON map | Peer ownership map for the dependency closure (scripts/atlas_irc.py:1322). |
| `ATLAS_CREW_ROOT` | cwd | directory path | Crew project root (hooks/crew_worker.py:125). |
| `ATLAS_CREW_STAGE` | unset | directory path | Worker's own stage dir (hooks/crew_worker.py:265). |
| `ATLAS_CREW_STUBS` | {} | JSON map | Interface stubs by worker (scripts/atlas_irc.py:1143). |
| `ATLAS_CREW_STUB_DIR` | unset | directory path | Stub directory (scripts/atlas_irc.py:1392). |
| `ATLAS_CREW_UNIT_CHECK` | unset | shell command | Per-unit check used by irc check (scripts/atlas_irc.py:1023). |
| `ATLAS_CREW_WORKER` | unset | worker name | Marks a crew worker process (hooks/crew_worker.py:370). |
| `ATLAS_IRC_DIR` | unset | directory path | Crew IRC bus directory (hooks/crew_worker.py:132). |
| `ATLAS_IRC_NICK` | unset | nick | Worker's IRC nick (hooks/crew_worker.py:132). |

## Crew tuning

| Name | Default | Values | Effect |
|---|---|---|---|
| `ATLAS_CREW_CHECK_CACHE` | on | off disables | Caches sharded check results (scripts/atlas_crew.py:2041). |
| `ATLAS_CREW_KEEP` | unset | any non-empty | Keeps the tmux session after a crew run (scripts/atlas_crew.py:2543). |
| `ATLAS_CREW_PRIORITY` | on | off disables | Priority ordering of workers (scripts/atlas_crew.py:1564). |
| `ATLAS_CREW_SHARD` | on | off disables | Shards the check command across test files (scripts/atlas_crew.py:1884). |
| `ATLAS_CREW_SKIP_DOCSTRINGS` | on | off disables | Skips docstring-only diffs in crew checks (scripts/atlas_crew.py:411). |
| `ATLAS_CREW_SPECULATE` | on | off disables | Speculative start of dependent workers (scripts/atlas_irc.py:1560). |
| `ATLAS_CREW_STAGGER` | on | off disables | Staggers worker starts (scripts/atlas_crew.py:1338). |
| `ATLAS_CREW_TMUX` | on | off disables | Run crew workers in tmux (scripts/atlas_crew.py:1006). |
| `ATLAS_CREW_WORKER_EFFORT` | resolved by tier | low, medium, high | Forces the crew worker effort (scripts/atlas_crew.py:554). |
| `ATLAS_CREW_WORKER_MODEL` | resolved by tier | model name | Forces the crew worker model (scripts/atlas_crew.py:567). |

## Provider and Ollama

| Name | Default | Values | Effect |
|---|---|---|---|
| `ATLAS_ADVERSARIAL_PAIRING` | on | off, 0, false, no | Pairs a local worker with a Claude reviewer (scripts/atlas_provider.py:596). |
| `ATLAS_OLLAMA_ALLOW_REMOTE` | unset | 1 | Allow a non-loopback Ollama URL (scripts/atlas_provider.py:480, scripts/atlas_ollama.py:48). |
| `ATLAS_OLLAMA_AUTO_ROLES` | explorer,docs-auditor | comma list of roles | Roles that move to Ollama under ATLAS_WORKER_PROVIDER=auto (scripts/atlas_provider.py:405). |
| `ATLAS_OLLAMA_MIN_CTX` | 32768 | integer tokens | Minimum context a model must report to be used (scripts/atlas_provider.py:223). |
| `ATLAS_OLLAMA_MODEL` | none (workers stay on Claude) | model name | Default Ollama model for every worker role (scripts/atlas_provider.py:172). |
| `ATLAS_OLLAMA_PROBE_TIMEOUT` | 30 | seconds | Capability probe wait (scripts/atlas_provider.py:230). |
| `ATLAS_OLLAMA_RETRY_LIMIT` | built-in default | integer | Retries for an Ollama worker request (scripts/atlas_provider.py:502). |
| `ATLAS_OLLAMA_ROLE_MODELS` | unset | role=model,role=model | Per-role models; beats ATLAS_OLLAMA_MODEL (scripts/atlas_provider.py:159). |
| `ATLAS_OLLAMA_STRICT` | unset | 1 | Refuse (exit 2) instead of falling back to Claude when Ollama is unusable (scripts/atlas_provider.py:469). |
| `ATLAS_PROVIDER_ACTIVE` | unset | ollama | Set for workers launched on Ollama; mux watches the endpoint while they run (scripts/atlas_mux.py:1568). |
| `ATLAS_WORKER_PROVIDER` | claude | claude, ollama, auto | Backend for worker roles (scripts/atlas_provider.py:457). |

## Prompt optimizer and decision

| Name | Default | Values | Effect |
|---|---|---|---|
| `ATLAS_DECISION` | on | on, off | Ask a local model to classify each prompt. Off keeps the regex result. Read at hooks/prompt_decision.py:56. |
| `ATLAS_DECISION_ALLOW_REMOTE` | unset | 1 | Allows a non-loopback decision or optimizer URL; without it a remote URL is refused (hooks/prompt_decision.py:127, hooks/prompt_optimizer_core.py:260). |
| `ATLAS_DECISION_MODEL` | protocol default (llama3.2:3b on ollama, nimble on systemone) | model | Ollama model the prompt classifier asks. Read at hooks/prompt_decision.py:66. |
| `ATLAS_DECISION_PROTOCOL` | auto | auto, ollama, systemone | Wire protocol for the local decision model (hooks/prompt_decision.py:266). |
| `ATLAS_DECISION_URL` | unset | url | Loopback endpoint for the prompt classifier. Blank uses Ollama on 127.0.0.1:11434. Read at hooks/prompt_decision.py:53. |
| `ATLAS_OLLAMA_URL` | http://127.0.0.1:11434 | url | Where Ollama listens. When unset, $OLLAMA_HOST is used, then the default. |
| `ATLAS_OPTIMIZE` | trigger | off, trigger, always | When the prompt optimizer runs: only for trigger prefixes, for every non-trivial prompt (adds model latency each time), or never. |
| `ATLAS_OPTIMIZER_MODEL` | prompt-optimizer:latest | model | Name of the local model that rewrites the prompt. |
| `ATLAS_OPTIMIZE_CMD` | unset | command | Run this command instead of Ollama. `{prompt}` is substituted; otherwise the prompt is appended as the last argument. Blank uses Ollama. |
| `ATLAS_OPTIMIZE_LOG` | unset | text | Append an original-to-optimized line to this file for every rewrite. Blank keeps no log. |
| `ATLAS_OPTIMIZE_MINLEN` | 12 | number | Prompts shorter than this many characters skip the optimizer before any model call. |
| `ATLAS_OPTIMIZE_TIMEOUT` | 25 | number | Give up and pass the original prompt through after this long. Keep it under the 120 s hook timeout in hooks.json. |
| `ATLAS_OPTIMIZE_TRIGGER` | opt:,optimize:,++ | opt:,optimize:,++, opt:,optimize:, opt:, optimize:, ++ | Comma-separated prompt prefixes that request optimization in trigger mode. |
| `ATLAS_OPTIMIZE_VERBOSE` | unset | on, off | Print a one-line banner on stderr each time the optimizer rewrites a prompt. |
| `ATLAS_PROMPT_JUDGE_CMD` | unset | shell command | Replaces the default judge for prompt-eval runs (scripts/atlas_prompt_judge.py:158). |
| `ATLAS_PROMPT_JUDGE_MODEL` | built-in default | model name | Judge model (scripts/atlas_prompt_judge.py:164). |
| `ATLAS_PROMPT_JUDGE_TIMEOUT` | built-in default | seconds | Judge call timeout (scripts/atlas_prompt_judge.py:214). |

## Dashboard

| Name | Default | Values | Effect |
|---|---|---|---|
| `ATLAS_DASHBOARD_DB` | $ATLAS_HOME/atlas.db | file path | Database the dashboard reads when it differs from the hook database (scripts/atlas_dashboard.py:69). |
| `ATLAS_DASHBOARD_PORT` | 7421 | port number | Loopback port the dashboard listens on (scripts/atlas_dashboard.py:48). |
| `ATLAS_DASH_HEAL_SEEN` | unset | os.pathsep list | Internal: scripts already exec'd into by the dashboard self-heal, breaks exec loops (scripts/atlas_dashboard.py:3264). |
| `ATLAS_RIG_PORT` | built-in default | port number | Port of the seat rig (scripts/atlas_rig.py:39). |
| `ATLAS_TERM_TUI_CMD` | built-in TUI | shell command | Test hook: overrides the dashboard terminal TUI command (scripts/atlas_dash_term.py:352). |
| `ATLAS_TUI_BRIDGE` | unset | 1 | Set by the dashboard terminal for the TUI it launches (scripts/atlas_dash_term.py:473). |

## Card and board

| Name | Default | Values | Effect |
|---|---|---|---|
| `ATLAS_ASCII` | off | 1 | Plain ASCII glyphs in the mod (mod/ui/marks.ts). |
| `ATLAS_CARD` | on | off | Starts with the card above the prompt hidden; `/atlas show` brings it back (mod/host/hooks.ts, omp/panel.ts). |
| `ATLAS_MOD` | on | off | The mod in Claude Code: off draws nothing (mod/host/hooks.ts, scripts/doctor_display_checks.py). |
| `ATLAS_GLYPHS` | auto | on, off | Pi: round buttons and icons from a Nerd Font; unset, on in Ghostty, kitty and WezTerm (pi/look.ts). |
| `ATLAS_PI_TOOLS`, `ATLAS_PI_THEME` | on | off | Pi: one line of pills for each request, the tuning of Pi's default theme (pi/README.md). |
| `ATLAS_PI_SETTINGS`, `ATLAS_PI_ASK` | on | off | Pi: the settings screen (`/atlas-settings`) and the question dialog (`atlas_ask`). |
| `ATLAS_PI_THINKING` | off | on | Pi: keeps the model's thinking in the conversation. |
| `ATLAS_PI_PROGRESS` | off | on | Pi: the plan in the progress bar of Ghostty and kitty (pi/working.ts). |
| `ATLAS_REDUCED_MOTION` | off | 1 | No spinner and no moving light in the panels (mod/ui/marks.ts). |
| `ATLAS_STATUSLINE_CONFIG` | ~/.atlas/statusline.json | file path | Statusline config file (scripts/atlas_statusline.py:205). |
| `ATLAS_THEME` | auto | light, dark, auto | Colours of the panels; unset, Pi and omp follow their own theme and Claude Code follows COLORFGBG (mod/host/feed.ts, omp/live-panel.ts, pi/header.ts). |

## omp

| Name | Default | Values | Effect |
|---|---|---|---|
| `ATLAS_ADVISOR_GATE` | on | on, off | Blocks stopping under omp while advisor items are open on the atlas board. `off` skips it. |
| `ATLAS_BRIDGE_HOOK_TIMEOUT_S` | 25 | number | Hard cap per bridged hook: the lower of this and the hook's own timeout. omp cuts a handler at 30 s. |
| `ATLAS_HOOK_BRIDGE` | on | on, off | The omp extension runs atlas's Claude hooks inside omp. `off` disables every bridged guardrail under omp. |
| `ATLAS_LEAN_SHELL` | on | on, off | omp routes bash commands through lean-ctx. Read at omp/shell-route.ts:94. |
| `ATLAS_PROC_STDIN` | unset | pipe name | Internal: stop-bridge child stdin channel (omp/proc.ts:39). |
| `ATLAS_PROC_STDOUT` | unset | pipe name | Internal: stop-bridge child stdout channel (omp/proc.ts:40). |
| `ATLAS_STATUSLINE` | on | off | usage statusline on omp (omp/index.ts:791) and Pi (pi/footer.ts). |
| `ATLAS_STOP_BRIDGE` | on | on, off | omp's session-end bridge records the finished session. Off disables only that bridge. Read at omp/stop-bridge.ts:397. |
| `ATLAS_STYLE` | on | on, off | omp injects the atlas output style into its prompt. Read at omp/style.ts:259. |
| `ATLAS_WORKER_MAX_TOKENS` | 32000 | number | Atlas workers have any larger max_tokens request lowered to this. It is never raised. |
| `ATLAS_WORKER_SCHEMA` | on | off | omp worker report schema check on task calls (omp/worker-report.ts:107). |

## Ingest and analytics

| Name | Default | Values | Effect |
|---|---|---|---|
| `ATLAS_ALLOW_TMP_INGEST` | unset | 1 | Allows ingesting sessions that live under a temp dir (hooks/ingest_session.py:78). |
| `ATLAS_ANALYTICS_ENDPOINT` | schema default | URL | Overrides the analytics endpoint (scripts/atlas_analytics.py:808). |
| `ATLAS_ANALYTICS_TEST` | unset | truthy | Test mode: analytics runs without sending (scripts/atlas_analytics.py:568). |
| `ATLAS_INGEST_DETACHED` | unset | 1 | Internal: marks the detached ingest child (hooks/ingest_session.py:31). |
| `ATLAS_INGEST_SYNC` | unset | 1 | Runs session-end ingest in the foreground (hooks/ingest_session.py:44). |
| `ATLAS_SOURCE_TRANSCRIPT` | unset | file path | Transcript to ingest instead of the hook payload's (hooks/ingest_session.py:82). |

## Session and doctor

| Name | Default | Values | Effect |
|---|---|---|---|
| `ATLAS_ANALYTICS` | on | on, off | On by default: whole-number counts of which Atlas skills, hooks and gates fire, summed per week and sent once a week. Never code, prompts, paths, names or IDs. DO_NOT_TRACK=1 or `atlas_analytics.py disable` also turn it off. Off stops all counting and sending at once. Any one of these opts out: this switch, the ATLAS_ANALYTICS=off environment variable, DO_NOT_TRACK=1, or `python3 atlas_analytics.py disable`. See what would be sent with `python3 atlas_analytics.py preview`; the schema is contracts/analytics-schema.json. Read at scripts/atlas_analytics.py. |
| `ATLAS_CHRONICLE` | on | on, off | Record what kind of work each session was, so atlas-doctor can mine patterns across sessions. |
| `ATLAS_CONNECTOR_WATCH` | on | on, off | Warn in-session when a connector call fails because its credentials are missing or stale, instead of reporting a permissions problem. |
| `ATLAS_DASHBOARD` | off | on, off | When on, each new session launches this dashboard if it is not already running. Off (the default) means the dashboard starts only when you run it yourself (`atlas_dashboard.py ensure` or `serve`). On launches it at every session start. Sessions in scratch or temp directories never start the shared dashboard either way. |
| `ATLAS_DOCS_REPAIR` | on | on, off | At session start, notice a project that has no docs/ tree. Off skips the check and its notice. Read at hooks/session_boot_core.py. |
| `ATLAS_DOCTOR_HOOK_TTL_MIN` | 30 | number | Minutes a healthy atlas-doctor result is trusted before the session-start hook runs it again. 0 reruns every time. Read at scripts/atlas_doctor.py:55; default HOOK_TTL_MIN_DEFAULT = 30. |
| `ATLAS_INGEST` | on | on, off | At session end, read the transcript into the telemetry database that feeds Overview, Activity and Health. Off leaves new sessions out of every page here. Under omp the stop bridge also checks the shell environment before it spawns the ingest. |
| `ATLAS_MEMORY_CAPTURE` | on | on, off | At session end, save durable lessons to ~/.atlas/memory/. Never creates skills or commands. |
| `ATLAS_SELFFIX` | 1 | on, off | Let the dashboard schedule its own self-fix runs. Only the exact value 0 disables it. Read at scripts/atlas_selffix.py:768. |
| `ATLAS_TODO` | on | on, off | Copy the session's todo list onto the atlas board. Off stops the copy. Read at hooks/session_boot_core.py. |

## Doctor and maintenance

| Name | Default | Values | Effect |
|---|---|---|---|
| `ATLAS_CONTRACT_LEARN` | on | off, 0, false, no | Contract-block lessons are learned (scripts/atlas_lessons.py:434). |
| `ATLAS_LOOP_CHECK_S` | 570 | seconds | How long the check of a loop may run before the loop counts it as broken (scripts/atlas_rounds.py). |
| `ATLAS_LEARN` | on | off, 0, false, no | The learning loop: failures that come back become rules, each tried against sessions without it and kept or dropped by the result (scripts/atlas_learn.py). Off also brings back the notes made from "I did not check" sentences and the cross-session contract reminders. |
| `ATLAS_OWNER_PROOF` | unset | set by the Pi adapter | The owner's click, signed for one order and one minute (pi/owner-proof.ts), so that scripts/atlas_learn.py and atlas_moves.py can tell it from an agent's shell. Not a setting. |
| `ATLAS_CREW_LEARN` | on | off, 0, false, no | Crew-run lessons are learned and fed back (scripts/atlas_lessons.py:65). |
| `ATLAS_DB_RETENTION_DAYS` | unset | days | Telemetry row retention; unset keeps rows (scripts/atlas_db.py:365). |
| `ATLAS_MAINT` | on | off disables | Session-start maintenance pass (hooks/session_boot_core.py). |
| `ATLAS_RUN_EVAL` | on | off, 0, false, no | Off stops scheduled run scoring, which is itself off until `atlas_run_eval.py schedule on` (scripts/atlas_run_eval.py `_switched_off`). |
| `ATLAS_QUALITY` | on | off, 0, false, no | Per-project quality measurements in .atlas/memory/quality.json (scripts/atlas_quality.py:78). |
| `ATLAS_PHASE_GATE` | on | off, 0, false, no | Phase gates: ledger capture, PreToolUse denies, mux spawn check, Stop rule x (hooks/phase_gate.py:53, hooks/completion_gate_core.py:875). Read at hook start, so set it before the session starts. |
| `ATLAS_RUN_RETENTION_DAYS` | 14 | days, or off-like value | Age after which run scratch under .atlas/.run is pruned (scripts/atlas_maint.py:56). |
| `ATLAS_SECURITY` | off | on-like value | Opt in to the security advisory feed (scripts/atlas_security.py:51). |
| `ATLAS_SECURITY_REFRESH_HOURS` | 12 | hours | Refresh interval of the security feed (scripts/atlas_security.py:768). |
| `ATLAS_UPDATE_CHECK` | on | off disables | Update check at session start and in atlas-doctor (hooks/session_boot_core.py, scripts/atlas_doctor.py:470). |

## Board

| Name | Default | Values | Effect |
|---|---|---|---|
| `ATLAS_NOTE_ARCHIVE_BYTES` | built-in cap | bytes | Note channel size at which old notes are archived (scripts/atlas_todo.py:1272). |
| `ATLAS_NOTE_MAX_BYTES` | built-in cap | bytes | Maximum size of one board note (scripts/atlas_todo.py:1066). |
| `ATLAS_OWNER_TOKEN` | unset | token string | Owner token a worker presents to mutate its board item; issued by mux at spawn (scripts/atlas_todo.py:2775, scripts/atlas_mux.py:1330). |

