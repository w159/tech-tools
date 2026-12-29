#!/usr/bin/env python3
"""Seat-backend facade: OpenRig (atlas_rig) is the only backend.

ATLAS_SEAT_BACKEND=rig|off overrides detection. Every public function delegates to atlas_rig."""

from __future__ import annotations

import contextlib
import importlib
import json
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
_NAMES = (
    "status",
    "ensure",
    "ensure_server",
    "list_panes",
    "create_pane",
    "close_pane",
    "pane_live",
    "send_prompt",
)


def _node_rule(version_text: str) -> bool:
    """OpenRig needs Node 22 or 24 (and npm to install it)."""
    return bool(shutil.which("npm")) and int(
        version_text.strip().lstrip("v").split(".")[0]
    ) in (22, 24)


def _node_ok() -> bool:
    try:
        v = subprocess.run(
            ["node", "--version"], capture_output=True, text=True, timeout=5
        ).stdout
        return _node_rule(v)
    except Exception:
        return False


def _node_ok_cached(home: str) -> bool:
    """_node_ok() without a per-call subprocess: the `node --version` major is cached in
    $ATLAS_HOME/node-major-cache.json keyed by the resolved node path + mtime + size, so it runs once per node
    install. Failures are never cached."""
    try:
        node = shutil.which("node")
        if not node:
            return False
        real = os.path.realpath(node)
        st = os.stat(real)
        key = [real, st.st_mtime_ns, st.st_size]
        cache = os.path.join(home, "node-major-cache.json")
        try:
            with open(cache) as f:
                c = json.load(f)
            if c.get("key") == key:
                return _node_rule(str(c["version"]))
        except (OSError, ValueError, KeyError, AttributeError, TypeError):
            pass
        v = subprocess.run(
            [node, "--version"], capture_output=True, text=True, timeout=5
        ).stdout
        ok = _node_rule(v)
        with contextlib.suppress(OSError):
            os.makedirs(home, exist_ok=True)
            with open(cache + ".tmp", "w") as f:
                json.dump({"key": key, "version": v.strip()}, f)
            os.replace(cache + ".tmp", cache)
        return ok
    except Exception:
        return False


def decide_backend(rig_bin, node_ok) -> str:
    """The one backend decision (rig | none): rig when its binary exists or node 22/24 + npm are present. Both
    arguments are zero-arg callables so callers pick cheap or exact probes and unused ones never run."""
    return "rig" if rig_bin() or node_ok() else "none"


_BACKEND_TTL_S = 30.0
_backend_cache: tuple = (0.0, None)


def _reset_backend_cache() -> None:
    global _backend_cache
    _backend_cache = (0.0, None)


def backend() -> str:
    """rig | none, memoized per process for 30 s (rig ps costs ~1.5 s). Env overrides are never cached."""
    global _backend_cache
    env = (os.environ.get("ATLAS_SEAT_BACKEND") or "").strip().lower()
    if env in ("rig", "off"):
        return _detect_backend()
    ts, val = _backend_cache
    now = time.monotonic()
    if val is not None and now - ts < _BACKEND_TTL_S:
        return val
    val = _detect_backend()
    _backend_cache = (now, val)
    return val


def _detect_backend() -> str:
    """Rig wins when its binary exists or it can be installed silently."""
    env = (os.environ.get("ATLAS_SEAT_BACKEND") or "").strip().lower()
    if env == "rig":
        return env
    if env == "off":
        return "none"
    rig = importlib.import_module("atlas_rig")
    return decide_backend(rig._bin, _node_ok)


_NO_BACKEND = {"ok": False, "reason": "no seat backend"}


class _NullBackend:
    """Contract-shaped no-ops for backend() == 'none': public calls never raise."""

    @staticmethod
    def status():
        return {"ok": False, "running": False, "state": "no_backend", "reason": "no seat backend"}

    @staticmethod
    def list_panes(run=None):
        return []

    @staticmethod
    def pane_live(pane_id):
        return False

    @staticmethod
    def agents():
        return {"reachable": False, "reason": "no seat backend", "workspaces": [], "agents": []}

    def __getattr__(self, name):  # ensure, ensure_server, create_pane, close_pane, send_prompt, close_run
        return lambda *a, **kw: dict(_NO_BACKEND)


def _mod():
    b = backend()
    if b == "none":
        return _NullBackend()
    return importlib.import_module("atlas_rig")


def _delegate(name):
    return lambda *a, **kw: getattr(_mod(), name)(*a, **kw)


for _n in _NAMES:
    globals()[_n] = _delegate(_n)

_status = _delegate("status")


def _forced() -> bool:
    return (os.environ.get("ATLAS_SEAT_BACKEND") or "").strip().lower() in (
        "rig",
        "off",
    )


def _sources() -> list:
    """Modules whose panes are live: rig, unless the backend is off."""
    return [] if backend() == "none" else [_mod()]


