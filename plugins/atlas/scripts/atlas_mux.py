#!/usr/bin/env python3
"""atlas_mux -- colony mode, on by default; workers run as tmux panes/windows. ATLAS_MUX=off disables it.

Transport: tmux by default whenever it is installed (session `atlas-<run>`, one window per worker; the dashboard
Terminal page attaches to these live). claude-bg is the fallback without tmux: `claude --bg --name <worker> --agent
atlas:<role>` runs the harness as a supervised background agent (status via `claude agents --json`, kill via
`claude stop`; the worker's ONE report note contract travels in the composed brief). ATLAS_COLONY_TRANSPORT=
tmux|claude-bg forces one. omp workers always run as tmux panes (claude --bg is claude-only).
Each worker runs as its own headless harness process,
at the cost tier its agent definition declares:

  claude: claude -p --agent atlas:<role> --model <m> --effort <e> --permission-mode <p> <prompt>
          (tier from plugins/atlas/agents/<role>.md `model:` / `effort:`)
  pi:     pi -p --no-session --tools <profile> --model <tier> --thinking <t> -- <role brief + prompt>
  omp:    omp -p --model=<concrete> --thinking=<t> <role brief + prompt>
          (tier from plugins/atlas/omp/agents/<role>.md `model:` list / `thinkingLevel:`;
          omp has no --agent flag, so the role's body is prepended to the prompt.
          The first model pattern that resolves wins; an @role alias resolves to the
          CONCRETE selector under modelRoles in ~/.omp/agent/config.yml
          (ATLAS_MUX_OMP_CONFIG overrides the path) and that selector is what omp gets)

Tier enforcement: spawn refuses (ok:false, exit 2, before any pane/tmux call) when the
role's definition is missing or yields no model, unless the caller passes an explicit
--model AND the harness tier flag (--effort claude | --thinking omp). An omp --model
(or definition pattern list) that resolves to nothing is always refused.

Workers share the lead's board: ATLAS_PROJECT_ROOT=<root> and
ATLAS_WORKER_NAME=<name> are pinned in the worker env. atlas_todo.note is the single
writer of <root>/.atlas/.run/board/<name>.jsonl: run-worker posts exactly ONE note per run,
addressed to ATLAS_LEAD_NAME in ATLAS_CHANNEL (kind=report): the STATUS..NEXT report block
(else the last 20 non-noise lines) then `exit <code>` (+ ` [failed: reason]`). Full stdout+stderr
goes to <root>/.atlas/.run/logs/<name>.log and the pane; the worker then leaves the channel and
is marked finished in the registry.
`omp -p` exits 0 on `Model "..." not found` and on HTTP 402, so output matching
not-found / 402 / credit / auth patterns is classified failed and recorded as exit 1
(NOISE_RE lines, e.g. `Warning: MCP server ... its tools are unavailable`, are not scanned).

Not Claude Code agent teams: teammates inherit the lead's effort, which would
erase the per-role tiers. The default in-process colony is unchanged.

Subcommands: spawn | spawn-team | wait | reap | status | kill | run-worker (internal: the pane command).
spawn-team sizes a team from atlas_resolve (class, effort) and spawns it as tmux panes (session atlas-<team_id>);
wait blocks until every member posted its exit note; reap kills the session and archives the team record.
Test-only: --command-override / ATLAS_MUX_WORKER_CMD replaces the harness
command inside run-worker (stub workers for smoke runs).
Stdlib only. Prints one JSON object per invocation.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import copy
import json
import os
import queue
import re
import shlex
import shutil
import signal
import subprocess
import time
import sys
import tempfile
import threading
from pathlib import Path

import atlas_env
import atlas_lease
import atlas_panefeed
import atlas_paths
import atlas_pi_seat
import atlas_provider
import atlas_resolve
import atlas_todo

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_AGENT_DIRS = {
    "claude": PLUGIN_ROOT / "agents",
    "omp": PLUGIN_ROOT / "omp" / "agents",
}
CODEX_EFFORTS = ("minimal", "low", "medium", "high")
NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
BOARD_REL = Path(".atlas") / ".run" / "board"
# Lead env vars a tmux pane would otherwise lose (a pane inherits the tmux SERVER env, not the spawning client's;
# PATH is the exception: tmux hands the client's PATH to a new window, verified with a server started under a
# different PATH). ATLAS_DB/ATLAS_GATE: database and gate. The ATLAS_* kill switches/knobs are read in the omp
# extension or the hooks of a worker session, so a lead that set ATLAS_MANDATES=off would otherwise have its workers
# recall-gated again. PI_*/OMP_PROFILE pick the omp agent dir/profile (auth, config.yml, sessions) the lead runs under.
# Not listed on purpose: variables atlas itself pins per worker or per bridge (ATLAS_WORKER_NAME, ATLAS_PROJECT_ROOT,
# ATLAS_HARNESS, ATLAS_TOOLKIT_LOAD, ATLAS_NATIVE_POLICY, ATLAS_ENGINE_ARM).
FORWARDED_ENV = (
    # the user's telemetry opt-out holds for every process atlas starts, a worker's hooks included
    "DO_NOT_TRACK",
    "ATLAS_ANALYTICS",
    # the phase key lives here: a verifier seat that signs with another home's key never satisfies `verify`
    "ATLAS_HOME",
    "ATLAS_DB",
    "ATLAS_GATE",
    "ATLAS_MANDATES",
    "ATLAS_HOOK_BRIDGE",
    "ATLAS_STOP_BRIDGE",
    "ATLAS_INGEST",
    "ATLAS_LEAN_SHELL",
    "ATLAS_ADVISOR_GATE",
    "ATLAS_STYLE",
    "ATLAS_TRIPWIRE",
    "ATLAS_TRIPWIRE_HARD",
    "ATLAS_WORKER_MAX_TOKENS",
    "ATLAS_CONNECTOR_WATCH",
    "ATLAS_CHRONICLE",
    "ATLAS_MEMORY_CAPTURE",
    "PI_CODING_AGENT_DIR",
    "PI_PROFILE",
    "OMP_PROFILE",
    "ATLAS_LEAD_NAME",
    "ATLAS_CHANNEL",
    "ATLAS_LEAD_SESSION",  # pi seats: the hooks tell a worker seat from the lead by it
    # the lead's agent/session name; claude-bg brief adds the SendMessage native-wake
    # paragraph only when it is set (see _bg_brief) and the worker env carries it for the wake
    "ATLAS_LEAD_AGENT",
    # the lead's task-mirror switch; claude-bg brief adds the TaskCreate mirror paragraph
    # only when it is truthy (see _bg_brief)
    "ATLAS_TASKS_MIRROR",
)

# A worker gets shell/runtime basics and explicit Atlas pins, never the lead's ambient credentials.
WORKER_ENV = (
    "PATH",
    "HOME",
    "USER",
    "LOGNAME",
    "SHELL",
    "TMPDIR",
    "TEMP",
    "TMP",
    "LANG",
    "TERM",
    "COLORTERM",
    "CODEX_HOME",
    "CLAUDE_CONFIG_DIR",
    "XDG_CONFIG_HOME",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
    "ATLAS_OWNER_TOKEN",
)
WORKER_EXTRA_ENV = "ATLAS_WORKER_FORWARD_ENV"
FAILOVER_STASH = "ATLAS_FAILOVER_STASH_"  # prefix of a forwarded token parked for the Claude relaunch
ENV_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
# Read/navigation MCP tools a pane claude worker may call without a prompt (live 12.3.1: unlisted MCP tools were
# denied in -p mode and workers fell back from mcp__lean-ctx__ctx_shell to Bash).
WORKER_MCP_ALLOW = (
    "mcp__lean-ctx__*",
    "mcp__plugin_context-mode_context-mode__*",
    # read-only recall and JS/TS analysis the brief routes to; no write tools (save_memory, fix_apply) on purpose
    "mcp__plugin_claude-mem_mcp-search__search",
    "mcp__plugin_claude-mem_mcp-search__timeline",
    "mcp__plugin_claude-mem_mcp-search__get_observations",
    "mcp__fallow__analyze",
    "mcp__fallow__audit",
    "mcp__fallow__check_changed",
    "mcp__fallow__find_dupes",
    "mcp__fallow__get_blast_radius",
)
# Scoped per-profile allow rules for claude workers (scope-matrix tools_profile: read | edit | exec). Rule syntax is
# https://code.claude.com/docs/en/permissions : `Bash(prefix *)` matches the prefix and the bare command, and a compound
# command is split on && || ; | & newlines with EACH part matched on its own, so `python3 -c '..'; echo "exit=$?"`
# needs both a python3 rule and an echo rule. No blanket Bash, no writing git subcommands.
WORKER_READ_ALLOW = ("Read", "Grep", "Glob")
WORKER_EXEC_ALLOW = tuple(
    f"Bash({cmd} *)"
    for cmd in (
        "python3", "python", "pytest", "uv run", "npm test", "npm run", "yarn test", "yarn run", "pnpm test",
        "pnpm run", "bun test", "bun run", "node", "go test", "cargo test", "make",
        "git status", "git diff", "git log", "git show", "git rev-parse", "git ls-files", "git blame",
        "ls", "cat", "grep", "rg", "sed -n", "echo", "head", "tail", "wc",
    )
)
WORKER_EDIT_ALLOW = ("Edit", "Write", "MultiEdit")


def worker_allow(tools_profile=None) -> tuple:
    """--allowedTools entries for a claude worker: MCP navigation and the board-note command always; read tools,
    run commands and edit tools widen with the member's tools_profile. An unknown or unset profile keeps only
    those two.

    The two board rules are the narrowest that cover the worker protocol lines in team_brief (post:
    `python3 <atlas_todo.py> note ...`, read: `python3 <atlas_todo.py> notes --to <me> ...`): one script path, one
    subcommand each, the read pinned to `--to`. Without the note rule a read-profile worker had no python3 rule, `claude -p` denied the
    protocol note ("This command requires approval") and the worker never posted to the board."""
    todo = _todo_script()
    # `report` is the one sanctioned way a read-only worker hands back a long deliverable (body on stdin): without
    # it those workers had no Write and no heredoc and could not return their file.
    allow = WORKER_MCP_ALLOW + (
        f"Bash(python3 {todo} note *)",
        f"Bash(python3 {todo} notes --to *)",
        f"Bash(python3 {todo} report *)",
        # the verifier's findings command, by absolute path, for every profile (a read seat has no other python3 rule)
        f"Bash(python3 {Path(todo).with_name('atlas_finding.py')} *)",
    )
    # A user-level `lean-ctx hook rewrite` PreToolUse hook rewrites `python3 X ...` to `<lean-ctx> -c 'python3 X ...'`
    # BEFORE the permission check, so the plain rules above stop matching and claude -p answers "This command requires
    # approval" (reproduced: the hook alone refuses, adding these wrapped rules allows). Same pins, wrapped form.
    lc = shutil.which("lean-ctx")
    if lc:
        allow += tuple(f"Bash({lc} -c '{r[5:]}" for r in allow if r.startswith("Bash(python3 "))
    if tools_profile in ("read", "edit", "exec"):
        allow += WORKER_READ_ALLOW
    if tools_profile in ("edit", "exec"):
        allow += WORKER_EXEC_ALLOW
    if tools_profile == "edit":
        allow += WORKER_EDIT_ALLOW
    return allow


# omp prints one of these per unreachable MCP server; the run itself is fine.
NOISE_RE = re.compile(
    r"^(Warning: MCP server .* its tools are unavailable|Extension error\b)"
)
# the LAST `exit N` line of a report note, wherever it sits (a bare `exit N` note is the one-line case)
_EXIT_REASON_RE = re.compile(r"\[failed: ([^\]\n]*)\]")
EXIT_NOTE_RE = re.compile(r"^exit (-?\d+)[^\n]*$(?![\s\S]*^exit -?\d)", re.M)
# omp -p exits 0 on these, so run-worker classifies by output. First match wins.
FAIL_SIGNS = (
    (
        re.compile(r"--agent '(atlas:[\w-]+)' not found"),
        "agent {agent} not found: the atlas plugin is not loaded in the worker (install atlas or pass --plugin-dir)",
    ),
    (re.compile(r"\bmodel\b[^\n]{0,60}\bnot found\b", re.I), "model not found"),
    (re.compile(r"(?<!\d)402(?!\d)"), "http 402"),
    (
        re.compile(
            r"insufficient credit|credit balance|out of credit|credits? (?:exhausted|depleted)|payment required",
            re.I,
        ),
        "credits exhausted",
    ),
    (
        re.compile(
            r"\bunauthori[sz]ed\b|\bunauthenticated\b|authentication (?:failed|required|error)|invalid api[ _-]?key|(?<!\d)401(?!\d)",
            re.I,
        ),
        "auth rejected",
    ),
)


def _emit(obj: dict, code: int = 0, brief=None) -> int:
    print(brief(obj) if brief else json.dumps(obj))
    return code


def _brief_for(args, render):
    """`render` for a CLI call without --json, else None (the full JSON object). The output of spawn-team,
    wait and reap stays in the calling model's context, so the CLI default is a few lines. A caller that
    builds its own namespace (no `json` attribute) is a program and keeps the JSON."""
    return None if getattr(args, "json", True) else render


def _brief_spawn_team(out: dict) -> str:
    if out.get("dry_run"):
        team = out["team"]
        head = (
            f"dry-run team {team['team_id']} {team['class']}/{team['effort']}: {len(team['members'])} members, "
            f"max_parallel {team['max_parallel']}, isolation {team['isolation']} ({team.get('isolation_reason', 'n/a')}), "
            f"scope {', '.join(team['file_scope']) or 'whole project'}"
        )
        late = any(m["role"] not in atlas_provider.VERIFIER_ROLES for m in team["members"])
        return "\n".join(
            [head]
            + [
                f"  {m['name']} {m['role']}" + (" (starts after the others exit)" if late and m["role"] in atlas_provider.VERIFIER_ROLES else "")
                for m in team["members"]
            ]
        )
    rows = out["members"]
    started = sum(1 for r in rows if r.get("ok"))
    # only what the lead acts on: team id, member names, failures, the wait command (--json has the rest)
    lines = [f"team {out['team_id']} {'ok' if out['ok'] else 'FAILED'}: {started}/{len(rows)} spawned"]
    for r in rows:
        if not r.get("ok"):
            lines.append(f"  {r.get('name', '?')} FAILED: {r.get('error') or 'spawn failed'}")
    names = [r["name"] for r in rows if r.get("ok")]
    if names:
        lines.append("  members: " + ", ".join(names))
    for n in out.get("held_members") or []:
        lines.append(f"  {n} starts after the others exit (launched by wait)")
    if out.get("transport_note"):
        lines.append(f"note: {out['transport_note']}")
    if started:  # nothing started, nothing to wait for
        lines.append(f"next: atlas_mux.py wait --team {out['team_id']} --max-s 120")
    return "\n".join(lines)


_REPORT_DIGEST_CHARS = 300
_SECTION_RE = re.compile(r"^\W*(STEPS|FILES_CHANGED|EVIDENCE|DELIVERABLE|NEXT|STATUS)\b", re.I)


def _report_digest(path: str) -> list:
    """The STATUS line plus at most 3 EVIDENCE lines of a seat report, 300 chars in all, so the lead need
    not open the file for a seat that exited 0."""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    status, evidence, in_evidence = "", [], False
    for raw in text.splitlines():
        line = raw.strip()
        hit = _SECTION_RE.match(line)
        if hit:
            name = hit.group(1).upper()
            in_evidence = name == "EVIDENCE"
            if name == "STATUS" and not status:
                status = line
            elif in_evidence:
                rest = line[hit.end():].lstrip(" :*#-")
                if rest:
                    evidence.append(rest)
        elif in_evidence and line:
            evidence.append(line)
    out, left = [], _REPORT_DIGEST_CHARS
    for line in ([status] if status else []) + evidence[:3]:
        if left <= 0:
            break
        out.append(line[:left])
        left -= len(out[-1])
    return out


def _age(secs: float) -> str:
    return f"{int(secs // 60)}m" if secs >= 60 else f"{max(0, int(secs))}s"


def _seat_now(root: str, name: str) -> dict:
    """What the pane feed last recorded for a seat; {} when it has recorded nothing."""
    try:
        rec = json.loads((Path(root) / ".atlas" / ".run" / "logs" / f"{name}.now.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return rec if isinstance(rec, dict) else {}


def _seat_lines_now(root: str, rec: dict, names: list, now: float) -> list:
    """One line per running seat for `wait`: elapsed time and the current program, or the last activity."""
    lines = []
    for n in names:
        if n in (rec.get("held_members") or []):
            lines.append(f"  {n} not started")
            continue
        began = (rec.get("launched") or {}).get(n) or rec.get("created")
        elapsed = f"{_age(now - float(began))}, " if began else ""
        seen = _seat_now(root, n)
        if seen.get("tool"):
            doing = f"running {seen['tool']}, {_age(now - seen['since'])}"
        elif seen.get("last"):
            doing = f"last activity {_age(now - seen['last'])} ago"
        else:
            doing = "no activity recorded"
        lines.append(f"  {n} {elapsed}{doing}")
    return lines


def _closing_text(root: str, rec: dict, me: str, code: int) -> tuple:
    """(the last line of a finished worker's pane, True once no teammate is left to wait for)."""
    alive = {p["name"] for p in _team_panes(_session(rec["team_id"])) if not p["dead"]}
    held, unopened = rec.get("held_members") or [], rec.get("unopened") or []
    waiting = []
    for n in (m["name"] for m in rec.get("members") or []):
        if n == me:
            continue
        # no pane means gone only once the team record says the pane was opened
        pending = n in held or (n in unopened and n not in alive and not _exited(root, n, rec.get("created")))
        if not pending and (n not in alive or _exited(root, n, rec.get("created"))):
            continue
        seen = _seat_now(root, n)
        if pending:
            waiting.append(f"{n} (not started)")
        elif seen.get("tool"):
            waiting.append(f"{n} ({seen['tool']}, {_age(time.time() - seen['since'])})")
        else:
            waiting.append(n)
    if not waiting:
        return "team finished, the lead is reading the reports", True
    return f"{'finished' if code == 0 else 'failed'}, waiting for {', '.join(waiting)}", False


def _linger(feed, root: str, team_id: str, name: str, code: int, sleep=time.sleep) -> None:
    """Keep a finished tmux pane saying who is still running. The report is already on the board, so `wait`
    counts this worker as done. Ends with the team, or with the team record; `reap` kills the session, and
    the SIGHUP handler's SystemExit ends it here, so nothing outlives reap."""
    if not feed.live:
        return
    with contextlib.suppress(SystemExit, KeyboardInterrupt, OSError, ValueError):
        while (rec := _load_team(root, team_id)) and rec.get("transport") == "tmux":
            line, over = _closing_text(root, rec, name, code)
            feed.close_with(line)
            if over:
                return
            sleep(5.0)


def _progress_line(reported: int, total: int, running: list) -> str:
    """The seat tally the lead copies into its one-line status header each time `wait` returns."""
    tally = f"progress: {reported}/{total} seats reported"
    return f"{tally}, running: {', '.join(running)}" if running else tally


def _is_partial(member: dict) -> bool:
    return str(member.get("last_status") or "").startswith("STATUS: PARTIAL")


def _brief_wait(out: dict) -> str:
    rows = out["members"]
    done = sum(1 for m in rows if m["exit"] is not None)
    if out.get("outcome") == "timeout":
        running = sum(1 for m in rows if m["exit"] is None and not m["dead_without_report"])
        lines = [f"team {out['team_id']}: {done}/{len(rows)} finished, TIMED OUT after --timeout {out.get('timeout_s')}s; {running} still running (run wait again with a larger --timeout, or reap)"]
    else:
        lines = [f"team {out['team_id']}: {done}/{len(rows)} finished" + (f" after {out['elapsed_s']}s" if out.get("elapsed_s") is not None else "") + ("" if out["ok"] else (", FAILED" if out.get("outcome") == "failed" else ", NOT finished"))]
    if partial := sum(map(_is_partial, rows)):
        lines[0] += f", {partial} partial"
    for m in rows:
        if m.get("never_launched"):
            state = f"never launched: {m.get('launch_error')}"
        elif m["exit"] is not None:
            state = f"exit {m['exit']}" + (f" {m['duration_s']}s" if m.get("duration_s") is not None else "") + (f" ({m['failure']})" if m.get("failure") else "")
        else:
            state = "dead without report" if m["dead_without_report"] else "waiting" if m.get("waiting") else "running"
        if _is_partial(m):
            state += " partial"
        lines.append(f"  {m['name']} {state}" + (f" {m['last_status']}" if m.get("last_status") else ""))
        if m.get("report_file") and os.path.exists(m["report_file"]):
            lines.extend(f"    {d}" for d in _report_digest(m["report_file"]))
            lines.append(f"  report: {os.path.abspath(m['report_file'])}")
    if out.get("held_not_launched"):
        lines.append(f"not launched yet: {', '.join(out['held_not_launched'])} (held until the others exit); run wait again to continue")
    if out.get("notes_worker_to_worker"):
        lines.append(f"worker-to-worker notes: {out['notes_worker_to_worker']}")
    if out.get("killed_on_timeout"):
        lines.append("killed on timeout")
    if out.get("over_budget"):
        lines.append(f"over budget, pane closed: {', '.join(out['over_budget'])}")
    running = [m["name"] for m in rows if m["exit"] is None and not m["dead_without_report"] and not m.get("never_launched")]
    lines.append(_progress_line(done, len(rows), running))
    lines += [out[k] for k in ("stranded", "resumable", "reaped", "kept") if out.get(k)]
    return "\n".join(lines)


def _brief_reap(out: dict) -> str:
    # only what the lead acts on: merged branches, conflicts, failures, kept worktrees
    lines = [f"reaped {out['team_id']}: {len(out['members'])} members" + (", session STILL PRESENT" if out["session_left"] else "")]
    if out.get("worktrees_autocommitted"):
        lines.append(f"uncommitted work auto-committed: {', '.join(out['worktrees_autocommitted'])}")
    if out.get("worktrees_merged"):
        lines.append(f"worktrees merged: {', '.join(out['worktrees_merged'])}")
    for c in out.get("worktrees_conflicted") or []:
        lines.append(f"MERGE CONFLICT: {c['member']} {c['branch']} kept; conflicting files: {', '.join(c['files'])}")
    for k in out.get("worktrees_skipped") or []:
        lines.append(f"merge skipped: {k['member']} {k['branch']}: {k['reason']}")
    for k in out["worktrees_kept"]:  # holding work: the lead merges these
        state = ", ".join(
            s for s in (f"{k['ahead']} ahead" if k.get("ahead") else "", "dirty" if k.get("dirty") else "", str(k.get("error") or "")) if s
        )
        agent = k["branch"].removeprefix("worker/")  # atlas_wt.py names a worktree by agent, branch worker/<agent>
        how = f"finish with: {k['finish']}" if k.get("finish") else f"merge with atlas_wt.py merge {agent}"
        lines.append(f"worktree kept: {k['member']} {k['branch']} ({state or 'kept'}), {how}")
    return "\n".join(lines)


def _session(run: str) -> str:
    return f"atlas-{run}"


LEAD_ONLY_ENV = ("TMUX", "TMUX_PANE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_REMOTE_SESSION_ID")


def clean_env(env: dict | None = None) -> dict:
    """Env for tmux and its panes with every cmux hook removed (CMUX_*, TERM_PROGRAM=cmux) and cmux CLI shims off
    PATH, so nothing in a pane can reach the cmux socket or surface a UI."""
    out = {
        k: v
        for k, v in (os.environ if env is None else env).items()
        # TMUX/TMUX_PANE: atlas sessions are detached and addressed by name; a stale or unresolvable
        # lead pane must not route (or fail) them. The lead's session ids: a worker that inherits them
        # runs as the lead's session (same transcript id, same board), so every worker gets its own.
        if not k.startswith("CMUX_") and k not in LEAD_ONLY_ENV
    }
    if out.get("TERM_PROGRAM", "").lower() == "cmux":
        del out["TERM_PROGRAM"]
    if out.get("PATH"):
        out["PATH"] = os.pathsep.join(
            p
            for p in out["PATH"].split(os.pathsep)
            if ".cmuxterm" not in p
            and "cmux-cli-shims" not in p
            and "cmux.app" not in p.lower()
        )
    return out


def worker_env(env: dict | None = None) -> dict:
    """Least-privilege environment for model workers.

    Provider credentials are forwarded only when their names are explicitly
    listed in ATLAS_WORKER_FORWARD_ENV.
    """
    source = clean_env(env)
    extras = {
        name.strip()
        for name in source.get(WORKER_EXTRA_ENV, "").split(",")
        if ENV_NAME_RE.match(name.strip())
    }
    allowed = set(WORKER_ENV) | set(FORWARDED_ENV) | extras
    local = source.get("ATLAS_PROVIDER_ACTIVE") == "ollama"
    if local:
        # the spawn resolved this worker onto the local endpoint: its provider env reaches the harness, nothing else of the lead's
        allowed |= set(atlas_provider.PROVIDER_ENV_KEYS)
    return {
        key: value
        for key, value in source.items()
        if (key in allowed or key.startswith("LC_"))
        # even when ATLAS_WORKER_FORWARD_ENV names them: a local worker never keeps a cloud route or the account token
        and not (local and key in atlas_provider.UNSET_ENV)
    }


TMUX_TIMEOUT_S = 10
# stderr of a target that no longer exists: terminal for that target, so pollers stop on it
TMUX_GONE = ("can't find window", "can't find session", "no server running", "error connecting")
MUX_LOG_MAX_BYTES = 2 * 1024 * 1024
REAP_DEAD_AFTER_S = 30 * 60  # reap-stale leaves a finished team's dead panes up this long for reading
# every seat exited 0 and its report is on disk, so the panes hold nothing: 5 minutes is one glance at them, and
# longer than a lead takes between the last exit and its own `wait`
REAP_REPORTED_AFTER_S = 5 * 60
MUX_LOG_BACKUPS = 2  # atlas_mux.log.1 (newest) and .2


def _gone(res) -> bool:
    return res.returncode != 0 and any(s in str(res.stderr) for s in TMUX_GONE)


def _rotate_mux_log(log: Path) -> None:
    """Past MUX_LOG_MAX_BYTES: log -> .1 -> .2, the oldest is overwritten."""
    try:
        if log.stat().st_size < MUX_LOG_MAX_BYTES:
            return
        for n in range(MUX_LOG_BACKUPS, 0, -1):
            src = log.with_name(f"{log.name}.{n - 1}") if n > 1 else log
            if src.exists():
                os.replace(src, log.with_name(f"{log.name}.{n}"))
    except OSError:
        pass


def _log_tmux_failure(args, res) -> None:
    """Append one line per failed tmux call to <project>/.atlas/.run/logs/atlas_mux.log. has-session is the
    existence probe (nonzero is the normal answer), so it stays out. Best effort: logging never breaks a spawn."""
    if res.returncode == 0 or args[:1] == ("has-session",):
        return
    try:
        start = Path(
            atlas_paths.sanitize(
                Path(os.environ.get("ATLAS_PROJECT_ROOT") or os.getcwd()).resolve()
            )
        )
        # nearest ancestor with a real .atlas/.run; never create .atlas itself. $HOME, ~/Downloads and bare
        # temp roots are not projects: a stray /tmp/.atlas/.run must not collect logs from every temp cwd.
        root = next(
            (
                p
                for p in (start, *start.parents)
                if (p / ".atlas" / ".run").is_dir()
                and not atlas_paths._is_non_project(str(p))
            ),
            None,
        )
        if root is None:
            return
        log = root / ".atlas" / ".run" / "logs" / "atlas_mux.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        if _gone(res) and "-t" in args[:-1]:
            # once per gone target, across processes: the current log is the memory (bounded by the cap)
            seen = f" -t {shlex.quote(args[args.index('-t') + 1])} "
            if log.exists() and any(
                seen in line and any(s in line for s in TMUX_GONE)
                for line in log.read_text(encoding="utf-8", errors="replace").splitlines()
            ):
                return
        _rotate_mux_log(log)
        with log.open("a", encoding="utf-8") as fh:
            fh.write(
                f"{time.strftime('%FT%T')} tmux {shlex.join(args)[:300]} rc={res.returncode} {str(res.stderr).strip()[:300]}\n"
            )
    except OSError:
        pass


def _tmux(*args: str) -> subprocess.CompletedProcess:
    """Run tmux with a bounded wait. A missing binary or a wedged server comes back as a failed
    CompletedProcess (127 / 124) with a stderr reason, never an exception or a hang."""
    res = _tmux_run(args)
    _log_tmux_failure(args, res)
    return res


def _tmux_run(args) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            ["tmux", *args],
            capture_output=True,
            text=True,
            env=clean_env(),
            timeout=TMUX_TIMEOUT_S,
        )
    except FileNotFoundError:
        return subprocess.CompletedProcess(
            ["tmux", *args], 127, "", "tmux not found on PATH"
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(
            ["tmux", *args], 124, "", f"tmux timed out after {TMUX_TIMEOUT_S}s"
        )


def transport() -> str:
    """The transport forced via ATLAS_COLONY_TRANSPORT=tmux|claude-bg; unforced, tmux whenever it is
    installed (each colony worker gets its own window under session atlas-<run>), else 'claude-bg'."""
    forced = os.environ.get("ATLAS_COLONY_TRANSPORT", "").strip().lower()
    if forced in ("tmux", "claude-bg"):
        return forced
    return "tmux" if atlas_env.find_tmux() else "claude-bg"


CLAUDE_TIMEOUT_S = 30
# line 1 of a successful `claude --bg` run: `backgrounded · <id> · <name>`
_BG_ID_RE = re.compile(r"backgrounded\s+·\s+(\S+)")
# claude agents --json states that mean the background agent is finished
_BG_DONE_STATES = frozenset(("done", "failed", "stopped", "error"))


def _claude(
    *args: str, env: dict | None = None, cwd: str | None = None
) -> subprocess.CompletedProcess:
    """Run the claude CLI with a bounded wait. A missing binary or a hung call comes back as a
    failed CompletedProcess (127 / 124) with a stderr reason, never an exception or a hang."""
    try:
        return subprocess.run(
            ["claude", *args],
            capture_output=True,
            text=True,
            env=clean_env() if env is None else env,
            cwd=cwd,
            timeout=CLAUDE_TIMEOUT_S,
        )
    except FileNotFoundError:
        return subprocess.CompletedProcess(
            ["claude", *args], 127, "", "claude not found on PATH"
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(
            ["claude", *args], 124, "", f"claude timed out after {CLAUDE_TIMEOUT_S}s"
        )


def _claude_workers(root: str) -> list | None:
    """claude-bg workers of `root` from `claude agents --json`: background agents whose cwd is
    this project. None when claude is missing or answers garbage (status then reports none)."""
    res = _claude("agents", "--json")
    if res.returncode != 0:
        return None
    try:
        rows = json.loads(res.stdout)
    except ValueError:
        return None
    if not isinstance(rows, list):
        return None
    real = os.path.realpath(root)
    out = []
    for row in rows:
        if not isinstance(row, dict) or row.get("kind") != "background":
            continue
        if os.path.realpath(str(row.get("cwd") or "")) != real:
            continue
        name = str(row.get("name") or "")
        if name in ("lead", "Sidebar"):
            continue
        state = str(row.get("state") or row.get("status") or "").lower()
        out.append(
            {
                "name": name,
                "dead": 1 if state in _BG_DONE_STATES else 0,
                "pid": row.get("id") or row.get("pid") or "",
                "state": state,
            }
        )
    return out


def pane_env(root: str, name: str) -> dict:
    """Env pinned on every worker pane, whatever the transport: the board contract plus the forwarded lead env."""
    env = {"ATLAS_PROJECT_ROOT": root, "ATLAS_WORKER_NAME": name}
    env.update({k: os.environ[k] for k in FORWARDED_ENV if os.environ.get(k)})
    return env


def pane_command(env: dict, argv: list, unset=()) -> str:
    """`exec env [-u K ...] K=V ... argv`: the pins travel in the command itself, so a shell that resets its env cannot
    drop them; `unset` names variables the pane's own env must not hand the worker."""
    gone = [x for k in unset for x in ("-u", k)]
    return "exec " + shlex.join(["env", *gone, *[f"{k}={v}" for k, v in env.items()], *argv])


def with_token_file(root: str, name: str, pane: str) -> str:
    """Issue `name`'s owner token and rewrite the tmux `pane` command so its shell loads it from a 0600 file and
    unlinks it. The command text, tmux argv, ps and atlas_mux.log carry only the file path, never the token.
    Residual exposure: the file exists on disk until the pane shell starts (owner-only, same user), and the token
    sits in the worker's process env, readable by that user's other processes (the same reach as the secret file)."""
    token = atlas_todo.issue_owner_token(root, name)
    tokens = Path(root) / ".atlas" / ".run" / "tokens"
    tokens.mkdir(parents=True, exist_ok=True)
    fd, path = tempfile.mkstemp(dir=tokens, prefix=f"{name}-", suffix=".token")  # mkstemp creates 0600
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(token)
    quoted = shlex.quote(path)
    assert pane.startswith("exec "), pane
    # expanded by the pane shell before exec, so the pane stays one `exec ...` command
    return f'exec env "ATLAS_OWNER_TOKEN=$(cat {quoted}; rm -f {quoted})" {pane[5:]}'


def _agents_dir(harness: str, override: str | None) -> Path:
    return Path(override) / harness if override else DEFAULT_AGENT_DIRS[harness]


def _frontmatter(path: Path) -> tuple[dict, str]:
    """(fields, body) of a `---` fenced agent file; ({}, "") when absent."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}, ""
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text
    fields = {}
    for line in text[3:end].splitlines():
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if m:
            v = m.group(2).strip()
            if len(v) > 1 and v[0] == v[-1] and v[0] in "\"'":
                v = v[1:-1]  # gen-agents.ts quotes scalars: thinkingLevel: "medium"
            fields[m.group(1)] = v
    return fields, text[text.find("\n", end + 1) + 1 :]


def _omp_config_path() -> Path:
    return Path(
        os.environ.get("ATLAS_MUX_OMP_CONFIG")
        or Path.home() / ".omp" / "agent" / "config.yml"
    )


def _omp_roles(config: Path) -> dict:
    """omp modelRoles as {alias: concrete selector} (simple YAML scan of inline
    scalars); empty on error."""
    roles: dict = {}
    try:
        lines = config.read_text(encoding="utf-8").splitlines()
    except OSError:
        return roles
    inside = False
    for line in lines:
        if re.match(r"^modelRoles:\s*$", line):
            inside = True
            continue
        if inside:
            m = re.match(r"^\s+([A-Za-z0-9_.-]+):[ \t]*(\S.*?)\s*$", line)
            if m:
                roles[m.group(1)] = m.group(2).strip("\"'")
            elif line.strip() and not line.startswith((" ", "\t")):
                break
    return roles


def _patterns(raw: str | None) -> list:
    """Model patterns from a frontmatter value or --model: a JSON list or one scalar."""
    if not raw:
        return []
    try:
        found = json.loads(raw) if raw.startswith("[") else [raw.strip("\"'")]
    except ValueError:
        return []
    return [p for p in found if isinstance(p, str) and p]


def _resolve_omp_model(patterns: list, roles: dict) -> str | None:
    """First pattern omp can take: a concrete selector as-is, or an @role alias
    replaced by its concrete modelRoles value. None when nothing resolves."""
    for p in patterns:
        if not p.startswith("@"):
            return p
        if roles.get(p[1:]):
            return roles[p[1:]]
    return None


def _tier(
    harness: str,
    role: str,
    agents_dir: str | None,
    model: str | None,
    level: str | None,
):
    """(model, level, body, error). `error` names the role and the path searched.

    The definition must yield a model. When it does not (file missing, no `model:`,
    or for omp no pattern that resolves), the caller must pass an explicit --model
    AND the harness tier flag; the explicit model always wins and, for omp, must
    itself resolve to a concrete selector."""
    # codex and pi have no agent files of their own: they read the claude role (body is prepended to the brief)
    def_path = (
        _agents_dir("claude" if harness in ("codex", "pi") else harness, agents_dir)
        / f"{role}.md"
    )
    fields, body = _frontmatter(def_path)
    flag = "--effort" if harness == "claude" else "--thinking"
    fm_level = fields.get("effort" if harness == "claude" else "thinkingLevel") or None
    config: Path | None = None
    patterns: list = []
    if harness == "codex":
        # codex's own config picks the model; --model/--thinking are optional overrides, never required
        fm = fields.get("effort")
        return model or None, level or (fm if fm in CODEX_EFFORTS else None), body, None
    if harness == "claude":
        def_model = fields.get("model") or None
        explicit = model
    elif harness == "pi":
        # Pi has no role table: the claude tier name is a valid `--model` pattern, ATLAS_PI_MODEL_<TIER> pins another.
        tier = fields.get("model") or ""
        def_model = os.environ.get(f"ATLAS_PI_MODEL_{tier.upper()}") or tier or None
        explicit = model
        fm_level = fields.get("effort") or None
    else:
        config = _omp_config_path()
        roles = _omp_roles(config)
        patterns = _patterns(fields.get("model"))
        def_model = _resolve_omp_model(patterns, roles)
        explicit = _resolve_omp_model(_patterns(model), roles) if model else None
        if model and explicit is None:
            return (
                None,
                None,
                body,
                f"tier enforcement: --model {model!r} for role '{role}' resolves to nothing in modelRoles of {config}",
            )
    if def_model:
        return explicit or def_model, level or fm_level, body, None
    if model and level:  # explicit tier overrides a definition that yields no model
        return explicit, level, body, None
    why = (
        f"lists {patterns!r}, none found in modelRoles of {config}"
        if harness == "omp" and patterns
        else "is missing or has no `model:`"
    )
    return (
        None,
        None,
        body,
        (
            f"tier enforcement: no model for role '{role}': {def_path} {why}; "
            f"pass an explicit --model together with {flag}"
        ),
    )


_CODEX_TOOL_SEARCH = re.compile(r'ToolSearch\("select:([^"]*)"\)')


def _codex_body(body: str) -> str:
    """Translate Claude-only agent vocabulary before it reaches a Codex worker."""
    out = _CODEX_TOOL_SEARCH.sub(
        lambda match: "Use the equivalent Codex tools available for: "
        + match.group(1).replace("mcp__plugin_", "mcp__"),
        body,
    )
    return (
        out.replace("ToolSearch", "Codex tool discovery")
        .replace("SendMessage", "collaboration.send_message")
        .replace("TodoWrite", "the available work-state/todo tool")
        .replace("mcp__plugin_", "mcp__")
    )


def _pi_blocked(role: str) -> str:
    return _frontmatter(_agents_dir("claude", None) / f"{role}.md")[0].get("disallowedTools", "")


def _pi_tools(role: str, tools_profile: str | None) -> str:
    """`--tools` of a pi seat. A spawn without a profile follows the role's own `disallowedTools`."""
    if tools_profile is None:
        tools_profile = "read" if re.search(r"\bWrite\b", _pi_blocked(role)) else "edit"
    return atlas_pi_seat.tools(tools_profile)


def _pi_body(body: str) -> str:
    """Claude-only vocabulary to pi's: MCP tools are `mcp__<server>__<tool>` and there is no ToolSearch."""
    out = _CODEX_TOOL_SEARCH.sub(lambda m: "Tools to use when present: " + m.group(1), body)
    out = re.sub(r"mcp__plugin_[A-Za-z0-9-]+_", "mcp__", out)
    return out.replace("ToolSearch", "tool discovery").replace("TodoWrite", "a todo list")


def pi_seat_env(team_id: str, role: str) -> dict:
    """Env of a pi seat beyond the common pins. ATLAS_PI_WORKER stops the atlas pi extension from registering
    its dispatch tool in the seat (pi/agents.ts); ATLAS_PI_AGENT is the seat's agent_type in every hook payload."""
    return {
        "ATLAS_PI_AGENT": f"atlas:{role}",
        **({"ATLAS_PI_CONNECTORS": "none"} if "mcp__plugin_armada_" in _pi_blocked(role) else {}),
        "ATLAS_HARNESS": "pi",
        "ATLAS_TEAM_ID": team_id,
        "ATLAS_PI_WORKER": "1",
        "CLAUDE_PLUGIN_ROOT": str(PLUGIN_ROOT),
    }


def _lead_session(args) -> str:
    """Session id of the lead a seat reports to: the team record's (a held member is launched by `wait`), else env."""
    team = getattr(args, "team", None) or {}
    return (team.get("source") or {}).get("session") or next(
        (os.environ[k] for k in SESSION_ENV if os.environ.get(k)), ""
    )


class PluginNotLoadable(RuntimeError):
    """A claude worker would start `--agent atlas:<role>` with no atlas plugin to resolve it."""


def _claude_config_dir() -> str:
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


def _installed_plugin_names(root: str | None = None) -> set:
    """Installed AND enabled plugin names. Claude Code marks a disabled plugin in settings `enabledPlugins`
    {"<name>@<marketplace>": false}; the install record stays in installed_plugins.json, but `--agent atlas:<role>`
    no longer resolves from it. Scopes merge user < project < local, the later one wins."""
    cfg = _claude_config_dir()
    try:
        data = json.loads(Path(cfg, "plugins", "installed_plugins.json").read_text(encoding="utf-8"))
        names = set((data.get("plugins") or {}).keys())
    except (OSError, ValueError, AttributeError):
        return set()
    base = Path(root or os.getcwd())
    enabled: dict = {}
    for f in (Path(cfg, "settings.json"), base / ".claude" / "settings.json", base / ".claude" / "settings.local.json"):
        try:
            flags = json.loads(f.read_text(encoding="utf-8")).get("enabledPlugins")
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(flags, dict):
            enabled.update(flags)
    return {n for n in names if enabled.get(n) is not False}


def worker_plugin_dir(root: str | None = None) -> str | None:
    """Directory to pass a claude worker as --plugin-dir, or None when atlas is installed and enabled (the worker loads
    the install). Raises PluginNotLoadable when atlas is neither installed nor reachable as a plugin tree: the worker
    would exit 1 with "--agent 'atlas:<role>' not found" while spawn-team reported ok (baseline D4). A disabled
    install counts as not installed."""
    if any(n.split("@", 1)[0] == "atlas" for n in _installed_plugin_names(root)):
        return None
    plugin_root = Path(os.environ.get("CLAUDE_PLUGIN_ROOT") or Path(__file__).resolve().parent.parent)
    if (plugin_root / ".claude-plugin" / "plugin.json").is_file():
        return str(plugin_root)
    raise PluginNotLoadable(
        "claude workers cannot load atlas:<role>: atlas is not in installed_plugins.json and no plugin tree was "
        f"found at {plugin_root}. Install the atlas plugin, or run from the plugin tree so spawn passes --plugin-dir."
    )


def harness_argv(
    harness: str,
    role: str,
    prompt: str,
    model,
    level,
    body: str,
    permission_mode: str,
    omp_extension: str | None = None,
    cwd: str | None = None,
    tools_profile: str | None = None,
    plugin_dir: str | None = None,
) -> list:
    if harness == "codex":
        # exec --json: one JSON event per line (atlas_panefeed renders them).
        sandbox = "read-only" if tools_profile == "read" else "workspace-write"
        argv = [
            "codex",
            "exec",
            "--json",
            "--skip-git-repo-check",
            "-s",
            sandbox,
        ]
        if cwd:
            argv += ["-C", cwd]
        if model:
            argv += ["-m", model]
        if level:
            argv += ["-c", f"model_reasoning_effort={level}"]
        codex_body = _codex_body(body)
        brief = (
            f"You are the atlas:{role} worker.\n\n{codex_body.strip()}\n\n# Task\n{prompt}"
            if codex_body.strip()
            else prompt
        )
        return argv + [brief]
    if harness == "claude":
        # stream-json so the pane shows live tool calls; atlas_panefeed renders it and run-worker keeps the result text
        argv = [
            "claude",
            "-p",
            "--output-format",
            "stream-json",
            "--verbose",
        ]
        if plugin_dir:
            argv += ["--plugin-dir", plugin_dir]
        argv += ["--agent", f"atlas:{role}"]
        if model:
            argv += ["--model", model]
        if level:
            argv += ["--effort", level]
        # --disallowedTools and --allowedTools are variadic: another flag must follow each so it cannot swallow
        # the prompt. A pane worker never dispatches (the lead owns every spawn).
        return argv + [
            "--disallowedTools",
            "Agent,Task",
            "--allowedTools",
            ",".join(worker_allow(tools_profile)),
            "--permission-mode",
            permission_mode,
            prompt,
        ]
    if harness == "pi":
        # pi 1.11.0 docs/cli.md: -p prints the final text and exits (the report hand-back), --thinking takes the
        # claude effort names, `--` ends option parsing. The fixed first line also keeps a task that starts with
        # `@` from being read as a file argument.
        # run-worker adds the saved session (atlas_pi_seat.durable_argv).
        argv = ["pi", "-p", "--tools", _pi_tools(role, tools_profile), "--exclude-tools", atlas_pi_seat.excluded(_pi_blocked(role))]
        if model:
            argv += ["--model", model]
        if level:
            argv += ["--thinking", level]
        return argv + ["--", f"You are the atlas:{role} worker.\n\n{_pi_body(body).strip()}\n\n# Task\n{prompt}"]
    # --mode json: one JSON event per line, so atlas_panefeed renders tool rows like the claude feed
    argv = ["omp", "-p", "--mode", "json"]
    if model:
        argv.append(f"--model={model}")
    if level:
        argv.append(f"--thinking={level}")
    if omp_extension:
        # Pin the worker to one atlas tree. Without this a worker loads whichever atlas omp has installed, which
        # can be an older release than the lead's. --no-extensions keeps discovery from loading a second copy.
        argv += ["--no-extensions", f"--extension={omp_extension}"]
    # In-memory session: with omp's autoResume on, `omp -p` in the lead's cwd resumes the lead's own session
    # (live: the worker reopened it, hit the writer lock and hung on "Working..." until SIGHUP).
    argv.append("--no-session")
    brief = (
        f"You are the atlas:{role} worker.\n\n{body.strip()}\n\n# Task\n{prompt}"
        if body.strip()
        else prompt
    )
    return argv + [brief]


def _validate(args) -> str | None:
    # default on: tmux when installed (detached sessions, the lead need not run inside tmux), else claude-bg
    if os.environ.get("ATLAS_MUX", "").strip().lower() == "off":
        return "mux mode is disabled: ATLAS_MUX=off (unset it, or set ATLAS_MUX=tmux)"
    for label, value in (("run", args.run), ("name", args.name), ("agent", args.agent)):
        if not NAME_RE.match(value or ""):
            return f"invalid {label} {value!r}: use [A-Za-z0-9_-]"
    if args.harness in ("omp", "codex", "pi") and args.effort:
        return f"--effort is a claude flag; {args.harness} workers take --thinking"
    if args.harness == "claude" and args.thinking:
        return "--thinking is an omp/pi flag; claude workers take --effort"
    if not os.path.isfile(args.prompt_file):
        return f"prompt file not found: {args.prompt_file}"
    return None


def _dead_flag(raw: str) -> int:
    """tmux #{window_dead} as 0/1; anything that is not a plain digit string is 0."""
    return _num(int, raw, 0) if raw.isascii() and raw.isdigit() else 0


def _num(kind, raw, default):
    """kind(raw) (int or float), or `default` when raw is not a valid number."""
    try:
        return kind(raw)
    except (ValueError, TypeError):
        return default


def _cfg_int(field: str, raw) -> int:
    """Strict int for team spec / config values: a bad value raises, it is never defaulted."""
    if isinstance(raw, bool) or not isinstance(raw, (int, str)):
        raise ValueError(f"{field}: expected an integer, got {raw!r}")
    try:
        return int(raw)
    except ValueError:
        raise ValueError(f"{field}: expected an integer, got {raw!r}") from None


def _windows(session: str) -> list | None:
    res = _tmux(
        "list-windows",
        "-t",
        session,
        "-F",
        "#{window_name}\t#{window_dead}\t#{pane_pid}",
    )
    if res.returncode != 0:
        return None
    out = []
    for line in res.stdout.splitlines():
        parts = line.split("\t")
        if parts and parts[0]:
            out.append(
                {
                    "name": parts[0],
                    "dead": _dead_flag(parts[1]) if len(parts) > 1 else 0,
                    "pid": parts[2] if len(parts) > 2 else "",
                }
            )
    return out


DEFAULT_PANE_SIZE = "200x50"
HISTORY_LIMIT = 5000  # scrollback lines per pane of an atlas session (tmux default 2000 per pane, unbounded feeds otherwise)


def _lead_size() -> str:
    """WxH of the lead's tmux client, else DEFAULT_PANE_SIZE. Queried with the lead's own env (TMUX set),
    not clean_env, which strips TMUX on purpose."""
    if os.environ.get("TMUX"):
        try:
            out = subprocess.run(
                ["tmux", "display-message", "-p", "#{client_width}x#{client_height}"],
                capture_output=True,
                text=True,
                timeout=TMUX_TIMEOUT_S,
            ).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            out = ""
        if re.fullmatch(r"\d+x\d+", out) and not out.startswith("0"):
            return out
    return DEFAULT_PANE_SIZE


def _open_window(
    session: str, name: str, pane: str, team: dict | None = None
) -> str | None:
    """Create the session when missing and open window `name` in it; an error string or None.
    With `team` (spawn-team) the worker becomes a pane of the team's one tiled window instead.

    Serialised per session by a lock file; a "duplicate session" from tmux (another process
    created it first) just means the session exists."""
    lock = Path(tempfile.gettempdir()) / f"atlas-mux-{session}"
    with atlas_todo._file_lock(lock):
        if team is not None:
            return _open_team_pane(session, name, pane, team)
        if _tmux("has-session", "-t", session).returncode != 0:
            # a detached session is 80x24 unless told otherwise and the branded feed wraps at that width;
            # default-size covers the windows opened later (no client is attached to size them)
            width, height = _lead_size().split("x")
            created = _tmux(
                "new-session",
                "-d",
                "-s",
                session,
                "-n",
                "lead",
                "-x",
                width,
                "-y",
                height,
            )
            if created.returncode != 0 and "duplicate session" not in created.stderr:
                return f"tmux new-session failed: {created.stderr.strip()}"
            _tmux("set-option", "-t", session, "remain-on-exit", "off")
            _tmux("set-option", "-t", session, "history-limit", str(HISTORY_LIMIT))
            _tmux("set-option", "-t", session, "default-size", f"{width}x{height}")
        elif any(w["name"] == name for w in _windows(session) or []):
            return f"name_taken: {name} already runs in {session}"
        res = _tmux("new-window", "-d", "-t", session, "-n", name, pane)
        if res.returncode != 0:
            return f"tmux new-window failed: {res.stderr.strip()}"
        # tag like a team pane so the colony model lists a non-team worker whatever its cwd or registry
        _tmux("set-option", "-p", "-t", f"{session}:{name}", "@atlas_worker", name)
    return None


# ---- team window: every worker a pane of one tiled, atlas-styled window ------------------------------------------
# Catppuccin-Mocha, the palette atlas_panefeed paints the panes with
_BORDER = (
    "#{?pane_active,#[fg=#1e1e2e bg=#cba6f7 bold],#[fg=#cba6f7 bg=#181825]}"
    " ◢◤ #{@atlas_worker} · #{@atlas_role} #[default]"
)
_DEAD = "#[fg=#6c7086] this worker has finished · exit #{pane_dead_status} · reap closes this pane"
# Status counts and clock in plain tmux formats: #{n:} is the length of a per-pane glyph loop, and
# strftime runs over status-right before format expansion, so %s is now and %% a literal % (modulo).
_ELAPSED = "#{e|-|:%s,#{session_created}}"
_COUNTS = (
    "#{n:#{P:#{?pane_dead,,x}}} live · #{n:#{P:#{?pane_dead,x,}}} done · "
    f"◷ #{{e|/|:{_ELAPSED},60}}m#{{e|%%|:{_ELAPSED},60}}s"
)


def _team_window_argv(target: str) -> list:
    """Window options for a team window (set on that window only, never -g)."""
    opts = [
        ("pane-border-status", "top"),
        ("pane-border-lines", "heavy"),
        ("pane-border-format", _BORDER),
        ("pane-border-style", "fg=#45475a"),
        ("pane-active-border-style", "fg=#cba6f7"),
        ("window-style", "fg=#cdd6f4,bg=#11111b"),
        ("window-active-style", "fg=#cdd6f4,bg=#11111b"),
        # a finished worker keeps its pane (and its DONE line) until reap kills the session
        ("remain-on-exit", "on"),
        ("remain-on-exit-format", _DEAD),
    ]
    return [["set-option", "-w", "-t", target, k, v] for k, v in opts]


def _team_session_argv(session: str, rec: dict) -> list:
    """Session options: an atlas status bar for this team session only (never -g)."""
    left = (
        "#[fg=#1e1e2e,bg=#cba6f7,bold] ◢◤ ATLAS #[fg=#cba6f7,bg=#181825,nobold]"
        f" team {rec.get('team_id', '?')} · {rec.get('class', '?')}/{rec.get('effort', '?')} "
    )
    right = (
        "#{P:#{?pane_dead,#{?#{==:#{pane_dead_status},0},#[fg=#a6e3a1]✔,#[fg=#f38ba8]✖},#[fg=#f9e2af]◆}} "
        f"#[fg=#1e1e2e,bg=#94e2d5,bold] {_COUNTS} "
    )
    opts = [
        ("status", "on"),
        ("status-interval", "1"),
        ("status-style", "fg=#cdd6f4,bg=#181825"),
        ("status-left-length", "90"),
        ("status-right-length", "90"),
        ("status-left", left),
        ("status-right", right),
        ("window-status-format", ""),
        ("window-status-current-format", ""),
    ]
    return [["set-option", "-t", session, k, v] for k, v in opts]


# pane title `name [role]`, set by _open_team_pane so `list-panes -F '#{pane_title}'` maps panes to members
TITLE_RE = re.compile(r"^(\S+) \[(.*)\]$")


_gone_sessions: set = set()  # sessions whose last _team_panes probe found nothing there


def _team_panes(session: str) -> list:
    """Worker panes of a team session, by their @atlas_worker pane option."""
    res = _tmux(
        "list-panes",
        "-s",
        "-t",
        session,
        "-F",
        "#{@atlas_worker}\t#{pane_dead}\t#{pane_pid}",
    )
    (_gone_sessions.add if _gone(res) else _gone_sessions.discard)(session)
    if res.returncode != 0:
        return []
    rows = [line.split("\t") for line in res.stdout.splitlines()]
    return [
        {"name": r[0], "dead": _dead_flag(r[1]), "pid": r[2]}
        for r in rows
        if len(r) == 3 and r[0]
    ]


def _team_pane_rows(session: str, root: str) -> list:
    """One row per pane of a team session for `status`: member, role, pane id, pid, liveness, foreground
    command, exit status when dead, last board note kind. Member comes from the @atlas_worker pane option,
    else from the `name [role]` pane title (a harness can rewrite the title, the option survives)."""
    fmt = "\t".join(
        "#{" + k + "}"
        for k in (
            "pane_id",
            "@atlas_worker",
            "@atlas_role",
            "pane_title",
            "pane_pid",
            "pane_dead",
            "pane_dead_status",
            "pane_current_command",
        )
    )
    res = _tmux("list-panes", "-s", "-t", session, "-F", fmt)
    if res.returncode != 0:
        return []
    last = {}
    for rec in atlas_todo.notes(root):
        last[str(rec.get("owner"))] = rec.get("kind") or "note"
    rows = []
    for line in res.stdout.splitlines():
        r = (line.split("\t") + [""] * 8)[:8]
        name, role = r[1], r[2]
        title = TITLE_RE.match(r[3])
        if not name and title:
            name, role = title.group(1), role or title.group(2)
        if not name:
            continue
        dead = _dead_flag(r[5])
        rows.append(
            {
                "name": name,
                "role": role,
                "pane_id": r[0],
                "pid": r[4],
                "dead": dead,
                "command": r[7],
                "exit_status": _num(int, r[6], None)
                if dead and r[6].lstrip("-").isdigit()
                else None,
                "last_note": last.get(name),
            }
        )
    return rows


def _new_team_session(
    session: str, pane: str, rec: dict
) -> subprocess.CompletedProcess:
    """The team session; its first window (named like the session) starts with this worker, no idle shell."""
    width, height = _lead_size().split("x")
    res = _tmux(
        "new-session",
        "-d",
        "-s",
        session,
        "-n",
        session,
        "-x",
        width,
        "-y",
        height,
        "-P",
        "-F",
        "#{pane_id}",
        pane,
        # same tmux command queue as new-session: the option is set before the event loop can reap a worker that
        # exits at once (set afterwards, the lone pane died, the session and server vanished, later splits failed)
        ";",
        "set-option",
        "-w",
        "-t",
        f"{session}:{session}",
        "remain-on-exit",
        "on",
    )
    if res.returncode == 0:
        # session-level: panes opened after this inherit it (the first pane was created by new-session above)
        _tmux("set-option", "-t", session, "history-limit", str(HISTORY_LIMIT))
        for argv in [
            *_team_session_argv(session, rec),
            *_team_window_argv(f"{session}:{session}"),
        ]:
            _tmux(*argv)
    return res


def _split_team_window(
    session: str, name: str, pane: str
) -> subprocess.CompletedProcess:
    res = _tmux(
        "split-window",
        "-d",
        "-t",
        f"{session}:{session}",
        "-P",
        "-F",
        "#{pane_id}",
        pane,
    )
    if res.returncode == 0:
        return res
    # no space left for another pane: overflow into a styled window of its own
    res = _tmux(
        "new-window", "-d", "-t", session, "-n", name, "-P", "-F", "#{pane_id}", pane
    )
    if res.returncode == 0:
        for argv in _team_window_argv(f"{session}:{name}"):
            _tmux(*argv)
    return res


def _team_layout(count: int, width: int) -> str:
    """Side by side while each pane keeps >= 70 cols, else one wide pane over the rest (3) or tiled (4+)."""
    if count < 3:
        return "even-horizontal"
    if (width - 2) // count >= 70:
        return "even-horizontal"
    # ponytail: no tabbed windows; very narrow terminals with 4+ workers still get tiled.
    return "main-horizontal" if count == 3 else "tiled"


def _relayout_team(session: str) -> None:
    win = f"{session}:{session}"
    res = _tmux("list-panes", "-t", win, "-F", "#{window_width}")
    widths = (
        [_num(int, w, 1) for w in res.stdout.split() if w.isdigit()]
        if res.returncode == 0
        else []
    )
    width = widths[0] if widths else _num(int, _lead_size().split("x")[0], 80)
    _tmux("select-layout", "-t", win, _team_layout(max(1, len(widths)), width))


def _open_team_pane(session: str, name: str, pane: str, team: dict) -> str | None:
    """Team mode of _open_window (caller holds its lock): a tiled pane tagged @atlas_worker/@atlas_role."""
    if _tmux("has-session", "-t", session).returncode != 0:
        res = _new_team_session(session, pane, team.get("rec") or {})
    elif any(p["name"] == name for p in _team_panes(session)):
        return f"name_taken: {name} already runs in {session}"
    else:
        res = _split_team_window(session, name, pane)
    if res.returncode != 0:
        return f"tmux team pane failed: {res.stderr.strip()}"
    pane_id = res.stdout.strip()
    _tmux("set-option", "-p", "-t", pane_id, "@atlas_worker", name)
    _tmux("set-option", "-p", "-t", pane_id, "@atlas_role", str(team.get("role") or ""))
    _tmux("select-pane", "-t", pane_id, "-T", f"{name} [{team.get('role') or ''}]")
    _relayout_team(session)
    dead = _tmux(
        "display-message", "-p", "-t", pane_id, "#{pane_dead} #{pane_dead_status}"
    )
    state = dead.stdout.split()
    if dead.returncode == 0 and len(state) == 2 and state[0] == "1" and state[1] != "0":
        return f"tmux team pane {name} died at spawn (exit {state[1]}); see .atlas/.run/logs/atlas_mux.log"
    return None


def _bg_log_tail(pid: str) -> str:
    """Recent terminal output of a running claude-bg worker (`claude logs <id>`, verified live:
    it streams while the agent runs and claude clears the buffer on exit — a finished worker's
    report reaches the board as its own note instead). Same tail shape as the pane capture."""
    res = _claude("logs", str(pid))
    if res.returncode != 0:
        return ""
    return _report(
        [t for t in res.stdout.splitlines() if t.strip() and not NOISE_RE.match(t)]
    )


def _todo_script() -> Path:
    """atlas_todo.py as the plugin root names it, symlinks NOT followed: resolve() turned the ~/.claude/plugins
    link into a source-tree path the worker's settings deny reading, so workers skipped the note protocol."""
    root = (os.environ.get("CLAUDE_PLUGIN_ROOT") or "").strip()
    if root and (Path(root) / "scripts" / "atlas_todo.py").is_file():
        return Path(root) / "scripts" / "atlas_todo.py"
    return Path(os.path.abspath(__file__)).with_name("atlas_todo.py")


def _bg_brief(prompt: str, root: str, name: str, chan: str, lead: str) -> str:
    """Task prompt + the board report contract. A pane worker gets its ONE report note posted by
    the run-worker wrapper watching its output; a claude-bg agent has no wrapper, so the note
    command travels in the brief itself (same C2 shape: report block, then the exit line). The
    note is the transport of record; when the lead exported ATLAS_LEAD_AGENT, one env-gated
    paragraph adds a best-effort SendMessage native wake (unset = byte-identical brief), and a
    truthy ATLAS_TASKS_MIRROR adds an opt-in TaskCreate board-mirror paragraph the same way."""
    todo = _todo_script()
    note_cmd = (
        f"python3 {todo} note --root {shlex.quote(root)} --channel {shlex.quote(chan)} "
        f"--owner {shlex.quote(name)} --to {shlex.quote(lead or 'lead')} --kind report "
        "'<report>'"
    )
    wake = ""
    if (os.environ.get("ATLAS_LEAD_AGENT") or "").strip():
        wake = (
            "If the env var ATLAS_LEAD_AGENT is set to your lead's session name and ListAgents "
            "shows it, send the same report text via SendMessage (to: that name) immediately "
            "after posting the note. If a send fails, skip it: the board note is the record. Skip entirely when unset or not "
            "listed.\n\n"
        )
    mirror = ""
    if (os.environ.get("ATLAS_TASKS_MIRROR") or "").strip().lower() in (
        "1",
        "true",
        "on",
    ):
        mirror = (
            "If a TaskCreate tool is available to you, mirror the board item you claim: "
            'TaskCreate with subject "[<phase>] <content>" at claim time and mark it '
            "completed when you post your completion. The atlas board remains the source "
            "of truth.\n\n"
        )
    return (
        f"{prompt}\n\n# Atlas worker report contract\n"
        "When the task ends, post exactly ONE report note to the atlas board by running this "
        "shell command, with <report> replaced by your STATUS..NEXT report block whose LAST line "
        "is `exit <code>` (`exit 0` on success, otherwise `exit 1 [failed: reason]`):\n\n"
        f"    {note_cmd}\n\n"
        f"{wake}"
        f"{mirror}"
        "Post that one report note when you finish; a short progress note at a milestone is welcome."
    )


def _spawn_claude_bg(args, root: str, chan: str, model, level, session: str, prov: dict | None = None) -> int:
    """claude-bg transport: `claude --bg` supervises the worker itself — no pane, no run-worker
    wrapper. Status/kill go through `claude agents --json` / `claude stop`."""
    prompt = Path(args.prompt_file).read_text(encoding="utf-8")
    lead = (os.environ.get("ATLAS_LEAD_NAME") or "").strip() or str(
        (atlas_todo.get_channel(root, chan) or {}).get("lead") or "lead"
    )
    argv = [
        "--bg",
        "--name",
        args.name,
        "--agent",
        f"atlas:{args.agent}",
        *(["--plugin-dir", pd] if (pd := _claude_plugin_dir("claude")) else []),
        # accept cross-session inbound: the lead's SendMessage must not be parked on a
        # permission-class mismatch (the interactive lead runs the accepting side); the
        # allow rules cover the brief's two mandatory actions (board-note Bash call,
        # claude-mem MCP search) so an unattended worker never prompts on them
        # plus worker_allow(tools_profile): the same scoped rules a pane worker gets via --allowedTools,
        # so a dontAsk claude-bg worker can run its verification commands
        "--settings",
        json.dumps(
            {
                "crossSessionInbound": "accept",
                "permissions": {
                    "allow": [
                        "Bash(python3 *atlas_todo.py*)",
                        "mcp__claude_mem_mcp_search",
                        *worker_allow(getattr(args, "tools_profile", None)),
                    ]
                },
            },
            separators=(",", ":"),
        ),
    ]
    if model:
        argv += ["--model", model]
    if level:
        argv += ["--effort", level]
    argv += [
        # unattended-safe by default: without a caller mode, dontAsk auto-denies prompts
        # (allow rules still run) instead of hanging; explicit --permission-mode passes through
        "--permission-mode",
        args.permission_mode or "dontAsk",
        _bg_brief(prompt, root, args.name, chan, lead),
    ]
    env = dict(worker_env(), ATLAS_PROJECT_ROOT=root, ATLAS_WORKER_NAME=args.name, **_lease_env(root, getattr(args, "run", None)))
    if prov and prov.get("provider") == "ollama":
        env = atlas_provider.apply_env(env, prov)
    # subprocess env= keeps the token out of argv; it is never in FORWARDED_ENV or the brief
    env["ATLAS_OWNER_TOKEN"] = atlas_todo.issue_owner_token(root, args.name)
    res = _claude(*argv, env=env, cwd=os.path.abspath(args.cwd) if args.cwd else root)
    found = _BG_ID_RE.search(res.stdout)
    if res.returncode != 0 or not found:
        atlas_todo.leave(root, chan, args.name)
        return _emit(
            {
                "ok": False,
                "error": (
                    res.stderr.strip()
                    or res.stdout.strip()
                    or f"claude --bg failed ({res.returncode})"
                ),
            },
            1,
        )
    agent_id = found.group(1)
    # the claude session id is a hex string: it goes in the string-handle slot (pid= would int() it)
    atlas_todo.set_member_handles(root, args.name, chan or None, pane_id=agent_id)
    return _emit(
        {
            "ok": True,
            "session": session,
            "name": args.name,
            "harness": args.harness,
            "agent": args.agent,
            "model": model,
            "level": level,
            "agent_id": agent_id,
            "transport": "claude-bg",
            "board": str(Path(root) / BOARD_REL / f"{args.name}.jsonl"),
        }
    )


def _phase_refusal(root: str, session: str | None, roles: list) -> str | None:
    """Deny text from the phase ledger (spec 4F), or None to allow. Skipped for a worker seat and under
    ATLAS_PHASE_GATE=off; fail-open on any error, because the spawn must never die on a gate bug."""
    try:
        import atlas_phase

        if os.environ.get("ATLAS_WORKER_NAME") or atlas_env.knob_off("ATLAS_PHASE_GATE"):
            return None
        sid = session or next((os.environ[k] for k in SESSION_ENV if os.environ.get(k)), None)
        return atlas_phase.check_spawn(root, sid, roles) if sid else None
    except Exception:
        return None


def cmd_spawn(args) -> int:
    error = _validate(args)
    if error:
        return _emit({"ok": False, "error": error}, 2)
    root = _root(args)
    # A team member is launched through here too; spawn-team already checked the team as a whole (a held
    # verifier is released after the workers exit, at a phase the ledger has not reached), so only a direct spawn checks.
    if getattr(args, "team", None) is None and (text := _phase_refusal(root, None, [args.agent])):
        return _emit({"ok": False, "error": text}, 2)
    args.cwd = args.cwd or _workdir(args)  # the seat edits the lead's checkout, not the (mapped) state root
    _note_run(root, args.run, args.name)
    # Lead side: this process runs in the lead's env, so the worker joins the lead's channel
    # here; a worker never registers itself (an inherited env grants no membership).
    chan = atlas_todo.register_member(root, args.name)
    try:
        return _spawn_registered(args, root, chan)
    except BaseException:
        # Any raise between register and a live pane (_open_window, atlas_seats, ...) would strand a pane-less member.
        atlas_todo.leave(root, chan, args.name)
        raise


def _spawn_registered(args, root: str, chan) -> int:
    session = _session(args.run)
    want = getattr(args, "provider", None)
    prov = None
    if args.harness == "claude":
        try:
            # an explicit `ollama` request carries its Ollama model in --model; any other --model is a Claude model
            prov = atlas_provider.resolve(args.agent, args.model if want == "ollama" else None, want)
        except atlas_provider.ProviderRefused as exc:
            atlas_todo.leave(root, chan, args.name)
            return _emit({"ok": False, "error": str(exc)}, 2)
        atlas_provider.record_launch(prov)
    model, level, _, tier_error = _tier(
        args.harness,
        args.agent,
        args.agents_dir,
        None if want == "ollama" else args.model,
        args.effort or args.thinking,
    )
    if tier_error:
        atlas_todo.leave(root, chan, args.name)
        return _emit({"ok": False, "error": tier_error}, 2)
    ollama = prov if prov and prov["provider"] == "ollama" else None
    if ollama:
        model = ollama["model"]
    use = transport()
    if use == "claude-bg":
        if args.harness == "claude":
            return _spawn_claude_bg(args, root, chan, model, level, session, prov)
        if args.harness == "codex":
            atlas_todo.leave(root, chan, args.name)
            return _emit(
                {
                    "ok": False,
                    "error": "codex requires tmux for background workers; claude-bg is Claude-only",
                },
                1,
            )
        use = "tmux"  # omp and pi workers keep panes
    # Session creation, the name check and new-window run under one lock (_open_window):
    # parallel spawns of one run raced check-then-create and 7 of 8 failed.
    worker = [
        sys.executable,
        str(Path(__file__).resolve()),
        "run-worker",
        "--run",
        args.run,
        "--name",
        args.name,
        "--harness",
        args.harness,
        "--agent",
        args.agent,
        "--prompt-file",
        os.path.abspath(args.prompt_file),
        "--root",
        root,
        "--cwd",
        os.path.abspath(args.cwd or root),  # no work directory (older record, direct call): the state root
        # pane default stays acceptEdits (only the claude-bg transport defaults dontAsk)
        "--permission-mode",
        args.permission_mode or "acceptEdits",
    ]
    if args.agents_dir:
        worker += ["--agents-dir", args.agents_dir]
    if getattr(args, "tools_profile", None):
        worker += ["--tools-profile", args.tools_profile]
    if getattr(args, "resume", False):
        worker += ["--resume"]
    if model:
        worker += ["--model", model]
    if level:
        worker += ["--effort" if args.harness == "claude" else "--thinking", level]
    # tmux panes inherit the tmux SERVER env, not this client's, so the test-only
    # override env var is forwarded as a flag.
    override = args.command_override or os.environ.get("ATLAS_MUX_WORKER_CMD")
    if override:
        worker += ["--command-override", override]
    # Same reason: the omp extension pin set in the lead's env would be lost, so it travels as a flag too.
    extension = args.omp_extension or os.environ.get("ATLAS_MUX_OMP_EXTENSION")
    if extension and args.harness == "omp":
        worker += ["--omp-extension", os.path.abspath(extension)]
    # Lead env a pane would silently lose, forwarded by name: ATLAS_DB (workers would write a different database) and
    # ATLAS_GATE (a gate the lead switched off would come back on). An allowlist, never a copy of the lead's environment.
    forwarded = [f"{k}={os.environ[k]}" for k in FORWARDED_ENV if os.environ.get(k)]
    unset = []
    if args.harness == "pi" and (lead_session := _lead_session(args)):
        forwarded.append(f"ATLAS_LEAD_SESSION={lead_session}")
    if ollama:
        # a tmux pane inherits the tmux server's env, not this client's: the provider env travels in the pane
        # command, and the account token is removed so the CLI cannot silently fall back to it
        worker += ["--provider", "ollama"]
        forwarded += [f"{k}={v}" for k, v in ollama["env"].items()]
        unset = [x for pair in (("-u", k) for k in ollama["unset"]) for x in pair]
        # a token the lead listed in ATLAS_WORKER_FORWARD_ENV is the Claude relaunch's only auth: park it under a
        # name worker_env() drops, so the Ollama attempt never sees it and _relaunch_on_claude puts it back
        listed = {n.strip() for n in os.environ.get(WORKER_EXTRA_ENV, "").split(",")}
        forwarded += [f"{FAILOVER_STASH}{k}={os.environ[k]}" for k in ollama["unset"] if k in listed and os.environ.get(k)]
    pane = (
        "exec "
        + (shlex.join(["env", *unset, *forwarded]) + " " if forwarded or unset else "")
        + shlex.join(worker)
    )
    team = getattr(args, "team", None)
    failure = _open_window(
        session,
        args.name,
        with_token_file(root, args.name, pane),
        {"rec": team, "role": args.agent} if team else None,
    )
    if failure:
        _sweep_tokens(root, [args.name])  # the window never started, so nothing will read and remove the token file
        atlas_todo.leave(root, chan, args.name)
        return _emit({"ok": False, "error": failure}, 1)
    return _emit(
        {
            "ok": True,
            "session": session,
            "name": args.name,
            "harness": args.harness,
            "agent": args.agent,
            "model": model,
            "level": level,
            **({"provider": prov["provider"], **({"fallback": prov["fallback"]} if prov["fallback"] else {})} if prov else {}),
            "board": str(Path(root) / BOARD_REL / f"{args.name}.jsonl"),
        }
    )


def _classify(output: str, code: int) -> tuple[int, str | None]:
    """(recorded exit code, failure reason). Output evidence beats a zero exit."""
    for pattern, reason in FAIL_SIGNS:
        m = pattern.search(output)
        if m:
            return 1, reason.format(agent=m.group(1) if m.groups() else "")
    if code != 0:
        return code, "nonzero exit"
    return 0, None


def _claude_plugin_dir(harness: str, root: str | None = None) -> str | None:
    """--plugin-dir for a claude worker; None for other harnesses, an installed atlas, or an unreachable tree
    (spawn already refused that case up front, a direct run-worker just runs and fails with the classified reason)."""
    if harness != "claude":
        return None
    try:
        return worker_plugin_dir(root)
    except PluginNotLoadable:
        return None


def cmd_run_worker(args) -> int:
    root = os.path.abspath(args.root)
    try:
        os.getcwd()
    except FileNotFoundError:
        # The pane inherited a deleted directory (a tmux server started in a since-removed worktree):
        # every later os.getcwd() would raise and the worker died at spawn with a bare FileNotFoundError.
        os.chdir(root)
    prompt = Path(args.prompt_file).read_text(encoding="utf-8")
    override = args.command_override or os.environ.get("ATLAS_MUX_WORKER_CMD")
    if override:
        argv = ["/bin/sh", "-c", override]
    else:
        model, level, body, tier_error = _tier(
            args.harness,
            args.agent,
            args.agents_dir,
            args.model,
            args.effort or args.thinking,
        )
        if tier_error:
            return _emit({"ok": False, "error": tier_error}, 2)
        argv = harness_argv(
            args.harness,
            args.agent,
            prompt,
            model,
            level,
            body,
            args.permission_mode,
            args.omp_extension,
            os.path.abspath(args.cwd or root),
            getattr(args, "tools_profile", None),
            _claude_plugin_dir(args.harness, root),
        )
    env = dict(worker_env(), ATLAS_PROJECT_ROOT=root, ATLAS_WORKER_NAME=args.name, **_lease_env(root, getattr(args, "run", None)))
    if args.harness == "pi":
        env.update(pi_seat_env(args.run, args.agent))
        if not override:
            argv = atlas_pi_seat.durable_argv(argv, atlas_pi_seat.run_dir(args.cwd or root, args.run, args.name), getattr(args, "resume", False))
    channel = (os.environ.get("ATLAS_CHANNEL") or "").strip()
    lead = (os.environ.get("ATLAS_LEAD_NAME") or "").strip()
    if not channel:
        mine = atlas_todo.channels_of(root, args.name)
        channel = mine[-1] if mine else ""
    if not lead and channel:
        lead = str((atlas_todo.get_channel(root, channel) or {}).get("lead") or "")
    lead = lead or "lead"
    log_path = Path(root) / ".atlas" / ".run" / "logs" / f"{args.name}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log = log_path.open("w", encoding="utf-8")
    local = env.get("ATLAS_PROVIDER_ACTIVE") == "ollama"  # a local endpoint can die under a running worker
    fail = {"kind": None, "retries": 0}
    feed = atlas_panefeed.Feed(
        args.name,
        args.agent,
        args.run,
        channel,
        prompt,
        calls_file=log_path.with_suffix(".tool.json"),
    )

    def finish(code: int, tail: str, reason: str | None = None) -> int:
        """The ONE board note of this run: the report block + exit line (contract C2)."""
        feed.finish(code)
        exit_line = f"exit {code}" + (f" [failed: {reason}]" if reason else "")
        body = f"{tail}\n{exit_line}" if tail else exit_line
        # the full final message goes to board/reports/<worker>-<ns>.txt whatever its size and transport: the
        # board row is cut at the note cap, the lead reads this one file
        # a lock timeout or disk error on the board must not swallow the exit: the log always gets the line
        log.write(f"{exit_line}\n")
        try:
            rec = atlas_todo.note(
                root,
                args.name,
                body,
                to=lead,
                channel=channel or None,
                kind="report",
                report_file=atlas_todo._save_full_report(root, args.name, body) if tail else None,
            )
            home = rec.get("channel") or channel
            if home:
                atlas_todo.mark_finished(root, args.name, code)
                atlas_todo.leave(root, home, args.name)
        except Exception as exc:  # noqa: BLE001  (every board failure is logged, none may skip log.close)
            log.write(f"board note failed: {exc}\n")
        log.close()
        return code

    log.write(f"$ {shlex.join(argv)}\n")
    log.flush()
    # guaranteed start note: the board shows the worker even when the model skips its own
    # (not repeated on the relaunch after a provider failure: the first attempt's note stands)
    if not getattr(args, "failover_from", None):
        try:
            atlas_todo.note(
                root,
                args.name,
                f"start: {args.agent} worker {args.name} running",
                to=lead,
                channel=channel or None,
                kind="start",
            )
        except OSError as exc:
            log.write(f"start note failed: {exc}\n")
    feed.start()
    state = {"proc": None, "over": False}

    def _killed(signum, _frame):
        raise SystemExit(128 + signum)

    # tmux kill-window sends SIGHUP; kill/stop send SIGTERM. Installed before Popen so a signal in the
    # spawn window is not lost, and the child runs in its own session so killpg reaches its whole group.
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, _killed)
    try:
        proc = subprocess.Popen(
            argv,
            cwd=args.cwd or root,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            start_new_session=True,
        )
    except OSError as exc:
        log.write(f"spawn failed: {exc}\n")
        return finish(127, f"spawn failed: {exc}", "spawn error")
    state["proc"] = proc
    atlas_todo.set_member_handles(root, args.name, channel or None, pid=proc.pid)
    assert proc.stdout is not None

    def _kill_over_budget():
        """Grace is up: save the worker's uncommitted edits, then kill its group."""
        state["over"] = True
        state["salvage"] = _salvage_patch(root, args.cwd or root, f"{args.run}-{args.name}")
        _kill_group(proc)

    def _over_budget():
        grace_s = _worker_grace_s()
        if not grace_s:
            return _kill_over_budget()
        msg = f"over budget ({budget_min} min): {grace_s}s grace to commit and report, then the process group is killed"
        with contextlib.suppress(OSError, ValueError):  # the log may already be closed on a racing exit
            log.write(msg + "\n")
            log.flush()
        try:
            atlas_todo.note(root, args.name, msg, to=lead, channel=channel or None)
        except Exception as exc:  # noqa: BLE001  (a board failure must not skip the kill)
            with contextlib.suppress(OSError, ValueError):
                log.write(f"budget warning note failed: {exc}\n")
        kill_timer = threading.Timer(grace_s, _kill_over_budget)
        kill_timer.daemon = True
        state["kill_timer"] = kill_timer
        kill_timer.start()

    budget_min = _worker_budget_min()
    timer = threading.Timer(budget_min * 60, _over_budget) if budget_min else None
    if timer:
        timer.daemon = True
        timer.start()
    lines: list[str] = []
    evidence: list[str] = []
    end: dict = {}
    try:
        for raw in _seat_lines(proc, end):
            log.write(raw if raw.endswith("\n") else raw + "\n")
            log.flush()
            text = raw.rstrip("\n")
            fresh = _feed_line(text, feed)
            # pi ends a run once per try: a reply the Stop gate sent back, then the repaired one. The last is the report.
            lines = fresh if fresh and args.harness == "pi" and text.startswith("{") else lines + fresh
            evidence += _evidence_line(text)
            if local and atlas_provider.stream_failed(raw, fail):
                _kill_group(proc)  # the CLI retries a dead endpoint up to 300 times and never exits
                break
        if fail["kind"] and proc.wait() != 0:
            # one relaunch on Claude, the Ollama attempt's log kept beside the new one
            log.write(f"provider failover: ollama {fail['kind']}; relaunching on claude\n")
            log.close()
            feed.finish(proc.returncode)
            return _relaunch_on_claude(args, fail["kind"], log_path)
        if "code" in end and timer:
            timer.cancel()  # the report is in: the budget no longer applies
        own_exit = _end_seat(proc)
        if state["over"] and "code" not in end:
            log.write(f"over budget ({budget_min} min): process group killed\n")
            salvage = state.get("salvage")
            tail = _report(lines) + (f"\nsalvage patch: {salvage}" if salvage else "")
            return finish(124, tail, "over budget")
        # classify error events and the harness's own plain output only: the worker's result prose
        # (it may cite `foo.py:402` or say "401") must not trip the 402/401 signs
        head = evidence[: next((i for i, t in enumerate(evidence) if t.startswith("STATUS:")), len(evidence))]
        seen = [t for t in head if not NOISE_RE.match(t)]
        # a result that was read decides the status: the process may have been ended by us after it
        code, reason = _classify("\n".join(seen), end.get("code", proc.returncode) if own_exit is None else own_exit)
    except (SystemExit, KeyboardInterrupt) as exc:
        code = getattr(exc, "code", 130)
        code = code if isinstance(code, int) else 130
        _kill_group(proc)
        return finish(code, _report(lines), f"killed by signal {code - 128}")
    finally:
        if timer:
            timer.cancel()
        if state.get("kill_timer"):
            state["kill_timer"].cancel()
    finish(code, _report(lines), reason)
    _linger(feed, root, args.run, args.name, code)
    return code


WAIT_MARGIN_S = 30  # past budget and grace before `wait` closes a pane
SEAT_QUIET_S = 5.0  # how long a finished or exited seat may still write before we stop reading


def _seat_lines(proc, end: dict):
    """The seat's output lines, without waiting for end of file: any child that inherited stdout holds it open.
    Stops SEAT_QUIET_S after the final `result` event, or after the process has exited. A `result` is not final
    while `claude -p` still lists background tasks (system/background_tasks_changed): their notification starts
    another turn. `end["code"]` gets the final result's exit status."""
    lines: queue.Queue = queue.Queue()

    def pump():
        with contextlib.suppress(OSError, ValueError):
            for raw in proc.stdout:
                lines.put(raw)
        lines.put(None)

    threading.Thread(target=pump, daemon=True).start()
    pending, deadline, exited_at = False, None, None
    while True:
        try:
            raw = lines.get(timeout=0.2)
        except queue.Empty:
            raw = ""
        if raw is None:
            return
        if raw:
            event = atlas_panefeed.parse_line(raw) or {}
            kind, sub = event.get("type"), event.get("subtype")
            if kind == "system" and sub == "background_tasks_changed":
                pending = bool(event.get("tasks"))
            elif kind == "result":
                if not pending:
                    deadline = time.monotonic() + SEAT_QUIET_S
                    end["code"] = 1 if event.get("is_error") or sub != "success" else 0
            elif kind in ("assistant", "user") or (kind == "system" and sub == "init"):
                deadline = None  # another turn began
                end.pop("code", None)
            yield raw
        if exited_at is None and proc.poll() is not None:
            exited_at = time.monotonic()
        now = time.monotonic()
        if (deadline and now >= deadline) or (exited_at and now >= exited_at + SEAT_QUIET_S):
            return


def _end_seat(proc) -> int | None:
    """End the seat's process group: the CLI if it is still up, and any child it left behind. Returns the CLI's
    exit code when it exited on its own, None when it had to be ended."""
    try:
        own = proc.wait(timeout=1)
    except subprocess.TimeoutExpired:
        own = None
    _kill_group(proc)
    try:
        proc.wait(timeout=SEAT_QUIET_S)
    except subprocess.TimeoutExpired:
        _kill_group(proc, signal.SIGKILL)
        proc.wait()
    return own


def _worker_grace_s() -> int:
    """Seconds a worker gets after its budget warning before the kill (ATLAS_WORKER_GRACE_S, default 120); 0 kills at once."""
    try:
        return max(0, int(os.environ.get("ATLAS_WORKER_GRACE_S", "120")))
    except ValueError:
        return 120


def _salvage_patch(root: str, cwd: str, label: str) -> str | None:
    """Write the worker's uncommitted tracked diff plus a list of untracked paths to
    <root>/.atlas/.run/salvage/<label>.patch and return that path; None when cwd is not a git repo or nothing changed."""
    def git(*a: str) -> str | None:
        try:
            r = subprocess.run(["git", "-C", cwd, *a], capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            return None
        return r.stdout if r.returncode == 0 else None

    diff = git("diff", "HEAD")
    if diff is None:
        return None
    untracked = (git("ls-files", "--others", "--exclude-standard") or "").splitlines()
    if not diff.strip() and not untracked:
        return None
    out = Path(root) / ".atlas" / ".run" / "salvage" / f"{label}.patch"
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        tail = "".join(f"# untracked: {p}\n" for p in untracked)
        out.write_text(diff + ("\n" if diff and tail else "") + tail, encoding="utf-8")
    except OSError:
        return None
    return str(out)


def _kill_group(proc, sig=signal.SIGTERM) -> None:
    """Signal the worker's whole process group (it runs in its own session); fall back to the child alone."""
    try:
        os.killpg(proc.pid, sig)
    except (ProcessLookupError, PermissionError, OSError):
        with contextlib.suppress(OSError):
            proc.send_signal(sig)


def _evidence_line(text: str) -> list[str]:
    """The lines of one output line that may classify a failure: plain harness text and error events, never the
    result/agent message prose."""
    event = atlas_panefeed.parse_line(text)
    if event is None:
        return [text] if text.strip() else []
    item = event.get("item")
    if event.get("type") == "atlas_run_end":  # pi/durable-worker.mjs: how the seat's run ended
        return [t for t in str(event.get("error") or "").splitlines() if t.strip()]
    if event.get("type") in ("result", "agent_end") or (isinstance(item, dict) and item.get("type") == "agent_message"):
        return []
    return _omp_error_lines(event)


def _relaunch_on_claude(args, kind: str, log_path: Path) -> int:
    """run-worker's second attempt after its Ollama endpoint failed: the provider env leaves the process, the
    Ollama model leaves the argv, and the fallback is counted as runtime_<kind>. Only reached from a local worker,
    and the relaunch is no longer local, so it cannot loop. The pane unset the account token on purpose; a token
    named in ATLAS_WORKER_FORWARD_ENV was stashed by the pane and is restored here, so the relaunch can authenticate."""
    for key in [k for k in os.environ if k.startswith(FAILOVER_STASH)]:
        os.environ[key[len(FAILOVER_STASH):]] = os.environ.pop(key)
    try:
        os.replace(log_path, log_path.with_name(log_path.stem + ".ollama.log"))
    except OSError:
        pass
    for key in atlas_provider.PROVIDER_ENV_KEYS:
        os.environ.pop(key, None)
    atlas_provider.record_launch(
        atlas_provider.runtime_fallback({"requested": getattr(args, "provider", None) or "ollama", "model": args.model}, kind)
    )
    again = copy.copy(args)
    again.model, again.provider, again.failover_from = None, "claude", kind
    return cmd_run_worker(again)


def _feed_line(text: str, feed=None) -> list[str]:
    """Show one worker output line in the pane feed; return the lines that count as the worker's output
    (report/classify input)."""
    feed = feed or atlas_panefeed.Feed(live=False)
    event = atlas_panefeed.parse_line(text)
    if event is None:
        feed.text(text)
        return [text] if text.strip() else []
    feed.event(event)
    if event.get("type") == "atlas_run_end" and not event.get("replayed"):
        return [t for t in str(event.get("error") or "").splitlines() if t.strip()]  # agent_end showed the report
    if event.get("type") not in ("result", "agent_end", "atlas_run_end"):
        return _omp_error_lines(event)
    body = atlas_panefeed.result_text(event)
    feed.report(body)
    return [t for t in body.splitlines() if t.strip()]


def _omp_error_lines(event: dict) -> list[str]:
    """omp json mode reports a failed model call as an assistant message_end with `errorMessage`; surface it
    as an output line so _classify still sees the 402/not-found signs the plain-text mode printed."""
    kind = event.get("type")
    item = event.get("item")
    if (
        kind == "item.completed"
        and isinstance(item, dict)
        and item.get("type") == "agent_message"
    ):
        # codex exec --json: every agent message is output; the last one carries the STATUS report
        return [t for t in str(item.get("text") or "").splitlines() if t.strip()]
    if kind in (
        "turn.failed",
        "error",
    ):  # classify sees 401/402/model-not-found in the failure text
        err = event.get("error")
        if not isinstance(err, dict):
            err = event
        return [str(err.get("message") or "")]
    msg = event.get("message") if kind == "message_end" else None
    err = msg.get("errorMessage") if isinstance(msg, dict) else None
    return [err] if isinstance(err, str) and err.strip() else []


def _report(lines: list[str]) -> str:
    """Report block (first `STATUS:` line to the end), else the last 20 non-noise lines."""
    for i, t in enumerate(lines):
        if t.startswith("STATUS:"):
            return "\n".join(lines[i:])
    return "\n".join([t for t in lines if not NOISE_RE.match(t)][-20:])


RUNS_REL = Path(".atlas") / ".run" / "runs"


def _note_run(root: str, run: str, name: str) -> None:
    """Remember that `name` was spawned into `run` (one name per line): status/kill tell a run that ended from one
    that never existed, and status shows only this run's board. Best effort: a read-only tree just loses it."""
    try:
        path = Path(root) / RUNS_REL / run
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(name + "\n")
    except OSError:
        pass


def _run_trace(root: str, run: str) -> set | None:
    """Worker names recorded for `run` (spawn marker plus its team record, live or archived); None when the run
    left no trace at all."""
    names, seen = set(), False
    try:
        names |= {row.strip() for row in (Path(root) / RUNS_REL / run).read_text(encoding="utf-8").splitlines() if row.strip()}
        seen = True
    except OSError:
        pass
    for rec_path in (_team_dir(root) / f"{run}.json", _team_dir(root) / "archive" / f"{run}.json"):
        try:
            names |= {m["name"] for m in json.loads(rec_path.read_text(encoding="utf-8")).get("members", [])}
            seen = True
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return names if seen else None


def _board_exits(root: Path, only: set | None = None) -> list:
    board = []
    for path in sorted((root / BOARD_REL).glob("*.jsonl")):
        if only is not None and path.stem not in only:
            continue
        exit_code = None
        try:
            for line in path.read_text(encoding="utf-8").splitlines():
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                m = (
                    EXIT_NOTE_RE.search(str(rec.get("text", "")))
                    if isinstance(rec, dict)
                    else None
                )
                if m:
                    exit_code = int(m.group(1))
        except OSError:
            continue
        board.append({"name": path.stem, "path": str(path), "exit": exit_code})
    return board


def cmd_status(args) -> int:
    session = _session(args.run)
    root = Path(_root(args))
    use = transport()
    if use == "claude-bg":
        rows = _claude_workers(_workdir(args)) or []  # claude-bg workers are grouped by the directory they run in
        # a running worker's terminal output: `claude logs <id>` (the pane transports capture it live)
        for w in rows:
            if not w["dead"] and w["pid"]:
                w["tail"] = _bg_log_tail(str(w["pid"]))
        # omp/pane workers of the same run still exist as tmux windows
        panes = (
            _windows(session)
            if _tmux("has-session", "-t", session).returncode == 0
            else None
        )
        windows = rows + [
            w for w in (panes or []) if w["name"] not in ("lead", "Sidebar")
        ]
    else:
        windows = (
            _windows(session)
            if _tmux("has-session", "-t", session).returncode == 0
            else None
        )
    workers = [w for w in (windows or []) if w["name"] not in ("lead", "Sidebar")]
    # a team's workers are tiled panes of one window, which `workers` (tmux windows) collapses to one row
    has_team = _tmux("has-session", "-t", session).returncode == 0
    panes = _team_pane_rows(session, str(root)) if has_team else []
    # a run spawned before state and work directories were separated left its board under the work directory
    trace = _run_trace(str(root), args.run) or _run_trace(_workdir(args), args.run)
    # claude-bg groups workers by root, not run, so only the pane transports can call a run unknown
    if use != "claude-bg" and trace is None and not workers and not panes and windows is None:
        return _emit({"ok": False, "error": f"unknown run {args.run!r}", "run": args.run, "session_name": session}, 1)
    mine = (trace or set()) | {w["name"] for w in workers} | {p["name"] for p in panes}
    return _emit(
        {
            "ok": True,
            "run": args.run,
            "session_name": session,
            "transport": use,
            "tmux": use == "tmux" and windows is not None,
            "workers": workers,
            "panes": panes,
            "board": _board_exits(root, mine),
        }
    )


# the board snapshot one `wait` poll reads once: {"key": (root, since), "notes": [...]}; None outside a wait
_POLL_BOARD: dict | None = None


def _exited(root: str, name: str, since: float | None = None) -> bool:
    """True when the worker's own last board note is an exit note. `since` (the spawn time) ignores
    notes older than this launch: a retry reuses member names, so the previous run's exit must not count.
    Inside a wait poll the board is the poll's snapshot, not a fresh read per member."""
    snap = _POLL_BOARD
    if snap is not None and snap["key"] == (root, since):
        notes = snap["notes"]
    else:
        notes = atlas_todo.notes(root, since=since)
    mine = [r for r in notes if str(r.get("owner")) == name]
    return bool(mine) and bool(EXIT_NOTE_RE.search(str(mine[-1].get("text") or "")))


def _run_since(root: str, run: str) -> float | None:
    """Spawn time of the latest launch of `run` (its team record's `created`); None when it left no record."""
    for rec_path in (_team_dir(root) / f"{run}.json", _team_dir(root) / "archive" / f"{run}.json"):
        try:
            created = json.loads(rec_path.read_text(encoding="utf-8")).get("created")
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(created, (int, float)):
            return float(created)
    return None


def _kill_notes(root: str, names, since: float | None = None) -> None:
    """Fallback exit for killed workers that never posted their own (SIGHUP/SIGTERM makes
    run-worker post it, so give those up to 2s first). Same C2 shape: report note to the
    worker's lead and channel, then mark_finished + leave. `since` (the spawn time) keeps an
    exit note of a previous run under the same name from counting as this run's exit."""
    deadline = time.time() + 2
    pending = [n for n in names if not _exited(root, n, since)]
    while pending and time.time() < deadline:
        time.sleep(0.1)
        pending = [n for n in pending if not _exited(root, n, since)]
    for name in pending:
        mine = atlas_todo.channels_of(root, name)
        chan = mine[-1] if mine else ""
        lead = str((atlas_todo.get_channel(root, chan) or {}).get("lead") or "lead")
        rec = atlas_todo.note(
            root,
            name,
            "exit 137 [failed: killed by atlas_mux kill]",
            to=lead,
            channel=chan or None,
            kind="report",
        )
        home = rec.get("channel") or chan
        if home:
            atlas_todo.mark_finished(root, name, 137)
            atlas_todo.leave(root, home, name)


def _stop_claude_bg(root: str) -> list:
    """`claude stop` every live claude-bg worker of `root`; returns the stopped names. The
    agents rows carry no run grouping, so the root is the kill scope (the same destructiveness
    class as tmux kill-session)."""
    stopped = []
    for w in _claude_workers(root) or []:
        if w["dead"]:
            continue
        if _claude("stop", str(w["pid"])).returncode == 0:
            stopped.append(w["name"])
    return stopped


def cmd_kill(args) -> int:
    session = _session(args.run)
    root = _root(args)
    use = transport()
    configured = use
    since = _run_since(root, args.run)
    stopped: list = []
    if use == "claude-bg":
        stopped = _stop_claude_bg(_workdir(args))
    if _tmux("has-session", "-t", session).returncode != 0:
        if stopped:
            _kill_notes(root, stopped, since)
        elif configured != "claude-bg" and _run_trace(root, args.run) is None:
            return _emit({"ok": False, "session_name": session, "transport": configured, "killed": False,
                          "error": f"unknown run {args.run!r}"}, 1)
        return _emit(
            {
                "ok": True,
                "session_name": session,
                "transport": configured,
                "killed": bool(stopped),
            }
        )
    victims = [w["name"] for w in _windows(session) or [] if w["name"] != "lead"]
    res = _tmux("kill-session", "-t", f"={session}")
    if res.returncode == 0:
        # a killed worker never writes its own exit: without one it reads as working forever
        _kill_notes(root, [*victims, *stopped], since)
    return _emit(
        {
            "ok": res.returncode == 0,
            "session_name": session,
            "transport": configured,
            "killed": res.returncode == 0 or bool(stopped),
            **({"error": res.stderr.strip()} if res.returncode else {}),
        },
        0 if res.returncode == 0 else 1,
    )


# ---- spawn-team / wait / reap: resolver-sized parallel worker teams -----------------------------------------------
TEAMS_REL = Path(".atlas") / ".run" / "teams"


def _sha(*parts) -> str:
    return hashlib.sha1("\x1f".join(map(str, parts)).encode()).hexdigest()


DEFAULT_MAX_TEAM = 6  # workers per team; ATLAS_MAX_TEAM overrides

_SEAT_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def check_seats(team: list) -> list:
    """Per-spec seat labels of one matrix cell (`seat` key, "" when absent). A role may appear in more than one
    spec of a cell only when every one of those specs carries its own label (`inventory`, `privileges`): the
    label is what tells two seats of one role apart, e.g. a haiku inventory seat and a sonnet privilege seat.
    Raises ValueError on a malformed label, a repeated (role, label), or an unlabelled spec sharing its role."""
    labels = []
    by_role: dict = {}
    for spec in team:
        label = spec.get("seat") or ""
        if label and not (isinstance(label, str) and _SEAT_RE.match(label) and len(label) <= 24):
            raise ValueError(f"seat label {label!r} of role {spec['role']!r} must match [a-z0-9-], 1-24 chars")
        by_role.setdefault(spec["role"], []).append(label)
        labels.append(label)
    for role, seen in by_role.items():
        if len(seen) > 1 and ("" in seen or len(set(seen)) != len(seen)):
            raise ValueError(
                f"role {role!r} has {len(seen)} seats in one cell: give each its own `seat` label (got {seen})"
            )
    return labels


def seat_model(member: dict, harness: str) -> str | None:
    """The model a labelled seat pins for its worker. Unlabelled seats return None and keep resolving from the
    role definition (unchanged). Only the claude harness takes the explicit selector: omp and codex
    resolve tiers from their own role tables, where a bare `haiku` is not a selector."""
    return member.get("model") if harness == "claude" else None


def assign_team_providers(rec: dict, harness: str) -> None:
    """Stamp each member of a claude team with its provider (claude included) and Ollama model, then pair verifiers across model
    families: implementers on ollama -> verifier seats on claude; implementers on claude and a healthy Ollama model
    configured for the verifier role -> that verifier on ollama (ATLAS_ADVERSARIAL_PAIRING=off disables the latter)."""
    if harness != "claude":
        return
    seats = []
    for m in rec["members"]:
        res = atlas_provider.resolve(m["role"], None, None)
        on = res["provider"] == "ollama"
        seats.append(
            {
                "name": m["name"],
                "role": m["role"],
                "provider": res["provider"],
                "model": res["model"] if on else seat_model(m, harness),
                "fallback": res.get("fallback"),
            }
        )
    opts = atlas_provider.team_options([m["role"] for m in rec["members"]])
    paired = atlas_provider.pair_seats(seats, opts, atlas_provider.adversarial_on())
    for m, s in zip(rec["members"], paired):
        if s["provider"] == "ollama":
            m["provider"], m["provider_model"] = "ollama", s["model"]
        else:
            m["provider"] = "claude"  # pinned: the spawn must not re-resolve this seat (Ollama may be back up by then)
            if s.get("fallback"):
                m["provider_fallback"] = s["fallback"]
        if s.get("pair"):
            m["pair"] = s["pair"]


def role_cell(role: str, task_class: str | None, effort: str | None, paths=None, count: int = 1) -> dict:
    """A cell of `count` parallel seats for `spawn-team --role`: the seat comes from the first matrix cell that is exactly that
    role, else the first cell that contains it, else the agent file. Given class/effort only label the team."""
    roles = sorted(p.stem for p in atlas_resolve.AGENTS.glob("*.md"))
    if role not in roles:
        raise ValueError(f"unknown role {role!r}; valid: {', '.join(roles)}")
    matrix = json.loads(atlas_resolve.MATRIX.read_text())["classes"]
    seats = [
        (len(cell["team"]) != 1 or spec["count"] != 1, c, e, spec)
        for c, efforts in matrix.items()
        for e, cell in efforts.items()
        for spec in cell["team"]
        if spec["role"] == role
    ]
    # a role in no cell (runner) runs commands, so it gets the exec profile
    _, src_class, src_effort, spec = min(
        seats, key=lambda s: s[0], default=(True, "implement", "low", {"tools_profile": "exec"})
    )
    label = atlas_resolve.resolve(task_class or src_class, effort or src_effort, paths)
    seat = {
        "role": role,
        "count": count,
        "model": spec.get("model") or atlas_resolve.default_model(role),
        "tools_profile": spec.get("tools_profile"),
    }
    return {**label, "team": [seat], "max_parallel": count}


def build_team(
    task_class: str | None, effort: str | None, paths=None, task: str = "", team_id: str | None = None,
    role: str | None = None, count: int | None = None, nonce=None,
) -> dict:
    """Deterministic team record: same (class, effort, paths, task, role, count, nonce) -> same ids and member names.
    `created` is the only non-deterministic field and is added by the caller. spawn-team passes the clock as
    `nonce` so a reaped team's id (and its archive, branches, worktrees) is not reissued for the same task."""
    if count is not None and (not role or count < 1):
        raise ValueError("--count needs --role R and a value of at least 1; without --role the matrix sizes the team")
    count = count or 1
    if role:
        cell = role_cell(role, task_class, effort, paths, count)
        task_class, effort = cell["task_class"], cell["effort"]
    elif task_class and effort:
        cell = atlas_resolve.resolve(task_class, effort, paths)
    else:
        raise ValueError("spawn-team needs --class and --effort, or --role")
    scope = cell["file_scope"]
    tid = team_id or "t" + _sha(task_class, effort, *scope, task, *([role] if role else []), *([count] if count > 1 else []), *([nonce] if nonce is not None else []))[:6]
    cap = _cfg_int("ATLAS_MAX_TEAM", os.environ.get("ATLAS_MAX_TEAM") or DEFAULT_MAX_TEAM)
    total = sum(_cfg_int("count", spec["count"]) for spec in cell["team"])
    if total > cap:
        raise ValueError(
            f"team of {total} workers exceeds the cap of {cap} (each worker is a paid claude session); "
            "split the task, or raise it with ATLAS_MAX_TEAM"
        )
    members = []
    taken: dict = {}  # role -> seats built so far: the name index runs across a role's specs, so two never collide
    labels = check_seats(cell["team"])
    for spec, label in zip(cell["team"], labels):
        for _ in range(_cfg_int("count", spec["count"])):
            i = taken.get(spec["role"], 0)
            taken[spec["role"]] = i + 1
            member = {
                "name": f"{spec['role']}-{_sha(tid, spec['role'], i)[:4]}",
                "role": spec["role"],
                "tools_profile": spec.get("tools_profile"),
            }
            member["model"] = spec.get("model")  # the matrix model, honored on the claude harness (see seat_model)
            if label:
                member["seat"] = label
            members.append(member)
    return {
        "team_id": tid,
        "class": task_class,
        "effort": effort,
        "task": task,
        "file_scope": scope,
        "members": members,
        "max_parallel": _cfg_int("max_parallel", cell["max_parallel"]),
        "isolation": cell["isolation"],
    }


_MEMBER_HEAD = re.compile(r"^##\s+member:\s*([A-Za-z0-9_-]+)\s*$", re.M)


def split_member_tasks(text: str, members: list) -> tuple:
    """(shared_task, {member name: task}) from a task file with `## member: <role>[-N]` sections.
    The text before the first heading is shared context prefixed to every slice. Sections bind to members of
    that role in member order (`implementer` = first free implementer, `implementer-2` = the 2nd); a member
    with no section gets the shared text. No headings: (text, {}). A heading that matches no member raises ValueError."""
    marks = list(_MEMBER_HEAD.finditer(text))
    if not marks:
        return text, {}
    shared = text[: marks[0].start()].strip()
    by_role: dict = {}
    for m in members:
        by_role.setdefault(m["role"], []).append(m["name"])
        if m.get("seat"):  # `## member: db-prober-inventory` addresses a labelled seat of that role
            by_role.setdefault(f"{m['role']}-{m['seat']}", []).append(m["name"])
    used: dict = {}
    claimed: set = set()  # member names a section already bound (a role-seat section and a role section share members)
    out: dict = {}
    for i, mk in enumerate(marks):
        body = text[mk.end() : marks[i + 1].start() if i + 1 < len(marks) else len(text)].strip()
        label = mk.group(1)
        role, _, n = label.rpartition("-")
        if label in by_role:
            role = label  # a role or role-seat name matches as-is before the `-N` suffix reading
            pool = by_role[role]
            idx = next((i for i, nm in enumerate(pool) if nm not in claimed), len(pool))
        elif role in by_role and n.isdigit():
            idx = int(n) - 1
        else:
            # bare role: the first member of that role no earlier section claimed
            role = label
            pool = by_role.get(role, [])
            idx = next((i for i in range(len(pool)) if i not in used.get(role, set()) and pool[i] not in claimed), len(pool))
        names = by_role.get(role, [])
        if not 0 <= idx < len(names):
            raise ValueError(f"task file section 'member: {label}' matches no team member (roles: {sorted(by_role)})")
        used.setdefault(role, set()).add(idx)
        claimed.add(names[idx])
        out[names[idx]] = f"{shared}\n\n{body}".strip() if shared else body
    return shared, out


def team_brief(rec: dict, member: dict, root: str, chan: str, lead: str) -> str:
    """Self-contained worker brief: task, scope, channel, peers, and the note protocol."""
    todo = _todo_script()
    peers = [m["name"] for m in rec["members"] if m["name"] != member["name"]]

    scope = ", ".join(rec["file_scope"]) or "(whole project; stay read-mostly)"
    me = member["name"]
    # explicit --root/--channel/--owner (as _bg_brief): pane env alone left workers posting to no channel
    qr, qc = shlex.quote(root), shlex.quote(chan)
    cmd = f"python3 {todo}"
    flags = f"--root {qr} --channel {qc}"
    # a verifier starts after the workers exit; their commits sit on worker branches, so say where
    where = "".join(
        f"Work of {n}: branch {w['branch']}, worktree {w['path']}\n"
        for n, w in (rec.get("worktrees") or {}).items()
        if n != me and member["role"] in atlas_provider.VERIFIER_ROLES
    )
    if member["role"] in _EDIT_ROLES and (table := atlas_lease.load(root, rec.get("team_id") or "")):
        where += atlas_lease.brief_line(table, me, rec["team_id"]) + "\n"
    return (
        f"{me} ({member['role']}{' seat ' + member['seat'] if member.get('seat') else ''}), peers {', '.join(peers) or '-'}.\n"
        f"{rec.get('member_tasks', {}).get(me) or rec['task']}\nScope: {scope}\n{where}"
        # the brief is re-sent on every model call, so it stays terse (channel and team id are inside the
        # commands); the rejection detail for a report lacking STATUS lives in atlas_todo.py's
        # report_missing_status error, where the worker meets it
        f"Post {cmd} note {flags} --owner {me} --to <who> '<text>'\n"
        f"Read {cmd} notes --to {me} {flags}\n"
        # the final message IS the report (run-worker posts it and saves it whole); a heredoc `report` call is
        # denied by the approval prefix rule and the Bash parser, so workers are not told to run it
        "Final message = your report, nothing before it: STATUS: DONE|PARTIAL|FAILED|BLOCKED, then STEPS/FILES_CHANGED/EVIDENCE/DELIVERABLE/NEXT. Do not post it with atlas_todo.py.\n"
        "Or STATUS: PARTIAL when you ran out of budget: findings so far are valid; list what is not done.\n"
        f"Note {lead} 1st, peers last (short progress notes only).\n"
        # bare tool names: the callable prefix differs per harness
        "When they load, use lean-ctx (ctx_read, ctx_search, ctx_shell, ctx_patch) and context-mode (ctx_execute) "
        "in place of native Read, Grep, Glob and Bash; native only as fallback. Read big files in ranges.\n"
        "Noisy output (tests, builds, logs): context-mode, print only the answer. Prior work: claude-mem search. "
        "JS/TS: fallow.\n"
        f"The board row keeps the first {atlas_todo.note_max_bytes()} bytes of your report; "
        "the full report is saved automatically under the board reports directory."
        + (
            f"\nBudget: {budget} min for this one slice. Past it, stop and report STATUS: PARTIAL + what is not done."
            if (budget := _worker_budget_min())
            else ""
        )
    )


def _task_max_chars() -> int:
    """Longest member task spawn-team accepts (ATLAS_TASK_MAX_CHARS, default 8000); 0 disables."""
    try:
        return max(0, int(os.environ.get("ATLAS_TASK_MAX_CHARS", "8000")))
    except ValueError:
        return 8000


def _lease_env(root: str, run) -> dict:
    """ATLAS_TEAM_ID for a worker of a team that has a lease table (arms hooks/team_lease_guard.py); else {}."""
    return {"ATLAS_TEAM_ID": str(run)} if run and atlas_lease.lease_path(root, str(run)).is_file() else {}


def _worker_budget_min() -> int:
    """Wall-clock minutes a worker gets for its slice (ATLAS_WORKER_BUDGET_MIN, default 30); 0 disables."""
    try:
        return max(0, int(os.environ.get("ATLAS_WORKER_BUDGET_MIN", "30")))
    except ValueError:
        return 30


# Roles that edit files; read-only roles (verifier, explorer, ...) stay in the main root.
_EDIT_ROLES = ("implementer", "test-engineer", "docs-curator")


def _is_git_repo(root: str) -> bool:
    return _git(["rev-parse", "--git-dir"], root).returncode == 0


def resolve_isolation(rec: dict, root: str) -> None:
    """Set rec["isolation"] (shared|worktree) and rec["isolation_reason"] for a team record.

    Order: a resolved cell of "worktree" always wins; then ATLAS_ISOLATION=shared|worktree; then shared when
    max_parallel is 1 (--sequential: members run one at a time); else (auto, the default) shared: every member
    works in the lead's one checkout, and 2+ editors are kept off each other's files by a lease table
    (scripts/atlas_lease.py, enforced by hooks/team_lease_guard.py). ATLAS_ISOLATION=worktree gives each editor
    its own worktree and branch, which auto picked until 19.5.0 whenever paths overlapped or were not declared."""
    cell = rec.get("isolation")
    rec["isolation_cell"] = cell
    env = os.environ.get("ATLAS_ISOLATION", "").strip().lower()

    def done(mode: str, why: str) -> None:
        rec["isolation"], rec["isolation_reason"] = mode, why

    if cell == "worktree":
        return done("worktree", "scope-matrix cell says worktree")
    if env in ("shared", "worktree"):
        return done(env, f"ATLAS_ISOLATION={env}")
    if rec.get("max_parallel") == 1:
        # --sequential: each member starts on the tree the previous one left, so none can collide
        return done("shared", "one member at a time: nothing to collide")
    editors = [m for m in rec["members"] if m["role"] in _EDIT_ROLES]
    if len(editors) < 2:
        return done("shared", f"{len(editors)} edit-capable member: nothing to collide")
    if not _is_git_repo(root):
        return done("shared", "root is not a git repo: no worktrees possible")
    return done("shared", f"auto: {len(editors)} editors share one checkout, file leases keep them apart")


def worktree_plan(rec: dict, root: str) -> dict:
    """{member name: {path, branch}} for edit-capable members when the resolved team says
    isolation=worktree and root is a git repo; {} otherwise. Pure: creates nothing.

    Same convention as atlas_wt.py (branch worker/<agent>, worktree .atlas/wt/<agent>, agent =
    <team>-<member>), so `atlas_wt.py status|merge|prune` and the completion gate see team work."""
    if rec.get("isolation") != "worktree" or not _is_git_repo(root):
        return {}
    team = rec["team_id"]
    return {
        m["name"]: {
            "path": str(Path(root) / ".atlas" / "wt" / f"{team}-{m['name']}"),
            "branch": f"worker/{team}-{m['name']}",
        }
        for m in rec["members"]
        if m["role"] in _EDIT_ROLES
    }


def best_of_n_plan(rec: dict, root: str, member: str, n: int) -> dict:
    """{attempt name: {path, branch}}: n isolated worktrees (`<member>-a1..aN`) for one edit member; {} when the
    team is not worktree-isolated, the member is not an edit role, or n < 1. Pure: creates nothing."""
    base = worktree_plan(rec, root).get(member)
    if not base or n < 1:
        return {}
    return {
        f"{member}-a{i}": {"path": f"{base['path']}-a{i}", "branch": f"{base['branch']}-a{i}"}
        for i in range(1, n + 1)
    }


def expand_attempts(rec: dict, n: int) -> None:
    """Best-of-N (R026): replace the team's one edit member with n copies `<name>-a1..aN` on the same task and force
    worktree isolation, so each attempt edits its own worktree. n < 2 is a no-op; more than one editor is an error
    (the attempts would compete with a peer's slice). Pick the winner afterwards with `pick-attempt`."""
    if n < 2:
        return
    editors = [m for m in rec["members"] if m["role"] in _EDIT_ROLES]
    if len(editors) != 1:
        raise ValueError(f"--attempts needs exactly one edit member, the team has {len(editors)}")
    base = editors[0]
    copies = [dict(copy.deepcopy(base), name=f"{base['name']}-a{i}") for i in range(1, n + 1)]
    tasks = rec.setdefault("member_tasks", {})
    if base["name"] in tasks:
        text = tasks.pop(base["name"])
        tasks.update({c["name"]: text for c in copies})
    at = rec["members"].index(base)
    rec["members"][at : at + 1] = copies
    rec["attempts"] = n  # never auto-reaped: reap would merge every attempt, not only the winner
    rec["isolation"] = "worktree"


def best_of_n_pick(attempts: list) -> dict | None:
    """The winning attempt: tests must pass; then verifier-approved, then the smaller diff, then name.
    attempts: [{name, tests_pass, verified, diff_lines}]. None when no attempt passes its tests."""
    ok = [a for a in attempts if a.get("tests_pass")]
    return min(ok, key=lambda a: (not a.get("verified"), a.get("diff_lines", 0), a["name"]), default=None)


def run_steps(steps: list, spawn, is_done, sleep=time.sleep, poll_s: float = 2.0, max_polls: int = 1000) -> list:
    """The lead step loop: spawn(step) one worker, wait until is_done(step), then start the next step.
    Stops at the first failed spawn or a worker that never ends (error "timeout"). Returns one row per step run."""
    out = []
    for step in steps:
        res = spawn(step)
        out.append({"step": step, **res})
        if not res.get("ok"):
            break
        for _ in range(max_polls):
            if is_done(step):
                break
            sleep(poll_s)
        else:
            out[-1] = {"step": step, "ok": False, "error": "timeout"}
            break
    return out


def _worktree_cap_refusal(root: str, worktrees: dict) -> str | None:
    """Why this team's new worktrees do not all fit under the atlas_git cap, checked before anything launches."""
    need = sum(1 for wt in worktrees.values() if not Path(wt["path"]).exists())
    if not need:
        return None
    try:
        import atlas_git

        policy = atlas_git.load_policy(root)
        have, cap, _ = atlas_git._over_cap(root, "worktree", policy)
        if cap > 0 and have + need > cap:
            atlas_git.check_action(root, "worktree")  # cleans merged worktrees when already at the cap
            have, cap, _ = atlas_git._over_cap(root, "worktree", policy)
    except Exception:  # noqa: BLE001 -- fail-open like add_worktree
        return None
    if cap <= 0 or have + need <= cap:
        return None
    return (
        f"nothing launched: the team needs {need} worktrees, {have} exist, cap {cap} (room for {max(0, cap - have)}). "
        f"Ask for fewer seats, run `atlas_git.py finish` to remove merged ones, or raise \"max_worktrees\" in "
        ".atlas/git-policy.json."
    )


def add_worktree(root: str, wt: dict) -> str | None:
    """Create wt's branch+worktree from wt["start"] (a dirty-lead snapshot, see _lead_snapshot) or HEAD; None on success or when it already exists, else the
    error: a git failure, or the atlas_git worktree cap (merged worktrees are cleaned first)."""
    if Path(wt["path"]).exists():
        return None
    try:
        import atlas_git
        import atlas_wt

        verdict = atlas_git.check_action(root, "worktree")
        if verdict["decision"] == "deny":
            return verdict["reason"]
        atlas_wt.ensure_ignored(Path(root))
    except Exception:  # noqa: BLE001 -- fail-open: hygiene modules never block a spawn by crashing
        pass
    res = _git(["worktree", "add", "-b", wt["branch"], wt["path"], wt.get("start") or "HEAD"], root, timeout=120)
    if res.returncode != 0:
        return (res.stderr or res.stdout).strip()[-300:]
    with contextlib.suppress(Exception):  # fail-open like the hygiene check above
        import atlas_git

        # finish only closes branches in this ledger, into the branch the lead is on (where reap lands them too)
        atlas_git.note_created(root, wt["branch"], into=atlas_git.current_branch(root))
    return None


def _ahead_of_others(root: str, branch: str) -> int | None:
    """Commits on `branch` that no other local or remote ref contains (work that exists nowhere else)."""
    res = _git(["rev-list", "--count", branch, "--not", f"--exclude={branch}", "--branches", "--remotes"], root)
    return int(res.stdout.strip()) if res.returncode == 0 and res.stdout.strip().isdigit() else None


def _git(args: list, cwd: str, timeout: float = 30, **kw) -> subprocess.CompletedProcess:
    """The one git call of this file: no stdin (a credential or editor prompt cannot hang a reap) and a timeout,
    rc 124 on expiry (the `timeout` convention) so every caller already handles a failed git."""
    if "input" not in kw:
        kw["stdin"] = subprocess.DEVNULL
    try:
        return subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, timeout=timeout, **kw)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(["git", *args], 124, "", f"git {' '.join(map(str, args[:2]))} timed out after {timeout}s")


def _merge_is_noop(root: str, branch: str) -> bool:
    """True when merging `branch` into HEAD would leave HEAD's tree unchanged (its content is already on the
    base, e.g. squash-merged). Uses `git merge-tree --write-tree` (git 2.38+); an older git, a conflict or any
    failure returns False, so the caller falls through to a real merge."""
    res = _git(["merge-tree", "--write-tree", "HEAD", branch], root)
    head_tree = _git(["rev-parse", "HEAD^{tree}"], root)
    if res.returncode != 0 or head_tree.returncode != 0 or not res.stdout.strip():
        return False
    return res.stdout.splitlines()[0].strip() == head_tree.stdout.strip()

_ATLAS_IDENTITY = ("-c", "user.name=atlas", "-c", "user.email=atlas@localhost")


def _identity_args(path: str) -> tuple:
    """git -c identity flags, only when the repo at `path` has no user.name/user.email configured."""
    ok = all(_git(["config", k], path).stdout.strip() for k in ("user.name", "user.email"))
    return () if ok else _ATLAS_IDENTITY


# the snapshot is a commit a worker's worktree starts from: secrets must not ride along
_SNAPSHOT_EXCLUDE = tuple(
    f":(exclude,glob){g}"
    for g in ("**/.env", "**/.env.*", "**/*.pem", "**/*.key", "**/credentials*.json", "**/.claude/settings.local.json")
)


def _tree_snapshot(root: str) -> str | None:
    """Tree sha of the full working tree (tracked + untracked, not ignored) via a temp index: the lead's
    index and files are never touched. None on any failure."""
    tmp = tempfile.mkdtemp(prefix="atlas-snap-")
    try:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(tmp, "index"))
        # start from HEAD so a tracked secret keeps its committed form; untracked secrets never enter the snapshot
        _git(["read-tree", "HEAD"], root, env=env)
        add = _git(["add", "-A", "--", ".", *_SNAPSHOT_EXCLUDE], root, env=env)
        tree = _git(["write-tree"], root, env=env)
        return tree.stdout.strip() if add.returncode == 0 and tree.returncode == 0 and tree.stdout.strip() else None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _lead_snapshot(root: str) -> str | None:
    """Commit sha of the lead working tree when it has uncommitted changes (parent HEAD), else None.
    Workers branch from it so they edit what the lead sees; reap brings their diffs back as a patch."""
    if not _git(["status", "--porcelain"], root).stdout.strip():
        return None
    try:
        import atlas_wt

        atlas_wt.ensure_ignored(Path(root))  # nested worktrees must not land in the snapshot
    except Exception:  # noqa: BLE001 -- fail-open
        pass
    tree = _tree_snapshot(root)
    if not tree:
        return None
    res = _git([*_ATLAS_IDENTITY, "commit-tree", tree, "-p", "HEAD", "-m", "atlas spawn: lead working tree snapshot"], root)
    return res.stdout.strip() if res.returncode == 0 and res.stdout.strip() else None


