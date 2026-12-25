# Atlas

Atlas is a Claude Code plugin that runs coding work under a written operating
contract. One main agent does the work in one conversation, and a verifier from the same
model family in a fresh context re-checks it (its claim-evidence rule is measured in
[2026-11-15_atlas-verifier-seeded-eval.md](../../docs/audits/2026-11-15_atlas-verifier-seeded-eval.md)),
and a Stop hook blocks a "done" claim while no evidence file or independently
verified finding exists, or while the claim contradicts this turn's own tool
results. Independent slices of work run as tmux workers outside your
session, so your context window holds their reports instead of raw output.

|            |                                                                                                                      |
| ---------- | -------------------------------------------------------------------------------------------------------------------- |
| Version    | see `.claude-plugin/plugin.json` (single source)                                                                    |
| License    | Apache-2.0                                                                                                           |
| Ships      | 27 skills, 11 agents, 21 hook programs / 30 bindings, 11 JSON contracts                                              |
| Harnesses  | Claude Code (native), Codex (skills, hooks, and workers), omp (extension package)                                    |
| Runtime    | Python 3 standard library for hooks and scripts; TypeScript for the mod and the omp extension; tmux for worker teams |
| Connectors | None. The 11 vendor MCP connectors moved to the `armada` plugin in 16.0.0                                            |

## Contents

