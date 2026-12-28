# Subagent Kit

## Contents

- [When delegation is worth it](#when-delegation-is-worth-it)
- [The dispatch spec (use this shape, nothing extra)](#the-dispatch-spec-use-this-shape-nothing-extra)
- [Choosing the agent + model + effort](#choosing-the-agent--model--effort)
- [Companion agents (this skill's core squad)](#companion-agents-this-skills-core-squad)
- [Fork subagents (`subagent_type: "fork"`) - when to inherit history instead of starting fresh](#fork-subagents-subagent_type-fork---when-to-inherit-history-instead-of-starting-fresh)
- [Structured output (define the shape, every time)](#structured-output-define-the-shape-every-time)
- [Parallelism & integration](#parallelism--integration)
- [Claim before work (shared todo board)](#claim-before-work-shared-todo-board)
- [Colony protocol (siblings)](#colony-protocol-siblings)
- [Colony mux mode (opt-in, tmux)](#colony-mux-mode-opt-in-tmux)
- [Shared TOOLS and NON-INTERACTIVE blocks (inlined at dispatch)](#shared-tools-and-non-interactive-blocks-inlined-at-dispatch)
- [Anti-patterns](#anti-patterns)

How to dispatch a subagent so it stays small, focused, and returns only what you need.

## When delegation is worth it

The main loop does the work. A subagent costs a fresh context and its tokens, knows only what the brief says, and has to rebuild what you already hold. On the ten cases measured for Atlas 19, no agent role scored better as a separate subagent, and nearly all cost more (`contracts/scope-matrix.json` `loop.roles`).

- Worth it, as a `WHY:` line in the brief: `parallel` (independent slices at the same time), `context` (bulky output, you need only the answer), `check` (fresh eyes on finished work; completeness-critic, docs-auditor), `asked` (the user asked). `atlas:verifier` and `atlas:ui-runtime-tester` need no reason.
- Not worth it: a lookup, an edit, a plan or a docs update that the next step needs anyway.

`ATLAS_MODE=team` drops the `WHY:` rule and sends every working role to a team: `team-mode.md`.

**How to brief:** the brief is the only context the subagent has, so give the goal, the target paths, what is already ruled out and the exact deliverable.

## The dispatch spec (use this shape, nothing extra)

Pass paths and goals, not file contents. The subagent's prompt is its entire system prompt; every extra sentence is context it spends before starting.

This shape is enforced, not advised: the dispatch tripwire DENIES an `atlas:*` dispatch whose prompt omits `GOAL:`, `DELIVERABLE:` (or `DELIVERABLES:` / `DELIVERABLE(S):`), `SUCCESS CRITERIA:`, `OUT OF SCOPE:`, or `STOP CONDITIONS:`, and denies one that carries more than a single `GOAL:`. A prompt missing only `REPORT:` is not denied: the tripwire appends the default `REPORT:` line (`DEFAULT_REPORT_LINE`), but name the container fields yourself. A dispatch with no finish line is the one that runs for an hour; two GOALs in one prompt is a wave crammed into one context instead of delegated. The mechanical agent `atlas:runner` additionally requires a numbered `STEPS:` block (see "Mechanical tier" below).

**Dispatch contract (enforced by `hooks/dispatch_tripwire_core.py`; every denial is friction row `dispatch_denied:<code>`).** One line per requirement:

- A name (code `name`): `DENY - this <tool> dispatch to <agent> carries no `name`.` The lead does not need to pass one: the hook names an unnamed dispatch itself (`_name_missing`, `_inject_name`) unless `ATLAS_AUTONAME=off`, which turns the miss into this deny.
- `TOOLS:` block naming `ToolSearch` and a code-nav token (code `toolkit`, `_toolkit_gap`). The gate demands it only when lean-ctx is loadable: the `lean-ctx` binary is on PATH and an MCP server for it is defined and not disabled for the project (`_lean_ctx_reachable`, `_lean_ctx_loadable`); an enabled-list name with no definition, or a disabled server, counts as not loadable. Otherwise a `TOOLS:` line naming native Grep, Glob, Read passes. Shared rule: name the code-navigation tools the harness provides.
- `WHY: parallel | context | check | asked` line (code `loop`, `atlas_loop.refusal`): a folded role, or a user-level or built-in type, without a reason that applies is sent back once: `LOOP - do this work yourself in this conversation`, with the path of the role's method. Not in `ATLAS_MODE=team`.
- `SCOPE: <class>/<effort>` line (code `scope`, `_SCOPE_LINE`): `DENY - this dispatch to <agent> has no `SCOPE: <class>/<effort>` line.`
- Any foreign-type dispatch, or a working-role `atlas:*` dispatch (implementer, test-engineer, runner; ui-runtime-tester only in team mode), with tmux on PATH (code `team`, `_team_note`): denied as `ROUTE - this work goes to a tmux team`, with the `atlas_mux.py spawn-team` command (`--role R --count N` for `WHY: parallel`, `--role R` for one `WHY: context` seat, the full team for `WHY: asked` and in team mode) and the prompt saved as its task file. Routing: 2 or more slices of any role go to `spawn-team`; one in-process atlas dispatch at a time is for a single-slice read-only lookup or a closing role (planner, verifier, completeness-critic, docs-curator, docs-auditor). With tmux a read-only or closing dispatch is denied while another in-process atlas dispatch is open, and a read-only one (explorer, db-prober) when its lookup has 2 or more slices. No tmux, omp or `ATLAS_TEAM_GATE=off`: the 2nd in-process working-role dispatch of a run whose scope has 2+ working seats gets an advisory.
- `GOAL:`, `DELIVERABLE:`/`DELIVERABLES:`/`DELIVERABLE(S):`, `SUCCESS CRITERIA:`, `OUT OF SCOPE:`, `STOP CONDITIONS:`, `REPORT:` (code `spec`, `REQUIRED_SPEC_BLOCKS`): `DENY - this <tool> dispatch to <agent> is unbounded: missing <labels>.` A missing `REPORT:` alone is injected, not denied; the first spec offense per session is an advisory.
- A single `GOAL:` (code `multi_goal`): `DENY - this <tool> dispatch carries N GOAL: blocks.`
- `atlas:runner` only: numbered `STEPS:` (code `steps`): `DENY - an atlas:runner dispatch must carry numbered STEPS:`.
- Do not pass `model` (or `effort`); agents pin their own model in frontmatter, and that pin (not any param) decides whether a read-only role is exempt from the concurrent-dispatch deny: `atlas:explorer` (haiku) and `atlas:db-prober` (sonnet) may run in parallel, a read-only role pinned to opus or to nothing may not (`_cheap_exploration`). Passing one is denied: `DENY - this <tool> dispatch to <agent> overrides model with '<m>'.` (code `model_override`; `effort_override` for effort).
- No built-in agent types (code `builtin_agent`): `DENY - this <tool> dispatch uses the built-in agent '<type>'` (`_builtin_agent`); `ATLAS_BUILTIN_AGENT_NUDGE=off` disables.
- A subagent never dispatches: `DENY - a subagent must never dispatch another subagent.` (`_deny_nested_dispatch`, code `nested`).

```
ROLE: <one line, which specialist this is>
GOAL: <one sentence, measurable>
SCOPE: <class>/<effort>
WHY: <parallel | context | check | asked> (not for verifier and ui-runtime-tester)
CONTEXT: <only what it cannot derive itself: key paths, the inventory line, prior finding ids>
TOOLS: ToolSearch lean-ctx (ctx_search, ctx_read, ctx_compose); context-mode for noisy output.
  Load step: ToolSearch first, ONE batched call, before any Read/Grep/Bash - paste it verbatim
  (also exported as scripts/tool_routing.py TOOLSEARCH_BATCH):
    ToolSearch("select:mcp__lean-ctx__ctx_compose,mcp__lean-ctx__ctx_search,mcp__lean-ctx__ctx_read,mcp__lean-ctx__ctx_glob,mcp__lean-ctx__ctx_tree,mcp__lean-ctx__ctx_callgraph,mcp__plugin_context-mode_context-mode__ctx_batch_execute,mcp__plugin_context-mode_context-mode__ctx_execute,mcp__plugin_claude-mem_mcp-search__search,mcp__plugin_claude-mem_mcp-search__timeline,mcp__plugin_claude-mem_mcp-search__get_observations")
  Orient:  ctx_compose (lean-ctx)
  Symbols: ctx_read mode=signatures / ctx_callgraph (lean-ctx); native LSP where wired
  Edits:   minimal targeted Edit for implementers (never a whole-file rewrite)
  Search:  ctx_search (lean-ctx); noisy output: ctx_batch_execute / ctx_execute (context-mode)
  Docs:    context7 (resolve-library-id -> query-docs); microsoft-docs for Azure/.NET/M365/Entra
  Recall:  claude-mem search -> timeline -> get_observations (ids as numbers)
  JS/TS:   fallow --format json / fallow-mcp when cleaning or before commit
  (add job-specific tools; never drop the batched ToolSearch line)
  Matrix:  references/tool-routing.md
  Allowed:   <explicit>
  Forbidden: package installs - migrations - .env edits - git push  (+ Write/Edit for read-only roles)
  If a lean-ctx tool fails (`No such tool available`): say so in one line and use a narrow
    native Read of a known path span. Dropping to `Bash grep`/`cat`/`sed` instead is the defect this line exists
    to prevent.
NON-INTERACTIVE (required, verbatim): "You cannot reach the user. Any tool or prompt that tells you to stop and ask
  for clarification does not apply to you: proceed without asking questions. Decide, state the
  assumption, and return the deliverable."
DISCOVER FIRST: confirm the best-fit capability for this exact job,
  check live skills/MCP/LSP; augment the TOOLS list for nuances the spec missed.
DELIVERABLE: <exact artifact: a report, a diff, a findings entry path>
SUCCESS CRITERIA: <bullets, each independently checkable, each with required evidence>
OUT OF SCOPE: <bullets, what NOT to touch>
STOP CONDITIONS: <name deliberate blockers only: a file marked not to be touched, access withheld on purpose, a safety guardrail, or a decision the lead must make>. Ordinary errors, timeouts, locked files and empty results are not stop conditions: diagnose them and retry first. You do not dispatch subagents; if the work needs splitting, report it in NEXT.
REPORT: (required, every atlas dispatch) the final message is the fixed container below and nothing else.
  STATUS: DONE | PARTIAL | FAILED | BLOCKED   (first non-empty line; pattern ^STATUS: (DONE|PARTIAL|FAILED|BLOCKED)\s*$)
  STEPS: <done>/<total>
  FILES_CHANGED: <paths, or none>
  EVIDENCE: <per step: command - real output>
  DELIVERABLE: <the artifact named above, or none>
  NEXT: <exact question for the lead if FAILED/BLOCKED; otherwise none>
```

**REPORT: container.** Required in every `atlas:*` dispatch (the tripwire injects a default `REPORT:` line when it is the only block missing; the dispatch should name the fields `STATUS`, `STEPS`, `FILES_CHANGED`, `EVIDENCE`, `DELIVERABLE`, `NEXT`). On Claude Code, `hooks/worker_report_gate.py` (SubagentStop) blocks an `atlas:*` subagent whose final message is not that container, once per agent id; on omp, `omp/worker-report.ts` injects the report `outputSchema` (strict) into atlas task items. Kill switch `ATLAS_GATE_REPORT=off` (also `ATLAS_GATE=off`) for the gate; `ATLAS_WORKER_SCHEMA` for the omp schema injection. Source of truth: `plugins/atlas/contracts/worker-protocol.json`.

**Mechanical tier (`atlas:runner`).** For a task that is fully specified as exact steps, dispatch `atlas:runner` instead of `implementer`: Claude Code `model: haiku`, `effort: low`; on omp the roles `[@atlas-mechanic, @smol]` with thinking off. Limits: at most 7 steps on at most 5 named files. The dispatch carries a numbered `STEPS:` block (denied when missing, unnumbered, or over the cap) in addition to the six blocks above; the runner runs each step as written, records the command and real output, stops with `BLOCKED` on anything unexpected, and posts one board note to the lead when finished. It never dispatches. Source of truth: `plugins/atlas/agents/runner.md` and `plugins/atlas/contracts/worker-protocol.json`.

The spec above is the full form. Its load-bearing core is the **4-part brief**, never dispatch without all four:

1. **Task**: the one specific job (`GOAL`).
2. **Product**: exactly what to produce (`DELIVERABLE`).
3. **Where to save**: the path outputs land in (`.atlas/evidence/`, `.atlas/.run/`, a findings entry).
4. **Prior context**: only what the agent cannot derive itself (`CONTEXT`): paths, the failing case, finding ids.

For how to slice work into stages and when to fan out at all, see `multi-stage-planning.md`. For how the verify/critic agents confirm a result, see `verification-and-grounding.md`.

## Choosing the agent + model + effort

- Pick the agent type from `capability-routing.md`. Model and effort already live in each agent's
  frontmatter per the tier tables in `SKILL.md` - **sonnet is the ceiling for every `atlas:*`
  companion**, and effort is `low` except for the three that render an independent verdict. The tables
  are defaults measured on earlier models; on a new model, re-measure them with an effort sweep. Only
  override at dispatch time with a stated reason; "this feels hard" is not one. An underspecified
  prompt is the usual cause, and the fix is the prompt.
- Read-only roles (explore, verify, db-probe, ui-test) -> `disallowedTools: [Agent, Task, TaskCreate, TaskGet, TaskList, TaskUpdate, Write, Edit, MultiEdit, NotebookEdit]`. Every agent file also adds `Artifact` and the 12 `mcp__plugin_armada_<name>` servers to `disallowedTools` (context cost; see `docs/audits/2026-11-21_atlas-context-footprint-audit.md`).
- Parallel editors of the same tree -> crew leases on disjoint files, the default. Only when two writers truly collide on the same files: `atlas_wt.py add <name>` per writer (worktree `.atlas/wt/<name>`, branch `worker/<name>`); the brief names that path as the ONLY place the worker edits and demands branch + head sha in the report. Verifier per branch, then `atlas_wt.py merge <name>` one at a time (see `implementation-units.md`). Harness `isolation: "worktree"` remains acceptable where the lead cannot pre-create worktrees. Subagents do not create branches, worktrees or PRs and do not push, because the lead owns the git policy; they commit only when the brief says so, on the branch the brief names (see `${CLAUDE_PLUGIN_ROOT}/references/git-policy.md`).
- Cap long/background jobs with a turn budget. 2+ independent jobs run as one `spawn-team` (see Parallelism & integration).
- **Subagents do not talk to the user.** A subagent that
  hits a genuinely user-owned decision (destructive action, scope fork, missing
  credential) STOPS and returns a `DECISION NEEDED: <question + options>` line in its
  report instead of guessing. The orchestrator collects these and asks the user itself,
  batching related decisions: `DECISION NEEDED:` at the top of the reply, numbered options, default named, then end the turn.

## Companion agents (this skill's core squad)

Use these by name as `subagent_type`. They already carry the orchestrator's discipline; your spec just supplies GOAL + CONTEXT + paths.

| Agent | Use for | Model | Effort | Writes? |
|---|---|---|---|---|
| `atlas:explorer` | map a feature/module, find owners, trace a call path | haiku | low | no |
| `atlas:runner` | mechanical edits/commands from <=7 exact numbered STEPS on <=5 files; no decisions (`STEPS:` required) | haiku | low | yes (only the named files) |
| `atlas:implementer` | make one bounded change correctly, run the local gate | sonnet | medium | yes |
| `atlas:verifier` | adversarially confirm a finding/fix in a fresh context | sonnet | medium | no |
| `atlas:db-prober` | read-only schema / RLS / grants / indexes / EXPLAIN | sonnet | medium | no |
| `atlas:ui-runtime-tester` | actually run the FE and validate observed behavior | sonnet | low | no |
| `atlas:test-engineer` | author and run tests for one slice per the atlas-testing skill; seeded-fault proof, mutation report | sonnet | medium | yes (test files only) |
| `atlas:planner` | decompose a task into a numbered, failable-check stage map | sonnet | high | no |
| `atlas:docs-curator` | keep `docs/` as the single source of truth, current with the work | sonnet | low | only under `docs/` |
| `atlas:docs-auditor` | audit `docs/` for drift against the code/behavior | haiku | low | no |
| `atlas:completeness-critic` | final "what did we miss" gap pass; findings seed the next wave | sonnet | medium | no |

For domain depth, route instead to the installed specialists (`backend-architect`, `frontend-developer`, `security-engineer`, `debugger`, `devops-automator`, `code-reviewer`, `test-engineer`, `test-executor`, `secondary-expert-validator`, `codebase-explorer`), same spec shape.

## Fork subagents (`subagent_type: "fork"`) - when to inherit history instead of starting fresh

A fork inherits the full conversation history, the parent's system prompt, tools, and model. Its first request reuses the parent's prompt cache. It requires `CLAUDE_CODE_FORK_SUBAGENT=1` (set globally on this machine). Fork is not a frontmatter field on an agent `.md` file - there is no such agent definition; `fork` is chosen at dispatch time, per call, by passing it as the `subagent_type`. A fork cannot spawn further forks.

A fork is for `WHY: parallel` or `context` work that needs this session's history; planning, gap passes and docs normally happen in the loop itself. Route by whether the dispatch's value comes from everything already said this session:

| Dispatch | Fork? | Why |
|---|---|---|
| `atlas:planner` | fork | decomposition needs the whole task history to be correct |
| `atlas:completeness-critic` | fork | judges gaps against everything already claimed or done this session |
| `atlas:docs-curator` | fork | writes docs reflecting the session's actual decisions, not a re-explained summary |
| synthesis / summary dispatches | fork | the output IS a compression of this conversation |
| `atlas:verifier` | never | law 5 independence requires a fresh context carrying none of the orchestrator's assumptions |
| `atlas:explorer` | never | cheap read-only lookup with no history dependency - forking defeats the point of a light dispatch |

**Fallback:** if fork is unavailable (env var unset, older CLI), dispatch the same role as a normal fresh subagent with a fuller brief - restate the relevant history in `CONTEXT` - and keep going. A missing fork does not fail the wave.

**Cost caution:** a fork inherits the parent's model and effort, so the agent file's `model: sonnet` /
`effort: low` do NOT apply - a fork off an opus orchestrator runs on opus. Fork only when inheriting
this session's history is the point; otherwise dispatch fresh and let the agent's own tier hold.

**Caution:** a fork inherits the orchestrator's assumptions verbatim, unexamined. Anything that needs independent judgment - a verifier, a second opinion, any check that must not be contaminated by what the orchestrator already believes - must not fork. "Never fork verifier or explorer" is guidance (convention only, not enforced: no hook denies `subagent_type: fork` for them).

## Structured output (define the shape, every time)

Every dispatch must specify the EXACT format the subagent returns: a named schema or a precise template. Unstructured reports are not comparable across a wave, and the orchestrator wastes context re-parsing prose. Define the shape up front so reports come back parseable and diffable.

State it in the spec's `REPORT BACK` line. A reusable schema:

```
SCHEMA: subagent-report v1
summary:    <2-3 sentences: what you did and the verdict>
findings:   [ { claim: <one line>, evidence: <file:line | cmd output | screenshot path>, severity: critical|high|medium|low } ]
unverified: [ <claim with no failable check: why it could not be proven> ]
next_step:  <single proposed action, or "none">
```

Match field names across a wave so results stack. For a verification dispatch, add `verdict: confirmed|refuted|needs-evidence`. For a planning dispatch, return the numbered stage map from `multi-stage-planning.md` instead.

## Parallelism & integration

- **Default flow for parallel slices:** classify, `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_resolve.py" <class> <effort> --paths a,b`, then `atlas_mux.py spawn-team --role R --count N --task-file F` (omp: `atlas_team`) with a `## member:` heading per independent slice; you plan, check and close. A full matrix team (`--class C --effort E --paths a,b --task "..."`, no `--role`) is for `ATLAS_MODE=team` or when the user asks for one. A slice that needs another slice's result is not a slice: do it in the loop; `atlas_mux.py wait --team T --max-s 120` in the foreground (Bash timeout 180000) until finished, sending one line per return (header, `2/5 seats reported`, each seat plainly: `implementer-2 running pytest, 3m`), read each `report:` path, `atlas_mux.py reap --team T`. Routing: 2 or more slices of any role go to `spawn-team`; one in-process atlas dispatch at a time is for a single-slice read-only lookup or a closing role (planner, verifier, completeness-critic, docs-curator, docs-auditor). Working roles run in-process only without tmux: one at a time, with `SCOPE: <class>/<effort>` and its role on that team, or the tripwire denies it (`ATLAS_SCOPE_GATE=off` = advisory).
- Worktree worker lifecycle: workers commit their own work in their worktree before exit. `atlas_mux.py reap` auto-commits any leftovers, then merges the branch back (clean lead tree) or applies the worker diff on top of the lead tree with --3way (dirty lead tree, snapshot base), and deletes the worktree and branch. A real conflict keeps the worktree and branch and is reported with the files; unmerged work is never force-removed. Session boot also starts a detached `atlas_mux.py reap-stale --root <repo>` (kill switches `ATLAS_GIT_GUARD=off`, `ATLAS_GIT_AUTOCLEAN=off`) that reaps teams whose lead session died, or whose session is held open only by dead panes with no `wait` running: 5 minutes after the last exit when every seat succeeded, 30 minutes otherwise. The sweep also runs from the Stop hook and after `spawn-team` while team records exist, one per repo at a time. `wait` itself reaps a team whose seats all succeeded, so an explicit `reap` afterwards is a no-op; a best-of-N team loses its panes but keeps its record and worktrees for `pick-attempt`. A team with a seat that never reported, or a cut-off Pi seat that can resume, is kept. Swept teams get the same automatic merge as `reap`, with no question; a conflict leaves the branch and worktree in place.
- **In flight:** the resolved `max_parallel`. As a team is reaped, read its board, then spawn dependents.
- **Independent vs related:** only parallelize truly independent jobs. Related failures (one fix may resolve several) go to one agent first.
- **CONFLICT-CHECK before every wave (required):** for each agent in the wave, list its expected write/touch set (files/paths it will create or modify) and any ordering need (whether it consumes another agent's output). If two agents would write the same file or one needs another's output, they are not independent for that wave - either give the colliding agents the dispatch-time `isolation: "worktree"` option (a dispatch-time Agent option, not agent-file frontmatter) so their edits land in isolated worktrees, OR serialize just those agents while still fanning out the rest. Read-only agents have no write set and pass automatically. See `multi-stage-planning.md` for the full precondition.
- **Integrate:** after a wave, check for conflicting edits, run the affected gate, then mark findings. A verifier's `rejected` sends the item back to the loop, or to a *fresh* seat in a parallel wave, with the failure attached: three failed attempts -> mark `needs-human`, defer, move on.

## Claim before work (shared todo board)

The project board at `<root>/.atlas/.run/todos.json` is shared between the
orchestrator and every subagent. An agent working in parallel claims its item
before starting, so two agents never build the same thing:

    python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_todo.py" claim --id <id> --owner <agent-name>

- One item per agent. `claimed_by_other` means someone else holds it: claim a
  different open item or stop and report.
- Optional native mirror (env-gated): when the lead exports `ATLAS_TASKS_MIRROR`,
  mirror your claim with a TodoWrite item (content `[<phase>] <content>`) at
  claim time and mark it completed when you post your completion. The atlas board
  stays the source of truth - don't duplicate status updates beyond the one
  completion; skip entirely when the var is unset or off.
- `--force` steals a stale claim (30 min idle). Do not force-steal a live agent's item, because its owner would lose work in progress.
- Done: `complete --id <id> --evidence "<command + output, or file:line>"`.
- Hand back your final report with `report`, the sanctioned path for a read-only worker
  that cannot run `note` through its own pane wrapper:
  `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_todo.py" report --owner <agent-name> [--to <lead>] [--channel <chan>] [--file <path>]`
  (body from `--file`, default stdin; `--to` defaults to `lead`; `--owner` defaults to
  `ATLAS_WORKER_NAME`). The body must carry a line `STATUS: DONE`, `STATUS: FAILED` or
  `STATUS: BLOCKED`; without one the call fails with `report_missing_status` (a progress
  or waiting message is not a report; `note --kind report` is held to the same rule).
  `report` appends the closing `exit 0` (STATUS: DONE) or `exit 1 [failed: see STATUS]`
  line that `atlas_mux.py wait` reads when the body has none. A report longer than
  `ATLAS_NOTE_MAX_BYTES` (default 8192) is not refused: the note keeps its START (STATUS
  and the findings lead) plus the closing `exit` line and a marker
  `[truncated N bytes; full report: <path>]` naming the full copy, saved 0600 under
  `.atlas/.run/board/reports/`. Any other note kind over the cap is refused with
  `body_too_large`.
- Add an item from the CLI: `atlas_todo.py add [--unique] --session <session_id> "<text>"`.
  `--unique` makes the add idempotent per (session, exact content) across every
  status and archived items: a repeat returns `{"ok": true, "duplicate": true,
  "item": <existing>}` and appends nothing (use it for imports that can replay).
- Post a durable note instead of holding state in chat:
  `atlas_todo.py note --owner <agent-name> [--to <owner-or-all>] [--item <id>] "<text>"`,
  and read what others left with `atlas_todo.py notes`.
- Every `TodoWrite` call is mirrored into the board and keeps claims on matching
  content, and a completed claim now survives the mirror too: when the lead
  rewrites its list, your `complete` stays complete. Board read:
  `atlas_todo.py list --session <session_id>` (or the dashboard Work tab).

## Colony protocol (siblings)

Dispatches into the colony are named, and the name is load-bearing. A dispatch
without a name (`<role>-<slice>`, e.g. `auth-explorer`) gets one from the dispatch
tripwire (`ATLAS_AUTONAME=off` turns that into a deny): only a named sibling
appears on the sibling roster, and the roster is what makes the channel below
work. The lead does not need to pass `name`. One exception: with
`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1` the name requirement is lifted - in
teams mode a named dispatch from the main conversation launches as a teammate
(inherits the lead's effort, runs in the lead's cwd) instead of a scoped
subagent, so atlas workers must stay nameless to keep their definition's
effort/model tier and guardrails.

- Siblings message each other, not just the lead. Before touching a file a
  sibling may own, or when blocked on a sibling's output, message that
  sibling by roster name (Claude Code: `SendMessage`; on omp: `write` to
  `agent://<name>`) - one exchange, then move on; never wait twice on the
  same sibling.
- Quick coordination goes by `SendMessage` (denied: skip it; the board note below and the final report are the transport); durable state goes on the board:
    python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_todo.py" note --owner <name> [--to <name-or-all>] [--item <id>] "<text>"
- The sibling roster is a snapshot taken when you start [harness fact, unverified here]: a sibling spawned after
  you is not on it. Missing an expected sibling -> read `atlas_todo.py notes`
  and address it with `note --to <name>` instead.
- Touch the board only through `atlas_todo.py`. Do not edit `todos.json` or
  `board/*.jsonl` directly, because direct writes skip the lock and can erase a sibling's claim.
- The lead alone dispatches and declares done. Siblings report to the lead,
  not to the user, and do not dispatch other subagents, because only the lead tracks the whole run.

## Colony mux mode (on by default, tmux default transport)

Mux mode is on by default (`ATLAS_MUX=off` disables it; `scripts/atlas_mux.py:586`). The lead must run that command per worker to get its own
headless process in its own window of the tmux session `atlas-<run>` (one
window per worker). The transport is tmux (or `claude --bg` without tmux). Dispatches via Agent/task are never rerouted to mux.
This per-worker `spawn` is the manual path; the default for 2+ workers is
`atlas_mux.py spawn-team` (Parallelism & integration), which sizes the team
from the resolver. In-process named dispatch + board remains for a single
scoped worker. Watch the panes on the dashboard's Colony page.

    python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_mux.py" spawn --run <id> --harness <harness> \
        --name <Name> --agent <role> --prompt-file <brief.md> [--model M] [--effort E | --thinking T]
    python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_mux.py" status --run <id>
    python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_mux.py" kill --run <id>     # idempotent

- Tiers come from the agent definition: Claude
  `claude -p --agent atlas:<role> --model <model> --effort <effort> --permission-mode acceptEdits`;
  omp `omp -p --model=<concrete> --thinking=<thinkingLevel>` (omp has no `--agent` flag, so
  the role's body is prepended to the brief).
- Tier enforcement: `spawn` refuses (`ok:false`, exit 2, before any pane call; the error
  names the role and the agents path searched) when the definition is missing or yields no
  model. The only override is an explicit `--model` AND the harness tier flag (`--effort`
  for claude, `--thinking` for omp); `--model` alone is still refused.
- omp model resolution: a `@role` alias in the definition's `model:` list (or in
  `--model`) is replaced by the CONCRETE selector under `modelRoles` in
  `~/.omp/agent/config.yml` (`ATLAS_MUX_OMP_CONFIG` overrides the path); the first pattern
  that resolves wins and omp receives that concrete selector. Nothing resolving = refused.
- Each worker pane gets `ATLAS_PROJECT_ROOT`, `ATLAS_WORKER_NAME` and the lead's `FORWARDED_ENV` switches as `env K=V` pins inside the pane command itself (so a shell that resets its environment cannot drop them), whatever the transport. `atlas_todo.note` is the
  single writer of `.atlas/.run/board/<Name>.jsonl`: run-worker posts exactly ONE
  `kind=report` note to `lead`: the `STATUS..end` block of the worker's output, else its
  last 20 non-noise lines, then `exit <code>` (plus ` [failed: <reason>]` on failure). The
  full output goes to `.atlas/.run/logs/<Name>.log`. `omp -p` exits 0 on
  `Model "..." not found` and on HTTP 402, so output matching model-not-found / 402 /
  credit / auth patterns is recorded as `exit 1`.
  Workers post their own notes with `atlas_todo.py note --owner <Name>`, and a final report with
  `atlas_todo.py report --owner <Name>` (needs a `STATUS:` line; see "Claim before work").
- claude-bg workers have no run-worker wrapper: the brief itself carries the note command,
  and - only when the lead exports `ATLAS_LEAD_AGENT` (its lead session name) - a best-effort
  native wake: send the same report text via `SendMessage` (skip when denied) to that session right after
  posting the note (no retries; skip when unset or the session is not listed). The board
  note is the transport of record.
- The lead needs nothing beyond `atlas_todo.py notes --channel <its lead subchannel>`; no
  separate `--to lead` read. `atlas_mux.py wait --team T` prints a per-member state line
  (`reported`, `dead` or `running`) to stderr every `--progress` seconds (default 60, `0` = off)
  and returns as soon as every member has reported or is dead without a report, or at
  `--timeout` (default 600). `duration_s` and `elapsed_s` are `null` when the team record
  has no start time.
- Not Claude Code agent teams: teammates inherit the lead's effort, which would erase
  the per-role tiers.
- Test-only: `ATLAS_MUX_WORKER_CMD` / `--command-override` replaces the harness command.

## Shared TOOLS and NON-INTERACTIVE blocks (inlined at dispatch)

The single source for these two blocks is the dispatch spec template above ("The dispatch spec"): the TOOLS block runs from the `TOOLS:` line through the line ending `to prevent.`, and the NON-INTERACTIVE block is the paragraph from `NON-INTERACTIVE (required, verbatim)` through `return the deliverable."` plus its parenthetical. Briefs kept in other skill files do not copy them; they carry one placeholder line each, `{{TOOLS_BLOCK}}` and `{{NON_INTERACTIVE}}`, and the dispatcher substitutes the template's text verbatim before dispatch (read only those template lines, e.g. with `sed -n`, not the whole kit). For a read-only role delete the `Edits:` line from the TOOLS block. A brief may add role-specific lines after the placeholder (for example `(no Write/Edit tools - read-only role)`). Briefs that need a narrower ToolSearch list keep only that list and use `{{NON_INTERACTIVE}}`. `skills/` files outside this kit must contain neither block (pinned by `scripts/test_skill_agent_conformance.py`).

## Anti-patterns

- x Pasting file bodies into the prompt when a path + symbol name suffices.
- x "Fix everything": unscoped agents wander. One domain per agent.
- x Letting an agent grade its own fix: verification is always a separate context.
- x Returning raw logs/diffs in the final message: return the distilled report; write bulky evidence to `.atlas/evidence/`.
- x Assuming a generated or downloaded file exists without reading it back - verify the path before acting on it. Use `${CLAUDE_PLUGIN_ROOT}` for plugin-internal paths.
- x Calling a deferred/MCP tool without loading its schema first (`ToolSearch` before the call); passing arrays or objects as strings causes `InputValidationError`.
- x Firing external/MCP/network calls without a timeout or retry; one transient failure should not silently kill the subagent.
