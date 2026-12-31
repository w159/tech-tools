#!/usr/bin/env python3
"""Dispatch tripwire: counts inline ops in the main session and curbs drift.

Two tiers, branched on the payload's hook_event_name:
  - PostToolUse (advisory): after an op lands, injects a STOP nag at threshold.
    This is the original behavior, unchanged.
  - PreToolUse (deny): before an op lands, and ONLY in orchestration-flagged
    sessions, DENIES the call when inline ops since the last dispatch reach the
    hard limit, when the op edits production target code inline, or when an
    atlas:* dispatch is malformed -- no code-nav TOOLS block, missing the
    bounding dispatch spec from subagent-kit.md (GOAL, DELIVERABLE, SUCCESS
    CRITERIA, OUT OF SCOPE, STOP CONDITIONS), or bundling several GOALs into a
    single subagent. The last two are what keep a dispatch small and bounded
    instead of one agent running for an hour.

One knob sets both inline-op tiers: ATLAS_TRIPWIRE_THRESHOLD (default 4) is the nudge, and the
hard deny is that value + 2 (default 6), so raising the knob raises the deny with it.

Fail-open: any error exits 0. Logs to the atlas observability DB.
Disable drift tiers with ATLAS_TRIPWIRE=off; ATLAS_TRIPWIRE_HARD=off disables
denies. In docs/ projects, native Grep/Glob are denied toward ctx_search/ctx_glob
only when lean-ctx is plausibly reachable -- the binary on PATH AND a lean-ctx MCP
server configured for the project (.mcp.json, project/`~` Claude settings) --
otherwise a one-time allow-nudge, so no session is stranded without a working
search. Read/Bash receive one allow-nudge per session.
"""

import contextlib
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import atlas_env  # noqa: E402
import atlas_loop  # noqa: E402
from pathlib import Path  # noqa: E402

from docs_drift import find_root  # noqa: E402


def __getattr__(name):
    # PEP 562: shutil, tempfile and atlas_hook_guard cost ~10ms of import on every
    # tool call and are needed only on rare branches, so they load on first use.
    # Module-attribute access (tests patch dt.shutil.which) still works.
    if name in ("shutil", "tempfile", "atlas_hook_guard"):
        import importlib

        mod = importlib.import_module(name)
        globals()[name] = mod
        return mod
    if name == "READ_ONLY_ROLES":
        # completion_gate_core costs 7-14 ms of import on every tool call; only the role checks need it.
        from completion_gate_core import READ_ONLY_ROLES

        globals()[name] = READ_ONLY_ROLES
        return READ_ONLY_ROLES
    raise AttributeError(name)


from tripwire_common import (CODEX_DISPATCH_TOOL, DISPATCH_TOOLS, LEAN_CTX_TOKENS, REQUIRED_SPEC_BLOCKS, RESOLVE_CMD, SPAWN_TEAM_CMD, _OWN_SCRIPTS, _PAYLOAD_CWD, _PAYLOAD_TUID, _SCOPE_LINE, _deny, _in_subagent, _is_uri_path, _lean_hits, _norm_agent, _read_json, _record_fault, _scope_matrix, _user_facing_scripts_dir, load_hint, on_pi)  # noqa: E402, F401
from tripwire_agent_naming import (AGENTS_DIR, AUTONAMES_RELPATH, AUTONAME_INFLIGHT_SECS, AUTONAME_MAX, BUILTIN_ROLE, DEFAULT_REPORT_LINE, OMP_AGENTS_DIR, SCRIPTS_DIR, _NAME_STOPWORDS, _PENDING_AUTONAME, _PENDING_REPORT, _PIN_TIER_DEFAULTS, _SAFE_AGENT_NAME, _autoname, _builtin_agent, _effort_override, _expands_pin, _frontmatter_list, _frontmatter_model, _frontmatter_value, _inherited_selector, _model_override, _name_base, _name_missing, _name_state, _omp_pinned_models, _pin_selectors, _record_agent_id, _reserve_name, _resolver_values, _tier_accepted, _tier_hint)  # noqa: E402, F401
from tripwire_dispatch_spec import _not_simple_note
from tripwire_dispatch_spec import (BURST_SECS, CLOSING_ROLES, SPEC_DENIES_RELPATH, _BLOCK_LABEL_RE, _CHEAP_MODEL, _CLAUSE_START, _LABEL_SUFFIX, _NEXT_LABEL_LINE_RE, _NUMBERED_RE, _PATHS_LINE, _PROTOCOL_CACHE, _PROTOCOL_FILE, _ROLE_CLASS, _SPEC_HINTS, _advisory, _block_body, _burst_note, _cheap_exploration, _close_dispatch, _default_scope, _dispatch_paths, _is_read_only_role, _is_working_role, _mark_team_launched, _mechanical_tier, _not_simple_note, _omp_harness, _route_brief, _run_key, _runner_steps_problem, _scope_gate, _scope_problem, _scope_suggestion, _simple_task, _spec_advisory_claimed, _spec_skeleton, _team_blocks, _team_note, _foreign_worker, _loop_refusal, _team_route, _unbounded_dispatch, _working_seats)  # noqa: E402, F401
from tripwire_shell_policy import (NATIVE_TOOLS_PATH, _ATLAS_OR_TEST_RE, _AWK_UNSAFE, _BOOKKEEPING_SCRIPTS, _CLAUSE_WORDS, _EXPLORATION_TOOL, _GH_API_WRITE_FLAGS, _GH_READ_ONLY, _GIT_WRITE_PREFIXES, _HARMLESS_REDIRECT, _INLINE_WRITE_RE, _INTEGRATION_GH, _INTEGRATION_GIT, _INTEGRATION_GIT_DISCARD, _MUX_TEAM_VERBS, _NEUTRAL_WORDS, _QUOTED_RE, _READ_ONLY_BINARIES, _READ_ONLY_GIT, _READ_ONLY_TOOLS, _RUN_OUTPUT_DIRS, _RUN_OUTPUT_READERS, _SCRATCH_REDIRECT, _SED_WRITE_CMD, _SEGMENT_SPLIT, _SHELL_OPS, _SHELL_SUBSTITUTION, _TOOL_WRITE_PREFIXES, _WRITE_TOKENS, _brief_heredoc_only, _every_part_approved, _exploration_deny, _exploration_rewrite, _exploration_segments, _gh_api_read_only, _inline_route, _integration_segment_ok, _is_bookkeeping_call, _is_exploration_shell, _is_integration_call, _is_read_only_bash, _has_inline_write, _is_read_only_call, _is_read_only_segment, _is_shell_tool, _is_wrapped_exempt, _native_tool_contract, _outside_project_only, _pure_python, _reads_run_output, _runs_atlas_or_tests, _targets_outside_root, _team_mux_verb, _unwrap_lean_ctx)  # noqa: E402, F401
from tripwire_payload import (_DEVICE_ARG_KEYS, _channel_dispatch, _device_args_overwrite, _emit_nudge, _inject_name, _is_deny, _merge_context, _merge_updated_input, _normalize_codex_dispatch)  # noqa: E402, F401


INLINE_TOOLS = {"Read", "Grep", "Glob", "Edit", "Write", "Bash", "Mcp"}
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
# lean-ctx MCP tools do the same work as native ones; matched by suffix so any server prefix counts.
_MCP_ALIASES = {
    "ctx_patch": "Edit",
    "ctx_shell": "Bash",
    "shell": "Bash",
    "ctx_read": "Read",
    "ctx_search": "Grep",
    "ctx_compose": "Grep",
}
# Sandboxed runs can write and cannot be proven read-only, so they count against the op limit under the
# pseudo-tool "Mcp"; _mcp_exempt lists what stays uncounted.
_MCP_COUNTED = frozenset(("ctx_execute", "ctx_batch_execute", "ctx_execute_file"))
# a pattern string, not a compiled regex: hook modules compile nothing at import (test_hook_perf); re caches it
_GIT_LINE = r"^\s*(?:cd\s+\S+\s*&&\s*)?git\s"


def _mcp_text(tinput):
    """The shell or code text an MCP call runs: ctx_shell `command`, ctx_execute `code`, ctx_batch `commands`."""
    parts = [tinput.get("command"), tinput.get("code")]
    cmds = tinput.get("commands")
    if isinstance(cmds, list):
        parts += [c.get("command") if isinstance(c, dict) else c for c in cmds]
    return "\n".join(p for p in parts if isinstance(p, str))


def _mcp_exempt(tinput):
    """True for an "Mcp" call that is not inline drift: it touches only docs/ or .atlas/, or runs atlas
    bookkeeping scripts, a test/lint runner (the final test run) or git."""
    import atlas_scope

    paths = _call_paths(tinput)
    if paths and all(_is_sanctioned_write_path(p) for p in paths):
        return True
    text = _mcp_text(tinput)
    if not text:
        return False
    lines = [ln for ln in text.splitlines() if ln.strip()]
    text = _unwrap_lean_ctx(text)
    wanted = bool(
        _ATLAS_OR_TEST_RE.search(text)
        or atlas_scope.is_verification_command(text)
        or (lines and all(re.match(_GIT_LINE, ln) for ln in lines))
    )
    # a test or git word exempts nothing beside it: shell is judged part by part, other code must only print
    if not wanted:
        return False
    if tinput.get("language") in (None, "shell", "bash", "sh"):
        return _every_part_approved(text)
    return tinput["language"] == "python" and _pure_python(text)


