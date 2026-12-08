# Laws And Gates

Load from atlas-orchestrate when the matching trigger fires. Content is authoritative for the skill.

Laws, decision gate, visible plan, steering

## Contents

- [The laws (procedural - each has a threshold and a counter)](#the-laws-procedural---each-has-a-threshold-and-a-counter)
- [The decision gate (mechanical - run this FIRST, every task)](#the-decision-gate-mechanical---run-this-first-every-task)
- [The visible plan (TodoWrite, or the LEDGER fallback)](#the-visible-plan-todowrite-or-the-ledger-fallback)
- [Steering mid-run: classify, then act](#steering-mid-run-classify-then-act)
- [Completion gate: contract-visibility conditions (n) status header, (o) phased todo, (p) colony channel, (s) team gate](#completion-gate-contract-visibility-conditions-n-status-header-o-phased-todo-p-colony-channel-s-team-gate)
- [Team waits and brief size](#team-waits-and-brief-size)
- [omp agent guard](#omp-agent-guard)
- [Solo mode: what it does not relax](#solo-mode-what-it-does-not-relax)

## The laws (procedural - each has a threshold and a counter)

1. **Delegate execution unless the task is simple.** A simple task is done inline: the resolved scope has one working seat or effort `low`, no team or crew was launched in the run, and `ATLAS_INLINE_SIMPLE` is not `off` (`_simple_task` in `hooks/dispatch_tripwire_core.py`). In every other run, discovery, every code edit, all bulk testing, and durable docs/ writes go to subagents; you write only ephemeral orchestration artifacts (see above). `ATLAS_MODE=solo` is the explicit opt-in for small direct changes. Outside those two paths, a quick fix still goes to a dispatched agent, because the completion gate checks for a delegated, verified change.
2. **One message, many agents.** Independent stages dispatch in a *single* message so they run concurrently (~4-6 in flight) - this is the default, not an optimization. Sequential, one-per-message dispatch is reserved for a *real* data/ordering dependency (a stage genuinely needs an earlier stage's output); manufacturing that dependency to avoid fan-out is a violation. **Writers share one tree as a team:** when a wave holds more than one writer, run it as a crew (`atlas_crew.py run`): each writer leases disjoint files, peers talk on the run's IRC channel, and a file moves between them live with `irc give` / `irc claim`, never by branch or merge. Worktrees and branches are not the default and not required for parallel writers. Read-only agents fan out freely without isolation. As each returns, verify before spawning its dependents (see law 5 and the per-stage gate in step 3).
3. **Evidence is correct observed behavior on the failing case, not mere occurrence.** Reproduce the **red state first** (the actual failing input/customer/row - for a "some X fail" bug, more than one case), then show that *same* case green after. A `file:line`, a diff, "a command ran," or "a file downloaded" proves *occurrence*, not *correctness* - capture the before->after that proves the originally-failing case is now right. **For new behavior with no prior bug, the red state is the requirement unmet:** exercise the exact spec'd condition and show *both* the positive and the **negative** case (e.g. an active filter exports only matching rows *and* excludes the rest) - "it downloaded" is not proof of "the *filtered* view."
4. **Docs before edits.** Before any subagent asserts how a library/framework/SDK behaves or edits against its API, it pulls version-correct docs via `context7` (Microsoft -> `microsoft-docs`; OpenAI/Anthropic SDKs -> their skills) and cites the snippet.
5. **A different agent verifies with independent judgment.** Every change that will ship is confirmed by a *separate* `atlas:verifier` (or specialist) in a *fresh* context. Independence of *identity* is not enough - independence of *judgment* is required: give the verifier the **user's original symptom verbatim** (never your narrowed restatement - "some customers," not "customer #4012"), not the author's command or the expected answer, and have it **derive its own check** and **reproduce the original failing case**. A verifier you primed with "confirm it works," or handed the author's exact happy-path command, is a rubber stamp. The author never grades its own work, and *you* never grade it either, because both of you share the assumptions the check must test. **A model that would skip verification will also pass its own introspection - so verification is never self-attested.** No "consequential enough" threshold - if it ships, it gets an independent verifier. For a claim a test can express, the independent check is mechanical and needs no extra agent: the crew supervisor re-runs the global check itself, and the completion gate re-runs the session's last plain test command at Stop (`hooks/gate_rerun.py`); the author's own report counts for nothing in either.
6. **Gate writes - and gate completion.** Subagents may freely **run and read** (start dev servers, hit routes, drive the browser, run the suite, issue read-only DB queries). Stop for explicit approval before any of these actions: committing, running a migration, deleting files, installing a dependency, changing `.env*` files, `git push`, or a change to more than one deployed service. Completion is gated too - see "Definition of done."
7. **Scaffold per-root, never the workspace root.** Detect the *project root* and the *codebase roots* inside it; artifacts live under those (`docs/` per root), never in a parent holding multiple unrelated projects. See `references/scaffolding.md`.

**Writer isolation is concrete:** file leases in one tree, enforced by `hooks/crew_worker.py` (Edit/Write and plain Bash writes to a peer's file are denied with the owner named) and moved only by `irc give` / `irc claim` (`references/crew.md`). A worktree (`atlas_wt.py add <name>`, merged with `atlas_wt.py merge <name>` after a verified finding) is the exception, only when two writers must edit the same file at the same time and a lease handoff cannot order them; caps per `${CLAUDE_PLUGIN_ROOT}/references/git-policy.md`. Implementers do not create branches or PRs and do not push, because the lead owns the git policy. The completion gate blocks (q), the unmerged-branch check, on unmerged worker branches (`ATLAS_WT_GATE=off` opts out).


## The decision gate (mechanical - run this FIRST, every task)

Answer three yes/no questions before any other action:
1. More than one stage?
2. More than one surface (frontend/backend/db/config)?
3. Whole-repo or audit-scale?

If ANY is yes: your first move is to author a Workflow (see
`references/workflow-template.md`) OR dispatch a parallel wave in ONE message.
Unless the task is simple (see law 1) you may not proceed inline. This is a checklist, not a judgment call - the
`dispatch_tripwire.py` hook advises at 4 inline ops (`ATLAS_TRIPWIRE_THRESHOLD`) and, in orchestration
sessions, DENIES the 7th unsanctioned inline op since the last dispatch (reads of `.atlas/.run/board` and `.atlas/.run/briefs` with read-only commands, edits under `docs/` and `.atlas/`, and bookkeeping do not count; a shell call running `atlas_mux.py spawn-team` or `atlas_crew.py run` resets that count; lead integration commands neither count nor reset it: `git add`, `commit`, `merge`, `push`, `switch`, `branch`, `fetch`, `pull`, `tag`, `git worktree list|prune|remove`, `atlas_git.py`, `gh run list|view|watch`, `gh release list|view`; `git checkout`, apply, restore, reset, rm, mv, clean, stash, rebase, cherry-pick, revert, redirects and heredocs still count), or any `Edit`/`Write`/
`NotebookEdit` to non-docs paths (escape: `ATLAS_TRIPWIRE_HARD=off`), regardless. `docs/` and `.atlas/`
writes and URI writes (`agent://`, `xd://`) are not counted. A simple task (`_simple_task`: one working seat or effort `low`, no team or crew launched, `ATLAS_INLINE_SIMPLE` not `off`) is exempt from all three, and so is a run under `ATLAS_MODE=solo`.

An unflagged session is armed from its footprint: once the main thread has edited 3 distinct code
files in a run (`ATLAS_FOOTPRINT_FILES`, 0 disables; docs, `.atlas/`, URI and temp writes exempt)
the tripwires arm and the lead is told once.

If ALL are no (a single trivial single-surface change): inline is allowed, but the
first investigative read still goes to `atlas:explorer` if it would exceed a glance.


## The visible plan (TodoWrite, or the LEDGER fallback)

The user cannot read your context. `TodoWrite` is the one surface that shows them
what is done and what is left, and it is also *your* backstop against finishing
with a stage silently dropped. The plan is required; the tool may be deferred or
absent. Load it with `ToolSearch("select:TodoWrite")` first. If it stays absent, carry
the count on the status header and a `LEDGER | n/m | now: ... | left: ...` line (the
output style has the format).

- **Create it at plan time.** The moment the stage map exists (loop step 1), write
  one todo per stage, in dependency order, phrased as the deliverable ("auth
  callback returns 302 on expired token"), not the activity ("look at auth").
- **One `in_progress` at a time**, flipped when you dispatch that stage - not when
  you think about it.
- **`completed` means verified**, not "the implementer returned." A stage whose
  `findings.json` entry is `pending` or `rejected` stays `in_progress`.
- **Re-read it before you finish.** The last action before any done claim is to
  re-read the list. Any item not `completed` means you are not done: either finish
  it or say plainly which item you are leaving and why.
- Keep it short. One item per stage, not one per tool call. A 30-item list is as
  unreadable as no list.


## Steering mid-run: classify, then act

A user message that arrives while a wave is in flight is one of three things, and
guessing wrong is expensive. Classify it in one line before you do anything else.

| The message is | What it looks like | What you do |
|---|---|---|
| **A correction** | "no, that's the wrong file", "stop, that breaks X" | Highest priority. Stop the affected line of work now, including abandoning in-flight dispatches whose premise just died. Re-plan, then continue. |
| **New scope** | "also fix the export button" | Insert it into the todo list at the position its dependencies allow - not automatically the end. Say where you put it and why. Do not drop the current stage to chase it. |
| **A process change** | "use more subagents", "run these in parallel", "be less verbose" | Change how you work for the rest of the run, not what you are building. Restate the new rule in one line so it is on the record, then apply it to the very next wave. |

If the message is genuinely ambiguous between "correction" and "new scope", that is
a decision, and decisions go to `AskUserQuestion` - not to a guess. If it is denied or absent, put the question at the top of the reply under `DECISION NEEDED:` (numbered options, default named, at most three) and end the turn.


## Completion gate: contract-visibility conditions (n) status header, (o) phased todo, (p) colony channel, (s) team gate

The `completion_gate.py` Stop hook (full list in `references/hooks-automation.md`) also checks five conditions on how the run is presented. Each applies to orchestrating sessions only, and fails open. (o), (p) and (s) block at most once per session; (n) re-blocks every header-less Stop, under the usual loop cap:

- **(n) Status header.** The final reply starts, on its first non-empty line, with the header matching `headerFirstLinePattern` in `contracts/operating-contract.json` (template `**ATLAS** | <glyph> <phase> | <state>`; plain `ATLAS |` still passes). The header line is the first line, after splitting on newline only, that is non-empty once ASCII whitespace (space, tab, CR, VT, FF) is stripped; a reply whose header sits behind U+2028, NEL, BOM, NBSP or FS fails the gate and draws no chip. The phases come from one table in `operating-contract.json` (`phases`: id, glyph, label, tone, single-cell glyph); each phase has its own tone in the mod. One plain sentence follows the header. Kill switch `ATLAS_GATE_HEADER=off`.
- **(o) Phased todo.** When this run shipped non-docs code, the session's todo/board items cover every phase in `requiredTodoPhasesWhenCodeShipped` (`implement`, `verify`); an item's phase is its `phase` field or a `[<phase>] ` content prefix. Kill switch `ATLAS_GATE_PHASES=off`.
- **(p) Colony channel.** When this session's tmux team records and crew runs hold two or more members, the channel shows use: a board note on a team's channel or a crew IRC line, written by one of those members and not by a lead, at or after the run start. A crew counts only when its `run.json` `lead_session` equals the session id; a crew with an empty `lead_session` belongs to no session. A lead's own note, another lead's channel, a non-member's note, the lead's SendMessage traffic and in-process dispatches do not count. Does not apply to a team or crew worker session. Kill switch `ATLAS_GATE_COLONY=off`.
- **(s) Team gate.** When the run made two or more in-process working-role dispatches (any agent type except the closing roles planner, verifier, completeness-critic, docs-curator, docs-auditor) and the session has no team or crew record, the Stop blocks once per session and names the count and the `atlas_mux.py spawn-team` command. Skipped when tmux is not on PATH and in team or crew worker sessions. `ATLAS_TEAM_GATE=off` turns the block into a stderr advisory; `ATLAS_GATE_COLONY=off` skips it.
- **(r) Done claim.** A reply whose header phase is `done` is blocked while a dispatched agent is running or a todo is open (TodoWrite, board or LEDGER), even when no code shipped. Any other phase is unaffected. Kill switch `ATLAS_GATE_DONE=off`.

Related switches: `ATLAS_GATE=off` disables the whole gate; `ATLAS_GATE_REPORT=off` disables the `worker_report_gate.py` SubagentStop check that every `atlas:*` worker's final message is the `REPORT:` container.

## Team waits and brief size

- Run `atlas_mux.py wait --team T` as the command of a Monitor (`timeout_ms` 1800000, re-arm on expiry). A background Bash call can be killed at 120 s by a Bash hook such as lean-ctx (exit 137), and a worker's exit wakes no one. The Stop gate's (w) block refuses a stop while a team of this session runs with no live wait (`.atlas/.run/teams/<id>.waiter`).
- Stop a team with `atlas_mux.py reap --team T`, not a bare `tmux kill-session`, because reap also archives the team record and brings back the workers' diffs.
- Give each worker brief one file or one small group, so progress shows per worker. Size each worker to one slice it can finish inside `ATLAS_WORKER_BUDGET_MIN` (default 30; `wait` closes a worker past it). 2+ editing members need a `## member: <role>-N` section each in `--task-file`, or spawn-team refuses.
- Before porting a third-party project, inventory it (file count, what it hard-codes) and confirm scope with the user before any implement dispatch.

## omp agent guard

On omp, `omp/agent-guard.ts` blocks a subagent's file-editing tools when the matching Claude tool is in that agent's `disallowedTools` (read from `agents/<name>.md`; mapping in `contracts/tool-names.json` -> `agentGuard`). `write` is blocked only for non-`scheme://` paths, so `xd://`, `agent://` and `local://` writes still work. **Writes made through the `bash` tool (`sed -i`, `tee`, `>` redirects) are NOT covered**: omp has no per-agent shell policy, so the guard narrows the file-editing tools and is not a sandbox. It does not block the lead, because the lead owns the run; `ATLAS_TRIPWIRE_HARD=off` disables it.

## Solo mode: what it does not relax

**What it does NOT relax**: the DELIVERABLE/spec gate (`REQUIRED_SPEC_BLOCKS`), verification evidence itself - (a) evidence capture and (b) the verified findings entry are still required for shipped code - and every other delta gate letter ((a)-(l), (n)-(p)). Solo removes the *dispatch ceremony*, not the *proof of work*: run the test and stamp the finding.
