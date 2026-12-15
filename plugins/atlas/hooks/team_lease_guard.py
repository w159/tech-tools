#!/usr/bin/env python3
"""PreToolUse: keep a shared-checkout atlas_mux team off each other's files.

Active only inside a team worker (ATLAS_WORKER_NAME and ATLAS_TEAM_ID set, both pinned by atlas_mux
run-worker) whose team has a lease table (scripts/atlas_lease.py). Not active for the lead, for crew workers
(hooks/crew_worker.py owns their leases) or for a team that runs in worktrees.

- Edit/Write/MultiEdit/NotebookEdit and lean-ctx ctx_patch: a peer's leased file is denied with the owner and
  the handoff command; an unleased file becomes this worker's lease on its first edit.
- Bash: a literal write (redirect, tee, sed -i, cp/mv onto, open(..,'w'), Path.write_*) onto a peer's leased
  path is denied (same detector as the crew).
Fail-open: any error lets the call through."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import atlas_env  # noqa: E402

atlas_env.apply_store_env()

EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit", "edit", "write")


def _deny(reason: str) -> None:
    sys.stdout.write(
        json.dumps(
            {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}
        )
    )


def _target(tool: str, ti: dict):
    if tool in EDIT_TOOLS:
        return ti.get("file_path") or ti.get("notebook_path") or ti.get("path")
    if tool.endswith("ctx_patch"):
        return ti.get("path") or ti.get("file_path")
    return None


def decide(payload: dict, env=None):
    """(deny reason or None). Pure apart from the lease table: the unit under test."""
    env = os.environ if env is None else env
    who = (env.get("ATLAS_WORKER_NAME") or "").strip()
    team = (env.get("ATLAS_TEAM_ID") or "").strip()
    if not who or not team or (env.get("ATLAS_CREW_WORKER") or "").strip():
        return None
    root = (env.get("ATLAS_PROJECT_ROOT") or payload.get("cwd") or os.getcwd()).strip()
    import atlas_lease

    if not atlas_lease.lease_path(root, team).is_file():
        return None
    tool = str(payload.get("tool_name") or "")
    ti = payload.get("tool_input") or {}
    if tool == "Bash":
        table = atlas_lease.load(root, team) or {}
        owners = {p: o for p, o in (table.get("leases") or {}).items() if o != who}
        if not owners:
            return None
        import crew_worker

        hit = crew_worker.bash_writes_peer_file(str(ti.get("command") or ""), atlas_lease.files_of(table, who), owners)
        if hit and not atlas_lease.owner_exited(root, team, hit[1]):
            return atlas_lease.deny_reason(team, hit[0], hit[1], who)
        return None
    path = _target(tool, ti)
    if not path:
        return None
    full = path if os.path.isabs(path) else os.path.join(payload.get("cwd") or root, path)
    ok, reason, _ = atlas_lease.check_edit(root, team, who, full)
    return None if ok else reason


def main() -> int:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            return 0
        reason = decide(payload)
        if reason:
            _deny(reason)
    except Exception:  # noqa: BLE001 - fail-open
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