def _native_tool(tool, tinput):
    """The native tool an MCP call stands in for, else `tool`. A ctx_patch dry run writes nothing and a
    shell call without a command (a background job poll) runs nothing: both keep their own name.
    Lean-ctx lookups and shell calls take their native names, so read-only ones use the read limit; the
    _MCP_COUNTED tools become "Mcp", which counts against the op limit."""
    head, _, suffix = str(tool or "").rpartition("__")
    if head and suffix in _MCP_COUNTED:
        return "Mcp"
    alias = _MCP_ALIASES.get(suffix) if head else None
    if alias == "Bash" and not isinstance(tinput.get("command"), str):
        return tool
    if alias == "Edit" and tinput.get("dry_run") is True:
        return tool
    return alias or tool


def _call_paths(tinput):
    """Every path a call names: the native path argument plus ctx_patch's per-op `ops[].path`."""
    ops = tinput.get("ops")
    found = [tinput.get("file_path") or tinput.get("path") or tinput.get("notebook_path")]
    found += [op.get("path") for op in ops if isinstance(op, dict)] if isinstance(ops, list) else []
    return [p for p in found if isinstance(p, str) and p]
# PreToolUse deny tier: the Nth UNSANCTIONED inline op with no intervening dispatch
# is denied. 6 prior ops means this call is the 7th -> deny. Sanctioned writes (the
# orchestrator's own docs/ and .atlas/ edits, which the completion gate requires at
# closeout) are excluded from the count, which is what makes a tighter limit safe.
# One knob drives both tiers: the nudge fires at ATLAS_TRIPWIRE_THRESHOLD (default 4) and the deny
# at that value + DENY_MARGIN (default 6). DENY_THRESHOLD is the default-knob value only; the live
# limit is _deny_threshold().
DENY_MARGIN = 2
DENY_THRESHOLD = 4 + DENY_MARGIN
# Skills whose invocation means the session IS an atlas orchestration run.
# Deliberately excludes advisory/config skills (atlas-setup)
# and narrow single-purpose skills (atlas-prompt, atlas-readme,
# atlas-handoff)
# so casual sessions never trip the completion gate.
ORCH_SKILLS = {
    "atlas-orchestrate",
    "atlas-audit",
    "atlas-ux-test",
    "atlas-debug",
    "atlas-refactor",
    "atlas-harden",
    "atlas-frontend",
}


FINDINGS_RELPATH = (".atlas", ".run", "findings.json")
VERIFIER_WATCH_RELPATH = (".atlas", ".run", "verifier_watch.json")


def _is_verifier(subagent_type):
    return "verifier" in str(subagent_type or "").lower()


def _findings_count(root):
    """Number of entries in findings.json. -1 when the count is unknowable, which
    suppresses the check rather than warning on a guess."""
    if root is None:
        return -1
    try:
        data = json.loads(root.joinpath(*FINDINGS_RELPATH).read_text(encoding="utf-8"))
    except Exception:
        return 0  # missing/corrupt reads as empty: a verdict written now still counts
    items = data if isinstance(data, list) else data.get("findings", [])
    return len(items) if isinstance(items, list) else 0


def _watch_path(root):
    return root.joinpath(*VERIFIER_WATCH_RELPATH)


def _verifier_slot(tinput):
    """The watch slot for one verifier dispatch: subagent type + sibling name
    (the named-dispatch identity). Parallel verifiers in one session each get
    their own slot instead of sharing a baseline (friction F5)."""
    return "{}|{}".format(
        _norm_agent(tinput.get("subagent_type")),
        str(tinput.get("name") or tinput.get("description") or ""),
    )


def _stash_findings_count(root, session, slot):
    """PreToolUse side of the verifier-verdict check: remember how many findings
    existed before THIS verifier ran, in its own slot, so N verifiers dispatched
    in parallel keep separate baselines. Slots are merged across concurrent
    stashes; a different session's state is discarded."""
    if root is None:
        return
    try:
        path = _watch_path(root)
        path.parent.mkdir(parents=True, exist_ok=True)
        state = {}
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and loaded.get("session_id") == session:
                state = loaded
        except Exception:
            state = {}
        counts = state.get("counts")
        if not isinstance(counts, dict):
            counts = {}
        counts[slot] = _findings_count(root)
        path.write_text(
            json.dumps({"session_id": session, "counts": counts}),
            encoding="utf-8",
        )
    except Exception as exc:  # fail open (no baseline: verdict check stays silent) but leave a trace
        _record_fault(exc, hook="dispatch_tripwire.verifier_baseline")


def _verdict_missing(root, session, slot):
    """PostToolUse side: True when a verifier returned and findings.json did not grow."""
    if root is None:
        return False
    try:
        state = json.loads(_watch_path(root).read_text(encoding="utf-8"))
    except Exception:
        return False  # no baseline -> cannot judge -> stay silent
    if not isinstance(state, dict) or state.get("session_id") != session:
        return False
    counts = state.get("counts")
    if not isinstance(counts, dict):
        # Legacy single-slot shape: treat it as this verifier's baseline.
        counts = {"": state.get("count")}
    before = counts.get(slot)
    if not isinstance(before, int):
        return False
    return _findings_count(root) <= before


def _record_analytics(key: str) -> None:
    """Anonymous counter (validated by atlas_analytics): counts only, never prompt text, paths or names.
    Same pattern as the completion gate's gate.<letter>.block; a broken client never changes a verdict."""
    try:
        import atlas_analytics

        atlas_analytics.record(key)
    except Exception as exc:
        _record_fault(exc, hook="dispatch_tripwire.analytics")


def _deny_nested_dispatch(tool):
    """A subagent that dispatches its own subagent forks the work out of the
    orchestrator's view: the nested agent's dispatch is never counted, its
    verdict never reaches findings.json, and its context is invisible to the
    session that owns the task. Subagents execute; only the orchestrator
    delegates. Unconditional -- not gated on the run being flagged
    orchestrating, because a subagent session never is."""
    _record_analytics("dispatch.deny." + "nested")
    _deny(
        "DENY - a subagent must never dispatch another subagent. You are running "
        "inside a dispatched agent; nesting hides the work from the orchestrator "
        "that owns this task (its dispatch is uncounted, its verdict never reaches "
        "findings.json, its context is unreachable). Do the work yourself with the "
        "tools you have. If it genuinely needs another role, stop and say so in your "
        "final report -- name the role and the exact task -- and let the orchestrator "
        f"dispatch it. ({tool})"
    )


def _threshold():
    try:
        return int(os.environ.get("ATLAS_TRIPWIRE_THRESHOLD", "4"))
    except ValueError:
        return 4


def _deny_threshold():
    """Hard-deny limit: the nudge threshold plus DENY_MARGIN, so ATLAS_TRIPWIRE_THRESHOLD moves both tiers."""
    return _threshold() + DENY_MARGIN


_PENDING_SCOPE_NOTE = [""]  # set by the dispatch branch, printed by main() only if the dispatch runs


def _read_limit():
    """Read-only inline calls allowed since the last dispatch (ATLAS_INLINE_READ_LIMIT, default 12; 0 disables)."""
    try:
        return int(os.environ.get("ATLAS_INLINE_READ_LIMIT", "12"))
    except ValueError:
        return 12


_SINCE_DISPATCH = "id>(SELECT COALESCE(MAX(id),0) FROM events WHERE run_id=? AND is_inline_op=0)"


def _script_marks(conn, run_id, mark):
    return conn.execute(
        f"SELECT COUNT(*) FROM events WHERE run_id=? AND tool=? AND {_SINCE_DISPATCH}", (run_id, mark, run_id)
    ).fetchone()[0]


def _mark_script_call(conn, run_id, kind, script):
    """Tag one logged call of a codemode script: its first of a kind counts, each later one is an `extra`
    the limits subtract. One statement, so a script's parallel calls cannot both be first."""
    first = f"script:{kind}:{script}"
    conn.execute(
        "INSERT INTO events(run_id,ts,tool,context) SELECT ?,strftime('%s','now'),CASE WHEN EXISTS("
        f"SELECT 1 FROM events WHERE run_id=? AND tool=? AND {_SINCE_DISPATCH}) THEN ? ELSE ? END,'script'",
        (run_id, run_id, first, run_id, f"script.extra:{kind}", first),
    )
    conn.commit()


def _explorer_route():
    """The one-seat explorer command a denied lookup is sent to."""
    cmd = SPAWN_TEAM_CMD.replace("--class C --effort E", "--role explorer --effort low").replace(
        '--paths a,b --task "..."', "--task-file F"
    )
    return f"spawn an explorer seat for the lookup: {cmd} (task file under .atlas/.run/briefs/)"