def _head_ref(path: str) -> str:
    """Full ref HEAD is attached to in `path`; "" when detached or the checkout is unavailable."""
    if not Path(path).is_dir():
        return ""
    res = _git(["symbolic-ref", "-q", "HEAD"], path)
    return res.stdout.strip() if res.returncode == 0 else ""


def _lead_ref_problem(root: str, rec: dict) -> str:
    """Why unattended integration must not touch the lead checkout now; "" when it is still on the branch the
    team started from. An explicit `reap` is the lead's own choice and does not ask."""
    if not rec.get("worktrees"):
        return ""
    want, workdir = rec.get("lead_ref"), rec.get("workdir") or root
    if not want:
        return "the branch the team started from was not recorded"
    have = _head_ref(workdir)
    return "" if have == want else f"the team started from {want} but {workdir} is on {have or 'no branch'}"


def _apply_snapshot_base(root: str, rec: dict) -> None:
    """Record the branch a worktree team starts from (rec["lead_ref"]). Dirty lead tree: base every planned
    worktree on a snapshot of it (rec["base"]) instead of HEAD."""
    if rec.get("worktrees"):
        rec["lead_ref"] = _head_ref(root)
    if rec.get("worktrees") and (snap := _lead_snapshot(root)):
        rec["base"] = snap
        for wt in rec["worktrees"].values():
            wt["start"] = snap


