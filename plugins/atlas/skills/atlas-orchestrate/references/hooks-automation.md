# Hooks - make the discipline automatic

## Contents

- [Install (gated, idempotent)](#install-gated-idempotent)
- [1. `optimizer` - automatic prompt optimization](#1-optimizer---automatic-prompt-optimization)
- [2. `format` - format-on-edit](#2-format---format-on-edit)
- [3. `advisor` - catastrophic-command warning](#3-advisor---catastrophic-command-warning)
- [4. `completion-gate` - the Definition-of-done backstop (opt-out)](#4-completion-gate---the-definition-of-done-backstop-opt-out)
- [Skill graph check](#skill-graph-check)
- [Extending](#extending)

Hooks turn the orchestrator's rules into things that *happen on their own* instead of things
you have to remember. The plugin ships auto-loaded hooks via `hooks/hooks.json` on install
(no manual step). They are stdlib-only Python, self-contained under `hooks/` (except
`atlas_doctor.py` in `scripts/`), and fail safe on internal errors (fallow_gate is the one
hook that may *deny* a tool call, and only when fallow audit returns `verdict: fail`).

| id | event | script | what it does |
|---|---|---|---|
| `session-boot` | `SessionStart` | `hooks/session_boot.py` | activate the runtime: inject the contract/methodology, report claude-mem/context-mode/fallow state, surface past lessons |
| `optimizer` | `UserPromptSubmit` | `hooks/prompt_optimizer.py` | optimize the prompt through a local model before Claude sees it; trigger-gated |
| `advisor` | `PreToolUse` (Bash) | `hooks/bash_advisor.py` | advisory-only; emits a warning on catastrophic, near-irreversible commands only |
| `fallow-gate` | `PreToolUse` (Bash) | `hooks/fallow_gate.py` | agent gate: on `git commit`/`git push`, run `fallow audit --format json --quiet --explain --gate-marker agent`; deny on fail; skip if fallow absent (`ATLAS_FALLOW=off`) |
| `git-guard` | `PreToolUse` (Bash) | `hooks/git_guard.py` | git policy guard: denies or asks on commit/push to a protected branch, enforces the branch/worktree caps, gates PR creation per the `prs` policy; rules in `references/git-policy.md` |
| `recall-gate` | `PreToolUse` (all tools) | `hooks/recall_gate.py` | claude-mem recall is required once per session: the first main-thread call that is neither a claude-mem call nor `TodoWrite` is denied on every attempt until then (reason from `contracts/mandates.json` `recallGate`, 279 -> 197 B); a claude-mem call satisfies it. ToolSearch name variants are normalized. Armed when the claude-mem plugin is enabled; skips subagent transcripts; fail-open (`ATLAS_MANDATES=off`). omp twin: `omp/mandates.ts` (omp: armed only when a claude-mem route is callable now) |
| `format` | `PostToolUse` (Edit\|Write\|MultiEdit) | `hooks/format_after_edit.py` | auto-format the edited file (ruff/prettier/gofmt/rustfmt); synchronous under the plugin hooks.json (async only when installed via `install_hooks.py`). A formatter failure is a quiet skip, not a hook crash |
| `dispatch-tripwire` | `PostToolUse` + `PreToolUse` | `hooks/dispatch_tripwire.py` | Main loop (default): a dispatch of a role the loop does itself, or of a user-level or built-in type, without an applicable `WHY:` line is sent back once with the role's method (`dispatch_denied:loop`, `scripts/atlas_loop.py`); inline work has no limit; once per run a note names the context size past `ATLAS_LOOP_CONTEXT_AT`. The inline-edit, op-count and read-count denies below apply under `ATLAS_MODE=team` only. In both modes: armed-orchestrator spec guards plus two colony dispatch guards (armed sessions, `atlas:*` only): a dispatch with no `name` is named by the hook itself (`ATLAS_AUTONAME=off` turns the miss into a deny; named dispatches put the sibling on the roster for SendMessage and board notes; the guard stands down while `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`, because teams mode turns a named main-conversation dispatch into a teammate - inherits the lead's effort, runs in the lead's cwd - and atlas workers must stay scoped subagents; the name requirement is also lifted when `TMUX` is set but `TMUX_PANE` is empty), and a per-call `model` that overrides the agent definition's frontmatter tier is denied (`model: inherit` or no model accepts any; an unreadable definition fails open; the omp gate accepts omp's expansion of a frontmatter alias, e.g. sonnet -> anthropic/claude-sonnet-5). Independently, docs/ projects deny native Grep/Glob only when lean-ctx is reachable (binary on PATH AND a lean-ctx MCP server configured in `.mcp.json` / project or `~` Claude settings; the deny names the `ToolSearch("select:mcp__<server>__ctx_search")` load step; the exploration deny text is 126 B, was 343 B), otherwise a one-time allow-nudge, including subagents. The `TOOLS:` requirement on a dispatch uses the same loadability test, narrowed: lean-ctx counts only when its server is defined and not disabled (an enabled-list name with no definition, or a disabled server, does not), and then a `TOOLS:` line naming native Grep, Glob, Read passes; an allowed native call still counts toward and is subject to the armed inline-op threshold deny, and allow-nudge Read/Bash once per tool/session (`ctx_read`; `ctx_shell` / context-mode `ctx_execute`). `ATLAS_TRIPWIRE_HARD=off` disables denies, not nudges. It also denies `atlas:*` dispatches lacking GOAL/DELIVERABLE/SUCCESS CRITERIA/OUT OF SCOPE/STOP CONDITIONS/REPORT (the deny names exactly the missing labels and gives a paste-ready skeleton; REPORT fields STATUS, STEPS, FILES_CHANGED, EVIDENCE, DELIVERABLE, NEXT), with >1 GOAL, or lacking the batched ToolSearch+nav-tool TOOLS block, a `atlas:runner` dispatch without a numbered `STEPS:` block (cap 7), and any nested Agent/Task from a subagent (not disabled by `ATLAS_TRIPWIRE=off`). Footprint arming: an unflagged run is armed once the main thread has edited 3 distinct code files (`ATLAS_FOOTPRINT_FILES`, 0 disables). Worker exemption (10.4.1): a session with a non-blank `ATLAS_WORKER_NAME` (pinned by `atlas_mux`/`atlas_launch`) is never armed and gets no deny tier or STOP advisories; leads unchanged. Team deny (17.4.3, `_team_note`): the 2nd in-process working-role `atlas:*` dispatch of a run is denied (`dispatch_denied:team`) when the scope (the dispatch's `SCOPE:` line, else the scope `prompt_optimizer_core.resolved_scope` stored for the session) has 2+ working seats and tmux is on PATH; closing roles (planner, verifier, completeness-critic, docs-curator, docs-auditor) are never counted; a run that already launched a team or crew is skipped; the text names scripts under the literal `${CLAUDE_PLUGIN_ROOT}/scripts/`; with no tmux, under omp, or with `ATLAS_TEAM_GATE=off` the same text is an advisory. A shell call running `atlas_mux.py spawn-team` or `atlas_crew.py run` resets the inline-op counter like a dispatch. The run boundary is the user prompt. |
| `completion-gate` | `Stop` | `hooks/completion_gate.py` | **opt-out.** conditions (a)-(l), (n)-(s) and (v) remain orchestration-marker scoped; (m) blocks main-thread non-docs code with zero Task/Agent dispatches even without that marker. docs/ scope; disable with `ATLAS_GATE=off`. |
| `worker-report-gate` | `SubagentStop` | `hooks/worker_report_gate.py` | blocks (once per agent id) an `atlas:*` subagent whose final message is not the fixed `REPORT:` container (`STATUS`, `STEPS`, `FILES_CHANGED`, `EVIDENCE`, `DELIVERABLE`, `NEXT`; contract `contracts/worker-protocol.json`); fail-open; disable with `ATLAS_GATE_REPORT=off` or `ATLAS_GATE=off` |
| `nudge` | `Stop` | `hooks/nudge.py` | self-improvement: surface a past lesson and prompt to capture new ones; marker-gated, throttled |
| `ingest-session` | `Stop`, `SubagentStop`, `SessionEnd`, `PreCompact` | `hooks/ingest_session.py` | index the session transcript into the observability store for atlas-audit |

The dispatch tripwire, completion gate, and nudge additionally gate on the per-session
orchestration marker. The tripwire sets that marker automatically when an orchestration
skill (atlas-orchestrate, atlas-audit, atlas-ux-test) is invoked or an `atlas:*` subagent is dispatched; `mark-orchestrating`
remains as a manual fallback. The gates stay inert in ordinary non-orchestration sessions.
The tripwire's `PreToolUse` deny tier is independently switchable from its `PostToolUse`
advisory tier: `ATLAS_TRIPWIRE=off` silences drift coaching only (the nested-dispatch deny and the native-tool
policy are unaffected; the latter is switched by `ATLAS_TRIPWIRE_HARD=off`, which disables only
the deny tier and leaves the advisory nag in place). `hooks/validate-readonly-query.sh` is
not wired in hooks.json; it is a read-only SQL guard available for the DB-audit
subagents to invoke during read-only audits. In total 19 hook programs / 24 bindings are wired.

## Install (gated, idempotent)

```
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/install_hooks.py --list            # current coverage
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/install_hooks.py                   # plan (dry-run)
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/install_hooks.py --apply           # install the DEFAULT set: only hooks the plugin does not already run (currently none)
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/install_hooks.py --uninstall --apply
```

The plugin already runs prompt_optimizer, format_after_edit, bash_advisor and completion_gate through
`hooks/hooks.json` or `event_dispatch.BINDINGS`, so the default selection excludes every script wired
there (computed at run time) and `--apply` refuses to add one to settings.json: a second copy would run
the hook twice (double latency and context, and a Stop gate with the wrong timeout). Run it only to
inspect coverage (`--list`) or to install a hook the plugin does not wire.

It MERGES into the target settings file (default `~/.claude/settings.json`), never clobbering
existing hooks, and backs the file up before writing. Per law 6, present the plan and get the
user's go-ahead before `--apply` - installing hooks mutates their `~/.claude`. Hooks load on
the next session, not the current one.

## 1. `optimizer` - automatic prompt optimization

Automates "run my prompt through `ollama run prompt-optimizer:latest`, then paste the result."
Reaches the optimizer via the ollama **HTTP API** (`/api/generate`, clean text) and falls back
to the `ollama run` CLI if the server is down. Injects the rewrite as `additionalContext`
(it augments the prompt, never replaces it). See `references/prompt-optimization.md` for how to
read its output.

Because the optimizer is slow and `UserPromptSubmit` is synchronous, it is **trigger-gated by
default** - instant passthrough unless the prompt opts in - with a generous hook `timeout` so
Claude Code doesn't kill it mid-run.

The same hook also runs an **arm-early classifier** (`looks_substantive`), independent of the
optimizer path: it flags a prompt as substantive engineering work - an error/stack-trace signal,
a strong engineering verb (`refactor`/`audit`/`debug`/...) on its own, or a common verb
(`fix`/`add`/`build`/...) anchored to a concrete code reference - and marks the session
orchestrating via `atlas_db.mark_orchestrating` *before* any dispatch happens, injecting a nudge
to invoke atlas-orchestrate. Deliberately conservative (defaults to "trivial") since a false positive
costs more than a false negative - a wrongly-armed session gets denied by the dispatch tripwire.
Disable with `ATLAS_ENGINE_ARM=off`. The arm path also consults a local decision model unless
`ATLAS_DECISION=off`, which keeps regex only.
Once armed, `classify_scope` (a first-match keyword heuristic over the scope-matrix class names and aliases, not the decision model) picks a `<class>/<effort>`, `atlas_resolve.resolve` turns it into a team, and the nudge names the class, effort, seats with models and the next command (`atlas_crew.py run` for a writing class with 2+ working seats, `atlas_mux.py spawn-team` for a read-only one or whenever the team gate will route, one-seat scopes included (`atlas_hook_guard.team_gate_routes()`), one in-process `atlas:<role>` call otherwise). The resolved scope is stored per session under `.atlas/.run/atlas-scope/` and read through `resolved_scope()`; a prompt that does not arm clears it. Nudge cap 700 bytes (`_NUDGE_MAX_BYTES`).

Config (env vars, all optional):

| var | default | meaning |
|---|---|---|
| `ATLAS_OPTIMIZE` | `trigger` | `off` - `trigger` (opt-in prefix; `always` no longer auto-runs) |
| `ATLAS_OPTIMIZE_TRIGGER` | `opt:,optimize:,++` | comma-separated opt-in prefixes |
| `ATLAS_OPTIMIZER_MODEL` | `prompt-optimizer:latest` | ollama model tag |
| `ATLAS_OLLAMA_URL` | `$OLLAMA_HOST` -> `http://127.0.0.1:11434` | optimizer endpoint; a non-loopback URL is refused (stderr notice naming the host, nothing sent) unless `ATLAS_DECISION_ALLOW_REMOTE=1` (`_remote_refused` in `hooks/prompt_optimizer_core.py`) |
| `ATLAS_OPTIMIZE_CMD` | - | override: run this instead of ollama (`{prompt}` substituted) |
| `ATLAS_OPTIMIZE_TIMEOUT` | `25` | seconds before giving up (passthrough) |
| `ATLAS_OPTIMIZE_MINLEN` | `12` | skip triggered prompts shorter than this |
| `ATLAS_OPTIMIZE_LOG` | - | append an audit trail (original -> optimized) to this file |

Put env vars in `~/.claude/settings.json` under `env` (not just the shell profile -
non-interactive hook runs don't source it).

## 2. `format` - format-on-edit

Picks a formatter by extension and runs it in place using the **project's own config**. It runs
synchronously under the plugin `hooks.json` (no async flag); `async: true` applies only when installed
via `install_hooks.py`. No-op when the formatter isn't installed. Keeps diffs minimal so
verifier subagents and reviewers see only real changes, not whitespace. Coverage: `.py`
(ruff->black), prettier-family (`.ts/.tsx/.js/.json/.css/.md/.yaml/...`, prefers the repo's local
`node_modules/.bin/prettier`), `.go` (gofmt), `.rs` (rustfmt).

## 3. `advisor` - catastrophic-command warning

Advisory-only: never alters approval or emits a `permissionDecision` field. On every Bash call
it checks for a small set of catastrophic, near-irreversible patterns (`rm -rf /` or `~/`,
fork bomb, `mkfs`, `dd` to a raw disk device). On a match it injects an `additionalContext`
factual warning ("This command matches a catastrophic, near-irreversible pattern. Confirm intent
before running.") and exits 0 so the normal permission flow continues unaffected. Every other
command exits 0 with no output. It is a signal, not a gate.

Ponytail mandate: a `git commit` (parsed per segment; `git commit-tree` and `echo git commit`
do not count; shared cases in `contracts/mandates.json`) gets a once-per-session nudge to run
ponytail-review on `git diff --cached`, only when the ponytail plugin is enabled in Claude
settings. The omp twin is `omp/mandates.ts`. `ATLAS_MANDATES=off` disables it.

## 4. `completion-gate` - the Definition-of-done backstop (opt-out)

Encodes the skill's hardest rule -- *a change is not done until observed behavior is captured and
an independent agent verified it* -- as a `Stop` hook. Prose alone doesn't enforce it (the
orchestrator rationalizes "I'll mark it unverified and move on"); this is the machine backstop.

- **Scoped.** Engages when a `docs/` directory is found at or above the working dir (walked
  up to 6 levels), or when the working dir is inside a project (`atlas_scope.gates_armed`: a git,
  `.claude`, `.atlas` or package project outside scratch roots). Every condition except (m)
  additionally requires an orchestration flag in the atlas DB (set by an orchestration skill or
  `atlas:*` dispatch); condition (m) deliberately checks unarmed runs too. Without docs/ the
  docs conditions (c)-(f) and (h) are skipped; outside a project every condition is silent.
- **What satisfies it.** All twenty conditions (a)-(s) and (v) must hold:
  - Re-run shortcut (`hooks/gate_rerun.py`): before (a), (b), (g), (k), (m) or (o) block, the gate re-runs the session's last allowlisted test command itself (argv, no shell; `cd <dir> &&` inside the root allowed; the last test segment of a compound call is used). Exit 0 writes `.atlas/evidence/<stamp>_gate-rerun_<sid>.txt`, a finding with `verified_by: completion-gate` and `.atlas/.run/gate-proof.json`, and those six letters pass; a non-zero exit blocks with the command, exit and tail. A green crew `summary.json` with `lead_session` equal to this session is the same proof (`crew_proof`). A later code-file edit voids the proof; docs edits do not. `ATLAS_GATE_RERUN=off`, `ATLAS_GATE_RERUN_TIMEOUT` (default 90). Stop hook timeout is 150 s to fit the re-run.
  - (a) At least one file under `.atlas/evidence/` (observed-behavior proof captured), at any depth, so nested dated folders such as `.atlas/evidence/<date>-<slug>/` count. Only checked when this run wrote non-docs code; files older than the run start do not count.
  - (b) `.atlas/.run/findings.json` exists and records at least one entry with status `verified`
    backed by a hook-written record for this session and run: an `atlas:verifier` or
    `atlas:completeness-critic` dispatch row with `ts` at most `verified_at` + 1 s and a role
    matching `verified_by`, or a team or crew member record (verifier or completeness-critic role)
    whose name equals `stamped_by`; or a `reproduction` or `evidence` that matches a passing test-runner command of this
    session, recorded via `scripts/atlas_finding.py`. The row and each command that ran are split on
    `;`, `&&` and `||` outside quotes and compared per segment (whitespace collapsed, leading `cd X &&`
    and env assignments stripped; `_canon_segments`). Known limit: pass status is the whole command's status. A bare `--by atlas:verifier` does not credit.
    Residual limits: an in-process verifier stamps as `lead`; a lead can pair a real verifier dispatch
    with a self-stamped row; `ATLAS_WORKER_NAME` can be set from the process environment; an unreadable
    DB fails open with a stderr line. Only checked when this run wrote non-docs
    code; stamps older than the run start (`verified_at`) do not count.
  - (c) `docs/CHANGELOG.md` is non-empty when present; a project that never had it gets a stderr advisory, not a block (`_docs_letters`). Only checked when this run wrote non-docs code.
  - (d) `docs/ROADMAP.md` is non-empty when present; absent is an advisory, not a block. Only checked when this run wrote non-docs code.
  - (e) `README.md` at the project root is non-empty when present; absent is an advisory, not a block. Only checked when this run wrote non-docs code.
  - (f) No docs drift: if non-docs files changed this run, `docs/CHANGELOG.md` must be
    among them -- the deterministic trigger forcing an `atlas:docs-curator` dispatch
    before "done". Any single `docs/` path used to clear this, so a one-line edit to a
    `docs/architecture/` scratch file kept the gate quiet while the CHANGELOG, the
    ROADMAP and the README all rotted; the check needs to know "was the record of this
    change written", and `docs-ssot.md` names the CHANGELOG for exactly that. The
    primary signal is `run_changed_paths` (tool calls carrying a `file_path`), which is
    blind to a file written by a Bash-invoked script, so the gate cross-checks `git`
    before blocking. That suppression is one-directional: it can only prevent a false
    block.
  - (g) Law 5 - verification coverage: if non-docs code changed this run, block when
    implementer dispatches outnumber the independent checks that covered them. Two things
    count as a check, and they are interchangeable: an `atlas:verifier` dispatch, or a
    `verified` entry written into `findings.json` DURING this run (a test run recorded via
    `scripts/atlas_finding.py`). The formula is
    `max(0, unpaired_implementer_dispatches - verified_findings_stamped_this_run)`. Entries
    inherited from an earlier run, and undated entries, earn no credit - they prove nothing
    about the code this run shipped. A stamp earns credit only if the run actually executed a
    test-runner command; a stamp with no executed test earns nothing.
  - (h) ROADMAP reconciliation: a `docs/ROADMAP.md` item marked `done` is a defect -- it
    belongs in `docs/CHANGELOG.md` with a date and an evidence citation. Only checked when this run wrote non-docs code.
  - (i) Todo drain: if this run shipped code and the most recent plan still holds
    non-`completed` items, block. TodoWrite rewrites the whole list every call, so the last
    one is current state. (i) enforces DRAINING a list; (k) is what enforces having one.
    When (i) is the only failing condition, a non-terminal `shell` or `monitor` entry sits in
    the Stop input's `background_tasks` and the reply is no done claim, Stop is allowed without a
    block (`_has_running_background_job`, `hooks/completion_gate_core.py`). Other conditions are unchanged.
  - (j) Worktree close-out: if this run dispatched an agent with `isolation: "worktree"`
    (recorded by the dispatch tripwire in `runs.used_worktrees`) and `git worktree list`
    still shows trees beyond the main one, block (close with `atlas_wt.py merge` then `atlas_wt.py prune` / `atlas_git.py clean`). Scoped to this run's own dispatches, so a
    user's long-lived worktrees never trip it.
  - (k) Plan mandate: if this run shipped code and NO plan surface ever carried a single
    item -- no `TodoWrite` call, no non-manual board item for this session, no `LEDGER`
    line -- block. (i) alone let a run that never planned anything pass trivially, since an
    absent list has zero open items; that gap is how orchestration ran with no todo state at
    all. Manual board items are a human's notes, not the orchestrator's plan, so they do not
    satisfy it. Scoped to code-shipping runs, and fail-open: an unreadable surface never
    manufactures a block.
  - (l) Docs naming: every dated record this run touched (plan, spec, lesson, decision,
    audit, finding, evidence dir) must be named `<YYYY-MM-DD>_<slug>` so a plain
    listing sorts chronologically. A trailing date (`atlas-security-2026-06-15/`) or a
    leading sequence number (`00-master-plan.md`) sorts by subject instead. Enforced by
    `scripts/lint_docs_names.py`, run-scoped via git and fail-open, so historical names
    nobody is touching never wedge a run. Living docs (`architecture/`, `features/`,
    `wiki/`) are bare slugs and are never checked: they are revised in place.
  - (m) Unchecked change: this run changed non-docs code in the main thread and nothing checked it.
    A green test re-run by the gate itself (`_gate_proof`) clears it, in orchestrated and
    non-orchestrating sessions alike; so does a subagent dispatch this run (one `atlas:verifier` when no
    test can show the change). Enforced even if orchestration was never armed; sidechains and docs-only
    changes are exempt. DB/transcript failures fail open;
    in-flight dispatches suppress Stop as usual, except for a reply whose header phase is
    `done` (condition (r) below).
  - (n) Status header: for an orchestrating, non-sidechain session the final reply must start, on
    its first non-empty line, with the header matching `headerFirstLinePattern` in
    `contracts/operating-contract.json` (template `**ATLAS** | <glyph> <phase> | <state>`; plain `ATLAS |` still passes).
    The header line is the first line, after splitting on `\n` only, that is non-empty once ASCII whitespace
    is stripped (`parse_status_header`; U+2028, NEL, BOM, NBSP and FS do not count as breaks or blanks). Re-blocks every header-less Stop
    (subject to the loop cap), also while a dispatch is in flight; the glyph is not checked. The first
    block carries the full text, a repeat in the same session is one line. A main-thread forced
    continuation whose first non-empty line matches the header resets a loop count that names (n)
    alone; a mixed count such as `a,n` keeps accruing. Kill switch `ATLAS_GATE_HEADER=off`.
  - (o) Phased todo: when this run shipped non-docs code, the session's board items must cover each
    phase in `requiredTodoPhasesWhenCodeShipped` (`implement`, `verify`). Kill switch
    `ATLAS_GATE_PHASES=off`.
  - (p) Colony channel: when this session's tmux team records (`.atlas/.run/teams/`, live and archived)
    and crew runs (`.atlas/.run/crew/<run>/run.json`) hold two or more members, the channel must show use:
    a board note on a team's channel or a crew IRC line, written by one of those members and not by a
    lead, inside the run window. A crew counts only when `run.json` `lead_session` equals the session id
    (an empty `lead_session` belongs to no session). A lead's own note, another lead's channel, a
    non-member's note, the lead's SendMessage and in-process dispatches do not count. Does not apply to a
    team or crew worker session (`ATLAS_WORKER_NAME` or `ATLAS_CREW_WORKER` set). Kill switch
    `ATLAS_GATE_COLONY=off`.
  - (s) Team gate: when the run made two or more in-process working-role dispatches (`dispatches` rows of
    any agent type, closing roles planner, verifier, completeness-critic, docs-curator and docs-auditor
    excluded) and the session has no team or crew record, block once per session and name the count and
    the `atlas_mux.py spawn-team` command. Skipped when tmux is not on PATH and in worker sessions.
    `ATLAS_TEAM_GATE=off` turns the block into a stderr advisory; `ATLAS_GATE_COLONY=off` skips it.
  - (q) Unmerged worker branches: `worker/*` branches that still hold commits not merged into the base, or a dirty worker worktree (`atlas_wt.py status`), must be verified and merged (`atlas_wt.py merge <agent>`) before the run is done. Not limited to code-shipping runs; sidechains are exempt. Kill switch `ATLAS_WT_GATE=off`. Fails open on a read error.
  - (v) Done claim contradicted by this turn's tool results (`hooks/done_claim.py`, deterministic and offline). `ATLAS_DONE_CLAIM=auto|block|shadow|off` (default `auto`; `ATLAS_DECISION_VERIFY` is an alias). In `auto` it blocks once per turn only for a `BLOCKING_KINDS` finding (dev-split precision 0.95 or better: `count_not_in_results`, `pass_after_failing_run`, `narrow_as_full_suite`, `push_unbacked`, `ci_unbacked`); the advisory `count_no_test_run` and text-only claims are recorded as `decision.verify.block-would` and pass, and `block` blocks them too. Counts are checked only against test-run output of the turn; a push needs a `git push` command with ref-update output; CI needs a `gh` run, api, workflow or pr call or a CI tool. Measured blocking path: real rows n=131 TP 1 FP 0 FN 2, all rows n=182 TP 32 FP 0 FN 12 (precision 1.000, recall 0.727); only 3 real unsupported claims exist, so real-world recall is measured on n=3.
  - (r) Done claim: when the final reply's header phase is `done` and a dispatched subagent/workflow/teammate is still running, or any todo surface (TodoWrite, board, LEDGER) has open items, block, whether or not code shipped. Runs before the in-flight silence; any other header phase keeps that silence. Kill switch `ATLAS_GATE_DONE=off`. Sidechains are skipped; a `stop_hook_active` continuation is re-checked; fails open.
  (o), (p) and (s) ask for a presentation repair, so each blocks at most once per session; (n) re-blocks every header-less Stop. All three fail open.
  The block message names exactly which condition(s) are missing and, for (p), the one fix command.
- **Re-blocks, never a wedge.** Blocks every Stop until (a)-(n), (q) and (r) hold. A forced continuation
  (`stop_hook_active`) is re-checked too; `ATLAS_GATE_BLOCK_LOOP` (1-7) consecutive blocks on overlapping
  conditions end the chain, and a `systemMessage` tells the user the gate gave up and what is still open. After >5 Stop events in 120 s the circuit
  breaker silences the gate for the session (the one forced continuation that answers a fresh Stop
  is not counted; a chain of continuations is). On omp the bridge additionally allows at most 3
  consecutive blocks (`MAX_STOP_BLOCKS` in `omp/stop-bridge.ts`). Fail-open on any error. Disable
  entirely with `ATLAS_GATE=off`. Block-loop limit: `BLOCK_LOOP_LIMIT=3` (tunable with
  `ATLAS_GATE_BLOCK_LOOP`, clamped to 1-7); after N identical consecutive blocks every later
  identical Stop is allowed, until a Stop passes or the failing letters change, and
  `gate_block_loop` friction is recorded.
- **On by default when docs/ exists** (via the plugin's hooks.json; `install_hooks.py` refuses to add
  a second copy to settings.json). Disable with `ATLAS_GATE=off`. (Note: it coexists with codebase-brain's
  `validate_gate.py` Stop hook -- that one is message-text based, this one is artifact based;
  complementary.)

## Skill graph check

A test-time guard for the skill text itself, not a hook. `scripts/atlas_skillgraph.py` compiles each
skill (SKILL.md plus the `references/*.md` it links) into a step graph: Step nodes with file, line,
the exact quoted source line, kind (approval, remote, local_write, read, judgment) and effect, joined
by THEN edges in document order. The question "which remote steps (push, PR and issue writes,
publish, MCP/device PR ops) have no approval step before them?" is then a query, not a review.

```sh
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_skillgraph.py" check [--skills-dir DIR] [--json]   # exit 1 on any ungated remote step
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_skillgraph.py" compile <skill> [--json]            # the graph for one skill
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_skillgraph.py" dot <skill>                         # Graphviz text
```

`scripts/test_atlas_skillgraph.py` runs `check` over the shipped skills, so a skill that gains an
unasked remote step fails pytest. The fix is the consent step `references/git-policy.md` already
requires, written in the skill. `contracts/skillgraph-allow.json` ("skill:file:line-quote-prefix" to
reason) is for remote steps that are legitimately preapproved; it ships empty and each entry needs a
written reason. An approval gates only remote steps of an action class it names (push, pr,
release, issue, api-write); a git-policy.md reference gates push and pr. Known limit: a skill that
states a class-naming consent rule early gates every later step of that class, so the check proves a
consent rule precedes the action, not that the step honours it.

## Extending

Audit which lifecycle events have handlers and where the leverage is (formatter, guard, session
orientation, idle notify, compaction state) in `references/claude-code-tuning.md`. To add a hook,
drop a stdlib script in `hooks/`, add a `HOOK_SPECS` entry in `scripts/install_hooks.py`, and a
guard test alongside the others in `hooks/` (`test_*.py`). Keep the fail-safe contract: a hook
must never block or break the action it observes.
