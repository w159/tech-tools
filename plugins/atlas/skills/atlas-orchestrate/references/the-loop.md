# The Loop

Load from atlas-orchestrate when the matching trigger fires. Content is authoritative for the skill.

The orchestration loop

## The loop

Flex the shape to the task; a quick fix may collapse to edit, check, verify; a full audit may iterate 1-4 many times. The loop runs **forward and backward** - if a later fix invalidates an earlier check, re-run that earlier check before proceeding. **No step is optional for a shipping change.**

0. **Orient (you, cheap).** Detect project + codebase roots (dirs with their own manifest). Read the *actual* run/test/build/lint commands from those manifests - never invent them. **Tool routing first (min context):** one batched ToolSearch per `references/tool-routing.md` / `scripts/tool_routing.py`; tree orient via lean-ctx `ctx_compose`/`ctx_search`, never Bash grep. **RECALL is a precondition to planning, not an optional nicety:** before you decompose any substantive task, query `claude-mem` (`search` -> `timeline` -> `get_observations`, ids as numbers) and `ctx_search` - and the committed `.agents/` notes if present - for prior work, decisions, and gotchas on *this task + this project*, and your orientation either cites what you found (source + the lesson you are reusing) or state explicitly "no prior work found". Then record the recall outcome once so run health reflects it: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_db.py" record-recall "${CLAUDE_CODE_SESSION_ID}" hit` if recall surfaced a usable lesson, else `... miss` (fail-open: skip silently if the command is unavailable). Skipping recall and re-deriving a gotcha that memory already held is a violation of this step. Note live lean-ctx/LSP/MCP/skill capabilities (and fallow on JS/TS). Scaffold per-root `docs/` artifacts. On boot or resume, reconcile recent work against docs/ per `${CLAUDE_SKILL_DIR}/references/session-lifecycle.md` before planning new work. Present a 5-10 line orientation + plan. **Gate before mutating anything.**
1. **Plan (you; `sequentialthinking` for non-trivial, the method in `references/procedures/planner.md` for real decomposition).** Produce a **numbered stage map**: each stage yields exactly one verifiable artifact and names a **failable check** (the exact condition that would make the stage fail). The map is a **living document** in `docs/plans/` - update it as reality diverges. **Mirror it into `TodoWrite` immediately** (one todo per stage, see "The visible plan") - the stage map is for you, the todo list is for the user. Per stage, also fix: here or a parallel slice, and the mandatory tools/skills. When a stage decomposes into multiple implementation units, give each a stable ID (`S<n>-U<m>`) in the stage map and pre-decide its evidence strategy (`proof-first` / `characterization` / `no-test-exception` - see `references/implementation-units.md`). Ambiguous *feature* work routes through `brainstorming` -> `make-plan` first. See `references/multi-stage-planning.md`.
2. **Build (here; parallel slices as a team).** Work the stages in order in this conversation: load the method for the step, pull Context7 docs for any library you touch, write the failing check, edit, run it green. Slices that share no files and are each worth a fresh context run at the same time as a tmux team. Routing: 2 or more slices of any role go to `spawn-team`; one in-process atlas dispatch at a time is for a single-slice read-only lookup or a closing role (planner, verifier, completeness-critic, docs-curator, docs-auditor). A brief states its `WHY:` line and follows `references/subagent-kit.md`.

   **One rule for the shape.** Classify the stage as `<class>/<effort>` and run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_resolve.py" <class> <effort> --paths a,b`: `loop.self` is your part, `loop.after` is what you call afterwards, and `max_parallel` caps a team. Spawn, wait, reap, and the dispatch contract: `references/subagent-kit.md` (Default flow). Stages with a data dependency are steps of this loop, in order.

   **Implementation-unit discipline applies to every code change, yours or a worker's (full checklists: `references/implementation-units.md`).** Four rules:

   - **Idempotency first.** Before starting a unit - always when resuming an interrupted run - check whether its acceptance criterion already holds on the current tree. Already satisfied and matching intent: record the check, mark the unit complete, change nothing. Partially satisfied: do only the remaining part and say which part already holds. Out-of-repo criteria (DNS records, console settings, live rows) decide from observed deliverable state, never from a clean tree.
   - **Name the evidence strategy before the edit.** Per unit, state `proof-first` (write/strengthen the test, observe the expected red failure for the right reason, THEN implement), `characterization` (capture current legacy behavior in a passing baseline test before refactoring it), or `no-test-exception` (rename/pure-config/manual surface - with the named replacement verification). Never leave the choice implicit: whoever edits is the only witness of red-before-green, and a choice made up afterwards cannot be audited. Find the existing test homes for every file the unit touches first; reuse before duplicating.
   - **Independent units run as bounded worktree waves.** Genuinely independent implementer units run as one spawn-team - after the Parallel Safety Check (committed dependencies; write sets disjoint AND no shared contracts/migrations/lockfiles/generated surfaces; no shared runtime singleton; acceptable merge cost; uncertainty resolved by reading the files, and contending units alone serialized) - each worker owning disjoint files under crew leases (a worktree via the `atlas-worktree` skill only for units that truly collide; `worker/<name>` in `.atlas/wt/<name>`, within `max_worktrees`), each worker given its base commit SHA to verify before editing, capped by the resolved `max_parallel`, integrated in dependency order with actual-tree inspection, never on the strength of the reports alone.
   - **Keep the evidence receipt.** Each unit leaves (a worker's DELIVERABLE includes) a `.atlas/evidence/<date>-<unit-id>-receipt.md` (changed files; evidence strategy; behavior_changed; verification command + observed result; when behavior changed - tests inspected/added/changed and the red or characterization observation) and the same fields condensed in REPORT BACK (step 3 folds them into findings.json).
3. **Verify (a re-run test or one separate agent) - the failable gate.** Run each stage's named failable check in a fresh context per law 5: reproduce the original failing case, derive an independent check, observe the result. This step asks "does the check pass on real execution?" - not "do I believe it works." **Write a `.atlas/.run/findings.json` entry for every implementer→verifier pair** so coverage is measurable and the completion gate's condition (g) has data to enforce. The format is one object per finding, written by the CLI below and documented in `references/scaffolding.md` ("findings.json schema"); use the stage id as `--id`.

   **Mechanical rule: every change, yours or an `atlas:implementer` dispatch, owes an independent check before any dependent stage starts - no exceptions, no "it's trivial."** What you owe is the *check*, not necessarily a second subagent. Two things satisfy it and they are interchangeable:

   - **A deterministic test run (the default).** Run the project's gate and record the outcome with `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_finding.py" --id <stage> --status verified --title "<one line>" --evidence "<test id>" --reproduction "<command>"`. A `verified` entry stamped during this run pairs an implementer exactly like a verifier dispatch does, and the Stop hook re-runs the command itself. A test cannot hallucinate, cannot be captured by a hook, and returns in seconds.
   - **An `atlas:verifier` dispatch (the exception).** Reach for it when no test can express the check - runtime behavior, a data claim, a security property, a docs-versus-code consistency question - and say in one line why.

   The completion gate blocks Stop on `max(0, unpaired_implementer_dispatches - verified_findings_stamped_this_run)`. A stage with neither a recorded test result nor a verifier dispatch is `pending`, not `verified`, and pending stages block dependents.

   **Fold each unit's evidence receipt into the ledger.** When a stage carried implementation units (step 2's discipline), stamp one findings entry per unit via the existing CLI - `--id <stage>-U<n>`, strategy and `behavior_changed` in `--title` ("retry path: proof-first, behavior_changed=yes"), changed files + test id + receipt path in repeatable `--evidence`, the verification command + actual result in `--reproduction` - so per-unit coverage is countable by the same gate that counts stages. The receipt is the implementer's self-report, not proof: a unit receipt never substitutes for the stage's independent check, and a stage with receipts but no check is still `pending`. A report missing receipt fields is not reconstructable from the tree afterward - recover what the tree allows, mark the rest unverified, and never fabricate the red-before-green observation the worker never reported. Full schema and example: `references/implementation-units.md`.

   **Right-size the work.** One bounded change with a gate that can prove it is an edit here and a recorded test result, not a squad. Multi-stage work is more steps of the same loop.

   **A subagent's `DECISION NEEDED:` is a hard stop, not a note.** A blocked subagent returns `DECISION NEEDED: <question + options>` instead of guessing (see `subagent-kit.md`). When you see that in a returned report, your very next action is to put those options at the top of your reply under `DECISION NEEDED:` and end the turn - before any further dispatch, before synthesis, before the wave continues. Relaying it as a line of prose in a long report is how decisions get lost: the user is watching output scroll, not reading it. If several agents in one wave came back blocked, batch their questions into that one block.

   **Subagents never dispatch subagents.** `Agent` (and legacy `Task`) are removed from every atlas agent's toolset and denied by the dispatch tripwire from any subagent context. If a returning agent says it needs another role, YOU dispatch it. **Per-stage gate (process rule for the lead, not machine-enforced):** dependents wait for `verified`. A stage's dependents do not start until that stage is marked `verified` by an independent `atlas:verifier` (or specialist) in a fresh context, per law 5, in `.atlas/.run/findings.json`. A stage marked `rejected` blocks its dependents - fix it here with the failure in view, and re-verify before any dependent runs. No hook gates dispatch on findings.json status; the completion gate (g) checks coverage only at Stop, so this gate is upstream of, and additional to, the end-of-session completion gate below.
