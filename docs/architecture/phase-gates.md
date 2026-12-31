# Phase gates

The status header (`**ATLAS** | <glyph> <phase> | <state>`) displays the phase. It does not set it. The phase lives in a signed ledger that hooks and `atlas_phase.py` write from real tool results and from the owner's own messages. A reply that claims a later phase than the ledger holds is blocked at Stop by rule x.

Spec and rulings: `docs/plans/2026-12-21_phase-gates.md` (section 11 overrides earlier sections).

## Why

The design follows arXiv 2607.07663v2:

- Section 5.2: self-report is the weakest verification signal. A header the model types is self-report, so no gate trusts it.
- Section 5.3: a generator that grades itself confirms itself. The lead that writes the header must not also be the one who marks a phase met, so artifacts come from tool results (a captured red run, a seat report, a stamped finding) and from the owner.
- Section 7.3: a control inside the agent's reach can be changed by the agent. The ledger is HMAC-signed with a key outside the project, the hook-only functions have no CLI verb, and a PreToolUse check denies edits and shell calls that name the ledger or the key.

## The loop

Full path, in order: `research`, `theory`, `test`, `validate`, `implement`, `verify`, `docs`, `done`. Each arrow below needs an exit artifact, and the ledger checks it, not the lead.

The ledger moves by itself. When a gated action comes up (a code edit, a seat spawn, a Stop with a later header), `scripts/atlas_phase.py` `settle` walks through every phase whose exit artifact is already there and stops at the first one that is missing. It asks `_missing`, the same test `advance` asks, so it opens nothing `advance` would refuse. The lead makes no `advance` calls, and a refusal always means a missing artifact. One refusal lists everything still missing up to the phase the action needs (`scripts/atlas_phase.py` `outstanding`).

For a small fix the lead does this, and no other bookkeeping:

1. Read the code. Run the failing check alone in Bash.
2. `atlas_phase.py record-plan --session S --claim "<cause>" --evidence <path:line> --check "<test command>" --reason-regex "<text of the failure>"`
3. Edit, then run the check again.
4. Dispatch `atlas:verifier`, add the CHANGELOG entry, reply.

A folder that held no source code when the session began (`scripts/atlas_scope.py` `has_source`) is a new product, and
there is nothing a test could fail on. The first code edit, edit seat or verifier there puts the ledger on the `build`
path: `research`, `validate`, `implement`, `verify`, `docs`, `done` (`scripts/atlas_phase.py` `open_build`). The failing
test goes. The owner's go-ahead at high effort and the independent verifier stay. No command opens this path, and the
next task in the finished product takes the full path again. How the work is done there: [build-loop.md](build-loop.md).

| Transition | Exit artifact | Who checks |
|---|---|---|
| research -> theory | claude-mem recall marker (asked only when claude-mem is installed, `hooks/recall_gate.py` `recall_possible`), and one recorded read or an explorer report | `atlas_phase.py advance`; reads counted by `hook_note_read` |
| theory -> test | `record-theory` (claim plus `path:line` evidence that exists), `record-stages` (a non-empty JSON list; each stage needs an `id` and a non-empty `check`), `name-check` (a runnable test command) | `advance` re-checks the files and the command |
| test -> validate | a captured red run of the named check | `hook_capture_red`, from the PostToolUseFailure event; `hooks/phase_gate.py` `catch_up` also credits a run made before the plan named the check |
| validate -> implement | owner `validate: approve` (effort high, or a stage flagged `owner_choice`), else a reason regex (`record-plan --reason-regex` or `record-validate`) that matches the stored red failure | the hook for grants; `scripts/atlas_phase.py` `_reason_hits` for the regex |
| implement -> verify | every edit seat reported, and a green run of the same check after the red one | `hook_capture_green`, seat reports under `.atlas/.run/board/reports` |
| verify -> docs | a verified finding in `findings.json` that carries a valid signature (`row_sig_ok`, HMAC over `id`, `status`, `stamped_by`, `verified_at` with the phase key) and comes from a verifier in one of two ways: `stamped_by` is a `verifier-<id>` the board issued an owner token to (a tmux verifier seat), or the row `id` is one the hook recorded in the ledger `verified` list from an in-process `atlas:verifier` subagent's own `atlas_finding.py ... --status verified` call. A row stamped by the lead, a bare environment name, or a hand-written or unsigned row does not count; rows written before 2026-12-21 carry no signature and are unsigned | `advance`, reading `findings.json` (`scripts/atlas_phase.py` `_verified_finding`); signing in `scripts/atlas_finding.py` `build_entry`; the in-process record by `hooks/phase_gate.py` `_note_verifier` and `scripts/atlas_phase.py` `hook_note_verified` |
| docs -> done | the existing Stop rules a through w (CHANGELOG, ROADMAP, README, todos closed) | `hooks/completion_gate_core.py` |

