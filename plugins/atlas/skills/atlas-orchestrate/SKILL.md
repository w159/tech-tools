---
name: atlas-orchestrate
description: "Runs multi-step or whole-repo work in one main loop with an independent check at the end, and in parallel teams when slices are independent. Use when a task spans layers or the repo, or says orchestrate, autopilot (plan to local commit), parallel crew (one worker per file), or loop until/every N minutes/sweep a backlog."
when_to_use: "orchestrate, whole-repo work, cross-layer bug, parallel slices, implement a feature across API, database and frontend, autopilot, run the whole pipeline, plan to commit, parallel crew, workers per file, spec to files, loop until, run repeatedly, recurring task, sweep a backlog"
argument-hint: "[task | autopilot <plan> | crew --spec SPEC.md --files 'glob' | loop <task>]"
allowed-tools: Read, Glob, Grep, Bash, ToolSearch, TodoWrite, Agent, Task
---

# atlas-orchestrate - one main loop

Do the work yourself in this conversation: read, plan, edit, test and document here, with the evidence rules below. Load a role's method when a step needs it, and call a subagent like a tool for the few jobs that earn a fresh context.

You have the whole codebase. Never ask the user to point at the problem - discover it, reproduce it, and localize it with evidence.

**The user states the outcome; you own getting there.** Before the first substantive change, write down **goal**, **scope** and **acceptance** as the list of what will exist when they would call it finished: their words, the project's written rules, and what the ask implies in sibling places, error and empty cases, stored data, docs and tests. Take the usual or safer reading of a small ambiguity and say which. Ask, once, under `DECISION NEEDED:` at the top of the reply (≤3 questions, options + recommendation first), only when a wrong guess would cost money, reach others, be hard to undo or change what they get; do everything else first, then end the turn.

## The foundation: letter = spirit

**Violating the letter of these rules is violating the spirit.** Doing the work yourself never means grading it yourself: a test the hook re-runs, or one `atlas:verifier`, closes every change.

## Who does what

| Work | Where it runs | Method |
|---|---|---|
| Find, trace, map code | here | `references/procedures/explorer.md` |
| Stage map for multi-step work | here | `references/procedures/planner.md` |
| Edit code | here | `references/procedures/implementer.md` |
| Write tests | here | `references/procedures/test-engineer.md` |
| Exact numbered steps | here | `references/procedures/runner.md` |
| Read-only database checks | here | `references/procedures/db-prober.md` |
| Docs drift, docs updates | here | `references/procedures/docs-auditor.md`, `references/procedures/docs-curator.md` |
| "What did we miss" pass | here | `references/procedures/completeness-critic.md` |
| Judge the finished change | `atlas:verifier`, one call after the loop | its own agent file |
| Drive a browser or running UI | `atlas:ui-runtime-tester`, called like a tool | its own agent file |

Load one method when its step starts, not all of them up front. The verdict and the measurement behind each row are in `contracts/scope-matrix.json` (`loop.roles`).

**A subagent for any other role needs a reason**, as a line in its brief. The dispatch hook sends back a brief without one:

- `WHY: parallel`: two or more independent slices run at the same time. They go to a tmux team: `atlas_mux.py spawn-team --role R --count N --task-file F`, one `## member:` heading per slice; then `wait`, then `reap`. You plan, check and close.
- `WHY: context`: the output is bulky and disposable (long logs, a sweep over many files) and you need only the answer. The hook tells you once when this conversation is large (`ATLAS_LOOP_CONTEXT_AT`).
- `WHY: check`: fresh eyes on finished work, for `completeness-critic` or `docs-auditor`.
- `WHY: asked`: the user asked for a subagent or a team.

Split by context, not by job title: a planner, an explorer and an implementer on the same three files each rebuild the same picture. Three sets of files that never meet are three slices.

## Modes

Default is the loop below. On a trigger word, read and follow the mode reference:

- **Build** (a new app, page, game, tool or report from a prompt): `references/build-loop.md`: decide what it is, build, use it like its owner, look, fix, deliver.
- **Autopilot** ("autopilot"): `references/autopilot.md`: no push without consent.
- **Crew** ("crew", a spec and one worker per file): `references/crew.md`.
- **Loop** ("loop until", every N minutes, sweep a backlog; `/atlas-loop`): `references/loop.md`; one job or PR: `atlas-run-watch`.
- **Team first** (`ATLAS_MODE=team`): every working role goes to a subagent or team and inline work is limited: `references/team-mode.md`.

## Docs/ SSOT (gate-enforced)

`docs/` is authoritative memory. Update it in this loop with the docs-curator method; check drift with the docs-auditor method. Taxonomy and placement: see the "Only when" index.