def _run_has_edit(conn, run_id, tool, tinput):
    """True when the denied call, or a counted op since the last dispatch, edits or writes."""
    if tool in EDIT_TOOLS:
        return True
    command = tinput.get("command") if tool == "Bash" else None
    if isinstance(command, str) and _has_inline_write(command):
        return True
    marks = ",".join("?" * len(EDIT_TOOLS))
    try:
        return bool(
            conn.execute(
                f"SELECT 1 FROM events WHERE run_id=? AND tool IN ({marks}) AND id>(SELECT COALESCE"
                "(MAX(id),0) FROM events WHERE run_id=? AND is_inline_op=0)",
                (run_id, *EDIT_TOOLS, run_id),
            ).fetchone()
        )
    except Exception as exc:  # only the wording depends on this
        _record_fault(exc)
        return True


def _read_uncounted(tool, tinput):
    """True for a read-only call that never counts: it touches only docs/ or .atlas/ (which includes worker
    reports), or is a git, atlas script or test/gate command."""
    import atlas_scope

    paths = _call_paths(tinput)
    if paths and all(_is_sanctioned_write_path(p) for p in paths):
        return True
    command = tinput.get("command") if tool == "Bash" else None
    if not isinstance(command, str):
        return False
    text = _unwrap_lean_ctx(command)
    lines = [ln for ln in text.splitlines() if ln.strip()]
    # ponytail: any docs/ or .atlas/ token exempts the command; per-argument path checks if abused
    return bool(
        _reads_run_output(command)
        or _runs_atlas_or_tests(tool, tinput)
        or (atlas_scope.is_verification_command(text) and _every_part_approved(text))
        or (lines and all(re.match(_GIT_LINE, ln) for ln in lines))
        or any(_is_sanctioned_write_path(t) for t in text.split())
    )


def _is_orchestration_path(path, cwd=None):
    """True when `path` is not target code: unknown, a URI, docs/.atlas/.md, scratch, or
    outside the project root. One definition, atlas_scope.is_target_code, shared with the
    completion gate's (m) predicate and delegation_prewarn."""
    if not path:
        return True  # unknown path -> do not punish
    # IRC messages and xd:// device calls arrive as a Write whose "path" is a
    # URI. That is a message, not a file: never target code, never an inline edit.
    if _is_uri_path(path):
        return True
    # A leading ~ / $HOME is the home dir, never a cwd-relative directory.
    path = re.sub(
        r"^\$\{?HOME\}?(?=$|[\\/])",
        lambda _m: os.path.expanduser("~"),
        os.path.expanduser(path),
    )
    import atlas_scope

    return not atlas_scope.is_target_code(path, cwd)


def _is_brief_or_scratch(path):
    """A dispatch brief under .atlas/.run/briefs/ or a session scratchpad file."""
    norm = str(path).replace("\\", "/")
    return (
        norm.startswith(".atlas/.run/briefs/")
        or "/.atlas/.run/briefs/" in norm
        or _is_scratch_path(norm)
    )


def _is_sanctioned_write_path(path):
    """docs/, .atlas/ or a URI: exactly what atlas_db.unsanctioned_inline_ops_since_last_dispatch
    excludes from the count. Deliberately narrower than _is_orchestration_path (which also
    passes .md files and out-of-root paths that ARE counted), so the deny matches the count."""
    norm = str(path).replace("\\", "/")
    return (
        _is_uri_path(norm)
        or norm.startswith(("docs/", ".atlas/"))
        or "/docs/" in norm
        or "/.atlas/" in norm
    )


def _is_scratch_path(path):
    """Session scratch space (the Claude Code scratchpad, /tmp, TMPDIR) is not target code;
    denying or counting writes there wastes turns. Shared: atlas_scope.is_scratch_path."""
    import atlas_scope

    return atlas_scope.is_scratch_path(path)


# D11: roles whose agent definition disallows Write/Edit (agents/explorer.md, agents/db-prober.md). They
# are "working" for the delegation mandate (completion_gate_core counts them as delegated work) but not for
# the team deny: the deny exists so editing subagents run as a tmux team with isolated files, and a
# read-only role cannot edit, cannot conflict with a teammate, and is the cheapest lookup there is. Denying
# a lone `SCOPE: audit/*` explorer forced a tmux team for a grep. verifier is already in CLOSING_ROLES.
# READ_ONLY_ROLES (one definition, shared with the Stop gate) is imported lazily: see __getattr__.


def _lean_ctx_reachable(root=None):
    """True when the lean-ctx tools can actually be loaded: the binary is on PATH AND an MCP server
    for it is configured for this project (the detection the native-tool policy uses). The omp
    bridge always has its bash tool commands. Demanding a tool that is not installed only denies the
    dispatch for something nobody can comply with."""
    if os.environ.get("ATLAS_TOOLKIT_LOAD") == "omp":
        return True
    import shutil

    try:
        if not shutil.which("lean-ctx"):
            return False
        base = Path(root) if root else None
        if base is None:
            cwd = Path(_PAYLOAD_CWD[0] or os.getcwd())
            base = find_root(cwd) or cwd
        return _lean_ctx_loadable(base)
    except Exception as exc:  # fail open (nothing demanded) but leave a trace
        _record_fault(exc, hook="dispatch_tripwire.lean_ctx_probe")
    return False


def _lean_ctx_loadable_keys(base) -> list:
    """Server keys that look like lean-ctx, DEFINED (an mcpServers entry) and not disabled for this project,
    in the documented precedence: <project>/.mcp.json; <project>/.claude/settings*.json; ~/.claude.json
    (top-level, then projects[<root>]); ~/.claude/settings.json. An enabledMcpjsonServers name only approves
    a server some .mcp.json defines; a name with no definition, or one in a disabled list, can never load,
    so it is not a key. The hook sees only these files: a server a plugin provides or an --mcp-config file
    adds is invisible here (so it counts as not loadable, which fails toward allowing native tools).
    Raises on unreadable config: the callers decide how to fail. Pi reads its own mcp.json files, nothing of Claude's."""
    if os.environ.get("ATLAS_HARNESS") == "pi":
        import tool_routing

        return _lean_hits(tool_routing.pi_servers(str(base)))
    home = Path.home()
    defined: list = []
    disabled: set = set()
    mcp = _read_json(base / ".mcp.json") or {}
    defined += _lean_hits(mcp.get("mcpServers"))
    project_settings = sorted((base / ".claude").glob("settings*.json"))
    for path in project_settings + [home / ".claude" / "settings.json"]:
        data = _read_json(path) or {}
        if isinstance(data.get("disabledMcpjsonServers"), list):
            disabled.update(str(n) for n in data["disabledMcpjsonServers"])
    for path in project_settings:
        defined += _lean_hits((_read_json(path) or {}).get("mcpServers"))
    claude_json = _read_json(home / ".claude.json") or {}
    defined += _lean_hits(claude_json.get("mcpServers"))
    projects = claude_json.get("projects")
    project = projects.get(str(base)) if isinstance(projects, dict) else None
    if isinstance(project, dict):
        defined += _lean_hits(project.get("mcpServers"))
        if isinstance(project.get("disabledMcpServers"), list):
            disabled.update(str(n) for n in project["disabledMcpServers"])
    defined += _lean_hits((_read_json(home / ".claude" / "settings.json") or {}).get("mcpServers"))
    return [key for key in defined if key not in disabled]


def _lean_ctx_loadable(base) -> bool:
    """True when a lean-ctx server is defined and not disabled for this project. The one decision both the
    native Grep/Glob/Bash deny policy (_lean_ctx_server_key) and the toolkit gate use, so a session is never
    denied native search while lean-ctx cannot load. Raises on unreadable config."""
    return bool(_lean_ctx_loadable_keys(base))


def _plugin_enabled(fragment):
    """True when ~/.claude/settings.json enabledPlugins has a truthy entry whose key contains `fragment` (Pi: its own config)."""
    if os.environ.get("ATLAS_HARNESS") == "pi":
        import tool_routing

        return tool_routing.plugin_enabled(fragment, _PAYLOAD_CWD[0] or os.getcwd())
    with contextlib.suppress(Exception):
        data = _read_json(Path.home() / ".claude" / "settings.json") or {}
        plugins = data.get("enabledPlugins")
        if isinstance(plugins, dict):
            return any(fragment in str(k) and v for k, v in plugins.items())
    return False