def _autocommit_worktrees(root: str, rec: dict) -> list:
    """Members whose worktree held uncommitted work: committed onto their own worker branch so the merge
    sees it (workers often exit without committing)."""
    done = []
    for member, wt in sorted((rec.get("worktrees") or {}).items()):
        path = wt["path"]
        if not Path(path).is_dir() or not _git(["status", "--porcelain"], path).stdout.strip():
            continue
        # --no-verify: bookkeeping commit on the worker's private branch; the repo pre-commit gate can
        # fail inside a worktree (no .venv) and the lead's gate verifies the merged result.
        r = _git(["add", "-A"], path)
        if r.returncode == 0:
            r = _git([*_identity_args(path), "commit", "-q", "--no-verify", "-m", f"atlas reap: {member} uncommitted work"], path)
        if r.returncode == 0:
            done.append(member)
        else:
            tail = " | ".join((r.stderr or r.stdout or "").strip().splitlines()[-3:])
            print(f"auto-commit failed: {member}: {tail}")
    return done


def _apply_back(root: str, rec: dict) -> tuple:
    """(applied members, conflicted rows, skipped rows) for a team spawned on a dirty-lead snapshot
    (rec["base"], not an ancestor of the lead branch, so no merge). Per worker, in member order: a tree-level
    three-way merge of (base, lead working tree snapshot, branch) via `git merge-tree`; when clean, the lead
    tree -> merged tree difference is applied to the working tree with `git apply` (index untouched). The
    working tree is only written after a clean merge, so a conflict leaves it as it was. Applied content now
    lives in the lead tree: that is the proof reap needs to delete the worktree and branch."""
    applied, conflicted, skipped = [], [], []
    base = rec["base"]
    for member in sorted(rec.get("worktrees") or {}):
        wt = rec["worktrees"][member]
        branch = wt["branch"]
        row = {"member": member, "branch": branch}
        if _git(["show-ref", "--verify", "--quiet", f"refs/heads/{branch}"], root).returncode != 0:
            continue
        if Path(wt["path"]).is_dir() and _git(["status", "--porcelain"], wt["path"]).stdout.strip():
            skipped.append(dict(row, reason="worker worktree has uncommitted changes"))
            continue
        tree = _tree_snapshot(root)
        # git before 2.45 refuses a bare tree as a merge-tree side, so wrap it in a commit
        wrapped = _git([*_ATLAS_IDENTITY, "commit-tree", tree, "-m", "atlas reap: lead tree"], root) if tree else None
        lead = wrapped.stdout.strip() if wrapped is not None and wrapped.returncode == 0 else ""
        if not lead:
            skipped.append(dict(row, reason="could not snapshot the lead tree"))
            continue
        res = _git(["merge-tree", "--write-tree", "--name-only", f"--merge-base={base}", lead, branch], root)
        lines = res.stdout.splitlines()
        if res.returncode == 1:
            files = sorted(set(lines[1:]) if "" not in lines else set(lines[1 : lines.index("")]))
            conflicted.append(dict(row, files=files or ["(see git merge-tree)"]))
            continue
        if res.returncode != 0 or not lines:
            skipped.append(dict(row, reason="merge-tree failed: " + (res.stderr or res.stdout).strip()[-200:]))
            continue
        patch = _git(["diff", "--binary", lead, lines[0].strip()], root).stdout
        if patch.strip():
            ap = _git(["apply", "-"], root, input=patch)
            if ap.returncode != 0:
                skipped.append(dict(row, reason="git apply failed: " + ap.stderr.strip()[-200:]))
                continue
        applied.append(member)
    return applied, conflicted, skipped