4. **Self-critique (skeptical pass).** Distinct from step 3: assume the change is wrong and hunt for the case that breaks it - missed negative case, off-by-one, a sibling code path, an earlier check the fix may have invalidated. Before declaring done, run the "what did we miss" pass (`references/procedures/completeness-critic.md`) over the whole change set; for a high-stakes change dispatch it with `WHY: check` instead, so fresh eyes do it. Introspection is not verification; this pass exists to find what the failable gate did not think to check.
5. **Synthesize (you, Opus-tier reasoning).** Integrate verified results, update `.atlas/.run/STATE.md` + `findings.json`, reconcile durable docs/ with the docs-curator method, decide the next stage or finish.
6. **Gate writes.** Present any write/migration/cross-boundary action with blast radius + rollback before executing.
7. **Finish only through the gate below.**


## Exit criteria: the phase ledger moves the phase, the header only shows it

The header phase is read from the signed ledger (`.atlas/.run/phase/<sid>.json`); `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_phase.py" status --session <sid>` shows what is missing and the command that supplies it. Each transition needs its artifact, and the ledger moves by itself once the artifact exists (no `advance` calls). `record-plan --claim --evidence --check --reason-regex` records the theory, stage map, check and validate reason in one call. Writing a later phase in the header does not advance anything, and Stop rule x blocks a header ahead of the ledger. Full reference: `docs/architecture/phase-gates.md`.

