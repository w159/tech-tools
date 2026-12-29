#!/usr/bin/env python3
"""File leases for an atlas_mux team whose editors share the lead's checkout.

Two editors never change the same file at the same moment, because a file an editor touches is leased to it. The
table is <root>/.atlas/.run/teams/leases/<team>.json (`root` holds the state, `checkout` the files):

    {"checkout": "/path", "editors": [name, ...],
     "leases": {"src/a.py": {"who": name, "at": 1767000000.0}}}

- spawn-team seeds it from the `PATHS:` line of each member's slice; a path two members declare belongs to neither;
- a file nobody holds goes to the first editor that writes it (hooks/team_lease_guard.py asks `check` before a write);
- a peer gets it once the holder has finished, or has left the file alone for IDLE_S. So two members that need each
  other's files, or a member that died, never block a team. `atlas_mux.py lease --path P --wait S` waits for that.

Stdlib only and cheap to import; never imports atlas_mux (atlas_mux imports this module)."""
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
# the exit line run-worker puts at the end of a member's last note (same pattern as atlas_mux.EXIT_NOTE_RE)
EXIT_NOTE_RE = re.compile(r"^exit (-?\d+)[^\n]*$(?![\s\S]*^exit -?\d)", re.M)
IDLE_S = 10.0  # a held file nobody changed for this long is free: an edit is exact-text, so a later holder loses nothing
LOCK_WAIT_S = 1.5  # inside the guard's 2 s slice


def lease_path(root, team: str) -> Path:
    return Path(root) / TEAMS_REL / "leases" / f"{team}.json"


def rel_path(path: str, root) -> str | None:
    """`path` relative to the checkout, or None when it is outside it or is Atlas's or git's own state."""
    p = str(path or "").strip()
    if not p:
        return None
    rel = os.path.relpath(os.path.realpath(os.path.join(str(root), p)), os.path.realpath(str(root))).replace(os.sep, "/")
    return None if rel in (".", ".atlas", ".git") or rel.startswith(("../", ".atlas/", ".git/")) else rel


def _covers(pat: str, rel: str) -> bool:
    return rel == pat or rel.startswith(pat + "/") or (any(c in pat for c in "*?[") and fnmatch.fnmatch(rel, pat))


def held_by(table: dict, rel: str) -> dict | None:
    """The lease that covers `rel`: the exact file first, then the longest directory or glob."""
    hits = [p for p in table["leases"] if _covers(p, rel)]
    return table["leases"][max(hits, key=lambda p: (p == rel, len(p)))] if hits else None


def seed(checkout, members: list, editors: list) -> dict:
    """The starting table. `members` are team record rows; only their own `paths` (a `PATHS:` line) count."""
    claims: dict = {}
    for m in members:
        for raw in (m.get("paths") or []) if m["name"] in editors else []:
            if rel := rel_path(raw, checkout):
                claims.setdefault(rel, set()).add(m["name"])
    now = time.time()
    return {"checkout": str(checkout), "editors": editors,
            "leases": {p: {"who": min(w), "at": now} for p, w in claims.items() if len(w) == 1}}


def load(root, team: str) -> dict | None:
    try:
        table = json.loads(lease_path(root, team).read_text(encoding="utf-8"))
        return table if isinstance(table["leases"], dict) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def save(root, team: str, table: dict) -> None:
    path = lease_path(root, team)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{team}-")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(table, fh, indent=1, sort_keys=True)
    os.replace(tmp, path)


def remove(root, team: str) -> None:
    for p in (lease_path(root, team), lease_path(root, team).with_suffix(".lock")):
        p.unlink(missing_ok=True)


@contextlib.contextmanager
def _locked(root, team: str):
    with open(lease_path(root, team).with_suffix(".lock"), "a+") as fh:
        try:
            import fcntl
        except ImportError:  # Windows: no tmux teams there
            fcntl = None
        end = time.monotonic() + LOCK_WAIT_S
        while fcntl:
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() > end:
                    raise TimeoutError(f"lease table of {team} is locked")
                time.sleep(0.02)
        yield


def finished(root, team: str, name: str) -> bool:
    """True when `name`'s last board note since the team started is its exit note."""
    import atlas_todo

    with contextlib.suppress(OSError, ValueError):
        rec = json.loads((Path(root) / TEAMS_REL / f"{team}.json").read_text(encoding="utf-8"))
        mine = [r for r in atlas_todo.notes(str(root), since=rec.get("created")) if str(r.get("owner")) == name]
        return bool(mine) and bool(EXIT_NOTE_RE.search(str(mine[-1].get("text") or "")))
    return False


def check(root, team: str, who: str, path: str) -> dict:
    """May `who` write `path` now? {"ok", "path", "from" (who held it, when it just moved), "error"}."""
    table = load(root, team)
    if table is None or (rel := rel_path(path, table["checkout"])) is None:
        return {"ok": True}
    with _locked(root, team):
        table = load(root, team) or table
        now, held = time.time(), held_by(table, rel)
        if held and held["who"] == who:
            return {"ok": True, "path": rel}
        if held:
            with contextlib.suppress(OSError):
                held = dict(held, at=max(held["at"], os.stat(os.path.join(table["checkout"], rel)).st_mtime))
            idle = now - held["at"]
            if idle < IDLE_S and not finished(root, team, held["who"]):
                return {"ok": False, "path": rel, "error": _denied(team, rel, held, who, idle)}
        if who in table["editors"]:
            table["leases"][rel] = {"who": who, "at": now}
            save(root, team, table)
        return {"ok": True, "path": rel, **({"from": held["who"]} if held else {})}


def wait(root, team: str, who: str, path: str, seconds: float) -> dict:
    """`check`, retried for up to `seconds`."""
    end = time.monotonic() + seconds
    while not (res := check(root, team, who, path))["ok"] and time.monotonic() < end:
        time.sleep(0.5)
    return res


def command(team: str, path: str) -> str:
    return f"python3 {Path(__file__).resolve().parent / 'atlas_mux.py'} lease --team {team} --path {path}"


def _denied(team: str, rel: str, held: dict, who: str, idle: float) -> str:
    return (
        f"{rel} is held by {held['who']} (last changed {idle:.0f}s ago), who works in this same checkout; you are {who}. Do the rest of your "
        f"work first. Then get the file with `{command(team, rel)} --wait 90`, read it again, and make your edit."
    )


def brief_line(table: dict, me: str, team: str) -> str:
    """The lease rule for one editor's brief (re-sent on every model call, so it stays short)."""
    mine = sorted(p for p, h in table["leases"].items() if h["who"] == me)
    theirs = sorted(f"{p} ({h['who']})" for p, h in table["leases"].items() if h["who"] != me)
    return (
        f"You share one checkout with your peers.{' Yours: ' + ', '.join(mine) + '.' if mine else ''}"
        f"{' Held: ' + ', '.join(theirs[:8]) + '.' if theirs else ''} The first to edit a file holds it; if an edit is "
        f"refused, do your other work, then `{command(team, 'FILE')} --wait 90`. No git stash, reset, checkout or "
        "commit: they would take your peers' work. A test that fails only in a peer's unfinished part is not yours to fix."
    )