def _toolkit_gap(tinput, root=None):
    """An atlas:* dispatch whose prompt never orders real code-nav tools.

    Measured: 3 of 12 recorded subagent runs got no TOOLS block and made 0 MCP calls,
    reading the repo through Bash grep/cat instead. Requiring ToolSearch alone was not
    enough when the batch omitted lean-ctx; require both the load step and a
    named code-nav tool (lean-ctx, ctx_search, ctx_read, ctx_compose) so agents cannot
    "ToolSearch" a decoy and still grep.
    """
    agent = _norm_agent(tinput.get("subagent_type"))
    if not agent.startswith("atlas:"):
        return None  # forks inherit the parent's loaded tools; non-atlas agents opt out
    if not _lean_ctx_reachable(root):
        return None  # lean-ctx is not installed/configured: nothing to demand
    # Docs-only roles still benefit from lean-ctx; keep the bar for all atlas:*.
    # The tools must be named inside a line-anchored TOOLS: block: the words "ToolSearch" and "lean-ctx" in prose
    # (or in a decoy sentence) are not an instruction the subagent can follow.
    prompt = _block_body(str(tinput.get("prompt") or ""), ("TOOLS:",)) or ""
    low = prompt.lower()
    # ATLAS_TOOLKIT_LOAD=omp is set only by the omp hook bridge: omp has no ToolSearch (tools are bash tool commands),
    # so the load step cannot be asked of it; nor of Pi, where the worker's tools are given to it. The named-navigation-tool requirement below still applies.
    has_load = (
        "ToolSearch" in prompt
        or "toolsearch" in low
        or os.environ.get("ATLAS_TOOLKIT_LOAD") == "omp"
        or on_pi()
    )
    has_nav = (
        "lean-ctx" in low
        or "lean_ctx" in low
        # Any ctx_* tool mention or (legacy omp) xd:// device path routes the subagent to
        # real tools: the whitelist used to need a code edit per new device
        # name, and every such miss was a denied round-trip (friction F12).
        # Keep the deny only when the TOOLS block is empty.
        or "xd://" in low
        or any(tok.startswith("ctx_") for tok in re.split(r"[^a-z0-9_]+", low))
    )
    if has_load and has_nav:
        return None
    return agent


_PI_TOOLS = "TOOLS: lean-ctx (ctx_compose, ctx_search, ctx_read); context-mode ctx_execute for noisy output."


def _toolkit_gap_reason(tool, gap):
    """Deny text for a dispatch missing its code-nav TOOLS block.

    Claude wording asks for a batched ToolSearch. ATLAS_TOOLKIT_LOAD=omp (set only by the omp bridge) means the
    caller has no ToolSearch, so it is told the one-line block it can actually write instead."""
    if os.environ.get("ATLAS_TOOLKIT_LOAD") == "omp":
        return (
            f"DENY - this {tool} dispatch is missing the code-nav TOOLS block. Add one line to the task, "
            "e.g. `TOOLS: use lean-ctx via its bash tool commands (run mcp__lean_ctx_ctx_search -j '<JSON>', "
            "_ctx_read, _ctx_glob); noisy output via context-mode ctx_execute`. "
            f"Without it {gap} greps the tree."
        )
    if on_pi():
        return (
            f"DENY - this {tool} dispatch is missing the code-nav TOOLS block. Add one line to the task, "
            f"e.g. `{_PI_TOOLS}`. Without it {gap} greps the tree."
        )
    return (
        f"DENY - this {tool} dispatch is missing the code-nav TOOLS block. "
        "Paste subagent-kit.md / tool-routing.md: one batched ToolSearch that "
        "includes lean-ctx (ctx_compose/ctx_search/ctx_read), plus "
        "context-mode for noisy output. The subagent must run that before "
        "Read/Grep/Bash, never Bash grep. Write exactly this line in the task: "
        "`TOOLS: ToolSearch lean-ctx (ctx_compose, ctx_search, ctx_read); context-mode for noisy output.` "
        "(Where lean-ctx is not loadable the gate does not ask for it; a `TOOLS: Grep, Glob, Read` line is enough.) "
        f"Without it {gap} greps the tree."
    )


def _role_block(agent, root=None):
    """Ready-to-paste dispatch for `agent` (an atlas:* role): the call line plus
    every block the gate checks (TOOLS, the six spec blocks, STEPS for the runner)."""
    role = agent.split(":", 1)[-1]
    if os.environ.get("ATLAS_TOOLKIT_LOAD") == "omp":
        tools = (
            "TOOLS: use lean-ctx via its bash tool commands (run mcp__lean_ctx_ctx_search -j '<JSON>', "
            "_ctx_read, _ctx_glob); noisy output via context-mode ctx_execute"
        )
    elif not _lean_ctx_reachable(root):
        tools = None  # lean-ctx is not installed here: do not paste a TOOLS line that cannot be followed
    elif on_pi():
        tools = _PI_TOOLS
    else:
        tools = (
            "TOOLS: one batched ToolSearch select of lean-ctx (ctx_compose, ctx_search, ctx_read), "
            "plus context-mode "
            "ctx_execute for noisy output, before any Read/Grep/Bash"
        )
    call = (
        f'task(agent="{role}", name="<Slice{role.title()}>", task='  # omp: bare role, `task` not `prompt`
        if os.environ.get("ATLAS_TOOLKIT_LOAD") == "omp"
        else f'atlas_agent(agent="{role}", name="<slice>-{role}", task='
        if on_pi()
        else f'Agent(subagent_type="{agent}", name="<slice>-{role}", description="<3-5 words>", prompt='
    )
    lines = [call] + ([tools] if tools else [])
    if not atlas_loop.team_mode() and atlas_loop.folded(role):
        lines.append("WHY: <parallel, context, check or asked>")
    lines.append(_spec_skeleton([b[0] for b in REQUIRED_SPEC_BLOCKS]))
    if role == _mechanical_tier()[0]:
        lines.append(
            f"STEPS: 1. <exact step> 2. <exact step> (numbered, at most {_mechanical_tier()[1]})"
        )
    lines.append(")")
    return "\n".join(lines)


def _dispatch_attribution(tinput, session_model=""):
    """Who a dispatch is for: agent, sibling name and the model it would run on
    (an explicit per-call `model`, else the definition's pin, else the parent's)."""
    agent = _norm_agent(tinput.get("subagent_type"))
    given = str(tinput.get("model") or "").strip()
    pinned = (
        _frontmatter_model(agent[len("atlas:") :]) if agent.startswith("atlas:") else ""
    )
    return {
        "agent": agent,
        "name": str(tinput.get("name") or "").strip(),
        "model": given or pinned or str(session_model or ""),
    }


def _record_dispatch_deny(
    conn, atlas_db, session, tool, tinput, code, session_model="", armed=None
):
    """One friction row per dispatch deny (`dispatch_denied:<code>`) carrying the agent, sibling name
    and model, so a deny rate can be broken down per worker and per tier. Fail-open with a fault row.
    The same deny is also one anonymous counter per code (dispatch.deny.<code>), so denial frequency is
    measurable across installs."""
    _record_analytics("dispatch.deny." + code)
    try:
        who: dict = dict(_dispatch_attribution(tinput or {}, session_model), tool=tool)
        if armed is not None:
            who["armed"] = bool(armed)  # an unarmed deny is the pre-first-dispatch team route
        atlas_db.record_friction(
            conn,
            session,
            "dispatch_denied:" + code,
            snippet=json.dumps(who),
            role=who["agent"] or None,
            tool_name=tool or None,
        )
    except Exception as exc:
        _record_fault(exc)


