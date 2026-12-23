STATUS: DONE (spec complete; section 8 uses my own stage list, see Open questions)
STEPS: Read both explorer reports. Read the hooks, contracts, scripts and mod files named in the brief. Fetched the Claude Code hooks doc (code.claude.com/docs/en/hooks.md). Wrote nothing to disk. The note to lead-74161b was refused ("requires approval"), so I did not post it. Paths below are under plugins/atlas/ unless noted.
FILES_CHANGED: none
EVIDENCE: Two findings change the approved design.
- The doc says a Bash command that exits non-zero fires PostToolUseFailure, with `error` starting `Exit code N`. PostToolUse is for calls that succeeded. hooks/hooks.json has no PostToolUseFailure group, and event_dispatch.py:60 BINDINGS and :98 BUDGET_S hold only Pre and Post.
- The PostToolUse Bash `tool_response` is `{stdout, stderr, interrupted, isImage}` with no exit code. hooks/git_guard.py:425 `_succeeded` relies on the same fact.
DELIVERABLE: (the spec, for docs/plans/2026-12-21-phase-gates.md)
```
# Phase gates spec (2026-12-21)
Paths are relative to plugins/atlas/. "NEW" = does not exist today.
## 1. Ledger
Path: .atlas/.run/phase/<sid>.json (NEW). sid is sanitized like hooks/prompt_optimizer_core.py:788 _scope_file.
Created by the UserPromptSubmit hook from resolved_scope (prompt_optimizer_core.py:836). No scope: class=implement, effort=high (strict).
Signed: sig = HMAC-SHA256 over the canonical JSON minus sig. Key file: $ATLAS_HOME/phase.key (mode 0600, outside the project, created on first use).
{ "v":1, "session":"74161b4f-155d-4830-844d-2a66eac9c32b", "class":"implement", "effort":"high",
  "path":["research","theory","test","validate","implement","verify","docs","done"],
  "phase":"test", "display":"test", "created_at":1797843693, "seq":7,
  "phases":{
    "research":{"met":true,"at":1797843800,"artifact":{"recall":true,"reads":3,"report":"board/reports/explorer-0d76-1797843807456582000.txt"}},
    "theory":{"met":true,"at":1797843900,"artifact":{"claim":"no hook reads a phase","evidence":["hooks/event_dispatch.py:60"],"stages":8}},
    "test":{"met":false}, "validate":{"met":false} },
  "check":{"cmd":"python3 -m pytest -q x/test_a.py::T::t","key":"<atlas_quality.command_key>",
    "red":{"at":1797844000,"exit":1,"passed":0,"failed":1,"failures":[{"test":"T::t","text":"AssertionError"}],"tool_use_id":"toolu_01"},
    "green":null},
  "grants":[{"kind":"approve","phase":"validate","at":1797844100,"msg_sha":"<sha256 of the owner prompt>"}],
  "waivers":[{"phase":"theory","reason":"one-line typo fix","at":1797844050,"msg_sha":"..."}],
  "sig":"<hex>" }
`display` = `phase`, except ledger `docs` shows as header `verify` (decision: ASSUMED, no header change; headerFirstLinePattern in contracts/operating-contract.json lists 8 ids and has no `docs`).
## 2. Per-class paths (contracts/operating-contract.json, NEW key `phasePaths`; scope-matrix.json is unchanged)
"phasePaths":{
 "paths":{"full":[research,theory,test,validate,implement,verify,docs,done],
          "read":[research,done], "verify":[research,verify,done], "docs":[research,theory,docs,done]},
 "classPath":{"implement":"full","fix":"full","db":"full","test":"full","ui-test":"full",
              "audit":"read","db-audit":"read","verify":"verify","docs":"docs"},
 "seatMinPhase":{"implementer":"implement","test-engineer":"test","docs-curator":"docs","verifier":"verify"},
 "validateOwnerEfforts":["high"], "lowEffortPlanMinStages":1, "defaultStages":2 }
Classes are the keys of contracts/scope-matrix.json `classes`. A question with no class uses "read".
Effort changes how an artifact is met, not the path: low accepts a one-stage map; high needs an owner `validate: approve`.
`reclass` can only lengthen a path. A phase not on the path cannot be entered, so an `audit` class can never spawn an editor.
## 3. scripts/atlas_phase.py (NEW) CLI
Common args: --session S --root R. Exit: 0 ok, 1 artifact not met or refused, 2 usage or no ledger, 3 hook-only verb or bad sig.
Lead-callable:
 status [--json]    stdout `phase=<p> path=a>b>c pending=<artifact> fix=<command>`
 advance            checks the current phase's exit artifact itself. ok: `advanced <from> -> <to>`. else: `NOT MET <phase>: <missing artifact>; supply: <command>` (exit 1)
 record-theory --claim T --evidence path:line [...]   each path must exist and the line be <= file length
 record-stages --file F    JSON list of {id, artifact, check}; every stage needs a non-empty check
 name-check --cmd C        C must pass gate_rerun.runnable_part(C, root) (hooks/gate_rerun.py:281); key = atlas_quality.command_key (scripts/atlas_quality.py:138)
 record-validate --reason-regex RE   non-owner validate path: RE must match the stored red `failures` text
 reclass --class C [--effort E]       lengthen only
Hook-only (NO CLI verb; library functions called in process): hook_init, hook_note_read, hook_capture_red, hook_capture_green, hook_grant, hook_waive.
 The CLI refuses those names with exit 3: `hook-only: recorded from the real tool result or the owner's own message`.
 A hand-written entry fails the HMAC and exits 3. The PreToolUse hook denies a shell call or edit that names the ledger or phase.key (section 4A).