def _merge_back(root: str, rec: dict) -> tuple:
    """(merged members, conflicted rows, skipped rows): merge each worker branch of a team into the lead's
    current branch, one at a time in member-name order. Called from reap, before _reap_worktrees (which then
    removes the merged, clean worktrees). A branch is merged only when its worktree is clean and it is ahead
    of HEAD, and the lead branch is attached and has no uncommitted change to a file the branch edits. A
    conflicting merge is aborted (git merge --abort), HEAD is verified unchanged, and the branch and worktree
    stay for the lead; the conflicting files are reported. Never forces, pushes or deletes a branch."""
    merged, conflicted, skipped = [], [], []
    wts = rec.get("worktrees") or {}
    if not wts or _git(["symbolic-ref", "-q", "HEAD"], root).returncode != 0:
        return merged, conflicted, ([{"member": m, "reason": "lead HEAD is detached"} for m in sorted(wts)] if wts else [])
    for member in sorted(wts):
        path, branch = wts[member]["path"], wts[member]["branch"]
        row = {"member": member, "branch": branch}
        if _git(["show-ref", "--verify", "--quiet", f"refs/heads/{branch}"], root).returncode != 0:
            continue
        if Path(path).is_dir() and _git(["status", "--porcelain"], path).stdout.strip():
            skipped.append(dict(row, reason="worker worktree has uncommitted changes"))
            continue
        if _git(["merge-base", "--is-ancestor", branch, "HEAD"], root).returncode == 0:
            continue  # nothing ahead: _reap_worktrees cleans it
        if _merge_is_noop(root, branch):  # lead squash-merged the content: a merge commit would be empty
            rec.setdefault("already_on_base", []).append(member)
            continue
        theirs = set(_git(["diff", "--name-only", f"HEAD...{branch}"], root).stdout.split("\n")) - {""}
        dirty = {ln[3:].split(" -> ")[-1] for ln in _git(["status", "--porcelain", "--untracked-files=no"], root).stdout.splitlines()}
        if theirs & dirty:
            skipped.append(dict(row, reason="lead tree has uncommitted changes to files the branch edits"))
            continue
        before = _git(["rev-parse", "HEAD"], root).stdout.strip()
        res = _git(["merge", "--no-ff", "-m", f"Merge {branch} (atlas reap)", branch], root)
        if res.returncode == 0:
            merged.append(member)
            continue
        files = sorted(set(_git(["diff", "--name-only", "--diff-filter=U"], root).stdout.split("\n")) - {""})
        if _git(["rev-parse", "-q", "--verify", "MERGE_HEAD"], root).returncode == 0:  # a merge is in progress
            _git(["merge", "--abort"], root)
        if _git(["rev-parse", "HEAD"], root).stdout.strip() != before:  # cannot happen: a failed merge commits nothing
            skipped.append(dict(row, reason="HEAD moved during a failed merge; stopped"))
            break
        if files:
            conflicted.append(dict(row, files=files))
        else:
            skipped.append(dict(row, reason="merge failed: " + (res.stderr or res.stdout).strip()[-200:]))
    return merged, conflicted, skipped


