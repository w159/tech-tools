#!/usr/bin/env python3
"""PreToolUse: keep the members of a shared-checkout atlas_mux team off each other's work.

Acts only in a seat of a team that has a lease table (scripts/atlas_lease.py): ATLAS_WORKER_NAME and ATLAS_TEAM_ID
are set by atlas_mux run-worker. The lead, crew workers (hooks/crew_worker.py) and worktree teams are never touched.

- a write to a file a peer holds is denied, by an edit tool or by a literal shell write (redirect, tee, sed -i, cp, mv);
- a whole-file write to a file that just came over from a peer is denied once: the seat has to read it again first;
- a git command that throws away uncommitted work is denied unless it names only this seat's own files.

Not seen: a write whose path is built at run time (a loop, a script). Fail-open: any error lets the call through."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent / "scripts")]
import atlas_env  # noqa: E402

atlas_env.apply_store_env()

EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit", "edit", "write")


def _discards(args: list):
    """None when a git command keeps every uncommitted change, else the paths it would discard ([] = the whole tree)."""
    sub, rest = args[0], args[1:]
    if sub == "stash":
        return None if rest[:1] and rest[0] in ("list", "show", "apply", "pop", "create", "store", "drop", "branch") else []
    if sub == "reset":
        return [] if {"--hard", "--merge", "--keep"} & set(rest) else None
    if sub == "clean":
        forced = any(a == "--force" or a.startswith("-") and not a.startswith("--") and "f" in a for a in rest)
        dry = any(a == "--dry-run" or a.startswith("-") and not a.startswith("--") and "n" in a for a in rest)
        return [] if forced and not dry else None
    if sub == "restore":
        return None if "--staged" in rest and "--worktree" not in rest else _paths(rest)
    if sub in ("checkout", "switch"):
        return rest[rest.index("--") + 1 :] if "--" in rest else ([] if sub == "switch" else _paths(rest))
    return None


def _paths(rest: list) -> list:
    return [a for a in rest if not a.startswith("-")]


def _git_reason(command: str, table: dict, who: str, cwd: str):
    import atlas_lease
    import bash_advisor

    for args, chdir in bash_advisor._git_invocations(command):
        gone = _discards(args) if args else None
        if gone is None:
            continue
        here = os.path.join(cwd, chdir or "")
        rels = [atlas_lease.rel_path(os.path.join(here, p), table["checkout"]) for p in gone]
        if rels and all(r and (atlas_lease.held_by(table, r) or {}).get("who") == who for r in rels):
            continue
        return (
            f"`git {' '.join(args)[:80]}` would throw away your peers' and the lead's unsaved work: this checkout is shared. "
            "To undo your own change, edit the file back, or name only files you hold: `git checkout -- FILE`. To see the "
            "starting version: `git show HEAD:FILE`."
        )
    return None


def _shell_commands(tool: str, ti: dict) -> list:
    if tool == "Bash":
        return [str(ti.get("command") or "")]
    import git_guard

    return [text for text, _ in git_guard._wrapped_commands(ti)] if git_guard._WRAPPER_TOOL.search(tool) else []


def decide(payload: dict, env=None):
    """The deny reason, or None."""
    env = os.environ if env is None else env
    who, team = env.get("ATLAS_WORKER_NAME") or "", env.get("ATLAS_TEAM_ID") or ""
    if not who or not team or env.get("ATLAS_CREW_WORKER"):
        return None
    import atlas_lease

    root = env.get("ATLAS_PROJECT_ROOT") or os.getcwd()
    table = atlas_lease.load(root, team)
    if table is None:
        return None
    cwd = str(payload.get("cwd") or table["checkout"])
    tool, ti = str(payload.get("tool_name") or ""), payload.get("tool_input") or {}
    if tool in EDIT_TOOLS or tool.endswith("ctx_patch"):
        path = ti.get("file_path") or ti.get("notebook_path") or ti.get("path")
        if not path:
            return None
        full = os.path.join(cwd, path)
        res = atlas_lease.check(root, team, who, full)
        if res["ok"] and res.get("from") and tool in ("Write", "write") and os.path.exists(full):
            return (f"{res['path']} is yours now, and {res['from']} changed it before you. Read it again, then write "
                    "it with that change kept.")
        return res.get("error")
    for command in _shell_commands(tool, ti):
        if why := _git_reason(command, table, who, cwd):
            return why
        import crew_worker

        owners = {p: h["who"] for p, h in table["leases"].items() if h["who"] != who}
        if hit := crew_worker.bash_writes_peer_file(command, [], owners):
            return atlas_lease.check(root, team, who, os.path.join(table["checkout"], hit[0])).get("error")
    return None


def main() -> int:
    if not os.environ.get("ATLAS_TEAM_ID"):
        return 0
    try:
        reason = decide(json.loads(sys.stdin.read() or "{}"))
    except Exception:  # noqa: BLE001 - fail-open
        return 0
    if reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