## Token discipline

- A subagent costs a fresh context and its tokens, and knows only what its brief says. One context is cheaper than several that rebuild it. Search before you read, read ranges before whole files, and keep large command output in context-mode.
- A brief names an output contract (`file:line`, permit "I don't know", gaps `[unverified]`), so a subagent returns the answer and not its transcript. See `references/subagent-kit.md`.
- Recall before re-discovering: `claude-mem` + `ctx_search`.

## Laws and gates (load full text when acting)

**One-line laws:** (1) do the work in this loop; a subagent needs a stated reason (2) parallel slices run as a tmux team or a crew that share ONE tree: disjoint file leases, handed over live with `irc give` (no worktrees, no branches); one git policy, `${CLAUDE_PLUGIN_ROOT}/references/git-policy.md` (3) evidence = correct observed behavior on the failing case (4) docs before edits (5) a different agent or a re-run test verifies with independent judgment (6) gate writes and completion (7) scaffold per-root.

**Default flow (Claude Code, omp and Pi, one rule):**
1. Classify the task as `<class>/<effort>` and run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_resolve.py" <class> <effort> --paths a,b`. Its `loop.self` is what you do here, `loop.after` is what you call afterwards.
2. Write the todo list, then work it in order: failing check first, edit, green check, docs.
3. Call `atlas:verifier` once over the finished change (`SCOPE: verify/medium`, since `high` waits for the owner's go-ahead; the user's words verbatim, what changed, how to run it, the claims you will make, no expected answer) and ask it to prove the work wrong or incomplete. Reproduce and fix what it finds, with a test, and re-run the check. A second verifier only when the first answered `rejected`: `done` needs a `verified` row. Three at most: then fix what you can prove, end on `blocked`, and tell the owner in one sentence what no verifier has seen.
4. Slices that are independent and large enough to matter: a team, as above. One multi-file deliverable from a spec with one worker per file: `atlas_crew.py run` (`references/crew.md`). Wait in the foreground (`wait --team T --max-s 120`, Bash timeout 180000, repeated), send one line each time `wait` returns (header, `2/5 seats reported`, each seat plainly: `implementer-2 running pytest, 3m`), and the full reply only when complete, blocked or a decision is needed. Without tmux, one in-process subagent at a time. Never user-level or built-in agent types (Code Reviewer, general-purpose, Explore). The dispatch contract and its deny messages (each names the fix) are in `references/subagent-kit.md`.

Full laws, TodoWrite and steering: load `references/laws-and-gates.md` when a change has more than one step.

## The loop (load full text for multi-step work)

Orient -> Plan (+ todo list) -> Build (here; parallel slices as a team) -> Verify (test stamp / verifier) -> Self-critique -> Synthesize -> Gate writes -> Finish through definition of done. These are steps, not header phases: the status header always uses one of the 8 phases (research, theory, test, validate, implement, verify, done, blocked). Orient is `research`, Plan is `theory`/`validate`, Build is `implement` (a failing check first is `test`), Verify and Self-critique are `verify`, Synthesize and Finish end in `done`, and a deliberate blocker is `blocked`. The todo list is `TodoWrite`, loaded with `ToolSearch("select:TodoWrite")` (deferred under tool search); if it stays absent use the header count and the LEDGER line (`references/laws-and-gates.md`). **Implementation-unit discipline** governs every code change, yours or a worker's: idempotency check, a per-unit evidence strategy (`proof-first` / `characterization` / `no-test-exception`) named before the edit, and an evidence receipt folded into findings.json. **Parallel implementers share one tree under crew leases on disjoint files (the default).** Only when two writers truly collide on the same files does the lead run `atlas_wt.py add <name>` for them (branch `worker/<name>`, worktree `.atlas/wt/<name>`), a verifier per branch, then `atlas_wt.py merge <name>` one at a time after the verified finding; gate (q) blocks unmerged branches. Protocol and checklists: `references/implementation-units.md`. Each code step runs red-green: failing check first, then pass (loop method in `${CLAUDE_PLUGIN_ROOT}/skills/atlas-debug/references/feedback-loop.md`, unit shape in `${CLAUDE_PLUGIN_ROOT}/skills/atlas-plan/references/tracer-slices.md`).

Nothing ships without a verified finding and a docs update. Full loop, fan-out and definition of done: load `references/the-loop.md` when the work has more than one stage.

Verification doctrine: `references/verification-and-grounding.md`.

## Feature flow

One feature across UI, API and data is one build closed by an independent verifier; layers that share no files may run as parallel slices. Read `${CLAUDE_SKILL_DIR}/references/feature-flow.md` (inputs, slices, build rules, VERIFY and REPORT contract). Done when each endpoint was curled (incl. one error path), a DB write read back, and each UI state shown on its route.

