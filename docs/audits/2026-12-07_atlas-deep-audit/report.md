# Atlas deep audit, 2026-12-07: merged report

Source reports are under `.atlas/.run/audit-2026-12-07/`. Source ids keep their original names. Where two reports reuse an id, the report is named: `nV-` is the lead's mod/view pass (hud and band), `kV-` is explorer-5414 (view panel and hud), `N-0xx` is explorer-7ff1 (mod host and data, partial), `N-1xx` is the mod rest critic, `Z-0xx` is explorer-742b (git, provider, colony), `Z-1xx` is explorer-e762 (prompt optimizer, finding, wt), `P-` is explorer-5f78 (PreToolUse hooks), `B-` is explorer-74b7 (session and prompt hooks), `X-` is explorer-8949 (mux and crew), `O-` is explorer-e064 (omp), `Y-` is the completeness critic 497f (todo, irc, herdr), `S-1xx` is the skills critic, `T-3xx` is the telemetry critic. `T-0xx`, `T-1xx`, `T-2xx`, `M-`, `R-`, `H-`, `G-`, `S-0xx` and `D-` come from the lead's notes.md.

## 1. Summary

- Audited: the atlas plugin (Python hooks, scripts, omp TypeScript extension, mod TypeScript host, view and data layers, skills, output style, agents), the telemetry DB code, and the dashboard (dashboard is summarized in notes.md only).
- Counts: 40 high, 56 medium, 148 table rows (some rows group related lows) low (after dedupe; 8 claims refuted or narrowed, see section 6).
- Coverage is partial in several areas (section 7). Most skill bodies, most of mod view panels, board, design, motion and sprites, and 24 telemetry scripts were not read.
- Top 10 fixes:
  1. Scope the Stop gate (q) worker-branch check to the run, keep the cwd in the re-run, use one definition of a test run, and clear the concession latch (A-011 to A-014).
  2. Keep the resolved scope when a short prompt does not arm orchestration (A-017).
  3. Fix the telemetry data path: truncated tool summaries, agent_type normalization, generalists counted as implementers (A-001 to A-003).
  4. Make `atlas_mux wait` judge the worker STATUS and enforce the budget inside `run-worker` (A-031, A-032).
  5. Give the dispatch tripwire one threshold knob and one off-switch parser, and stop explorer slots blocking critics (A-015, A-016, A-018).
  6. Fix the omp bridge: recall-gate parity, cached empty hook list, error results skipped (A-038 to A-040).
  7. Stop the 1 s and 100 ms repaint loops in omp (A-036, A-037).
  8. Add a timeout and a non-raising path to `atlas_git.git`, and compute protected branches once (A-033, A-034).
  9. Align skills and the output style on worktree vs crew defaults, REPORT: handling and tiers (A-026, A-027, A-082).
  10. Make the SessionStart cut line-based and keep the closing memory fence (A-019).

## 2. Top findings table (high and medium)

Confidence: verified (ran or measured), read (read the code), inference.

### 2a. High

