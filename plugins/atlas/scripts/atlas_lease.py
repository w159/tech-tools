#!/usr/bin/env python3
"""File leases for an atlas_mux team that shares one checkout.

A team of 2+ editing members works in the lead's own checkout: no worktree and no worker branch per member.
Two editors never write the same file at once because every file an editor touches is leased to exactly one
member. The table lives at <root>/.atlas/.run/teams/leases/<team>.json:

    {"team": "t1", "editors": ["implementer-ab12", ...], "leases": {"src/a.py": "implementer-ab12", "src/b/": ...}}

- spawn-team seeds it from each editor's declared `PATHS:` (the first editor that declares a path gets it);
- an unleased file becomes the editor's own on its first edit (first edit wins);
- a peer's file is denied by hooks/team_lease_guard.py with the owner's name and the handoff command;
- a lease moves with `atlas_mux.py lease give|claim`, and a finished owner's files can be claimed;
- reap deletes the table.

Stdlib only and cheap to import: the PreToolUse hook loads it on every edit of a team worker. Never imports
atlas_mux (atlas_mux imports this module)."""
from __future__ import annotations

import contextlib
import fnmatch
import json
import os
import re
import tempfile
import time
from pathlib import Path

TEAMS_REL = Path(".atlas") / ".run" / "teams"
# The run-worker exit line (atlas_mux.EXIT_NOTE_RE is this same pattern): the worker's last note ends with it.
EXIT_NOTE_RE = re.compile(r"^exit (-?\d+)[^\n]*$(?![\s\S]*^exit -?\d)", re.M)
EDIT_ROLES = ("implementer", "test-engineer", "docs-curator")
LOCK_WAIT_S = 5.0


def lease_path(root, team: str) -> Path:
    # a subdirectory: code that globs teams/*.json for team records never mistakes a lease table for one
    return Path(root) / TEAMS_REL / "leases" / f"{team}.json"


def norm(path: str, root=None) -> str:
    """Repo-relative POSIX path: no ./, no leading or trailing slash (a trailing slash marks a directory lease
    and is kept). Absolute paths are made relative to root; a path outside root is returned unchanged."""
    p = str(path or "").strip().replace("\\", "/")
    if root and os.path.isabs(p):
        try:
            rel = os.path.relpath(os.path.realpath(p), os.path.realpath(str(root)))
        except ValueError:
            return p
        if rel == ".." or rel.startswith("../"):
            return p
        p = rel.replace(os.sep, "/")
    is_dir = p.endswith("/")
    while p.startswith("./"):
        p = p[2:]
    p = p.strip("/")
    return p + "/" if is_dir and p else p


def leasable(rel: str) -> bool:
    """Atlas's own runtime state and paths outside the checkout are never leased."""
    return bool(rel) and not rel.startswith(("../", "/", ".atlas/", ".git/")) and rel not in (".atlas", ".git")


def _covers(pat: str, rel: str) -> bool:
    p = pat.rstrip("/")
    return rel == p or rel.startswith(p + "/") or (any(c in p for c in "*?[") and fnmatch.fnmatch(rel, p))


def owner_of(table: dict, rel: str):
    """Owner of `rel` in a lease table, or None. An exact lease beats a directory or glob lease, and a longer
    pattern beats a shorter one."""
    best, best_len = None, -1
    for pat, who in (table.get("leases") or {}).items():
        if pat == rel:
            return who
        if _covers(pat, rel) and len(pat) > best_len:
            best, best_len = who, len(pat)
    return best


def files_of(table: dict, who: str) -> list:
    return sorted(p for p, o in (table.get("leases") or {}).items() if o == who)


def plan(members: list) -> dict:
    """Seed table from declared paths: {"editors", "leases", "contested"}. Pure."""
    editors = [m["name"] for m in members if m.get("role") in EDIT_ROLES]
    leases, contested = {}, {}
    for m in members:
        if m["name"] not in editors:
            continue
        for raw in m.get("paths") or []:
            rel = norm(raw)
            if not leasable(rel):
                continue
            if rel in leases and leases[rel] != m["name"]:
                contested.setdefault(rel, [leases[rel]]).append(m["name"])
                continue
            leases[rel] = m["name"]
    return {"editors": editors, "leases": leases, "contested": [{"path": p, "owners": o} for p, o in contested.items()]}


@contextlib.contextmanager
def _locked(root, team: str):
    path = lease_path(root, team)
    path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(path.with_suffix(".lock"), "a+")
    try:
        try:
            import fcntl
        except ImportError:  # no flock (Windows): single writer assumed
            fcntl = None
        if fcntl is not None:
            deadline = time.monotonic() + LOCK_WAIT_S
            while True:
                try:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.monotonic() > deadline:
                        raise TimeoutError(f"lease table lock busy for team {team}")
                    time.sleep(0.02)
        yield
    finally:
        fh.close()