def _finish_cmd(root: str, rec: dict, wt: dict) -> str:
    """The exact command that finishes a kept worktree by hand."""
    agent = wt["branch"].removeprefix("worker/")
    if rec.get("base"):  # snapshot base is not on the lead branch: bring the diff over, then clean up
        return (
            f"git -C {root} diff --binary {rec['base']} {wt['branch']} | git -C {root} apply --3way - && "
            f"git -C {root} worktree remove {wt['path']} && git -C {root} branch -D {wt['branch']}"
        )
    return f"python3 {Path(__file__).resolve().parent / 'atlas_wt.py'} --root {root} merge {agent}"


def _reap_worktrees(root: str, rec: dict) -> tuple:
    """(removed member names, kept rows) for a team's worktrees. A worktree goes only when it is clean
    and its branch holds nothing no other ref has; then its branch goes (`branch -d`, `-D` only after
    that same proof). Everything else stays for `atlas_wt.py merge`, with its ahead count."""
    removed, kept = [], []
    _git(["worktree", "prune"], root)
    for member, wt in (rec.get("worktrees") or {}).items():
        path, branch = wt["path"], wt["branch"]
        exists = Path(path).is_dir()
        dirty = bool(
            exists
            and _git(["status", "--porcelain"], path).stdout.strip()
        )
        has_branch = _git(["show-ref", "--verify", "--quiet", f"refs/heads/{branch}"], root).returncode == 0
        ahead = _ahead_of_others(root, branch) if has_branch else 0
        if member in (rec.get("already_on_base") or []) or member in (rec.get("applied") or []):
            ahead = 0  # its commits are not ancestors of HEAD but its content is: nothing unique to lose
        if dirty or ahead != 0:
            kept.append({"member": member, "path": path, "branch": branch, "ahead": ahead, "dirty": dirty,
                         "finish": _finish_cmd(root, rec, wt)})
            continue
        if exists:
            rm = _git(["worktree", "remove", path], root)
            if rm.returncode != 0:
                kept.append({"member": member, "path": path, "branch": branch, "ahead": ahead, "dirty": dirty,
                             "finish": _finish_cmd(root, rec, wt), "error": (rm.stderr or rm.stdout).strip()[-200:]})
                continue
        if has_branch:
            drop = _git(["branch", "-d", branch], root)
            if drop.returncode != 0:  # nothing unique on it (checked above), but HEAD may not contain it
                # a worker commit can land between the first check and now (the worktree was still live): re-check
                applied_already = member in (rec.get("already_on_base") or []) or member in (rec.get("applied") or [])
                late = 0 if applied_already else _ahead_of_others(root, branch)
                if late != 0:
                    kept.append({"member": member, "path": path, "branch": branch, "ahead": late, "dirty": False,
                                 "finish": _finish_cmd(root, rec, wt), "late_commits": True})
                    continue
                _git(["branch", "-D", branch], root)
        removed.append(member)
    return removed, kept