def _pre_tool_use(
    conn,
    atlas_db,
    tool,
    session,
    path,
    tinput=None,
    session_model="",
    root=None,
    cwd=None,
    script=None,
):
    """Deny tier: fires before the op lands, orchestration-flagged sessions only."""
    # The deny tier is independently kill-switchable; the advisory tier persists.
    if atlas_env.knob_off("ATLAS_TRIPWIRE_HARD"):
        return
    # The first Stop finalizes the run and nothing reopens it, so keying on an
    # OPEN run turned the deny tier off for every later turn. Use the latest
    # run, the same row is_orchestrating() and dispatch logging already read.
    run_id = atlas_db.current_or_last_run_id(conn, session)
    if run_id is None:
        return  # session never had a run -> nothing to gate
    if _is_worker():
        return  # a headless worker is a leaf: its lead owns delegation

    armed = atlas_db.is_orchestrating(conn, session)

    def deny(code, reason):
        _deny(reason)
        _record_dispatch_deny(
            conn, atlas_db, session, tool, tinput, code, session_model, armed
        )

    # One main loop: work the main agent can do itself is not dispatched without a stated reason.
    loop_text = _loop_refusal(tinput or {}) if tool in DISPATCH_TOOLS else ""
    if loop_text:
        deny("loop", loop_text)
        return
    if not armed:
        # The session is armed only on the PostToolUse of its first atlas: dispatch, so that first working
        # dispatch used to run in-process while every later one was routed. An atlas: dispatch is itself
        # proof of orchestration: run the team check for it now. Nothing else is gated earlier than before.
        if tool in DISPATCH_TOOLS:
            _team_route(deny, tinput or {}, root, session, _run_key(conn, run_id), cwd)
        return  # non-orchestration sessions are otherwise NEVER denied anything
    if tool in DISPATCH_TOOLS:
        tinput, _PENDING_SCOPE_NOTE[0] = _default_scope(tinput or {})
        unnamed = _name_missing(tinput or {})
        # (c00) Built-in agent types bypass Atlas's roles, models and guardrails.
        stock = _builtin_agent(tinput or {})
        if stock is not None:
            role = BUILTIN_ROLE[stock]
            deny(
                "builtin_agent",
                "DENY - this {} dispatch uses the built-in agent '{}'.\n"
                "-> Re-dispatch with the atlas role, pasting:\n{}".format(
                    tool, stock or "(default general-purpose)", _role_block(role, root)
                ),
            )
            return
        # (c00b) A user-level agent type runs under no atlas guard: route it before the atlas-role checks.
        if _foreign_worker((tinput or {}).get("subagent_type")) and _team_route(
            deny, tinput or {}, root, session, _run_key(conn, run_id), cwd
        ):
            return
        # (c0) A dispatch with no sibling name never joins the colony: without
        # a name it is absent from the sibling roster (no SendMessage in, no
        # addressed board notes) and its report is unattributable.
        if unnamed:
            if not atlas_env.knob_off("ATLAS_AUTONAME"):
                # Injected, not denied: main() names the dispatch if every later
                # check passes (a denied dispatch never runs, so never needs one).
                _PENDING_AUTONAME[0] = unnamed
            else:
                deny(
                    "name",
                    f"DENY - this {tool} dispatch to {unnamed} carries no `name`. Named dispatches "
                    "are the colony: only a named sibling appears on the sibling roster "
                    "and can SendMessage the others, its report stays attributable, and "
                    "board notes can be addressed to it. ATLAS_AUTONAME=off is set, so this hook will "
                    "not name it for you. Either re-issue the same call with the `name` field of "
                    "the Agent tool input set (tool_input.name, which this hook reads; not prompt text): "
                    "name: <role>-<slice> (e.g. auth-explorer), or unset ATLAS_AUTONAME (default on) "
                    f"and the hook names an unnamed dispatch itself. Ready-to-paste call:\n{_role_block(unnamed, root)}",
                )
                return
        # (c1) A per-call model override drifts the colony's cost/runtime tier.
        override = _model_override(tinput or {}, session_model)
        if override:
            over_agent, declared, given = override
            deny(
                "model_override",
                f"DENY - this {tool} dispatch to {over_agent} overrides model with '{given}'. The agent "
                f"definition pins model: {declared}; per-role models are the colony's "
                "cost/runtime contract and a per-call override drifts it quietly. "
                "Drop the `model` param and re-dispatch. Wrong tier for the job? "
                "Fix the definition, not the dispatch."
                + _tier_hint(tinput or {}, over_agent[len("atlas:") :]),
            )
            return
        eff = _effort_override(tinput or {})
        if eff:
            e_agent, e_declared, e_given = eff
            deny(
                "effort_override",
                f"DENY - this {tool} dispatch to {e_agent} sets effort '{e_given}'; the definition pins "
                f"effort: {e_declared}. Drop the `effort` param, or pass the value the resolver emits "
                "for your SCOPE line if it is in the role's effort_allow."
                + _tier_hint(tinput or {}, e_agent[len("atlas:") :]),
            )
            return
        # (c) A dispatch that never names the toolset gets a subagent that greps.
        # Toolkit, scope and spec problems are reported TOGETHER in one deny: they used to surface one per
        # re-dispatch (toolkit, then scope, then spec - 3-4 denied round-trips for one bad brief).
        gap = _toolkit_gap(tinput or {}, root)
        unbounded = _unbounded_dispatch(tinput or {})
        if (
            unbounded
            and unbounded[1] == ["REPORT:"]
            and unbounded[2] <= 1
            and not atlas_env.knob_off("ATLAS_AUTONAME")
        ):
            # Only the REPORT: line is absent: main() injects it, so a parallel
            # batch is never split by a one-shot advisory/deny on one call.
            _PENDING_REPORT[0] = True
            unbounded = None
        if unbounded and unbounded[2] > 1:
            deny(
                "multi_goal",
                f"DENY - this {tool} dispatch carries {unbounded[2]} GOAL: blocks.\n"
                f"-> Re-dispatch as {unbounded[2]} calls in one message, each with its own GOAL:, "
                "DELIVERABLE: and SUCCESS CRITERIA:.",
            )
            return
        scope_problem = (
            _scope_problem(tinput or {})
            if (gap or unbounded)
            and not atlas_env.knob_off("ATLAS_SCOPE_GATE")
            else ""
        )
        # SCOPE and toolkit have no first-offense grace; they are checked before the claim so the
        # one-time spec advisory stays unspent for the retry.
        advisory = (
            bool(unbounded)
            and not gap
            and not scope_problem
            and _spec_advisory_claimed(root, session)
        )
        if advisory and unbounded:
            # The one-time spec advisory lets this dispatch through: route it to a team first if it must.
            if _team_route(deny, tinput or {}, root, session, _run_key(conn, run_id), cwd):
                return
            # F11: the first spec offense per session is taught, not denied - the deny-then-rewrite
            # round-trip is the expensive enforcement point. The second offense denies.
            _advisory(
                "[atlas] ADVISORY - first unbounded-dispatch offense this "
                "session, so this dispatch proceeds, but the next one is "
                "denied. Missing {}. Add exactly:\n{}\nEach block is a "
                "line-start `LABEL: text`.".format(
                    ", ".join(unbounded[1]), _spec_skeleton(unbounded[1])
                )
            )
            return
        problems = []  # (code, text): the first code is the one friction row
        if gap:
            problems.append(("toolkit", _toolkit_gap_reason(tool, gap)))
        if scope_problem:
            problems.append(("scope", scope_problem))
        if unbounded:
            problems.append(
                (
                    "spec",
                    "DENY - this {} dispatch to {} is unbounded: missing {}.\n"
                    "-> Re-dispatch with these line-start labels added:\n{}".format(
                        tool,
                        unbounded[0],
                        ", ".join(unbounded[1]),
                        _spec_skeleton(unbounded[1]),
                    ),
                )
            )
        if problems:
            # One friction row (the first code) but every distinct code is counted once, or the
            # counter under-reports the toolkit/scope problems that rode along with a spec deny.
            for extra_code in dict.fromkeys(c for c, _ in problems[1:]):
                if extra_code != problems[0][0]:
                    _record_analytics("dispatch.deny." + extra_code)
            text = problems[0][1] + "".join(
                "\nALSO - " + t.removeprefix("DENY - ") for _, t in problems[1:]
            )
            if gap:
                text += "\nPaste:\n" + _role_block(gap, root)
            deny(problems[0][0], text)
            return
        steps_problem = _runner_steps_problem(tinput or {})
        if steps_problem:
            deny(
                "steps",
                steps_problem
                + "\nPaste:\n"
                + _role_block(str((tinput or {}).get("subagent_type")), root),
            )
        else:
            _scope_gate(deny, tinput or {}, root, session, _run_key(conn, run_id), cwd)
        return
    if not atlas_loop.team_mode():
        return  # the main agent edits, runs and reads as much as the task needs; context size is advised after the call
    # (b) Editing production target code inline is the sharpest violation.
    # A simple task (one seat or effort low, no team this run) is the lead's own work: no inline deny.
    if (
        tool in EDIT_TOOLS
        and not _is_orchestration_path(path, cwd)
        and not _simple_task(conn, root, session, run_id, _call_paths(tinput or {}))
    ):
        _deny(
            f"DENY - inline {tool} of {path}: target code is edited by a dispatched agent in this run.\n"
            f"{_not_simple_note(conn, root, session, run_id)}\n"
            f"-> {_inline_route('edit')}"
        )
        return
    # (a) Too many inline ops with no intervening dispatch. Read-only investigation
    # (Read/Grep/Glob, exploration-only or read-only-git Bash) has its own, looser limit
    # (_read_limit) and never touches the edit count below.
    if (
        (tool == "Mcp" and _mcp_exempt(tinput or {}))
        or _team_mux_verb(tool, tinput)
        or _runs_atlas_or_tests(tool, tinput)
    ):
        # A team launch/wait/reap is the dispatch path itself, and atlas bookkeeping
        # (_is_bookkeeping_call: todo/finding/resolve) is what the gates demand: never inline drift.
        return
    # Before the integration check: a read-only command also passes _is_integration_call.
    if _is_read_only_call(tool, tinput or {}):
        limit = _read_limit()
        if limit > 0 and not _read_uncounted(tool, tinput or {}) and not (
            script and _script_marks(conn, run_id, f"script:read:{script}")  # this script already counted
        ):
            try:
                reads = atlas_db.read_ops_since_last_dispatch(conn, run_id)
                reads -= _script_marks(conn, run_id, "script.extra:read")
            except Exception as exc:  # fail open, same as the edit count below
                _record_fault(exc)
                return
            # a simple resolved task with no team this run is the lead's own work (same rule as the count below)
            if reads >= limit and not _simple_task(conn, root, session, run_id):
                _deny(
                    f"DENY - {reads} read-only ops since your last dispatch.\n-> {_explorer_route()}"
                )
        return
    if _is_integration_call(tool, tinput):
        return  # the lead's merge/commit/push plumbing
    if (
        tool in EDIT_TOOLS
        and path
        and (_is_brief_or_scratch(path) or _is_sanctioned_write_path(path))
    ):
        return  # uncounted writes (see atlas_db.unsanctioned_inline_ops_since_last_dispatch) are never denied for the count
    # Fail OPEN on DB error: a transient SQLite error (lock, contention) is
    # infrastructure, not policy, so the query retries once and then allows the op
    # and records a fault (a deny would block the orchestrator's own work for a
    # hiccup it cannot fix).
    if script and _script_marks(conn, run_id, f"script:op:{script}"):
        return  # this script already counted
    count = last_exc = None
    for _attempt in (1, 2):
        try:
            count = atlas_db.unsanctioned_inline_ops_since_last_dispatch(conn, run_id)
            count -= _script_marks(conn, run_id, "script.extra:op")
            break
        except Exception as exc:
            count = None
            last_exc = exc
    if count is None:
        _record_fault(last_exc)
        return
    # Not lifted for a simple task: a --role team is one seat by default, so that exemption would end the limit.
    if count >= _deny_threshold() and not _simple_task(conn, root, session, run_id):
        _deny(
            f"DENY - {count} inline ops since your last dispatch.\n-> "
            + (_inline_route("count") if _run_has_edit(conn, run_id, tool, tinput or {}) else _explorer_route())
        )