| id | sev | area | file:line | finding | impact | proposed fix | source ids | conf |
|---|---|---|---|---|---|---|---|---|
| A-001 | high | telemetry | atlas_db.py:825-840,858-861,979,1011-1013 | Generalists (general-purpose 1580, fork 213, Agent 109) are counted as implementers, 30% of the coverage denominator. Coverage has 4 owners with different NULL handling (atlas_db:1011, atlas_doctor:3015/4234, atlas_selffix:55, atlas_dash_insights:2909; atlas_dashboard:1059,1113 do not filter NULL) | Coverage and gate-health numbers are wrong | One coverage function; exclude non-shipping agent types from the denominator | T-01, T-201, T-03, T-02, X(coverage owners) | verified |
| A-002 | high | telemetry | atlas_db.py:663-679 | agent_type is not normalized: claude `atlas:implementer` vs omp `implementer`; 1162 rows have the literal type `task` (T-203) | Per-role stats split across spellings | Normalize at ingest | T-202, T-203 | verified |
| A-003 | high | telemetry | session_ingest.py:108,564-571; atlas_db.py:938-946 | `json.dumps(parts)[:500]` truncates tool input JSON: 776/3442 omp task summaries invalid (become general-purpose); 2483/15256 edit calls unreadable, so completion gate `run_changed_paths` is blind | Wrong dispatch roles; gate blind for omp edits | Truncate per field, not the JSON string | T-204, T-218, T-219, T-205 | verified |
| A-004 | high | telemetry | atlas_db.py (schema; dispatches(run_id), events, runs, messages) | Missing indexes: events(run_id) SCAN, runs(session_id/started_at), messages(ts), dispatches(run_id) full SCAN; `ix_tool_calls_ts` is not in SCHEMA | Slow queries on a 700 MB DB | Add the indexes to SCHEMA | T-206, T-207, T-208, T-04 | verified (EXPLAIN) |
| A-005 | high | telemetry | atlas_db.py:351; session_ingest.py:441-458,626-635 | PRUNE_TABLES skips events, dispatches, session_logs, runs, metrics, facets, findings, friction_events, ingest_files. ingest_files.row_keys is 21 MB; 2483 temp-path omp rows (18.8 MB) are never removed. purge_observer and purge_tmp use different table sets; purge_tmp is dry-run only; 132 /tmp-cwd sessions | Unbounded DB growth | One prune table list; remove temp-path rows | T-209, T-210, T-215, T-230 | verified |
| A-006 | high | telemetry | session_ingest.py:823-835 | The claude path has no sidechain check on user prompts: 755/6697 prompts are sidechain. Two copies of the message/prompt pipeline (T-228) caused it | repeated_prompts and corrections inflated | Share one pipeline with the sidechain check | T-212, T-228 | verified |
| A-007 | high | telemetry | atlas_db.py (asset learning loop) | restored=1 is 0 of 737 rows; rows keyed without project_id. The loop is dead. Five dead readers: trends, repeated_prompts, idle_assets, asset_audit_summary, suppressed_assets (T-225) | Learning loop never learns | Fix the key and the writer, or delete the loop | T-224, T-225 | verified |
| A-008 | high | doctor | atlas_doctor.py:2322-2339 | `--hook` computes WARN-only checks that are never printed (cmux subprocess 3 s, transcript glob) | Wasted time in a hook path | Skip checks whose output is dropped | T-112 | read |
| A-009 | high | selffix | atlas_selffix.py:585-586,620-631 | `_netns_prefix` returns None unless the platform is linux; on darwin verify runs LLM-worker code with the user's ~/.ssh, ~/.aws, ~/.atlas, ~/.claude readable and network open (env scrubbed by name only, :70) | Untrusted code runs unsandboxed | Use sandbox-exec or a container, or refuse auto-verify | T-301 | read |
| A-010 | high | hooks/codex | hooks.codex.json:141 | SessionEnd ingest timeout is 3 s; hooks.json uses 60 s | Codex ingest is cut short | Align the timeout | H-01 | read |
| A-011 | high | stop-gate | completion_gate_core.py:2095; atlas_wt.py:160-174,201-205,214 | (q) lists every `refs/heads/worker/*`, not run or session scoped and not gated on code_changed; blocks Q&A runs; 20 s subprocess per Stop. Also `_verified_finding` accepts any verified finding that names the agent (no sha, writer or recency check), and `_writer` defaults to the worker, so a worker can stamp its own verification and unlock its merge. omp lead gets the same unscoped list through stop-bridge | False blocks; self-verified merges | Scope branches by run or team; require verified_by different from the worker and newer than the branch head | G-01, Z-102 | read |
| A-012 | high | stop-gate | gate_rerun.py:279-319,324 | The re-run drops the recorded cwd and runs at repo root | False RED for npm, go, make | Keep the recorded cwd | G-02 | read |
| A-013 | high | stop-gate | gate_rerun.py:302; done_claim.py:569,652,793; completion_gate_core.py:557,3110-3121 | Three definitions of "test run". The core counts ctx_execute, ctx_batch_execute and ctx_execute_file; only the gate_rerun shortcut and done_claim are Bash-only (narrowed, section 6) | Friction when a test ran through ctx_execute; omp inherits the Bash-only mapping (omp_transcript.py:63-64) | One shared predicate | G-03, H-03 | read |
| A-014 | high | stop-gate | completion_gate_core.py:2757-2779,2866-2870,2902-2905 | `.conceded` letters stay allowed for the session; never cleared on pass or new code | Silent disarm | Clear on pass or new code | G-04 | read |
| A-015 | high | tripwire | dispatch_tripwire_core.py:67,2388 (vs :237-239,3387) | Hard deny uses constant DENY_THRESHOLD=6; ATLAS_TRIPWIRE_THRESHOLD (default 4) feeds only the nudge | Documented knob does not change the deny | One threshold drives both tiers | P-01, H-05 | read |
| A-016 | high | tripwire/omp | dispatch_tripwire_core.py:2146,2795,3223; git_guard.py:376; fallow_gate.py:153; recall_gate.py:331; omp/agent-guard.ts:328; completion_gate_core:3335 | Off-switch parsing differs per component (off only; off/0/false; 0/off/false/no/disabled; strip and lowercase; case-sensitive `=== "off"`) | `ATLAS_TRIPWIRE_HARD=OFF` disables Python but not omp; `=0` does nothing for the tripwire | One `knob_off()` helper in atlas_env plus a TS twin | P-02, H-12 | read |
| A-017 | high | prompt/tripwire | prompt_optimizer_core.py:788-804,1301-1309; dispatch_tripwire_core.py:821-843,2335-2346 | `arm_orchestration` deletes the resolved-scope file on any non-arming prompt ("ok", "continue"). `_simple_task` then fails and the next inline target-code Edit is denied with "no scope is resolved" | False denies after any short prompt | Keep the scope until replaced or expired by ts | P-03, Z-101 | read |
| A-018 | high | tripwire | dispatch_tripwire_core.py:556-571,599-603 | `_burst_note` adds an open slot for every dispatch including exempt explorers; critics, planners, verifiers and docs-curators are denied for 30 s | Closing roles pay for explorers | Add slots only for non-exempt dispatches | P-04, P-05 | read |
| A-019 | high | boot | session_boot_core.py:1816-1818 | `body[:3500]` cuts bytes mid-line and mid-fence. The recalled-memory block ended `...MEMORY.md\n</rec` (live boot output). Resume, memory, dashboard, colony lines are appended last and dropped first | Untrusted-data fence left open | Cut on whole lines, keep the closing tag, budget per section | B-01, Z-112 | verified |
| A-020 | high | skills/style | output-styles/atlas-orchestrator.md:20 vs :28 | "Build only what is named" vs "CHANGELOG/docs update same turn for any non-docs change" | Scope drift (56% below 0.5 of 976 turns) | Reconcile the two rules | S-01 | read |
| A-021 | high | skills/style | style:12 vs references/operating-contract.md:49-50 | "blocked at once" vs "diagnose first" | Contradictory orders on blockers | Pick one | S-02 | read |
| A-022 | high | skills/style | laws-and-gates.md:43-45; style:42; atlas-orchestrate/SKILL.md:6,67 | TodoWrite "not optional" vs "may be absent"; TodoWrite is a deferred tool and orchestrate allowed-tools lists it | Agents cannot follow the rule | State the fallback | S-03, S-17, S-115 | read |
| A-023 | high | skills | skills/atlas-debug/SKILL.md:39 | Names a nonexistent `debugger` agent | Dispatch fails | Use an existing role | S-04 | read |
| A-024 | high | skills/style | style and references/operating-contract.md | Same rules restated; the 7.9 KB contract is injected into 21 skills (about 2k tokens each). 6 skills lack injection: atlas-prompt, run-watch, setup, status, ux-test, wiki (S-06). ASD-STE100 and no-em-dash prose rules are injected everywhere (S-27) | Token cost; header_present 62% | One source; inject where needed | S-07, S-06, S-27, S-08 | read |
| A-025 | high | skills | atlas-orchestrate/SKILL.md:65-67 | Phases Orient, Plan, Dispatch, ... Synthesize differ from the 8 header phases | Header phase mismatch | Use the header phases | S-09, S-116 | read |
| A-026 | high | skills | atlas-orchestrate/SKILL.md:53 vs :67; references/implementation-units.md:54 vs :66; subagent-kit.md:111 | "no worktrees, no branches" and "crew leases are the default" vs "isolated branches, lead runs atlas_wt.py add" and "worktree protocol is the default". git-policy.md:10 says worktrees are rare. atlas-review forbids branches while orchestrate creates worker branches (S-112) | Opposite orders | Make crew leases the default; atlas_wt only on same-file collision | S-101, S-102, S-112 | verified |
| A-027 | high | skills | references/subagent-kit.md:33,89 vs :41; dispatch_tripwire_core.py:2242-2246 | Docs say a dispatch missing REPORT: is denied; code injects a missing-only REPORT: | Agents omit REPORT: expecting a deny | Align the text | S-103 | verified |
| A-028 | high | mod/view | band/slot.ts:82-95,105-106 | `composeFixed` ignores healthCard; `fixed` stays true while stale todos remain, so the health chip draws nothing | Health chip hidden | Include healthCard in the fixed test | nV-01 | read |
| A-029 | high | mod/view | hud-model.ts:90-93; hooks.ts:363; hud.ts:138,356,408 | LINGER stale test uses snapshot.now, not the render clock; a done row without doneAt is never stale, so the box stays until the roster resets; nothing forces a repaint at 15 s | Finished rows never clear | Fall back to first-seen time; use the render clock | nV-02, kV-08 | read |
| A-030 | high | mod/view | panel/panel-rows-route.ts:449 (and 247,377,414,423) | `routeBody` has no caller; about 346 of 495 lines are dead. 17.43.1 says panel files were restored to 17.42.0, yet the live tab table is the new design | Dead code that looks live; mutation test still targets it (panel-layout.mut.test.ts:5,89) | Delete the block and its test | kV-01, kV-02, kV-03 | verified (rg plus reachability script) |
| A-031 | high | mux/crew | atlas_mux.py:3246-3266,1736 | `wait` judges success by exit code only; a worker reporting STATUS: BLOCKED with exit 0 counts as success; the deliverable is never checked | False team success | Treat FAILED or BLOCKED in the final note as failed; name the DELIVERABLE in the brief | X-01 | read |
| A-032 | high | mux/crew | atlas_mux.py:3191-3192,1691,1715 | Budget kill returns early on claude-bg and herdr and happens only inside `wait`; `run-worker` has no deadline | A looping paid worker is unbounded | Enforce the deadline in `run-worker` | X-02 | read |
| A-033 | high | git helper | atlas_git.py:108 | `git()` raises GitError on TimeoutExpired even with check=False; callers include the guard hook path | Crash on a slow repo | Return rc=124 | Z-01 | verified (ran) |
| A-034 | high | git helper | atlas_git.py:276,340,346,832 | `is_protected` recomputes `protected_branches` per branch: 60 git subprocesses for 4 branches and 3 worktrees in `inventory()` | Latency scales with branch count | Compute once; take dates from for-each-ref | Z-02 | verified (ran) |
| A-035 | high | provider | atlas_ollama.py:47,302-314 | `_env()` sets OLLAMA_HOST from ATLAS_OLLAMA_URL with no loopback or ALLOW_REMOTE check; contradicts atlas_provider.py:133-147,471-475. `?url=` can point the CLI at a private IP | Remote pull and rm the provider layer refuses | Reuse `atlas_provider.is_loopback` | Z-03, Z-13 | read |
| A-036 | high | omp | usage-statusline.ts:1103-1109,934,982-1014 | 1 s `setInterval` at rest: stat, full `getBranch()` walk, unconditional `setWidget`, plus fallow and python3 child processes every 60 s | Constant repaint and O(session) work | Run only while `spanStart > 0`; skip unchanged setWidget | O-01, M-01, M-02 | read |
| A-037 | high | omp | channel-view.ts:630-673; todo-fallback.ts:59,113,122 | 100 ms paint re-reads board, channels.json, teams, lane files and todos.json each frame while any member runs (up to 30 min) | About 10 Hz disk and parse work | Poll data at 1.5 s into a model; paint from the model | O-02, O-09 | read |
| A-038 | high | omp | mandates.ts:372-402 vs recall_gate.py:318-377 | omp always blocks until a claude-mem call; Python is advisory by default and exempts mux workers | An `omp -p` worker is denied on its first tool call | Add the worker exemption and advisory mode | O-03 | read |
| A-039 | high | omp | hook-bridge.ts:696; stop-bridge.ts:429 | `hooks ??= loadBridgedHooks()` caches `[]` forever after a failed first load, and a good load is never refreshed | One failed read disables git_guard, tripwire and session_boot for the session | Do not cache `[]`; reload on TTL or session_switch | O-04 | read |
| A-040 | high | omp | hook-bridge.ts:868,874 vs connector_credential_watch.py:149,257 | `tool_result` returns on `event.isError` and hardcodes `is_error: false`, so MCP auth failures never reach the credential watch | The watch cannot see 401s | Run PostToolUse for errors with is_error true | O-05 | inference |

### 2b. Medium