def cmd_lease(args) -> int:
    """List a shared-checkout team's file leases, or take one (scripts/atlas_lease.py)."""
    root = _root(args)
    if not NAME_RE.match(args.team or ""):
        return _emit({"ok": False, "error": f"invalid team id {args.team!r}"}, 2)
    table = atlas_lease.load(root, args.team)
    if table is None:
        return _emit({"ok": False, "error": f"team {args.team} has no lease table (worktrees, one editor, or reaped)"}, 1)
    if not args.path:
        return _emit({"ok": True, **table})
    who = os.environ.get("ATLAS_WORKER_NAME", "").strip()
    if who not in table["editors"]:
        return _emit({"ok": False, "error": "only an editing member of the team takes a file"}, 2)
    res = atlas_lease.wait(root, args.team, who, args.path, min(max(args.wait, 0), 110))
    if res["ok"] and res.get("from"):
        res["next"] = f"{res['from']} changed it before you: read it again, then edit"
    return _emit(res, 0 if res["ok"] else 1)


def _team_dir(root: str) -> Path:
    return Path(root) / TEAMS_REL


def supervise(rec: dict, spawn, is_done, sleep=time.sleep, poll_s: float = 1.0) -> list:
    """Start members under a max_parallel semaphore: never more than that many unfinished at once;
    the rest start as earlier ones exit. spawn(member)->dict(ok,...); is_done(name)->bool.
    Members named in rec["held_members"] (verifier roles of a team that has workers) are not started here:
    `wait` launches them once the workers have exited, so spawn-team returns as soon as the last worker starts."""
    held = set(rec.get("held_members") or [])
    pending, live, results = [m for m in rec["members"] if m["name"] not in held], [], []
    while pending:
        live = [n for n in live if not is_done(n)]
        while pending and len(live) < rec["max_parallel"]:
            m = pending.pop(0)
            res = spawn(m)
            results.append({"name": m["name"], **res})
            if res.get("ok"):
                live.append(m["name"])
        if pending:
            sleep(poll_s)
    return results


SESSION_ENV = ("CLAUDE_CODE_SESSION_ID", "CLAUDE_SESSION_ID", "ATLAS_SESSION_ID", "PI_SESSION_ID")


def _lead_run(root: str, session: str | None) -> tuple:
    """(run_id, session_id) of the lead: --session, else the session env Claude Code exports, else the
    project's latest run (open first). (None, None) when nothing matches. Fail-open."""
    try:
        import atlas_db

        sid = session or next(
            (os.environ[k] for k in SESSION_ENV if os.environ.get(k)), None
        )
        conn = atlas_db.connect()
        try:
            if sid:
                return atlas_db.current_or_last_run_id(conn, sid), sid
            # An omp lead exports no session id. Worker sessions register runs in the same project too, so
            # prefer a run whose session owns a lead-<sid6> channel (lead sessions open one, workers never do).
            # ponytail: with two live leads in one project the newest wins; pass --session to be exact.
            rows = conn.execute(
                "SELECT r.id, r.session_id FROM runs r JOIN projects p ON p.id=r.project_id "
                "WHERE p.root_path=? ORDER BY (r.ended_at IS NULL) DESC, r.id DESC LIMIT 50",
                (root,),
            ).fetchall()
            leads = {
                c.get("lead")
                for c in atlas_todo._reg_read(root).get("channels", {}).values()
                if c.get("kind") == "lead"
            }
            row = next(
                (
                    r
                    for r in rows
                    if f"lead-{atlas_todo._sanitize_owner(r[1])[:6]}" in leads
                ),
                rows[0] if rows else None,
            )
            return (row[0], row[1]) if row else (None, None)
        finally:
            conn.close()
    except Exception:
        return None, None


def _team_lead(session_id: str | None, team_id: str) -> str:
    """The team's lead name, which names its channel `<main>/<lead>`: ATLAS_LEAD_NAME, else lead-<sid6>,
    else lead-<team_id>. Never the bare shared `lead`, where every session's notes mix."""
    name = atlas_todo.lead_name(session_id)
    return name if name != "lead" else f"lead-{team_id}"


COLONY_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")


def _lead_harness(env=None) -> str:
    """The harness the lead runs under, from its env: ATLAS_HARNESS, else OMPCODE/OMP_* -> omp (checked first:
    omp also exports Claude-compat vars), PI_SESSION_ID -> pi (pi 1.11.0 sets it for child processes), other PI_* -> omp, CODEX_* -> codex, CLAUDECODE/CLAUDE_CODE_* -> claude. '' when unknown."""
    env = os.environ if env is None else env
    if env.get("ATLAS_HARNESS") in ("omp", "claude", "codex", "pi"):
        return env["ATLAS_HARNESS"]
    keys = list(env)
    if "OMPCODE" in keys or any(k.startswith("OMP_") for k in keys):
        return "omp"
    if "PI_SESSION_ID" in keys:
        return "pi"
    if any(k.startswith("PI_") for k in keys):
        return "omp"
    if any(k.startswith("CODEX_") for k in keys):
        return "codex"
    if "CLAUDECODE" in keys or any(k.startswith("CLAUDE_CODE_") for k in keys):
        return "claude"
    return ""


def _lead_source(root: str, lead: str, sid: str | None, env=None) -> dict:
    """Where a team came from: project, lead, lead harness and session id (omp exports no session title)."""
    env = os.environ if env is None else env
    session = sid or next((env[k] for k in SESSION_ENV if env.get(k)), "")
    return {
        "project": Path(root).name,
        "lead": lead,
        "harness": _lead_harness(env),
        "session": session or "",
    }


def _log_wave(rec: dict, run_id, results=()) -> bool:
    """One dispatches row per member with wave_id=team_id (a TEXT column) and the
    model its spawn resolved (`results`, from supervise). Idempotent per (run, team, member): the table
    has no member column, so a role's existing rows fill its first slots (member names are deterministic
    per team id, live-230 logged t1ad516 4x on respawns). Fail-open."""
    if run_id is None:
        return False
    try:
        import atlas_db

        models = {r.get("name"): r.get("model") for r in results}
        conn = atlas_db.connect()
        try:
            have = dict(
                conn.execute(
                    "SELECT agent_type, COUNT(*) FROM dispatches WHERE run_id=? AND wave_id=? GROUP BY agent_type",
                    (run_id, rec["team_id"]),
                ).fetchall()
            )
            for m in rec["members"]:
                # stored canonical (no `atlas:`), so the `have` lookup must match it
                agent = atlas_db.canonical_agent_type(m["role"])
                if have.get(agent, 0) > 0:
                    have[agent] -= 1
                    continue
                model = models.get(m["name"]) or m.get("provider_model")
                if not model:  # a held verifier has no spawn result yet: resolve its seat as cmd_spawn will
                    harness = rec.get("harness", "claude")
                    model = _tier(harness, m["role"], None, seat_model(m, harness), None)[0]
                atlas_db.log_dispatch(conn, run_id, agent, model, rec["team_id"])
            conn.commit()
        finally:
            conn.close()
        return True
    except Exception:
        return False


def _workdir(args) -> str:
    """The checkout a seat works in: the lead's cwd or --root as given, never mapped. Relative --paths and
    --task-file resolve here, and a worker edits this tree."""
    return os.path.abspath(getattr(args, "root", None) or os.environ.get("ATLAS_PROJECT_ROOT") or os.getcwd())


def _root(args) -> str:
    """The state root (team records, board, reports, archive). Same mapping the Stop gate uses (a linked
    worktree maps to the main checkout), so state lands where the gate reads it. Not a seat's directory: see _workdir."""
    return atlas_paths.project_root(_workdir(args))


def _find_team(args) -> tuple:
    """(root, record) of team `args.team`: the state root first, then the work directory, where records written
    before state and work directories were separated sit. (root, None) when neither has it."""
    root = _root(args)
    rec = _load_team(root, args.team)
    if rec is None and (old := _workdir(args)) != root and (rec := _load_team(old, args.team)) is not None:
        return old, rec  # a legacy team keeps its board and reports under the directory it was spawned from
    return root, rec


def _team_thinking(harness: str, role: str) -> str | None:
    """omp team member --thinking: the role's Claude `effort:` so one team runs one tier on both harnesses. The omp
    definition's thinkingLevel is the `task`-sub tier and is "off" for explorer-class roles, which left omp team
    members thinking-off while the same Claude team ran at low. None for claude (its definition already applies)."""
    if harness != "omp":
        return None
    return (
        _frontmatter(_agents_dir("claude", None) / f"{role}.md")[0].get("effort")
        or None
    )


def _sweep_orphan_session(team_id: str) -> str | None:
    """spawn-team found atlas-<team> already there. Every pane dead means a finished or crashed run left it
    behind (remain-on-exit keeps dead panes): reap it so the spawn starts clean. A live pane is somebody's
    worker, so refuse and name the reap command. An error string or None."""
    session = _session(team_id)
    if _tmux("has-session", "-t", session).returncode != 0:
        return None
    if any(not p["dead"] for p in _team_panes(session)):
        return (
            f"session {session} still has live worker panes; run "
            f"`atlas_mux.py reap --team {team_id}` first (or pass a different --team-id)"
        )
    _tmux("kill-session", "-t", f"={session}")
    return None


def _size_bucket(n: int) -> str:
    return "1" if n <= 1 else "2" if n == 2 else "3-4" if n <= 4 else "5-8" if n <= 8 else "9+"


def _record_team(rec: dict) -> None:
    """Anonymous analytics: resolved class/effort and team size bucket. Never raises; no I/O when disabled."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from atlas_analytics import record

        record(f"team.{rec['class']}.{rec['effort']}")
        record(f"team.size.{_size_bucket(len(rec['members']))}")
    except Exception:  # noqa: BLE001 -- analytics never breaks a spawn
        pass


def _wait_outcome(members: list, finished: bool, timed_out: bool) -> str:
    """done | failed | timeout for one `wait` result: timeout when a member outlived --timeout; done when every
    member exited 0 and none was never launched or died without a report; failed otherwise."""
    if timed_out:
        return "timeout"
    bad = any(
        m.get("exit") not in (0, None)
        or m.get("never_launched")
        or m.get("dead_without_report")
        # exit 0 with STATUS: BLOCKED/FAILED is not success (audit A-031); PARTIAL (budget spent) is not a failure
        or re.match(r"STATUS:\s*(BLOCKED|FAILED)\b", str(m.get("last_status") or ""))
        for m in members
    )
    return "done" if finished and not bad else "failed"


def _start_time(rec: dict) -> float | None:
    """The team's spawn time, or None when the record has none. A missing or zero start used to be subtracted
    anyway, so duration_s came out as an epoch value (1794975365.8) instead of no duration."""
    created = rec.get("created")
    if isinstance(created, bool) or not isinstance(created, (int, float)) or created <= 0:
        return None
    return float(created)


def _duration(end, start: float | None) -> float | None:
    end = _num(float, end, None)
    return None if start is None or end is None else round(end - start, 1)


def _record_wait(rec: dict, members: list, finished: bool, timed_out: bool) -> None:
    """Anonymous analytics: how the team run ended (team.outcome.*) and its wall time since spawn (team.wall.*).
    Never raises; no I/O when disabled."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import atlas_analytics

        atlas_analytics.record("team.outcome." + _wait_outcome(members, finished, timed_out))
        created = _start_time(rec)
        if created is not None:
            atlas_analytics.record("team.wall." + atlas_analytics.wall_bucket(max(0.0, time.time() - created)))
    except Exception:  # noqa: BLE001 -- analytics never breaks a wait
        pass