- [What Atlas does](#what-atlas-does)
- [Quick start](#quick-start)
- [How a run works](#how-a-run-works)
- [The operating contract](#the-operating-contract)
- [Adversarial verification](#adversarial-verification)
- [Context offload to tmux workers](#context-offload-to-tmux-workers)
- [Decision models](#decision-models)
- [Long-term memory (Hindsight)](#long-term-memory-hindsight)
- [Local models (Ollama)](#local-models-ollama)
- [Skills](#skills)
- [Agents](#agents)
- [Hooks](#hooks)
- [Command Center, statusline and in-terminal mod](#command-center-statusline-and-in-terminal-mod)
- [Pi, omp and codex](#pi-omp-and-codex)
- [Self-improvement and telemetry](#self-improvement-and-telemetry)
- [Telemetry](#telemetry)
- [Security and data handling](#security-and-data-handling)
- [Configuration](#configuration)
- [Troubleshooting](#troubleshooting)
- [Layout](#layout)
- [Release notes and license](#release-notes-and-license)

## What Atlas does

Atlas is built on four ideas. Hooks and scripts check parts of each one, as
stated in the table; none of them judges the quality of the work.

| Pillar                   | What it means in practice                                                                                                                         | Enforced by                                                                                                   |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| Operating contract       | The contract asks for research, document, implement, verify, report and a phase header on every reply. The Stop gate checks that the markers, a plan and an evidence file exist; it does not judge their quality. | `references/operating-contract.md`, `contracts/operating-contract.json`, `hooks/completion_gate.py`           |
| Adversarial verification | Gate (b) credits a verified finding only when a hook-written record backs it for this session and run: an `atlas:verifier` or `atlas:completeness-critic` dispatch row at about the time of the stamp (role matching `verified_by`), or a team or crew member record of that role whose name equals `stamped_by`; or a test-runner command that matches a passing command of this session exactly. A bare `--by atlas:verifier` does not credit. Limits: an in-process verifier still stamps as `lead`, a lead can pair a real verifier dispatch with a self-stamped row, `ATLAS_WORKER_NAME` can be set from the process environment, and an unreadable DB fails open. The verifier is the same model family (Sonnet) in a fresh context with no write tools; its claim-evidence rule is measured, see Adversarial verification below. | `agents/verifier.md`, `scripts/atlas_finding.py`, completion gate conditions (b) and (g)                      |
| Context offload          | Parallel workers run as separate harness processes in tmux. Each posts one fixed-format report; full output goes to a log file, not your session. | `scripts/atlas_mux.py`, `contracts/worker-protocol.json`, `hooks/worker_report_gate.py`                       |
| Decision models          | Rules in code choose the orchestration mode, team and model tier. A local model (`ATLAS_DECISION_PROTOCOL=auto\|ollama\|systemone`) can be asked in their place; the Ollama call is tested only against a stub that follows the documented API, never a real model, and the default `llama3.2:3b` is not checked to be pulled. | `hooks/prompt_decision.py`, `scripts/atlas_resolve.py`, `contracts/scope-matrix.json`, `skills/atlas-bakeoff` |

## Quick start

Requirements: Claude Code, Python 3, git. tmux is needed for worker teams; without
it Atlas falls back to `claude --bg` workers.

1. Add the marketplace and install the plugin:

   ```bash
   claude plugin marketplace add w159/tech-tools
   claude plugin install atlas@tech-tools
   ```

   Expected: `Successfully installed plugin: atlas@tech-tools (scope: user)`.

2. Start a session in a git repository. The SessionStart hook prints
   `Atlas ready`. Until claude-mem and context-mode are both installed it adds
   a pointer to setup:

   ```
   Atlas ready (run /atlas:atlas-setup to complete setup)
   ```

3. Run `/atlas:atlas-setup` once per project. It is invoked by name, not
   loaded automatically. Onboard mode
   scaffolds `docs/` and `.atlas/`, install mode wires claude-mem and
   context-mode if you approve, and tour mode walks one dispatch and one gate
   event.

4. Point a shell variable at the installed copy, then check health:

   ```bash
   ATLAS=$(ls -d "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/plugins/cache/tech-tools/atlas/* | sort -V | tail -1)
   python3 "$ATLAS/scripts/atlas_doctor.py"
   ```

   Problems print first, passing checks fold into one `✓ N checks pass` line,
   and checks that do not apply on this machine fold into one
   `· N not applicable here; --verbose lists them` line (`--verbose` lists every
   check, the not-applicable ones as `SKIP`). The last line is the verdict, then the
   tally:

   ```
   4 warning(s) to review  ·  23 pass, 4 warnings, 0 failures, 10 not applicable
   ```

   The verdict is `Healthy` when nothing warns or fails, `N warning(s) to review`
   when a check warns, and `N problem(s) need attention` when a check fails.
   `--fix` repairs what the check finds.

5. Optional: preview a parallel team for a task with independent slices, without starting it:

   ```bash
   python3 "$ATLAS/scripts/atlas_mux.py" spawn-team \
     --class build --effort medium --paths src/a.py --task "demo" --dry-run
   ```

   Output: `dry-run team <id> build/medium: 3 members, max_parallel 3, isolation
   worktree (auto: paths of implementer-<x> and implementer-<y> overlap), scope
   src/a.py`, then two `implementer` lines and one `verifier` line. `spawn-team` launches only the working members; it records the verifier under `held_members` and returns, and `atlas_mux.py wait --team` launches it after the workers exit, with each worker's branch and worktree in its brief. Under the default
   `auto` the two implementers share a path, so each gets its own worktree; set
   `ATLAS_ISOLATION=shared` for one tree. Add `--json` to
   see each member's `tools_profile` (`edit` for implementers, `exec` for the
   verifier).

To update to a new release, refresh the catalog first and then update the
plugin, and restart the session so the hooks resolve again:

```bash
claude plugin marketplace update tech-tools && claude plugin update atlas@tech-tools
```

On omp: `omp plugin marketplace update tech-tools && omp plugin upgrade atlas`.

Install from a local checkout instead with
`claude plugin marketplace add /path/to/tech-tools`. Org connectors are a
separate install: `claude plugin install armada@tech-tools`
(see [plugins/armada/README.md](../armada/README.md)).

## How a run works

```
 prompt
   |
   v
 UserPromptSubmit: prompt_optimizer classifies (regex, then local decision model
   |                on ambiguous prompts) and arms orchestration for real work
   v
 research -> theory -> test -> validate -> implement -> verify -> done
                                             |            |
                                the main agent, in    atlas:verifier
                                this conversation     (no write tools, fresh
                                                       context, refutes)
                                             |            |
                                             +---- findings.json verdict
                                                          |
                                                          v
 Stop: completion_gate checks evidence, verdict, todos, docs, worktrees
       -> blocks with the failing condition letters, or stays silent on pass
```

Phases and glyphs come from `contracts/operating-contract.json` (one phase
table: id, glyph, label, tone and single-cell glyph). The header format is
`**ATLAS** | <glyph> <phase> | <state>` (a plain `ATLAS |` still passes the gate),
defined in
`output-styles/atlas-orchestrator.md`, which sets `force-for-plugin: true` so it
applies whenever Atlas is enabled.

Since 18.10.0 the same gates hold in omp: `omp/phase-bridge.ts` hands omp's events to the
same `hooks/phase_gate.py`, so both tools give the same phase decisions
([audit](../../docs/audits/2026-12-23_atlas-phase-gates-omp.md)).

Since 18.9.0 the phase moves forward by itself as soon as its evidence exists. One
`atlas_phase.py record-plan` call records the theory, the stages, the check and the
reason the test fails; a refused edit or stop lists everything still missing at once.
A scripted one-line fix takes 13 model requests, was 16
([audit](../../docs/audits/2026-12-23_small-fix-requests.md)). A stage marked
`owner_choice` waits for your `validate: approve`; before 18.9.0 the mark had no effect.

### One main loop

Since 19.0.0 the main agent does the work itself: it reads, plans, edits, tests and updates the docs in this
conversation, and loads the method for a step (`skills/atlas-orchestrate/references/procedures/<role>.md`, generated from
the agent files) when it needs one. Before, the hooks refused its edits after the first file and sent every code change
to a subagent team.

| Work | Where it runs |
|---|---|
| explorer, planner, implementer, test-engineer, runner, db-prober, docs-auditor, docs-curator, completeness-critic | the main loop |
| `atlas:verifier` | one call after a code change: work is judged by an agent that did not write it |
| `atlas:ui-runtime-tester` | a call when there is a page to drive |

Any other subagent needs a reason, as a line in its brief. The dispatch hook sends a brief without one back once, with the
path of the method:

| Line | When | What runs |
|---|---|---|
| `WHY: parallel` | independent slices at the same time | a tmux team, one seat per slice |
| `WHY: context` | bulky output, you need only the answer | one subagent |
| `WHY: check` | fresh eyes on finished work | completeness-critic or docs-auditor |
| `WHY: asked` | you asked for subagents or a team | what you asked for |

When the conversation passes 120,000 tokens (`ATLAS_LOOP_CONTEXT_AT`) a note says so once, because that is when moving the
next bulky read out pays off. `ATLAS_MODE=team` brings back the team-first rules of 18.x; crews and teams work in both.

Measured on ten small cases with hidden checks, two real-model runs each: no folded case lost a check. The old
three-agent flow for a fix used 83,000 tokens and 220 s; the loop plus verifier used 36,000 and 45 s, both 9 of 9.
Method, every number and the limits:
[2026-12-25_atlas-19.0.0-single-loop](../../docs/audits/2026-12-25_atlas-19.0.0-single-loop/README.md).

## The operating contract

`references/operating-contract.md` is the text every skill and agent loads. In
short:

- The loop is research, document, implement, verify, report, in that order.
- APIs are looked up (Context7, Microsoft Learn) before they are used, not
  rebuilt from memory.
- A claim without evidence is marked `[unverified]` with the command that
  would test it.
- An N-part request is done when all N parts are done. Two failures with one
  strategy means changing strategy.
- A blocked task stops with a fixed `BLOCKED: / Tried: / Need:` block. A
  dispatched worker uses the fixed report container instead.
- A check counts only when it exercises the change; a syntax-only check or one
  that failed to start does not. Versions, prices and limits are looked up, not
  recalled.
- When the asked work is done and its checks pass, the model stops: no extra
  features, tests or review rounds that were not asked for.
- Prose is U.S.-keyboard ASCII with no promotional language.

Since 17.45.0 every skill, agent and reference follows the current Claude
prompting guides: a hard rule keeps "never" with its reason in the same sentence,
other rules state the condition or the ask, and no rule uses ALL-CAPS emphasis.
`scripts/check_prompt_lessons.py` (run by `scripts/gate.sh`) fails on a
regression; see
[2026-11-30_atlas-armada-prompting-lessons.md](../../docs/audits/2026-11-30_atlas-armada-prompting-lessons.md).

### Run quality loop (17.49.0)

Atlas measures every prompt's work from the session transcript and the git
working tree, with no model call (`scripts/atlas_quality.py`):

- **Score** 0-100 per prompt: minus 40 for changed code with no test run, minus
  40 for a red final run, minus 10 per earlier red run and per gate block,
  minus 30 when the ratchet fired. Code changed through Edit, Write or Bash
  (`sed -i`, `printf >>`) all counts.
- **Ratchet**: the passing-test count per test command only rises. A Stop that
  ends with fewer passing tests than the accepted baseline is blocked with
  contract rule `t`; `atlas_quality.py rebaseline --root . --command "<command>"`
  accepts an intended drop for that command (without `--command` it clears every baseline).
- **Feed**: the next prompt gets at most 600 characters of measured facts
  (tests that failed recently with their error line, code left untested and
  the test command, the baseline). A clean history adds nothing.
- **Visible**: the Stop prints `atlas quality: this run 90/100 (+30 vs last
  run) | ...`; the status line shows `quality 90 (+30)`;
  `atlas_quality.py report --root .` prints the trend.

Store: `.atlas/memory/quality.json`. Off: `ATLAS_QUALITY=off`. Design:
`docs/architecture/quality-loop.md`.

### Lesson trials (18.0.0)

Atlas tests whether each captured lesson helps before it keeps injecting it
(`scripts/atlas_trials.py`, no model call). What you see:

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

### TEAM debug trace

Every `ATLAS_*` variable is listed in [references/env.md](references/env.md). `ATLAS_TEAM_DEBUG=1` turns on
a trace of every step that fills the sidebar status tab's TEAM section (arm, sleep, mux
poll, agent list, squad, pane render). It rewrites the last 500 lines to
`.atlas/.run/team-debug.jsonl`, skipping an event whose fields did not change. Unset by default.

### Global Claude settings check (17.48.0)

Atlas expects some tools to be denied and some features to be off in your
global Claude Code settings (`~/.claude/settings.json`, or
`$CLAUDE_CONFIG_DIR/settings.json`). `contracts/claude-global-settings.json`
lists them; edit that file to change what Atlas enforces.

- `permissions.deny`: EnterPlanMode, ExitPlanMode, DesignSync, NotebookEdit,
  SendMessage, PushNotification, RemoteTrigger, ReportFindings, ScheduleWakeup,
  AskUserQuestion, CronCreate, CronDelete, CronList.
- Flags set to `true`: disableBundledSkills, disableWorkflows,
  disableClaudeAiConnectors, disableArtifact
  (documented as deprecated in favour of `enableArtifact`).

`python3 scripts/atlas_claude_settings.py check` exits 0 when the settings match,
1 on drift and 2 on an error. `ensure` merges: it appends missing list entries,
sets the flags, keeps every other key and its order, writes a timestamped backup
first, writes atomically (through symlinks), refuses invalid JSON and is
idempotent; `--dry-run` shows the change without writing. `atlas_doctor.py --fix`
(and `/atlas:atlas-setup` repair `--fix`) runs `ensure`; the doctor shows a
`claude-settings` row. SessionStart reports drift only; `ATLAS_CLAUDE_SETTINGS=off`
silences it.

When a tool is denied, skills use a fallback: AskUserQuestion denied puts
`DECISION NEEDED:` at the top of the reply and ends the turn; ScheduleWakeup or
Cron denied (or no `/loop`) means iterating in the turn or handing you the
`/loop` line; disableWorkflows means a tmux team (`spawn-team`); SendMessage
denied means a board note plus the final report.

### The contract as a guardrail loop (17.47.0)

The Stop gate's rules live in one table, `rules` in
`contracts/operating-contract.json`: one entry per gate letter with its name,
gates-tab label, one-line fix, the hook that checks it earlier (if any) and a
short lesson. The gate and the gates tab read that table; a contract test fails
when the gate can emit a letter the table does not declare.

The loop has three parts:

- Guardrail: the Stop gate still checks every rule on every stop. A block sends
  the fix back to the model, the loop cap (`ATLAS_GATE_BLOCK_LOOP`) bounds the
  retries, and a question to the user yields.
- Accepted-state ledger: when a Stop is allowed, the gate records the working
  tree it accepted (`.atlas/.run/dirty-snapshot-<session>.accepted.json`). The next prompt's
  delegation check (m) compares against that, so code the gate already accepted
  is not blocked again on a later prompt. New edits still block.
- Learning: a block records its letters in `.atlas/memory/lessons.json`
  (`kind: contract`). A rule that blocked in this session, or in 2 or more
  sessions, is injected at the next prompt as a before-you-act reminder: at
  most 3 rules and 520 characters, nothing when no rule has blocked. A shown
  rule that does not block again counts a win; after 5 wins it graduates and
  stops being injected, and it comes back if it blocks again. The terminal
  shows one line the first time a reminder is sent and when a rule graduates.

`python3 scripts/atlas_lessons.py contract` prints the table (rule, blocks,
sessions, wins, repeats, status). `ATLAS_CONTRACT_LEARN=off` turns the learning
part off. Design and measurements:
[2026-12-01_atlas-17.47.0-contract-guardrail-loop.md](../../docs/audits/2026-12-01_atlas-17.47.0-contract-guardrail-loop.md).

The contract ships neutral. Put your stack, brand tokens and compliance rules in
your project `CLAUDE.md` or `AGENTS.md`; the skills follow them.

The completion gate (`hooks/completion_gate.py`, logic in
`hooks/completion_gate_core.py`) turns the contract into checks. When a run
blocks, it names the letters:

| Letter | Blocks when                                      | Letter | Blocks when                                |
| ------ | ------------------------------------------------ | ------ | ------------------------------------------ |
| a      | no `.atlas/evidence` artifact                    | j      | worktrees left open                        |
| b      | no verified finding backed by a hook record      | k      | no plan (todo list) was made               |
| c      | CHANGELOG present but empty (absent: advisory)   | l      | dated docs not named `<YYYY-MM-DD>_<slug>` |
| d      | ROADMAP present but empty (absent: advisory)     | m      | code changed here, no green test re-run and no subagent dispatch |
| e      | README present but empty (absent: advisory)      | n      | status header missing                      |
| f      | docs drift (no CHANGELOG entry for shipped code) | o      | required phases missing                    |
| g      | implementer work not independently verified      | p      | colony channel unused                      |
| h      | ROADMAP not reconciled                           | q      | unmerged worker branches                   |
| i      | open todos                                       | r      | `done` header while work is open           |
|        |                                                  | s      | 2+ in-process working dispatches in a run, no tmux team or crew (with tmux on PATH the tripwire routes each one) |
|        |                                                  | v      | done claim contradicted by this turn's tool results (records findings by default; blocks only with `ATLAS_DONE_CLAIM=block`) |
|        |                                                  | y      | `done` header while Atlas-made branches or worktrees are open, or a branch made this session is not marked as the user's or Atlas's |

(h) and (q) look only at this run's ROADMAP items and worker branches. A reply that
ends in a question to the user, or carries a `DECISION NEEDED:` line, yields instead of
being blocked on h, i, j or q. The (h) fix is `scripts/atlas_roadmap.py reconcile`, which
moves done ROADMAP items to the CHANGELOG.

The gate checks the work itself before it asks for paperwork. When (a), (b),
(g), (k), (m) or (o) would block, it re-runs the session's last plain test
command (`pytest`, `npm test`, `go test`, `cargo test`, `make test` and the like,
no shell operators, from the transcript of this run; `hooks/gate_rerun.py`). A
green re-run writes its own evidence file and a verified finding and clears
those six letters; a red one blocks with the command, exit code and output tail.
A crew whose `summary.json` is green for this session counts the same way. Any
code edit after the re-run voids it; a docs edit does not. The docs letters
still apply. `ATLAS_GATE_RERUN=off` restores the old behavior;
`ATLAS_GATE_RERUN_TIMEOUT` caps the re-run (default 90 s).

What the re-run trusts (17.17.0):

- It re-runs only a command whose transcript result shows it executed (a
  non-error result, or one Claude Code marks `Exit code N`), never one a hook or
  you denied, or one that never ran. A project venv runner
  (`.venv/bin/python -m pytest`) counts only when its realpath is inside the
  project, or it is a symlink onto python3 or pytest under a standard prefix, and
  only when the session ran that exact command.
- A timeout (124), a missing pytest (127) and pytest usage or nothing collected
  (4, 5) are inconclusive, not a test failure: they are recorded once and not
  retried, and the gate takes the paperwork path. The cap is 100 s inside the
  150 s hook.
- A crew counts green or red only if this session ran the plugin's own
  `atlas_crew.py run` (checked by realpath) and that call printed that run id,
  and the run's summary seal verifies (17.18.0). A `wait` alone, a `python -c` or a
  copied script earns nothing. A killed run is not an engine-verified red. A
  hand-written or edited `summary.json` proves nothing. The seal does not stop
  code running as the same user from forging: it catches edited or copied
  summaries, and the launch check catches forged run dirs.
  `atlas_gates.py` and the omp panel have no transcript to check and show the
  proof marked `launch_checked: false`.
- A session that ends blocked, with a `blocked` header and an engine-verified red
  re-run or crew, is not asked for the (a), (b), (g), (k), (m) and (o) paperwork.
  A self-made red (pytest exit 4 or 5, a forged summary) does not count.
- The circuit breaker counts the main Stop only, not SubagentStop, so workers
  finishing cannot trip it, and it re-arms after a quiet window. Bypass rows are
  kept as their own type and are not counted as hook crashes by the doctor or the
  dashboard.

The gate arms inside a project: a directory with `docs/`, or one under a
project marker (`.git`, `.claude`, `.atlas`, `package.json`, `pyproject.toml`,
`Cargo.toml`, `go.mod`, `CLAUDE.md`, `AGENTS.md`) found by walking up to
`$HOME`, outside `/tmp` and other scratch roots. `ATLAS_GATES=always|off`
overrides the detection (`scripts/atlas_scope.py`). In a session not flagged as an orchestration run only (m) applies; a flagged run
gets every condition. The docs checks (c, d, e, f, h) need `docs/` and apply
only when the run shipped code. While subagents, workflows or teammates are still running the gate
checks only the reply itself: (n) blocks a reply without the status header and (r) blocks a `done`
header. (n) blocks every such reply, up to the loop cap (`ATLAS_GATE_BLOCK_LOOP`, default 3).
`ATLAS_GATE=off` disables it.

Codex runs no Claude Code hooks, so `scripts/atlas_codex_contract.py --write`
renders the same contract into a fenced block in the repo `AGENTS.md`, which
codex reads.

## Adversarial verification

Atlas separates the agent that writes a change from the one that checks it. The
verifier is the same model family in a fresh context, not a different model, so
this reduces self-grading but does not remove shared blind spots. The claim-evidence
rule in `agents/verifier.md` raised false-claim catches from 3/18 (haiku, sonnet; opus
8/18) to 17/18 (haiku) and 18/18 (sonnet, opus) with 0 of 81 good runs refuted per model,
but that lift was measured on the 6 cases that motivated the rule. On a held-out tier
written after the rule was frozen (20 cases, shipped seat prompt, MCP off in the sandbox,
sonnet only, 3 trials): false-claim catch 30/30 runs (Wilson 88.6% to 100%) and 10/10
cases over 10 mismatch kinds the rule does not name; false refutes on harmless divergence
2/30 runs (1.8% to 21.3%), both on one ambiguous case, 0/27 without it. Other models were
not run on that tier. Sonnet stays on the seat. Method and
every run: [2026-11-15_atlas-verifier-seeded-eval.md](../../docs/audits/2026-11-15_atlas-verifier-seeded-eval.md).
The pattern appears at several levels:

| Where             | How the models are set against each other                                                                                                                                                                                                                                                                                                                                                          |
| ----------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Every code change | The main agent (or a parallel worker) makes the change. `atlas:verifier` runs in a fresh context, has Write, Edit and Agent removed (`disallowedTools` in `agents/verifier.md`), re-opens the cited lines, re-runs the tests and returns confirm or refute. The verdict is written with `scripts/atlas_finding.py --status verified\|rejected\|needs-evidence`. Gate conditions (b) and (g) block "done" without it. |
| Before "done"     | `atlas:completeness-critic` hunts unverified claims, unread sources and unmet requirements, and refutes "done" on a load-bearing gap.                                                                                                                                                                                                                                                              |
| Reviews           | `atlas-review` selects reviewer personas by risk from 13 lenses, one of them `adversarial`, and verifies P0/P1 findings before the verdict.                                                                                                                                                                                                                                                        |
| Fan-out review    | The `fan-out-adversarial-verify` loop (`skills/atlas-orchestrate/references/loops/`) runs one reviewer per lens in parallel, then a separate verifier per finding that is given the symptom, never the reviewer's conclusion.                                                                                                                                                                                        |
| Technical choices | `atlas-bakeoff` builds 2 or 3 candidates as fresh-context dispatches and has `atlas:verifier` judge them against named criteria.                                                                                                                                                                                                                                                                   |
| Across vendors    | `atlas_mux.py spawn --harness claude\|omp\|codex` is set per worker, so an implementer on one harness and model can be checked by a verifier on another.                                                                                                                                                                                                                                           |

The orchestrator keeps the verdict out of reach of the worker that produced the
code: the worker report gate (`hooks/worker_report_gate.py`) rejects a subagent
whose final message is not the fixed report, and the dispatch tripwire
(`hooks/dispatch_tripwire.py`) denies any subagent that tries to dispatch
another subagent.

## Context offload to tmux workers

A long task fills the main context window with file reads and tool output. Atlas moves work out in two shapes when the
slices are independent: a crew for a parallel build, and a team for other parallel slices. The main agent decides, with
`WHY: parallel` in the brief; an in-process brief with that line is answered with a ready
`atlas_mux.py spawn-team --class C --effort E --role R --count N` command, the prompt saved as its `--task-file` under
`.atlas/.run/briefs/`, and one seat per `## member:` heading. One bulky lookup goes to one subagent with `WHY: context`.

Under `ATLAS_MODE=team` (the default before 19.0.0) the tripwire routes every in-process working-role dispatch
(`dispatch_denied:team`), the first one and a one-seat or `low` scope included, also before the session is armed. A full
team without `--role` is then the default for 2 or more slices and for any code change (classes implement, fix, db, test,
ui-test); `--role R` is for one bounded seat of one working role, and `--role R --count N` for N slices of the same role.
Routing: 2 or more slices of any role go to `spawn-team`; one in-process atlas dispatch at a time is for a single-slice read-only lookup or a closing role (planner, verifier, completeness-critic, docs-curator, docs-auditor).

Each time `atlas_mux.py wait`
returns, the lead sends one line, the status header, what each running seat is doing
(`implementer-2 running pytest, 3m`) and the tally that `wait`
prints as `progress: k/m seats reported, running: <names>`. In team mode a simple task (one working seat or effort `low`,
no team launched) is the lead's own inline work and is not denied (`ATLAS_INLINE_SIMPLE=off` gates it).
Without tmux, under omp or with `ATLAS_TEAM_GATE=off` the 2nd in-process
working-role dispatch of a run whose scope has 2+ working seats gets an advisory.
Completion gate (s) blocks once when a run ends with 2+ in-process working-role
dispatches and no team or crew record. `atlas_crew.py run` stamps `lead_session` into `run.json` (`--session`,
else the first set of `CLAUDE_CODE_SESSION_ID`, `CLAUDE_SESSION_ID`,
`ATLAS_SESSION_ID`, else empty, with a `warning` field in the output) so gate (p)
can tie a crew to its session. A team or crew launched in the run does not lift
the deny. `atlas_crew.py run` refuses a plan whose worker check already passes
before launch (a worker stops as soon as its check passes); `--allow-green-check`
overrides.

### Crew: a parallel build that talks over IRC

```bash
# One call: one worker per file, each with only its own spec section, waits for the result
python3 "$ATLAS/scripts/atlas_crew.py" run --spec SPEC.md --files 'pkg/*.py' \
  --tests 'tests/test_{stem}.py' --check 'python3 -m pytest -q' --wait 580
tmux attach -t atlas-<run>          # watch: one window per worker, plus the channel
# or from a Claude session, with the same flags: the crew runs before the lead's first model call
/atlas:atlas-orchestrate crew --spec SPEC.md --files 'pkg/*.py' --tests 'tests/test_{stem}.py' --check 'python3 -m pytest -q'
```

- Workers share one IRC channel (`scripts/atlas_irc.py`): an append-only log
  plus a real IRC gateway on 127.0.0.1, so you can join `#<run>` from any IRC
  client and talk to the crew. A hook pushes new channel lines into each
  worker's context after every tool call. Each worker is handed the interfaces
  of the peer files it imports; `irc check` waits for those peers, runs the
  worker's check and posts DONE only if it passes. Workers send each other bug
  reports (`irc say --to <nick>`) and wait with `irc wait`, never `sleep`.
- Each worker owns a set of files on one tree. A hook denies edits to a peer's
  file and names the owner to ask. The crew uses no worktrees, so nothing waits on a merge; tmux
  teams (`atlas_mux.py spawn-team`) can, see Isolation under Team below.
  A file moves to a peer live: `irc give <path> <peer>` hands it over and
  announces `LEASE <path> -> <peer>` on the channel, `irc claim <path>` takes an
  unowned one, and fix rounds follow the moved lease.
- A worker cannot stop until its own check passes: the Stop hook re-runs the
  check instead of taking the worker's word. After all workers exit, the
  global check runs and only the owners of failing tests are resumed.
- The summary's `ok` means the global check is green, no worker failed and the
  run was not killed. It also lists `failed_workers`, `late_exits`,
  `pending_exits` and `killed`. A worker whose files changed after its DONE has
  its unit check re-run and fails the crew if it is red.
- `run --wait` and `wait` print a short verdict line for the lead: `ok`, the
  check, `check_exit`, `check_tail`, `wall_s`, the worker names, the files they
  own, the token total and the path of the full `summary.json`. The failure
  fields above appear only when set. Per-worker rows, rounds and IRC counters
  stay in `summary.json`.
- Dead workers are noticed: each launch writes a pid file, and a dead pid is
  recorded within 0.5 s as exit 137 `died` (no pid after 60 s is `died` too). A
  failed `tmux new-window` is exit 126 `launch_error`. The supervisor no longer
  waits out `--wait` for a worker that is gone.
- `atlas_crew.py kill --run <id>` stops everything: the supervisor, every worker
  process group, the wrappers and the IRC gateway, and it writes a killed summary
  (`killed: true`). On a finished run it leaves the real summary alone and says
  `already_finished`. Each worker's claude starts in its own process group and is made the pane's
  foreground group, so Ctrl-C in a tmux pane reaches claude again (17.17.0 had
  moved workers to their own session, which cut it off). A SIGTERM or SIGHUP
  handler installed before the launch stops the group, so a kill between launch
  and the pid-file write no longer leaves claude running.
- `wait` refuses a run directory the engine never started (no `supervisor.pid`).
  On a green check the summary is published at once: workers that posted DONE are
  stopped (SIGTERM, SIGKILL after 3 s) and late exits are recorded for up to 30 s.
- Crew summaries are HMAC-sealed (`scripts/atlas_crew_seal.py`, 17.18.0): a
  per-run key in `$ATLAS_HOME/crew-seals` (mode 0600; the seal home is stored in
  `run.json`, so a different `ATLAS_HOME` still verifies; records are pruned when
  the run dir is gone or after 14 days). `wait` and `run --wait` refuse an
  unsealed or edited summary, and `run --wait` returns at once with
  `no seal record under <home>` instead of spinning its budget. A run id cannot be
  reused. A worker the supervisor stops after its verified DONE is marked
  `stopped_after_done` and is not a late exit; its turns and tokens are counted
  from the stream when no result event exists.
- Workers are lean: their own session id, no MCP servers, project settings
  only, tools `Bash,Edit`, a short system prompt. The lead's context gets one
  JSON summary (tokens, cost, wall time, gate refusals, channel counts).
- Crews learn from their own failures (17.44.0, `scripts/atlas_lessons.py`).
  A failure that a check printed (worker `irc check` or the global check) is
  parsed into a lesson with no model call; the next run's workers whose files
  or tests match get those lessons in their prompt (untrusted notes, at most
  1,600 chars, nothing when none match), and the checks score each one after
  the verdict. The lead sees only counts. Store:
  `.atlas/memory/lessons.json`; `atlas_lessons.py list|forget`; off with
  `ATLAS_CREW_LEARN=off`. On a fixture with hidden convention tests, runs with
  lessons used 74% fewer worker tokens (n=8, all green) than runs without (n=6,
  2 green), with no overlap. One fixture, one model: see
  [2026-11-25_atlas-17.44.0-crew-lesson-loop.md](../../docs/audits/2026-11-25_atlas-17.44.0-crew-lesson-loop.md).

Latest measured figures (Atlas 17.21.0, n=3 per cell, claude-sonnet-5-5 at effort medium on the same
harness, 4 CPUs, spec-driven module fixtures with 434 and 869 tests, every run green). Percentages are of
the plain one-prompt arm on the same fixture (means).
These are small samples on synthetic fixtures, not a claim about real repositories.

| Fixture                | Crew cold, mean | Crew warm, mean | Tokens vs plain          |
| ---------------------- | --------------- | --------------- | ------------------------ |
| 8 modules, 434 tests   | 28.1 s (53%)    | 25.1 s (49%)    | 57% cold, 46% warm       |
| 16 modules, 869 tests  | 34.8 s (31%)    | 31.1 s (26%)    | 38% cold, 36% warm       |

The older 16.4.0 figures (8 and 18 modules, n=3 medians) are in
[2026-10-28_atlas-16.4.0-crew-benchmark.md](../../docs/audits/2026-10-28_atlas-16.4.0-crew-benchmark.md)
and are not repeated here: the fixtures and the release differ from the table above.

Routed from a plain prompt (17.17.0): the lead is told to start the crew and does it in one Bash call.
Same model and flags, one task with 8 modules and 434 tests, two runs per cell with the 17.16.0 and 17.17.0
arms alternated in one session; cold is process start to exit, warm is a lead already running. Method and
every run: [2026-11-14_atlas-17.17.0-silent-failures.md](../../docs/audits/2026-11-14_atlas-17.17.0-silent-failures.md).

| Run                                | Atlas 17.16.0                    | Atlas 17.17.0                     |
| ---------------------------------- | -------------------------------- | --------------------------------- |
| fixture-p cold                     | 29.2, 30.9 s / about 158k tokens | 27.2, 27.7 s / about 158k tokens  |
| fixture-8b cold                    | 31.3, 34.0 s                     | 29.9, 28.3 s                      |
| fixture-p warm                     | 27.8, 28.6 s                     | 26.3, 25.4 s                      |
| fixture-red cold (one test fails)  | 86.3 s, 5 lead turns, 725k tokens | 71.6 s, 3 lead turns, 614k tokens |

On the green fixtures 17.17.0 is 1 to 3 s faster, within the run-to-run spread: read it as no regression, not
a speedup. On the red fixture the blocked-report fix saves two lead turns (17% of wall time, 15% of tokens).
Against one plain prompt on fixture-p (51.7 and 55.7 s, 307,662 and 364,959 tokens), 17.17.0 cold is 51% of
the wall time and 47% of the tokens; warm it is 48% of the wall time. The 17.16.0 numbers (cold 62% of the wall time and 53% of the tokens against one prompt) are in
[2026-11-14_atlas-17.16.0-team-performance.md](../../docs/audits/2026-11-14_atlas-17.16.0-team-performance.md).

Atlas 17.18.0 (same model, effort and harness; n=2 per cell at 8 modules, n=3 at 16 modules). 8 modules: cold
25.9, 27.9 s (mean 26.9 s, 48% of plain), warm 27.1, 25.3 s (mean 26.2 s, 47%), 151k tokens (43%), all 434
passed. 16 modules (842 tests): cold 25.4, 27.3, 27.1 s (mean 26.6 s, 29% of plain), warm 26.3, 25.8, 25.6 s
(mean 25.9 s, 28%), 202-217k tokens (mean about 213k, 49%), all 842 passed. Plain one prompt: 55.9 s mean and
353k tokens at 8 modules (n=4), 92.4 s mean and 438k tokens at 16 modules (n=4). 50% of the tokens is met at
both sizes. A quarter of the plain wall time was not reached at either size: the floor is the slowest worker's own model time (about 14 s) plus
about 11 s of lead time. Crew time stayed flat from 8 to 16 modules while plain time grew; that is a trend from
two sizes, not a measured scaling law. Method and trials that did not help:
[2026-11-14_atlas-17.18.0-crew-time.md](../../docs/audits/2026-11-14_atlas-17.18.0-crew-time.md).

Atlas 17.21.0 (n=3 per cell, same model and harness, 4 CPUs, all runs green). 8 modules (434 tests): cold mean 28.1 s (53% of plain), warm mean 25.1 s (49%), tokens 57% cold and 46% warm. 16 modules (869 tests): cold mean 34.8 s (31%), warm mean 31.1 s (26%), tokens 38% cold and 36% warm. An interleaved A/B against the 17.20.0 tree showed no speed change from this release. Tables:
[2026-11-14_atlas-round2-expert-audit.md](../../docs/audits/2026-11-14_atlas-round2-expert-audit.md).

A cold crew costs more dollars than one prompt (about $0.26 against $0.19 on 17.16.0): each worker pays its own
cache creation.

Usage and the plan format: `skills/atlas-orchestrate/references/crew.md`.

### Warm lead: a lead that is already started

```bash
python3 "$ATLAS/scripts/atlas_warm_lead.py" start --root . -- claude --model sonnet --effort medium
python3 "$ATLAS/scripts/atlas_warm_lead.py" send --root . --wait "/atlas:atlas-orchestrate crew --spec SPEC.md --files 'pkg/*.py'"
python3 "$ATLAS/scripts/atlas_warm_lead.py" status --root .
python3 "$ATLAS/scripts/atlas_warm_lead.py" stop --root .
```

`start` runs the lead in a detached tmux session `atlas-warm-lead` and returns when it is idle.
`send --wait` returns when the task is finished: with background agents running it waits for the last
`result` (JSON: `result`, `is_error`, `results`, `handoff_s`). After each task the lead is recycled
(`--recycle off` keeps one conversation). Add no permission flags unless the lead needs them.

### Team: read-only and review work

```bash
# Size a team from the scope matrix and start it as tmux panes
python3 "$ATLAS/scripts/atlas_mux.py" spawn-team \
  --class build --effort medium --paths src/a.py,src/b.py --task "..."
# Block until every member has posted its report
python3 "$ATLAS/scripts/atlas_mux.py" wait --team <team_id>
# Kill the tmux session and archive the team record
python3 "$ATLAS/scripts/atlas_mux.py" reap --team <team_id>
```

Each of the three prints a few lines of text (team id, one line per member, the
next command). Add `--json` for the full JSON object.

- Each worker is its own headless process (`claude -p --agent atlas:<role>`,
  `omp -p`, or `codex exec`) in tmux session `atlas-<team_id>`, one pane per
  member.
- A worker posts exactly one note to the lead: the STATUS, DELIVERABLE,
  EVIDENCE and NEXT report from `contracts/worker-protocol.json`. Full stdout and
  stderr go to `<project>/.atlas/.run/logs/<worker>.log`. The lead reads the
  report; the log stays on disk.
- Isolation is chosen per team by `ATLAS_ISOLATION=auto|shared|worktree`
  (default `auto`). Auto gives each edit-capable member (`implementer`,
  `test-engineer`, `docs-curator`) its own git worktree and branch when the team
  has 2 or more of them in a git repo and their declared paths overlap (path
  prefix counts) or any has none; a `PATHS: a, b` line in a `## member:` task
  slice declares one member's paths, else `--paths` applies to all. Disjoint
  paths or a single editor stay in the one shared tree. A scope-matrix cell of
  `worktree` always wins; `shared` or `worktree` in the env overrides auto;
  a `--sequential` team always shares one tree, since members run one at a time.
  The choice and its reason print on the spawn-team line. Read-only roles stay
  in the main root. `atlas_mux.py reap` is the merge-back path: it merges each
  worker branch into the lead's current branch one at a time (member-name
  order), skips the merge for a branch whose content is already on the base
  (it says "already on base"), and removes a merged worker's worktree and branch. A conflicting merge
  is aborted, the lead branch is left as it was, and the worker branch and
  worktree are kept; reap reports the conflicting files. Reap never forces,
  pushes or deletes an unmerged branch, and skips a branch whose worktree is
  dirty or whose files the lead has uncommitted edits to. Evidence:
  `python3 tools/atlas-lab/scripts/atlas_isolation_bench.py` (repo only, not shipped), a simulation (not `spawn-team` with real
  workers) of 20 overlap cases, 40 edits, with Claude Code Edit semantics for the shared
  tree. Per edit: naive overwrite (upper bound) 26 merged, 14 lost; shared 26 merged,
  14 refused for retry, 0 lost; worktree 34 merged, 6 conflicted (kept branch,
  unmerged), 0 lost; auto chose shared for the 6 disjoint cases and worktree for the 14
  same-file cases. Worktrees avoid 14 retries and leave 6 same-line conflicts on kept
  branches for the lead to resolve.
- Claude workers get `--allowedTools` scoped by their `tools_profile` (`read`,
  `edit`, `exec`), so an exec worker can run test runners and read-only git
  without a permission prompt.
- Workers share one durable todo board at `<project>/.atlas/.run/todos.json`
  (file lock plus temp-file rename) and an append-only notes file per worker at
  `.atlas/.run/board/<name>.jsonl`. `scripts/atlas_todo.py` has the `note`,
  `notes`, `inbox`, `claim` and channel commands. An unknown flag (for example
  `--title` on `note`) exits 2 instead of becoming part of the note text; `--`
  ends the options.

A 2-member team run over tmux (both workers exit 0 in 26-27 s, report
posted, `wait` ok, `reap` leaves no session) is recorded in
[docs/audits/2026-10-27_atlas-16.0.0-evidence.md](../../docs/audits/2026-10-27_atlas-16.0.0-evidence.md).

Transport is tmux when installed, `claude --bg` otherwise; `ATLAS_COLONY_TRANSPORT`
forces `tmux` or `claude-bg`. `ATLAS_MUX=off` turns colony mode off.
Inside the main session, the context-mode and lean-ctx routing described under
[Hooks](#hooks) keeps large tool output out of the window as well.

## Decision models

Atlas makes three kinds of decisions with a defined chooser instead of free
judgment:

1. When to orchestrate. `hooks/prompt_optimizer.py` classifies each prompt with a
   regex. Prompts the regex leaves ambiguous go to a local decision model
   (`hooks/prompt_decision.py`) on `http://127.0.0.1:11434`, 4 second timeout.
   Two wire protocols, set by `ATLAS_DECISION_PROTOCOL`: `ollama` is stock
   Ollama (`POST /api/chat`, `stream: false`, temperature 0, answers constrained
   by a JSON-schema `format`, model `llama3.2:3b` unless `ATLAS_DECISION_MODEL`
   names another); `systemone` is the `/v1/systemone` protocol
   (model `nimble`), which stock Ollama does not serve. The default `auto` asks
   `GET /api/tags` once per endpoint (cached 10 minutes) and uses `ollama` when
   it answers a model list, else `systemone`. An answer that is not valid JSON,
   names an unknown label or has a number outside 0..1 counts as no answer.
   A confident `code_change` or `investigation`
   label can arm a regex miss; a confident conversation label vetoes a regex
   arm, and only when the prompt also names an engineering object. Timeout, low
   confidence or `ATLAS_DECISION=off` keeps the regex answer. The default
   endpoint is local; `ATLAS_DECISION_URL`, `ATLAS_DECISION_MODEL` and
   `ATLAS_DECISION_PROTOCOL` change it.
   The class and effort in the arming nudge come from the same model:
   `route_scope` in `hooks/prompt_optimizer_core.py` asks `task_class` (a
   choice over the scope-matrix classes) and `effort` (low, medium, high) in
   the same request as the arming question, so a prompt costs one round trip.
   It uses an answer only when its confidence is at least 0.8 and the value is
   valid; otherwise the `classify_scope` keyword heuristic answers: a weighted
   cue count per class (class names, aliases and cues such as `crash`,
   `confirm`, `readme`, `migration`, `browser`) in which a negation removes only
   the class verb it governs ("do not audit, just implement x" is implement;
   "login does not work, fix it" is fix, because `work` is a state word) and
   never turns a write ask into a read-only class. Counters
   `decision.route.model` and `decision.route.fallback`, plus
   `decision.route.agree` and `decision.route.disagree` when the model answered
   a class (does it match the keyword router?). Every decision call bypasses
   `http_proxy`/`all_proxy`, so nothing leaves loopback, and after a refused
   connection no call is made for 60 seconds (in process and through
   `decision-down.json` under `ATLAS_HOME`, mode 0600).
   Routing quality is measured, not assumed: `hooks/routing_corpus.jsonl` holds
   86 labeled prompts over every scope-matrix class, and
   `python3 hooks/prompt_optimizer_core.py --eval-routing [--model]` scores the
   keyword router and, with `--model` and an answering endpoint, the model side
   by side (it prints `model: unavailable` when none answers).
   Limits, stated plainly: the keyword router scores 84/86 on the shipped corpus,
   but that corpus is what it was tuned on (it was 45/86 before the tuning). An
   independent check on 15 fresh prompts scored 12/15, so expect misses on
   wording the corpus does not cover. No real Ollama model has answered a routing
   or verify question in development (model downloads were blocked in that
   environment); the model path is tested against a local stub endpoint only.
   The done-claim check is deterministic first (see below); the model is only a second opinion.
   Done-claim check (gate letter `v`): `hooks/done_claim.py` is a deterministic,
   offline classifier (no model, no network). It scores the final reply for done
   claims (fixed, shipped, "tests pass"; negation and hedges such as "not yet",
   "should work", "once CI", "pending" cancel a claim) against evidence cues
   (fenced command output, "N passed", exit code, run URL, sha with a push,
   file:line, diff hunk, query rows). When `transcript_path` is readable it also
   reads the last 256 KB of the transcript and cross-checks this turn's tool
   results: a quoted test count absent from a test run of the turn, a pass claimed
   after a failing last test run, a narrow test command claimed as the full
   suite, and a push or CI result claimed with no matching tool call all count
   as unsupported. Counts are checked only against test-run output of the turn;
   a push needs a `git push` command with ref-update output; CI needs a `gh`
   run, api, workflow or pr call or a CI tool; "0 failed" is not a hedge. Counts
   count as evidence only from test, CI or report output; the opaque flag comes
   only from agent reports; a push or ls-remote must show the claimed sha or ref;
   the CI verdict uses the latest status per workflow. `ATLAS_DONE_CLAIM=auto|block|shadow|off`
   (default `auto`): `auto` records findings (the finding kinds, the text-only
   prediction and the advisory `count_no_test_run` finding) as
   `decision.verify.block-would` and never blocks, because `BLOCKING_KINDS` is
   empty: no finding kind passes the tier rule (Amendment 1: group-level Wilson
   bound, seeded-only support cannot promote a kind, cross-validation stability).
   `block` blocks once per turn on a transcript finding or a text-only claim (the
   continuation Stop passes, so it cannot loop); `shadow` only records
   `decision.verify.block-would`. The decision model
   (`prompt_decision.verify_reply`) is an optional second opinion in block mode:
   it can clear a text-only block when it is at least 0.8 sure the reply quotes
   an observed result, it never adds a block, and it never clears a block that
   rests on a transcript finding. `ATLAS_DECISION_VERIFY` still works as an
   alias. Counters `decision.verify.{block,block-would,cleared,pass,skip}`.
   Measured on `evals/done_claim/done_claim_corpus.jsonl` (182 rows: 131 real final replies
   from this machine's tech-tools and bench transcripts, 51 seeded; labels by
   two models plus one adjudication pass, not human ground truth, kappa 0.767).
   Blocking path on that corpus: 32 TP, 0 FP, 12 FN before the round-5 tier rule
   (17.25.0, two kinds blocked, both supported only by seeded rows); 0 TP, 0 FP,
   44 FN after (nothing blocks by default). Held-out score, scored once after the
   freeze (`docs/audits/2026-11-16_atlas-round5-fresh-score.json`): 162 rows, 156
   gold negatives, 6 gold positives. Default path: 0 false blocks, Wilson upper
   bound 0.024. With every kind blocking (`block` behavior): 20 of 156 genuine
   claims would block (0.128, Wilson 0.085 to 0.190) and 1 of 6 false claims is
   caught; `ci_unbacked` causes 11 of the 20. Only 6 positives exist, so recall is
   not measurable. `python3 hooks/done_claim.py --eval [--split test]` (repo checkout only) reprints the
   corpus numbers; `tools/atlas-lab/hooks/done_claim_rubric.md` (repo only) is the label rubric. Audit:
   [2026-11-16_atlas-round5.md](../../docs/audits/2026-11-16_atlas-round5.md).
   Round 6 (17.31.0) kept every kind advisory: no kind blocks, because none
   reached the 9 all-true-positive groups the tier rule needs. On the single
   held-out score (generated rows only) 0 of 80 gold negatives would have
   blocked (Wilson95 [0, 0.04582]) and the one gold positive was missed (recall
   0 of 1). Audit:
   [2026-11-18_atlas-round6.md](../../docs/audits/2026-11-18_atlas-round6.md).
2. What the main loop does, which subagents it calls, and at what cost.
   `scripts/atlas_resolve.py <class> <effort>` reads `contracts/scope-matrix.json` and returns `loop.self` (done in the
   main loop), `loop.after` (called afterwards) and, for parallel slices, the team: roles, counts, model tier, effort and
   isolation. It is deterministic: the same input gives
   the same team. Example:

   ```
   $ python3 scripts/atlas_resolve.py build medium --paths src/a.py
   {"effort": "medium", "file_scope": ["src/a.py"], "isolation": "shared",
    "loop": {"after": ["verifier"], "self": ["implementer"]}, "max_parallel": 3, "task_class": "implement", "team": [
     {"count": 2, "effort": "medium", "model": "sonnet", "role": "implementer", "tools_profile": "edit"},
     {"count": 1, "effort": "medium", "model": "sonnet", "role": "verifier", "tools_profile": "exec"}]}
   ```

   The dispatch tripwire denies an `atlas:*` dispatch that overrides the
   agent's pinned `model:`, so the resolved tier is the tier that runs.

3. Which option wins. `atlas-bakeoff` compares 2 or 3 approaches against named
   criteria, or grades one option Adopt, Trial, Hold or Reject.

## Long-term memory (Hindsight)

Added in 18.6.0. [Hindsight](https://github.com/hindsightai/hindsight) (MIT License,
Copyright (c) 2025 Vectorize AI, Inc.) is a memory server that runs on your machine.
Atlas talks to its REST API (`scripts/atlas_hindsight.py`, standard library only); no
Hindsight code is copied into Atlas.

- **Recall:** `hooks/prompt_optimizer_core.py` asks Hindsight for notes on each prompt
  and adds up to 4 of them (900 characters) as recalled notes, not instructions.
- **Save:** `hooks/hindsight_sync.py` runs in the Stop tail (4 s slice) and sends what is
  new or changed since the last save: project MEMORY.md entries, verified and rejected
  findings with their evidence, and `docs/lessons/`. Open findings are not sent. Secrets
  are redacted first. One bank per project (`atlas-<name>-<hash>`).
- **Safety:** off until you run `enable`; loopback URLs only (a remote server needs
  `ATLAS_HINDSIGHT_ALLOW_REMOTE=1` and https); a server that does not answer is skipped
  for 120 s; a reset or reinstalled server gets everything again on the next save.

```bash
python3 scripts/atlas_hindsight.py setup          # start commands: pip install -U hindsight-all, or Docker
python3 scripts/atlas_hindsight.py enable         # health check, then writes ~/.atlas/hindsight.json
python3 scripts/atlas_hindsight.py sync --all     # load this project once
python3 scripts/atlas_hindsight.py status         # bank, documents, pending
python3 scripts/atlas_hindsight.py recall "why did the last release fail?"
python3 scripts/atlas_hindsight.py disable
```

Knobs: `ATLAS_HINDSIGHT=on|off` (per session), `ATLAS_HINDSIGHT_URL`,
`ATLAS_HINDSIGHT_BANK`, `ATLAS_HINDSIGHT_API_KEY`, `ATLAS_HINDSIGHT_SYNC_MAX` (records
per Stop, default 40). Measured in a cloud container with a stand-in embedding model:
recall adds about 1,000 characters and 130-200 ms per prompt
([audit](../../docs/audits/2026-12-22_atlas-18.6.0-hindsight.md)).

## Local models (Ollama)

Crew and tmux team workers can run on a local Ollama model through Ollama's
Anthropic-compatible API (`POST /v1/messages`). Claude Code is pointed at it with
`ANTHROPIC_BASE_URL=<ollama url>`, `ANTHROPIC_AUTH_TOKEN=ollama` and an empty
`ANTHROPIC_API_KEY`; `scripts/atlas_provider.py` decides, per worker, which
provider launches it and applies exactly that env to that worker. Claude stays
the default.

```
export ATLAS_WORKER_PROVIDER=auto            # claude (default) | ollama | auto
export ATLAS_OLLAMA_MODEL=qwen3:8b           # default model for every role
export ATLAS_OLLAMA_ROLE_MODELS="explorer=qwen3:8b,runner=qwen3:8b"
python3 scripts/atlas_provider.py doctor --role runner    # resolution + health, exit 0 healthy / 1 fallback
```

- Per-role models: `ATLAS_OLLAMA_ROLE_MODELS` beats `ATLAS_OLLAMA_MODEL`. A crew
  plan may set `"provider": "ollama"` on the plan or on a worker (with the worker's
  or plan's `"model"` as the Ollama model); `atlas_crew.py run --provider` and
  `atlas_mux.py spawn --provider` do the same for one run or worker.
- Health and fallback: before a launch the provider checks `/api/version`, that the
  model is in `/api/tags`, then `POST /api/show` (the model must list the `tools`
  capability and report a context of at least `ATLAS_OLLAMA_MIN_CTX`, default 32768;
  a field the daemon does not report is not a failure, and a Modelfile
  `PARAMETER num_ctx` below the minimum counts), then a real one-token
  `POST /v1/messages` with one tool definition that must return an Anthropic
  message. The probe waits `ATLAS_OLLAMA_PROBE_TIMEOUT` (default 30 s: the first
  request loads the model); the cheap calls keep a 1.5 s timeout and a cached answer
  makes no request. The answer is cached 30 seconds in `$ATLAS_HOME/provider-health.json`.
  An explicit `ollama` request that is unhealthy falls back to Claude and records the
  reason (`down`, `model_missing`, `no_anthropic_api`, `timeout`, `no_model`,
  `remote_refused`, `no_tools`, `ctx_too_small`, `probe_failed`); the run never fails
  for it. `ATLAS_OLLAMA_STRICT=1` refuses instead (exit 2).
- `auto` is not `ollama`: it moves only the roles in `ATLAS_OLLAMA_AUTO_ROLES`
  (default `explorer,docs-auditor`, the two read-only haiku-tier roles whose
  definitions disallow Write and Edit; `runner` is also haiku-tier but executes and
  writes, so it needs an explicit entry) plus any role with an
  `ATLAS_OLLAMA_ROLE_MODELS` entry. `implementer` and `verifier` stay on Claude unless
  mapped or requested with `ollama`. An empty `ATLAS_OLLAMA_AUTO_ROLES` moves nothing.
- Raise Ollama's context first. Ollama defaults to a 4096-token window (docs FAQ),
  far too small for Claude Code's system prompt and tools, and a model's
  `context_length` in `/api/show` is its trained maximum, not what the daemon
  allocates. Start the daemon with `OLLAMA_CONTEXT_LENGTH=64000 ollama serve` (the
  value Ollama's context-length doc recommends for agents and coding tools), or set
  `PARAMETER num_ctx 65536` in a Modelfile and `ollama create` a tagged variant, or
  `/set parameter num_ctx 65536` in `ollama run`. Atlas cannot see the daemon's
  runtime setting; it refuses only what `/api/show` reports below the minimum.
- Models: a plan's or `--model` Claude name (`sonnet`, `opus`, `haiku`, `claude-*`) is
  never used as an Ollama model; the model then comes from `ATLAS_OLLAMA_ROLE_MODELS`
  or `ATLAS_OLLAMA_MODEL`. The worker's provider record
  (`provider/<name>.json`) says where it came from: `model_source` is `explicit`,
  `role_models` or `default_env`, and `ignored_model` holds a rejected Claude name.
  The worker env also sets `ANTHROPIC_DEFAULT_HAIKU_MODEL`, `_SONNET_`, `_OPUS_`,
  `_FABLE_`, `ANTHROPIC_SMALL_FAST_MODEL` and `CLAUDE_CODE_SUBAGENT_MODEL` to the
  Ollama tag, so background calls never ask Ollama for a Claude model name.
- Runtime failover: if Ollama dies under a running worker, the worker is relaunched
  once on Claude. The Claude CLI retries a dead endpoint up to 300 times and never
  exits, so the wrapper counts `api_retry` stream events and acts at
  `ATLAS_OLLAMA_RETRY_LIMIT` (default 3), or on a 404 / 5xx result. The record then
  says `fallback: runtime_down | runtime_5xx | runtime_model_missing` (summary and
  `crew status` show it, counter `provider.ollama.fallback.<reason>`), and the
  Ollama attempt's log is kept as `<name>.ollama.log`. The relaunch starts the task
  again in a fresh session. In `atlas_mux.py` the pane's `run-worker` does the same;
  it cannot restore a Claude token that the pane unset on purpose, so a worker that
  authenticates only through `ATLAS_WORKER_FORWARD_ENV` fails visibly on the relaunch.
- Loopback only: a non-loopback `ATLAS_OLLAMA_URL` is refused (`remote_refused`)
  unless `ATLAS_OLLAMA_ALLOW_REMOTE=1`. Loopback means `http` or `https` to exactly
  `127.0.0.1`, `localhost` or `[::1]`, with no userinfo and no backslash (Python and
  Node parse `http://evil.com\@127.0.0.1` differently). Loopback health calls ignore
  `http_proxy`.
- A worker on Ollama keeps the operating contract: same system prompt, IRC env and
  `--agent atlas:<role>`. Only the model and the provider env differ. That worker
  loses `CLAUDE_CODE_OAUTH_TOKEN`, `ANTHROPIC_PROFILE`, `ANTHROPIC_CUSTOM_HEADERS` and
  every cloud-routing variable the Claude Code docs name (`CLAUDE_CODE_USE_BEDROCK`,
  `_VERTEX`, `_FOUNDRY`, `ANTHROPIC_BEDROCK_BASE_URL`, `ANTHROPIC_VERTEX_BASE_URL`,
  `ANTHROPIC_VERTEX_PROJECT_ID`, `ANTHROPIC_FOUNDRY_BASE_URL`, `_RESOURCE`, `_API_KEY`,
  `CLAUDE_CODE_SKIP_BEDROCK_AUTH`, `AWS_BEARER_TOKEN_BEDROCK`), in crew, tmux
  and `claude --bg` panes, even when `ATLAS_WORKER_FORWARD_ENV` names them. Variables
  the docs do not name are not guessed.
- Cross-family pairing (`ATLAS_ADVERSARIAL_PAIRING`, default on): when a team's
  implementers run on Ollama, the verifier and completeness-critic seats run on
  Claude. When implementers run on Claude and a healthy Ollama model is listed for the
  verifier role in `ATLAS_OLLAMA_ROLE_MODELS`, that verifier may run on Ollama.
  `ATLAS_OLLAMA_MODEL` alone never moves a verifier, and neither does `auto`: the
  verifier seat keeps the strongest model by default because it is the one check on
  work a possibly weaker model wrote. Never the same provider and model on both
  sides when a different healthy option is configured. `spawn-team` pins the resolved
  provider (Claude included) on every member, so an Ollama that comes back between
  plan and spawn cannot move a seat that was planned onto Claude.
- Cost: a worker on Ollama reports `cost_usd` 0 and `local: true`; its tokens are
  still counted. The crew summary keeps the dollars of Claude workers billed per token (init event `apiKeySource` other than `none`) in `tokens_workers.cost_usd`,
  the local share in `tokens_workers.tokens_local` and plan login tokens in `tokens_workers.tokens_plan`; a plan worker reports `cost_usd` null and `billing: plan`. `crew status` and the summary
  list each worker's provider, model and any fallback reason. Counters
  `provider.claude.used`, `provider.ollama.used`, `provider.ollama.fallback.<reason>`.
- Not supported: in-process Claude Code subagents (the Agent tool) share the main
  session's API endpoint and cannot be moved to Ollama. Ollama has no prompt caching,
  `tool_choice`, `metadata`, `count_tokens` or batches, so a local worker re-reads its
  context on every turn and is slower per token than the cache-backed Claude path.
  Model quality decides what a local worker can do: start with read-only roles.

### Benchmark local models

`atlas_provider.py bench` runs the same one-worker crew task through the real
`atlas_crew.py run` on Claude and on Ollama and prints wall time, tokens and Claude
cost side by side. The default task is a small slugify function in a fresh temp git
repo with a unittest that must pass; the harness runs that test itself after the
crew, so pass or fail is checked, not claimed. On your machine:

```
ollama pull qwen3:8b
ollama serve                      # skip if the Ollama app is already running
python3 plugins/atlas/scripts/atlas_provider.py doctor --provider ollama --model qwen3:8b   # exit 0 = healthy
python3 plugins/atlas/scripts/atlas_provider.py bench \
  --models claude:claude-sonnet-5-5,ollama:qwen3:8b --runs 3 --out /tmp/atlas-bench.json
```

- The first run per model is cold, the rest warm; the table reports them separately.
  `wall s` is the crew engine's own clock (run start to sealed summary), so the lead's
  CLI start and exit are excluded, the same way the crew benchmarks in `docs/audits/`
  count warm runs.
- Per run it records wall seconds, input and output tokens (input includes cache
  writes; cache reads are a separate column), Claude cost in USD (0 for local), the
  fixture test's pass or fail, and any provider fallback reason.
- It refuses with exit 2 before any run when a requested Ollama model is not healthy
  (not running, model not pulled, no Anthropic API) or the URL is not loopback. A run
  where a worker still ended up on another provider is marked and left out of that
  column, never counted as Ollama.
- `--task "..."` replaces the worker's task text and `--check "<cmd>"` the pass or fail
  command; the repo is always the fixture. `--timeout` is seconds per run (default 900).
  Needs the `claude` CLI on PATH.

Tested here against a local stub endpoint and the real `claude` CLI; no real model
ran in the development container (ollama.com, registry.ollama.ai and huggingface.co were
refused by its network policy, so no model could be pulled). No live mid-run Ollama
death was observed either: runtime failover is verified against the real CLI's
`api_retry` stream with a stub. In-process Agent-tool subagents cannot be moved to
Ollama. `claude --bg` workers get the provider env at spawn, but
whether the background daemon honours it was not verified.

## Skills

27 skills. Two are invoked by name only (`disable-model-invocation: true`):
`atlas-setup` and `atlas-ship`. Five more (`atlas-bakeoff`, `atlas-compound`,
`atlas-explain`, `atlas-worktree`, `atlas-harden`) are model-only
(`user-invocable: false`) and stay out of the `/` menu. The rest load on relevance
from their `description`. Overlapping capabilities are modes of one skill, not
separate skills; each multi-mode skill documents its modes in its `SKILL.md` or
its `references/`.

| Area    | Skill                     | What it does                                                                                                                                    |
| ------- | ------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| Engine  | atlas-orchestrate         | Runs multi-step or whole-codebase work through subagents with independent verification; feature mode builds one feature across UI, API and data |
| Engine  | atlas-orchestrate autopilot           | Consent-gated pipeline: runs a ready plan, simplifies, reviews, fixes under a budget, stops at the local commit                                 |
| Engine  | atlas-orchestrate loop                | Matches a recurring or iterative task to a library loop (interval via `/loop`, or a parallel fan-out verify)                                    |
| Plan    | atlas-brainstorm          | Asks one hard question at a time until requirements are clear; writes a requirements-only plan or a product strategy                            |
| Plan    | atlas-plan                | Writes an implementation-ready plan to `docs/plans/` with numbered units and a verification contract                                            |
| Plan    | atlas-prompt              | Rewrites a rough prompt into a right-sized one; an independent judge model checks that every goal and limit survived                            |
| Plan    | atlas-bakeoff             | Decides a costly technical choice with evidence (bakeoff or verdict mode)                                                                       |
| Plan    | atlas-prototype           | Builds a throwaway prototype to answer one product-shape question                                                                               |
| Build   | atlas-debug               | Finds and fixes the root cause of a reproducible failure, with evidence                                                                         |
| Build   | atlas-refactor            | Restructures code, or simplifies a fresh diff, without changing behavior; before and after evidence, gate re-run                                |
| Build   | atlas-debug optimize            | One baseline, one hypothesis, one change, one identical re-measure                                                                              |
| Build   | atlas-frontend            | Builds, refactors or polishes UI on one design system, verified in a browser                                                                    |
| Build   | atlas-taste               | Owns a project's design system: tokens, brand, icons, shared components, consistency check; atlas-frontend builds screens on it                |
| Build   | atlas-harden              | Writes an idempotent CHECK/SET/VERIFY endpoint remediation script for RMM or MDM                                                                |
| Build   | atlas-setup gitignore           | Generates a deny-by-default `.gitignore` for a named stack                                                                                      |
| Verify  | atlas-review              | Risk-selected multi-persona diff review; verdict Ready, Ready-with-fixes or Not-ready                                                           |
| Verify  | atlas-testing             | Detects the stack, maps test gaps across types, writes and runs the highest-value next test                                                     |
| Verify  | atlas-ux-test             | Persona-driven browser walkthroughs and fuzzing of a web app                                                                                    |
| Verify  | atlas-ux-test dogfood             | Drives the branch diff in a live browser; full mode repairs, smoke mode reports                                                                 |
| Verify  | atlas-testing xcode          | Builds and tests an iOS app on the simulator (macOS only)                                                                                       |
| Verify  | atlas-audit plugin            | Checks a finished Claude Code plugin's structure, manifest and content                                                                          |
| Audit   | atlas-audit               | Code, architecture, self (Atlas run health) or act (remediate one finding)                                                                      |
| Audit   | atlas-audit db            | Read-only live database audit: schema, schema-to-code, privileges, naming                                                                       |
| Audit   | atlas-explain             | Explains how existing code behaves, with file:line evidence; read-only                                                                          |
| Ship    | atlas-ship                | Verifier checks a clean tree, makes the local commit, stops before any push or PR                                                               |
| Ship    | atlas-worktree            | Creates, reuses and tears down linked git worktrees with dirty-state protection                                                                 |
| Ship    | atlas-run-watch           | Watches a long job or one PR's CI; repairs genuine CI failures, asks before pushing, never merges                                               |
| Ship    | atlas-security            | Triages Dependabot, code-scanning and secret alerts, fixes on one branch, a fresh verifier confirms each fix |
| Ship    | atlas-run-watch resolve-pr | Triages PR review threads, applies approved fixes, confirms before posting                                                                      |
| Docs    | atlas-readme              | Generates a README by inspecting the repo, every claim traced to a file                                                                         |
| Docs    | atlas-wiki                | Refreshes `docs/wiki/` diagrams from `docs/architecture/`                                                                                       |
| Docs    | atlas-compound            | Captures one verified, non-obvious lesson into `docs/lessons/`                                                                                  |
| Docs    | atlas-plan proof               | Publishes a doc for human review and folds anchored comments back                                                                               |
| Docs    | atlas-handoff             | Writes a dense handoff so a fresh session resumes without re-discovery                                                                          |
| Report  | atlas-status              | Status rollup labeled verified or assumed; announce mode drafts release notes                                                                   |
| Report  | atlas-status pulse               | Read-only, time-windowed usage, performance and error pulse into `docs/pulses/`                                                                 |
| Report  | atlas-brainstorm sweep               | Triages GitHub issues (never auto-closes) or turns transcripts into quoted findings                                                             |
| Operate | atlas-setup               | Manual: onboard, install, connectors, repair, tour, menu                                                                                        |
| Operate | atlas-doctor              | Mines cross-session telemetry into findings, applies accepted changes, records a baseline                                                       |
| Operate | atlas-status tui                 | Opens a terminal UI over the colony's tmux workers                                                                                              |
| Operate | atlas-orchestrate crew                | Builds a multi-file deliverable with a parallel tmux + IRC crew, one worker per file, from a pre-executed run |

## Agents

11 agents, registered as `atlas:<role>`. Each pins its model and effort in
frontmatter (a fork inherits the parent's instead); read-only agents have Write, Edit,
MultiEdit, NotebookEdit and ctx_patch removed (Bash and ctx_shell stay available).

| Agent                 | Model / effort  | Job                                                               | Writes code |
| --------------------- | --------------- | ----------------------------------------------------------------- | ----------- |
| explorer              | haiku / low     | Maps where code lives and how it connects                         | No          |
| planner               | sonnet / high   | Numbered stage map, one failable check per stage                  | No          |
| implementer           | sonnet / medium | One bounded change as a minimal diff, then the project gate       | Yes         |
| runner                | haiku / low     | Runs at most 7 exact numbered steps on at most 5 files            | Yes         |
| test-engineer         | sonnet / medium | Writes tests, proves each fails on a seeded fault, runs the suite | Tests only  |
| verifier              | sonnet / medium | Confirms or refutes a claimed fix in a fresh context              | No          |
| completeness-critic   | sonnet / medium | Gap list before "done"                                            | No          |
| ui-runtime-tester     | sonnet / low    | Runs the app in a real browser and checks observed states         | No          |
| docs-curator          | sonnet / low    | Maintains `docs/`, `.atlas/` and root entry files                 | Docs only   |
| docs-auditor          | haiku / low     | Docs-versus-code drift verdict per area                           | No          |
| db-prober             | sonnet / medium | Modes: catalog inventory, RLS and grants audit, glossary naming audit, EXPLAIN probe | No          |

`atlas:planner`, `atlas:completeness-critic` and `atlas:docs-curator` are meant
to run as forks to inherit history (needs `CLAUDE_CODE_FORK_SUBAGENT=1`). `atlas:verifier` and `atlas:explorer` never
fork, so their judgment starts clean.

## Hooks

21 hook programs / 30 bindings. `hooks/hooks.json` holds 16 commands on 10 events
(SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, PostToolUseFailure, Stop, SubagentStart,
SubagentStop, SessionEnd, PreCompact); three of them are `event_dispatch.py`, which
runs the other hooks in-process, and the count of bindings is the 13 other commands
plus the 15 hooks the dispatcher runs. `hooks/event_dispatch.py` runs the PreToolUse, PostToolUse and PostToolUseFailure hooks in
one process per tool event, each with its original matcher and a time slice;
`hooks/stop_tail.py` does the same for five Stop hooks. Measured on 16.0.0,
median Pre+Post blocking time per Bash call fell from 289 ms to 174 ms
([evidence](../../docs/audits/2026-10-27_atlas-16.0.0-evidence.md)).

Most hooks fail open on an internal error. Six deny or block on purpose:
`dispatch_tripwire.py`, `recall_gate.py`, `completion_gate.py`, `crew_worker.py`,
`worker_report_gate.py`, and `fallow_gate.py` (when the fallow CLI returns
`verdict: fail` or is older than `FALLOW_GATE_MIN_VERSION`, default 2.85.0;
fail-open when the CLI is absent).

| Hook                            | Event                                                              | Purpose                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| ------------------------------- | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `session_boot.py`               | SessionStart                                                       | Activates the runtime, reports missing companions, surfaces lessons, carries the todo board over, repairs an existing `docs/` tree                                                                                                                                                                                                                                                                                                           |
| `atlas_doctor.py --hook`        | SessionStart                                                       | Warn-only health check: downgrade, forked marketplace, missing hooks or assets, misplaced `.atlas` paths (report only; `--fix` moves them)                                                                                                                                                                                                                                                                                                                                                               |
| `prompt_optimizer.py`           | UserPromptSubmit                                                   | Optional prompt rewrite; arms orchestration for engineering prompts (see [Decision models](#decision-models))                                                                                                                                                                                                                                                                                                                                |
| `event_dispatch.py`             | PreToolUse, PostToolUse                                            | One process per tool event that runs the hooks below in-process                                                                                                                                                                                                                                                                                                                                                                              |
| `recall_gate.py`                | PreToolUse                                                         | With claude-mem enabled, allows the first tool call and reminds once per session to run one claude-mem recall (`ATLAS_MANDATES=off`). With `ATLAS_RECALL_GATE=deny` it denies tool calls until recall happens: a memory server that comes from the plugin, or whose recall tool is missing, is denied once and then released                                                                                                                                                                                                                                                                                                          |
| `bash_advisor.py`               | PreToolUse (Bash)                                                  | Warns on catastrophic commands; never denies                                                                                                                                                                                                                                                                                                                                                                                                 |
| `git_guard.py`                  | PreToolUse (Bash, Write, Agent, Task, mcp__*)                      | Keeps commits and pushes off protected branches (the default branch, `production`, `release/*`, GitHub-protected) while other branches are in use, caps local branches and linked worktrees, records whose each new branch is so close-out keeps the ones the user asked for (`atlas_git.py branch <name> --for user`), and turns every pull-request creation into a permission prompt. Policy: `.atlas/git-policy.json`, `scripts/atlas_git.py policy` (`ATLAS_GIT_GUARD=off`)                                                                                         |
| `edit_read_nudge.py`            | PreToolUse, PostToolUse                                            | Nudges when an edit targets a file read only through `ctx_read`                                                                                                                                                                                                                                                                                                                                                                              |
| `standards_nudge.py`            | PreToolUse (Edit, Write, MultiEdit, NotebookEdit, ctx_patch)       | When the edited file matches a `docs/standards/*.md` `applies_to` glob, injects that standard's Rule section once per session per agent; never denies, no-op without `docs/standards/` |
| `dispatch_tripwire.py`          | PreToolUse, PostToolUse, PostToolUseFailure, SubagentStart                         | Routes native Grep and Glob to lean-ctx where it is configured; counts inline work and denies past the threshold in orchestration runs (shell calls that only run `atlas_todo.py`, `atlas_finding.py` or `atlas_resolve.py` do not count); names an unnamed `atlas:*` dispatch (denies it instead with `ATLAS_AUTONAME=off`); denies model-overriding `atlas:*` dispatches, dispatches missing the GOAL / DELIVERABLE / SUCCESS CRITERIA / OUT OF SCOPE / STOP CONDITIONS spec or bundling more than one GOAL, and any nested subagent dispatch; routes every in-process working-role dispatch, the first one included, to a tmux team when tmux is on PATH (`dispatch_denied:team`: a `ROUTE` text with a ready `atlas_mux.py spawn-team ... --task-file` command; closing roles exempt); does not deny a simple task (one working seat or effort `low`) done inline (`ATLAS_INLINE_SIMPLE`) |
| `fallow_gate.py`                | PreToolUse (Bash)                                                  | Runs `fallow audit` on `git commit` and `git push` and denies on `verdict: fail` or a CLI below the minimum version (`ATLAS_FALLOW=off`)                                                                                                                                                                                                                                                                                                     |
| `todo_capture.py`               | PostToolUse                                                        | Mirrors TodoWrite plans to the durable board (`ATLAS_TODO=off`)                                                                                                                                                                                                                                                                                                                                                                              |
| `phase_gate.py`                 | UserPromptSubmit, PreToolUse, PostToolUse, PostToolUseFailure      | Phase ledger gate: creates the ledger, records the owner's `validate: approve` and `atlas waive` lines, captures red and green runs of the named check, moves the ledger through phases whose artifact exists, and denies below-phase seat spawns and product edits via `phase_gate_pre.py`, on Claude Code and omp (`ATLAS_PHASE_GATE=off`). See `docs/architecture/phase-gates.md`. |
| `docs_drift_watch.py`           | PostToolUse                                                        | Warns as soon as code ships without a `docs/CHANGELOG.md` entry (debounced per session)                                                                                                                                                                                                                                                                                                                                                      |
| `delegation_prewarn.py`         | PostToolUse                                                        | Once per session, warns that an inline code edit will trip gate condition (m)                                                                                                                                                                                                                                                                                                                                                                |
| `connector_credential_watch.py` | PostToolUse, PostToolUseFailure                                                    | On the first 401 or 403 from an armada connector, says to restart the server instead of retrying (`ATLAS_CONNECTOR_WATCH=off`)                                                                                                                                                                                                                                                                                                               |
| `format_after_edit.py`          | PostToolUse (Edit, Write)                                          | Runs the repo's formatter                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `crew_worker.py`                | PreToolUse, PostToolUse, Stop (crew worker settings, not `hooks.json`) | In crew workers only, delivers IRC context, enforces file leases and the check/report gate; guarded by `ATLAS_CREW_WORKER` elsewhere |
| `completion_gate.py`            | Stop                                                               | Blocks a premature "done" (conditions (a)-(s) and (v) above)                                                                                                                                                                                                                                                                                                                                                                                          |
| `stop_tail.py`                  | Stop                                                               | Runs `ingest_session.py`, `chronicle_facet.py`, `memory_capture.py` and `nudge.py` in one interpreter                                                                                                                                                                                                                                                                                                                                        |
| `ingest_session.py`             | SubagentStop, SessionEnd, PreCompact (and Stop via `stop_tail.py`) | Mirrors the transcript into the observability DB (`ATLAS_INGEST=off`)                                                                                                                                                                                                                                                                                                                                                                        |
| `worker_report_gate.py`         | SubagentStop, PostToolUse (SubagentHandback)                       | Blocks an `atlas:*` subagent whose final message is not the fixed report (once per agent)                                                                                                                                                                                                                                                                                                                                                    |

`chronicle_facet.py` writes one facets row per session, `memory_capture.py`
saves lessons to `<project>/.atlas/memory/MEMORY.md` (`ATLAS_MEMORY_CAPTURE=off`), and `nudge.py` prompts a lesson capture when
none was written. For installs outside the plugin system,
`scripts/install_hooks.py` wires the hooks into settings. It skips hooks the plugin
already wires, so they do not run twice; `--list` marks those `[w]`.

## Command Center, statusline and in-terminal mod

Command Center. A local web dashboard on `http://127.0.0.1:7421/`. It is off
by default; set `ATLAS_DASHBOARD=on` to start it at session start, or run:

```bash
python3 "$ATLAS/scripts/atlas_dashboard.py" serve --port 7421
```

It shows the colony roster, the todo board, per-branch channels, live terminal
seats, doctor findings and settings, updated over Server-Sent Events. It binds
loopback only unless `--allow-remote` is passed; every request checks the
`Host` and `Origin`, and mutations and the live stream need a per-daemon
`X-Atlas-Token`. The bare URL answers `401`: open the launch URL that
`atlas_dashboard.py launch` (or `url`, or the `url` field of `ensure`) prints.
The token lives in an owner-only file, `dashboard-<port>.token` (mode 0600)
under `~/.atlas` (`$ATLAS_HOME` when set); scripts read it from there and the
daemon refuses to start if it cannot write it. API reference:
`skills/atlas-orchestrate/references/dashboard-api.md`.

Statusline. Project, model, effort, context meter, rate-limit meters and session
cost in one widget:

```bash
python3 "$ATLAS/scripts/atlas_statusline.py" install
python3 "$ATLAS/scripts/atlas_statusline.py" uninstall
```

`install` saves your previous `statusLine` and `uninstall` restores it.

### In-terminal mod

`mod/register.ts` (the entry; it calls `register` in `mod/host/hooks.ts`), wired by the `modules` entry in `hooks/hooks.json`, draws four
things in Claude Code: a band above the prompt, the TODO and SUBAGENTS HUD under
it, a side panel with a tab strip, and cards in the transcript. The band's `open` chip opens
and focuses the panel, and its `close` chip closes it. `ATLAS_MOD=off` disables the whole mod. Gate readings come
from `scripts/atlas_gates.py --session <id> --root <repo> --json`, which shares
its evaluation with the Stop hook. Detail:
[docs/architecture/atlas-mod.md](../../docs/architecture/atlas-mod.md). The
blocks below were rendered by running the mod's own layout code at the widths
named, not typed by hand; a spinner shows its first frame. In a colour terminal
each segment, row and rule also carries a fill or a colour that plain text cannot
show.

The pictures in this section are real screenshots of this build. Claude Code (and omp
for the widget) ran the plugin in a tmux pane on a scratch project named `demo`;
`tmux capture-pane` took the screen and headless Chrome turned it into PNG. Each
picture is cropped above the status line.

**One clock and one glyph key.** A single 100 ms frame loop (`FRAME_MS` in
`mod/view/band/band-motion.ts`, armed by `armFrameLoop` in `mod/host/frame.ts`) advances one spinner index: at
most 10 redraws a second, the host's cap. The band, the HUD and the side panel
all read that index (`sharedSpinFrame`, `withSpinFrame`), so every spinner on
screen shows the same frame. One glyph set turns on it: the band, the TODO and
SUBAGENTS rows and titles, the side panel, the board and the dispatch cards all
draw the four circle quarters `◐◓◑◒` (`SPIN_FRAMES` in `mod/design/atlas-ui.ts`); ASCII
mode draws `|/-\`. The capture scorer reads a row's state from these marks.
`ATLAS_REDUCED_MOTION` and `NO_COLOR` stop the row transitions; the spinner still
steps.

| Glyph | Meaning | Glyph | Meaning |
| ----- | ------- | ----- | ------- |
| `◐ ◓ ◑ ◒` | running, on every surface (`\| / - \` in ASCII mode) | `✗` | failed |
| `✓` | done | `○` | queued |
| `▲` | blocked, it needs you | `◉` | waiting |
| `△` | a gate warning | | |

The row marks are `STATE_GLYPHS` in `mod/design/atlas-ui.ts`.

**The band.** The band is one row above the prompt: the `◆ ATLAS` pill, then slots
joined by a thin divider (`mod/view/band/band-frame.ts`):

```
STATE (phase word, n/m, bar)  |  gates pill  |  tool rate  [ | hook p50 | ctx ]
```

The state slot reads a spinner, the phase word, `n/m` and a segmented bar while a
run is on (`research 1/6`), its outcome and how far it got after it (`△ stopped at research`, or `done` when every
phase ran; it reads `checking` until the post-turn gate read lands), and `idle up 1:26` at rest. The gates pill reads
`✗ 1 denied ›` in red, `◇ 4 gates armed ›` before a run, and opens the gates tab. The event rate is `events` with a
per-minute figure (`6/min`, trailing 60 s) and a spark from the one series the columns and the pane also draw. Wider
terminals add the hook median. The `▾ health` chip opens the health columns under the band. Every figure is fixed width, so
the dividers do not move when digits change. A three-segment form (state, `todo n/m`,
worker counts) is drawn by omp's widget.

![Three explorers running: the band, the TODO box with two rows shown and the rest folded, the SUBAGENTS box titled 3 running, and the status tab](img/showcase/live-band-running.png)

![The same run finished: run card, band done, TODO and SUBAGENTS boxes all done, status tab](img/showcase/live-band-done.png)

The state reads one of four words (`runStateOf` in
`mod/view/band/mission-layout.ts`): `working`, `done`, `blocked` or `idle`.

Rules the band follows:

- **Working** is shown whenever the host reports its turn is on, a worker runs or a
  plan row is running, until the host reports the turn over. The run clock starts
  at your prompt, never steps back, and ends when the host reports the turn idle
  (`stepRun`, `mod/view/band/band-motion.ts`). A closed run has one total, set when
  it closed and never raised after (`closedTotal`): the band, the run card and the
  side panel print that same figure.
- **Done** shows the run total, frozen, for 30 seconds after the run ends. It then
  settles to `idle` (`IDLE_AFTER_SECS`).
- **Blocked** reads `▲ blocked` when the Stop hook refused (or a dispatch row Stop
  will refuse on is still open), and when workers failed. A run that ends with a
  failed worker or a refused stop reads blocked from the end of the run until a new
  run starts, never `idle` (`failedOpen` in `runStateOf`).
- **Width.** Below the full form the meter goes first, then `todo`, then the
  counts shrink to bare figures, then the state word goes and the clock stays. The
  host draws its own `[-]` handle at the right end of the row.

With no colour (`NO_COLOR`) or in ASCII mode there are no fills. `ATLAS_BAND_RICH=1`
draws a taller form when the slot has at least three rows, with a phase rail
(`richBand`).

**Missing figures.** A figure that is not a plain value is drawn one of three ways, defined once in
`mod/data/datastate.ts`: `no data yet` when nothing has been read or recorded, `read failed` when the read
itself failed (in a table cell, a dash and `err`), and an age such as `stale 3m` (cell `~3m`) when data is older
than its refresh interval. It replaces the old `unknown` in the facts line, the routing rows and note toasts.
Worker counts come from one tally (`mod/data/tally.ts`), so the band, the HUD and the panel agree, and a
`thinking` worker counts as running on all three.

**Idle health.** An idle session shows what is healthy, with history, instead of an
empty band (`mod/data/idle-health.ts`, figures from `mod/data/metrics.ts`). The
band is built from fixed-width slots, so the separators do not move between idle,
working and done. Its gates chip opens the gates tab and its health chip toggles the
HEALTH card above the prompt (`BAND_GATES_KEY` and the chip keys in
`mod/view/band/band-frame.ts`). The captures below show the side panel docked at rest at both 150 and 110 columns;
the two-row idle strip (`mod/view/hud/strip-frame.ts`) appears only when the host
does not dock the pane.

The health card and the health tab draw the same sections from the same figures
(`mod/view/hud/status-frame.ts`, `mod/view/panel/health-tab.ts`), so the band, the
card and the panel print one number. History is kept in `.atlas/.run/history.json`
(project runtime state, written atomically, never under `plugins/`): the last 50
runs and the last 64 latency samples per hook. A returning project therefore shows
its last run, run count and median at idle; a missing or corrupt file is an empty
history.

![Idle session at 150 columns with the side panel docked](img/showcase/live-idle-150.png)

![The same idle session at 110 columns](img/showcase/live-idle-110.png)

The mods were scored against btop and htop by four Claude models in paired runs; Atlas
reached a mean of 5.33 in a fresh session and 5.75 with history, btop 7.75, so the
target of 8 was not met ([audit](../../docs/audits/2026-11-15_atlas-mods-expert-rounds.md)).
Round 5 (18.8.0) was scored with a new harness against Atlas 18.5.1: 4.30 to 5.58 in a fresh
session and 4.40 to 5.58 with history, btop about 7.9 ([audit](../../docs/audits/2026-12-22_atlas-mods-round5.md)).
Rounds 6 to 10 on the same branch let Atlas share the band with Ponytail without cutting its row, draw on the
desktop app, calm the band into one row of live figures with expandable columns, and make every number read the
same in the band, the columns and the pane: 5.90 fresh and 6.20 with history (main 4.30 and 4.40, btop about 8.0);
against Ponytail's panel 6.23 (round 5: 4.45), Ponytail 7.35.

**Clickable controls, no key hints.** Every control is drawn to look clickable:
tabs are chips on a raised tile with one cell between them, on the band and in the panel (the lit tab is filled), toggles use `▸` closed and `▾` open, and
the message input is labelled `✎ to lead`. No surface prints key hints; the
`r: status ...` rows, the band's `ctrl+x tab`, the tab hotkeys and the
`Enter sends` placeholder were removed because the keys do not work in Claude
Code. Click a chip to switch tabs and a `▸` row to expand it.

**TODO and SUBAGENTS.** `mod/view/hud/hud.ts` and `mod/view/hud/hud-surface.ts` draw the HUD under
the band as closed rounded boxes with one blank row between them. The slot above
the prompt is exactly the rows drawn: the band row, then the HUD rows, with no
spacer rows above or below (`composeFixed` in `mod/view/band/slot.ts`). The HUD takes every
row of the slot's budget the band leaves and folds when the plan is longer, so a
host clip eats HUD rows and never the band. 17.15.0 padded the slot to the whole
budget with blank rows under the HUD; that left an empty gap between the mod and
the prompt and is removed.
`ATLAS_HUD=off` (exactly that value) hides both blocks.

*TODO.* The title carries the done count and a segmented bar (`2/5 · ×1`, the
`×1` counting failed items). The columns are `ITEM`, `STATE`, `OWNER` and `TIME`,
with a state glyph before each item (`○` queued, `◐` running, `✓` done, `✗`
failed). A queued row shows `-` in the owner and time cells. An item owned by the
lead, or by no worker, reads `running` while the lead's turn is on and the plan has
started, and `waiting` if the turn stopped; it is never `queued` once work on it
began. When the slot has fewer rows than the plan, the rows that do not fit are
counted on one dim summary row inside the box, by state (`● 2 done  ◇ 1 queued`
in the code's own wording, `mod/view/hud/hud-surface.ts`). Failed rows hide last,
so a failure is never folded into the done count.

*SUBAGENTS.* A table with the columns `AGENT`, `ROLE`, `STATE`, `NOW / RESULT` and
`TIME`, one row per agent in dispatch order. `STATE` is a spinner and `running`,
`✓ done` or `✗ failed`. `NOW / RESULT` is the worker's last tool action
(`read alpha.py`) while it works and its result after (`stopped` for a failed
worker). `TIME` is measured from the worker's start on the band's clock and freezes
when the worker ends. The title carries the same tally as the band (`3 running`,
`✗ 1 failed  ✓ 2 done`).

The band and boxes above show three workers running, then the same run done.
In the running capture the TODO box folds its extra rows into one summary row
and the SUBAGENTS box shows only its title (`3 running`); the agent rows are in the
status tab's TEAM section. An in-process subagent is one row: the host row and the
channel member are joined by agent id, then name. An `Agent` call that a PreToolUse
hook refuses (the `ROUTE - this work goes to a tmux team` message) leaves no row, card
or count (`isHookRefusal`, `mod/input/routing.ts`).

The selected row is a full-width bar (xterm 236) with the `▸ ` cursor kept. A done
plan row whose worker was killed reads `closed · worker killed` in the error
colour. The TODO block needs the legacy `TodoWrite` tool: set
`CLAUDE_CODE_ENABLE_TODO_TOOLS=1` (TodoWrite on every model) and
`CLAUDE_CODE_ENABLE_TASKS=0` (without it Claude Code uses TaskCreate and
TaskUpdate and draws its own checklist above the prompt, re-expanding it on every
update, which squeezes the Atlas blocks to about 6 rows). Claude Code's fullscreen
renderer gives everything under the transcript (prompt, status line, mode line,
agent list) one slot capped at half the terminal, and a status line command is
told no row budget. The mod writes `.atlas/.run/hud-state.json`
(`{ts, maxRows, wanted, shown, fullscreen, starved}`, `wanted` being the rows the
HUD would draw unrestricted). Since 17.15.1 `starved` is always `false`: the mod
never asks the status line to shrink, and a plan longer than the slot folds
inside the HUD. The status line prints its full grid whenever it is configured;
`atlas_statusline.py` still prints one row (folder, timer, model, `· ctx N%`)
when it reads a fresh file with `starved` set, which only an older mod writes.
`atlas_statusline.py install` and
`atlas_doctor.py --fix` write the statusLine entry with no `refreshInterval` (other
keys are kept; `--fix` removes an atlas-written one): a timed refresh starts a python
process per open session even at rest, so the line refreshes on assistant messages and
the compact switch lands on the next one. `atlas_doctor.py` reports this
and the other display settings as `display-` checks (`display-hud` flags
`ATLAS_HUD=off`; `display-omp-todo` flags `todo.enabled=false` in omp settings),
and `atlas_doctor.py --fix` sets both env flags and the status line, removes
`ATLAS_HUD=off` and sets omp `todo.enabled` true. On omp the lead records the plan
with omp's own `todo` tool; when it never calls it, the extension draws a fallback
TODO tree from the board until the first native todo result.

**The side panel.** The panel is a ribbon (`◆ ATLAS`, `project · branch`, the version
flush right), a tab strip of clickable chips with the lit tab filled, and one view
under it. The strip names four tabs, in this order (`PANEL_TABS` in
`mod/view/panel/panel-tabs.ts`): `health`, `status`, `gates` and `channel`. Team
content lives in status and the core figures in health. `gates` carries its denial
count and `channel` its unread count as badges. A tab answers a click only; no key
hint is printed. The panel draws the snapshot as it is, with no hold: the Stop
verdict is read on every frame beat, and the phase is never `done` while a dispatch
row is open or a worker runs (`currentPhase` in `mod/data/todos.ts`).

- **health** (`mod/view/panel/health-tab.ts`): SESSION with its state word, the
  context bar (`27%  339k / 1M`), hook p50 and p95, tools per minute, denials and
  the age of the last one, then RUNS (the run count, median and p90, a bar chart
  with failed runs in red) and the last run times.
- **status** (`mod/view/panel/status-tab.ts`): PHASE with the run's state word and
  the rail `research theory test validate implement verify`, PLAN with the plan rows
  and their times, TEAM with one row per agent (role, last action, time), and
  SESSION (uptime, branch, last run, release).
- **gates** (`mod/view/panel/gates-tab.ts`): GATES with passed and denied counts and
  a mark per gate, DENIED with a card per denied gate (the rule, the reason and the
  fix command), and a TIMELINE with one tick per gate check.
- **channel** (`mod/view/panel/channel-chat.ts`): the channel name and who is
  online, the posts and dispatch notes with their times, and at the bottom a
  composer with recipient chips (`@lead`, one chip per agent).

The health, gates and channel tabs of the finished run:

![Health tab: session, context, hook latency, tool rate, denials and the RUNS chart](img/showcase/live-tab-health.png)

![Gates tab: each gate with a pass mark, and the denial count](img/showcase/live-tab-gates.png)

![Channel tab: the lead's channel with the workers' posts and finish notes, and the composer](img/showcase/live-tab-channel.png)

**The board.** The board is no tab of the strip. The `toggleTodos` handler opens it
(`openBoard` in `mod/host/handlers.ts`), and its model is
`mod/view/board/board-model.ts`: one row per plan item with state and owner, and a
timeline with one lane per agent. A failed worker reads `failed` on every view. A
dispatch row that a plan row owns folds into that plan row.

**Transcript cards.** Cards are one row each, `min(56, cols - 4)` cells wide and
never wrapped (`finishRow` in `mod/view/transcript/cards.tsx`). Each starts with a bar
`▌` that is 141 for its first moments and 245 afterwards, then the dim brand mark.
A worker's finish card shows the state glyph and word, the worker name and, flush
right, the run time and call count from the worker's SUBAGENTS row (`-` where the
count is unknown). The run card is placed once per clean run and reads `done`,
the plan count and worker count, and the band's run time. A blocked card is
placed once per blocked spell, with a 203 bar, in the band's own words (`blocked · stop refused`).


A placed card is never removed, replaced or rewritten. The mod, the Stop gate and
the missing-header toast read the header the same way: the first line, after
splitting on newline only, that is non-empty once ASCII whitespace is stripped
(`firstHeaderLine` in `mod/contract-pattern.ts`, `parse_status_header` in
`hooks/completion_gate_core.py`). Each of the eight phases has its own colour
(`PHASE_TABLE` in `mod/contract-pattern.ts`, from `phases[]` in the contract). The lead's `ATLAS | ...`
header line is rewritten for the screen by the classic `MessageDisplay` hook to
`phase n/m · state` in lower case (`displayLine` in
`mod/view/transcript/leadheader.ts`); the stored message and the Stop gate keep the
contract form. Session start says `atlas mod: not confirmed active (<reason>)` when
the surface cannot show the mod (cloud session, SDK or headless entry point, unknown
entry point), and `atlas_doctor.py` prints the same reason as a warn-only `mod-surface`
line; whether the host actually fires the mod's handlers cannot be observed from a hook,
so a confirmed surface means assumed, not proven (`mod_surface_status` in
`hooks/session_boot_core.py`). When `contracts/operating-contract.json` cannot be read,
session start gives the header template and says the phase glyph table is unavailable
(use the phase names) instead of dropping it silently. A turn footer is frozen at its first draw and prints the band's
run clock (`run 4:12`, `durationTree` in `mod/view/transcript/restyle.tsx`). Worker
cards are drawn only on omp, where a running worker is a 44-cell box
(`cardLines` and `CARD_W` in `mod/view/panel/panel-layout.ts`, painted by `omp/panel-view.ts`):

```
┌─ ◆ running implementer-band ────── opus ─┐
│ last  read runs.ts:17                    │
│ steps ▰▰▰▰▱▱▱▱ 4 of 9 · 44%              │
│                                          │
│ ctx   ▰▰▰▰▰▱▱▱ 62%                       │
└──────────────────────────────────────────┘
```

**Palette.** The mod draws with accent 141, ok 114, warn 179, error 203, the pill
97 and a short list of neutrals. `mod/palette.test.ts` fails on any
other literal colour in a non-test file under `mod/` or `omp/`, apart from the
Mocha and Latte token sets, white, the contract persona colours and the sprites.
On a 256-colour terminal the host maps each hex to the nearest xterm index, and
every surface is limited to `PALETTE_INDICES` in `mod/surface_indices.ts`.

**Motion.** A row that turns done holds its first state for one 200 ms beat
(`DONE_HOLD_MS`, `mod/motion/motion.ts`), then eases over up to four more
200 ms beats (`MOTION_STEP_MS`, `MAX_BEATS` in `mod/motion/motion.ts`). The motion timer runs at 100 ms
(`MOTION_FRAME_MS`), at most 10 redraws a second.

**Host load rules.** The mod loads in the host only if its files keep the host's
rules, among them that the hook context `$` is never assigned, stored, returned or
spread (rule 3) and that mod code imports no `.json` file and calls no dynamic
`import()` (rule 4). `mod/host-load-rules.test.ts` checks them, and
`test_mod_never_stores_the_host_context` in `hooks/test_atlas_contract.py` pins
the same invariant in the contract suite.

### Terminal variables

These are read by the mod (`mod/design/atlas-ui.ts`, `mod/motion/motion.ts`, `mod/design/look.ts`,
`mod/host/hooks.ts`, `mod/host/poll.ts`) and by the omp extension (`omp/`). Unset means the default.

| Variable | Default | Effect |
| -------- | ------- | ------ |
| `ATLAS_MOD` | on | `off` makes every mod handler a pass-through (`mod/host/hooks.ts`, `mod/view/transcript/restyle.tsx`) |
| `ATLAS_HUD` | on | `off` hides the TODO and SUBAGENTS blocks (`mod/host/hooks.ts`) |
| `ATLAS_BAND_RICH` | off | `1` draws the tall band when the rows allow (`mod/view/band/band.tsx`, `mod/design/look.ts`) |
| `ATLAS_THEME` | auto | `latte` or `light`, `mocha` or `dark`; otherwise `COLORFGBG` (background 7 or 15 is light), else mocha (`themeName`, `mod/design/atlas-ui.ts`) |
| `ATLAS_ASCII` | off | Set and not `0` or `false` forces ASCII marks; unset, ASCII is used when `LC_ALL`, `LC_CTYPE` or `LANG` is set and is not UTF-8 (`asciiMode`, `mod/design/atlas-ui.ts`) |
| `NO_COLOR` | unset | Any non-empty value turns colour off and also stops row transitions (`colorMode`, `mod/design/atlas-ui.ts`; `reducedMotion`, `mod/motion/motion.ts`) |
| `COLORTERM` | unset | `truecolor` or `24bit` selects 24-bit colour; with `TERM` containing `256` and `COLORTERM` unset the mod uses the 256-colour palette; otherwise truecolor (`mod/design/atlas-ui.ts`) |
| `ATLAS_REDUCED_MOTION` | off | `1`, `true`, `yes` or `on` draws the resting render only: no state-change fade and no reveal of a new row; the spinner still steps (`mod/motion/motion.ts`) |
| `ATLAS_PROJECT_ROOT` | unset | A project root that contains `.atlas`; it wins over the search. Unset, the mod walks up from the working directory to the nearest `.git` or `.atlas` (`mod/data/root.ts`) |
| `ATLAS_HOME`, `ATLAS_DB` | `~/.atlas`, `<home>/atlas.db` | Where the mod looks for the gate database (`mod/host/poll.ts`) |
| `ATLAS_STATUSLINE` | on | omp only: `off` skips the usage statusline (`omp/index.ts`) |
| `ATLAS_ADVISOR_GATE` | on | omp only: `off` disables the advisor gate (`omp/advisor.ts`) |

The omp advisor gate (`omp/advisor.ts`) turns every advisor note, of any severity,
into a board item for the session, appends a reminder to the system prompt while
items are open, and refuses to stop while any is open, at most 3 times per prompt
(`MAX_STOP_BLOCKS`, `omp/advisor.ts`). With no `docs/` ancestor, no session id or
`ATLAS_ADVISOR_GATE=off` it does nothing.

## Pi, omp and codex

Pi. `pi install git:github.com/w159/tech-tools` loads Atlas, Armada and Programmer. The gates run from the same
`hooks/hooks.json` and Python scripts as on Claude Code; agents run through the `atlas_agent` tool and teams through
`atlas_team` or `scripts/atlas_mux.py --harness pi`. An agent or seat whose process dies continues in its own session, and
`atlas_mux.py resume --team <id>` starts a whole lost team again. Sessions past 50,000 tokens get
[billion-context](https://github.com/ranxianglei/billion-context) (MIT, by ranxianglei, built on
[acp-kernel](https://github.com/ranxianglei/acp-kernel)); `ATLAS_BILLION_CONTEXT=off` leaves it out. See
[pi/README.md](../../pi/README.md) and the [results](../../docs/audits/2026-12-23_pi-parity.md).

omp. Load the extension package by directory:

```bash
omp --extension /abs/path/to/tech-tools/plugins/atlas/omp
```

or add that directory to `extensions:` in `~/.omp/agent/config.yml`. The same
rules apply on both harnesses because both read `contracts/native-tools.json`,
`contracts/mandates.json`, `contracts/tool-names.json` and
`contracts/hook-bridge.json`, and both test suites run the shared cases. omp
runs the Stop-family gates through a bridge (`omp/stop-bridge.ts`). What is and
is not yet verified on a live omp run is tracked row by row in
[docs/architecture/atlas-harness-parity.md](../../docs/architecture/atlas-harness-parity.md).
See [omp/README.md](omp/README.md) for agent generation and model roles.

codex. Codex runs as a colony worker (`--harness codex`) and reads the contract
from `AGENTS.md` (written by `scripts/atlas_codex_contract.py --write`). Its own
config picks the model. Atlas also installs as a Codex plugin (Codex CLI 0.166):

```bash
codex plugin marketplace add w159/tech-tools
codex plugin add atlas@tech-tools
```

then trust the hooks with `/hooks`. Skills (`.codex-plugin/plugin.json` points at
the same `skills/`) and hooks (`hooks/hooks.codex.json`, generated from `hooks.json`
by `scripts/gen_codex_hooks.py` at the repository root, not under `plugins/atlas/scripts`) are shared with Claude Code. Differences:

- Codex rejects a PreToolUse `ask`, so a guard that would ask the human denies
  instead, with the same reason plus "re-run after confirming with the user"
  (`scripts/atlas_harness.py`). Claude Code behaviour is unchanged.
- Agents: a Codex plugin cannot ship agents, but Codex loads custom agents from
  `.codex/agents/*.toml`. Install the 11 atlas agents for a project with
  `python3 plugins/atlas/scripts/atlas_codex_agents.py [DIR]` (default
  `./.codex/agents`; add `--plugin-root /abs/path/to/plugins/atlas` so scripts
  named in the agents resolve). They appear as `atlas-<name>` and `spawn_agent`
  with that `agent_type` is gated like `atlas:<name>`.
- Tool names: Codex edits files with `apply_patch`, spawns agents with `spawn_agent`
  and has no Read, Grep or Glob tool. `scripts/atlas_harness.py` rewrites
  `apply_patch` / `spawn_agent` / `update_plan` payloads to the Claude shape before
  any hook logic runs, so the edit, tripwire and worker gates fire. Reads that go
  through the shell are not seen by the read-before-edit nudge.
- SessionEnd: Codex clamps it to 3 s, so the transcript ingest hands its work to a
  detached process and returns at once (also under Claude Code).
- Other plugins: `programmer` installs in Codex (skills only); `armada` does not.

`hooks/test_codex_parity.py` holds the contract tests.

## Self-improvement and telemetry

- `ingest_session.py` mirrors each transcript into a local SQLite database
  (`~/.atlas/atlas.db` unless `ATLAS_DB` or `ATLAS_HOME` is set).
- `atlas_doctor.py --mine` turns that telemetry into findings, which the
  `atlas-doctor` skill walks through. `--baseline` and `--remeasure` prove a fix
  against the same metric. `--set-status <id> <status>` exits 2 for an unknown
  status or a non-numeric id and 1 for an unknown id; its help lists the statuses
  the database holds, `wontfix` and `resolved` included.
- `atlas-audit` self mode reports verifier coverage, inline work and parallel
  waves from the same database.
- `scripts/atlas_context_optimizer.py` disables skills and agents that real
  usage shows are unused.

No hook creates a skill or a slash command. Learned knowledge goes to findings,
`docs/lessons/` and memory.

## Telemetry

On by default: anonymous whole-number counters (which skills, hooks and gates fire, how long the hook pass takes, how
team runs end), summed per ISO week and sent as a week-to-date snapshot, then once more when the week has ended (when an endpoint is configured). No install id, no prompts, code, paths or names
of yours. A counter is published only once at least 3 installs reported it. A one-time notice is shown the first time
(Claude Code and Codex: the SessionStart message; omp: a toast). Full detail, every counter and its purpose, and the
hosting caveat: [references/telemetry.md](references/telemetry.md).

Turn it off (any one): `DO_NOT_TRACK=1`, `ATLAS_ANALYTICS=off` (environment or `~/.atlas/settings.json` `env`), the
"Anonymous usage counters" switch in the Command Center, or `python3 scripts/atlas_analytics.py disable`.

```bash
python3 scripts/atlas_analytics.py explain    # what and why, in plain language
python3 scripts/atlas_analytics.py preview    # the exact payload that would be sent
python3 scripts/atlas_analytics.py prove      # check that payload against the anonymity rules
python3 scripts/atlas_analytics.py status     # state, files, event count, week range
python3 scripts/atlas_analytics.py export --out atlas-counts.json   # share by hand instead
python3 scripts/atlas_analytics.py delete     # remove ~/.atlas/analytics entirely
```

New in 17.19.0: the client sends the current week as a week-to-date snapshot (`partial: true`, schema 3) and each finished
week once as final, in the background at session start, at most once an hour. A failed send keeps the week and is counted; `status` shows the
last send result. `send --test`, `preview --test`, `prove --test` or `ATLAS_ANALYTICS_TEST=1` mark a payload as a test, which
the public report ignores. The owner reads the data on a dashboard at `/dashboard` of the telemetry server, behind a secret
(`telemetry/server/README.md`).

| New counters | Meaning |
|---|---|
| `delivery.ok.<urllib\|curl>`, `delivery.fail.<ssl\|timeout\|network\|http4xx\|http5xx\|refused\|other>` | Send results; a TLS failure retries with curl. |
| `command.<skill>`, `active.day.<mon..sun>` | Slash commands used; weekdays with activity. |
| `fault.<component>.<errclass>` | Component faults by closed error class. |
| `mod.open.*`, `mod.command.*`, `mod.error.*` | Mod panels opened, mod commands run, mod errors. |
| `crew.workers.*`, `crew.outcome.*`, `crew.wall.*`, `crew.rounds.*`, `crew.check.*` | Crew size, outcome, wall time, fix rounds, unit check result. |

Installs send to `https://atlas-telemetry.vercel.app/api/ingest`; turn telemetry off with any option above and nothing
is sent. Reports land in `telemetry/REPORT.md` and `telemetry/reports/` of the tech-tools repository. The hosting platform may
keep request logs the code never reads.

## Security and data handling

- No push without consent. `atlas-ship` and `atlas-run-watch`
  (including its `resolve-pr` mode) stop before any push, PR or posted reply;
  `atlas-run-watch` never merges.
- Untrusted input stays labeled. Board notes and recalled memory reach agents
  wrapped as untrusted data, a forged closing tag cannot escape the wrapper, and
  SSN and NPI patterns are redacted at ingest (16.0.0 evidence, fix 5).
- Least privilege for workers. Read-only agents have write tools removed in
  frontmatter. Colony workers get `--allowedTools` scoped to their profile.
- Loopback dashboard with Host, Origin and token checks (see above).
- No connector processes. A plain Atlas install starts zero MCP servers; vendor
  connectors are opt-in through armada (16.0.0 evidence: 0 processes and 0 MB
  versus 12 processes and 901.6 MB on 15.2.1).

## Configuration

Settings are environment variables. The Command Center Settings page writes
them to `~/.atlas/settings.json`, which hooks overlay on the next run. Common
switches:

| Variable                                                       | Default                  | Effect                                                        |
| -------------------------------------------------------------- | ------------------------ | ------------------------------------------------------------- |
| `ATLAS_GATE`                                                   | on                       | `off` disables the completion gate                            |
| `ATLAS_MODE`                                                   | `loop`                   | `team` restores the team-first rules of 18.x, `solo` adds lighter test-run credit for small direct changes |
| `ATLAS_LOOP_CONTEXT_AT`                                        | 120000                   | Conversation size in tokens at which the loop is told once to move bulky reads out; 0 turns it off |
| `ATLAS_GATE_HEADER`, `ATLAS_GATE_PHASES`, `ATLAS_GATE_COLONY`  | on                       | Turn off gate conditions n, o, p individually (p also skips s) |
| `ATLAS_WT_GATE`                                                | on                       | `off` disables condition (q)                                  |
| `ATLAS_TEAM_GATE`                                              | on                       | `off` turns `dispatch_denied:team` and gate (s) into advisories |
| `ATLAS_TRIPWIRE`, `ATLAS_TRIPWIRE_HARD`                        | on                       | `off` disables the tripwire, or only its deny tier            |
| `ATLAS_ENGINE_ARM`                                             | on                       | `off` stops prompts from arming orchestration                 |
| `ATLAS_DECISION`, `ATLAS_DECISION_URL`, `ATLAS_DECISION_MODEL`, `ATLAS_DECISION_PROTOCOL` | on, loopback, `llama3.2:3b` (`nimble` for systemone), `auto` | Local decision model |
| `ATLAS_DECISION_VERIFY`                                        | shadow                   | `block` lets gate v block, `off` disables it                  |
| `ATLAS_WORKER_PROVIDER`, `ATLAS_OLLAMA_MODEL`, `ATLAS_OLLAMA_ROLE_MODELS`                 | claude, none, none       | Local Ollama workers (see Local models)                       |
| `ATLAS_OLLAMA_URL`, `ATLAS_OLLAMA_STRICT`, `ATLAS_ADVERSARIAL_PAIRING`                        | loopback, off, on        | Ollama endpoint, refuse instead of falling back, verifier pairing |
| `ATLAS_MANDATES`                                               | on                       | `off` drops the recall gate and companion nudges              |
| `ATLAS_RECALL_GATE`                                            | advisory                 | `deny` makes the Claude Code recall gate deny until recall    |
| `ATLAS_INLINE_SIMPLE`                                          | on                       | `off` gates a simple task (one working seat or effort `low`) like any other |
| `ATLAS_OLLAMA_AUTO_ROLES`                                      | explorer,docs-auditor    | Roles `ATLAS_WORKER_PROVIDER=auto` moves onto Ollama          |
| `ATLAS_ANALYTICS`                                              | on                       | `off` stops the anonymous usage counters                      |
| `ATLAS_MUX`, `ATLAS_COLONY_TRANSPORT`                          | on, auto                 | Colony mode and transport                                     |
| `ATLAS_DASHBOARD`                                              | off                      | `on` starts the Command Center at session start               |
| `ATLAS_MOD`                                                    | on                       | Claude Code in-terminal mod                                   |
| `ATLAS_CHANNELS`                                               | on                       | Colony channels: dispatch steering and the omp channel widget |
| `ATLAS_STATUSLINE`                                             | on                       | omp statusline only                                           |
| `ATLAS_INGEST`, `ATLAS_TODO`, `ATLAS_DOCS_REPAIR`              | on                       | Telemetry ingest, board mirror, docs repair                   |
| `ATLAS_ANALYTICS`                                              | on                       | Anonymous usage counters (`off` or `DO_NOT_TRACK=1` stops them, in team workers too) |
| `ATLAS_FALLOW`, `ATLAS_CONNECTOR_WATCH`                        | on                       | Commit gate, connector credential advice                      |

Settings: the decision model and the Ollama worker options can also be set as
plugin settings (`userConfig` in `.claude-plugin/plugin.json`: `atlas_decision`,
`atlas_decision_url`, `atlas_decision_model`, `atlas_decision_protocol`,
`atlas_ollama_url`, `atlas_ollama_model`, `atlas_ollama_auto_roles`,
`atlas_analytics`). Claude Code exports each as `CLAUDE_PLUGIN_OPTION_<KEY>` and
`scripts/atlas_env.py` maps it onto its `ATLAS_*` variable; an environment
variable or a dashboard-saved setting wins, and an empty option or one equal to
its default changes nothing. `python3 scripts/atlas_settings.py show` prints each
option's effective value and its source; `python3 scripts/atlas_settings.py
decision-status` probes the decision endpoint (answers or not, protocol, model,
decisions recorded in the last 7 days).

Usage analytics: the owner reads them on the `/dashboard` page of the telemetry
server (https://atlas-telemetry.vercel.app/dashboard; the page asks for the
dashboard secret, see `telemetry/server/README.md`) and with
`scripts/telemetry_report.py` in the tech-tools repository.

Companions, recommended by `atlas-setup` and used when present: claude-mem
(cross-session memory), context-mode (keeps large output out of the context
window), lean-ctx (code navigation, shaped search and read), ponytail
(optional), and Fallow for JS and TS trees. Atlas uses only the
tools present in the session.

## Troubleshooting

| Symptom                                                                                 | Cause and fix                                                                                                                                                               |
| --------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Doctor warns `cannot read plugin config: installed_plugins.json`                        | Atlas 15.x and earlier on a claude.ai synced or `--plugin-dir` load. 16.0.0 recognizes both loads. Update the plugin.                                                       |
| Stop blocks with `conditions: a,b (no evidence artifact, no verified finding)`          | Code shipped without an evidence artifact or a verified finding. Dispatch `atlas:verifier` and record the verdict with `scripts/atlas_finding.py`. The letters are the stable part; the parenthesised names are the reason for each. |
| An `atlas:*` dispatch is denied                                                         | The prompt is missing the TOOLS block or a spec block, has no `name` with `ATLAS_AUTONAME=off`, overrides the pinned model, or has two GOALs. The deny message names which. |
| `spawn-team` reports `worktree: fatal: invalid reference: HEAD`                         | The repo has no commit yet. Make the first commit, then spawn again.                                                                                                        |
| Connector tools return 401 after a key rotation                                         | The server cached old credentials. Restart the session.                                                                                                                     |
| `claude plugin update atlas@tech-tools` says "already at the latest version" but a newer atlas is published | The local marketplace clone is stale; the update command does not refresh it. Run `claude plugin marketplace update tech-tools`, then `claude plugin update atlas@tech-tools`, then restart. The doctor's `clone-fresh` check detects this, and a session start shows a one-line notice (checked in the background at most once per 24 h; `ATLAS_UPDATE_CHECK=off` disables it). To refresh automatically, turn on `/plugin` > Marketplaces > tech-tools > Enable auto-update. |

Run `python3 "$ATLAS/scripts/atlas_doctor.py" --fix` first for any
wiring problem.

## Layout

```
atlas/
|-- .claude-plugin/plugin.json   manifest, version 17.36.5
|-- agents/                      11 agents (atlas:<role>)
|-- skills/                      27 skills, one directory each
|-- hooks/                       hook programs, hooks.json, tests
|-- scripts/                     CLIs: doctor, mux, resolve, todo, finding, gates,
|                                dashboard, statusline, worktrees, telemetry
|-- contracts/                   operating contract, scope matrix, worker protocol,
|                                native-tools, mandates, tool names, hook bridge,
|                                MCP server name lists
|-- references/                  operating-contract.md and shared references
|-- output-styles/               atlas-orchestrator.md (force-for-plugin)
|-- mod/                         Claude Code in-terminal mod (register.ts entry; host/, data/,
|                                design/, view/{band,hud,panel,board,transcript}/, motion/, input/)
|-- omp/                         omp extension package
`-- package.json                 omp extension entry for marketplace installs
```

### Release gate: mod load

`scripts/atlas_mod_gate.py` loads the mod's hooks module (every `hooks.json` `"modules"` entry) the way a session does and fails unless the band renders. A malformed `hooks.json` is a `FAIL hooks-json` with the parse error.

- **Smoke checks (offline, labelled `smoke` in the output).** It checks that the entries exist, bundles each with bun, imports the bundle against a hand-written `claude-code` stub, calls `register(on, options)` on a recording host (it must register handlers), and renders the band for a fixture snapshot (no empty output). The stub is not the host and has accepted code the host rejects, so a smoke PASS is not a load proof.
- **Live check (authoritative).** `--live` boots the modules in the real host through `claude plugin test`, on a trimmed temp copy under an isolated `HOME` and `CLAUDE_CONFIG_DIR`, with one probe beside every module in `hooks.json`. The host refuses code the offline load accepts (for example `$.env.get(<variable>)`). It passes only when the CLI exits 0, prints no `HooksError` or `(fail)`, and reports at least one pass per probe.
- **`--require-live`** (implies `--live`) makes a live check that could not run (CLI missing, cannot spawn, timeout) a FAIL. Without it that case is a SKIP and exits 0. CI and the release job always pass it. `claude plugin test` needs no login and no network, so a failed run is never read as "not runnable here".

`--root` points the gate at another plugin copy. Run it from the repo root: `python3 plugins/atlas/scripts/atlas_mod_gate.py --live --require-live`. CI runs it as the `atlas-mod-gate` job in `tests.yml` (CLI pinned to 2.1.325, blocking) and as the `mod-gate` job in `release.yml`, which the `release` job needs. That job has a read-only token and no secrets because it installs the CLI from npm.

## Release notes and license

Changes by version: [CHANGELOG.md](CHANGELOG.md). 17.28.1 is the audit-fix release of 17.28.0 (gate, tripwire, crew and TypeScript fixes; see the CHANGELOG). 17.28.0 does a simple task inline with no denial (`ATLAS_INLINE_SIMPLE`), routes every in-process working dispatch to a tmux team with a ready command and task file, draws every worker row in its role colour, keeps completion lines pending until a Stop is refused, scopes the tripwire and routing rows to the current run, moves stale board rows of other sessions to the archive so the plan shows, and adds plugin settings for the decision model, Ollama workers and analytics (`atlas_settings.py show|decision-status`). 17.27.0 fixes five faults found in six 17.26.0 sessions: no re-run of heredoc body lines by the Stop gate, todo and finding bookkeeping is not inline work, the recall gate reminds instead of denying on Claude Code (`ATLAS_RECALL_GATE=deny`), plan rows on the board from a code-shipping prompt (removed in 17.52.1), and the core ledger counts only findings verified since the session started (`CoreInput.since`). It also reports crew and core tab dollars only for a worker billed per token (a plan login reports tokens, `cost_usd` null), and the sharded crew check no longer hands `.ts` tests to pytest. 17.26.0 hardens the done-claim detector after two outside critiques and stops blocking by default: `BLOCKING_KINDS` is empty and `ATLAS_DONE_CLAIM=block` enforces ([audit](../../docs/audits/2026-11-16_atlas-round5.md)). 17.25.0 reworks the mods: idle health with persisted history, a status tab with ACTIVITY, GATES, HOOKS and RUNS widgets, one metric source, fixed band geometry, clickable chips, all six tabs at 110 columns and a narrow idle strip ([audit](../../docs/audits/2026-11-15_atlas-mods-expert-rounds.md)). 17.24.0 adds the deterministic done-claim gate, git worktree isolation for overlapping workers, a verifier claim-evidence rule, a stock Ollama chat protocol and a history benchmark harness ([audit](../../docs/audits/2026-11-15_atlas-round4-expert-gaps.md)). 17.23.0 adds the idle health summary, clickable controls and removes the key hints ([audit](../../docs/audits/2026-11-14_idle-health.md)). 17.22.0 adds decision models for routing and the done-claim check, Ollama as a worker provider with a benchmark command, and a mod-load release gate ([audit](../../docs/audits/2026-11-14_atlas-round3-decision-models-ollama.md)). 17.21.1 fixes the hooks module failing to load in 17.19.0 to 17.21.0, which left the band, TODO, SUBAGENTS and side panel undrawn ([audit](../../docs/audits/2026-11-14_mod-load.md)). Before and after measurements
for 16.0.0:
[docs/audits/2026-10-27_atlas-16.0.0-evidence.md](../../docs/audits/2026-10-27_atlas-16.0.0-evidence.md).

Licensed under Apache-2.0, as declared in `.claude-plugin/plugin.json`.