def load(root, team: str):
    """The team's lease table, or None when the team has none (not shared, or already reaped)."""
    try:
        data = json.loads(lease_path(root, team).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _save(root, team: str, table: dict) -> None:
    path = lease_path(root, team)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{team}-", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(table, fh, indent=1, sort_keys=True)
    os.replace(tmp, path)


def init_team(root, team: str, members: list) -> dict:
    """Write the seeded table for a new shared team; returns plan() plus the file path."""
    seeded = plan(members)
    table = {"team": team, "editors": seeded["editors"], "leases": seeded["leases"], "created": time.time()}
    with _locked(root, team):
        _save(root, team, table)
    return dict(seeded, file=str(lease_path(root, team)))


def remove(root, team: str) -> bool:
    gone = False
    for p in (lease_path(root, team), lease_path(root, team).with_suffix(".lock")):
        with contextlib.suppress(FileNotFoundError):
            p.unlink()
            gone = True
    return gone


def owner_exited(root, team: str, owner: str) -> bool:
    """True when `owner`'s last board note since the team started is a run-worker exit note."""
    try:
        import atlas_todo
    except ImportError:
        return False
    since = None
    with contextlib.suppress(OSError, ValueError):
        since = json.loads((Path(root) / TEAMS_REL / f"{team}.json").read_text(encoding="utf-8")).get("created")
    try:
        mine = [r for r in atlas_todo.notes(str(root), since=since) if str(r.get("owner")) == owner]
    except Exception:  # noqa: BLE001 - an unreadable board never frees a lease
        return False
    return bool(mine) and bool(EXIT_NOTE_RE.search(str(mine[-1].get("text") or "")))


def _mux_cmd() -> str:
    return f"python3 {Path(__file__).resolve().parent / 'atlas_mux.py'}"


def deny_reason(team: str, rel: str, owner: str, who: str) -> str:
    return (
        f"{rel} is leased to {owner} (team {team}, shared checkout); you are {who}. "
        f"Send {owner} a note with the exact change you need instead of editing it, or ask the lead. "
        f"Once {owner} has finished, take the file with `{_mux_cmd()} lease claim --team {team} --path {rel}`."
    )


def check_edit(root, team: str, who: str, path: str, exited=None):
    """(allowed, reason, table) for `who` writing `path`. Unleased + who edits -> leased to who (first edit
    wins); own lease -> allowed; a finished owner's lease -> moves to who; a live peer's lease -> denied."""
    rel = norm(path, root)
    if not leasable(rel):
        return True, "", None
    exited = exited or (lambda o: owner_exited(root, team, o))
    with _locked(root, team):
        table = load(root, team)
        if table is None:
            return True, "", None
        owner = owner_of(table, rel)
        if owner == who:
            return True, "", table
        if owner is None:
            if who in (table.get("editors") or []):
                table["leases"][rel] = who
                _save(root, team, table)
            return True, "", table
        if exited(owner):
            table["leases"][rel] = who
            _save(root, team, table)
            return True, f"{rel} moved to {who}: {owner} has finished", table
        return False, deny_reason(team, rel, owner, who), table


def claim(root, team: str, who: str, path: str, exited=None, force: bool = False) -> dict:
    """Take `path` for `who`: allowed when unleased, already who's, its owner has finished, or force (lead)."""
    rel = norm(path, root)
    if not leasable(rel):
        return {"ok": False, "error": f"{rel or path!r} cannot be leased"}
    exited = exited or (lambda o: owner_exited(root, team, o))
    with _locked(root, team):
        table = load(root, team)
        if table is None:
            return {"ok": False, "error": f"team {team} has no lease table (not a shared team, or reaped)"}
        owner = owner_of(table, rel)
        if owner not in (None, who) and not force and not exited(owner):
            return {"ok": False, "error": deny_reason(team, rel, owner, who), "owner": owner}
        table["leases"][rel] = who
        _save(root, team, table)
    return {"ok": True, "path": rel, "owner": who, "from": owner}


def give(root, team: str, frm: str, path: str, to: str, force: bool = False) -> dict:
    """Hand `path` from `frm` to `to`. Only its owner (or the lead with force) can give it; an unleased path is
    simply leased to `to`."""
    rel = norm(path, root)
    if not leasable(rel):
        return {"ok": False, "error": f"{rel or path!r} cannot be leased"}
    with _locked(root, team):
        table = load(root, team)
        if table is None:
            return {"ok": False, "error": f"team {team} has no lease table (not a shared team, or reaped)"}
        owner = owner_of(table, rel)
        if owner not in (None, frm) and not force:
            return {"ok": False, "error": f"{rel} is leased to {owner}, not {frm}: only its owner can give it"}
        table["leases"][rel] = to
        if to not in table.setdefault("editors", []):
            table["editors"].append(to)
        _save(root, team, table)
    return {"ok": True, "path": rel, "owner": to, "from": owner}


def brief_line(table: dict, me: str, team: str) -> str:
    """One terse line for a worker brief (the brief is re-sent on every model call)."""
    mine = files_of(table, me)
    peers = {}
    for p, o in sorted((table.get("leases") or {}).items()):
        if o != me:
            peers.setdefault(o, []).append(p)
    theirs = "; ".join(f"{o}: {', '.join(ps[:6])}{' +' + str(len(ps) - 6) if len(ps) > 6 else ''}" for o, ps in peers.items())
    mux = _mux_cmd()
    return (
        f"Shared checkout, no worktree: yours {', '.join(mine) or '(none yet)'}; peers {theirs or '-'}. "
        f"An unleased file is yours on first edit; a peer's file is denied, so note them the change. "
        f"Move one: {mux} lease give --team {team} --path P --to NAME (or lease claim once its owner finished)."
    )