CONTEXT_AT_DEFAULT = 120000
_CONTEXT_NOTED = "atlas:context-note"  # events marker: this run was told its context is large


def _context_at():
    """ATLAS_LOOP_CONTEXT_AT: context size in tokens that earns one note per run (default 120000; 0 disables)."""
    try:
        return int(os.environ.get("ATLAS_LOOP_CONTEXT_AT", CONTEXT_AT_DEFAULT))
    except ValueError:
        return CONTEXT_AT_DEFAULT


def _context_tokens(transcript_path):
    """Tokens the last model request of this transcript carried, 0 when unknown. Reads the file's tail only."""
    try:
        with open(str(transcript_path or ""), "rb") as fh:
            fh.seek(0, os.SEEK_END)
            fh.seek(max(0, fh.tell() - 262144))
            lines = fh.read().splitlines()
    except OSError:
        return 0
    for line in reversed(lines):
        if b'"usage"' not in line:
            continue
        try:
            rec = json.loads(line)
            usage = rec["message"]["usage"]
            if rec.get("isSidechain") or not isinstance(usage, dict):
                continue
            keys = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
            return sum(int(usage.get(k) or 0) for k in keys)
        except (ValueError, KeyError, TypeError):
            continue
    return 0


def _context_note(conn, atlas_db, run_id, session, payload):
    """Loop mode, once per run: a large context is the measured reason to move bulky reading out of the loop."""
    limit = _context_at()
    if limit <= 0 or atlas_loop.team_mode() or _is_worker() or not atlas_db.is_orchestrating(conn, session):
        return
    if conn.execute("SELECT 1 FROM events WHERE run_id=? AND tool=? LIMIT 1", (run_id, _CONTEXT_NOTED)).fetchone():
        return
    known = payload.get("context_tokens")  # omp's hook bridge passes the harness's own figure
    size = known if isinstance(known, int) else _context_tokens(payload.get("transcript_path"))
    if size < limit:
        return
    # is_inline_op NULL: neither an op to count nor the 0 dispatch marker that resets the count
    conn.execute(
        "INSERT INTO events(run_id,ts,tool,context) VALUES(?,strftime('%s','now'),?,'main')", (run_id, _CONTEXT_NOTED)
    )
    conn.commit()
    note = (
        f"[atlas] This conversation holds about {round(size / 1000)}k tokens. Keep the edits here, and give the next "
        "bulky read (long logs, many files) to one atlas:explorer with the line `WHY: context` so only its answer "
        "comes back. Two or more independent slices left: a tmux team (`WHY: parallel`)."
    )
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": note}}))


def _is_worker():
    """Headless atlas_mux worker (ATLAS_WORKER_NAME non-blank): never armed, never gated."""
    import worker_inbox

    return worker_inbox.is_worker_env()


def _arm_orchestrating(conn, atlas_db, session, cwd):
    """Flag the run as orchestration; on DB failure record one friction row so
    the silent miss is observable, then fall through fail-open. The friction
    write is itself guarded: a doubly failing DB must not raise out of the
    hook (the outer main try would abort the rest of the tool's processing)."""
    if _is_worker():
        return  # every arm path (skill, dispatch, footprint) funnels here
    try:
        atlas_db.mark_orchestrating(conn, session, cwd)
    except Exception:
        with contextlib.suppress(Exception):
            conn.rollback()
            atlas_db.record_friction(
                conn,
                session,
                "orchestration_flag_arm_failed",
                snippet="mark_orchestrating raised; run not flagged",
                role="lead",  # workers returned above
            )


# Footprint arming. Prompt arming (prompt_optimizer.arm_orchestration) is a regex
# heuristic, so a session it did not flag can still grow into multi-file code
# work. Once the main thread has edited this many DISTINCT target-code files in a
# run, the run is armed from that observed footprint. 0 disables.
FOOTPRINT_FILES_DEFAULT = 3


def _footprint_files():
    """ATLAS_FOOTPRINT_FILES: distinct code files that arm an unflagged run.
    Default 3; 0 disables; anything unparseable or negative falls back to 3."""
    try:
        value = int(os.environ.get("ATLAS_FOOTPRINT_FILES", FOOTPRINT_FILES_DEFAULT))
    except ValueError:
        return FOOTPRINT_FILES_DEFAULT
    return value if value >= 0 else FOOTPRINT_FILES_DEFAULT


def _footprint_paths(conn, atlas_db, session, cwd=None):
    """Distinct target-code paths this run has written. Docs, .atlas/, URI writes
    and system-temp scratch are exempt, exactly as _is_orchestration_path defines."""
    run_id = atlas_db.current_run_id(conn, session)
    if run_id is None:
        return set()
    return {
        p
        for p in atlas_db.run_changed_paths(conn, run_id)
        if not _is_orchestration_path(p, cwd)
    }


def _footprint_arm(conn, atlas_db, session, cwd):
    """Arm an unflagged run whose edit footprint reached FOOTPRINT_FILES distinct
    code files and tell the lead once. Returns True when it emitted the advisory.

    Once-per-run comes from the flag itself: arming flips runs.orchestrating, and
    the first guard is that flag, so no later edit can reach the advisory. The
    advisory says the tripwires are armed, so it is printed only when the flag
    verifiably landed (_arm_orchestrating fails open and swallows DB errors)."""
    limit = _footprint_files()
    if limit <= 0 or atlas_db.is_orchestrating(conn, session):
        return False
    paths = _footprint_paths(conn, atlas_db, session, cwd)
    if len(paths) < limit:
        return False
    _arm_orchestrating(conn, atlas_db, session, cwd)
    if not atlas_db.is_orchestrating(conn, session):
        return False
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PostToolUse",
                    "additionalContext": (
                        f"[atlas] This session has now edited {len(paths)} distinct code files: multi-file work, "
                        "so the full Stop checks now apply. Keep going in this loop. Before you stop: a todo list, "
                        "a green test run, a line in docs/CHANGELOG.md and one atlas:verifier over the finished change."
                        if not atlas_loop.team_mode()
                        else f"[atlas] This session has now edited {len(paths)} distinct code files "
                        "inline: that is multi-file work, so the delegation tripwires "
                        "are now armed for this run. Dispatch the remaining work to "
                        "atlas:implementer as a named dispatch (name=<slice>, with the "
                        "GOAL/DELIVERABLE/SUCCESS CRITERIA/OUT OF SCOPE/STOP CONDITIONS/"
                        "REPORT spec) instead of editing further inline."
                    ),
                }
            }
        )
    )
    return True


def _lean_ctx_server_key(root):
    """First lean-ctx MCP server key that can actually load (see _lean_ctx_loadable_keys: defined, not
    disabled; an enabled-list name alone does not count). The key is what the deny text turns into the
    ToolSearch selector. None means lean-ctx MCP is not plausibly loadable for this project, so the
    Grep/Glob deny must downgrade to the one-time nudge. Unreadable config fails open: None, never an
    exception."""
    with contextlib.suppress(Exception):
        keys = _lean_ctx_loadable_keys(root)
        if keys:
            return keys[0]
    return None