`hooks/completion_gate_core.py` `_phase_ahead_reason` is rule x.

## The ledger

- One file per session: `.atlas/.run/phase/<sid>.json`, path from `scripts/atlas_phase.py` `ledger_path`.
- Signed with HMAC-SHA256 over the canonical JSON; the key is `phase.key` under `$ATLAS_HOME`, mode 0600, outside the project. `scripts/atlas_phase.py` `verify_sig` checks it. A key shorter than 32 bytes (`KEY_MIN_BYTES`) is refused, so no ledger verifies against it (`_key`). The key file is written whole with `os.link`, and the owner's next prompt removes a short one (`hooks/phase_gate.py` `_reset_ledger`).
- Created by the UserPromptSubmit hook (`hooks/phase_gate.py` `on_user_prompt`, which calls `hook_init`). No ledger is created where no other gate arms (`scripts/atlas_scope.py` `gates_armed`: a scratch folder, or one with no project marker), so nothing is gated or written there. No resolved scope means class `implement`, effort `medium`, marked `defaulted`.
- `scripts/atlas_phase.py` `update` refuses a ledger whose signature is missing or invalid.
- `load_checked(root, sid)` returns a document and a status. `ok`: the signature verifies. `absent`: no ledger and no seen-marker, the session was never gated, so the gate allows. `lost`: the seen-marker under `$ATLAS_HOME/phase-seen/<sid>` exists but the ledger file is gone, so the gate treats the phase as research; only the owner's next message re-creates the ledger (at research, with a `reset` record). `tampered`: unreadable, empty, not an object, or a missing or wrong signature. In the PreToolUse entry, `hooks/phase_gate.py` `_pre` lets an `absent` session through unless the tool input names `phase.key` or `phase-seen`, or the call is a shell `rm` or `mv` that `hooks/phase_gate_pre.py` `_kills_home` matches (`_pre` calls it); those calls go on to `hooks/phase_gate_pre.py` `_check`, which for `absent` runs only the tamper check (`_tamper`) and refuses a shell command that reads or changes `phase.key` (a mention with `echo`, `ls`, `test` or `stat`, or as a `grep`/`rg` pattern, passes), a shell glob under the atlas home that matches it, a file tool whose path is the key, a search tool rooted at the atlas home, any code run naming `phase.key`, a code run (`ctx_execute`) naming `phase-seen`, a shell command naming `phase-seen` that is not a read-only word such as `cat` or `ls`, and an edit or `ctx_patch` whose path names `phase.key` or `phase-seen`. A shell `rm` or `mv` whose target is `$ATLAS_HOME` (as `$ATLAS_HOME`, `${ATLAS_HOME}`, or the resolved path) is refused as well (`hooks/phase_gate_pre.py` `_kills_home`), because it removes the ledger, key and marker together; `ls` and `cat` of it pass. `_kills_home` is judged in every ledger state, `absent` included (`_pre` forwards an `absent` call that it matches, and `_check` runs `_tamper` on it), so the `rm` or `mv` of `$ATLAS_HOME` is refused with no ledger too; a worker environment or an `agent_id` payload is skipped first. Every other call of an `absent` session is allowed, an edit under `.atlas/.run/phase` included: that folder is refused only once a ledger exists. `tampered` does not skip: a product-code edit is denied with `DENY_TAMPERED`, and a team spawn is refused by `scripts/atlas_phase.py` `check_spawn`. A `lost` ledger is judged as research, so an edit is denied until the ledger is re-created. The owner's next message (`hooks/phase_gate.py` `on_user_prompt`) resets a `tampered` or `lost` ledger to research with a `reset` record. `hook_init` writes the seen-marker.
- Header display: the ledger `docs` phase shows as header `verify`, because the header has no `docs` id.

## Per-class paths

`contracts/operating-contract.json` key `phasePaths` maps each class to a path. The path name is what to look up.

