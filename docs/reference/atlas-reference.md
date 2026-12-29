# Atlas reference

The full reference that used to live in the root README (moved 2026-10-14 when
the README became a short showcase). Section anchors are unchanged, so old
links to `README.md#<section>` resolve here as `docs/reference/atlas-reference.md#<section>`.

The skill, agent, hook and script counts and the hook table below are checked
against disk by `plugins/atlas/hooks/test_atlas_contract.py`
(`DocsTellTheTruthContract`). The current version is in
`plugins/atlas/.claude-plugin/plugin.json`.

## Contents

- [What Atlas does](#what-atlas-does)
- [Install and update](#install-and-update)
- [Use it in chat](#use-it-in-chat)
- [Scripting and CI (headless)](#scripting-and-ci-headless)
- [The operating contract](#the-operating-contract)
- [Skills](#skills)
- [Agents](#agents)
- [Hooks](#hooks)
- [Scripts](#scripts)
- [Connectors](#connectors)
- [Colony and orchestration](#colony-and-orchestration)
- [Colony mode (mux)](#colony-mode-mux)
- [Browser dashboard (Atlas Workboard)](#browser-dashboard-atlas-workboard)
- [Browser automation and testing](#browser-automation-and-testing)
- [omp parity](#omp-parity)
- [Docs as the single source of truth](#docs-as-the-single-source-of-truth)
- [Repository layout](#repository-layout)
- [Prerequisites and configuration](#prerequisites-and-configuration)
- [Troubleshooting](#troubleshooting)
- [License](#license)

## What Atlas does

![Atlas command center](../../img/command-center-hero.png)

| Axis | Stock agent | With Atlas |
|---|---|---|
| Claiming done | "This should work." | `completion_gate.py` blocks the Stop until real command output, a verified finding, drained todos, and current docs exist. |
| Big tasks | One long session with no plan | Named stages with one failable check each, worked in one main loop; independent slices run as a parallel team (`atlas-orchestrate`). |
| Verification | Written by the context that wrote the fix | A fresh, adversarial `atlas:verifier` re-checks against real evidence before the finding is recorded as `verified`. |
| Your prompt | Sent as typed | Optionally rewritten through a local model for a sharper task (`hooks/prompt_optimizer.py`; opt-in, see [Prerequisites](#prerequisites-and-configuration)). |
| Memory | Forgotten at session end | Durable lessons saved to `<project>/.atlas/memory/MEMORY.md` at Stop, reloaded at boot (`hooks/memory_capture.py`). |
| Docs | Drift silently | `docs/` is the source of truth; an inline watch and the completion gate refuse to let docs fall behind code. |
| Repeated mistakes | Re-made every session | Session telemetry is mined into findings you accept or skip, then re-measured against a baseline (`atlas-doctor`). |

## Install and update

![Atlas plugin marketplace tile](../../img/plugin-marketplace-tile.png)

**Claude Code.**

```bash
claude plugin marketplace add w159/tech-tools    # first time only
claude plugin marketplace update tech-tools      # refresh the catalog
claude plugin update atlas@tech-tools            # update the plugin
```

Restart the session after an update; hooks and `${CLAUDE_PLUGIN_ROOT}` resolve
at session start.

**omp.** Update the catalog first, upgrade second, then restart omp:

```bash
omp plugin marketplace update tech-tools         # catalog first
omp plugin upgrade atlas                         # then the plugin
omp plugin list                                  # confirm the installed version
```

Inside an omp session the equivalents are `/marketplace update tech-tools`,
`/marketplace upgrade atlas@tech-tools`, then `/reload-plugins`
(`omp://marketplace.md`). Claude Code and omp keep separate installs; update
both.

For the per-role model tiers of the generated omp agents, or to run the
extension from a source checkout, load it by directory:

```bash
omp --extension /absolute/path/to/tech-tools/plugins/atlas/omp
```

or add that path under `extensions:` in `~/.omp/agent/config.yml` (default
profile only; named profiles have their own config) and restart omp.

## Use it in chat

Atlas is driven from the chat prompt of Claude Code or omp. Type a skill name
followed by what you want, or just describe the work: 25 of the 27 skills
auto-trigger from their description. The two manual skills,
`/atlas:atlas-setup` and `/atlas:atlas-ship`, you invoke
yourself (Claude Code prefixes a plugin skill with the plugin name; omp takes
the bare `/atlas:atlas-setup` form). The output blocks below are illustrative
sketches, not captured runs; real answers are longer, but open with the
`**ATLAS** | <glyph> <phase> | <state>` status line the output style requires (a plain `ATLAS |` still passes the gate).

**Boot a project once.**

```text
/atlas-setup
```

```text
ATLAS | 🔍 research | claude-mem and context-mode found; scan done
Dependencies: ok     Hooks: active     docs/ SSOT: seeded
Next: atlas-orchestrate for multi-step work, or /atlas:atlas-setup menu
```

`/atlas:atlas-setup` verifies the two companion plugins, scaffolds `docs/` and
`.atlas/`, recommends tooling (asking before any install or write outside
`docs/` and `.claude/`), wires hooks, and handles connectors and repair.
Arguments: `[onboard | install | connectors | repair [--fix] | tour |
task description | menu [need]]`. `tour` is a one-time first-session
walkthrough.

**Not sure which skill to use?**

```text
/atlas-setup menu fix a flaky test
```

```text
ATLAS - what do you want to do?
  Fix & improve existing code
    atlas-debug     reproduce a failure, root-cause it, fix in place with proof
  ...
Best fit: atlas-debug - the actual cause must be found, not just the symptom.
```

**Build, fix, audit, ship** (same text in Claude Code and omp):

```text
atlas-orchestrate add CSV export to the reports page
atlas-debug login returns 500
atlas-audit
```

```text
ATLAS | 🔧 implement | CSV export: explorer mapped 4 files, implementer dispatched
ATLAS | ✅ verify | atlas:verifier re-ran the suite from a fresh context
ATLAS | 🏁 done | pytest output captured; finding recorded as verified
```

Skills hand off to each other in plain language: an audit finding is acted on
with `atlas-audit act`, finished work is committed with `atlas-ship commit-only` (local
only) or `atlas-ship` (commit and optionally push or open a PR).

**Run a big task as a colony.**

```text
atlas-orchestrate ship the rate limiter across API and cache
```

The lead splits the work into named workers that share one board. Watch it in
the [Workboard](#browser-dashboard-atlas-workboard); mux mode is on by default, so workers run through `atlas_mux.py spawn` (`ATLAS_MUX=off` disables it). Workers run as managed seats of the
agent runtime, which starts itself in the background on first use (OpenRig by
default; `ATLAS_SEAT_BACKEND=off` disables it, dashboard only, see
[mux mode](#colony-mode-mux) and `docs/architecture/atlas-colony.md`); with no
runtime, claude workers fall back to `claude --bg` background agents.

**Check the changes in a real browser.**

```text
smoke test the routes my branch touches
```

```text
| Route         | Status | Notes                                       |
| /broken.html  | Fail   | GET /api/metrics 404; renderChart undefined |
Remediation: run atlas-ux-test dogfood or atlas-debug with the failed routes as scope.
```

More browser prompts are in [Browser automation and testing](#browser-automation-and-testing).

**In omp**, the same prompts work after the extension is installed. To name a
skill explicitly, use the `/skill:` form, for example
`/skill:atlas-ux-test dogfood smoke current`.

Hit a wall? A blocked Stop, a denied first tool call, a missing connector:
see [Troubleshooting](#troubleshooting). Every guard has an off switch listed
under [Kill switches](#the-operating-contract).

## Scripting and CI (headless)

Atlas also runs non-interactively. This is for pipelines, not day-to-day use.

```bash
claude -p "atlas-audit" --output-format stream-json --verbose
omp -p "atlas-audit" --mode json
```

| Purpose | Claude Code | omp |
|---|---|---|
| Non-interactive run | `-p, --print` | `-p, --print` |
| Machine-readable output | `--output-format stream-json` (needs `--verbose`) | `--mode json` |
| Restrict tools | `--permission-mode <mode>`, `--allowedTools` | `--tools read,grep,glob` |
| Cap spend or time | `--max-budget-usd N` | `--max-time 10m` |
| Load a source checkout | `--plugin-dir <path>` | `-e, --extension <dir>` |
| No saved session | n/a | `--no-session` |

All flags are from `claude --help` and `omp --help`. Why `stream-json`: the Stop
gate adds a closing turn and `-p` prints only the last assistant message, so the
real answer appears only in the stream. First-tool-call denials by the recall
gate in headless runs are expected unless the claude-mem search tool is
allowed; `ATLAS_MANDATES=off` disables it for throwaway runs. omp prints MCP
connector warnings on stderr, so `omp -p ... > answer.md` captures only the
answer. For unattended browser smoke checks use `atlas-ux-test dogfood smoke
mode:pipeline`.

## The operating contract

Every non-trivial task moves through fixed stages. Hooks make the contract
executable rather than advisory.

```text
research -> theory -> test -> validate -> implement -> verify -> done
   |          |         |          |           |           |      |
 map the    form a   define a   check the    minimal    fresh,   evidence
 ground     plan     failing    plan vs      diff by    in-dep.  shown:
 (explorer)           check     reality      the lead   recheck  cmd + output
```

The visible surface of the contract (phases, status-line pattern, required todo
phases) lives in `plugins/atlas/contracts/operating-contract.json`. What the
hooks enforce, with the message you will see:

**Recall gate** (`hooks/recall_gate.py`, PreToolUse on every tool). Armed only
when claude-mem is enabled; main thread only (subagents are exempt). Until one
real claude-mem call happens in the session, every other first tool call is
denied. `TodoWrite` (omp `todo`) is exempt: it is neither denied nor does it
satisfy the gate.

```text
[atlas gate] REQUIRED once per session: your first tool call must be one
claude-mem recall for this project (<route>). Example search args: {"query":
"<prior work on this project>"} Every other tool call is denied until you make
it; then continue. ATLAS_MANDATES=off disables it.
```

**Dispatch tripwire** (`hooks/dispatch_tripwire.py`, PreToolUse + PostToolUse).
Denies, all lifted by `ATLAS_TRIPWIRE_HARD=off`:

- Main loop (default since 19.0.0): a dispatch of a role the main agent does itself needs a `WHY: parallel`,
  `context`, `check` or `asked` line; without it the dispatch is sent back once with the path of the method
  (`LOOP - do this work yourself in this conversation ...`). Edits, commands and reads have no limit.
- Inline-op threshold (`ATLAS_MODE=team` only): after 6 unsanctioned main-thread ops with no dispatch in
  between, the 7th is denied (`DENY - 6 inline ops since your last dispatch ...`).
  Writes to `docs/` and `.atlas/` do not count. A verification command does not
  count either: a test runner, linter or type check, and `atlas_test.py run` or
  `atlas_test.py select` (`atlas_scope.py:269`).
- Native-tool routing: exploration-only `cat`/`grep`/`ls`, and native Grep/Glob,
  are denied toward lean-ctx when it is reachable.
- Dispatch spec: an `atlas:*` dispatch missing any of `GOAL:`, `DELIVERABLE:`,
  `SUCCESS CRITERIA:`, `OUT OF SCOPE:`, `STOP CONDITIONS:`, or carrying more
  than one `GOAL:`.
- Also denied: a dispatch with no `name`, a dispatch that overrides `model`, a
  subagent dispatching another subagent, a dispatch missing the code-nav
  `TOOLS` block, and an `atlas:runner` dispatch without at most 7 numbered
  `STEPS`.
- Production-edit deny (`ATLAS_MODE=team` only): a main-thread `Write`/`Edit` of target code (anything
  outside `docs/` and `.atlas/`) in an orchestration-flagged session is routed
  to `atlas:implementer`. `.claude/settings.json` and `.claude/settings.local.json`
  at the project root are not target code (`atlas_scope.py:187`); the rest of
  `.claude/` is. URI-scheme writes (`agent://`, `xd://`) are never
  counted as edits.

`ATLAS_TRIPWIRE=off` disables the drift tiers (nudges); `ATLAS_TRIPWIRE_THRESHOLD`
(default 4) sets the nudge tier.

**Completion gate** (`hooks/completion_gate.py`, Stop). Twenty conditions,
(a) to (s) and (v). It engages only in a project with a `docs/` directory, stays silent
while a dispatch is in flight (a running subagent, or a tmux team of this session
with a member still running; `_team_in_flight`, `completion_gate_core.py:1078`; an
exited team, a team of another session and a record older than six hours do not
count), and prints one block message listing exactly
which conditions are unmet:

- (a) evidence saved under `.atlas/evidence/` during this run; nested dated folders (`.atlas/evidence/<date>-<slug>/...`) count
- (b) a finding with status `verified` in `.atlas/.run/findings.json`, stamped this run and backed by a hook-written record for this session and run: an `atlas:verifier` or `atlas:completeness-critic` dispatch row with `ts` at most `verified_at` + 1 s and a role matching `verified_by`, or a team or crew member record (verifier or completeness-critic role) whose name equals `stamped_by`; or a `reproduction` or `evidence` that matches a passing test-runner command of this session. The row and each command that ran are split on `;`, `&&` and `||` outside quotes, and each segment is compared with whitespace collapsed, leading `cd X &&` and env assignments stripped (`_canon_segments`, `hooks/completion_gate_core.py`), so a compound reproduction such as `fallow audit ...; cd plugins/atlas && env -u NO_COLOR bun test omp mod` credits when its `bun test omp mod` segment ran passing. Known limit: the pass status is the whole command's status, not one segment's. A bare `--by atlas:verifier` does not credit. Residual limits: an in-process verifier stamps as `lead`, so credit depends on the dispatch row; a lead can pair a real verifier dispatch with a self-stamped row; `ATLAS_WORKER_NAME` can be set from the process environment; an unreadable DB fails open with a stderr line
- (c) `docs/CHANGELOG.md` is non-empty when present (a project that never had it gets a stderr advisory, not a block; a present-but-empty file blocks)
- (d) `docs/ROADMAP.md`: same rule as (c)
- (e) root `README.md`: same rule as (c)
- (f) no docs drift: non-docs files written this run, but no `docs/` file changed
- (g) verification coverage: shipped implementer dispatches are covered by an
  `atlas:verifier` dispatch or a `verified` finding backed by an executed test run
- (h) `docs/ROADMAP.md` holds no items with status `done` (they belong in the CHANGELOG)
- (i) todo list drained
- (j) this run's git worktrees closed
- (k) a plan existed on some surface (TodoWrite, board items, or ledger line) before code shipped
- (l) dated artifacts touched this run use date-first names
- (m) unchecked change: code changed in the main thread outside `docs/` needs a green test the gate re-runs, or a
  subagent dispatch
- (n) status header: an orchestrating session's final reply starts with `**ATLAS** | <glyph> <phase> | <state>` (plain `ATLAS |` passes too; the header line is the first line, split on `\n` only, that is non-empty after stripping ASCII whitespace)
- (o) phased todo: when code shipped, the session's board items cover the `implement` and `verify` phases
- (p) colony channel: with two or more atlas workers dispatched, the board notes or IRC show use: a board note on this run's lead channel authored by a registered (or departed) member that is not a lead, or IRC/`SendMessage` traffic recorded for the run
- (q) unmerged worker branches: no `worker/*` branch holding commits that are not merged into the base, and no dirty worker worktree (`atlas_wt.py status`); merge with `atlas_wt.py merge <agent>`. Not limited to code-shipping runs; sidechains are exempt
- (y) close-out: a `done` header from a non-worker orchestrating session while `atlas_git.leftovers` lists an agent-made branch or worktree, or a branch this session made is not marked as the owner's or atlas's (`atlas_git.py mark <branch> --for user|atlas`). Run `atlas_git.py finish`; when it would be blocked by uncommitted tracked changes or a conflict, ask under `DECISION NEEDED:` and use another header. Off switch `ATLAS_WT_GATE=off`.
- (r) done claim: a final reply whose header phase is `done` while a dispatched subagent, workflow or teammate is still running
- (s) team launch (dispatch rules: a full matrix team, `spawn-team` without `--role`, is the default for 2 or more slices or any code change; with tmux on PATH the tripwire denies an in-process working-role dispatch and names that command, while explorer, planner, verifier, completeness-critic, docs-auditor, docs-curator and db-prober stay in-process Agent calls; `atlas_mux.py wait` ends with `progress: k/m seats reported, running: <names>` and the lead sends one status-header line with that tally per return): a run that ends with two or more in-process working-role `atlas:*` dispatches and no team or crew record blocks once; skipped without tmux, an advisory with `ATLAS_TEAM_GATE=off`
- (v) done claim contradicted by this turn's own tool results: `hooks/done_claim.py`, `ATLAS_DONE_CLAIM=auto|block|shadow|off` (see Environment variables). `BLOCKING_KINDS` is empty, so `auto` records findings and never blocks; `ATLAS_DONE_CLAIM=block` enforces

(a) to (i), (k) and (o) apply only when the run shipped non-docs code, so (c), (d), (e) and (h) (CHANGELOG, ROADMAP, README and stale ROADMAP items) are skipped on a run that shipped no code. (n), (o)
and (p) ask for presentation repairs, so each blocks at most once per session;
(a) to (m) and (q) re-block on every Stop until they hold. Fix the listed condition
(paste the test output, write the finding with
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_finding.py"`, dispatch the
verifier), then stop again.

**Docs drift watch** (`hooks/docs_drift_watch.py`, PostToolUse on Edit/Write)
warns when non-docs files change with no `docs/` update yet: the first drifting
edit warns, then every 5th, until a `docs/` change clears it.

**Kill switches.** Every guard is env-gated; set the switch in your shell or in
`~/.claude/settings.json` `env`. The full list of `ATLAS_*` variables is in
`plugins/atlas/references/env.md`:

| Env var | Off-switch effect |
|---|---|
| `ATLAS_GATE=off` | completion gate (Claude Code) and the bridged Stop-time delegation check (omp) |
| `ATLAS_GATE_HEADER=off` | completion-gate condition (n), status header |
| `ATLAS_GATE_PHASES=off` | completion-gate condition (o), phased todo |
| `ATLAS_GATE_COLONY=off` | completion-gate condition (p), colony channel |
| `ATLAS_TRIPWIRE_HARD=off` | tripwire denies: native grep/glob routing, inline-op threshold, spec/name/model denies, omp model-override deny |
| `ATLAS_TRIPWIRE=off` | tripwire drift tiers (nudges) |
| `ATLAS_MANDATES=off` | recall gate, "Recall first" boot line, ponytail nudge |
| `ATLAS_DASHBOARD=on` | SessionStart dashboard auto-start; default `off`, so the dashboard starts only when you run `atlas_dashboard.py ensure` or `serve` |
| `ATLAS_FALLOW=off` | fallow commit/push gate; the gate also skips itself when the fallow plugin's own `fallow-gate.sh` is enabled and installed (one audit per commit/push), and `ATLAS_FALLOW=force` runs it anyway |
| `ATLAS_MAINT=off` | SessionStart's detached daily upkeep (`scripts/atlas_maint.py`): DB retention, full run-kind backfill, `.atlas/.run` cleanup |
| `ATLAS_DB_RETENTION_DAYS=0` | DB retention; default 90 days of raw `messages`, `tool_calls`, `user_prompts`, `turn_scores`, `signals` rows (summary tables are kept). Upkeep runs VACUUM by itself when the freelist is at least 25,000 pages and at least 10% of the file; `--vacuum` still forces it, and a locked VACUUM is recorded as `vacuum_error` without failing upkeep. Force it with `python3 scripts/atlas_maint.py --force --vacuum` |
| `ATLAS_RUN_RETENTION_DAYS=0` | `.atlas/.run` cleanup; default 14 days for files in `logs/` and `inbox/` and for whole `crew/<id>/` dirs |

Knob precedence: a value saved from the dashboard lands in both `~/.atlas/settings.json` and
`~/.claude/settings.json`. Hooks apply the `~/.atlas` store over the inherited environment only when the
store's saved time is at least as new as `~/.claude/settings.json` (2 s tolerance), so a later hand edit of
`~/.claude/settings.json` wins over an older dashboard value (`scripts/atlas_env.py`, `apply_store_env`).

Statusline: `atlas_statusline.py install` and `atlas_doctor.py --fix` point `statusLine` at the stable launcher
`~/.atlas/bin/atlas_statusline_launch.py`, which runs the newest installed atlas's `scripts/atlas_statusline.py`,
so a plugin update no longer leaves the statusline on an old version folder.
| `ATLAS_INGEST=off` | session transcript ingest |
| `ATLAS_CHRONICLE=off` | chronicle facet capture |
| `ATLAS_MEMORY_CAPTURE=off` | memory capture |
| `ATLAS_CONNECTOR_WATCH=off` | stale connector credential detection |
| `ATLAS_TODO=off` | TodoWrite-to-board mirror |
| `ATLAS_ENGINE_ARM=off` | prompt-triggered orchestration arming |
| `ATLAS_DECISION=off` | model-based prompt-arm decision and scope routing (regex and keyword answers stay), and the model second opinion of the done-claim check |
| `ATLAS_DONE_CLAIM=auto\|block\|shadow\|off` | done-claim check at Stop (letter v), primary check `hooks/done_claim.py` (deterministic, offline, reads the reply and the transcript tail). Default `auto`: records findings (transcript finding kinds, the text-only prediction and the advisory `count_no_test_run` finding) as `decision.verify.block-would` and never blocks, because `BLOCKING_KINDS` is empty (no kind passes the tier rule, Amendment 1). `block` blocks once per turn on a transcript finding or a text-only claim, `shadow` records both, `off` disables. Blocking path on the 182-row corpus: 32 TP, 0 FP, 12 FN before round 5 (17.25.0), 0 TP, 0 FP, 44 FN after. Held-out (162 rows, 6 gold positives): default path 0 false blocks (Wilson upper 0.024); all kinds blocking would block 20 of 156 genuine claims (0.128, Wilson 0.085 to 0.190). Labels are model labels. Audit `docs/audits/2026-11-16_atlas-round5.md` |
| `ATLAS_DECISION_VERIFY=auto\|block\|shadow\|off` | legacy alias of `ATLAS_DONE_CLAIM`; the new knob wins when both are set. In block mode the decision model is an optional second opinion that can only clear a text-only block (observed result noul >= 0.8), recorded as `decision.verify.cleared` |
| `ATLAS_MUX` | unset = mux mode on (default); `ATLAS_MUX=off` disables it (claude workers as `claude --bg` background agents; panes via `ATLAS_COLONY_TRANSPORT`) |
| `ATLAS_COLONY_TRANSPORT` | `tmux` or `claude-bg` forces that transport (`herdr` was removed 2026-12-07); unset = tmux when installed, else `claude-bg` |
| `ATLAS_SEAT_BACKEND` | `rig` (OpenRig, default when Node 22/24 is present) or `off`; the agent runtime starts itself on first use (a spawn that finds it down launches it detached and runs on tmux that once), used by the dashboard only (see `docs/architecture/atlas-colony.md`) |
| `ATLAS_RIG_PORT` | OpenRig daemon port on 127.0.0.1 (default 7437; state under `$ATLAS_HOME/openrig/`) |
| `ATLAS_MAX_TEAM` | most workers one `atlas_mux.py spawn` team may start (default 6); a larger team is refused with a JSON error |
| `ATLAS_WAIT_KILL=1` | `atlas_mux.py wait` kills the team's tmux session when its timeout expires, same as `wait --kill-on-timeout` (default off; not applied to claude-bg teams) |
| `ATLAS_DECISION_PROTOCOL=auto\|ollama\|systemone` | wire protocol of the decision endpoint. `ollama`: stock Ollama `POST /api/chat` with a JSON-schema `format`, `stream: false`, temperature 0. `systemone`: the loopback System One shape `POST /v1/systemone`. Default `auto`: one `GET /api/tags` probe per endpoint (cached 10 minutes in `decision-proto.json` under `ATLAS_HOME`) picks `ollama` when it answers a model list, else `systemone` |
| `ATLAS_DECISION_MODEL` | decision model tag. Default `llama3.2:3b` for `ollama`, `nimble` for `systemone` |
| `ATLAS_DECISION_URL` | decision endpoint base (loopback unless `ATLAS_DECISION_ALLOW_REMOTE=1`); a pasted `/v1/systemone`, `/api/chat` or `/api/tags` suffix is stripped. Default `http://127.0.0.1:11434` |
| `ATLAS_DECISION_ALLOW_REMOTE=1` | lets `ATLAS_DECISION_URL` name a non-loopback host; otherwise a remote URL is refused and the regex result is kept (default off) |
| `ATLAS_WORKER_PROVIDER` | `claude` (default), `ollama` or `auto`: which provider launches crew and team workers; `auto` moves only the roles in `ATLAS_OLLAMA_AUTO_ROLES` (or with a role model), and only while Ollama is healthy |
| `ATLAS_OLLAMA_MODEL` | default Ollama model for every worker role (a worker with no model resolves to claude with fallback `no_model`) |
| `ATLAS_OLLAMA_ROLE_MODELS` | per-role Ollama models, `explorer=qwen3:8b,runner=qwen3:8b`; an explicit `verifier=` entry also lets pairing put the verifier on Ollama |
| `ATLAS_OLLAMA_AUTO_ROLES` | roles `auto` may move onto Ollama (default `explorer,docs-auditor`, the read-only haiku-tier roles); set but empty moves none; a role with an `ATLAS_OLLAMA_ROLE_MODELS` entry is eligible too |
| `ATLAS_OLLAMA_MIN_CTX` | smallest context window `/api/show` may report (default 32768); below it the worker falls back with `ctx_too_small`; a model without the `tools` capability falls back with `no_tools` |
| `ATLAS_OLLAMA_PROBE_TIMEOUT` | seconds the one-token `/v1/messages` health probe may take (default 30: the first request loads the model); a bad answer is `probe_failed` |
| `ATLAS_OLLAMA_RETRY_LIMIT` | `api_retry` events an Ollama worker may emit before it is relaunched once on Claude (default 3); the record shows `runtime_down`, `runtime_5xx` or `runtime_model_missing` |
| `ATLAS_OLLAMA_URL` | Ollama endpoint (default `http://127.0.0.1:11434`); for Ollama workers, loopback only unless `ATLAS_OLLAMA_ALLOW_REMOTE=1`. The prompt optimizer reads the same variable but refuses a non-loopback URL unless `ATLAS_DECISION_ALLOW_REMOTE=1` (see the decision rows above) |
| `ATLAS_OLLAMA_ALLOW_REMOTE=1` | lets an Ollama worker's `ATLAS_OLLAMA_URL` name a non-loopback host; otherwise fallback `remote_refused` (default off). Does not apply to the prompt optimizer |
| `ATLAS_OLLAMA_STRICT=1` | an unhealthy or unconfigured Ollama refuses the worker (exit 2) instead of falling back to claude (default off) |
| `ATLAS_ADVERSARIAL_PAIRING` | `on` (default) or `off`: cross-family verifier pairing in `spawn-team` (ollama implementers get claude verifiers; claude implementers may get a configured ollama verifier) |
| `ATLAS_NOTE_MAX_BYTES` | largest board note body (default 8192 bytes); a longer `report`, `wrapup` or `kickoff` note keeps its start and closing `exit` line and names the full copy saved under `.atlas/.run/board/reports/`; any other note kind is refused with `body_too_large` |
| `ATLAS_NOTE_ARCHIVE_BYTES` | size an owner's note file may reach before notes older than 14 days move to `board/archive` (default 2097152 bytes) |
| `ATLAS_CHECK_INSTALL_PARITY=1` | opt in to the two contract tests that compare the repo with the installed plugin cache (default off, so a suite run never depends on the install) |
| `ATLAS_LEARN` | `off` stops the learning loop (`scripts/atlas_learn.py`): no failure is counted, no rule is written or shown (default on; store `$ATLAS_HOME/learn/`). |
| `ATLAS_QUALITY` | `off` stops the run quality loop (`scripts/atlas_quality.py`): no per-prompt score, no test ratchet (rule t), no quality feed or terminal line (default on; store `.atlas/memory/quality.json`; see `docs/architecture/quality-loop.md`) |
| `ATLAS_PHASE_GATE` | `off` disables the phase gates (ledger capture, PreToolUse denies, mux spawn check, Stop rule x). Read at hook start from the launch environment, so set it before the session starts (default on; see `docs/architecture/phase-gates.md`) |
| `ATLAS_CREW_LEARN` | `off` stops the crew's lesson loop (`scripts/atlas_lessons.py`): no capture of failing check output, no lessons in worker prompts, no scoring (default on; store `.atlas/memory/lessons.json`) |
| `ATLAS_CREW_MAX_BLOCKS` | times a crew worker's Stop is refused (unread messages, failing `irc check`) before it is let go with the failure recorded (default 3; `atlas_crew.py` sets it from the plan's `max_blocks`; read by `hooks/crew_worker.py`) |
| `ATLAS_PROMPT_JUDGE_TIMEOUT` | seconds the prompt-judge subprocess (`atlas_prompt_judge.py`) may run (default 120; a non-integer value falls back to 120) |
| `ATLAS_SECURITY_REFRESH_HOURS` | hours before the cached security alerts are stale and a detached background refresh runs (default 12; needs `gh` on PATH; a non-number falls back to 12; `atlas_security.py`) |
| `ATLAS_SCRATCH_ROOTS` | test-only: `os.pathsep`-separated absolute paths that replace the default scratch roots of `atlas_scope.py`, so a suite run from a checkout under `/tmp` is not itself treated as scratch; set but empty means none (default unset: built-in roots plus `TMPDIR`, `TEMP`, `TMP`) |
| `ATLAS_IRC_CHANNEL` | channel the `atlas_irc.py` CLI posts to when no `--to` and no bus channel is set (default `#team`; the CLI also reads `ATLAS_IRC_DIR` and `ATLAS_IRC_NICK`) |
| `ATLAS_TEST_PYTHON` | interpreter `atlas_test.py` runs pytest with (default: the first of `<repo>/.venv/bin/python`, `sys.executable`, then `python3*` on PATH that has pytest; exit 2 when none) |
| omp only: `ATLAS_HOOK_BRIDGE`, `ATLAS_STOP_BRIDGE`, `ATLAS_LEAN_SHELL`, `ATLAS_ADVISOR_GATE`, `ATLAS_STYLE`, `ATLAS_NATIVE_POLICY` | see [omp parity](#omp-parity) |

**Related flags and miners.**

- `atlas_todo.py report --owner <name> [--file F]` is the worker hand-back (body from stdin by default): it needs a `STATUS: DONE|FAILED|BLOCKED` line (else `report_missing_status`) and appends the closing `exit` line `wait` reads. `atlas_mux.py wait` prints per-member progress to stderr every `--progress` seconds (default 60, `0` = off) and returns once every member has reported.
- `atlas_mux.py wait --kill-on-timeout` closes the team's tmux session when the wait times out (`ATLAS_WAIT_KILL=1` sets it for every wait).
- `atlas_todo.py notes-archive [--days N]` moves every owner's board notes older than N days (default 14) to `board/archive`; it also runs when a note file passes `ATLAS_NOTE_ARCHIVE_BYTES`.
- `atlas_doctor.py --redact-history [--apply]` runs the secret and NPI redactor over stored messages, prompts, tool calls, session logs and memory files. Without `--apply` it is a dry run that prints counts.
- The `gate_block_spike` miner in `atlas_doctor.py --mine` is alert only: when a gate's blocks in the last 24 hours exceed 1.5 times its daily average over the previous 14 days and reach 5, it records a finding for human review. It never edits gate configuration.

## Skills

Type the skill name or describe the work; every skill except the two manual
ones (`atlas-setup`, `atlas-ship`) auto-triggers from its
`description`. In chat either `atlas-debug login returns 500` or
`/atlas:atlas-debug login returns 500` works in Claude Code.
Source: `plugins/atlas/skills/`.

| Skill | When to use | Example invocation |
|---|---|---|
| `atlas-setup` | first bringing atlas online, setting up a workspace, a first-session tour, or fixing atlas (manual; `--fix`) | `/atlas:atlas-setup` |
| `atlas-orchestrate` | a task spans layers or the whole repo | `atlas-orchestrate ship the rate-limiter across API + cache` |
| `atlas-orchestrate` autopilot | a plan or fix executed end to end autonomously, stopping before any push, PR or merge | `atlas-orchestrate autopilot fix the flaky cart test` |
| `atlas-brainstorm` | a feature idea is vague and needs scoping before planning | `atlas-brainstorm add offline mode` |
| `atlas-plan` | requirements are settled and a plan is needed before execution | `atlas-plan split invoice storage out of the monolith` |
| `atlas-orchestrate` (feature flow) | implement or add a feature or build new functionality | `atlas-orchestrate add CSV export` |
| `atlas-debug` | the actual cause of a failure must be found and fixed | `atlas-debug login returns 500` |
| `atlas-refactor` | code works but is messy, or a change was just implemented and needs a behavior-preserving simplify pass before review or commit | `atlas-refactor extract the pricing rules into a module` (or `atlas-refactor` with no argument for the fresh diff) |
| `atlas-frontend component` | creating a progress modal, upload widget, job panel or other async component | `atlas-frontend component add a cancellable file uploader` |
| `atlas-frontend` | creating, reworking or polishing frontend UI | `atlas-frontend build the dashboard page` |
| `atlas-taste` | setting up or changing a project's design system (tokens, brand, icons, shared components), or checking UI consistency across screens | `atlas-taste init` or `atlas-taste check the taxonomy tables` |
| `atlas-setup` gitignore | starting a repo or hardening an existing .gitignore | `atlas-setup gitignore harden for node + terraform` |
| `atlas-handoff` | at a checkpoint before context fills, before a break, or handing work to another session | `/atlas:atlas-handoff` |
| `atlas-harden` | remediating or enforcing an endpoint setting at scale | `atlas-harden remediate unencrypted drives for RMM` |
| `atlas-audit act` | after an atlas-audit run, to act on a finding | `atlas-audit act` |
| `atlas-orchestrate` loop | something must run repeatedly, poll for status, iterate until done, or sweep a backlog | `atlas-orchestrate loop scan dependencies weekly until green` |
| `atlas-prompt` | you ask to rewrite, tighten or judge a prompt, or run `/atlas:atlas-prompt`; an independent judge model checks the rewrite kept every goal | `rewrite this prompt: make the search faster` |
| `atlas-readme` | a repo has no README or its README is stale | `atlas-readme` |
| `atlas-audit` plugin | a plugin is believed complete and needs a structural and content check | `atlas-audit plugin plugins/atlas` |
| `atlas-wiki` | architecture docs changed or wiki diagrams are stale or missing | `atlas-wiki` |
| `atlas-review` | reviewing a changeset before merge; not whole-codebase audits | `atlas-review PR #142` |
| `atlas-audit` | audit a repo, map its architecture before a refactor, or check atlas health | `atlas-audit` |
| `atlas-doctor` | telemetry has accumulated, atlas should self-improve, or before skill/hook/agent changes | `atlas-doctor` |
| `atlas-audit` db | reviewing a database before any schema or permission change | `atlas-audit db` |
| `atlas-compound` | a problem was solved and verified and a future engineer would repeat the mistake | `atlas-compound` |
| `atlas-brainstorm strategy` | starting a product, adding a strategy doc, or changing direction | `/atlas:atlas-brainstorm strategy` |
| `atlas-status` pulse | a product pulse, health snapshot, or usage and error summary | `atlas-status pulse 7d` |
| `atlas-brainstorm` sweep | new issues or feedback need sweeping and triage | `atlas-brainstorm sweep` |
| `atlas-bakeoff` | choosing an architecture, library or data-model shape | `atlas-bakeoff sqlite vs postgres for the queue` |
| `atlas-bakeoff verdict` | an opinion or second opinion on a technical choice | `atlas-bakeoff verdict should we switch ORMs` |
| `atlas-explain` | how something works, why something happens, or what a file or message means | `atlas-explain why the retry loop exists` |
| `atlas-prototype` | a question is cheaper to demonstrate than argue about | `atlas-prototype sketch the new nav` |
| `atlas-debug` optimize | a working system's metric should improve and the winning change is unknown | `atlas-debug optimize cut the prompt tokens 30%` |
| `atlas-brainstorm` sweep analyze | analyzing feedback, transcripts or tickets for pain points and requests | `atlas-brainstorm sweep analyze docs/feedback/2026-09.md` |
| `atlas-ship commit-only` | changed files are ready to commit locally | `atlas-ship commit-only` |
| `atlas-ship` | verified, gate-passing work is ready to commit and optionally push or open a PR | `atlas-ship` |
| `atlas-run-watch` | a long-running job, or an open PR's CI, needs watching (PR targets repair genuine failures) | `atlas-run-watch pr:142` |
| `atlas-run-watch` resolve-pr | a PR has open review comments to address | `atlas-run-watch resolve-pr #142` |
| `atlas-worktree` | isolating parallel implementer waves, spikes or bakeoffs | `atlas-worktree branch for the payment spike` |
| `atlas-frontend polish` | a surface needs spacing, transition or micro-interaction polish | `/atlas:atlas-frontend polish` |
| `atlas-ux-test` dogfood | changed flows must work end to end and small breakages should be fixed autonomously | `atlas-ux-test dogfood current` |
| `atlas-testing` xcode | building or testing an iOS or Xcode project; macOS only | `atlas-testing xcode current` |
| `atlas-testing` | adding tests, choosing a test strategy, or finding what testing is missing in any language | `atlas-testing src/payments gaps` |
| `atlas-ux-test` dogfood smoke | a quick check that changed routes still render | `atlas-ux-test dogfood smoke current` |
| `atlas-ux-test` | a full UI/UX test pass: persona testing, pre-release sweep, re-test after fixes | `atlas-ux-test the checkout flow` |
| `atlas-plan` proof | sharing a plan, spec or draft for review or acting on its comments | `atlas-plan proof docs/plans/x.md` |
| `atlas-status announce` | after a merged PR, completed plan, or recorded lesson; announce what changed | `atlas-status announce the audit feature` |
| `atlas-status` | a stakeholder status rollup for a plan or feature, each claim marked verified or assumed | `atlas-status the billing migration` |
| `atlas-security` | open GitHub Dependabot, code-scanning or secret-scanning alerts need triage into one grouped fix | `atlas-security` |
| `atlas-status` tui | watching or attaching to running colony workers in the terminal Command Center (manual) | `/atlas:atlas-status tui` |
| `atlas-orchestrate` crew | a spec or plan.json splits into independent files to build in parallel, one tmux worker per file (manual) | `/atlas:atlas-orchestrate crew --spec SPEC.md --files 'pkg/*.py'` |

## Agents

Role subagents the orchestrator dispatches (`atlas:*`). Read-only agents cannot
edit code; fresh agents start without the leader's assumptions. Source:
`plugins/atlas/agents/`.

| Agent | Mode | Use when |
|---|---|---|
| `atlas:explorer` | read-only, fresh | a task needs to know where something lives or how code connects before it is changed |
| `atlas:planner` | fork | a task spans several stages or layers and needs an ordered, verifiable plan |
| `atlas:implementer` | writes | a single, clearly specified code change is ready to be made and verified |
| `atlas:verifier` | read-only, fresh | a finding or fix must be checked before it is recorded as verified |
| `atlas:completeness-critic` | fork, read-only | work is about to be declared done and its completeness needs an independent check |
| `atlas:docs-curator` | writes `docs/` only | a shipped change needs docs updated or the structure repaired |
| `atlas:docs-auditor` | read-only | checking whether docs and project structure still match the code |
| `atlas:runner` | writes, haiku/low (mechanical tier) | a task is fully specified as at most 7 exact numbered STEPS on at most 5 named files; returns a fixed `STEPS:` report |
| `atlas:db-prober` | read-only | a task needs live-database facts; one `MODE:` per dispatch: `inventory`, `privileges`, `naming` or `probe` |
| `atlas:ui-runtime-tester` | read-only | a UI change needs confirming in a running app rather than by reading code |
| `atlas:test-engineer` | writes tests | a bounded slice needs tests authored and run: seeded-fault proof per new test, suite run, mutation killed/survived reported; never weakens assertions or edits production code |

## Hooks

Wired in `plugins/atlas/hooks/hooks.json`: 22 hook programs / 31 bindings.
The file holds 16 commands; three are `event_dispatch.py`, which runs 16 hook bindings
in-process, so the bindings are the 13 other commands plus those 16. They fire
on 10 lifecycle events (SessionStart, UserPromptSubmit, PreToolUse, PostToolUse,
PostToolUseFailure, Stop, SubagentStart, SubagentStop, SessionEnd, PreCompact). All are
stdlib Python. Most fail open on internal errors; `dispatch_tripwire.py`,
`recall_gate.py`, `completion_gate.py`, `worker_report_gate.py` and
`fallow_gate.py` deny or block on purpose.

| Program | Event(s) | Effect | Off switch |
|---|---|---|---|
| `session_boot.py` | SessionStart | Loads contract, memory, board carry-over, tool routing; claude-mem "Recall first" line; starts the dashboard and prints its URL only when `ATLAS_DASHBOARD=on`. | `ATLAS_DASHBOARD` (default `off`; dashboard part) |
| `scripts/atlas_doctor.py --hook` | SessionStart | Rollback guard: warns on downgrade, forked marketplace, or missing hooks/assets. | n/a |
| `prompt_optimizer.py` | UserPromptSubmit | Optional model-rewritten prompt; arms orchestration on engineering prompts. | `ATLAS_ENGINE_ARM=off`, decision part `ATLAS_DECISION=off` |
| `event_dispatch.py` | PreToolUse, PostToolUse | One process per tool event: runs recall_gate, bash_advisor, git_guard, edit_read_nudge and dispatch_tripwire (Pre), and todo_capture, docs_drift_watch, delegation_prewarn, edit_read_nudge, dispatch_tripwire and the connector watch (Post) in-process, each under its own time slice; a failing hook never stops the next. `fallow_gate.py` and `format_after_edit.py` stay separate. | n/a (each hosted hook keeps its own switch) |
| `recall_gate.py` | PreToolUse (all) | claude-mem recall gate (see message above). | `ATLAS_MANDATES=off` |
| `bash_advisor.py` | PreToolUse (Bash) | Warns on catastrophic commands; one ponytail-before-commit nudge per session. Advisory only. | n/a |
| `git_guard.py` | PreToolUse (Bash, Write, Agent, Task, mcp__*) | Keeps commits and pushes off protected branches while other branches are in use, and caps local branches and linked worktrees. A commit, push, merge or PR that needs the owner is denied (never a permission prompt) and passes once the session transcript shows the owner answered the lead's question about it, or told it to, within 30 minutes (`hooks/owner_answer.py`). Seats, and sessions that give no transcript, stay denied. Policy: `.atlas/git-policy.json`. | `ATLAS_GIT_GUARD=off` |
| `edit_read_nudge.py` | PreToolUse (Edit) + PostToolUse (Read, ctx_read) | Nudges when an edit targets a file read only through `ctx_read`. | n/a |
| `team_lease_guard.py` | PreToolUse (Edit, Write, MultiEdit, NotebookEdit, Bash, ctx tools) | In a seat of a tmux team that shares the lead's checkout: denies a write to a file a peer is editing, and git commands that discard unsaved work; inert in the lead, crew workers and worktree teams. | `ATLAS_ISOLATION=worktree` |
| `standards_nudge.py` | PreToolUse (Edit, Write, MultiEdit, NotebookEdit, ctx_patch) | Injects the `## Rule` section of a `docs/standards/*.md` whose `applies_to:` glob matches the edited file, once per session per agent; never denies. | n/a (no `docs/standards/`: no-op) |
| `fallow_gate.py` | PreToolUse (Bash) | On `git commit`/`git push`, runs `fallow audit`; denies on `verdict: fail`. Fail-open when the CLI is absent. | `ATLAS_FALLOW=off` |
| `dispatch_tripwire.py` | PreToolUse + PostToolUse + PostToolUseFailure + SubagentStart | Denies covered in [the operating contract](#the-operating-contract); mirrors dispatch state. | `ATLAS_TRIPWIRE_HARD=off`, `ATLAS_TRIPWIRE=off` |
| `todo_capture.py` | PostToolUse (TodoWrite, TaskCreate, TaskUpdate, Agent, Task, Bash) | Mirrors every plan into `<project>/.atlas/.run/todos.json`. | `ATLAS_TODO=off` |
| `phase_gate.py` | UserPromptSubmit, PreToolUse, PostToolUse, PostToolUseFailure | Signed phase ledger: owner grants and waivers, red and green capture, below-phase denies (`phase_gate_pre.py`). | `ATLAS_PHASE_GATE=off` |
| `format_after_edit.py` | PostToolUse (Edit/Write) | Auto-formats the edited file (ruff format then black for Python; prettier for JS/TS/JSON/CSS; gofmt; rustfmt). | n/a |
| `docs_drift_watch.py` | PostToolUse (Edit/Write) | Inline docs-drift warning. | `ATLAS_GATE=off` |
| `delegation_prewarn.py` | PostToolUse (Edit/Write) | Once per session, warns that an inline code edit will trip gate condition (m). | `ATLAS_GATE=off` |
| `connector_credential_watch.py` | PostToolUse, PostToolUseFailure (connector tools) | On the first 401/403 from a known connector, says to restart the server instead of sweeping endpoints. | `ATLAS_CONNECTOR_WATCH=off` |
| `completion_gate.py` | Stop | Definition-of-done gate, conditions (a)-(s), (v), (w), (x) and (y) (a `done` header while `atlas_git.leftovers` is not empty; fix: `atlas_git.py finish`) (a tmux team of this session still running with no live `atlas_mux wait`). | `ATLAS_GATE=off` (plus `ATLAS_GATE_HEADER`, `ATLAS_GATE_PHASES`, `ATLAS_GATE_COLONY`, `ATLAS_WT_GATE` and `ATLAS_TEAM_GATE` for single conditions) |
| `stop_tail.py` | Stop | Runs `ingest_session.py`, `chronicle_facet.py`, `memory_capture.py` and `nudge.py` in one interpreter. | n/a (each hosted hook keeps its own switch) |
| `ingest_session.py` | SubagentStop, SessionEnd, PreCompact (and Stop via `stop_tail.py`) | Mirrors the transcript into the observability DB. | `ATLAS_INGEST=off` |
| `worker_report_gate.py` | SubagentStop, PostToolUse (SubagentHandback) | Blocks an `atlas:*` subagent whose final message is not the fixed report container (`contracts/worker-protocol.json`); once per agent, fail-open. | n/a |
| `chronicle_facet.py` | Stop (via `stop_tail.py`) | One facets row per session plus friction event mirror. | `ATLAS_CHRONICLE=off` |
| `memory_capture.py` | Stop (via `stop_tail.py`) | Writes durable lessons to `<project>/.atlas/memory/MEMORY.md` (`~/.atlas/memory/` holds cross-project lessons only). | `ATLAS_MEMORY_CAPTURE=off` |
| `nudge.py` | Stop (via `stop_tail.py`) | Throttled self-improvement nudge; silent when memory capture already wrote. | n/a |

Also in `hooks/` but not bound: `docs_drift.py` (library for the gate's drift
condition), `prompt_decision.py` (model-answer band for the prompt rewriter),
`worker_inbox.py` (library the tripwire uses to deliver dashboard-queued
messages to a worker), and `validate-readonly-query.sh` (helper).

## Learning loop

`plugins/atlas/scripts/atlas_learn.py` turns failures that come back into one-line rules, tries each in half of the
sessions and keeps or drops it. Commands: `status`, `keep`, `pause`, `drop`, `resume`, `undo`, `propose`, `ask`,
`suggest`, `trust`, `reset`, `on|off checks|along|correct|buttons`; all but `status` and `ask` are the owner's and refused
to an agent. `atlas_habits.py` works out what Atlas does differently in a project (its checks, files that change together,
commands that cannot run here); `atlas_moves.py` keeps what the owner does with Pi's quick buttons. Off:
`ATLAS_LEARN=off`. Design: `docs/architecture/learning-loop.md`.

## Lesson trials

Atlas tests whether each captured lesson helps before it keeps injecting it
(`plugins/atlas/scripts/atlas_trials.py`, no model call). What you see:

- One boot line: `atlas trials: 2 proven, 5 on trial (3 held out this session), 1 retired, 4 pinned`.
- The boot shows the lessons that fit in one capped slot of 900 chars (`ATLAS_TRIALS_SLOT_CHARS`;
  17.x had 380 and showed one lesson). In 17.x that slot always held the first entry. With trials it goes to one
  pinned correction picked by session id (so corrections rotate), then proven lessons,
  then lessons on trial assigned on, each in a per-session order. Retired and held-out
  lessons never get it. Only a lesson that was shown is credited as shown; one assigned
  on but cut by the cap sits in neither arm for that session.
  Cost: with trials on, the session start text is up to about 520 chars longer (about 130 tokens);
  the boot total limit grows by the same 520 and nothing else gets it. With `ATLAS_TRIALS=off`,
  in a worker seat or without a session id the boot text is the 17.x text.

The four states:

- `trial`: shown to a random half of sessions. Each counted session credits its
  outcome to the half that had the lesson (on) and the half that did not (off).
- `proven`: the on half is better than the off half with high confidence. It is
  shown to every session except a 10 percent holdout, which keeps checking it.
  It returns to `trial` if the evidence weakens.
- `retired`: harmful, or no measured lift after the run cap. Never injected.

What 18.1.0 changed:

- Capture: a worker seat's brief or prompt (a `SCOPE: <class>/<effort>` line, two of the GOAL, DELIVERABLE and SUCCESS CRITERIA labels, or `ATLAS_WORKER_NAME` set) is no longer read as a user correction, and `memory_capture` extracts nothing under `ATLAS_WORKER_NAME`. A sentence fragment (a body that starts with a list marker, a number marker or a bold label) is not captured, and `sync` retires one already in the ledger with reason "fragment"; a hand pin is kept.
- Scope: an entry labeled with another project's name is neither shown nor trialed at boot. The label must equal the project directory name, so an entry labeled with an old worktree or renamed directory name is hidden.
- `atlas_trials.py unpin <id>` moves a pinned lesson back to `trial` with fresh arms and refuses a lesson that is not pinned. `retire <id> --reason` works on a pinned lesson.
- Outcome per kind: an assumption lesson is clean when the session has no assumption admission, a correction lesson when it has no user correction; other kinds keep the clean flag. A gate block or red test no longer charges assumption or correction lessons.
- `pinned`: a user correction, or a lesson you pinned. Never trialed, never
  retired by the engine. One pinned lesson takes the slot per session, rotating.

What counts (`hooks/ingest_session.py`, `trial_outcome`), judged at SessionEnd
of the lead session, from signals atlas already records:

- Counted: the session did real work. At least one prompt changed a code file
  (`code` in a `.atlas/memory/quality.json` row, which skips docs-only edits)
  or the run has at least one dispatch row. An uncounted session credits nothing.
- Clean: counted, and every one of these holds: no completion-gate block in any
  prompt (`blocks` is 0 and the test ratchet did not fire), no prompt ended on a
  failing test run (`final_red`), and the session recorded no `user_correction`
  and no `assumption_admission` signal. Anything else is a counted, not clean run.
- Credit is idempotent per session id. Worker seats, crew workers and subagents
  never credit.

Seats: a worker seat boots with every lesson and no trials line, because a seat
does not receive its lead's full session id. Seats are not part of any trial.

CLI (`python3 scripts/atlas_trials.py [--root R] <command>`):

- `status [--json]`: counts per state.
- `explain ID`: counters, `p_better` and history of one lesson.
- `pin ID`, `retire ID --reason TEXT`, `revive ID`: manual control. Revive
  resets the counters.
- `credit --session S --clean|--dirty`: credit a session by hand.

Env vars (full table in `references/env.md`): `ATLAS_TRIALS=off` turns the
engine off and every lesson is injected as before; `ATLAS_TRIALS_HOLDOUT`,
`ATLAS_TRIALS_SLOT_CHARS`, `ATLAS_TRIALS_MIN_RUNS`, `ATLAS_TRIALS_MAX_RUNS`, `ATLAS_TRIALS_RETIRE_AT` and
`ATLAS_TRIALS_DEMOTE_BELOW` tune the thresholds. The ledger is written under an
exclusive lock (`.atlas/memory/trials.lock`).

It never edits gates, never writes skills, commands or agents, and never
retires a user correction. It writes only `.atlas/memory/trials.json`, its lock file and
`.atlas/.run/trials/`. Any engine error falls back to injecting every lesson.

## Scripts

Source: `plugins/atlas/scripts/`: 102 non-test Python scripts (counted as `*.py`
excluding `test_*.py` and the `_test_isolation.py` helper); unit tests sit beside
them. The table lists the main entry points, not every module.

| Script | Purpose |
|---|---|
| `atlas_db.py` | Observability store: the SQLite SSOT for run health. |
| `atlas_phase.py` | Phase ledger library and CLI (`status`, `record-plan`, `advance`, `record-theory`, `record-stages`, `name-check`, `record-validate`, `reclass`); the header displays the ledger phase and cannot move it. See `docs/architecture/phase-gates.md`. |
| `atlas_provider.py` | Worker provider selection: claude or a local Ollama model (per-role models, health check with a 30 s cache, fallback reasons, cross-family verifier pairing); `doctor` and `resolve` print the result. |
| `atlas_settings.py` | Plugin settings: `show` prints each decision-model, Ollama and analytics option with its effective value and source (environment, dashboard setting, plugin setting, default); `decision-status` probes the decision endpoint. |
| `session_ingest.py` | Mirrors session transcripts into the DB (omp workers ingest as lead sidechains). |
| `omp_transcript.py` | Converts an omp session file to the Claude transcript shape for the bridge. |
| `omp_runstate.py` | Writes the omp run/dispatch/edit state Claude hooks would have written. |
| `atlas_roadmap.py` | `reconcile [--dry-run] [--json]`: moves done ROADMAP items (the Stop gate's (h) letter) into a dated docs/CHANGELOG.md entry; idempotent. |
| `atlas_doctor.py` | Rollback repair (`--fix`, `--hook`), self-improvement miners (`--mine`, `--list-findings`, `--set-status`, `--baseline`, `--remeasure`), `--json`, `--status`. |
| `atlas_claude_settings.py` | `check` and `ensure [--dry-run]` for the global Claude Code settings Atlas expects (`contracts/claude-global-settings.json`): denied tools and the `disable*` flags. `ensure` merges, backs up first, and keeps every other key. |
| `atlas_maint.py` | Daily upkeep, spawned detached from SessionStart: DB retention and full run-kind backfill, `.atlas/.run` cleanup (`.atlas/.run/logs` capped at 50 MB, oldest first, files from the last 24 hours kept; non-project roots refused), automatic VACUUM past the freelist threshold, and verdict `unmeasurable` for improvements with no verdict and no metric or baseline older than 30 days (`--dry-run`, `--vacuum`, `--force`). |
| `atlas_memory.py` | File-backed memory store. |
| `atlas_todo.py` | The board and per-worker notes: `list`, `set`, `add`, `scaffold`, `claim`, `complete`, `status`, `remove`, `carry`, `counts`, `note`, `notes`. |
| `atlas_finding.py` | Appends verdict rows to `.atlas/.run/findings.json` (the verifier's write path). |
| `atlas_dashboard.py` | Local dashboard daemon: `status`, `serve`, `ensure`, `stop`, `url`, `launch`; UI at `http://127.0.0.1:7421/` (the bare URL answers 401: open the launch URL that `launch` prints). |
| `atlas_dash_work.py` | Dashboard v2 routes: the todo board (`/api/v2/todos`). |
| `atlas_dash_irc.py` | Dashboard v2 routes: IRC board notes (`/api/v2/irc`). |
| `atlas_dash_insights.py` | Dashboard v2 routes: overview, health, activity, improve, prefs. |
| `atlas_control.py` | Dashboard control plane: behavior knobs, ecosystem inventory, connector writes (allowlisted keys only). |
| `atlas_lease.py` | File leases of a tmux team that shares the lead's checkout: who holds which file, and when it moves on (used by `spawn-team`, `reap`, `atlas_mux.py lease` and `hooks/team_lease_guard.py`) |
| `atlas_mux.py` | Colony workers, on by default (`ATLAS_MUX=off` disables); tmux teams (fallback claude-bg), `ATLAS_COLONY_TRANSPORT=tmux|claude-bg` (see [below](#colony-mode-mux)). |
| `atlas_rounds.py` | Loops by goal and by time (`/atlas-loop`): starts, checks, counts, pauses, resumes and ends them; `show` prints the one of a session. |
| `atlas_launch.py` | Starts one agent session as a detached tmux window; used by the dashboard and `atlas_mux`. |
| `atlas_context_optimizer.py` | Disables unused skills/agents to cut token cost. |
| `atlas_packs.py` | Resolves Compound Packs declared in `.claude/atlas.local.md`. |
| `atlas_hook_guard.py` | Shared Stop-hook loop guard. |
| `sweep_state.py` | Single-writer engine for `atlas-brainstorm sweep` state. |
| `tool_routing.py` | Stack signals and the tool-routing boot lines. |
| `asset_audit.py` | The context-cost lens of `atlas-audit`. |
| `build_hub.py` | Builds the knowledge-graph hub for an audit run. |
| `discover_capabilities.py` | Read-only inventory of installed skills, agents, and tools. |
| `install_hooks.py` | Installs the hooks into a `settings.json` (outside a plugin install). |
| `lint_skill_names.py` | Asserts the `atlas-` skill prefix and slug validity. |
| `lint_docs_names.py` | Docs naming conformance: date-first names and `.atlas` records. |

In chat, ask for the doctor with `atlas-doctor` or repair with `/atlas:atlas-setup
repair`; run the scripts directly from a shell or CI. Inside a session
`${CLAUDE_PLUGIN_ROOT}/scripts/...` resolves to the same files; the omp
extension sets `CLAUDE_PLUGIN_ROOT` itself.

**Side effects to expect.** Running either harness in a directory creates
`.atlas/` there (atlas run state; see [Docs as the single source of
truth](#docs-as-the-single-source-of-truth)) and `/atlas:atlas-setup` may write
`.claude/atlas.local.md`.
Add these to `.gitignore` in real projects.

## Connectors

Thirteen optional MCP servers in `plugins/armada/.mcp.json`, shipped by the
armada plugin (ten Node bundles under `plugins/armada/mcp/<name>/server.mjs`,
plus CrowdStrike Falcon launched with `uv`). Atlas and armada must be installed
together for connectors. Each stays disabled until its `userConfig` credentials
exist (54 config keys across the thirteen, set with `/plugin config` on armada;
the loaders also fall back to values saved under atlas, and
`~/.config/atlas/atlas.env` still works); nothing is networked otherwise. MCP
tools are named `mcp__plugin_armada_<vendor>__*`. Status tool:
`<vendor>_status` (ConnectWise: `cw_status`); run it first when a call 401s.
In chat, `/atlas:atlas-setup connectors` walks you through setup.

| Connector | Covers | Enable with (userConfig keys) | Status tool |
|---|---|---|---|
| Auvik | Network monitoring | `auvik_username`, `auvik_api_key` (+ `auvik_region`) | `auvik_status` |
| ConnectWise Manage | PSA / ticketing | `cw_manage_company_id`, `cw_manage_public_key`, `cw_manage_private_key` (+ client id, base URL) | `cw_status` |
| NinjaOne | RMM, patching, scripts | `ninjaone_client_id`, `ninjaone_client_secret` | `ninjaone_status` |
| Kaseya Spanning | Backup (M365/GWS/Salesforce) | `spanning_admin_email`, `spanning_api_token` | `spanning_status` |
| CIPP | Microsoft 365 multi-tenant | `cipp_base_url` + API key, or client-id/secret | `cipp_status` |
| KnowBe4 | Security-awareness data | `knowbe4_api_key` | `knowbe4_status` |
| Vanta | GRC / compliance | `vanta_client_id`, `vanta_client_secret` | `vanta_status` |
| Paylocity | HR / payroll | `paylocity_client_id`, `paylocity_client_secret` (+ `paylocity_company_id`) | `paylocity_status` |
| PAN-OS | Palo Alto firewall / Panorama | `panos_host`, `panos_api_key` (+ username/password for keygen, `panos_target`) | `panos_status` |
| SonicWall | SonicOS 7 firewall | `sonicwall_host`, `sonicwall_username`, `sonicwall_password` (+ `sonicwall_port`) | `sonicwall_status` |
| CrowdStrike Falcon | Endpoint, identity, SIEM, SOAR, SaaS posture | `falcon_client_id`, `falcon_client_secret` (+ `falcon_base_url`, `falcon_member_cid`) | `falcon_status` |

Connector source lives in `mcp_servers/` (the vendor projects, a `_shared/`
helper, and `mcp-gateway`, an Entra-ID remote gateway not declared in
`.mcp.json`); `falcon` is vendored at `plugins/armada/mcp/falcon`.

## Colony and orchestration

![Atlas architecture](../../img/architecture-section-header.png)

One lead orchestrator, named sibling workers, one shared board. Every dispatch
is named: in Claude Code the dispatch tripwire names an unnamed `atlas:*`
dispatch itself (convention `<role>-<slice>`, e.g. `auth-explorer`; `ATLAS_AUTONAME=off`
turns the miss into a deny); in omp each `task`
item takes a unique CamelCase `name` (<=32 chars). The name is the sibling
address: a worker reaches a sibling with `write agent://<Name>` in omp
(`SendMessage` by roster name in Claude Code). Workers report to the lead,
never to the user, and never dispatch other subagents.

Every `atlas:*` dispatch prompt must contain `GOAL:`, `DELIVERABLE:`, `SUCCESS
CRITERIA:`, `OUT OF SCOPE:`, and `STOP CONDITIONS:` (exactly one GOAL); the full
spec shape lives in
`plugins/atlas/skills/atlas-orchestrate/references/subagent-kit.md`. Parallel
in-process writers of the same files get `isolation: "worktree"`. A tmux team shares the lead's
checkout (`ATLAS_ISOLATION=auto|shared|worktree`, default `auto`): with 2 or more editing members
(`implementer`, `test-engineer`, `docs-curator`) `spawn-team` writes a lease table,
`.atlas/.run/teams/leases/<team>.json` (`scripts/atlas_lease.py`), seeded from per-member `PATHS:`
lines, and the hook `team_lease_guard.py` enforces it. The first member to edit a file holds it; a
peer gets it once the holder finished or left the file alone for 10 s
(`atlas_mux.py lease --team T [--path P --wait S]` lists or waits); git commands that discard
unsaved work are refused in a seat. A `worktree` cell always wins, `ATLAS_ISOLATION=worktree` gives
each editor its own worktree and branch, and a `--sequential` team needs no leases. For worktree
teams `atlas_mux.py reap` merges each worker branch into the lead's current branch one at a time,
removes a merged worker's worktree and branch, and on a conflict aborts that merge, keeps the branch
and worktree, and reports the files (`worktrees_merged`, `worktrees_conflicted`,
`worktrees_skipped`). Measured in
[2026-12-29_shared-checkout-teams.md](../audits/2026-12-29_shared-checkout-teams.md) with
`tools/atlas-lab/team_share/`.

You normally never touch the board by hand; say `atlas-orchestrate ship X
across API and cache` and the workers use these commands automatically. The
board (`<project>/.atlas/.run/todos.json`; per-worker notes at
`.atlas/.run/board/<owner>.jsonl`) is claim-before-work state:

```bash
TODO="${CLAUDE_PLUGIN_ROOT}/scripts/atlas_todo.py"
python3 "$TODO" list                                   # read the board
python3 "$TODO" claim --id <id> --owner AlphaDocs      # claim an item before working
python3 "$TODO" complete --id <id> --evidence "pytest -k csv: 12 passed"
python3 "$TODO" note --owner AlphaDocs --to lead "API slice staged in worktree"
python3 "$TODO" notes --to lead                        # read what siblings left
```

Item ids come from `list` or `add` output. `atlas_todo.py` has no `--help`
(`--help` answers `unknown_command`, and `add --help` would create an item whose
text is `--help`); pass `--root` or set `ATLAS_PROJECT_ROOT` to pick the board.
CLI statuses are `pending`, `in_progress` and `completed`. Claude Code mirrors
every `TodoWrite` into the board; omp mirrors its `todo` tool through the
extension; under omp, messages between siblings are also appended to the board
notes (omp-only, fails open). Never edit `todos.json` or `board/*.jsonl`
directly.

Dispatched agents run on the model and effort pinned in their agent
definitions; override per dispatch only with a stated reason. Fork-mode
dispatches (`atlas:planner`, `atlas:completeness-critic`, `atlas:docs-curator`)
inherit session history; fresh dispatches (`atlas:verifier`, `atlas:explorer`)
start empty so verification stays independent.

## Colony mode (mux)

On by default (`export ATLAS_MUX=off` disables it; `scripts/atlas_mux.py:586`). Ask the lead in chat to
run the colony. claude-bg is the default transport for claude workers: the
worker runs as a supervised native background dispatch (`claude --bg --name
<worker> --agent atlas:<role>`; status via `claude agents --json`, kill via
`claude stop`), not in a pane. Panes are opt-in: `ATLAS_COLONY_TRANSPORT=tmux`
forces tmux (session `atlas-<run>`, one window per worker). omp workers always
run as tmux windows (the herdr transport was removed on 2026-12-07).
up, else tmux. The in-process colony stays the default otherwise. Every worker pane carries `ATLAS_PROJECT_ROOT`, `ATLAS_WORKER_NAME`
and the lead's 21 `ATLAS_*`/profile env switches (`FORWARDED_ENV` in
`scripts/atlas_mux.py`, now also `ATLAS_LEAD_NAME`, `ATLAS_CHANNEL` and
`ATLAS_LEAD_AGENT` for the claude-bg native SendMessage wake) as `env K=V`
pins in the pane command, so a worker honors the lead's kill switches. Spawn
manually only to debug:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_mux.py" spawn \
  --run fix-500 --harness omp --name AlphaFix --agent implementer \
  --prompt-file .atlas/.run/alpha-fix.md --root "$PWD"
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_mux.py" status --run fix-500
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_mux.py" kill --run fix-500    # idempotent
```

Watch the teams on the dashboard's Fleet lens and Colony view; with the tmux transport, `tmux attach -t
atlas-fix-500`. `--harness {claude,omp}`; `--agent` is the atlas role;
`--prompt-file` is the worker's brief; `--root` defaults to
`ATLAS_PROJECT_ROOT` or cwd. Tier enforcement: `spawn` refuses (ok:false, exit
2, before any pane call) when the role's definition yields no usable model; the
only override is `--model M` paired with `--effort E` (claude) or `--thinking
T` (omp). Optional env: `ATLAS_MUX_OMP_CONFIG` (config.yml path for `@role`
alias resolution) and `ATLAS_MUX_OMP_EXTENSION` (pin the worker's extension).
Each worker is identified by `ATLAS_WORKER_NAME`; its output and the exact
harness argv are posted to the board notes (`atlas_todo.py notes --to lead`).

## Colony: herdr and Tailscale (removed)

The herdr colony (vendored herdr-web-ui, `atlas_herdr.py`, `atlas_remote.py`, the `/atlas/**` gateway, the Tailscale front and their env knobs) was removed on 2026-12-07. Workers run as tmux teams; the dashboard Colony view shows the board, channels and team rows. See [docs/architecture/atlas-colony.md](../architecture/atlas-colony.md).


## Browser dashboard (Atlas Workboard)

![Overview page](../../img/readme-workboard-overview.png)

One shared, loopback-only web dashboard serves every concurrent coding-agent
terminal: a stdlib Python daemon with a static single-page UI (no build step,
`.atlas/.run/` (todo board, board notes, findings) and the seat roster. It never
spawns agents. The herdr front door and its tailnet remote access were removed
on 2026-12-07. Workboard v2 (the
single-page UI, `/api/v2`, SSE, the token guard) ships in atlas 10.0.1; older
installs answer 404 on `/api/v2/*`.

**Start.** The SessionStart hook runs `atlas_dashboard.py ensure` and adds one
line to the boot context (the bare URL and the command that prints the launch URL; the token itself never enters the context), then you open the launch URL once:

```text
dashboard: http://127.0.0.1:7421/ (ready) - launch URL (carries the owner token, never paste it anywhere): python3 ".../atlas_dashboard.py" launch
```

The bare URL answers `401 launch_required`. `atlas_dashboard.py launch` (also `url`, and the `url` field of `ensure`) prints `http://127.0.0.1:7421/?launch=<token>`; the daemon trades it for an `HttpOnly; SameSite=Strict` cookie and redirects to `/`.

Manual control (from a shell; `${CLAUDE_PLUGIN_ROOT}` resolves inside a session):

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_dashboard.py" ensure   # start if needed, print JSON
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_dashboard.py" url      # print the URL (exit 1 if the port is closed)
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_dashboard.py" status   # JSON snapshot
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_dashboard.py" stop
```

`serve [--port N] [--host H] [--foreground] [--allow-remote]` runs the server
directly; a non-loopback `--host` is refused without `--allow-remote`.
Environment: `ATLAS_DASHBOARD_PORT` (default `7421`), `ATLAS_DASHBOARD=on`
(opt in to auto-start at session start; default `off`), `ATLAS_DASHBOARD_DB` (default `~/.atlas/atlas.db`),
`ATLAS_HOME` (state directory; point it elsewhere for an isolated instance).

**Eight pages**, hash-routed (`#/<page>`), with a project switcher that scopes
every page (Agents is one page with three lenses):

| Group | Page | What you do there |
|---|---|---|
| Observe | Overview | KPIs, the "Needs attention" inbox, activity trend, recent runs |
| Observe | Activity | Group, filter and search events; live tail; saved views |
| Observe | Health | Subsystem cards (hooks, gates, dispatch, colony, daemon, telemetry DB, connectors, memory, doctor), silent-failure table |
| Operate | Agents | Three lenses. **Fleet**: agents with state and team rows (the herdr prompt box and inspector were removed on 2026-12-07). **Board**: the durable todo board (add, claim, edit, change status, reorder, remove). **Channel** (the IRC): what agents and you said to each other, per `<folder>@<branch>` channel and per-lead subchannel; send to the channel or one member |
| Operate | Colony | The board, channels and team rows; Send records a message on the board. The framed herdr UI was removed on 2026-12-07 |
| Improve | Self-improvement | Observe, mine, propose, apply, remeasure; doctor findings with Mark fixed, Dismiss, Won't fix, Remeasure |
| Configure | Projects | Pin, mute or hide projects |
| Configure | Settings | Theme, density, default project, polling interval, noise filters, behavior knobs, ecosystem toggles, connector credentials |

![Health page](../../img/readme-workboard-health.png)

![Self-improvement page](../../img/readme-workboard-improve.png)

Keyboard: `Ctrl/Cmd+K` command palette, `/` focus search, `g` then `o a l h c n w i
p s ,` jumps to a page (`c` Colony, `n` Channel, `w` Board), `?` lists shortcuts. Theme (dark, light, system) and
density persist in `~/.atlas/dashboard-prefs.json`.

![Command palette](../../img/readme-workboard-palette.png)

**Live updates.** The topbar shows `Live` while `GET /api/v2/stream` (Server-Sent
Events) is connected. Every 5 seconds the server re-reads five topics, `herd`,
`todos`, `irc`, `health` and `improve`, and emits a topic only when its content
hash changed, plus a `tick` and a 15 second heartbeat. If the stream drops the
client polls every 8 seconds and the topbar says `Polling every 8s`.

**Security model.** Every route passes a request guard in this order:

| # | Check | Failure |
|---|---|---|
| 1 | `Host` must be `127.0.0.1:<port>` or `localhost:<port>` | `403 bad_host` |
| 2 | POST and PUT need `Content-Type: application/json` | `415 unsupported_media_type` |
| 3 | A present `Origin` must be the same loopback origin | `403 bad_origin` |
| 4 | Mutations, `/api/v2/stream` and sensitive GETs (IRC, transcripts) need `X-Atlas-Token` | `401 bad_token` |

The token is `secrets.token_urlsafe(32)`, regenerated at every daemon start and
written to an owner-only (0600) file, `dashboard-<port>.token`, under `~/.atlas`
(`$ATLAS_HOME` when set); the daemon exits 1 before listening if it cannot write
that file. `GET /` is served only to a caller that holds the token (`?launch=`
URL, cookie or `X-Atlas-Token` header), and the token appears in the page as
`<meta name="atlas-token">` only then. The stream takes a single-use `?ticket=`,
not `?token=`. No CORS headers are sent, bodies are capped at 4 MiB, and other
read-only GETs are unauthenticated, so keep the loopback default. External
scripts do not scrape `GET /`: they read the token file, then send
`X-Atlas-Token` and the JSON content type on every mutation. The scorecard probe reads the same file.


Sending to an agent from IRC records a queued board note that the worker reads on its next tool call (hook inbox). Typing into a live pane was removed on 2026-12-07 with herdr.

Full references: [docs/architecture/atlas-workboard.md](../architecture/atlas-workboard.md) (product
overview, agent states, typing guard, onboarding) and
[dashboard-api.md](../../plugins/atlas/skills/atlas-orchestrate/references/dashboard-api.md)
(routes, guard, SSE, pages, keyboard shortcuts).

## Browser automation and testing

Atlas can put a real browser in front of your running app and report what it
actually did: did the route render, was the console clean, did the network
calls succeed. Three skills cover this, from a quick smoke check up to a full
persona sweep. All browser work is done by the read-only `atlas:ui-runtime-tester`
agent through the browser surface your harness exposes, never inline and never
through an ad hoc Playwright install.

Prompts to type in Claude Code or omp:

```text
smoke test the routes my branch touches
atlas-ux-test dogfood smoke PR 482 --port 5173
dogfood this change and fix what breaks, --fix-budget 3
atlas-ux-test users=6 coverage=smoke
run a full UI pass before release, users=12 coverage=full seed=42
```

In omp the explicit form is `/skill:atlas-ux-test dogfood smoke current`.

**Options at a glance**

| Skill | Scope | Fixes code? | Arguments | Evidence |
|---|---|---|---|---|
| `atlas-ux-test` dogfood smoke | Routes touched by the current diff or PR | No: marks Fail and hands off | PR number, branch, `current`, or `--port PORT`; `mode:pipeline` for unattended runs (claims a free port, starts and stops the server, never prompts) | Pass/Fail/Skip table per route, console and network lines, screenshots under `.atlas/evidence/<date>-<slug>/`, one `findings.json` entry per failed route |
| `atlas-ux-test` dogfood | User flows touched by the current diff or PR | Yes, bounded: only via `atlas:implementer`, each fix confirmed by a fresh `atlas:verifier`; never auto-commits | PR number, branch or `current`, `--port PORT`, `--fix-budget N` (default 2 attempts per scenario); stops on an empty diff | Scenario matrix (Pass, Fixed, Skipped, Blocked), regression tests, report at `docs/audits/atlas-dogfood-<branch-slug>-<date>/report.md` |
| `atlas-ux-test` | The whole app, multi-persona | No: detects and reports | `users` (6/12/24 or an integer, default 12), `coverage=smoke\|standard\|full` (default standard), `profile=valid\|mixed` (default mixed), `speed=fast\|thorough` (default fast), `seed`; browser walk only in `standard` and `full` | Screenshots per mutating step, severity ratings, three gates, verdict under `docs/claude_testers/run-<date>/` |

Which one: smoke-check a change with `atlas-ux-test dogfood smoke`; smoke-check then fix
with `atlas-ux-test dogfood smoke`, then `atlas-ux-test dogfood` using the failed routes as
scope; a full pre-release UX pass with `atlas-ux-test` (do not combine it with
the others in one run); one known bug with `atlas-debug`. In manual mode you
run the dev server yourself; if none is running the skill stops and prints how
to start it. Every run ends with each route marked Pass, Fail or Skip, or a
preflight blocker saying what would clear it.

**The tester agent.** `atlas:ui-runtime-tester` (Claude: `model: sonnet`,
`effort: low`, write/edit/dispatch tools removed) is also dispatched by
`atlas-frontend` and `atlas-orchestrate` waves. The omp copy
(`plugins/atlas/omp/agents/ui-runtime-tester.md`, generated by
`omp/gen-agents.ts`) uses `thinkingLevel: low` and spawns nothing.

**Browser surface.** Atlas ships no browser server of its own; the browser
comes from your harness or MCP configuration: the Claude_Preview MCP or
`webapp-testing` skill named in the tester's method, the `browser-use` MCP
(`browser_use` is listed in `contracts/mcp-servers.json` so transcript tooling
splits its device name correctly), or omp's own `browser` tool. `atlas-ux-test`
personas drive real Chrome through the `browser-harness` CLI. If the harness
exposes no browser at all, the skill reports a preflight blocker instead of
faking the check.

**Troubleshooting the browser.**

- `browser-use` calls time out: run `browser-use --doctor`; Chrome's
  remote-debugging approval may not be granted.
- omp `browser` says the relay's extension never connected: run `omp
  browser-relay install` and check the extension badge shows `on`.
- No browser tool at all: configure one (for example a Playwright MCP server in
  your harness) or accept the preflight blocker.
- A passing smoke check can still say a visual state is `[unverified]` when
  the tester did not inspect the rendered page; that is the tester reporting
  what it did not check.

## omp parity

Atlas runs on both harnesses through `plugins/atlas/omp/` (load instructions in
[Install](#install-and-update); contracts shared with the Python hooks live in
`plugins/atlas/contracts/`). Status detail and verification dates:
[docs/architecture/atlas-harness-parity.md](../architecture/atlas-harness-parity.md). Runtime notes:
`plugins/atlas/omp/README.md`.

**Works in omp** (rules shared with the Claude Code hooks):

| Capability | Switch |
|---|---|
| Native grep/glob denied toward reachable lean-ctx; exploration-only `bash` denied toward it; every `bash` routed through `lean-ctx -c` | `ATLAS_TRIPWIRE_HARD=off`, `ATLAS_LEAN_SHELL=off` |
| Recall gate, "Recall first" boot line, ponytail-before-commit nudge | `ATLAS_MANDATES=off` |
| Output style plus an omp-only lead addendum, rendered once per session | `ATLAS_STYLE=off` |
| Hook bridge runs the Claude hooks from `hooks.json`; at `session_stop` the definition-of-done gate, ingest, chronicle, memory capture and nudge run (at most 3 consecutive gate blocks) | `ATLAS_HOOK_BRIDGE=off`, `ATLAS_STOP_BRIDGE=off`, `ATLAS_GATE=off` |
| Dispatch tripwire through the bridge, plus a model-override deny on `before_subagent_spawn` | `ATLAS_TRIPWIRE_HARD=off` |
| Advisor board gate: advisor `concern`/`blocker` notes become board items and block stop up to 3 times | `ATLAS_ADVISOR_GATE=off` |
| Worker output-token cap (default 32000, never raised) | `ATLAS_WORKER_MAX_TOKENS` |
| `todo`-to-board mirror, so omp workers have claimable items | n/a |
| Every `write agent://<Name>` also appended to `.atlas/.run/board/<sender>.jsonl` (omp-only, fails open) | n/a |

**Differs or not yet verified live:**

| Item | Detail |
|---|---|
| Marketplace install is Claude-dialect | Generated `omp/agents/` (model tiers) are used only when the `omp/` directory is loaded as an extension; otherwise `agents/*.md` run model-less. |
| Mux workers (tmux panes or claude-bg) | omp reports each as a main session; `ATLAS_WORKER_NAME` is the leaf marker. |
| Memory capture | Runs in omp; its durable-write path has not been observed live. |
| Inline-op, production-edit, and dispatch-spec denies | Tested against the real hook through the bridge; not yet observed in a live omp session. |
| Mixed `task` batches | The run-state fallback logs one row per batch (first agent only), so it undercounts. |
| Agent tool-state directories | omp exempts them from the shell-edit count; Claude Code's condition (m) still counts them. |
| `session_shutdown` budget | omp allows handlers 2 s; a slow transcript conversion skips that shutdown's ingest (the Stop-time ingest still ran). |

13 generated omp agents live in `plugins/atlas/omp/agents/` (regenerate with
`bun plugins/atlas/omp/gen-agents.ts`; never edit generated copies). Per-role
model tiers resolve through `modelRoles.atlas-worker` / `modelRoles.atlas-verifier`
in `~/.omp/agent/config.yml`.

## Docs as the single source of truth

![Atlas docs and wiki](../../img/docs-wiki-header.png)

`docs/` is canonical: `atlas-setup` scaffolds it, `atlas:docs-curator` keeps it
current after every ship, `atlas:docs-auditor` flags drift, `atlas-wiki`
regenerates `docs/wiki/` from `docs/architecture/`, and the completion gate
(condition f) refuses to close when source changed and `docs/` did not. `.atlas/`
holds atlas's internal state (`.atlas/evidence/`, `.atlas/audits/`,
`.atlas/findings/`, `.atlas/decisions/`, `.atlas/departments/`,
`.atlas/graphify/`, ephemeral `.atlas/.run/`). Atlas's own development docs sit
in this repo's `docs/` (CHANGELOG, ROADMAP, architecture, standards, lessons,
plans, plus [atlas-workboard.md](../architecture/atlas-workboard.md) for the dashboard and
[atlas-harness-parity.md](../architecture/atlas-harness-parity.md) for the omp matrix).

## Repository layout

```text
tech-tools/
|- .claude-plugin/           # marketplace.json catalog (tech-tools)
|- README.md, AGENTS.md, CONTRIBUTING.md
|- img/                      # repo imagery
|- docs/                     # canonical documentation (SSOT); see docs/architecture/README.md
|- plugins/
|  |- atlas/                 # the plugin
|  |  |- .claude-plugin/     # plugin.json (userConfig: `atlas_mod_sound` plus 8 decision, Ollama and analytics keys mapped to ATLAS_* by scripts/atlas_env.py; connector keys live in armada)
|  |  |- (no .mcp.json or mcp/: the 11 connectors ship in plugins/armada/)
|  |  |- package.json        # omp.extensions entry
|  |  |- skills/             # 27 skills
|  |  |- agents/             # 11 agents
|  |  |- hooks/              # 22 hook programs / 31 bindings (21 in hooks/; atlas_doctor.py, the 22nd, is in scripts/), incl. event_dispatch.py, helpers, hooks.json, tests
|  |  |- scripts/            # 102 non-test Python scripts + tests; dashboard_ui/ holds the Workboard v2 static assets
|  |  |- contracts/          # shared JSON contracts (Python hooks + omp modules)
|  |  |- omp/                # omp extension package incl. generated agents/
|  |  |- output-styles/      # atlas-orchestrator
|  |  |- references/         # supporting reference docs
|  |  \- CHANGELOG.md
|  |- armada/                # optional org-deployment plugin
|  |- programmer/            # optional Pragmatic Programmer auditor
|  |- _standards/            # shared authoring standards
|  \- _templates/            # agent/command templates
|- skills/                   # 12 standalone skills not tied to one plugin
|- mcp_servers/              # connector source (11 vendor projects + _shared + mcp-gateway)
|- mcp_node/                 # Node client libraries the servers depend on
|- fallow-baselines/         # fallow audit baselines (dead-code/health/dupes)
|- test-mcp-tools.mjs        # connector boot gate
\- pyrightconfig.json
```

## Prerequisites and configuration

- **Python 3** for the hook programs and the `scripts/` tooling; stdlib only,
  no third-party imports. **Bun** only to run the omp tests or regenerate omp
  agents. **uv** only for the Falcon connector. **tmux** only for [mux
  mux mode](#colony-mode-mux)) when you pick `ATLAS_COLONY_TRANSPORT=tmux`.
  The herdr and herdr-web-ui requirements were removed on 2026-12-07.
- **claude-mem** and **context-mode** companion plugins: `atlas-setup` detects
  them and offers to install. The recall gate is armed only when claude-mem is
  enabled; without it the gate stays silent instead of denying.
- **Prompt model decision is optional and local.** The ambiguous band of
  engineering-prompt arming can call a local System One model at
  `http://127.0.0.1:11434`, tag `nimble`, 4 s timeout
  (`hooks/prompt_decision.py`). Timeout, low confidence, or `ATLAS_DECISION=off`
  keep the regex answer.
- **Turn scoring was removed (2026-12-07)**: no prompt or reply text leaves the machine for scoring.
- **Connector credentials are optional per server** (see
  [Connectors](#connectors)). Set them as the armada plugin's `userConfig` values (57
  keys); each server receives them as `CFG_*` env vars (mapped in
  `plugins/armada/.mcp.json`) and also reads a plugin-root `.env` via
  `ATLAS_ENV_FILE`. Nothing is committed.
- **Dashboard** binds loopback only (`127.0.0.1:7421`, port via
  `ATLAS_DASHBOARD_PORT`) unless `--allow-remote` is passed; see [Workboard](#browser-dashboard-atlas-workboard).

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Every first tool call is denied with `[atlas gate] REQUIRED once per session: ...` | Recall gate is armed (claude-mem enabled), no claude-mem call this session yet. | Make one claude-mem recall (e.g. a search of prior work). To disable: `ATLAS_MANDATES=off`. |
| `DENY - 6 inline ops since your last dispatch...` | Tripwire under `ATLAS_MODE=team`: the orchestrator is doing too much inline work. | Dispatch `atlas:implementer` (edits) or `atlas:explorer` (investigation); `docs/` and `.atlas/` writes don't count. `ATLAS_TRIPWIRE_HARD=off` to lift. |
| Stop blocked listing `(a)`, `(f)`, ... | Completion gate found unmet conditions. | Fix the listed ones: capture evidence to `.atlas/evidence/`, write a verified finding via `scripts/atlas_finding.py`, update `docs/CHANGELOG.md`, drain todos. For (n)/(o)/(p) fix the presentation once. `ATLAS_GATE=off` disables. |
| Dashboard call returns `403 bad_host`, `403 bad_origin`, `415 unsupported_media_type` or `401 bad_token` | The 10.0.1 request guard rejected a script or proxied call. | Use `http://127.0.0.1:<port>/` or `localhost`; read the token from `~/.atlas/dashboard-<port>.token`; send `X-Atlas-Token` and `Content-Type: application/json` on every mutation. |
| Browser shows `401 launch_required` at `http://127.0.0.1:<port>/` | The bare URL is not served to anonymous callers. | Open the URL printed by `atlas_dashboard.py launch`. |
| `/api/v2/*` answers 404 | Older atlas install serving the legacy dashboard. | Update both harnesses ([Install and update](#install-and-update)) and restart. |
| Connector tool 401s / credential watch fires | Stale or missing credentials for that server. | Re-set the server's `userConfig` keys, then restart the session. |
| Atlas workers still run old paths (`atlas_todo.py` unresolved) after `omp plugin upgrade` | Long-lived omp process kept the pre-upgrade `CLAUDE_PLUGIN_ROOT`. | Restart omp; the extension re-resolves the plugin root at load. |
| Doctor warns on downgrade or forked marketplace | Installed plugin version is lower than the marketplace, or the marketplace points at a fork. | `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_doctor.py" --fix`, then `claude plugin marketplace update tech-tools`. |
| `atlas_mux.py spawn` exits 2 with `ok:false`, "tier enforcement: no model for role '<role>' ..." | Role definition yields no model tier. | Pass `--model M` together with `--effort E` (claude) or `--thinking T` (omp); check the agent file exists in the right dir. |
| Dashboard Colony page shows no teams | No tmux team is running, or the seat backend is down. | Start a team with `atlas_mux.py spawn-team`; see [mux mode](#colony-mode-mux). The herdr server, `atlas_herdr.py` and `ATLAS_COLONY` were removed on 2026-12-07. |
| Hooks never fire | `hooks.json` not loaded (bare-skill install rather than a plugin install). | Install as a plugin, or run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/install_hooks.py"`. |
| `fallow audit` blocks `git commit`/`git push` | Fallow gate returned `verdict: fail` for findings newer than the saved baselines in `fallow-baselines/`. | Fix the finding, or skip once with `ATLAS_FALLOW=off`. |
| `atlas-ux-test dogfood smoke` reports a preflight blocker | The dev server is down, or the harness exposes no browser surface. | Start the dev server (manual mode prints the command), or configure a browser tool; see the browser troubleshooting list above. |

## License

Apache-2.0. Author: [w159](https://github.com/w159). Repository:
[github.com/w159/tech-tools](https://github.com/w159/tech-tools).