## Stop-thoughts

If you think "I already tested it," "docs later," or "mark unverified" - **stop and get the evidence**. If you think "a subagent would be tidier," name its reason from the list above; with none, do it here. Full table: **load `references/anti-rationalization.md`**.

## Squad and cost tiers

Seats default to Sonnet, Haiku for read-and-report; the loop runs on the session's model. Tiers and squad: load `references/squad-and-tiers.md` when choosing a tier.
**Never fork** the verifier or an explorer: a check needs fresh context.

## Automation (hooks)

19 hook programs / 24 bindings auto-load via `hooks/hooks.json` (including the fallow agent gate and the `worker_report_gate` SubagentStop check). Key enforcers: `dispatch_tripwire`, `completion_gate`, `recall_gate`, `fallow_gate`, `todo_capture`, `worker_report_gate`. Fail-open on missing deps. Full list, contract and env: **load `references/hooks-automation.md`**. JS/TS fallow usage: **load `references/fallow-tools.md`**.

## Ordinary change: load these, nothing else

`references/procedures/implementer.md` (before the edit), `references/verification-and-grounding.md` (verify step), `references/subagent-kit.md` (only when you write a brief). Multi-step work adds `references/laws-and-gates.md`, `references/the-loop.md` and `references/implementation-units.md`.

## Only when - do not load by default

| Load this | Only when |
|---|---|
| `references/build-loop.md` | a new product from a prompt |
| `references/team-mode.md` | `ATLAS_MODE=team` is set |
| `references/solo-mode.md` | `ATLAS_MODE=solo` is set |
| `references/feature-flow.md` | one feature across UI, API, data |
| `references/anti-rationalization.md` | "I'll just..." thoughts |
| `references/squad-and-tiers.md` | choosing agent/model/effort |
| `references/capability-routing.md` | task routing |
| `references/capability-catalog.md` | recommending installs |
| `references/scaffolding.md` | Orient, findings, docs placement |
| `references/memory-access.md` | recall |
| `references/execution-testing.md` | runtime validation |
| `references/lsp-and-symbols.md` | symbols |
| `references/prompt-optimization.md` | sharpening a prompt |
| `references/hooks-automation.md` | hooks, gate letters, env |
| `references/fallow-tools.md` | JS/TS fallow tools and gate |
| `references/tool-routing.md` | tool routing matrix |
| `references/claude-code-tuning.md` | Claude Code setup |
| `references/docs-ssot.md` | docs/ taxonomy |
| `references/multi-stage-planning.md` | stage maps, fan-out |
| `references/ux-test-swarm.md` | UX swarm |
| `references/codeql.md` | CodeQL |
| `references/pytest-coverage.md` | pytest coverage |
| `references/workflow-template.md` | Workflow scripts |
| `references/session-lifecycle.md` | start/end reconcile |
| `references/dashboard-api.md` | dashboard API |
| `references/feature-workflow.md` | per-phase failable checks for a feature |

## Flag the run

Invoking this skill (or any `atlas:*` dispatch) flags orchestration via the tripwire hook. Fallback:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_db.py" mark-orchestrating "${CLAUDE_CODE_SESSION_ID}" "$(pwd)"
```

## First move

Run **Orient** (recall + roots + manifests + capabilities). Present the plan, **write the todo list**, then execute. Wait only before a push, commit, PR, migration, deletion of something atlas did not make, dependency install, or a design choice the user did not name. High effort asks once: the phase gate needs the owner's approval before implement. Load `references/the-loop.md` when the work has more than one stage.

**Opening from `atlas-audit` act-on-finding mode (`atlas-audit <id>`):** use the handoff acceptance criterion as the target and check it on the tree; still Orient; do not re-derive a finding the ledger marks verified.


## Additional references

- Operating contract (`${CLAUDE_PLUGIN_ROOT}/references/operating-contract.md`): the plugin-level operating contract (single copy). Read when you need the verify-before-done loop in full.

## Reference files

More files: procedures/completeness-critic.md procedures/db-prober.md procedures/docs-auditor.md procedures/docs-curator.md procedures/explorer.md procedures/implementer.md procedures/planner.md procedures/runner.md procedures/test-engineer.md INDEX.md build-fix-loop.md code-review-iterate.md dependency-bump-sweep.md doc-reconcile.md fan-out-adversarial-verify.md flaky-test-hunt.md incident-triage.md loop-until-dry.md migration-pipeline.md perf-profile-iterate.md red-green-tdd.md security-finding-verify.md autopilot-pipeline.md autopilot-shipping-gate.md loop-library.md loop-spec-template.md