| Path name | Phases | Classes |
|---|---|---|
| `full` | research, theory, test, validate, implement, verify, docs, done | implement, fix, db, test, ui-test |
| `read` | research, done | audit, db-audit, and a session nobody classified that changed no code (see below) |
| `verify` | research, verify, done | verify |
| `docs` | research, theory, docs, done | docs |

`seatMinPhase` holds the earliest phase each seat may be spawned in (implementer: implement, test-engineer: test, docs-curator: docs, verifier: verify). An `audit` class cannot reach an editor because `implement` is not on its path. `reclass` can only lengthen a path and cannot lower effort. A phase that `reclass` inserts before the current one has not been met, so the ledger goes back to it (`scripts/atlas_phase.py` `_cmd_reclass`). A session nobody classified, at theory with nothing recorded, that only dispatched read-only roles (explorer, planner, db-prober, docs-auditor, completeness-critic, verifier, ui-runtime-tester; the list is `atlas_todo.READ_ONLY_ROLES`) advances straight to `done` as class `audit` (`_read_only`).

A session nobody classified starts on the `full` path and may end after research when it changed no code: a question, a commit review, a docs edit or a machine setup job has no test to fail first. At every Stop `hooks/completion_gate_core.py` `_changed_code` looks for product code this session wrote: files from edit tools, dirt, deleted files and discarded earlier edits in the working tree, commits made since SessionStart that a branch or a reflog still names (detached, reset and stashed work included), and dirt in the repository's other worktrees (`hooks/gate_delegation.py` `_code_elsewhere_in_git`, against the `git` entry of the SessionStart snapshot). With none found, a `verify` or `done` header, no plan recorded and no `atlas:*` edit seat dispatched, the ledger goes from research to `done` as class `audit`; the research artifact is still required. Code found at any Stop is written to the ledger (`hook_note_code`) and holds the session to the `full` path from then on. An edit, an edit seat or changed code after such an ending puts the ledger back on the `full` path at theory (`hook_widen`), with no `reclass` call. A session that recorded its class is never moved. Another session's work in the same repository, a rebase, a merge that combines edits to one file, and commits fetched or pulled in that are newer than the session count as changed code and only keep the stricter path. Switching branches or checking out older commits does not. A git repository with no snapshot (or one from an older version), or one git cannot read, keeps the full path.

Limits, all for code written through the shell: it is not seen in a folder without git, in files git ignores, in another repository, or in a detached commit whose worktree was removed before the Stop. New code after the full path already ended at `done` does not reopen it.

## CLI verbs

`python3 plugins/atlas/scripts/atlas_phase.py <verb> --session S --root R`. Exit codes: 0 ok, 1 artifact not met or refused, 2 usage or no ledger, 3 hook-only verb or bad signature. The entry point is `scripts/atlas_phase.py` `main`.

- `status [--json]`: prints `phase=<p> path=a>b>c pending=<artifact> fix=<command>`. This is the way to see what is missing.
- `record-plan --claim T --evidence path:line [...] --check C [--reason-regex RE] [--stages F] [--owner-choice]`: `record-theory`, `record-stages`, `name-check` and the validate reason in one call, each with its own checks (`scripts/atlas_phase.py` `_cmd_plan`). Without `--stages` the plan is one stage whose check is C. RE may be recorded before or after the red run; it is judged against the captured failure when the phase is left, and it does not count until it matches. The prompt hook names this call when a prompt is routed to a class that edits code (`hooks/phase_gate.py` `plan_hint`).
- `advance`: rarely needed, because the ledger settles itself. It checks the current phase's exit artifact and moves one step (`scripts/atlas_phase.py` `advance`), or prints `NOT MET <phase>: <missing>; supply: <command>`.
- `record-theory --claim T --evidence path:line [...]`
- `record-stages --file F`: JSON list of `{id, check}`; `owner_choice` marks a design choice the owner did not name, so the owner must approve it (`_missing` reads the flag from the theory artifact; before 18.9.0 it looked in the wrong place and the flag did nothing). A missing `artifact` is accepted.
- `name-check --cmd C`: C must be a command `gate_rerun.runnable_part` accepts; the key is `atlas_quality.command_key`.
- `record-validate --reason-regex RE`: the non-owner way through validate; RE must match the stored red failure text or, when the output parsed to no failures (for example `python3 -m unittest`), the stored red tail (the last 40 lines or 4000 characters, control characters stripped); an empty RE, or one matching the empty string, is refused.
- `reclass --class C [--effort E]`: lengthens only; effort can only go up.