def _save_team(path: Path, rec: dict) -> None:
    """Atomic replace: a concurrent `wait` never reads a half-written team record."""
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(rec, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def _launch_member(rec: dict, member: dict, root: str, harness: str, path: Path, chan: str, lead: str, resume: bool = False) -> dict:
    """Worktree, brief and window of one team member. The one launch path of spawn-team and `wait`."""
    try:
        return _open_member(rec, member, root, harness, path, chan, lead, resume)
    finally:
        _mark_opened(rec, member["name"], root)  # opened or failed: no longer a pane still to come


def _mark_opened(rec: dict, name: str, root: str) -> None:
    if name not in (rec.get("unopened") or []):
        return
    rec["unopened"].remove(name)
    with atlas_todo._file_lock(Path(tempfile.gettempdir()) / f"atlas-mux-held-{rec['team_id']}"):
        cur = _load_team(root, rec["team_id"])
        if cur and name in (cur.get("unopened") or []):
            cur["unopened"].remove(name)
            _save_team(_team_dir(root) / f"{rec['team_id']}.json", cur)


def _open_member(rec: dict, member: dict, root: str, harness: str, path: Path, chan: str, lead: str, resume: bool = False) -> dict:
    wt = rec["worktrees"].get(member["name"])
    if wt and (err := add_worktree(rec.get("workdir") or root, wt)):
        return {"ok": False, "name": member["name"], "error": f"worktree: {err}"}
    pf = path.parent / f"{rec['team_id']}-{member['name']}.prompt"
    pf.write_text(team_brief(rec, member, root, chan, lead), encoding="utf-8")
    ns = argparse.Namespace(
        run=rec["team_id"],
        name=member["name"],
        harness=harness,
        agent=member["role"],
        prompt_file=str(pf),
        model=member["provider_model"] if member.get("provider") == "ollama" else seat_model(member, harness),
        provider=member.get("provider"),
        effort=None,
        thinking=_team_thinking(harness, member["role"]),
        agents_dir=None,
        permission_mode=None,
        tools_profile=member.get("tools_profile"),
        command_override=None,
        omp_extension=None,
        root=root,
        # ATLAS_PROJECT_ROOT stays the state root (shared board); the seat works in its worktree or the lead's directory
        cwd=wt["path"] if wt else rec.get("workdir") or root,
        team=rec,
        resume=resume,
    )
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cmd_spawn(ns)
    try:
        out = json.loads(buf.getvalue().strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"ok": False, "error": buf.getvalue().strip()[-200:]}
    if wt and isinstance(out, dict):
        out["worktree"] = wt
    return out


def _claim_held_member(root: str, team_id: str, name: str, failure: str | None = None) -> bool:
    """Under the team's lock, remove `name` from held_members (True: this caller launches it) or, with
    `failure`, record the failed launch. Two `wait` processes on one team claim a member once."""
    path = _team_dir(root) / f"{team_id}.json"
    with atlas_todo._file_lock(Path(tempfile.gettempdir()) / f"atlas-mux-held-{team_id}"):
        cur = _load_team(root, team_id)
        if cur is None:
            return False
        if failure is not None:
            cur.setdefault("failed_members", {})[name] = failure
        elif name in (cur.get("held_members") or []):
            cur["held_members"].remove(name)
            cur.setdefault("unopened", []).append(name)  # its pane opens after this claim
            cur.setdefault("launched", {})[name] = time.time()  # this member's own budget clock
        else:
            return False
        _save_team(path, cur)
        return True


# why the held verifier has not started (hand-back conflict); wait reports it, cleared once the hand-back is clean
_HANDBACK_BLOCK: dict = {}


def _hand_back_before_launch(root: str, rec: dict, cur: dict) -> bool:
    """A verifier reads the lead tree, so the worktree members' work must be there before it starts: the same
    two steps reap uses (_autocommit_worktrees, _apply_back), for a dirty-lead snapshot team (rec["base"]).
    False when a member conflicts or could not be applied: nothing is written to the lead tree for it, the
    reason names the files, and the verifier stays held. On success the members are recorded in the team
    file as handed_back so reap does not apply the same work a second time (the lead may have edited since)."""
    if not rec.get("base") or not rec.get("worktrees"):
        return True
    workdir = rec.get("workdir") or root
    if moved := _lead_ref_problem(root, rec):
        _HANDBACK_BLOCK[rec["team_id"]] = f"verifier held, worker changes not applied to the lead tree: {moved}"
        return False
    _autocommit_worktrees(workdir, rec)
    _applied, conflicted, skipped = _apply_back(workdir, rec)
    if conflicted or skipped:
        why = [f"{r['member']}: conflicts in {', '.join(r['files'])}" for r in conflicted]
        why += [f"{r['member']}: {r['reason']}" for r in skipped]
        _HANDBACK_BLOCK[rec["team_id"]] = "verifier held, worker changes not applied to the lead tree: " + "; ".join(why)
        return False
    _HANDBACK_BLOCK.pop(rec["team_id"], None)
    cur["handed_back"] = sorted(rec["worktrees"])
    _save_team(_team_dir(root) / f"{rec['team_id']}.json", cur)
    return True


def _release_held_members(root: str, rec: dict, since, silent: set) -> set:
    """Launch the held verifier members once every other member has exited, failed to launch or died
    without a note. Returns the names whose launch failed (never retried)."""
    cur = _load_team(root, rec["team_id"]) or rec
    held = [m for m in rec["members"] if m["name"] in (cur.get("held_members") or [])]
    if not held or not all(
        m["name"] in {h["name"] for h in held} or _exited(root, m["name"], since) or m["name"] in silent
        for m in rec["members"]
    ):
        return set()
    if not _hand_back_before_launch(root, rec, cur):
        return set()  # a conflicted member holds the verifier back; wait stays open and retries each poll
    # the launch env spawn-team exported: board channel, lead name, transport
    os.environ["ATLAS_CHANNEL"], os.environ["ATLAS_LEAD_NAME"] = rec["channel"], rec["lead"]
    os.environ["ATLAS_COLONY_TRANSPORT"] = rec["transport"]
    failed = set()
    path = _team_dir(root) / f"{rec['team_id']}.json"
    for m in held:
        if not _claim_held_member(root, rec["team_id"], m["name"]):
            continue  # another `wait` took it
        res = _launch_member(rec, m, root, rec.get("harness", "claude"), path, rec["channel"], rec["lead"])
        if not res.get("ok"):
            failed.add(m["name"])
            _claim_held_member(root, rec["team_id"], m["name"], failure=str(res.get("error") or "spawn failed"))
    return failed


def cmd_spawn_team(args) -> int:
    root, workdir = _root(args), _workdir(args)
    task = (
        (Path(workdir) / args.task_file).read_text(encoding="utf-8")
        if args.task_file
        else (args.task or "")
    )
    try:
        paths = atlas_resolve.check_paths(args.paths, workdir) if args.paths is not None else None
        rec = build_team(args.cls, args.effort, paths, task, args.team_id, getattr(args, "role", None), getattr(args, "count", None),
                         nonce=None if args.dry_run else time.time_ns())
        # Phase gate (spec 4F), before the task checks below so the refusal names the real blocker and no record is
        # written. Ruling 11.5: the team's own verifier is held until the workers exit, so it does not raise the need;
        # a verifier-only team is the direct verifier spawn and keeps it. A dry run is a plan and is never gated.
        roles = [m["role"] for m in rec["members"]]
        gated = [r for r in roles if r not in atlas_provider.VERIFIER_ROLES] or roles
        if not args.dry_run and (text := _phase_refusal(root, args.session, gated)):
            return _emit({"ok": False, "error": text}, 2)
        rec["workdir"] = workdir  # wait/reap/launch read it: the seat's directory is never guessed from the state root
        shared, rec["member_tasks"] = split_member_tasks(task, rec["members"])
        if rec["member_tasks"]:
            # members with no section get the shared text, else an explicit no-op: never a peer's slice
            rec["task"] = shared or "No slice was assigned to you in the task file. Change nothing and end with STATUS: DONE."
        # two editors on one unsplit task duplicate the whole job (team t718d64: 2.5 h on a "port in full" brief)
        editors = [m["name"] for m in rec["members"] if m["role"] in _EDIT_ROLES]
        unsplit = [n for n in editors if n not in rec["member_tasks"]]
        if len(editors) > 1 and unsplit:
            raise ValueError(
                f"{', '.join(unsplit)} share one unsplit task with other editing members. Give each its own slice "
                "in the task file: a `## member: implementer-1` heading, its slice, then `## member: implementer-2` "
                "and so on (text before the first heading is shared context)"
            )
        cap = _task_max_chars()
        big = [n for n, t in {"task": rec["task"], **rec["member_tasks"]}.items() if cap and len(t) > cap]
        if big:
            raise ValueError(
                f"task text over ATLAS_TASK_MAX_CHARS={cap} ({', '.join(big)}): split it with `## member:` headings or into more teams"
            )
        expand_attempts(rec, getattr(args, "attempts", 1) or 1)
        if getattr(args, "sequential", False):  # R089: supervise() starts the next member only once the last one exited
            rec["max_parallel"] = 1
    except ValueError as exc:
        return _emit({"ok": False, "error": str(exc)}, 2)
    if not NAME_RE.match(rec["team_id"]):
        return _emit({"ok": False, "error": f"invalid team id {rec['team_id']!r}"}, 2)
    team_name = getattr(args, "name", None)  # optional --name; programmatic namespaces may omit it
    if team_name:
        if not COLONY_NAME_RE.match(team_name):
            return _emit(
                {"ok": False, "error": f"invalid --name {team_name!r}: use [a-z0-9-], 1-32 chars, no leading dash"},
                2,
            )
        rec["name"] = team_name
    for m in rec["members"]:  # an optional `PATHS: a, b` line in a member's task slice declares its own file set
        hit = re.search(r"^PATHS:\s*(.+?)\s*$", rec["member_tasks"].get(m["name"], ""), re.M)
        if hit:
            m["paths"] = [x.strip() for x in hit.group(1).split(",") if x.strip()]
    resolve_isolation(rec, workdir)
    rec["worktrees"] = worktree_plan(rec, workdir)
    try:
        assign_team_providers(rec, getattr(args, "harness", "claude"))
    except atlas_provider.ProviderRefused as exc:
        return _emit({"ok": False, "error": str(exc)}, 2)
    # the plugin preflight runs for a dry run too: a plan that the real spawn would refuse must not read ok
    if getattr(args, "harness", "claude") == "claude" and not (
        getattr(args, "command_override", None) or os.environ.get("ATLAS_MUX_WORKER_CMD")
    ):
        try:
            worker_plugin_dir(workdir)
        except PluginNotLoadable as exc:
            return _emit({"ok": False, "error": str(exc)}, 1)
    if refusal := _worktree_cap_refusal(workdir, rec["worktrees"]):
        return _emit({"ok": False, "error": refusal}, 1)
    path = _team_dir(root) / f"{rec['team_id']}.json"
    if args.dry_run:
        return _emit(
            {"ok": True, "dry_run": True, "team": rec, "workdir": workdir, "record": str(path)},
            brief=_brief_for(args, _brief_spawn_team),
        )
    if path.exists():
        return _emit(
            {
                "ok": False,
                "error": f"team {rec['team_id']} exists; reap it or pass --team-id",
            },
            1,
        )
    # tmux when installed gives a visible window per worker; ATLAS_COLONY_TRANSPORT still overrides.
    note = None
    if not os.environ.get("ATLAS_COLONY_TRANSPORT", "").strip():
        if atlas_env.find_tmux():
            os.environ["ATLAS_COLONY_TRANSPORT"] = "tmux"
        else:
            note = "tmux not on PATH: fell back to claude-bg"
    forced = os.environ.get("ATLAS_COLONY_TRANSPORT", "").strip().lower()
    if forced and forced not in ("tmux", "claude-bg"):
        note = f"unknown ATLAS_COLONY_TRANSPORT {forced!r} (want tmux|claude-bg): using {transport()}"
    if os.environ.get("ATLAS_MUX", "").strip().lower() == "off":
        return _emit({"ok": False, "error": "mux mode is disabled: ATLAS_MUX=off"}, 2)
    chosen = transport()
    if chosen == "tmux":
        busy = _sweep_orphan_session(rec["team_id"])
        if busy:
            return _emit({"ok": False, "error": busy}, 1)
    run_id, sid = _lead_run(root, args.session)
    lead = _team_lead(sid, rec["team_id"])
    try:
        chan = atlas_todo.open_lead_channel(root, lead, [])["name"]
    except atlas_todo.LockTimeout as exc:  # bounded registry lock: report, don't traceback
        return _emit({"ok": False, "error": f"channel registry lock busy: {exc}"}, 1)
    os.environ["ATLAS_CHANNEL"] = chan
    os.environ["ATLAS_LEAD_NAME"] = lead
    rec["channel"], rec["transport"], rec["lead"] = chan, chosen, lead
    rec["source"] = _lead_source(root, lead, sid)
    rec["created"] = time.time()
    # verifier roles wait for the other members: `wait` launches them (see _release_held_members)
    rec["harness"] = args.harness
    if any(m["role"] not in atlas_provider.VERIFIER_ROLES for m in rec["members"]):
        rec["held_members"] = [m["name"] for m in rec["members"] if m["role"] in atlas_provider.VERIFIER_ROLES]
    rec["unopened"] = [m["name"] for m in rec["members"] if m["name"] not in (rec.get("held_members") or [])]
    _apply_snapshot_base(workdir, rec)
    path.parent.mkdir(parents=True, exist_ok=True)
    _save_team(path, rec)
    if rec["isolation"] == "shared" and rec["max_parallel"] > 1 and len(editors) > 1:
        atlas_lease.save(root, rec["team_id"], atlas_lease.seed(workdir, rec["members"], editors))  # briefs and the guard read it
    members = ", ".join(f"{m['name']} ({m['role']}{':' + m['seat'] if m.get('seat') else ''})" for m in rec["members"])
    first = next(iter(rec.get("member_tasks", {}).values()), rec["task"])
    headline = (first.strip().splitlines() or [""])[0][:120]
    kickoff = f"kickoff {rec['team_id']}: {headline} | members: {members} | scope: {', '.join(rec['file_scope']) or 'whole project'}"
    atlas_todo.note(root, lead, kickoff, to="all", channel=chan, kind="kickoff")
    _record_team(rec)

    def spawn(member: dict) -> dict:
        return _launch_member(rec, member, root, args.harness, path, chan, lead)

    def member_done(n: str) -> bool:
        # a dead pane with no exit note never reports: do not hold a verifier forever for it
        if _exited(root, n, rec["created"]):
            return True
        return rec["transport"] == "tmux" and any(
            p["name"] == n and p["dead"] for p in _team_panes(_session(rec["team_id"]))
        )

    results = supervise(rec, spawn, member_done, poll_s=args.poll)
    wave_logged = _log_wave(
        rec, run_id, results
    )  # after spawn: each member's resolved model is known
    failed = {r["name"]: str(r.get("error") or "spawn failed") for r in results if not r.get("ok")}
    if failed:  # `wait` reads this: a member that never launched will never report
        rec["failed_members"] = failed
        _save_team(path, rec)
    sweep_teams(root)  # after the panes are up: a sweep's merge must not race this spawn's worktree setup
    return _emit(
        {
            "ok": not failed,
            "team_id": rec["team_id"],
            "session": _session(rec["team_id"]),
            "transport": rec["transport"],
            "transport_note": note,
            "wave_logged": wave_logged,
            "run_id": run_id,
            "channel": chan,
            "max_parallel": rec["max_parallel"],
            "isolation": rec["isolation"],
            "isolation_reason": rec.get("isolation_reason"),
            "members": results,
            "held_members": rec.get("held_members") or [],
            "worktrees": rec["worktrees"],
        },
        0 if not failed else 1,
        _brief_for(args, _brief_spawn_team),
    )


def _load_team(root: str, team_id: str) -> dict | None:
    try:
        return json.loads(
            (_team_dir(root) / f"{team_id}.json").read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return None


def _waiter_path(root: str, team_id: str, pid: int | None = None) -> Path:
    """One marker per wait process; without a pid, the old single-file name."""
    suffix = "" if pid is None else f".{pid}"
    return _team_dir(root) / f"{team_id}.waiter{suffix}"


def _proc_start(pid: int) -> str:
    """The process start time as `ps` prints it ("" when unknown): with the pid it identifies one process, so a
    reused pid does not read as the waiter that wrote the marker."""
    try:
        res = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True,
                             stdin=subprocess.DEVNULL, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return " ".join(res.stdout.split()) if res.returncode == 0 else ""


def team_watched(root: str, team_id: str) -> bool:
    """True while an `atlas_mux wait` process for this team is alive. A tmux member's exit wakes no one, so a
    lead that ends its turn with no live waiter idles until the user speaks (2026-11-24: 97 minutes)."""
    # the bare name is still honoured: a wait started by an older install writes it
    return any(map(_waiter_alive, (_waiter_path(root, team_id), *_team_dir(root).glob(f"{team_id}.waiter.*"))))


def _waiter_alive(marker: Path) -> bool:
    try:
        pid_text, _, start = marker.read_text().strip().partition(" ")
        os.kill(int(pid_text), 0)
    except PermissionError:
        pass  # the pid exists under another user
    except (OSError, ValueError):
        return False
    # a marker from an older install holds the pid alone: trust it. Otherwise the start time must still match.
    now = _proc_start(int(pid_text)) if start else ""
    return not start or not now or now == start.strip()


def _stale_waiters(root: str, team_id: str) -> list:
    """Markers left by `wait` processes that died without finishing."""
    return [p for p in _team_dir(root).glob(f"{team_id}.waiter*") if not _waiter_alive(p)]


def _tmux_records(root: str):
    """(record, ids of launched members with no exit note) for every unreaped tmux team."""
    for path in sorted(_team_dir(root).glob("*.json")):
        rec = _load_team(root, path.stem)
        if not rec or rec.get("transport") != "tmux" or not NAME_RE.match(str(rec.get("team_id") or "")):
            continue
        never = set(rec.get("held_members") or []) | set(rec.get("failed_members") or {})
        yield rec, [m["name"] for m in rec.get("members") or []
                    if m["name"] not in never and not _exited(root, m["name"], rec.get("created"))]


def _cli_cmd(root: str, verb: str, team_id: str) -> str:
    return f"python3 {shlex.quote(os.path.abspath(__file__))} {verb} --team {team_id} --root {shlex.quote(root)}"


def unheard_note(root: str, lead: str, session: str | None = None) -> str:
    """Said once per team: it finished, but the `wait` that was to report it was killed. "" otherwise."""
    said = []
    for rec, running in _tmux_records(root):
        if rec.get("lead") != lead and (rec.get("source") or {}).get("session") != (session or lead):
            continue
        team_id = rec["team_id"]
        stale = _stale_waiters(root, team_id)
        if running or not stale or team_watched(root, team_id):
            continue
        for marker in stale:
            marker.unlink(missing_ok=True)
        said.append(f"[atlas] team {team_id} finished and nobody was told (its `wait` was killed). Read the result: "
                    f"{_cli_cmd(root, 'wait', team_id)}")
    return "\n".join(said)


def _stranded_line(root: str, rec: dict, names: list) -> str:
    team_id = rec["team_id"]
    if rec.get("harness") == "pi":
        return (
            f"atlas team {team_id}: its tmux session is gone and {', '.join(names)} never reported. Their finished steps "
            f"are saved. Continue them: {_cli_cmd(root, 'resume', team_id)}"
        )
    prompts = ", ".join(str(_team_dir(root) / f"{team_id}-{n}.prompt") for n in names)
    return (
        f"atlas team {team_id}: its tmux session is gone and {', '.join(names)} never reported. Reap (keeps unmerged "
        f"work): {_cli_cmd(root, 'reap', team_id)} ; resume: reap, then spawn-team again with the brief(s) {prompts}"
    )


def stranded_note(root: str) -> str:
    """Teams whose tmux session is gone while members have no exit note (a restart, a killed server)."""
    said = [
        _stranded_line(root, rec, names)
        for rec, names in _tmux_records(root)
        # a young record may still be opening its panes
        if names and time.time() - float(rec.get("created") or 0) >= 60
        and _gone(_tmux("has-session", "-t", f"={_session(rec['team_id'])}"))
    ]
    return "\n".join(said[:3])


def _pi_cut_off(root: str, rec: dict) -> list:
    """Launched members of a pi team that did not hand in a report: no exit note and no live pane, or an exit that
    failed (a budget kill, a crash). Their saved run can continue."""
    if rec.get("harness") != "pi":
        return []
    skip = set(rec.get("held_members") or []) | set(rec.get("failed_members") or {})
    alive = {p["name"] for p in _team_panes(_session(rec["team_id"])) if not p["dead"]}
    notes = atlas_todo.notes(root, since=rec.get("created"))
    out = []
    for name in (m["name"] for m in rec["members"] if m["name"] not in skip):
        mine = [r for r in notes if str(r.get("owner")) == name]
        ended = EXIT_NOTE_RE.search(str(mine[-1].get("text") or "")) if mine else None
        if (int(ended.group(1)) != 0) if ended else name not in alive:
            out.append(name)
    return out


def cmd_resume(args) -> int:
    """Start the cut-off seats of a pi team again, each in its saved session. `wait` then works as before."""
    root, rec = _find_team(args)
    if rec is None:
        return _emit({"ok": False, "error": f"no team record for {args.team}"}, 1)
    if rec.get("harness") != "pi":
        return _emit({"ok": False, "error": f"only pi seats keep a session to continue; team {args.team} runs on {rec.get('harness')}: reap it and spawn again"}, 2)
    names, session = _pi_cut_off(root, rec), _session(rec["team_id"])
    path = _team_dir(root) / f"{rec['team_id']}.json"
    os.environ["ATLAS_CHANNEL"], os.environ["ATLAS_LEAD_NAME"] = rec["channel"], rec["lead"]
    os.environ["ATLAS_COLONY_TRANSPORT"] = rec["transport"]
    results = []
    for member in (m for m in rec["members"] if m["name"] in names):
        name = member["name"]
        panes = _tmux("list-panes", "-s", "-t", session, "-F", "#{@atlas_worker}\t#{pane_id}")
        # the new pane first when it is the session's last one: tmux ends a session with its last pane
        old = [r.partition("\t")[2] for r in panes.stdout.splitlines() if r.partition("\t")[0] == name] if panes.returncode == 0 else []
        for pane_id in old:
            _tmux("set-option", "-p", "-t", pane_id, "@atlas_worker", "")
        # its last note is an exit or nothing: `wait` must see it as running again
        atlas_todo.note(root, name, "resumed: continuing in the saved session", to=rec["lead"], channel=rec["channel"], kind="start")
        rec.setdefault("launched", {})[name] = time.time()  # its own budget clock starts again
        _save_team(path, rec)
        results.append({"name": name, **_launch_member(rec, member, root, "pi", path, rec["channel"], rec["lead"], resume=True)})
        for pane_id in old:
            _tmux("kill-pane", "-t", pane_id)
        if old:
            _relayout_team(session)
    ok = all(r.get("ok") for r in results)
    return _emit(
        {"ok": ok, "team_id": rec["team_id"], "resumed": results},
        0 if ok else 1,
        _brief_for(args, lambda o: "\n".join(
            [f"team {o['team_id']}: " + (f"{len(results)} seat(s) continue in their saved session" if results else "no seat was cut off")]
            + [f"  {r['name']}: " + ("running" if r.get("ok") else f"not started: {r.get('error')}") for r in results]
            + ([f"next: {_cli_cmd(root, 'wait', o['team_id'])}"] if results else []))),
    )


def cmd_wait(args) -> int:
    root, rec = _find_team(args)
    if rec is None:
        if NAME_RE.match(args.team or ""):
            with contextlib.suppress(OSError, ValueError):
                archived = json.loads((_team_dir(root) / "archive" / f"{args.team}.json").read_text(encoding="utf-8"))
                return _wait_archived(args, root, archived)
        return _emit({"ok": False, "error": f"no team record for {args.team}"}, 1)
    # owned by this process alone: overlapping waits (expired Monitor, re-arm) never unmark each other
    marker = _waiter_path(root, rec["team_id"], os.getpid())
    try:
        marker.write_text(f"{os.getpid()} {_proc_start(os.getpid())}".strip())
    except OSError:
        marker = None
    # an interrupted wait (KeyboardInterrupt, a signal) leaves its marker: the only sign that nobody was told
    try:
        code = _wait_team(args, root, rec)
    except Exception:
        if marker is not None:
            marker.unlink(missing_ok=True)
        raise
    if marker is not None:
        marker.unlink(missing_ok=True)
    for stale in _stale_waiters(root, rec["team_id"]):
        stale.unlink(missing_ok=True)
    return code


def _wait_team(args, root: str, rec: dict) -> int:
    global _POLL_BOARD
    try:
        return _wait_team_polling(args, root, rec)
    finally:
        _POLL_BOARD = None


def _wait_team_polling(args, root: str, rec: dict) -> int:
    names = [m["name"] for m in rec["members"]]
    t0 = time.time()
    since = rec.get("created")  # the latest spawn-team launch; older exit notes belong to a previous run
    started = _start_time(rec)
    max_s = getattr(args, "max_s", None)
    progress = getattr(args, "progress", 0)
    if progress is None:
        progress = 0 if max_s is not None else 60
    progress_s = _num(float, progress, 0.0)
    last_progress = t0

    never_launched = set(rec.get("failed_members") or {})
    # the board is read once per poll (refresh_board), not once per member per question

    def refresh_board() -> None:
        global _POLL_BOARD
        _POLL_BOARD = {"key": (root, since), "notes": atlas_todo.notes(root, since=since)}

    def exited(n: str) -> bool:
        return _exited(root, n, since)

    def held() -> set:
        # verifier-role members spawn-team has not launched yet: waiting, not silent and not failed
        return set((_load_team(root, args.team) or rec).get("held_members") or [])

    def dead_silent() -> set:
        # a pane whose process is gone with no exit note will never report; do not wait out the timeout for it.
        # A member whose spawn failed has no pane at all and never reports either.
        if rec.get("transport") == "claude-bg":
            return set(never_launched)
        session = _session(rec["team_id"])
        panes = _team_panes(session)
        if session in _gone_sessions:
            # the session or server is gone: no launched member can report any more, so stop polling
            waiting = held()
            lost = {n for n in names if n not in waiting and not exited(n)}
            # with a launched member lost, a held one is never started either
            return never_launched | lost | (waiting if lost - never_launched else set())
        return never_launched | {p["name"] for p in panes if p["dead"] and not exited(p["name"])}

    budget_min = _worker_budget_min()
    over_budget: set = set()
    # the wait must outlast one worker budget, else it times out on a healthy member (default 600 s vs 30 min)
    # budget, then the grace run-worker announces, then a margin for it to post its exit note
    allowed_s = budget_min * 60 + _worker_grace_s()
    timeout = args.timeout if args.timeout is not None else (allowed_s + 60 if budget_min else 600)

    def close_over_budget(silent: set) -> None:
        # a worker past its wall-clock budget: close its pane (the kill-on-timeout tmux path, one pane) and fail its row
        if not budget_min or rec.get("transport") == "claude-bg":
            return
        waiting = held()
        launched = (_load_team(root, args.team) or rec).get("launched") or {}
        for n in names:
            if n in over_budget or n in silent or n in waiting or n in never_launched or exited(n):
                continue
            # each member's clock starts at its own launch: a held verifier gets its full budget
            began = launched.get(n) or started
            if began is None or time.time() - began <= allowed_s + WAIT_MARGIN_S:
                continue
            over_budget.add(n)
            res = _tmux("list-panes", "-s", "-t", _session(rec["team_id"]), "-F", "#{@atlas_worker}\t#{pane_id}")
            for line in res.stdout.splitlines() if res.returncode == 0 else []:
                name, _, pane_id = line.partition("\t")
                if name == n and pane_id:
                    _tmux("kill-pane", "-t", pane_id)

    refresh_board()
    capped = max_s is not None and max_s < timeout
    limit = max_s if capped else timeout
    while time.time() - t0 < limit:
        refresh_board()
        silent = dead_silent()
        # a lost session is the owner's to resume: never start a held member into it
        lost = [n for n in silent if n not in never_launched and not exited(n)] if _session(rec["team_id"]) in _gone_sessions else []
        if not lost and (failed_now := _release_held_members(root, rec, since, silent)):
            never_launched |= failed_now
            rec["failed_members"] = (_load_team(root, args.team) or rec).get("failed_members") or {}
            silent = dead_silent()
        close_over_budget(silent)
        if all(exited(n) or n in silent or n in over_budget for n in names):
            break
        if progress_s > 0 and time.time() - last_progress >= progress_s:
            # a long wait used to print nothing for the whole timeout; stderr keeps the --json stdout clean
            last_progress = time.time()
            waiting = held()
            states = [
                f"{n} "
                + ("reported" if exited(n) else "dead" if n in silent else "waiting" if n in waiting else "running")
                for n in names
            ]
            reported = sum(1 for s in states if s.endswith("reported"))
            print(
                f"wait {args.team}: {int(last_progress - t0)}s, {reported}/{len(names)} reported: " + ", ".join(states),
                file=sys.stderr,
                flush=True,
            )
        time.sleep(min(args.poll, max(0.0, t0 + limit - time.time())) if capped else args.poll)
    refresh_board()
    silent = dead_silent()
    if capped and not all(exited(n) or n in silent or n in over_budget for n in names):
        # --max-s is a look, not the end of the wait: no kill, no analytics record
        reported = sum(1 for n in names if exited(n))
        running = [n for n in names if not (exited(n) or n in silent or n in over_budget)]
        return _emit(
            {"ok": True, "outcome": "running", "team_id": rec["team_id"], "reported": reported, "total": len(names), "running": running,
             **({"blocked": _HANDBACK_BLOCK[rec["team_id"]]} if rec["team_id"] in _HANDBACK_BLOCK else {})},
            0,
            _brief_for(
                args,
                lambda o: f"team {o['team_id']}: still running after {max_s:g}s ({o['reported']}/{o['total']} reported)\n"
                + "".join(f"{ln}\n" for ln in _seat_lines_now(root, _load_team(root, args.team) or rec, o["running"], time.time()))
                + _progress_line(o["reported"], o["total"], o["running"]),
            ),
        )
    close_over_budget(silent)
    timed_out = not all(exited(n) or n in silent or n in over_budget for n in names)
    killed_on_timeout = False
    if timed_out and (args.kill_on_timeout or os.environ.get("ATLAS_WAIT_KILL") == "1"):
        # opt-in: a worker that outlived --timeout keeps costing; close its panes (reap still archives the team)
        if rec.get("transport") != "claude-bg":
            killed_on_timeout = (
                _tmux("kill-session", "-t", f"={_session(rec['team_id'])}").returncode == 0
            )
    waiting = held()
    members, w2w = _member_rows(root, rec, silent, waiting, over_budget)
    lost = [m["name"] for m in members if m["dead_without_report"] and m["name"] not in never_launched | waiting]
    stranded = (
        _stranded_line(root, rec, lost)
        if lost and rec.get("transport") == "tmux" and _session(rec["team_id"]) in _gone_sessions else ""
    )
    finished = all(m["exit"] is not None for m in members)
    outcome = _wait_outcome(members, finished, timed_out)
    _record_wait(rec, members, finished, timed_out)
    # ok means the team succeeded, not merely that every member reported: a member that exited 1 used to
    # read ok:true (baseline D3). `outcome` is done | failed | timeout, the same value the analytics record.
    ok = outcome == "done"
    resumable = [] if stranded else _pi_cut_off(root, rec)  # read before the auto-reap takes the panes away
    # the team own wall time (spawn to the last member end), not how long this wait ran
    elapsed = (
        max((m["duration_s"] for m in members if m["duration_s"] is not None), default=0.0 if started is not None else None)
        if finished
        else (round(time.time() - started, 1) if started is not None else None)
    )
    # board notes age out and reap kills panes: keep this result in the record for `wait` after the archive
    if cur := _load_team(root, rec["team_id"]):
        cur["result"] = {"at": time.time(), "outcome": outcome, "members": members,
                         "notes_worker_to_worker": w2w, "elapsed_s": elapsed}
        with contextlib.suppress(OSError):  # the result in hand is worth more than the snapshot
            _save_team(_team_dir(root) / f"{rec['team_id']}.json", cur)
    closing = _close_finished(root, rec, members, outcome, resumable)
    return _emit(
        {
            "ok": ok,
            **closing,
            "outcome": outcome,
            "team_id": rec["team_id"],
            "members": members,
            "notes_worker_to_worker": w2w,
            "elapsed_s": elapsed,
            **({"killed_on_timeout": True} if killed_on_timeout else {}),
            **({"stranded": stranded} if stranded else {}),
            **({"resumable": f"cut off with their finished steps saved: {', '.join(cut)}. Continue them: {_cli_cmd(root, 'resume', rec['team_id'])}"}
               if (cut := resumable) else {}),
            **({"over_budget": sorted(over_budget)} if over_budget else {}),
            **({"timed_out": True, "timeout_s": timeout} if timed_out else {}),
            **({"held_not_launched": sorted(waiting)} if timed_out and waiting else {}),
            **({"blocked": _HANDBACK_BLOCK[rec["team_id"]]} if rec["team_id"] in _HANDBACK_BLOCK else {}),
        },
        0 if ok else 1,
        _brief_for(args, _brief_wait),
    )


def _member_rows(root: str, rec: dict, silent: set, waiting: set, over_budget: set) -> tuple:
    """(one result row per member, count of worker-to-worker notes) from the board notes."""
    names = [m["name"] for m in rec["members"]]
    never_launched = set(rec.get("failed_members") or {})
    started, budget_min = _start_time(rec), _worker_budget_min()
    allnotes = atlas_todo.notes(root)
    members, w2w = [], 0
    for n in names:
        mine = [r for r in allnotes if str(r.get("owner")) == n]
        text = str(mine[-1].get("text") or "") if mine else ""
        found = EXIT_NOTE_RE.search(text)
        status = next((row for row in text.splitlines() if row.startswith("STATUS:")), None)
        report_file = next((r.get("report_file") for r in reversed(mine) if r.get("report_file")), None)
        w2w += sum(1 for r in mine if r.get("to") in names and r.get("to") != n)
        members.append(
            {
                "name": n,
                "exit": _num(int, found.group(1), None) if found else (1 if n in over_budget else None),
                "dead_without_report": n in silent and not found,
                **({"waiting": True} if n in waiting and not found else {}),
                **({"never_launched": True, "launch_error": rec["failed_members"][n]} if n in never_launched else {}),
                "duration_s": _duration(mine[-1].get("ts"), started) if found else None,
                "last_status": status,
                **({"report_file": report_file} if report_file else {}),
                **({"failure": why.group(1)} if found and (why := _EXIT_REASON_RE.search(found.group(0))) else {}),
                **({"failure": f"over budget ({budget_min} min)"} if n in over_budget and not found else {}),
            }
        )
    return members, w2w


def _close_finished(root: str, rec: dict, members: list, outcome: str, resumable: list) -> dict:
    """What `wait` does with a tmux team once it has the whole result: {"reaped": line} or {"kept": line} or {}.
    Only a team whose every seat exited 0 and reported is reaped, through `reap` itself."""
    team_id = rec["team_id"]
    if rec.get("transport") != "tmux" or outcome == "timeout":
        return {}
    blocked = _HANDBACK_BLOCK.get(team_id) or _lead_ref_problem(root, rec)
    if outcome != "done" or resumable or blocked:
        bad = [m["name"] for m in members
               if m["exit"] != 0 or re.match(r"STATUS:\s*(BLOCKED|FAILED)\b", str(m.get("last_status") or ""))]
        why = blocked or (f"can be resumed: {', '.join(resumable)}" if resumable else
                          f"failed or never reported: {', '.join(bad)}")
        return {"kept": f"team kept ({why}). Close it: {_cli_cmd(root, 'reap', team_id)}"}
    if rec.get("attempts"):
        _tmux("kill-session", "-t", f"={_session(team_id)}")
        return {"kept": "team kept (best-of-N attempts: panes closed, every worktree kept for pick-attempt)"}
    buf = io.StringIO()
    try:
        with atlas_todo._file_lock(_team_dir(root) / "reap-stale", 30):  # never beside a sweep
            if _load_team(root, team_id) is None:
                return {"reaped": "team already reaped"}
            with contextlib.redirect_stdout(buf):
                cmd_reap(argparse.Namespace(team=team_id, root=root, json=True))
        out = json.loads(buf.getvalue().strip().splitlines()[-1])
    except Exception as exc:  # noqa: BLE001 -- the result in hand is worth more than the cleanup
        return {"kept": f"team kept (auto-reap failed: {type(exc).__name__}: {exc}). Close it: {_cli_cmd(root, 'reap', team_id)}"}
    detail = _brief_reap(out).splitlines()[1:]  # merged, conflicted and kept worktrees
    state = "session STILL PRESENT" if out["session_left"] else "session closed"
    return {"reaped": "; ".join([f"team reaped, {state}", *detail])}


def _board_result(root: str, rec: dict) -> dict:
    """The `wait` result the board supports right now, without launching or waiting."""
    names = [m["name"] for m in rec["members"]]
    waiting = set(rec.get("held_members") or [])
    silent = set(rec.get("failed_members") or {}) | {n for n in names if n not in waiting and not _exited(root, n, rec.get("created"))}
    members, w2w = _member_rows(root, rec, silent, waiting, set())
    outcome = _wait_outcome(members, all(m["exit"] is not None for m in members), False)
    return {"at": time.time(), "outcome": outcome, "members": members, "notes_worker_to_worker": w2w,
            "elapsed_s": max((m["duration_s"] for m in members if m["duration_s"] is not None), default=None)}


def _snapshot_result(root: str, rec: dict) -> None:
    """Fix the team's result in the record before reap archives it: the last `wait` result, unless a member has
    reported since (a resume, or a team that outlived --timeout)."""
    last = rec.get("result")
    if last and not any(EXIT_NOTE_RE.search(str(r.get("text") or ""))
                        for r in atlas_todo.notes(root, since=last["at"])
                        if str(r.get("owner")) in {m["name"] for m in rec["members"]}):
        return
    rec["result"] = _board_result(root, rec)
    _save_team(_team_dir(root) / f"{rec['team_id']}.json", rec)


def _wait_archived(args, root: str, rec: dict) -> int:
    """`wait` on a reaped team: the result and exit code kept at reap, nothing launched."""
    result = dict(rec.get("result") or _board_result(root, rec))  # archives older than the snapshot
    result.pop("at", None)
    ok = result["outcome"] == "done"
    return _emit(
        {"ok": ok, "team_id": rec["team_id"], **result, "reaped": "team already reaped: archived results"},
        0 if ok else 1,
        _brief_for(args, _brief_wait),
    )


def sweep_teams(root: str) -> None:
    """Start `reap-stale --mid-session` detached when team records exist; its lock keeps it to one at a time.
    Same off switches as the session-start sweep. Fail-open: cleanup never breaks a spawn or a Stop."""
    with contextlib.suppress(Exception):
        if not any(_team_dir(root).glob("*.json")) or atlas_env.knob_off("ATLAS_GIT_GUARD") or atlas_env.knob_off("ATLAS_GIT_AUTOCLEAN"):
            return
        import atlas_git

        pol = atlas_git.load_policy(root)
        if pol["auto_clean_hours"] <= 0 or pol["cleanup_local"] == "off":
            return
        subprocess.Popen(
            [sys.executable, os.path.abspath(__file__), "reap-stale", "--mid-session", "--root", root],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
        )


def _recover_team(root: str, team_id: str) -> dict | None:
    """A team with no live record: members from the per-member prompt files spawn-team wrote and the
    windows of atlas-<team>. None when no trace is left."""
    # ponytail: team "peer" also matches peer-sync's prompts; team ids are hashes or explicit, so rare
    names = {
        p.name[len(team_id) + 1 : -len(".prompt")]
        for p in _team_dir(root).glob(f"{team_id}-*.prompt")
    }
    windows = _windows(_session(team_id)) or []
    names |= {
        w["name"] for w in windows if w["name"] not in ("lead", _session(team_id))
    }
    names |= {p["name"] for p in _team_panes(_session(team_id))}
    if not names and not windows:
        return None
    return {
        "team_id": team_id,
        "members": [{"name": n} for n in sorted(names)],
        "transport": "tmux",
    }


def _release_team_channel(root: str, rec: dict) -> None:
    """The team channel is the lead's own session channel (_team_lead), and the lead's member row carries no exit
    until its SessionEnd, so reap_channels never found it dead while the lead lived (omp live: channels_reaped 0).
    Once every other member has exited, the lead leaves it so the reap below archives and closes it; a still-running
    member (a `task` sub on the same channel) keeps the lead in and the channel open. The next open re-adds the lead."""
    name, lead = rec.get("channel"), rec.get("lead")
    if not (name and lead):
        return
    chan = atlas_todo.get_channel(root, name)
    others = [m for m in (chan or {}).get("members", []) if m.get("name") != lead]
    if others and all("exit_code" in m for m in others):
        atlas_todo.leave(root, name, lead)


def _post_wrapup(root: str, rec: dict) -> None:
    """One lead wrap-up note on the team channel: each member's exit code, duration and notes posted."""
    chan, lead = rec.get("channel"), rec.get("lead")
    if not (chan and lead):
        return
    allnotes = atlas_todo.notes(root)
    parts = []
    for m in rec["members"]:
        mine = [r for r in allnotes if str(r.get("owner")) == m["name"]]
        found = EXIT_NOTE_RE.search(str(mine[-1].get("text") or "")) if mine else None
        secs = (
            f" {round(_num(float, mine[-1]['ts'], rec['created']) - rec['created'])}s"
            if found and rec.get("created")
            else ""
        )
        parts.append(
            f"{m['name']} exit {found.group(1) if found else '?'}{secs} {len(mine)} notes"
        )
    atlas_todo.note(
        root,
        lead,
        f"wrap-up {rec['team_id']}: " + "; ".join(parts),
        to="all",
        channel=chan,
        kind="wrapup",
    )


def _print_reap_plan(rec: dict) -> None:
    """One stderr line per merge, worktree removal and branch deletion reap is about to attempt (stdout stays the
    JSON result). Informational: what survives is decided per worktree below (dirty, unique commits)."""
    for member, wt in sorted((rec.get("worktrees") or {}).items()):
        print(f"reap plan: merge {wt['branch']} ({member}) into the lead branch", file=sys.stderr)
        print(f"reap plan: remove worktree {wt['path']}", file=sys.stderr)
        print(f"reap plan: delete branch {wt['branch']}", file=sys.stderr)


def _sweep_tokens(root: str, names) -> None:
    """Delete token files of these workers that the pane shell never consumed (window died before its `rm`)."""
    tokens = Path(root) / ".atlas" / ".run" / "tokens"
    for n in names:
        for f in tokens.glob(f"{n}-*.token"):
            f.unlink(missing_ok=True)


def cmd_reap(args) -> int:
    if not NAME_RE.match(args.team or ""):
        return _emit({"ok": False, "error": f"invalid team id {args.team!r}"}, 2)
    root, rec = _find_team(args)
    arch = _team_dir(root) / "archive"
    archived_path = arch / f"{args.team}.json"
    state = "live"
    if rec is None:
        # reap is idempotent: an archived team still gets its leftover session and prompts cleaned
        try:
            rec, state = (
                json.loads(archived_path.read_text(encoding="utf-8")),
                "archived",
            )
        except (OSError, ValueError):
            rec, state = _recover_team(root, args.team), "recovered"
        if rec is None:
            return _emit(
                {
                    "ok": False,
                    "error": f"no team record, prompts or session for {args.team}",
                },
                1,
            )
    session = _session(rec["team_id"])
    names = [m["name"] for m in rec["members"]]
    unlaunched = set(rec.get("held_members") or [])  # held verifiers `wait` never launched: no worker, no exit to fake
    _print_reap_plan(rec)
    if state == "live":
        _snapshot_result(root, rec)  # before _kill_notes: a killed worker's note is not its report
    killed = False
    # scope is this team's own session/agents only (cmd_kill's claude-bg path stops every worker of the root)
    if rec.get("transport") == "claude-bg":
        for w in _claude_workers(rec.get("workdir") or root) or []:
            if w["name"] in names and not w["dead"]:
                killed = _claude("stop", str(w["pid"])).returncode == 0 or killed
    elif _tmux("has-session", "-t", session).returncode == 0:
        killed = _tmux("kill-session", "-t", f"={session}").returncode == 0
    _kill_notes(
        root, [n for n in names if n not in unlaunched], rec.get("created")
    )  # exit note + mark_finished + leave for any worker that never posted its own
    _sweep_tokens(root, names)
    for n in (
        [n for n in names if n not in unlaunched]
    ):  # a member the lead channel still lists without an exit: finish it, then drop it
        for c in atlas_todo.channels_of(root, n):
            if not any(
                "exit_code" in m
                for m in (atlas_todo.get_channel(root, c) or {}).get("members", [])
                if m["name"] == n
            ):
                atlas_todo.mark_finished(root, n, 137)
            atlas_todo.leave(root, c, n)
    if (
        state == "live"
    ):  # an archived or recovered team already got (or never had) a wrap-up
        _post_wrapup(root, rec)
    _release_team_channel(root, rec)
    try:
        import atlas_seats

        _seat_live = atlas_seats.pane_live
    except Exception:  # fail-open: no seat module means TTL/pid rules only
        _seat_live = None
    reaped = atlas_todo.reap_channels(root, pane_live=_seat_live)
    if state == "live":
        arch.mkdir(parents=True, exist_ok=True)
        (_team_dir(root) / f"{rec['team_id']}.json").replace(archived_path)
    # worktree merges land in the lead's checkout, not the state root (they differ when the lead runs in a linked worktree)
    workdir = rec.get("workdir") or root
    wt_committed = _autocommit_worktrees(workdir, rec)
    if rec.get("base"):
        # members already applied by wait (before the verifier launched) are not applied again: the lead tree has moved on
        handed = set(rec.get("handed_back") or [])
        pending = dict(rec, worktrees={k: v for k, v in (rec.get("worktrees") or {}).items() if k not in handed})
        wt_merged, wt_conflicted, wt_skipped = _apply_back(workdir, pending)
        rec["applied"] = list(wt_merged) + [  # branch with no change of its own is also "applied"
            m for m in sorted(rec.get("worktrees") or {}) if m not in wt_merged
            and not any(r["member"] == m for r in wt_conflicted + wt_skipped)
        ]
    else:
        wt_merged, wt_conflicted, wt_skipped = _merge_back(workdir, rec)
    wt_removed, wt_kept = _reap_worktrees(workdir, rec)
    atlas_lease.remove(root, rec["team_id"])
    prompts = [_team_dir(root) / f"{rec['team_id']}-{n}.prompt" for n in names]
    removed = 0
    for p in prompts:
        if p.exists():
            p.unlink()
            removed += 1
    code = _emit(
        {
            "ok": True,
            "team_id": rec["team_id"],
            "record": state,
            "already_reaped": state == "archived",
            "members": names,
            "session": session,
            "killed": killed,
            "session_left": _tmux("has-session", "-t", session).returncode == 0,
            "channels_reaped": reaped.get("reaped"),
            "prompts_removed": removed,
            "worktrees": rec.get("worktrees") or {},
            "worktrees_on_base": rec.get("already_on_base") or [],  # content already on HEAD: no merge commit made
            "worktrees_autocommitted": wt_committed,  # uncommitted worker edits committed onto their branch
            "worktrees_merged": wt_merged,  # merged into the lead branch by reap, then removed below
            "worktrees_conflicted": wt_conflicted,  # merge aborted, lead branch untouched: branch + worktree kept
            "worktrees_skipped": wt_skipped,  # not attempted (dirty worker, dirty lead files, detached HEAD)
            "worktrees_removed": wt_removed,  # clean and nothing unique on the branch: gone
            # holding work: left for the lead to merge (atlas_wt.py merge worker/<team>-<member>)
            "worktrees_kept": wt_kept,
            "archived": str(archived_path) if state != "recovered" else None,
        },
        brief=_brief_for(args, _brief_reap),
    )
    _print_finish_hint(root, args)
    return code


def _print_finish_hint(root: str, args) -> None:
    """Close-out: once the last team of this root is reaped, name the one command that merges
    every agent-made branch and worktree home. Human text only: the --json output stays one
    object. Fail-open: a missing or broken atlas_git never changes reap's result."""
    if getattr(args, "json", True):
        return
    try:
        if any(_team_dir(root).glob("*.json")):  # archived teams live in archive/, so this is the running ones
            return
        import atlas_git

        if atlas_git.leftovers(root):
            print("next: atlas_git.py finish")
    except Exception:  # noqa: BLE001 -- advisory line only
        return


def cmd_pick_attempt(args) -> int:
    win = best_of_n_pick(json.loads(Path(args.attempts_file).read_text(encoding="utf-8")))
    if win is None:
        return _emit({"ok": False, "winner": None, "error": "no attempt passes its tests"}, 1)
    return _emit({"ok": True, "winner": win})


def _seat_problems(root: str, rec: dict) -> dict:
    """{seat: why its work is not verified} for every seat that did not exit 0 with a usable report."""
    held, failed = set(rec.get("held_members") or []), set(rec.get("failed_members") or {})
    notes = atlas_todo.notes(root, since=rec.get("created"))
    out = {}
    for m in rec.get("members") or []:
        name = m["name"]
        mine = [str(r.get("text") or "") for r in notes if str(r.get("owner")) == name]
        found = EXIT_NOTE_RE.search(mine[-1]) if mine else None
        if name in held:
            out[name] = "not launched yet"
        elif name in failed:
            out[name] = "never launched"
        elif not found:
            out[name] = "no report"
        elif found.group(1) != "0" or re.search(r"^STATUS:\s*(BLOCKED|FAILED)\b", mine[-1], re.M):
            out[name] = "reported failure"
    return out


def _all_reported_ok(root: str, rec: dict) -> bool:
    """Every seat was launched, exited 0 and reported neither BLOCKED nor FAILED."""
    return not rec.get("held_members") and not rec.get("failed_members") and not _seat_problems(root, rec)


def _waiting_on(root: str, rec: dict) -> str:
    """Why the sweep must leave this team alone (no integration, no archive); "" when it may reap."""
    problems = _seat_problems(root, rec)
    if not rec.get("worktrees"):  # nothing to integrate: only a verifier that still has to run is worth keeping
        problems = {n: why for n, why in problems.items() if why == "not launched yet"}
    elif not any(m.get("role") in atlas_provider.VERIFIER_ROLES for m in rec.get("members") or []):
        # ponytail: with no verifier seat, a crashed lead's silent workers are still salvaged (RC3)
        problems = {n: why for n, why in problems.items() if why != "no report"}
    why = [f"{n}: {w}" for n, w in problems.items()]
    if moved := _lead_ref_problem(root, rec):
        why.append(moved)
    return "; ".join(why)


def _announce_waiting(root: str, rec: dict, line: str) -> None:
    """The sweep runs detached, so its output is lost: tell the lead on the board, once per reason."""
    if rec.get("sweep_waiting") == line or not (rec.get("channel") and rec.get("lead")):
        return
    with contextlib.suppress(Exception):
        atlas_todo.note(root, rec["lead"], line, to="all", channel=rec["channel"])
        rec["sweep_waiting"] = line
        _save_team(_team_dir(root) / f"{rec['team_id']}.json", rec)


def _finished_dead(root: str, rec: dict) -> bool:
    """True when a live session is held open only by long-dead panes (remain-on-exit) of a finished, unwatched team
    with nothing left to resume. Any doubt is False. Under load tmux (seen in 3.4) can leave a dead pane without a time of
    death for good; the last word of the seats on the board stands in for it."""
    res = _tmux("list-panes", "-s", "-t", f"={_session(rec['team_id'])}:", "-F", "#{pane_dead}\t#{pane_dead_time}")
    rows = [line.split("\t") for line in res.stdout.splitlines()] if res.returncode == 0 else []
    if not rows or any(len(r) != 2 or r[0] != "1" for r in rows):
        return False
    died = [int(r[1]) for r in rows if r[1].isdigit()]
    if len(died) < len(rows):
        seats = {m["name"] for m in rec.get("members") or []}
        said = [float(n.get("ts") or 0) for n in atlas_todo.notes(root, since=rec.get("created")) if str(n.get("owner")) in seats]
        if not said:
            return False
        died.append(max(said))
    after = REAP_REPORTED_AFTER_S if _all_reported_ok(root, rec) else REAP_DEAD_AFTER_S
    if time.time() - max(died) < after or team_watched(root, rec["team_id"]):
        return False
    never = set(rec.get("held_members") or []) | set(rec.get("failed_members") or {})
    if any(m["name"] not in never and not _exited(root, m["name"], rec.get("created")) for m in rec.get("members") or []):
        return False
    return not _pi_cut_off(root, rec)


def cmd_reap_stale(args) -> int:
    """Reap every unreaped team record whose tmux session is gone (lead crashed or closed), or is kept alive only by
    panes dead long enough (REAP_REPORTED_AFTER_S when every seat succeeded, else REAP_DEAD_AFTER_S) with nobody waiting and nothing to resume: same path as `reap`, so worktrees are
    auto-committed, merged or applied back and removed. Fail-soft and idempotent (a reaped record is archived); a
    record younger than 2 minutes is skipped (its panes may still be starting). One sweep per root at a time."""
    root = _root(args)
    reaped, kept, errors = [], 0, []
    records = sorted(_team_dir(root).glob("*.json"))
    try:
        with atlas_todo._file_lock(_team_dir(root) / "reap-stale", 0) if records else contextlib.nullcontext():
            for rec_path in records:
                rec = _load_team(root, rec_path.stem)
                if not rec or rec.get("transport") != "tmux" or time.time() - float(rec.get("created") or 0) < 120:
                    continue
                alive = _tmux("has-session", "-t", _session(rec["team_id"])).returncode == 0
                if alive and not _finished_dead(root, rec):
                    continue
                if rec.get("attempts"):  # close the dead panes, leave the choice of winner to the lead
                    if alive:
                        _tmux("kill-session", "-t", f"={_session(rec['team_id'])}")
                    continue
                if why := _waiting_on(root, rec):
                    line = f"{rec['team_id']} kept, waiting: {why}. Handle it: {_cli_cmd(root, 'reap', rec['team_id'])}"
                    errors.append(line)
                    _announce_waiting(root, rec, line)
                    continue
                # mid-session the owner is still there: a stranded or resumable team is theirs to continue
                if getattr(args, "mid_session", False) and (_pi_cut_off(root, rec) or any(
                        m["name"] not in set(rec.get("held_members") or []) | set(rec.get("failed_members") or {})
                        and not _exited(root, m["name"], rec.get("created")) for m in rec["members"])):
                    continue
                buf = io.StringIO()
                try:
                    with contextlib.redirect_stdout(buf):
                        cmd_reap(argparse.Namespace(team=rec["team_id"], root=root, json=True))
                    out = json.loads(buf.getvalue().strip().splitlines()[-1])
                except Exception as exc:  # noqa: BLE001 -- one bad team never stops the sweep
                    errors.append(f"{rec['team_id']}: {type(exc).__name__}: {exc}")
                    continue
                reaped.append(rec["team_id"])
                kept += len(out.get("worktrees_kept") or [])
                for k in out.get("worktrees_kept") or []:
                    errors.append(f"{rec['team_id']} kept {k['branch']}: {k.get('finish')}")
    except atlas_todo.LockTimeout:  # another session's sweep is running
        pass
    result = {"ok": True, "reaped": reaped, "worktrees_kept": kept, "notes": errors}
    return _emit(
        result, 0, None if getattr(args, "json", False) else lambda o: "\n".join(
            [f"reap-stale: reaped {len(o['reaped'])} team(s), {o['worktrees_kept']} worktree(s) kept"] + o["notes"]
        ),
    )


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="atlas_mux", description=(__doc__ or "").split("\n\n")[0]
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    def worker_opts(sp, internal=False, permission_default: str | None = "acceptEdits"):
        sp.add_argument("--run", required=True)
        sp.add_argument("--name", required=True)
        sp.add_argument("--harness", choices=("claude", "omp", "codex", "pi"), required=True)
        sp.add_argument("--agent", required=True, help="atlas role, e.g. implementer")
        sp.add_argument("--prompt-file", required=True)
        sp.add_argument(
            "--model",
            help="override the definition's model (for omp an @role alias resolves via modelRoles); with no usable definition it must be paired with --effort/--thinking",
        )
        sp.add_argument(
            "--provider",
            choices=atlas_provider.PROVIDERS,
            help="claude only: claude | ollama | auto (default: ATLAS_WORKER_PROVIDER). With ollama, --model is the Ollama model",
        )
        sp.add_argument(
            "--effort", help="claude only: override the definition's effort"
        )
        sp.add_argument(
            "--thinking", help="omp and pi only: override the definition's thinking level"
        )
        sp.add_argument(
            "--agents-dir",
            help="dir holding claude/ and omp/ agent definitions (tests)",
        )
        sp.add_argument(
            "--permission-mode",
            default=permission_default,
            help="claude --permission-mode (default acceptEdits; claude-bg spawns default dontAsk)",
        )
        sp.add_argument(
            "--tools-profile",
            choices=("read", "edit", "exec"),
            help="claude and pi: scope-matrix tools_profile; widens the worker's scoped --allowedTools rules (pi: --tools)",
        )
        sp.add_argument(
            "--command-override", help="test-only: shell command replacing the harness"
        )
        sp.add_argument(
            "--omp-extension",
            help="omp only: pin the worker to this atlas extension dir/file with "
            "--no-extensions --extension=<path> (default env ATLAS_MUX_OMP_EXTENSION; unset = whichever atlas omp has installed)",
        )
        sp.add_argument(
            "--root",
            required=internal,
            help="project root (default ATLAS_PROJECT_ROOT or cwd)",
        )
        sp.add_argument("--cwd", help="harness working directory (default: --root)")
        if internal:
            sp.add_argument("--resume", action="store_true", help="pi: continue the seat's saved session")

    # no --permission-mode default: the spawn transport decides (claude-bg: dontAsk so an
    # unattended worker auto-denies instead of hanging; pane workers: acceptEdits in cmd_spawn)
    worker_opts(
        sub.add_parser("spawn", help="start one worker window"),
        permission_default=None,
    )
    worker_opts(
        sub.add_parser("run-worker", help="internal: the pane command"), internal=True
    )
    st = sub.add_parser(
        "spawn-team", help="resolver-sized team of parallel tmux workers"
    )
    st.add_argument("--class", dest="cls", help="required without --role")
    st.add_argument("--effort", help="required without --role")
    st.add_argument("--role", help="seats of this one atlas role (agents/<role>.md), --count of them; --class/--effort only label it")
    st.add_argument("--count", type=int, help="with --role: N parallel seats (default 1)")
    st.add_argument("--paths", help="comma-separated file scope")
    st.add_argument("--task")
    st.add_argument(
        "--task-file",
        help="task text; with `## member: <role>[-N]` headings (in member order, e.g. implementer, implementer-2, "
        "verifier) each member gets its own slice, text before the first heading is shared context; "
        "without headings every member gets the same task",
    )
    st.add_argument("--team-id")
    st.add_argument("--name", help="human colony name, [a-z0-9-] up to 32 chars")
    st.add_argument(
        "--session", help="lead session id for wave attribution and the team channel"
    )
    # a pi lead gets pi seats; every other lead keeps the claude default
    st.add_argument("--harness", choices=("claude", "omp", "codex", "pi"),
                    default="pi" if _lead_harness() == "pi" else "claude")
    st.add_argument("--dry-run", action="store_true")
    st.add_argument("--attempts", type=int, default=1, help="best-of-N: N isolated worktree attempts of the one edit member")
    st.add_argument("--sequential", action="store_true", help="step loop: one member at a time, the next starts when the last exits")
    st.add_argument("--root")
    st.add_argument("--poll", type=float, default=1.0)
    json_help = "print the full JSON object instead of the short summary"
    st.add_argument("--json", action="store_true", help=json_help)
    for name in ("wait", "reap"):
        sp = sub.add_parser(name)
        sp.add_argument("--json", action="store_true", help=json_help)
        sp.add_argument("--team", required=True)
        sp.add_argument("--root")
        sp.add_argument("--timeout", type=float, default=None, help="seconds (default: worker budget + 60)")
        sp.add_argument("--poll", type=float, default=1.0)
        if name == "wait":
            sp.add_argument(
                "--progress",
                type=float,
                default=None,
                help="seconds between per-member state lines on stderr while waiting (0 = off; default 60, 0 with --max-s)",
            )
            sp.add_argument(
                "--max-s",
                type=float,
                default=None,
                help="return after this many seconds with one line if the team is still running (kills nothing)",
            )
            sp.add_argument(
                "--kill-on-timeout",
                action="store_true",
                help="kill the team's panes when the timeout expires (or set ATLAS_WAIT_KILL=1)",
            )
    ls = sub.add_parser("lease", help="list a shared-checkout team's file leases, or take one (--path)")
    ls.add_argument("--team", required=True)
    ls.add_argument("--path", help="the file this member needs")
    ls.add_argument("--wait", type=float, default=0, help="keep trying for up to this many seconds (at most 110)")
    ls.add_argument("--root")
    rt = sub.add_parser("resume", help="pi teams: start the seats that were cut off again, each in its saved session")
    rt.add_argument("--team", required=True)
    rt.add_argument("--root")
    rt.add_argument("--json", action="store_true", help=json_help)
    pa = sub.add_parser("pick-attempt", help="best-of-N: choose the winner from an attempts JSON file")
    pa.add_argument("--attempts-file", required=True, help="[{name, tests_pass, verified, diff_lines}]")
    rs = sub.add_parser("reap-stale", help="reap teams whose tmux session is gone or holds only long-dead panes")
    rs.add_argument("--mid-session", action="store_true", help="keep teams with an unreported or resumable seat")
    rs.add_argument("--root")
    rs.add_argument("--json", action="store_true", help=json_help)
    for name in ("status", "kill"):
        sp = sub.add_parser(name)
        if name == "status":
            g = sp.add_mutually_exclusive_group(required=True)
            g.add_argument("--run", dest="run")
            g.add_argument("--team", dest="run")  # a team id is its run id
        else:
            sp.add_argument("--run", required=True)
        sp.add_argument("--root")
    return p


def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    try:
        return {
            "spawn": cmd_spawn,
            "run-worker": cmd_run_worker,
            "spawn-team": cmd_spawn_team,
            "resume": cmd_resume,
            "wait": cmd_wait,
            "reap": cmd_reap,
            "reap-stale": cmd_reap_stale,
            "pick-attempt": cmd_pick_attempt,
            "lease": cmd_lease,
            "status": cmd_status,
            "kill": cmd_kill,
        }[args.cmd](args)
    except Exception as exc:  # report, never traceback-dump into the pane
        return _emit({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, 1)


if __name__ == "__main__":
    raise SystemExit(main())