def _native_tool_policy(payload):
    """Docs-scoped native-call policy. Returns (handled, nudge).

    handled=True means a deny was emitted and the caller must stop. Otherwise
    the call is allowed and the caller continues into the legacy tiers, so an
    armed orchestrator's inline-op threshold deny still applies to Read/Bash/
    Grep/Glob; `nudge` (or None) is printed only if no later tier denies.
    Errors allow with no output."""
    # ATLAS_NATIVE_POLICY=off is set only by the omp hook bridge: omp/index.ts already
    # denies/nudges native Read/Grep/Glob/Bash itself, and a deny here would return from
    # main() before the inline-op threshold below is evaluated. Unset = Claude Code.
    native_off = atlas_env.knob_off("ATLAS_NATIVE_POLICY")
    if payload.get("hook_event_name") != "PreToolUse" or native_off:
        return False, None
    tool = payload.get("tool_name")
    contract = _native_tool_contract()
    if tool not in contract:
        return False, None
    mode, replacement = contract[tool]
    import shutil

    try:
        root = find_root(Path(payload.get("cwd") or os.getcwd()))
        if root is None or not (root / "docs").is_dir():
            return False, None
        if _targets_outside_root(root, tool, payload.get("tool_input")):
            return False, None  # lean-ctx rejects paths outside its root: allow native
        if mode == "deny":
            if atlas_env.knob_off("ATLAS_TRIPWIRE_HARD"):
                return False, None  # allow; deny tiers are off too
            server = _lean_ctx_server_key(root)
            if shutil.which("lean-ctx") and server:
                selector = f"mcp__{server}__{replacement}"
                _deny(
                    f"DENY - native {tool} is disabled in docs/ projects. lean-ctx MCP "
                    f'(server "{server}") is configured for this project, so the '
                    f"replacement is reachable even from a subagent: if `{replacement}` "
                    f"is not in your tool list yet, load it first with "
                    f"{load_hint(selector)}, then call `{replacement}` "
                    "(1:1 replacement). If lean-ctx is unusable here, set "
                    "ATLAS_TRIPWIRE_HARD=off to disable this deny."
                )
                return True, None
            # Not plausibly reachable: no lean-ctx binary on PATH, or no lean-ctx
            # MCP server configured for this project (unreadable config counts as
            # not configured - fail open). Denying here would strand the caller,
            # so fall through to the one-time allow-nudge below.
        if (
            tool == "Bash"
            and not atlas_env.knob_off("ATLAS_TRIPWIRE_HARD")
        ):
            # A Claude PreToolUse hook cannot see the callable tool set, so
            # reachability is the same plausibility heuristic as Grep/Glob:
            # lean-ctx binary on PATH AND an MCP server configured here.
            server = _lean_ctx_server_key(root) if shutil.which("lean-ctx") else None
            tinput = payload.get("tool_input")
            reason = server and _exploration_deny(
                tinput.get("command") if isinstance(tinput, dict) else None, server, root
            )
            if reason:
                _deny(reason)
                return True, None
        session = str(payload.get("session_id") or "")
        if not session:
            return False, None
        # Separate exclusive markers avoid shared read-modify-write races.
        import hashlib

        key = hashlib.sha256(session.encode()).hexdigest()
        marker = root / ".atlas" / ".run" / "native_nudges" / f"{key}-{tool}"
        if marker.exists():
            return False, None
        lean = bool(shutil.which("lean-ctx") and _lean_ctx_server_key(root))
        cmode = _plugin_enabled("context-mode")
        message = {
            "Read": (
                "[atlas] Use lean-ctx `ctx_read` for exploration; native Read is still "
                "fine right before an Edit."
                if lean
                else None
            ),
            "Bash": (
                "[atlas] Use "
                + " / ".join(
                    t
                    for t in (
                        "lean-ctx `ctx_shell`" if lean else "",
                        "context-mode `ctx_execute`" if cmode else "",
                    )
                    if t
                )
                + " for anything that produces output over ~20 lines; native Bash remains "
                "available for mutations and short fixed output."
                if (lean or cmode)
                else None
            ),
            "Grep": (
                "[atlas] lean-ctx MCP is not configured for this project (no "
                "`lean-ctx` server in .mcp.json / Claude settings, or the binary is "
                "off PATH), so native Grep is allowed here; prefer `ctx_search` on "
                "projects where lean-ctx MCP is configured."
            ),
            "Glob": (
                "[atlas] lean-ctx MCP is not configured for this project (no "
                "`lean-ctx` server in .mcp.json / Claude settings, or the binary is "
                "off PATH), so native Glob is allowed here; prefer `ctx_glob` on "
                "projects where lean-ctx MCP is configured."
            ),
        }[tool]
        if message is None:
            return False, None  # no tool to recommend: say nothing
        return False, (marker, message)
    except Exception:
        return False, None  # policy failure must never turn into a deny


def main():
    raw = sys.stdin.read()
    try:
        payload = json.loads(
            raw, strict=False
        )  # raw control chars in strings are tolerated
    except ValueError as exc:  # JSONDecodeError subclasses ValueError
        # Same fail-open path as the __main__ handler: observable, never a deny.
        sys.stderr.write(f"[atlas] dispatch_tripwire fail-open: {exc}\n")
        _record_fault(exc)
        return
    payload = payload if isinstance(payload, dict) else {}
    _PENDING_SCOPE_NOTE[0] = ""
    if "tool_input" in payload and not isinstance(payload["tool_input"], dict):
        payload["tool_input"] = {}  # a malformed tool_input is "no input", the gate still applies
    _normalize_codex_dispatch(payload)
    if isinstance(payload, dict) and isinstance(payload.get("cwd"), str):
        _PAYLOAD_CWD[0] = payload["cwd"]
    _PAYLOAD_TUID[0] = payload.get("tool_use_id") if isinstance(payload, dict) else None
    if payload.get("hook_event_name") == "SubagentStart":
        _reserve_name(payload)
        return
    if payload.get("hook_event_name") == "PostToolUseFailure":
        _close_dispatch(payload)  # a dispatch that failed is not running: do not hold the next one for HOLD_SECS
        return
    if (
        payload.get("hook_event_name", "PostToolUse") == "PostToolUse"
        and payload.get("tool_name") in DISPATCH_TOOLS
    ):
        _reserve_name(payload)
        _record_agent_id(payload)
        _close_dispatch(payload)

    # Worker inbox: an atlas_mux worker's headless pane never reads its tty, so
    # dashboard messages queued for it on the board are delivered here, as
    # PostToolUse additionalContext. The same drain serves channel members (omp
    # subagents identified by payload agent_name, a lead that opened a subchannel).
    # Drained before every gate in _run (kill switch, native policy, DB) because
    # delivery must not depend on them. Fail-open.
    inbox = ""
    event = payload.get("hook_event_name", "PostToolUse")
    if event == "PreToolUse" and payload.get("tool_name") == "Bash" and payload.get("agent_type"):
        try:
            import atlas_todo
            import gate_evidence

            cwd = payload.get("cwd")
            gate_evidence.record_stamp_identity(
                payload, Path(atlas_todo.find_root(cwd if isinstance(cwd, str) and cwd else None))
            )
        except Exception as exc:
            _record_fault(exc)
    if event == "PostToolUse":
        try:
            import worker_inbox

            inbox = worker_inbox.context_for_post_tool_use(payload=payload)
        except Exception as exc:
            sys.stderr.write(f"[atlas] worker inbox fail-open: {exc}\n")
        from gate_delegation import _unheard_note

        if note := _unheard_note(payload.get("cwd"), str(payload.get("session_id") or "")):
            spec = {"hookEventName": event, "additionalContext": note}
            inbox = _merge_context(inbox or "", json.dumps({"hookSpecificOutput": spec}))
    dispatch = event == "PreToolUse" and payload.get("tool_name") in DISPATCH_TOOLS
    if not inbox and not dispatch:
        _run(payload)
        return
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            _run(payload)
    finally:
        out = _merge_context(buf.getvalue(), inbox)
        if dispatch and not _is_deny(out):
            if _PENDING_SCOPE_NOTE[0]:
                note = {"hookEventName": "PreToolUse", "additionalContext": _PENDING_SCOPE_NOTE[0]}
                out = _merge_context(out, json.dumps({"hookSpecificOutput": note}))
            out = _inject_name(payload, out)
            # An allowed dispatch opens the lead's subchannel; a denied one never ran.
            try:
                updated = _channel_dispatch(payload)
                if updated is not None:
                    out = _merge_updated_input(out, updated)
            except Exception as exc:
                _record_fault(
                    exc,
                    "dispatch_tripwire.channel_lock_timeout"
                    if type(exc).__name__ == "LockTimeout"
                    else "dispatch_tripwire",
                )  # fail open, recorded; a dispatch is never blocked
        sys.stdout.write(out)


def _gates_armed(payload):
    """False in throwaway / non-project directories: no gate arms there."""
    import atlas_scope

    cwd = payload.get("cwd")
    return atlas_scope.gates_armed(cwd if isinstance(cwd, str) and cwd else os.getcwd())