- research -> theory: a claude-mem recall (when claude-mem is installed) and one recorded read or explorer report.
- theory -> test: `record-plan`, or `record-theory` with `path:line` evidence, `record-stages` with a check per stage, and `name-check` on a runnable test command.
- test -> validate: a captured red run of that named check (recorded by the hook from the real tool result).
- validate -> implement: the owner's `validate: approve` (effort high, or a design choice the owner did not name), else a reason regex (`record-plan --reason-regex` or `record-validate`) that matches the stored red failure.
- implement -> verify: every edit seat reported and the same check green after the red run.
- verify -> docs: a verified finding in `findings.json` from someone other than the code writers.
- docs -> done: the existing Stop rules a through w.

## Mechanisms for repetition and large fan-out

When the work is *recurring or iterative* (poll a deploy, refine until a condition converges, sweep a backlog), do not hand-roll the cadence: read `references/loop.md` (loop mode) to match the task to a curated **loop-library** entry and instantiate it - interval and self-paced loops hand off to the built-in `/loop` skill (unavailable or timers denied: iterate in the current turn to the stop condition or a cap, never claim a timer was set); fan-out loops run as a bounded parallel-plus-verify wave. For a *large deterministic fan-out/verify pass* (an audit, a sweep over many items, the same check applied across a whole surface), run it as a **Workflow** (Workflow tool absent / `disableWorkflows`: same shape as a tmux team via `spawn-team`, `wait`, `reap` or `atlas_crew.py run`): the atlas fan-out pattern spawns N independent workers as a tmux team (`spawn-team`, capped by the resolved `max_parallel`), closes each wave with an independent adversarial `atlas:verifier`, and repeats wave-by-wave until the queue is drained - resumable from `.atlas/.run/work-log.md` and `findings.json` if interrupted. The per-stage gate (step 3) governs each wave: a stage's dependents wait on its `verified` mark.