Library (the interface S2, S4, S5 code against): ledger_path(root,sid), load(root,sid)->dict|None, update(root,sid,fn) (locked, re-signs), verify_sig(doc), phase_index(doc,name), check_spawn(root,sid,roles)->str|None (None = allowed).
Exit artifact per transition:
 research->theory  recall marker (/tmp/atlas-recall-gate/recall-<sid>, hooks/recall_gate.py:62,136) AND (reads>=1 OR an explorer report file under .atlas/.run/board/reports with mtime >= created_at; report-to-session attribution is ASSUMED, the filename has no sid)
 theory->test      record-theory AND record-stages AND name-check
 test->validate    check.red set (captured, section 5)
 validate->impl    owner grant (effort high, or a design choice the owner did not name: the lead flags it in record-stages with "owner_choice":true) OR record-validate passed
 impl->verify      every edit seat in .atlas/.run/teams/*.json reported AND check.green set with green.at > red.at
 verify->docs      a verified finding whose stamped_by != the code writers (hooks/gate_evidence.py stamp identity), or a test stamp
 docs->done        the existing Stop rules a..w
## 4. Hook changes
Shared: new hooks/phase_gate.py (S2, routes events) and hooks/phase_gate_pre.py (S4, PreToolUse checks). Deny output reuses hooks/tripwire_common.py:78 _deny.
Skip (allow) when ANY of: atlas_env.knob_off("ATLAS_PHASE_GATE") (scripts/atlas_env.py:48); dispatch_tripwire_core._is_worker() (:857); payload has agent_id or agent_type (a subagent's own calls); ATLAS_HARNESS=omp; no ledger file (stat only); any exception (log via atlas_hook_guard.fault, scripts/atlas_hook_guard.py:266, then allow).
Wiring (S2 owns all of it):
 hooks/event_dispatch.py: BINDINGS PreToolUse gets ("phase_gate","*",8) BEFORE dispatch_tripwire. PostToolUse gets ("phase_gate","Bash|mcp__.*|Read|Grep|Glob",8). NEW key BINDINGS["PostToolUseFailure"]=(("phase_gate","Bash|mcp__.*",8),). BUDGET_S gains "PostToolUseFailure":40.0.
 hooks/hooks.json: NEW "PostToolUseFailure" group, matcher "*", command `python3 -S "${CLAUDE_PLUGIN_ROOT}/hooks/event_dispatch.py" PostToolUseFailure`, timeout 45.
 contracts/hook-bridge.json: add phase_gate to notBridged (omp not covered, ASSUMED; test_event_dispatch.py mirrors this file).
 hooks/prompt_optimizer_core.py: in main(), right after _mark_prompt_boundary(data, conn) (line 1623): phase_gate.on_user_prompt(data, prompt). It runs after the _is_harness_event return (:1323), so a hand-back or board note never grants.
A. PreToolUse, tamper (tool: Edit|Write|MultiEdit|NotebookEdit|ctx_patch, or a shell tool):
 Condition: a path containing /.atlas/.run/phase/ or phase.key; or a shell command naming those or `atlas_phase.py` with a hook-only verb. Read-only cat/ls/jq of the ledger is allowed.
 Msg: "DENY (phase gate) - the phase ledger and its key are written only by atlas hooks and scripts/atlas_phase.py. Read it with: python3 \"<S>/atlas_phase.py\" status --session <sid>. Owner approvals and waivers come only from the owner's own message."
B. PreToolUse, empty board (dispatch: Agent|Task with atlas: type, or Bash `atlas_mux.py spawn|spawn-team`; reuse hooks/todo_capture.py:69 _is_dispatch):
 Condition: atlas_todo.counts(atlas_todo.load(cwd), sid)["needed"] == 0.
 Msg: "DENY (phase gate) - this dispatch has no board plan: the board has no items for this session, so the band shows 0/0. Supply it: python3 \"<S>/atlas_todo.py\" set '[{\"content\":\"[research] <what>\",\"status\":\"in_progress\"}]' --session <sid>. Then re-send."
 Replaces the one-time advisory at todo_capture.py:81 for the deny case (the advisory stays for other tools).
C. PreToolUse, edit seats. Triggers: _team_mux_verb(tool,tinput)=="spawn-team" (hooks/tripwire_shell_policy.py:295); Bash `atlas_mux.py spawn `; Agent|Task with an atlas working role (tripwire_dispatch_spec._is_working_role, :292).
 Condition: need = max seatMinPhase over the roles in the resolved team (atlas_resolve for --class/--effort/--role, or the Agent subagent_type). Denied when phase_index(ledger) < index(need).
 Msg: "DENY (phase gate) - spawning {roles} needs ledger phase `{need}`; this session is at `{cur}`. Missing: {artifact text for {cur}}. Supply it: {command}. The reply header does not move the ledger."
D. PreToolUse, verifier: role verifier, or --class verify when the class is not itself verify. Denied while the ledger phase is before `verify`. Same message, need=`verify`, missing=`implement closed: every edit seat reported and the named check green`.
E. PreToolUse, product edits (Edit|Write|MultiEdit|NotebookEdit|ctx_patch, main thread): atlas_scope.is_target_code via dispatch_tripwire_core._is_orchestration_path (:317) is true and the path is not docs/ or .atlas/ (_is_sanctioned_write_path :348). Denied while phase < implement.
 Msg: "DENY (phase gate) - editing product code ({path}) needs ledger phase `implement`; at `{cur}`. Missing: {artifact}. Dispatch the work to a seat once the phase opens: {command}."
Artifact text and command per phase (the {artifact}/{command} fill-ins):
 research: "a claude-mem recall and one recorded read or explorer report" -> run a claude-mem search, read one file, then `atlas_phase.py advance --session <sid>`
 theory: "a theory record, a stage map, a named check" -> `atlas_phase.py record-theory ...`, `record-stages --file docs/plans/<date>_<slug>.json`, `name-check --cmd "<test command>"`
 test: "a red run of the named check" -> run `<check.cmd>` in Bash (the hook records the exit code)
 validate: "owner approval" -> ask the owner to send a line `validate: approve`; non-high effort: `record-validate --reason-regex "<why it fails>"`
 implement: "every edit seat reported and the check green" -> `atlas_mux.py wait --team <T>`, then run `<check.cmd>`
 verify: "a verified finding from a seat that did not write the code" -> dispatch the verifier; it runs atlas_finding.py --status verified
F. atlas_mux.py: cmd_spawn_team (:3158): after the `if args.dry_run` block (:3222), call atlas_phase.check_spawn(root, sid, [m["role"] for m in rec["members"]]); if it returns text -> return _emit({"ok":False,"error":text},2). sid = args.session or the SESSION_ENV loop in _lead_run (:2840). Skipped when ATLAS_WORKER_NAME is set. Same call in cmd_spawn (:1442) after _validate(args), role taken from the seat name (argument names not read: UNVERIFIED).
G. Stop, NEW rule letter `x` in hooks/completion_gate_core.py, next to the (r) block (:1140): _phase_ahead_reason(data, root, session). Header phase = gate_evidence.parse_status_header(text).group(1) (hooks/gate_evidence.py:198); order research<theory<test<validate<implement<verify<done; `blocked` exempt. Block when order(header) > order(ledger.display), or when the ledger sig is invalid.
 Msg: "BLOCK (x) - the header says `{h}` but the phase ledger is at `{p}` (missing: {artifact}). Correct the header to `{p}`, or supply it: {command}." Tamper variant: "BLOCK (x) - the phase ledger signature does not verify; the owner must reset it."
 Contract: rules.x = {name:"header ahead of ledger", label:"Header matches ledger", fix:"correct the header phase or supply the artifact", lesson:"The header shows the ledger phase; it cannot move it.", stopOnly:true}. Uses the same loop cap (_block_loop_state) as (r).
H. UserPromptSubmit: phase_gate.on_user_prompt(data, prompt) creates the ledger if absent and records grants and waivers (section 6). Output: additionalContext "[atlas] phase gate: recorded owner approval for validate (seq N)" via emit_context (prompt_optimizer_core.py:1428).
## 5. Red and green capture (hooks/phase_gate.py, S2)
Match: for each cmd in gate_rerun.shell_commands(tool_name, tool_input) (gate_rerun.py:98): part = gate_rerun.runnable_part(cmd, root, ran=True); key = atlas_quality.command_key(part). Capture only if key == ledger.check.key. Echoed output cannot fake it: the command must normalize to an allowlisted runner, and `|| true` or `; exit 0` change the key.
RED: event PostToolUseFailure, is_interrupt false, no "Command timed out", first line of `error` matches atlas_quality._EXIT (`Exit code N`, N>=1). Counts = atlas_quality.parse_counts(error) (scripts/atlas_quality.py:89). Red if counts is None or failed>0. Failures = atlas_lessons.parse_failures(error, root)[:5] (as atlas_quality.test_runs does at :343). Stored under check.red; counted only while phase==test.
GREEN: event PostToolUse (success by definition: no exit field, same assumption as git_guard._succeeded), same key, parse_counts(stdout) gives failed==0 and passed>=1, or counts None with a `passed|ok|OK` word (the :340 rule). Counted only while phase is implement or verify, and only if green.at > red.at.
Dedupe by tool_use_id. The lead's own run only: a seat's run lives in its own session.
READS: the PostToolUse hook increments evidence.reads for Read, mcp__*ctx_read|ctx_search|ctx_compose|ctx_glob, Grep, Glob.
## 6. Owner syntax (UserPromptSubmit only)
Only the first non-empty line of the owner's own prompt is parsed (not a /command, not _is_harness_event, not inside a code fence):
 approve: ^\s*validate:\s*approve\b(.*)$   (case-insensitive) -> grants[kind=approve, phase=validate]
 waive:   ^\s*atlas waive (research|theory|test|validate|implement|verify|docs):\s*(\S.{9,})$ -> waivers[...]; reason >= 10 chars; a waived phase counts as met with artifact {"waived":reason}
Each record keeps sha256 of the prompt. The lead has no command that writes either (section 3).
## 7. atlas_gates.py `phases` group (scripts/atlas_gates.py:365 build gets a 4th job; lines via _line :63)
{"id":"phases","title":"Phase ledger","class":"implement","effort":"high","current":"test","display":"test","ledger":".atlas/.run/phase/<sid>.json","tamper":false,
 "lines":[{"id":"research","label":"research","ok":true,"state":"met","artifact":"recall+3 reads","at":1797843800},
          {"id":"test","label":"test","ok":false,"state":"pending","pending":true,"detail":"red run of <check.cmd>","fix":"<command>"}]}
No ledger: lines:[] with "detail":"no ledger". Group error as in the existing groups.
Mod: data/runstate.ts:45 withPending marks every `state:"pending"` line of group `phases` with pending:true (shows as a pending mark, not a DENIED card; gates-tab.ts:116 gatesRows lists denied = !ok && !pending). NEW data/ledger.ts readLedger(fs, root, sessionId) reads the ledger file with the same fs as readTodos. data/snapshot.ts:150: phase = ledger?.display ?? currentPhase(...); phaseSource 'ledger'. mod/contract.ts:103 widens the union to include 'ledger' (and live_fixture.ts, test_helpers.ts:168). host/discipline.ts:66 factsParts needs no change (reads snapshot.phase).
The phase shows with zero todos because the ledger is read independently of todos.json.
## 8. Stages (S2, S3, S5, S6 run in parallel after S1; S4 after S1; S7 after S2-S6; S8 last)
S1 ledger lib, CLI, contract. Files: scripts/atlas_phase.py (NEW), contracts/operating-contract.json (S1 owns ALL edits to it: phasePaths and rules.x), scripts/test_atlas_phase.py (NEW).
   Check: .venv/bin/python -m pytest -q plugins/atlas/scripts/test_atlas_phase.py::LedgerTests::test_advance_refuses_theory_without_recall_marker (fails today: no module).
S2 capture, owner grants, wiring [CONCURRENT WITH: 3, 5, 6]. Files: hooks/phase_gate.py (NEW), hooks/event_dispatch.py, hooks/hooks.json, contracts/hook-bridge.json, hooks/prompt_optimizer_core.py, hooks/test_phase_capture.py (NEW).
   Check: .venv/bin/python -m pytest -q plugins/atlas/hooks/test_phase_capture.py::CaptureTests::test_failure_event_exit_1_records_red_for_named_check, plus ::OwnerSyntaxTests::test_harness_event_never_grants.
S3 Stop rule x [CONCURRENT WITH: 2, 5, 6]. Files: hooks/completion_gate_core.py, hooks/test_phase_stop_rule.py (NEW).
   Check: .venv/bin/python -m pytest -q plugins/atlas/hooks/test_phase_stop_rule.py::StopRuleX::test_header_implement_with_ledger_at_test_blocks.
S4 PreToolUse gate and mux check [CONCURRENT WITH: 3, 5, 6; imports S2's file only through the library names in section 3]. Files: hooks/phase_gate_pre.py (NEW), scripts/atlas_mux.py, hooks/test_phase_gate_pre.py (NEW), scripts/test_atlas_mux_phase.py (NEW).
   Check (replay of session 74161b4f): .venv/bin/python -m pytest -q plugins/atlas/hooks/test_phase_gate_pre.py::ReplayTests::test_74161b4f_research_recorded_then_spawn_team_implement_denied. The test builds a ledger at research (class implement/high, recall and one read recorded), feeds the PreToolUse payload for `atlas_mux.py spawn-team --class implement --effort high`, and asserts permissionDecision deny and "needs ledger phase `implement`". Today there is no such deny (explorer-0d76 report, section 4).
   Second node: scripts/test_atlas_mux_phase.py::SpawnTeamGate::test_spawn_team_exit_2_below_implement.
S5 status [CONCURRENT WITH: 2, 3, 4, 6]. Files: scripts/atlas_gates.py, scripts/test_atlas_gates_phases.py (NEW), mod/data/ledger.ts (NEW), mod/data/ledger.test.ts (NEW), mod/data/snapshot.ts, mod/data/runstate.ts, mod/contract.ts, mod/live_fixture.ts, mod/test_helpers.ts.
   Check: .venv/bin/python -m pytest -q plugins/atlas/scripts/test_atlas_gates_phases.py::test_json_has_phases_group_with_no_todos ; cd plugins/atlas && bun test mod/data/ledger.test.ts (runner from package.json:6; not run).
S6 self-improvement guard [CONCURRENT WITH: 2, 3, 4, 5]. Files: scripts/atlas_selffix.py (add hooks/, contracts/, scripts/atlas_phase*.py to the review class next to TEST_INFRA_DIRS :71), hooks/test_self_improvement_guard.py (NEW).
   Check: .venv/bin/python -m pytest -q plugins/atlas/hooks/test_self_improvement_guard.py::test_selffix_routes_gate_paths_to_review (fails today: TEST_INFRA_DIRS is only .github .githooks .husky). The same file pins that doctor apply_fixes (scripts/atlas_doctor.py:886), lessons and trials write no path under hooks/, contracts/ or the phase script.
S7 docs. Files: docs/architecture/phase-gates.md (NEW), docs/CHANGELOG.md, docs/ROADMAP.md, skills/atlas-orchestrate/references/the-loop.md, references/laws-and-gates.md, hooks/test_phase_docs.py (NEW).
   Check: .venv/bin/python -m pytest -q plugins/atlas/hooks/test_phase_docs.py::test_doc_names_every_cli_verb_hook_only_verb_and_rule_x.
S8 integration and gate. Files: hooks/test_phase_replay.py (NEW, run_event end to end: UserPromptSubmit -> research -> denied spawn), output-styles/atlas-orchestrator.md and hooks/session_boot_core.py (header-displays-ledger wording, within the boot budget), plus the three failing gate files named in the previous message (test_fix_dispatch_arming.py, test_session_boot_budget.py, test_tripwire_friction_2026_12_01.py).
   Check: bash scripts/gate.sh full -> exit 0 (exit 1 today, 3/99 hook files).
Loop-back: a change in S1 to the ledger schema or the library names re-runs the S2, S3, S4, S5 checks. A change in S2's capture key rule re-runs S4's replay.
## 9. Risks
- Tampering: a lead with shell can still run python that builds the ledger path from pieces, or read phase.key. The HMAC makes a hand edit detectable (rule x blocks it at Stop, the gates group shows tamper:true) but cannot stop it. PROVEN limit.
- Lockout: causes are a wrong class (misclassified audit), a session id change after /clear, a crash mid-write, a missing tmux, a red run not captured. Mitigations: fail open on any hook crash with a fault row; every deny names the command; reclass lengthens only; the owner's mid-session `atlas waive <phase>: <reason>`. ATLAS_PHASE_GATE=off is read at hook start from the launch environment, so it is a restart-time owner switch, not a mid-session one (ASSUMED: scripts/atlas_env.py apply_store_env, whether a dashboard store can set it, not read).
- High effort stalls at validate until the owner writes `validate: approve`. In an unattended run it stays denied; that is the design, not a bug.
- Design points the code makes impractical, with alternatives:
  1. "Red run captured by a PostToolUse hook": PROVEN impossible as written; a failing command fires PostToolUseFailure (doc, plus hooks.json lines 1-162). Alternative: both events, section 5.
  2. "Deny any edit seat until implement": test-engineer and docs-curator are edit roles (atlas_mux.py:2407) and the red test and the docs step need them earlier. PROVEN. Alternative: seatMinPhase (section 2).
  3. A `docs` phase has no header id. ASSUMED fix: display as `verify`.
  4. A green run has no exit code in PostToolUse; success is implied (git_guard.py:425). PROVEN.
  5. The lead writing product code through a shell redirect or ctx_execute is not an Edit and is not denied (existing limit; tripwire only counts it). ASSUMED acceptable, covered by Stop rules (m) and (g).
- Cost: PreToolUse "*" now runs one more in-process hook (8 s slice). With no ledger it is a stat and returns.
- omp harness: not covered (ASSUMED, bridge list).
## 10. Decisions (lead, 2026-12-21, after the owner approved the gate definitions and stage map)
1. Section 8's stage list stands. It covers the same deliverables as the stage map the owner approved, regrouped: contract and ledger (S1), capture and owner grants (S2), Stop rule (S3), enforcement and the session replay (S4), status surfaces (S5), self-improvement guard (S6), docs (S7), integration and full gate (S8).
2. The owner may waive any phase, verify included. A waiver is the owner's own message and is shown in the gates group.
3. The empty-board deny applies to every dispatch, read-only seats included. The blank status section was the owner's complaint, so a research seat also needs a board row first.
4. validate -> implement uses the owner's option (b): owner approval for effort high or an owner_choice stage; otherwise record-validate against the captured red run.
5. Order of work: a failing test per stage is written and run red before any stage code (test wave), then S1, then S2 to S6 together, then S7 and S8.
Not read: atlas_todo.counts and load bodies; atlas_scope.is_target_code body; atlas_env.apply_store_env and the store writer; GateRulesContract body (test_atlas_contract.py:495); view/panel/pane/sidebar-types.ts; atlas_resolve CLI output shape; atlas_mux _validate and cmd_spawn argument names; the omp twin; atlas_lessons.parse_failures signature; the full text of tripwire_shell_policy._team_mux_verb.
```
NEXT: Lead saves the DELIVERABLE block as docs/plans/2026-12-21-phase-gates.md. Answer the three open questions, then dispatch S1. S2, S3, S5 and S6 can go out together after S1 lands, and S4 can follow the same wave.
exit 0## 11. Rulings after the test wave (lead, 2026-12-21)
Red run recorded by the lead: 8 pytest files and mod/data/ledger.test.ts all exit nonzero (164 tests defined; the cause is the missing atlas_phase module, the missing hooks and the missing doc). 5 guard pins in test_self_improvement_guard.py already pass: doctor, lessons and trials write no gate path today.
1. Signatures: hook_init(root, sid, class_name=None, effort=None) (defaults implement/high); hook_note_read(root, sid); update(root, sid, fn) where fn mutates the doc in place and may return it.
2. update refuses a ledger whose signature is missing or invalid (exit 3 from the CLI). A test helper builds a ledger with hook_init and then update, never by writing a raw file. test_phase_stop_rule.py `_ledger` changes accordingly in S3.
3. Layout: reads at doc["evidence"]["reads"]; check state at doc["check"] with cmd, key, raw, red, green.
4. `|| true` and `; exit 0` do not change atlas_quality.command_key (gate_rerun.runnable_part strips them, measured by the S2 test writer). Capture therefore also requires the raw command, stripped, to equal the stored check.raw.
5. spawn-team is gated by the edit seats of the resolved team (max seatMinPhase over edit-profile roles). The team's own verifier is held by atlas_mux until the workers exit, so it does not raise the need. Rule D applies to a direct `--role verifier` or `--class verify` spawn.
6. Seam between S2 and S4: hooks/phase_gate.py owns the event routing; on PreToolUse it calls hooks/phase_gate_pre.py `handle(data) -> dict | None` (the hook output, None = allow) inside its own fail-open guard.
## 12. Remaining-issues round (lead, 2026-12-21; evidence: .atlas/.run/board/reports/explorer-0d5c-1797853140149075000.txt, explorer-f39e-1797853100393047000.txt, explorer-74df-1797853068705432000.txt)
Each fix has one failing check, written and run red before the fix.
- F1 hooks/phase_gate_pre.py `_tamper`: with a live ledger a code run naming `phase-seen` is allowed, and `rm` or `mv` of $ATLAS_HOME is allowed. Check: test_phase_gate_pre.py, both denied. Same file: the spawn and edit denies name `atlas_phase.py status --session <sid>`; `atlas_todo` is imported only after the dispatch test (17 ms of import on every call today).
- F2 hooks/completion_gate_core.py: rule (x) runs only after the non-orchestrating return. Check: test_phase_stop_rule.py, an unflagged session with a ledger at research and a `verify` header blocks; a session with no ledger still passes.
- F3 scripts/atlas_phase.py `_verified_finding`: accepts a row stamped by the lead. Check: test_atlas_phase.py, `stamped_by: lead` does not satisfy verify; a verifier-stamped row does.
- F4 scripts/atlas_mux.py: a held verifier starts before worktree work is applied back (team t2fb14d); an all-failed spawn still prints `next: wait`; a team id repeats after reap; a seat cannot always run atlas_finding.py. Checks: test_atlas_mux_handback.py, four tests. Same seat: agents/verifier.md gives the findings command on one line.
- F5 scripts/atlas_quality.py `rebaseline`: an unknown command prints "cleared" and exits 0. Check: test_atlas_quality.py, exit 1 and "no baseline". Pin: a chained command run through ctx_execute files no count (already true in source).
- F6 mod/host/discipline.ts `factsParts`: lists open rows carried from replaced plans. Check: a mod test, a carried row of another plan is absent.
Not changed, with the reason: omp harness coverage (omp has no failed-tool event, so red capture needs a design of its own; roadmap entry) [done 2026-12-23, see docs/architecture/phase-gates.md, On omp]; in-process docs-auditor under SCOPE docs/low (by design: docs/medium carries the role); deterministic team ids are replaced by F4.