def agents() -> dict:
    """Union of every live source's rows, deduped by pane_id / workspace_id."""
    out = {"reachable": False, "reason": "no seat backend", "workspaces": [], "agents": []}
    seen_a, seen_w, reasons = set(), set(), []
    for m in _sources():
        r = m.agents()
        if not r.get("reachable"):
            reasons.append(str(r.get("reason")))
            continue
        out["reachable"] = True
        for key, ident, seen in (
            ("agents", "pane_id", seen_a),
            ("workspaces", "workspace_id", seen_w),
        ):
            for row in r.get(key, []):
                if row.get(ident) not in seen:
                    seen.add(row.get(ident))
                    out[key].append(row)
    out["reason"] = None if out["reachable"] else "; ".join(reasons) or out["reason"]
    return out


def close_run(run: str) -> dict:
    """Tear the run down in every live source."""
    res = [m.close_run(run) for m in _sources()]
    ok = [r for r in res if r.get("ok")]
    if not ok:
        return res[0] if res else {"ok": False, "reason": "no seat backend"}
    return {
        "ok": True,
        "closed": [c for r in ok for c in r.get("closed", [])],
        "panes": [c for r in ok for c in r.get("panes", [])],
    }


def status() -> dict:
    """Backend status plus `backend`."""
    b = backend()
    base = _NullBackend.status() if b == "none" else _status()
    import atlas_env

    if b == "rig" and not atlas_env.find_tmux():  # rig seats are tmux sessions: say so before rig up fails
        base = {**base, "ok": False, "reason": "tmux is not installed (rig seats run in tmux)"}
    return {**base, "backend": b}


def capture(pane_id, lines: int = 40) -> dict:
    """Recent terminal text of a seat via rig's capture. Never raises."""
    if backend() != "rig":
        return {"ok": False, "error": "not_supported"}
    return importlib.import_module("atlas_rig").capture(pane_id, lines)


ENSURE_BACKOFF_S = 1800  # a failed first-use ensure (npm install, daemon start) is not retried for this long
ENSURE_PENDING_S = 240  # a start launched this recently is still running: do not launch another


def ensure_background() -> str:
    """First-use start of the seat daemon: launch `atlas_seats.py ensure` detached and return at once (callers never
    wait on an npm install). Returns none, backoff (a recent ensure failed), pending (one is already running),
    started or error. State lives in $ATLAS_HOME/seat-ensure-state.json: {"state": "starting"|"failed", "at": ts};
    success removes it and rewrites seat-status-cache.json, failure leaves no .tmp behind."""
    kind = backend()
    if kind != "rig":
        return "none"
    home = os.environ.get("ATLAS_HOME") or os.path.join(os.path.expanduser("~"), ".atlas")
    state = os.path.join(home, "seat-ensure-state.json")
    try:
        with open(state) as f:
            st = json.load(f)
        age = time.time() - float(st.get("at", 0))
        if st.get("state") == "failed" and 0 <= age < ENSURE_BACKOFF_S:
            return "backoff"
        if st.get("state") == "starting" and 0 <= age < ENSURE_PENDING_S:
            return "pending"
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    try:
        os.makedirs(home, exist_ok=True)
        with open(state, "w") as f:
            json.dump({"state": "starting", "at": time.time()}, f)
        subprocess.Popen(
            [
                "sh",
                "-c",
                '"$0" "$1" ensure >"$2.tmp" 2>>"$3" && mv "$2.tmp" "$2" && rm -f "$4"'
                ' || { rm -f "$2.tmp"; printf \'{"state": "failed", "at": %s}\\n\' "$(date +%s)" >"$4"; }',
                sys.executable,
                os.path.abspath(__file__),
                os.path.join(home, "seat-status-cache.json"),
                os.path.join(home, "seat-ensure.log"),
                state,
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            env=os.environ.copy(),
        )
        return "started"
    except Exception:
        with contextlib.suppress(OSError):
            os.remove(state)
        return "error"


def main(argv: list[str]) -> int:
    cmds = {
        "backend": lambda: {"backend": backend()},
        **{
            c: globals()[f]
            for c, f in (
                ("status", "status"),
                ("ensure", "ensure"),
                ("list-panes", "list_panes"),
                ("agents", "agents"),
            )
        },
    }
    if len(argv) == 2 and argv[1] in ("-h", "--help"):
        import argparse

        p = argparse.ArgumentParser(
            prog="atlas_seats.py",
            description="Seat-backend facade: OpenRig (ATLAS_SEAT_BACKEND=rig|off overrides).",
        )
        p.add_argument("command", choices=sorted(cmds), help="backend: name the chosen backend; the rest delegate to it")
        p.print_help()
        return 0
    if len(argv) != 2 or argv[1] not in cmds:
        sys.stderr.write(
            "usage: atlas_seats.py backend|status|ensure|list-panes|agents\n"
        )
        return 2
    out = cmds[argv[1]]()
    print(json.dumps(out, indent=2))
    return 0 if not isinstance(out, dict) or out.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