| id | sev | area | file:line | finding | impact | proposed fix | source ids | conf |
|---|---|---|---|---|---|---|---|---|
| A-041 | med | telemetry | atlas_doctor.py:2999-3016; atlas_db.py:1011 | Coverage averages the last 50 non-null rows (550 of 3926 metrics rows non-null) and is capped at min(1.0) | Misleading metric | See A-001 | T-02, T-03 | read |
| A-042 | med | telemetry | atlas_db.py:218-308,1805; session_ingest.py:653 | ALTER loop swallows "database is locked" then stamps user_version; DB user_version is 4 vs code SCHEMA_VERSION 2 (T-222); `reset_session_rows` clears 4 tables vs 8 in `_SESSION_CHILD_TABLES`; rewrite detection only for cursor > size | Schema drift; stale rows | Fail loudly; one table list | T-216, T-222, T-214, T-213 | read |
| A-043 | med | telemetry | session_ingest.py (backfill/derive/facet); atlas_db.py | Swallowed backfill, derive and facet failures; metrics.dispatches stale in 130 of 1052 runs; 1264 of 4717 orchestrator runs never closed (reap covers only workers) | Silent data decay | Record faults; close orchestrator runs | T-220, T-221, T-223 | read |
| A-044 | med | doctor | atlas_doctor.py:1601-1622,1677,2614-2656 | `--fix` marketplace compares url|repo but writes url (CC resolves by repo); `pre_write` backs up one path and writes without backup when backup is None; git set-url, fetch and reset --hard return codes ignored | Unsafe self-repair | Compare by repo; back up all paths; check return codes | T-101, T-103, T-105 | read |
| A-045 | med | doctor | atlas_doctor.py:2586-2620 | `record_maintenance` is an unlocked read-modify-write and raises on corrupt JSON; `record_hook_verdict` leaks the connection and has a bare except pass | Lost or crashed updates | Lock; use try/finally | T-106, T-107 | read |
| A-046 | med | doctor | atlas_doctor.py:814-870,1044-1084,3241,3335 | Typesafe check swallows DB errors as "never scored" with a dead first MAX; `check_omp_bridge` uses severity "fail" on pass rows; two gate-spike implementations disagree (2x/1d vs 1.5x/14d) | Wrong health verdicts | Fix each; keep one spike rule | T-109, T-111, T-123 | read |
| A-047 | med | doctor | atlas_doctor.py:2793,4123,4194-4221 | memory_capture miner is a regex over source text; `remeasure` reruns the full miner per finding | Wrong and slow | Index once | T-132, T-133 | read |
| A-048 | med | telemetry | turn_scoring.py:692-694,484-552,668-708; ingest_session.py:87-93; atlas_db.py:1175-1189 | `_write_metrics` runs for every exchange each run (3 commits each); an exchange with a missing atomic answer re-sends the paid API call every SessionEnd (cap 200 per session); the scorer runs with stdout and stderr DEVNULL so non-API faults vanish and scoring_error is keyed once per session | Cost and silent failure | Store skip rows; record faults | T-304, T-305, T-306 | read |
| A-049 | med | privacy | turn_scoring.py:267-269; typesafe_client.py:73-84; atlas_memory.py:180-199 | Prompts and replies go to api.typesafe.ai after regex redaction that misses names, addresses and unlabeled accounts (docstring says so). Docs say only "secrets scrubbed" (command-center-redesign.md:425). T-318: scorer spawns every SessionEnd for a non-loopback URL with no key | Possible NPI exposure at a regulated firm (Reg S-P, GLBA) | Default off for client projects or allowlist; document the limit | T-307, T-318 | read |
| A-050 | med | selffix | atlas_selffix.py:357,555-574,664-666 | `_infra_paths` flags conftest and pyproject but not test files; the default verify is CONTRACT_TEST. A worker can weaken or delete the verifying test and reach fix_state=ready | Self-fix can pass vacuously | Flag diffs to the verify target or tests/ | T-302 | read |
| A-051 | med | memory | atlas_memory.py:303-315,526,537-546 | `_read_file` returns [] on OSError or UnicodeDecodeError; `add()` then writes [new_entry], replacing all of MEMORY.md | Memory loss | Abort the write on unreadable | T-303 | read |
| A-052 | med | security | atlas_security.py:621-655,714-769 | `write_cache` stores an all-"unavailable" result after a gh outage and stamps fetched_at | Boot banner loses alert counts for 12 h | Keep the last good cache | T-308 | read |
| A-053 | med | curator | atlas_curator.py:1-19,129-139; session_boot_core.py:1538-1543 | Curator archives skills with created_by atlas-auto under ~/.claude/skills at every boot; the global rule bans atlas-auto skills; pin/unpin/restore take unvalidated names (`../`) (B-14 asks the same; whether anything still creates atlas-auto skills is unverified) | Component built for a banned feature | Remove it, or make it report-only and validate names | T-309, B-14 | read |
| A-054 | med | board | atlas_todo.py:1532-1554,2187-2189 | Non-strict `_reg_read` returns an empty registry on a corrupt file with no fault recorded (14 callers); `may_post` then returns True and `sweep owner_live` is false | Membership gate fails open; owned items archived stale | Record a fault; deny when the registry is unreadable | R-02, Y-02 | read |
| A-055 | med | board | atlas_todo.py:2260,2274-2294 | `register_member` does its lookup before taking the lock (R-01 high in the lead's partial pass; Y reads the KeyError fallback as adequate, section 6). Nested except-pass hides a failing faults.record; `except KeyError` also catches a malformed channel (Y-21) | Race source of today's incident, narrowed | Atomic join-or-open under one `_reg_update`; narrow the except | R-01, R-03, Y-21, Y-22 | read |
| A-056 | med | board | atlas_todo.py:794,873-964,1724-1757,1976-1991 | `sweep` and `carry_over` call tmux or herdr probes while holding the board lock (default timeout None); `reap_channels` runs `ps` and pane rpc under the 2 s registry lock, so other writers raise LockTimeout and handles are silently lost | todo_capture and board writers block; Colony Kill/Send cannot find workers | Probe before taking the lock | Y-01, Y-03 | read |
| A-057 | med | board | atlas_herdr.py:804-810; atlas_todo.py:1724-1729,879 | `pane_live` maps timeout and socket_missing to False (same as pane gone) | A busy herdr makes live seats look dead; channels reaped | Tri-state; unknown counts as live | Y-04 | read |
| A-058 | med | irc | atlas_irc.py:1605-1611 | `cmd_need` collects every historical `failed` into gave_up and returns 4 even if the peer later posted DONE | `irc check` blocks forever | Resolve per peer by latest event | Y-05 | verified (ran) |
| A-059 | med | irc | atlas_irc.py:111-146; hooks/crew_worker.py:86-131,327 | `post()` reads the whole log under a blocking LOCK_EX to find the last seq; crew_worker re-reads the log 2-3 times per tool call. One non-dict line wedges post (Y-12 verified). Blocking flock with no timeout (R-10) | Cost grows with log size; a stalled holder hangs the hook | Seq from the last line; LOCK_NB with a deadline | Y-06, Y-12, R-10 | read |
| A-060 | med | irc | atlas_irc.py:443,467-469 | The gateway ignores PASS; any local client can NICK and PRIVMSG a worker inbox | A local process can inject instructions into worker sessions | Require a token | Y-07 | inference |
| A-061 | med | herdr | atlas_herdr.py:60-62,500-513,730-764 | `rsync -a --delete` into PLUGIN_ROOT, which HERDR_WEB_PLUGIN_ROOT can set to any dir; `create_pane` has no lock (duplicate workspaces) and leaves the pane open on failure | Deletes unrelated files; orphan panes | Refuse unless empty or .atlas-build; lock per run | Y-09, Y-10 | read |
| A-062 | med | mux/crew | atlas_mux.py:2316,2406-2639; 16 subprocess.run calls, 3 with a timeout | About 35 git call sites have no timeout and no stdin=DEVNULL; `_reap_worktrees` has no timeout. Lead's R-04 is narrowed (branch -D is a narrow race, X-04) | `spawn-team` and `reap` can hang | One `_git` wrapper with timeout 30, rc 124 | R-04, R-05, X-03 | verified (grep count) |
| A-063 | med | mux/crew | atlas_mux.py:2624-2639 | `branch -d` failing falls through to `branch -D` with the `ahead` proof computed before `worktree remove` | A late commit by a surviving worker is lost | Re-prove before -D or keep the branch | R-04, X-04 | inference (race); code read |
| A-064 | med | mux/crew | atlas_mux.py:1703-1712,1740-1741,1730-1777,1654-1671 | Signal handlers installed after Popen; `terminate()` signals only the child; classification runs on the worker's own result text (prose with 401 or "unauthorized" becomes exit 1); `finish()` does not guard `atlas_todo.note` | Orphans; false failures; no exit note | Handlers first; killpg; classify errors only | X-05, X-06, X-17 | read |
| A-065 | med | mux/crew | atlas_mux.py:3591,271,3189,2939-2961 | `wait --timeout` defaults to 600 s vs a 30 min budget; the budget clock starts at team creation, so a verifier held until minute 25 gets 5 minutes | Spurious TIMED OUT and kills | Default to budget + 60 s; per-member launch time | X-07, X-08 | read |
| A-066 | med | mux/crew | atlas_mux.py:3120-3156,3393-3395,2002-2017,3062,3088,3211 | Waiter marker removed only in finally (pid reuse fools `team_watched`, the 97-minute failure); `reap` writes exit 137 for held members that never launched; `spawn-team` writes the team record with plain write_text; each 1 s poll reads the board several times | Stop gate sees a dead waiter as alive; wrong notes; cost | Pid plus start time; skip held members; use `_save_team`; read notes once | X-09, X-13, X-14, X-10 | read |
| A-067 | med | mux/crew | atlas_mux.py:590-604,1559-1564,2447-2475 | Token file left when the window fails and not swept by reap (tokens are deterministic HMAC per owner); the dirty-lead snapshot runs `git add -A` into a temp index, so an untracked `.env` can enter branch history | Credential and secret leak | Unlink on failure; exclude secrets | X-11, X-12 | read |
| A-068 | med | mux/crew | atlas_mux.py:3430-3431,2579; style Decisions block | `reap` merges and deletes branches and worktrees with no prompt; the output style says to ask first. Profiles allow `python3 *`, `node *`, `make *`, `echo *` (X-16) | Tool and style disagree; the "no writing git" rule is cosmetic | Mark pre-approved in the style or print the plan | X-15, X-16 | verified |
| A-069 | med | provider | atlas_warm_lead.py:388,204; atlas_colony_model.py:1091,1139,1117 | `stop_lead` SIGKILLs after only `kill(pid,0)` (pid reuse); `read_lead` parses state for every stdout line and lead.log never rotates; `_transcript_scan` parses 512 KB three times per seat per snapshot; `note["ts"]` KeyError; a pane-less subagent stays "working" while the lead lives | Wrong kills; CPU; blank colony view | Match start time; cache by mtime; use .get | Z-04, Z-05, Z-06, Z-07, Z-08 | read |
| A-070 | med | provider | atlas_provider.py:540,1049 | `stream_failed` counts api_retry cumulatively and never resets, so 3 isolated retries fail an Ollama worker over to Claude; `doctor` checks a different model than `resolve` launches | Wrong failover; wrong health | Reset on good events; share model choice | Z-09, Z-10 | read |
| A-071 | med | finding | atlas_finding.py:71-97,404-407,223 | `load()` treats OSError like corrupt JSON and renames the durable ledger to `.corrupt-<ns>`; atlas_wt calls it without the lock; `sync_record` and `rebuild_index` run outside the lock | One transient EACCES moves the ledger aside | Quarantine only on ValueError; do both inside the lock | Z-103, Z-104 | read |
| A-072 | med | prompt hooks | prompt_optimizer_core.py:1335-1336,1519-1549,405-411; ingest_session.py:208; stop_tail.py:30 | Each substantive prompt opens atlas.db twice and re-reads scope-matrix.json twice; facet refresh runs twice at Stop | Per-prompt and per-Stop latency | One connection per hook; cache the vocab | B-05, Z-107, B-06 | read |
| A-073 | med | boot | session_boot_core.py:44-355,152-165 | Boot work is synchronous: dashboard up to 15 s, colony 4 s, URL probes 6 x 0.3 s plus a 2 s ps; `atlas_doctor --hook` is a second 30 s hook | A bad herdr state can exceed the 30 s boot timeout | Detach probes | B-04, Z-113 | inference |
| A-074 | med | hooks | worker_report_gate_core.py:413,419,429 | After a block, the retry stop reads the stored handback first | A corrected report is judged against the stale one | Drop the handback on block | B-02 | inference |
| A-075 | med | stop-gate | completion_gate_core.py (last-test logic); gate_rerun.py:462-501 | Last test command of any scope (`--collect-only`, `-k`, passWithNoTests exit 0) waives a, b, g, k, m, o (G-05). findings.json is a read-modify-write with no lock; 34 gate-rerun rows and 31 evidence files (G-06) | Weak evidence accepted; ledger bloat | Require a test-scope match; lock | G-05, G-06 | read |
| A-076 | med | stop-gate | completion_gate_core.py (letters j, h, w, v, m) | (j) any extra worktree; (h) ROADMAP done matcher too broad (legends, code blocks); (w) undocumented, no concede, 25 blocks in 14 d; (v) BLOCKING_KINDS empty so it never blocks in auto yet parses a 256 KB transcript and 600 lines of eval code each Stop, and its docstring is wrong; (m) unguarded `json.loads` per line fails open and the transcript is scanned twice | False blocks and wasted work | Fix each letter | G-07, G-08, G-09, G-11 | read |
| A-077 | med | stop-gate | shortcut allowlist (completion_gate_core) | Shortcut allowlist rejects `bash scripts/gate.sh`; the promise is false in this repo | Gate friction | Allow the repo gate script | G-10 | read |
| A-078 | med | hooks | hooks.json PostToolUse matchers | hooks.json and hooks.codex.json matchers differ; hooks.json lists both `mcp__mcp_search__work_state_write` and `mcp__mcp_search_work_state_write` | Drift; possible dead matcher | Align the files | H-07, H-08 | read |
| A-079 | med | tripwire | event_dispatch.py:514-536; dispatch_tripwire_core.py:2975,1297-1306,2379-2386 | `run_event` has no deny short-circuit, so a denied Agent call can still open a channel, add a board item and take a burst slot (P-06); `_name_state` write is not atomic, so truncated JSON resets burst and team state (P-08); the one fail-closed path denies on a DB error (P-09); dispatch.deny telemetry mixes armed and unarmed (P-07) | Duplicate board items; lost state; blocked inline ops | Stop after a deny; temp plus os.replace; cap the DB-error deny | P-06, P-07, P-08, P-09 | read |
| A-080 | med | hooks | fallow_gate.py:387-402; format_after_edit.py:74-141 | An old fallow binary denies every `git commit` and `git push` against the header that says fail open; a full audit (up to 60 s) runs on every commit and push with no cache; prettier config discovery walks to `/` with no .git stop and can run repo-supplied code | Blocked commits; double audit; surprise reformatting | Notice only; cache by tree hash; stop at repo root | P-10, P-11, P-12 | read |
| A-081 | med | skills | SKILL.md bodies (orchestrate, audit, debug, refactor, review) | Control-flow conflicts: orchestrate:145 waits for a yes on every run (S-106); allowed-tools omit Write/Edit and ToolSearch (S-108); atlas-audit needs Workflow, which disableWorkflows turns off (S-109); audit "act" mode vs read-only style (S-110); debug and refactor fan-out vs step-wise verification (S-111); workers cannot AskUserQuestion (S-107) | Stalls and drift | Fix per skill | S-106 to S-111 | inference (S-107 verified) |
| A-082 | med | skills | subagent-kit.md:105,125-132 vs agents/*.md; laws-and-gates.md:78-86; style:60 | Tier table shows explorer sonnet and implementer, test-engineer, planner low; frontmatter says explorer haiku, implementer medium, test-engineer medium, planner high. laws says "four conditions" and lists five | Wrong cost expectations | Generate the table from frontmatter | S-104, S-105, S-10 | verified |
| A-083 | med | skills | skills (literal-ask, trigger overlap, size) | Literal-ask is advisory only (miss 66%); trigger overlaps: refactor/review/run-watch, ux-test/testing/frontend, setup/doctor, audit/doctor; SKILL.md total about 232 KB (orchestrate 14.7 KB, audit 14.1 KB, setup 12.8 KB). Turn quality 14 d: scope_drift miss 56%, header miss 38%, buried_decision miss 74% | Quality and token cost | Gate literal-ask; trim | S-05, S-12 to S-16, S-28 | verified (telemetry) |
| A-084 | med | mod/view | hud-surface.ts:109-147,299-415,615-670; mission-layout.ts:417-533; status-frame.ts:552-581 | About 100-150 unreachable lines in the rich renderer (needs ATLAS_BAND_RICH=1 and 120 columns); fitRows does up to 30 full renders per frame; standardForms builds about 24 forms at 10 Hz; `sizeOf` rebuilds sections per loop; dead locals (MODEL_FROM, taskText, taskWidth, BLANK, clipRuns, homeOf, planFigure) | Dead weight; per-frame cost | Delete the rich path or memoize | nV-03, nV-04, nV-07, nV-08, nV-10, kV-06, kV-10, kV-12 | verified (symbols); inference (branches) |
| A-085 | med | mod/view | slot.ts:107-124; hooks.ts:403; hud.ts:382-461 | HUD model built about 8-10 times per render (composeSlot makes about 8 HUD builds and 4 band builds) | Per-frame allocation | Memoize surfaces per (input, now) | nV-09, kV-09 | read |
| A-086 | med | mod/view | hud-surface vs hud-frame, status-frame, strip-frame, band-frame | fnOf, lastOf, nowOf, factsOf, clipRuns, titleRun, emptyBox and style makers are duplicated 2 to 5 times; isRunning and isAlive differ between mission-layout.ts:171 and hud.ts:96 | Drift (wave 33/34 recurrence) | One copy in hud-model or data/ | nV-05, nV-06, kV-07, kV-14 | verified |
| A-087 | med | mod/host-data | data/channels.ts:231; data/live.ts:34,176 | `forgetRefusals`, `forgetEnded` and `resetWorkerFacts` have no caller outside golden tests; `boot()` does not reset them | Old Stop-refusal rows and ended-worker signals leak after /clear | Call them from boot() | N-01 | verified (grep) |
| A-088 | med | mod/host-data | data/core.ts:494; poll.ts:355-368; data/history.ts:155; host/usage.ts:79-121 | `offloadCache`, `paneLogs`, `teamTexts` never evicted; history.json and usage files are written whole with `$.fs.write` although headers claim temp plus mv, and two sessions overwrite each other; usage.ts re-implements the opt-out rules owned by atlas_analytics.py:180 | Memory growth; lost counts | Evict; atomic or merge write | N-02, N-03, N-04, N-118 | verified |
| A-089 | med | mod/host-data | data/channels.ts:80-83,98; host/discipline.ts:278-281; data/core.ts:511,225-240; data/mux.ts:88,105 | NoteReader cache keyed by file but filtered by channel; `next(e)` skipped when a tool throws; `pairClaims` gets all history rows; a RegExp is built per verdict x claim; whole worker logs are re-parsed on each poll as they grow | Missed notes; stuck activity; wrong matches; cost | Key by channel+file; try/finally; pass `verdicts`; tail by byte cursor | N-101, N-102, N-103, N-104, N-105 | read |
| A-090 | med | mod/host-data | data/personas.ts:123-136; input/routing.ts:148,96-102; host/agents.ts:148 | ROUTING_MATRIX has no non-test consumer and disagrees with agents/*.md; a fork spawn or a result with no agentId leaves the provisional row, a phantom finished worker | Dead wrong table; phantom row | Delete the table; drop the provisional row | N-106, N-108 | grep; inference (N-108) |
| A-091 | med | omp | agent-guard.ts:127-133; contracts.ts:79-113; index.ts:98-113 | `cachedLoad`, `loadNativeTools` and `todoPhases` cache null, undefined or [] on a load error, turning guards off for the process | One transient read disables a guard | Cache successes only | O-06 | read |
| A-092 | med | omp | knobs.ts:11-31; hook-bridge.ts:186-199; plugin-path.ts:29-96; run-state.ts:36,108-127; style.ts:23-28 | `atlasKnob()` reads and parses `~/.atlas/settings.json` on every call (10+ sync reads per tool call); `tool-names.json` is parsed per call (O-17); plugin script and style paths are frozen at import and go stale after `omp plugin upgrade` | Per-call IO; stale scripts after upgrade | Cache by mtime; resolve lazily | O-07, O-10, O-17 | read |
| A-093 | med | omp | channels.ts:44-47,129; worker-report.ts:137; delegation.ts:55-71,101-114 | `reviseForChannel` runs sync spawns (15 s each, N+1) inside a `tool_call` handler; `snapshotDirty` hashes every dirty file sync at start and Stop | Can pass omp's 30 s limit; blocks the loop | Async or one batched call; hash-object | O-08, O-14 | read |
| A-094 | med | omp | usage-statusline.ts:160-195,1072-1118; index.ts:407-622; channel-view.ts:477-728; shell-route.ts:96-109 | No sub-session guard on the statusline timer; four docsRoot/boardRoot walks pick different roots in nested docs/ or worktrees; every bash command including `mcp__...` names is wrapped in `lean-ctx -c` | Extra timers; todos written under a different root; wrapped tool commands may fail | Guard on agent.kind main; one resolver; skip `mcp__` | O-11, O-12, O-13 | inference |
| A-095 | med | omp | index.ts:675-690; stop-bridge.ts:20-66,454-523; advisor.ts:186 | The delegation gate sets stopBlocked even when stop-bridge already returned the first block; omp cap is a fixed MAX_STOP_BLOCKS=3 vs Python ATLAS_GATE_BLOCK_LOOP (1-7) plus a file latch | A block is spent but never delivered; knob ignored | Set the flag from the delivered result; read the knob | O-15, O-16 | read |
| A-096 | med | dashboard | atlas_statusline.py:778 vs :882; atlas_dashboard.py:1638,1660-1664; atlas_dash_insights.py:159,170 | Two `main()` in statusline (first dead); the dashboard log rotates only at daemon start; `fetchall` with no LIMIT | Dead code; log growth; memory | Delete; rotate; add LIMIT | D-01, D-02, D-12 | read (span reads) |

## 3. Cross-component conflicts

Python hooks vs omp TypeScript twins
- Recall gate: `mandates.ts:372-402` always blocks; `recall_gate.py:318-377` is advisory by default and exempts workers (A-038).
- Off switches: five parsers, two languages (A-016).
- Stop caps: omp fixed 3 in memory (`stop-bridge.ts:66`) vs Python `ATLAS_GATE_BLOCK_LOOP` plus a file latch (A-095). The `.conceded` latch is not copied in omp.
- Tool result: `hook-bridge.ts:868` skips errors; `connector_credential_watch.py:149` needs them (A-040).
- Test-run mapping: `omp_transcript.py:63-64` maps omp `bash` to `Bash`, so omp inherits the Bash-only shortcut (A-013). Gate (q) is the same unscoped list in omp (A-011).
- `hook-bridge.ts:542` forces `ATLAS_MANDATES=off` for Python hooks under omp, so `mandates.ts` is the only enforcement there. The deny text does not say that omp has no mux deny (`dispatch_tripwire_core.py:559`).
- `resolve.ts` is a parity twin of `atlas_resolve.py` and is tests-only (O-24). `usage.ts:79-102` and `atlas_analytics.py:180` hold the same opt-out rules.
- `crew.ts` and `todos.ts` liveness and origin rules re-implement `atlas_crew.py` and `atlas_todo.py` (N-0xx).

Skills vs hooks vs style
- Worktrees: crew-lease default (SKILL.md:53, laws-and-gates.md:10,17, git-policy.md:10) vs worktree default (SKILL.md:67, implementation-units.md:66, subagent-kit.md:111) (A-026).
- REPORT: deny (subagent-kit.md:33,89) vs inject (`dispatch_tripwire_core.py:2242`) (A-027).
- Tier table vs `agents/*.md` frontmatter (A-082); `personas.ts:123 ROUTING_MATRIX` vs the same frontmatter (A-090).
- `atlas_mux.py:3430,2579` merges and deletes branches without a prompt; the output style says to ask (A-068).
- Global rule bans atlas-auto skills; `atlas_curator.py` and `session_boot_core.py:1538` still run at boot (A-053).
- `atlas_selffix.py:349-351` forbids editing test config; test files are allowed and verify trusts them (A-050).
- Style says header on every reply; none of the 12 skill bodies reinforce it and `atlas-status` pushes "unedited" output (S-113).

Docstrings and comments vs code
- fallow_gate header says runtime errors fail open; an old binary denies commits (A-080). validate-readonly-query.sh says "fail closed" and exits 0 on empty input (P-18).
- done_claim (v) docstring wrong (A-076); `usage.ts` and `history.ts` claim atomic temp-plus-mv writes but use a direct write (A-088); `atlas_colony_model.py:12` says it never raises (Z-07); `snapshot.ts:3` says it never throws (N-120); `usage-statusline.ts:61` says renderMs needs a restart but `applyCfg` rewrites it (O-23); band-motion.ts:156 comment says 5 Hz, code is 10 Hz (V-11); `atlas_doctor.py:3080` names a nonexistent constant (T-124); `README.md:1210` documents `ATLAS_BAND_RICH` for the path nV-03 and kV-06 mark dead.
- 17.43.1 changelog says panel files were restored to 17.42.0; the live tab table is the new design and the old route code is dead (A-030).

Three definitions of "test run"
- `completion_gate_core.py:557,3110-3121` counts ctx_execute, ctx_batch_execute, ctx_execute_file when the blob matches `_TEST_RUNNER_RE`. `gate_rerun.py:302` and `done_claim.py:569,652,793` count Bash only (A-013). The last-test logic also accepts `--collect-only` and passWithNoTests (A-075).

Liveness defined three ways
- `colony_model reg_live` (1800 s), `atlas_todo.sweep owner_live` (registry last_activity TTL), pid probes in `atlas_crew`. A seat can be live in one and finished in another (Z report). Five pid-probe copies: `atlas_colony_model.py:232,269`, `atlas_dash_colony.py:63`, `atlas_dashboard.py:1382`, `atlas_crew.py:1672`, `atlas_warm_lead.py:79`.
- The coverage metric has four owners (A-001).
- Two team runtimes (IRC crew in `atlas_crew.py`, board-note teams in `atlas_mux.py`) have separate kill, pid, tmux and session-env code; `_tmux` wrappers disagree on failure (X-19, X-20). Timeouts disagree: worker budget 30 min, `wait` 600 s, Monitor 1800000 ms (A-065).

Duplicated constants and helpers
- git wrappers: about 7 (`atlas_git.py:97`, `atlas_doctor.py:161`, `atlas_wt.py:45`, `atlas_done_claim_positives.py:647`, `atlas_isolation_bench.py:79`, `atlas_parity_rig.py:619`, `atlas_history_bench.py:74`), `_git` in about 10 scripts, `atlas_selffix.py:168`. Canonical home is `atlas_git.git` once A-033 is fixed. Six wrappers were not read (Z report).
- JSON and lock helpers: 36 files with os.replace, 12 with flock, 3 with fsync (atlas_decision_eval, atlas_irc, atlas_todo). Sites include atlas_analytics:508/516,102-117; atlas_control:52/80; atlas_git:185/261; atlas_doctor:1556; atlas_memory:259-291; atlas_dash_work:314; atlas_herdr:960; atlas_hook_guard:105; atlas_selffix:143; atlas_maint:37; atlas_curator:58. Recommendation from the Z report: one import-light `atlas_fsutil.py` with `read_json`, `write_json_atomic`, `locked(strict=)`. Do not use `hook_guard` as the home, because its lock fails open.
- classify_error in `atlas_db.py:1714` and `atlas_security.py:124`; `_iso` x3, `_err` x2 (D-14/15); `_bucket_size` and `_size_bucket` (X-20); `_pid_gone`/`_pid_alive`; `MinerResult`/`_FindingList` (T-122); `LINGER_MS` in `design/atlas-ui.ts:56` and `omp/channel-view.ts:43`; `sessionIdOf` x5, `docsRoot` x4, `paintRun` x4 (O-25); failure word defined 4 times with `KILLED = 'failed'` (kV-15); `BLOCKS` ramp twice (kV-13); raw-id rule twice (N-109); path-match rule 3 times (Y-19); the message and prompt pipeline twice in `session_ingest.py` (A-006).
- Hook state: `atlas_hook_guard._locked` is the best locking pattern in the repo, but it runs unlocked on lock timeout.

## 4. Root-cause themes

1. Gates and counters that are not run-scoped or are time-based. Stop gate (q) lists all worker branches (A-011); concession latch never clears (A-014); scope file cleared by any prompt (A-017); explorer burst slots block critics on a 30 s timer rather than liveness (A-018); last-test of any scope waives letters (A-075); omp and Python caps differ (A-095); `wait` judges exit code, not STATUS (A-031).
2. Fail-open and swallowed errors that hide faults. `_reg_read` returns empty (A-054); omp caches `[]` and null after a transient error (A-039, A-091); scorer output goes to DEVNULL (A-048); ALTER errors swallowed then user_version stamped (A-042); `except pass` around fault recorders (B-07, Y-22, R-07); memory and ledger overwrite on read error (A-051, A-071); `_name_state` truncation (A-079).
3. Idle and per-frame CPU and IO in mod and omp. 1 s statusline timer at rest, 100 ms board re-reads, HUD model rebuilt 8-10 times per render, sync spawns on the omp loop, `atlasKnob` file read per call, whole-log reparsing per poll (A-036, A-037, A-085, A-089, A-092, A-093). Narrowed: the mod does no timed work after 10 s at rest (section 6).
4. Telemetry data quality. Truncated JSON summaries, unnormalized agent types, generalists counted as implementers, sidechain prompts counted, missing indexes and prune tables, never-closed runs, a dead learning loop (A-001 to A-007, A-041 to A-043, A-048).
5. Duplicated helpers and constants, and prose rules stated in several places. See section 3 (git wrappers, JSON and lock helpers, pid probes, style makers, off switches, the operating contract repeated in the style and injected into 21 skills).
6. Missing timeouts and unbounded waits and locks. mux git calls (A-062), `atlas_git.git` raising on timeout (A-033), sweep probes under the board lock (A-056), `post()` blocking flock (A-059), `fallow audit` per commit (A-080), no worker deadline (A-032), sync boot probes (A-073).
7. Shipped dead code, research files and abandoned features. About 346 lines of `panel-rows-route.ts` and `teamBody`/`channelBody`/`gatesBody` (A-030), rich HUD branches (A-084), `panel-view.ts`, `resolve.ts` (O-24), `ROUTING_MATRIX` (A-090), `nudge._non_docs_changed` (B-08), curator for a banned feature (A-053), `atlas_inventory.py` (T-317), `hud-state.json` starved flag (N-119), tests, pycache, design docs and research eval data in the plugin (D-22..24,30..32).
8. Audit tooling that blocks its own workers. Seven reports were blocked or partial because `atlas_todo.py report` needed approval, the fallow gate blocked a Bash call, native Read and `ctx_read` returned stubs, and `atlas:explorer` (haiku/low) returns partial after about 13 tool calls (META). The lead's tripwire denied a second in-process dispatch while six explorers had run concurrently (META2; compare A-018). This is why coverage in section 7 is partial.

## 5. Low-severity findings

| id | file:line | finding |
|---|---|---|
| T-102 | atlas_doctor.py:2637 | KeyError on a missing marketplace entry |
| T-104 | atlas_doctor.py:2488 | Unguarded manifest `["version"]` crashes install_checks |
| T-110 | atlas_doctor.py:1004 | Footprint catch-all sets ok=True |
| T-113 | atlas_doctor.py:1942-1959 | `_dir_creatable` does mkdir and rmdir on every hook |
| T-114 | atlas_doctor.py:2066-2077 | Per-cwd env mutation plus import |
| T-116 | atlas_doctor.py:2545 | purge uses raw sqlite3.connect |
| T-117 | atlas_doctor.py:2114 | Hardcoded "atlas" |
| T-122 | atlas_doctor.py:3042,4081 | MinerResult and _FindingList duplicated |
| T-124 | atlas_doctor.py:3080 | Docstring names a nonexistent constant |
| T-125 | atlas_doctor.py:3161 | Error detail hides exclusions |
| T-127 | atlas_doctor.py:3887-3906 | turn_quality is O(sessions x rows); predictive() ignores j |
| T-128 | atlas_doctor.py:3971 | Stray "vs |" in detail text |
| T-131 | atlas_doctor.py:2923 | Facet miner dead after backfill |
| T-235 | atlas_db.py (connect) | WAL pragma on each connect |
| T-310 | atlas_prune.py:20-24,87-90; atlas_maint.py:224-258 | Two overlapping crew-dir retention rules; prune lacks maint's HOME and symlink refusal |
| T-311 | atlas_maint.py:72-97,321-324 | `_backfill_chunk` duplicates `atlas_db.backfill_run_kinds` and rewrites daily; non-OSError skips stamp save |
| T-312 | atlas_selffix.py:430-467 | `_cleanup` always `git branch -D atlas/selffix-<id>`; unmerged commits possible |
| T-313 | atlas_selffix.py:143-154 | `_write_state` is truncate-then-write; a crash drops baselines |
| T-314 | atlas_analytics.py:418-445,128-139 | events.jsonl rename then rewrite can lose counts; `.side` files never cleaned; `_locked` runs unlocked on failure |
| T-315 | atlas_analytics.py:197 | `state()` is "on by default" for outbound weekly counters (policy decision for a regulated firm; counters only, build_payload :548-570) |
| T-316 | atlas_security.py:80,652-654,811-833 | `parse_remote` accepts any host starting "github."; summary built twice; `cache --root` creates .atlas/.run anywhere |
| T-317 | atlas_inventory.py (whole) | No references outside the file; `atlas_skillgraph.py` referenced only from one reference doc |
| T-319 | atlas_curator.py:75-78; atlas_selffix.py:154 | Non-atomic state writes |
| dup | atlas_db.py:1714; atlas_security.py:124 | classify_error duplicated |
| R-07 | atlas_crew.py:676-688,861 | Silent `except OSError` on kill paths (see X-21) |
| X-18 | atlas_crew.py:1449 | f-string reuses the same quote: SyntaxError below Python 3.12 (verified on 3.9.6, `ast.parse`); no minimum Python is stated; impact depends on which python3 imports it |
| X-19 | atlas_crew.py:965-969 | `_tmux` lets TimeoutExpired and FileNotFoundError escape; mux converts to rc 124/127 |
| X-20 | atlas_crew.py:62,1334,2169-2173; atlas_mux.py:80,2668,2819 | Duplicated bucket helpers, NAME_RE, session-env tuple |
| X-21 | atlas_crew.py:676-688,860-861 | `killpg` failure in `_stop_child` leaves a reader with no deadline |
| X-22 | atlas_crew.py:2535-2557,774,2353,2962 | `int(usage.get(...))` on a non-numeric value crashes `summarize`; unguarded run.json reads |
| X-23 | atlas_crew.py:1595-1601,1532 | supervisor.log handle never closed; run.json plain write_text |
| X-24 | atlas_crew.py:974,2498 | ATLAS_CREW_KEEP and ATLAS_CREW_TMUX undocumented; ATLAS_CREW_SHARD, ATLAS_WAIT_KILL, ATLAS_MAX_TEAM have 1 hit each |
| X-25 | atlas_mux.py:1070 | tmux `status-interval 1` for the life of the session |
| X-26 | atlas_mux.py:989 | Predictable open-window lock path in the shared temp dir |
| X-27 | atlas_mux.py:3254 | `rec["failed_members"][n]` KeyError |
| Y-08 | atlas_irc.py:388,278,366-371 | One stalled client freezes the relay up to 300 s |
| Y-11 | atlas_herdr.py:108-113 | Non-numeric HERDR_WEB_URL port raises at import (verified) |
| Y-13 | atlas_todo.py:2583-2589 | CLI `status` drops --evidence |
| Y-14 | atlas_todo.py:2418-2429,2674 | `_USAGE` omits notes-archive and channel-open flags |
| Y-15 | atlas_launch.py:156-217,252 | `register_member` before the worker exists; failures never leave(); prompt files accumulate |
| Y-16 | atlas_launch.py:242 | headless `subprocess.run(mux spawn)` has no timeout |
| Y-17 | atlas_seats.py:327-358 | `ensure_background` can spawn twice (no lock) |
| Y-18 | atlas_irc.py:1437-1456 | Digest marker written before the run; a timed-out run is never retried |
| Y-19 | atlas_irc.py:613-616,674,1142; hooks/crew_worker.py:67 | `test_inputs_digest` walks the tree each call; path-match rule copied 3 times |
| Y-20 | atlas_todo.py:1125-1137,1251-1262 | Lost .seq counter rebuilt without archived notes; seq can regress |
| Y-23 | atlas_todo.py:1898 | `join(timeout=None)` waits forever |
| Z-11 | atlas_provider.py:282 | Non-200 on /api/tags reads as model_missing |
| Z-12 | atlas_provider.py:65 | ANTHROPIC_MODEL not unset for Ollama workers |
| Z-14 | atlas_ollama.py:268,279,234 | Serial `ollama show` per uncached model; no caching |
| Z-15 | atlas_ollama.py:63 | Streaming `run()` has no timeout and leaks the child |
| Z-16 | atlas_remote.py:70,210 | `parts.port` ValueError uncaught; urlopen honors proxies for loopback |
| Z-17 | atlas_git.py:394,261 | Ledger, grants and cache JSON read-modify-write with no lock |
| Z-18 | atlas_git.py:763; atlas_hook_guard.py:272,361 | `sys.path.insert` on every call |
| Z-19 | atlas_hook_guard.py:467,179-191 | `_prune_stale_sessions` lists and stats hookstate on every Stop hook |
| Z-20 | atlas_panefeed.py:672,290 | `report()` and `text()` rows skip `_mask` |
| Z-21 | atlas_panefeed.py:71 | `paint` clips by len, not cell width |
| Z-22 | atlas_colony_model.py:48 | Non-numeric ATLAS_COLONY_LIVE_WINDOW raises at import |
| Z-23 | atlas_colony_model.py:232,269 | Five pid-probe copies differ on EPERM |
| Z-24 | atlas_colony_model.py:759,973 | `_board_files` stat() outside a per-file try |
| Z-25 | atlas_colony_model.py:343,701,246 | `_TRANSCRIPTS`, `_NOTES`, `_DEAD_SEEN` never pruned |
| Z-105 | atlas_finding.py:154,171-205 | A title containing a newline can forge the `- id:` line |
| Z-106 | atlas_finding.py:232-251,392-395 | Append-only ledger: O(n) per stamp |
| Z-108 | prompt_optimizer_core.py:1038-1063 | Nudge dedupe is lost after compaction; routenudge files never pruned |
| Z-109 | prompt_optimizer_core.py:788-804 | `_store_scope` fixed tmp name, no lock; scope files never pruned |
| Z-110 | prompt_optimizer_core.py:482,445-468 | Cue `ship_it` has no phrase |
| Z-111 | prompt_optimizer_core.py:943-946 | `crew_command` emits relative paths |
| Z-114 | atlas_gates.py:157-178 | Sidebar calls private `completion_gate_core` members |
| H-11 / B-07 | stop_tail.py:65-66,72-73 | `except Exception: pass` around `atlas_faults.record` |
| H-13 | completion_gate_core.py:3297 | ATLAS_CONTRACT_GATE_DIR undocumented |
| G-12 | atlas_hook_guard.py:424-440 | Breaker clears after 120 s quiet; stale comment saying "rest of session" |
| G-14 | completion_gate_core | `git_error` param dead |
| G-15 | completion_gate_core | `_is_docs` treats .txt (requirements.txt, CMakeLists.txt) as docs |
| G-16 | gate_rerun.py | Rerun subprocess has no process group; orphans on timeout |
| G-17 | completion_gate_core | `seen-` markers in tmp never cleaned; compaction loses the full clause |
| G-18 | completion_gate_core | (i) sticky on never-closed dispatch rows |
| B-03 | worker_report_gate_core.py:117-127 | Marker files in /tmp never cleaned |
| B-08 | nudge.py:44-65 | `_non_docs_changed` is dead (tests only) |
| B-09 | worker_inbox.py:125-155,368 | Fixed tmp names and unlocked cursor read-modify-write |
| B-10 | memory_capture.py:67-86 | Seen-hash file rewritten non-atomically |
| B-11 | crew_worker.py:303-309 | `shell=True` timeout kills only the shell |
| B-12 | crew_worker.py:316-357 | One block counter for message and check blocks |
| B-13 | prompt_optimizer_core.py:345 | `ollama run <model> <prompt>` exposes the prompt in argv (opt-in path; Reg S-P context) |
| B-15 | delegation_prewarn.py:32-36 | Per-session /tmp markers never removed |
| P-13 | format_after_edit.py:328-334 | Async in-place format can race the next Edit (inference) |
| P-14 | bash_advisor.py:645-662; recall_gate.py:62 | Predictable markers in shared /tmp; recall dir never pruned |
| P-15 | bash_advisor.py:662 | Marker created before the nudge text is read |
| P-16 | git_guard.py:435-462 | Branch grant after any approved `ask` even under bypass mode (inference) |
| P-17 | git_guard.py:179-208 | `_new_branch` misses `-bNAME` and `-cNAME` |
| P-18 | validate-readonly-query.sh:21-22 | Header says fail closed; empty input exits 0 |
| P-20 | recall_gate.py:353-364,394 | Deny mode re-probes the mounted server and reads a 256 KB tail each call |
| P-21 | event_dispatch.py:64-88,538 | PostToolUse budget skip is silent to the model |
| P-22 | dispatch_tripwire_core.py:430 | BURST_SECS=30 comment cites telemetry with no code reference |
| S-19 | agents/ui-runtime-tester.md:46 | `/tmp/atlas-shots`; disallowedTools names cmux-browser |
| S-23/24 | setup and taste skills | Skill-relative script paths ambiguous |
| S-25 | references/telemetry.md:108 | telemetry_report.py only at repo root |
| S-30 | README | Cites nonexistent skills (atlas-round, atlas-bench, ...) |
| S-113 | atlas-status/SKILL.md:~30 | "Unedited" output vs header and recap |
| S-114 | atlas-orchestrate/SKILL.md:89 | "19 hook programs / 24 bindings" hard-coded |
| S-117 | atlas-plan/SKILL.md:57,59 | Claims read-only planning but allows Edit/Write and Bash |
| nV-11 | band-motion.ts:156 | IDLE_EVERY=1 redraws the idle band at 10 Hz; comment says 5 Hz |
| nV-13/14 | hud and band files | Many unused imports and declarations |
| nV-15 | design/atlas-ui.ts:56; omp/channel-view.ts:43 | LINGER_MS defined twice |
| nV-16 | strip-frame.ts | Comment says p95, code is p50 |
| kV-04 | panel/tab-kit.ts:59; board/board-model.ts:611 | `segBar` and `boardTotals` unreferenced |
| kV-05 | board-model.ts:209,702,708; hud-surface.ts:76; hud.ts:151 | Exports used only by tests |
| kV-11 | hud.ts:150,329,339,464 | Module singletons mutated during render; synthetic `agent-N` can collide |
| kV-13 | status-frame.ts:274,296; panel/pane/activity.ts:17-18 | `runsPrevLabel` and BLOCKS ramp duplicated |
| kV-15 | activity.ts:7; hud-model.ts:80; hud.ts:47; outcome.ts:206 | Failure word defined 4 times; `KILLED` holds 'failed' |
| kV-16 | transcript/outcome.ts:30,127-157 | `.catch(() => [])` swallows host failures; up to 3 messages() calls per card |
| kV-17 | transcript/placed.ts:88,94,107,45 | `observed` never deleted; `callsNow` uncapped; direct Date.now() |
| kV-18 | hud-surface.ts:104-107; hud-model.ts:61-72; placed.ts:166 | Orphan stacked doc comments |
| N-05 | data/todos.ts:307,320 | planCounts and routeCounts differ on dispatch-only boards |
| N-06 | poll.ts:124,308,336,438; hooks.ts:522; handlers.ts:118 | `$.process.run` with no timeout; failures swallowed (inference) |
| N-07 | poll.ts:219 | Failed rebuild clears lastFingerprint; possible repeated toasts (unverified) |
| N-08 | data/crew.ts:188-210 | `readCrew` sequential; re-reads irc log; `isOver` never true without run.json |
| N-09 | host/hook-log.ts:100 | `toolStamps` copied per tool call |
| N-10 | poll.ts:85-114; hooks.ts:332 | Awake 500 ms poll lists agents and stats files; render-path cost unmeasured |
| N-11 | hooks.ts:322,522-531 | Empty catch on turn.complete; `/atlas-todo` text after --root has no `--` |
| N-107 | data/herdr.ts:25-37 | PERSONA_NAMES lacks test-engineer; aliases prefix-match any name |
| N-109 | data/orchestration.ts:10,303; design/theme.ts:131 | Two raw-id rules |
| N-110 | data/orchestration.ts:331-333 | Dedupe key includes ts (seconds vs ms) |
| N-111 | data/orchestration.ts:316 | Note with no ts gets a drifting time |
| N-112 | data/orchestration.ts:145-159 | Late tool end revives a finished worker |
| N-113 | data/orchestration.ts:256,373; snapshot.ts:43-44 | `finishedAt` and `mergedAt` memos keyed by name, never pruned |
| N-114 | data/live.ts:37 | Lazy regex spans notification blocks |
| N-115 | data/live.ts:32-34 | `signalled` map never pruned |
| N-116 | data/channels.ts:188 | `exit (\d+)` misses negative codes |
| N-117 | host/notify.ts:89-91; channels.ts:40 | seq 0 notes never toast |
| N-119 | host/handlers.ts:82-91; atlas_statusline.py:393-415 | `hud-state.json` always `starved:false`; reader always False |
| N-120 | data/snapshot.ts:140,145 | Header says never throws; two calls unguarded |
| N-121 | host/gates.ts:8,15,22 | One unknown gate group throws for the whole payload |
| N-122 | host/discipline.ts:161 | `git rev-parse` with no timeout (inference) |
| N-123 | host/discipline.ts:136,218 | Toast strings contain U+2014 |
| N-124 | host/agents.ts:148,153 | Unlisted live agent older than 15 s reads finished; `slice(-64)` drops old rows |
| N-125 | data/pulse.ts:96; handlers.ts:196 | `pulseOf` copies 30 min of stamps per call |
| N-126 | input/routing.ts:195-202; data/core.ts:327 | `turn.step` pins frontmatter effort, not the SCOPE seat effort |
| N-127 | data/idle-health.ts:12-16,48,69,146 | 400+ character type lines; eager healthDetail |
| O-18 | delegation.ts:65-68 | Porcelain rename entry can be mis-keyed |
| O-19 | todo-fallback.ts:77,136-157 | `native` never reset on session switch |
| O-20 | run-state.ts:100-104 | `editedPath` uses paths[0] only |
| O-21 | worker-report.ts:106; index.ts:679,785; knobs.ts:30 | Raw `process.env` reads bypass `atlasKnob` |
| O-22 | mission-panel.ts:224-230 | `stderr: "pipe"` never read |
| O-23 | usage-statusline.ts:61,684,251,1103 | Comment says renderMs needs restart; applyCfg rewrites it live |
| O-24 | panel-view.ts, resolve.ts, panel-paint.ts:30-55, atlas-agents.ts:33-45 | About 330 lines dead or tests-only (grep; run fallow before deleting) |
| O-25 | channel-view.ts:234 and 8 more files | Copies of sessionIdOf, isRecord, docsRoot, paintRun, readJson |
| D-10 | dashboard (transcript_path) | transcript_path from the DB not validated under known roots |
| D-14/15 | dashboard | `_iso` x3, `_err` x2 duplicated |
| D-22..24,30..32 | plugin tree | Tests, pycache, design docs and research eval data shipped in the plugin (move-out list is in raw/dashboard-eval.txt) |

## 6. Refuted or narrowed claims

| claim | status | evidence |
|---|---|---|
| H-04 "breaker disables the gate for the rest of the session" | Refuted | G-12: clears after 120 s quiet, `atlas_hook_guard.py:424-440` (notes.md corrections) |
| H-02 g/o message says a green test clears g,o while code excludes g,o (`completion_gate_core.py:2490` vs `:2575`) | Refuted as a defect (cosmetic) | G-13 (notes.md) |
| H-03 / G-03 "Stop gate counts only Bash" | Narrowed | The core counts ctx_execute (`completion_gate_core.py:557`, `:3114-3121`); only `gate_rerun.py:302` and done_claim are Bash-only (notes.md; skills critic S header note confirms). Kept as A-013. |
| H-09 "82 ms cold per tool call" | Not reproduced | Unmatched tool ran in 0.02 s real, `json` import 3.9 ms (explorer-5f78, P-22); matched path unmeasured. Not listed as a finding. |
| D-40 `/api/v2/term/ws` token-gate coverage | Refuted | `atlas_dash_term.py:411-416` `handle_ws` needs a single-use ticket and returns 403 without one; `?token=` is never accepted (notes.md) |
| M-04 idle poll at 5 s at rest (`poll.ts:23-31`) | Narrowed | `rest.ts:43` cancels poll, herdr, mux, gates and slow-tick timers after 10 s quiet (`IDLE_AFTER_MS`) and the frame loop cancels at `frame.ts:193`; the IDLE_POLL_MS tier runs only when quiet but still animating. No `fs.watch` or `setInterval` in the slice (explorer-7ff1). Not listed as a finding. M-05 reduces to N-10 (low). |
| R-01 "register_member unlocked pre-read, root cause of the race" (high) | Narrowed to medium | The lock-free lookup only picks join vs open; the KeyError fallback at `atlas_todo.py:2274` closes the reap race; an atomic join-or-open is cleaner but not urgent (Y report). Kept as A-055. |
| R-04 "`_reap_worktrees` no timeout, branch -D without ownership check" (high) | Narrowed to medium | The timeout gap is confirmed (16 runs, 3 timeouts); `branch -D` is a narrow race and the branch name is atlas-made; `ahead != 0` is safe when `_ahead_of_others` returns None (X-04). Kept as A-062 and A-063. |
| `atlas_crew.py:1408` and `:1656` unguarded json.loads (lead's known items, X-22) | False positive | Both are inside `except (OSError, ValueError)`. Real unguarded spots are `:2535-2557`, `:774`, `:2353`, `:2962` (low). |
| S-115 "TodoWrite not optional" flagged by two reports | Merged, not new | Same item as S-03 (A-022). |
| Stop-gate premise "counts only Bash test runs" (skills critic) | False in the core | `completion_gate_core.py:3114-3121` accepts ctx_execute, ctx_batch_execute, ctx_execute_file. |
| `worker_report_gate` double-counts SubagentHandback and SubagentStop | Not a defect | PostToolUse only calls `store_handback` (`worker_report_gate_core.py:404-407`); only `_stop` blocks (explorer-74b7). |
| `stop_tail` bare excepts | Narrowed | They are `except Exception: pass` (B-07, low). |
| P-19 validate-readonly-query.sh not wired in hooks.json | Not a defect | CHANGELOG.md:2792 records it as manual-only. |
| "Atlas quality: measured" prompt block | Unverified | Not generated by any file under `plugins/atlas`; likely the installed cache or another plugin (explorer-74b7). |

## 7. Coverage

Taken from each report's Coverage section. "Partial" gives line ranges as reported.

| area | files read fully | partly (ranges) | not read |
|---|---|---|---|
| Hooks, PreToolUse and edit gates | dispatch_tripwire_core.py 1-3424, dispatch_tripwire.py, event_dispatch.py, bash_advisor.py, git_guard.py, fallow_gate.py, recall_gate.py, edit_read_nudge.py, format_after_edit.py, validate-readonly-query.sh (regex bodies cut at 220 chars) | prompt_optimizer_core.py 750-840, 1062-1112, 1296-1326; omp/agent-guard.ts 1-300 of about 330; knobs.ts 15-33; atlas_env.py 60-120 | none in the slice |
| Hooks, session, prompt, stop-tail | hooks.json 1-162, worker_report_gate_core.py 1-487, stop_tail.py, ingest_session.py 1-219 | nudge.py 20-154, delegation_prewarn.py 25-119, connector_credential_watch.py 100-289, crew_worker.py 270-378, session_boot_core.py 36-355 and 1352-1844 (plus 150-175, 1560-1572, 1800-1830), prompt_optimizer_core.py 206-358, 359-1585 and 1036-1585, worker_inbox.py 120-160 and 340-400, memory_capture.py 40-110, prompt_decision.py 100-137, _decision_stub.py 1-30 | session_boot_core.py 355-1350; prompt_optimizer_core.py 1-205 and 358-1035 (first pass); todo_capture, chronicle_facet, docs_drift, docs_drift_watch, standards_nudge, testenv, shims; the other hooks listed by the Z-1xx report |
| Stop gate | completion_gate_core.py 1-4019, gate_rerun.py 1-810, done_claim.py 1-1819, completion_gate | | atlas_gates.py writer of stop-verdict.json (not read) |
| Scripts, git, provider, colony, remote, hook_guard | atlas_colony_model.py, atlas_provider.py, atlas_git.py, atlas_panefeed.py, atlas_warm_lead.py, atlas_hook_guard.py, atlas_remote.py, atlas_ollama.py (all full) | | the other six git wrappers; atlas_todo.sweep (Z report relied on the Y report) |
| Scripts, wt, finding, gates, scope | prompt_optimizer_core.py 359-1585; atlas_finding.py 1-414 (blanks and comments skipped) | atlas_wt.py 121-308; atlas_gates.py 1-210; atlas_scope.py 308-350; session_boot_core.py spans | atlas_wt.py 1-120; atlas_gates.py 211-410; atlas_scope.py 1-307; sweep_state, install_hooks, tool_routing, atlas_settings, atlas_harness, atlas_faults, atlas_crew_seal, atlas_paths, atlas_env, atlas_codex_agents, atlas_codex_contract, atlas_resolve, armada_root, atlas_lazyre |
| Mux, crew | atlas_mux.py 1-3638, atlas_crew.py 1-3096 (nothing run; ast.parse run on both) | | atlas_irc (other member), atlas_provider, atlas_panefeed, atlas_seats, atlas_wt, hooks |
| Board, irc, herdr | atlas_todo.py 1-2779, atlas_irc.py 1-1774, atlas_herdr.py 1-1267, atlas_seats.py 1-399, atlas_launch.py 1-309 | callers: worker_inbox 436-476, todo_capture 120-190, atlas_dash_work 308-322, atlas_mux 2722-2735 and 984-996, crew_worker 340-368 | atlas_rig.py; atlas_mux elsewhere; atlas_crew callers |
| Telemetry (lead) | atlas_doctor.py 1-5061, atlas_db.py, session_ingest.py | | the other 24 telemetry scripts (lead pass) |
| Telemetry (critic) | turn_scoring.py, typesafe_client.py, atlas_selffix.py, atlas_memory.py, atlas_security.py, atlas_prune.py, atlas_maint.py, atlas_curator.py | atlas_analytics.py 1-669 of 1347; atlas_inventory.py 1-60 of 325 | AST scan only: atlas_analytics_hot, doctor_layout, atlas_context_optimizer, atlas_prompt_judge, omp_transcript, omp_runstate, atlas_health_collect, recalled_memory, atlas_scorecard, asset_audit, atlas_integrations, atlas_skillgraph, discover_capabilities, atlas_packs; whether session_ingest.redact_secrets aliases atlas_memory.redact_secrets (unverified) |
| omp TypeScript | all 34 non-test `.ts` files in plugins/atlas/omp (about 1-1173 usage-statusline, hook-bridge 1-883, stop-bridge 1-616, index 1-807, and the rest as listed) | Python twins: recall_gate 44-146 and 318-377, completion_gate_core 2085-2105, 2742-2748, 2812-2911, gate_rerun 290-315; omp_transcript 46-86 and connector_credential_watch by grep | `bash_advisor` vs `mandates.ts:263-287` not diffed; fallow not run |
| mod view (HUD, band, panel, transcript) | hud-surface 1-831, hud-model 1-252, hud-frame 1-403, hud 1-505, status-frame 1-582, strip-frame, card-frame, band/slot.ts 1-125, panel-body.ts 1-89, transcript/placed.ts 1-228, mission-layout 621-830 | panel-rows-team 100-293; the lead pass read hud/* and band/* | band-frame, band-motion, core-row, mission-layout (other ranges), board-model, panel/* (most), panel/pane/*, transcript/leadheader, outcome (partly), superseded; fallow was denied, so dead-code evidence is rg plus a reachability script |
| mod host and data | poll.ts 1-446, rest.ts, core-tick.ts, frame.ts, hooks.ts 44-535, usage.ts, hook-log.ts, history.ts, crew.ts, todos.ts, plus (critic) mux.ts, herdr.ts, snapshot.ts, core.ts, channels.ts, live.ts, orchestration.ts, handlers.ts, notify.ts, agents.ts, gates.ts, discipline.ts | atoms.ts 120-213; runstate, pulse, metrics, personas, idle-health read with long lines cut; input/routing.ts 60-218; transcript/placed.ts 44-135 | idle-health.ts 171-341; design/*, motion/*, sprites/*, input/intents.ts, routing.ts 1-59; atoms.ts 1-119; hooks.ts 1-43; datastate, lasttext, readinfo, root, tally |
| Skills, style, agents | | atlas-orchestrate/SKILL.md 1-156, laws-and-gates.md 1-99, subagent-kit.md 1-170, implementation-units.md 54-80, atlas-debug and atlas-refactor 1-53 (lines cut at 600), atlas-audit 1-70 (cut at 430); lead pass was frontmatter and grep | atlas-review, status, plan, testing (grep only); atlas-setup, ux-test, doctor bodies, frontend; other orchestrate references; subagent-kit 171-325 |
| Dashboard and status | | span reads and grep only (notes.md) | tui, control, dash_* not line-read |

Not merged: none of the listed inputs was left out. `raw/hooks-pretooluse.txt`, `raw/mux-crew.txt`, `raw/hooks-session-prompt-PARTIAL.txt`, `raw/todo-irc-herdr.txt`, `raw/mod-host-data-PARTIAL.txt` and `full-explorer-e762-*.txt` are copies of the full-* reports (checked with cmp or by matching the opening lines and sizes); `s1xx-report.txt` has the same size as `full-skills-b0a5.txt`. `board-explorer-7ff1.txt` (8 KB copy) was the only source for the mod host and data pass and ends at its Coverage and NEXT lines. `raw/dashboard-eval.txt` was ignored as directed.

## 8. Suggested fix order

Each batch touches one area. Verify each with the area's tests before moving on.

1. Telemetry ingest and DB (A-001 to A-007, A-041 to A-043, A-048). Fix `summarize_input` truncation first, then normalize agent_type, then the coverage function, indexes, prune tables and the sidechain check.
2. Stop gate and wt (A-011 to A-014, A-075 to A-077, A-071). Scope (q), keep the cwd in the rerun, one test-run predicate, clear the concession latch, lock findings.json, quarantine only on ValueError.
3. Tripwire and prompt hooks (A-015 to A-018, A-072, A-079, A-080). One threshold knob, one `knob_off()`, keep the scope file, no explorer slots, short-circuit after a deny.
4. Boot and session hooks (A-019, A-073, A-074, A-010, A-078). Line-based cut with the closing fence kept, detached probes, codex SessionEnd timeout, matcher alignment.
5. omp extension (A-036 to A-040, A-091 to A-095). Stop the 1 s and 100 ms loops, fix the recall gate and the hook cache, run PostToolUse for errors, cache knobs.
6. Mux, crew and git helper (A-031, A-032, A-062 to A-068, A-033, A-034, plus X-18 for a stated minimum Python). Judge STATUS, enforce the budget in `run-worker`, one `_git` wrapper with a timeout, signal handlers before Popen.
7. Board, irc, herdr and provider (A-054 to A-061, A-069, A-070, A-035). Probe outside locks, tri-state liveness, loopback check in the dashboard Ollama routes, refuse unsafe rsync targets.
8. Skills and output style (A-020 to A-027, A-081 to A-083). One worktree default, REPORT: text, tiers generated from frontmatter, TodoWrite fallback, nonexistent `debugger` agent, one copy of the contract.
9. mod view, host and data (A-028, A-029, A-030, A-084 to A-090). Fix the health chip and linger clock, then delete dead panel code (confirm with fallow first), memoize the HUD model, evict caches, key the NoteReader by channel.
10. Selffix, memory, security, curator, doctor and privacy decisions (A-008, A-009, A-044 to A-047, A-049 to A-053, A-096). Needs a decision on typesafe default, atlas-auto curator, and macOS sandbox for selffix verify.