def _run(payload):
    armed = _gates_armed(payload)
    # Nesting deny comes FIRST: before the drift kill-switch and before any DB
    # work. ATLAS_TRIPWIRE=off silences inline-drift coaching, which is a matter
    # of taste; subagent nesting is a structural invariant and is not opt-out.
    # It must also precede any DB call, because a subagent's session_id has no
    # run row and everything downstream of current_run_id() returns early.
    if (
        payload.get("hook_event_name") == "PreToolUse"
        and payload.get("tool_name") in DISPATCH_TOOLS
        and _in_subagent(payload)
    ):
        _deny_nested_dispatch(payload.get("tool_name"))
        return
    if payload.get("hook_event_name") == "PreToolUse" and _device_args_overwrite(
        payload
    ):
        return
    nudge = None
    if armed:
        handled, nudge = _native_tool_policy(payload)
        if handled:
            return

    if atlas_env.knob_off("ATLAS_TRIPWIRE"):
        _emit_nudge(nudge)
        return

    import atlas_db

    # Default missing event to PostToolUse so legacy payloads keep advisory behavior.
    event = payload.get("hook_event_name", "PostToolUse")
    tinput = payload.get("tool_input", {}) or {}
    tool = _native_tool(payload.get("tool_name", ""), tinput)
    session = payload.get("session_id", "")
    # A batched patch is judged by its target-code file, not by whichever op comes first.
    paths = _call_paths(tinput)
    path = next(
        (p for p in paths if not _is_orchestration_path(p, payload.get("cwd"))),
        paths[0] if paths else None,
    )

    # Verifier-verdict check. Runs outside the orchestration gate on purpose: the
    # very first atlas: dispatch of a session is what FLAGS it as orchestrating,
    # so gating the baseline on that flag would always miss dispatch #1.
    if tool in DISPATCH_TOOLS and _is_verifier(tinput.get("subagent_type")):
        root = find_root(Path(payload.get("cwd") or os.getcwd()))
        if event == "PreToolUse":
            _stash_findings_count(root, session, _verifier_slot(tinput))
        # omp answers a dispatch as soon as the seat starts: its verdict cannot be there yet
        elif not (_omp_harness() and "Spawned agent" in str(payload.get("tool_response") or "")) \
                and _verdict_missing(root, session, _verifier_slot(tinput)):
            print(
                json.dumps(
                    {
                        "hookSpecificOutput": {
                            "hookEventName": "PostToolUse",
                            "additionalContext": (
                                "[atlas] verifier verdict not in findings.json - record it "
                                "yourself (do not re-dispatch):\n"
                                f'  python3 "{SCRIPTS_DIR / "atlas_finding.py"}" '
                                "--id '<stage>' --status verified "
                                "--title '<one line: what was verified>' "
                                "--evidence '<path or test id>' --reproduction '<command>'\n"
                                "(--status takes verified, rejected or needs-evidence.)"
                            ),
                        }
                    }
                )
            )
            # No early return: the dispatch still needs to reach the DB below.

    conn = None
    try:
        try:
            conn = atlas_db.connect()
            atlas_db.init(conn, backfill=False)
        except Exception:
            _emit_nudge(nudge)  # DB down: the allowed call still gets its nudge
            raise

        if event == "PreToolUse":
            # The deny tier polices the ORCHESTRATOR's own inline drift; a
            # subagent's Read/Edit/Write IS the delegated work, not drift.
            # A subagent's payload can carry the parent's session_id, so
            # is_orchestrating() alone cannot tell them apart -- transcript_path
            # (checked by _in_subagent) is the reliable marker. Nested
            # dispatches are already denied above, before this point.
            if armed and not _in_subagent(payload):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    _pre_tool_use(
                        conn,
                        atlas_db,
                        tool,
                        session,
                        path,
                        tinput,
                        str(payload.get("session_model") or ""),
                        root=find_root(Path(payload.get("cwd") or os.getcwd())),
                        cwd=payload.get("cwd"),
                        script=payload.get("script_call_id"),
                    )
                if buf.getvalue():
                    sys.stdout.write(buf.getvalue())  # a deny wins; drop the nudge
                    return
            _emit_nudge(nudge)
            return

        if tool == "Skill":
            # Invoking an orchestration skill flags the run deterministically -
            # nothing else guarantees the model runs `atlas_db.py mark-orchestrating`.
            skill = str(tinput.get("skill", "")).split(":")[-1]
            if skill in ORCH_SKILLS:
                _arm_orchestrating(conn, atlas_db, session, payload.get("cwd"))
            return

        if tool in DISPATCH_TOOLS:
            # Dispatches may arrive after the run is finalized; use the fallback
            # resolver so late Agent/Task PostToolUse events are still logged.
            dispatch_run_id = atlas_db.current_or_last_run_id(conn, session)
            if dispatch_run_id is not None:
                atlas_db.log_dispatch(
                    conn,
                    dispatch_run_id,
                    atlas_db.resolve_agent_type(tinput, tool),
                    model=_dispatch_attribution(
                        tinput, payload.get("session_model") or ""
                    )["model"]
                    or None,
                    wave_id=atlas_db.next_wave_id(conn, dispatch_run_id),
                )
            agent_type = str(tinput.get("subagent_type", ""))
            if payload.get("_atlas_codex_dispatch") or agent_type.startswith(("atlas:", "atlas-")):
                # Dispatching an atlas squad agent is unambiguous orchestration.
                _arm_orchestrating(conn, atlas_db, session, payload.get("cwd"))
            if str(tinput.get("isolation", "")).strip() == "worktree":
                # An isolated writer leaves a tree behind once it has changes.
                # Recording it here is what lets the completion gate demand
                # close-out without firing on the user's own worktrees.
                atlas_db.mark_used_worktrees(conn, session)
            return

        # Latest run, open or finalized: post-Stop turns must still feed the
        # inline-op count the deny tier reads (see _pre_tool_use).
        run_id = atlas_db.current_or_last_run_id(conn, session)
        if run_id is None:
            return  # no run yet for inline ops; boot hook will create one

        verb = _team_mux_verb(tool, tinput)
        if verb == "spawn-team":
            # A team or crew launch (Bash or ctx_shell) is a dispatch: the is_inline_op=0 marker resets
            # the count even when the launcher could not attribute its own wave rows to this run.
            atlas_db.log_event(conn, run_id, "atlas_mux:spawn-team", "main", 0)
            _arm_orchestrating(conn, atlas_db, session, payload.get("cwd"))
            _mark_team_launched(
                find_root(Path(payload.get("cwd") or os.getcwd())), session, _run_key(conn, run_id)
            )
        if verb:
            # wait/reap only observe the team, and bookkeeping (_is_bookkeeping_call) only
            # records state: not inline work, not a dispatch, so no log row and no reset.
            return

        if tool not in INLINE_TOOLS and tool not in EDIT_TOOLS:
            return

        if tool == "Mcp" and _mcp_exempt(tinput):
            return  # docs/.atlas reads, atlas scripts, the test run and git: uncounted like their native twins

        # Before the integration check: a read-only command also passes _is_integration_call.
        if _is_read_only_call(tool, tinput):
            # Read-only investigation never counts toward the edit threshold; it is logged as READ_OP for its
            # own limit. is_inline_op=0 would be the dispatch marker and reset the count, 1 would count it.
            if not _in_subagent(payload) and not _read_uncounted(tool, tinput):
                atlas_db.log_event(conn, run_id, tool, "main", atlas_db.READ_OP, path)
                if payload.get("script_call_id"):
                    _mark_script_call(conn, run_id, "read", payload["script_call_id"])
                if armed:
                    _context_note(conn, atlas_db, run_id, session, payload)
            return

        if _is_integration_call(tool, tinput):
            return  # the lead's merge/commit/push plumbing: not logged, so no count and no reset

        if _in_subagent(payload):
            return  # subagents share the lead's session_id; their ops are not the lead's inline work
        if tool in EDIT_TOOLS and path and _is_scratch_path(path):
            return  # scratchpad writes are not inline work (docs/ and .atlas/ are excluded in the count query)
        atlas_db.log_event(conn, run_id, tool, "main", 1, path)
        # the same edits the count query leaves out get no mark, or the subtraction would take them twice
        if payload.get("script_call_id") and not (tool in EDIT_TOOLS and path and _is_sanctioned_write_path(path)):
            _mark_script_call(conn, run_id, "op", payload["script_call_id"])
        # Prompt arming is a regex heuristic; an unflagged session that grows
        # into multi-file code work is armed from the footprint it left.
        if (
            tool in EDIT_TOOLS
            and not _in_subagent(payload)
            and _footprint_arm(conn, atlas_db, session, payload.get("cwd"))
        ):
            return
        if not atlas_loop.team_mode():
            if armed:
                _context_note(conn, atlas_db, run_id, session, payload)
            return
        if tool not in INLINE_TOOLS:
            return  # MultiEdit/NotebookEdit are logged for the footprint only
        # The same count the PreToolUse deny reads (docs/ and .atlas/ edits excluded): one rule, one number.
        count = atlas_db.unsanctioned_inline_ops_since_last_dispatch(conn, run_id)
        count -= _script_marks(conn, run_id, "script.extra:op")

        edit_to_target = tool in EDIT_TOOLS and not _is_orchestration_path(
            path, payload.get("cwd")
        )
        # == not >=: the note fires once as the count crosses the threshold, not on every later call
        if armed and (count == _threshold() or edit_to_target):
            if _is_worker() or not atlas_db.is_orchestrating(conn, session):
                return  # WS1: non-orchestration sessions are logged but never nagged
            if _simple_task(
                conn, find_root(Path(payload.get("cwd") or os.getcwd())), session, run_id
            ):
                return  # a simple task is the lead's own inline work: no routing-note nudge
            if edit_to_target:
                msg = f"[atlas] Routing note: route this {tool} of {path} to atlas:implementer."
            else:
                msg = (
                    f"[atlas] Routing note: {count} inline ops, no dispatch. Route the next step to "
                    "atlas:explorer / atlas:implementer."
                )
            out = {
                "hookSpecificOutput": {
                    "hookEventName": "PostToolUse",
                    "additionalContext": msg,
                }
            }
            print(json.dumps(out))
    finally:
        if conn is not None:
            conn.close()


def _cli():
    try:
        main()
    except Exception as exc:
        # fail-open: never block a session. But surface the failure on stderr
        # so a silent misfire is observable instead of invisible, matching
        # auto_skill/memory_capture, and persist it for the dashboard.
        with contextlib.suppress(Exception):
            sys.stderr.write(f"[atlas] dispatch_tripwire fail-open: {exc}\n")
        _record_fault(exc)
    sys.exit(0)