## Definition of done - the completion gate

You may **not** claim a change is done, fixed, working, or complete - and may not stop - until, for **every** shipping change, all four hold:

- an **execution-evidence artifact** under `.atlas/evidence/` that shows the *originally failing case now correct* - a red->green / before->after capture (the bug reproduced, then the same input passing), not merely that some command ran or a file appeared; and
- an **independent verifier report** from a *different* agent than the author, one that re-derived its own check from the original symptom (law 5); and
- **runtime evidence, not only test evidence.** For any user-facing change (page, flow, endpoint the user will click), an `atlas:ui-runtime-tester` pass against the running app is part of the *same wave's* verification - never a close-out garnish after all implementation waves. For any schema-touching backend change, the verifier confirms migration parity with the environment the user actually runs (tests that `create_all` their own schema prove nothing about it). A wave whose verifiers only saw green unit suites has not verified the wave; and
- **docs/ is current** - `CHANGELOG.md` and `ROADMAP.md` reconciled, and every affected durable subfolder (`architecture/`, `features/`, `specs/`, `audits/`, `lessons/`, etc.) updated. This is mandatory and gate-enforced, not optional cleanup. Session start and end follow `${CLAUDE_SKILL_DIR}/references/session-lifecycle.md`: reconcile docs/ at start; at end move every completed ROADMAP task to CHANGELOG with date and evidence.

**Close-out, in this order, before you say done.** Steps 1 and 2 are not advice: the completion gate enforces them as conditions (i) and (j), so a run that skips them is blocked at Stop, not merely non-compliant.

1. **Re-read the todo list.** Every item `completed`, or you name the exception out
   loud. An item still `in_progress` or `pending` means the run is not finished -
   this check is what stops a stage from being silently dropped.
2. **Close every worktree you opened.** A run that fans out writers leaves `git
   worktree` trees behind; they are not self-cleaning once they contain changes.
   For each one `git worktree list` still shows: **commit inside the worktree first
   if it is dirty** - `git -C <tree> status --porcelain` non-empty means uncommitted
   work that a merge would silently skip and `worktree remove --force` would
   destroy - then merge it into the local working branch (`git merge --no-ff
   <worktree-branch>`), then `git worktree remove` it (or `atlas_wt.py prune` / `atlas_git.py clean`) and delete the merged branch.
   A worktree with a conflict is a blocker to report, not something to discard;
   ask the user before deleting unmerged or dirty work, because it may be the only copy.
   Branch rules (reuse, no commits on protected branches, PRs only on request): `${CLAUDE_PLUGIN_ROOT}/references/git-policy.md`.
   Leaving trees behind is an incomplete run.
3. **Offer the push; never take it.** After merging, state the branch and the commit
   count and ask whether to push. `git push` is a law-6 write: it happens only on an
   explicit yes, in this message, for this push. Never push on your own initiative,
   because a push publishes the work to others; an earlier approval covers only that push.

**"Unverified" is not a completion state.** If you cannot produce the artifact, the change is **not** done - say so explicitly and stop; do not declare success and do not let "mark it unverified" stand in for verification. Run `superpowers:verification-before-completion` at the close. The completion-gate `Stop` hook (`references/hooks-automation.md`) is the machine backstop for these conditions (plus ROADMAP/README presence and a code-changed-but-docs-didn't drift check); it is opt-out (on by default when `docs/` exists and the run is flagged orchestrating; disable with `ATLAS_GATE=off`). Conditions (n) status header, (o) phased todo and (p) colony channel are in `references/laws-and-gates.md`.