## Hook-only functions

No CLI verb exists for these. The CLI refuses their names with exit 3, and a hand-written ledger entry fails the signature.

- `scripts/atlas_phase.py` `hook_init`: creates the ledger.
- `scripts/atlas_phase.py` `hook_note_code` and `hook_widen`: the Stop hook saw changed code; an unclassified session goes back to the full path.
- `scripts/atlas_phase.py` `hook_note_read`: counts a Read, Grep, Glob or ctx read in the PostToolUse hook (`hooks/phase_gate.py` `_post`).
- `scripts/atlas_phase.py` `hook_capture_red`: called on PostToolUseFailure when the command normalizes to the named check (`hooks/phase_gate.py` `_red`).
- `scripts/atlas_phase.py` `hook_capture_green`: called on PostToolUse for the same check (`hooks/phase_gate.py` `_green`).
- `scripts/atlas_phase.py` `hook_grant` and `scripts/atlas_phase.py` `hook_waive`: called only from the owner's prompt (`hooks/phase_gate.py` `on_user_prompt`).
- `scripts/atlas_phase.py` `hook_note_dispatch`: records the seat roles of an allowed spawn (`hooks/phase_gate_pre.py` `_check`).

Capture needs the command to match the stored check after removing what cannot change its exit status (`phase_gate.py` `_canon`): a `lean-ctx -c '...'` wrapper (lean-ctx's PreToolUse hook rewrites Bash calls to it, which is why real red runs went uncredited), redirects to files, and env assignments that cannot change the run (`CI`, colour, terminal, locale and `PYTHONUNBUFFERED`/`PYTHONDONTWRITEBYTECODE` names; any other, such as `PYTEST_ADDOPTS`, `PYTHONPATH` or `NODE_OPTIONS`, must be in the named check too). The command must also run in the same directory as the named check: the root, or the same `cd <dir inside root> &&` the check itself carries (`cd .` is the root). `|| true`, `;` chains and added pipes do not match.

A nonzero exit with no counted test (collection or compile error) is a red. Exit 124, 126, 127, "command not found", "No module named", a permission denial and a timeout are not; neither is a run that started no test (an `ERROR: ` usage or not-found line, "no tests ran", "No tests found", an unrecognized argument, or pytest exit 4 or 5 with nothing counted). A pytest collection error that counts `1 error` is a red at exit 2 or 4. `advance` prints why.

A newer red replaces the stored one while the ledger is at test or validate (`hooks/phase_gate.py` `_RED_PHASES`), so a reason that did not fit can be met by running the check again; a reason that was accepted for another failure has to be given again, and a check renamed at validate needs a red run of its own. Up to 200 failing tests are kept, the first 5 in full. When the planned reason does not match a new red, a note after that run says so (`_reason_note`, fixed words only), and a refused `record-validate` prints the captured failure (`scripts/atlas_phase.py` `red_excerpt`, redacted). Before 19.6.0 the first red stayed, and a check whose tests had been renamed could never pass validate.

Early runs: when the lead runs `atlas_phase.py` in phase theory or test with no red, the hook reads this session's own transcript and credits the latest Bash tool_use/tool_result pair of the named check, only if it failed and is newer than every test file under the root. A seat's run and MCP shell runs are not credited; the lead runs the named command with Bash. Crediting matches the check exactly; dropping does not. Any later call in any shell tool (`mcp__lean-ctx__shell` included) whose command contains the check and is not itself a red of it (a pass, a piped or reshaped run such as `| tail` or `-v`, a batch of several commands) drops the older red, and `advance` says to run the check again. `name-check --cmd` is naming, not a run.

High effort: a `SCOPE: <class>/high` atlas dispatch or `atlas_mux.py spawn|spawn-team --effort high` from the lead raises the ledger to explicit high, whether the call is then allowed or denied (`hook_raise_high`, never lowered). In the main loop there is no such dispatch before the edits, so a prompt routed to `<class>/high` raises it (`plan_hint` in `hooks/phase_gate.py`). Only an owner go-ahead given after that approves validate, in whatever phase the owner gives it. If the raise (by a dispatch or `reclass --effort high`) comes after validate passed without the owner, high dispatches are denied until one go-ahead (`hook_high_needs_owner`).

## Owner syntax

Only the first non-empty line of the owner's own prompt is read, and not a slash command, a harness event or text inside a code fence. The lead has no command that writes either record.

- A plain go-ahead grants approval (`yes`, `ok`, `proceed`, `go ahead`, `please fix it` and similar; `hooks/phase_gate.py` `is_go_ahead`). Only the first line outside code fences and quotes is judged. A question, a negation or a request for information never grants. The grant is recorded as `go_ahead`, and it also approves validate when the ledger is at validate.
- `validate: approve` still grants the validate phase (needed at effort high, and for a stage flagged `owner_choice`).
- `atlas_git.py allow` also needs a `go_ahead` grant from the last 30 minutes (`scripts/atlas_phase.py` `owner_go_ahead`).
- `atlas waive <phase>: <reason>` waives one phase; the reason must be at least 10 characters. A waived phase counts as met with the reason as its artifact. The waiver is the owner's own message and shows in the gates group.

An unattended run at effort high stays denied at validate. That is by design.

## Where each gate acts

- PreToolUse (`hooks/phase_gate_pre.py` `handle`, routed from `hooks/phase_gate.py` `_pre`): denies tampering with the ledger or key, a dispatch with an empty board and no recorded plan (with one, `scripts/atlas_phase.py` `mirror_plan` puts the plan on the board, and `advance` closes each row on the ledger's evidence), an edit seat spawned below its `seatMinPhase`, a verifier before `verify`, and a product-code edit on the main thread before `implement` (`hooks/phase_gate_pre.py` `_product_edit`). The tamper, seat and product-edit denies end with `python3 "<scripts>/atlas_phase.py" status --session <sid>`, so the lead can read what is missing (`hooks/phase_gate_pre.py` `_status_hint`, `_tamper`). `atlas_todo` is imported only when the call is a dispatch (`hooks/phase_gate_pre.py` `_empty_board`), so other tool calls do not pay for it.
- `atlas_mux.py`: `spawn-team` calls `scripts/atlas_phase.py` `check_spawn` and exits 2 with the missing artifact and the command that supplies it.
- UserPromptSubmit: ledger creation and the owner records above.
- PostToolUse and PostToolUseFailure: red and green capture and read counting, bound in `hooks/event_dispatch.py` under `PostToolUse` and `PostToolUseFailure`.
- Stop: rule x, "header ahead of ledger", defined in `contracts/operating-contract.json` as the Stop-only rule named "header ahead of ledger". `hooks/completion_gate_core.py` `_settle_phase` first moves the ledger up to the header's phase where the artifacts allow. The rule then blocks when the header phase is later than the ledger display phase, or the signature does not verify; a refused `done` also names a missing CHANGELOG entry. `docs` has no ledger artifact, so a `done` header there goes straight to rules a through w. It runs for an orchestrating session and also for a non-orchestrating, non-worker session that has a ledger; a session with no ledger prints nothing and is never blocked (`hooks/completion_gate_core.py` `_phase_ahead_reason`, called from `_main`).
- A second task in the same session (main loop, since 19.0.0): the owner's next message after `done` is noted (`hook_next_prompt`), and nothing else happens, so a thanks or a question costs nothing. The first code edit, implementer or test seat, or `record-plan` after it starts the ledger again at `research` (`scripts/atlas_phase.py` `hook_reopen`): a new plan, red run, green run and verifier finding are needed, and nothing from the finished task counts. Code written through the shell is found at Stop against the last accepted state (`hooks/completion_gate_core.py` `_reopen_for_shell_edits`). The last five finished tasks stay in the ledger under `cycles`. Under `ATLAS_MODE=team` a finished ledger stays finished, as in 18.x. Tests: `tools/atlas-lab/scripts/test_loop_second_task.py`.
- Stop: a reply that waits (`_is_waiting`: a `DECISION NEEDED:` line, a running background job or a dispatch in flight) passes rule x with any header but `done`; it claims nothing, and in 14 days of transcripts such replies only had their label rewritten.
- Stop: rule x also covers the idle turn (`hooks/completion_gate_core.py` `_idle_turn_reason`). It blocks a ledger session whose header is not `done` or `blocked` when the reply has no `DECISION NEEDED:` line and no dispatch or background job is running. It blocks once per turn, exempts workers and sidechains, and `ATLAS_PHASE_GATE=off` disables it.

Every gate fails open on its own crash (a fault row via `atlas_hook_guard.fault`, then allow). A subagent is held to the key and ledger tamper rules only (`hooks/phase_gate_pre.py` `_check`). A gate also allows when the session is a worker or when no ledger and no seen-marker exist (except a call naming `phase.key` or `phase-seen`, see the ledger section).

## On omp

An omp session is held to the same ledger, phases and denies. No phase decision is made in TypeScript: `omp/hook-bridge.ts` runs the same `hooks/phase_gate.py`, and `omp/phase-bridge.ts` gives it Claude Code's payload shape (facts below read from omp 19.8.11 source and seen in a live session).

| What the gate needs | Claude Code | omp |
|---|---|---|
| A failed test run | `PostToolUseFailure`, `error` opens with `Exit code N` | no such event: a `tool_result` with `isError`; the exit code is in `details.exitCode`. Sent on as `PostToolUseFailure` (`failureFields`) |
| A long test run | one result | after 60 s omp answers "backgrounded" and the outcome comes in a later `tool_execution_update` frame. The run is judged on that frame (`backgroundRuns`), and the next tool call waits for it |
| The owner's own words | UserPromptSubmit | `message_start` of a message the owner wrote (`ownerPrompt`). `before_agent_start` also fires for prompts omp writes itself, and one of those ("Continue the ... loop now.") reads as a go-ahead, so it is never used for approvals |
| A test that failed before it was named | the transcript | omp's session file, through `scripts/omp_transcript.py` (`hooks/phase_gate.py` `_transcript`) |
| Who is calling | `agent_id`, `agent_type` | the subagent's name, and the lead's session id read from the lead's session file (`callerFields`) |
| A dispatch refused before other hooks count it | hook order in `event_dispatch.py` | the phase gate answers a `task` call first; every other call runs all hooks at once |
| The directory of a run | the `cd` in the command | also bash's `cwd` and `env` arguments (`_shell_commands`) |
| A claude-mem recall at research | asked for when claude-mem is installed | not asked for when no claude-mem tool is callable in the session (`hook_note_no_recall`, noted at the first tool call) |
| The plan call named up front | the prompt hook, once the ledger exists | the same hook, which on omp runs before the first message creates the ledger (`_omp_first_prompt`) |
| The ledger moving by itself at Stop | `settle`, with the transcript for an early red run | the same, with omp's session file in the Stop payload (`omp/stop-bridge.ts`) |

Rule x at Stop runs through `omp/stop-bridge.ts`. omp holds `session_stop` back while a background job or subagent runs, so rule x never sees "nothing is running" too early.

`tools/atlas-lab/scripts/atlas_phase_rig.py` runs one list of tool calls through a real `omp -p` session (local stand-in model, no account) and through the Claude Code hooks, and fails on any row that differs. Results: `docs/audits/2026-12-23_atlas-phase-gates-omp.md`.

Not covered on omp:

- An edit made by omp's `lsp` rename is not seen as an edit. A shell redirect is not either, as on Claude Code.
- `omp --no-session` writes no session file, so a failing run made before `name-check` is not credited there. Run the test again after naming it.
- A failing run that omp moved to the background before `name-check` is not credited from the session file either, because the file holds only the "backgrounded" answer.
- A message another omp extension sends with `sendUserMessage` is attributed to the owner by omp, so its text can count as a go-ahead.
- The board mirror of omp's `todo` runs beside the session. With no plan recorded, a `task` call in the same model message as the first `todo` can be refused for an empty board; sending it again passes.

## Off switch

`ATLAS_PHASE_GATE=off` disables the gates. It is read at hook start from the launch environment, so it is a restart-time owner switch, not a mid-session one.

## Status surfaces

- `scripts/atlas_gates.py` adds a `phases` group with one line for each phase up to the current one, a `tamper` flag and the next fix command.
- The mod reads the ledger independently of `todos.json`, so the header phase shows with zero todos (`ledgerOf` in `mod/ui/sources.ts`).
- The orchestrator style and the SessionStart boot text each say the header phase is read from the ledger and `atlas_phase.py status` shows what is missing.

## Self-improvement guard

Gate code must not be edited by the loop that the gate constrains. `scripts/atlas_selffix.py` routes `hooks/`, `contracts/`, `scripts/atlas_phase*.py`, `scripts/atlas_mux.py`, `scripts/atlas_gates.py`, `scripts/atlas_selffix.py`, `scripts/atlas_quality.py` and `mod/data/ledger.ts` to the review class, so an automated fix there goes to a human reviewer. `hooks/test_self_improvement_guard.py` also pins that doctor, lessons and trials write no gate path.

## Known limits

- A lead with shell access can read `board/owner-token.secret` or the phase key (`phase.key`) through an interpreter and forge an owner token or a row signature, or create an `owner-tokens/verifier-x` marker itself. The verify gate (`_verified_finding`) then accepts that row. It does not stop one made with the secrets.
- The `lean-ctx hook rewrite` PreToolUse hook changes a seat's `python3 X ...` into `<lean-ctx> -c 'python3 X ...'` before the permission check, so an allow rule written for the plain command stops matching. `scripts/atlas_mux.py` `worker_allow` therefore lists the pinned board and finding commands in both forms (plain and wrapped) when `lean-ctx` is on PATH. A seat's `pytest` or `git` call is not pinned that way and can still be refused for approval (implementer-1335 report); a relative path, a `cd ... &&` chain or a `$S` form matches no rule in either form.
- Three accepted `atlas_finding.py` calls in one verifier seat (5aba) passed the permission check although the hook rewrites that shape; the cause is not explained.
- A lead with shell access can still build the ledger path in code or read `phase.key` through an interpreter. The signature and rule x detect an edit made without the key; nothing stops one made with it.
- Deleting the ledger folder leaves the seen-marker, so the session is judged as research (`lost`). A lead that also removes the marker under `$ATLAS_HOME/phase-seen/` by a path assembled in code (a code run is refused only when its text names `phase-seen` or `phase.key`, so a path built from pieces passes), returns to an `absent`, ungated session. A code run that names `phase-seen` and a shell `rm` or `mv` whose argument is `$ATLAS_HOME` itself, its `phase.key` or its `phase-seen` are refused in every ledger state, `absent` included (see the ledger section); a sibling such as `$ATLAS_HOME-old` or a subfolder such as `$ATLAS_HOME/cache/x` is allowed. The only control for that is the owner reading the gates group (no ledger for a session that dispatched) plus Stop rules g and m.
- The green of the named check must be recorded after the red by ledger order: `scripts/atlas_phase.py` `_result` stores a `seq`, and the implement exit compares `seq` (falling back to `at` only when a result has no `seq`), so a green in the same second as the red still counts when it was written later.
- Rule x skips worker sessions (the lead owns the phase); every other session with a ledger is held to it.
- Cost: the gate adds about 20 ms per tool call with no ledger and about 45 ms with one (verifier-9edd measurement against a 17.7 ms bare python start).
- A session with no stated scope starts at effort medium, so it needs no owner message at validate.
- At effort high the ledger waits at validate until the owner gives a go-ahead or sends `validate: approve`.
- A session of class docs, audit or verify has no `implement` phase on its path, so it cannot edit product code until `reclass` lengthens the path (for example `reclass --class implement`).
- Hooks in a running session come from the installed plugin copy, so none of this applies until a release and a reinstall.
- A test file (`_TEST_FILE` in `hooks/phase_gate.py`) can be edited from phase `test`; all other product code needs `implement`.
- Writing product code through a shell redirect or `ctx_execute` is not an Edit and is not denied here; Stop rules m and g cover it.
- Lockout causes: a misclassified audit, a session id change after `/clear`, a crash mid-write, no tmux, a red run that was not captured. Mitigations: fail open on crash, every deny names its command, `reclass`, and the owner waiver.
- On omp the gate has a few blind spots of its own: see [On omp](#on-omp).
- Report-to-session attribution for the research artifact is approximate: a report filename carries no session id.
- The `agent_type` field on a subagent hook payload is confirmed by the Claude Code hooks reference and by rows in `.atlas/.run/stamp-identity.jsonl`. `agent_id` is confirmed by the reference only; no logged row carried it before `record_stamp_identity` began writing it (research: `.atlas/.run/board/reports/explorer-459a-1797856981700421000.txt`).
- Team ids made by `atlas_mux.py spawn-team` in the same second no longer repeat: the nonce is `time.time_ns()`.
