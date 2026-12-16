#!/usr/bin/env python3
"""atlas_trials: put each learned lesson on a randomized trial against run outcomes.

Each session injects a deterministic random half of the lessons on trial; the run's
clean/dirty outcome is credited to both arms; a lesson is promoted when runs that had it
do better and retired when they do not. User corrections are pinned and never trialed.

Writes only .atlas/memory/trials.json and files under .atlas/.run/trials/. Never raises
into a hook: a missing or corrupt ledger is rebuilt empty. Stdlib only.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime
import hashlib
import json
import math
import os
import re
import sys
import tempfile
try:
    import fcntl
except ImportError:  # Windows: run unlocked
    fcntl = None
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atlas_env  # noqa: E402

VERSION = 1
CREDITED_CAP = 500
SESSION_FILES_CAP = 200
HISTORY_CAP = 10
PRIOR_W_CAP = 4
PROMOTE_AT = 0.99
RETIRE_AT = 0.01
FUTILE_BELOW = 0.50
DEMOTE_BELOW = 0.60
GRID = 200


def _num(name, default, cast):
    try:
        return cast(os.environ.get(name, "").strip() or default)
    except ValueError:
        return default


def min_runs():
    return _num("ATLAS_TRIALS_MIN_RUNS", 8, int)


def max_runs():
    return _num("ATLAS_TRIALS_MAX_RUNS", 40, int)


def promote_at():
    return _num("ATLAS_TRIALS_PROMOTE_AT", PROMOTE_AT, float)


def futile_below():
    return _num("ATLAS_TRIALS_FUTILE_BELOW", FUTILE_BELOW, float)


def retire_at():
    return _num("ATLAS_TRIALS_RETIRE_AT", RETIRE_AT, float)


def demote_below():
    return _num("ATLAS_TRIALS_DEMOTE_BELOW", DEMOTE_BELOW, float)


def hard_max_runs():
    return _num("ATLAS_TRIALS_HARD_MAX", 3 * max_runs(), int)


def holdout():
    return _num("ATLAS_TRIALS_HOLDOUT", 0.10, float)


def disabled():
    return atlas_env.knob_off("ATLAS_TRIALS")


def ledger_path(root):
    return Path(root) / ".atlas" / "memory" / "trials.json"


def _runs_dir(root):
    return Path(root) / ".atlas" / ".run" / "trials"


def _session_file(root, session_id):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", str(session_id))[:120] or "_"
    return _runs_dir(root) / (safe + ".json")


def _today():
    return datetime.date.today().isoformat()


@contextlib.contextmanager
def _locked(root):
    """Exclusive lock beside the ledger so concurrent sessions cannot lose each other's update.
    Not reentrant: never nest. No fcntl or an unlockable dir runs unlocked."""
    fh = None
    if fcntl is not None:
        try:
            p = ledger_path(root).with_suffix(".lock")
            p.parent.mkdir(parents=True, exist_ok=True)
            fh = open(p, "a")
            fcntl.flock(fh, fcntl.LOCK_EX)
        except OSError:
            if fh:
                fh.close()
            fh = None
    try:
        yield
    finally:
        if fh:
            fh.close()  # closing releases the flock


def _write_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=1, sort_keys=True)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(Exception):
            os.unlink(tmp)
        raise


def _empty():
    return {"version": VERSION, "lessons": {}, "kinds": {}, "credited": []}


def load(root):
    """The ledger, or an empty one when missing, unreadable or the wrong shape."""
    try:
        data = json.loads(ledger_path(root).read_text(encoding="utf-8"))
        if (
            isinstance(data, dict)
            and isinstance(data.get("lessons"), dict)
            and all(isinstance(v, dict) for v in data["lessons"].values())
        ):
            data.setdefault("kinds", {})
            if not isinstance(data["kinds"], dict):
                data["kinds"] = {}
            if not isinstance(data.get("credited"), list):
                data["credited"] = []
            return data
    except (OSError, ValueError):
        pass
    return _empty()


def save(root, ledger):
    _write_atomic(ledger_path(root), ledger)


def lesson_id(text):
    norm = " ".join(str(text).lower().split())
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:10]


def _arm():
    return {"runs": 0, "clean": 0}


def _new(text, kind, source):
    return {
        "text": text,
        "kind": kind,
        "source": source,
        "created": _today(),
        "state": "pinned" if kind == "correction" else "trial",
        "on": _arm(),
        "off": _arm(),
        "decided": "",
        "reason": "user correction" if kind == "correction" else "",
        "history": [],
        "pooled": False,
    }


def _move(les, new_state, reason):
    old = les["state"]
    les["history"] = (les.get("history") or [])[-(HISTORY_CAP - 1):] + [
        {"date": _today(), "from": old, "to": new_state, "reason": reason}
    ]
    les["state"] = new_state
    les["reason"] = reason
    les["decided"] = _today()
    return {"from": old, "to": new_state, "reason": reason}


# A fragment starts with a list marker or a bold label ("- **Fix:** the phrase now needs"):
# it is a cut-out line of a longer note, not a lesson.
_FRAGMENT = re.compile(r"^\s*(?:[-*+\u2022]\s|\d+[.)]\s|\*\*|__|#)")
_FRAGMENT_HEAD = re.compile(r"^(?:\[review\]\s*)?(?:User correction|Assumption to avoid)\s*\([^)]*\):\s*")


def is_fragment(text):
    """True for a sentence fragment: the lesson body (after the 'User correction (p):' label)
    starts with a list marker or a bold label."""
    t = str(text).strip()
    return bool(_FRAGMENT.match(t) or _FRAGMENT.match(_FRAGMENT_HEAD.sub("", t, count=1)))


def sync(root, lessons):
    """Add unseen lessons to the ledger; existing ones (retired included) are untouched,
    except a fragment, which is retired with reason 'fragment' unless a person pinned it."""
    with _locked(root):
        ledger = load(root)
        changed = False
        for item in lessons or []:
            text = str(item.get("text") or "").strip()
            if not text:
                continue
            lid = lesson_id(text)
            if lid not in ledger["lessons"]:
                ledger["lessons"][lid] = _new(text, item.get("kind") or "other", item.get("source") or "")
                changed = True
            les = ledger["lessons"][lid]
            if is_fragment(text) and les.get("state") != "retired" and les.get("reason") != "pinned by user":
                _move(les, "retired", "fragment")
                changed = True
        if changed:
            with contextlib.suppress(Exception):
                save(root, ledger)
        return ledger


def _u(session_id, lid):
    return int(hashlib.sha256((str(session_id) + ":" + lid).encode()).hexdigest()[:8], 16) / 2**32


def _split(ledger, session_id, ids=None):
    out = {"on": [], "off": [], "pinned": []}
    h = holdout()
    for lid in sorted(ledger["lessons"]):
        if ids is not None and lid not in ids:
            continue
        if ledger["lessons"][lid].get("kind") == "gate":
            continue  # a gate is split by gate_on, never injected as a lesson
        state = ledger["lessons"][lid].get("state")
        if state == "pinned":
            out["pinned"].append(lid)
        elif state == "trial":
            out["on" if _u(session_id, lid) < 0.5 else "off"].append(lid)
        elif state == "proven":
            out["on" if _u(session_id, lid) >= h else "off"].append(lid)
    return out


def assign(root, session_id, ids=None):
    """Deterministic arms for this session; also written to .atlas/.run/trials/<session>.json."""
    with _locked(root):
        out = _split(load(root), session_id, ids)
        with contextlib.suppress(Exception):
            d = _runs_dir(root)
            with contextlib.suppress(OSError, ValueError):  # keep gate arms gate_on already recorded
                out["gates"] = json.loads(_session_file(root, session_id).read_text(encoding="utf-8"))["gates"]
            _write_atomic(_session_file(root, session_id), out)
            old = sorted(d.glob("*.json"), key=lambda p: p.stat().st_mtime)
            for p in old[:-SESSION_FILES_CAP]:
                p.unlink()
        return out


def set_shown(root, session_id, shown_ids):
    """Credit only what boot really showed: assigned-on lessons not in shown_ids leave the
    session file, so they sit in neither arm. Off and pinned entries stay as assigned."""
    shown = set(shown_ids)
    with _locked(root), contextlib.suppress(Exception):
        f = _session_file(root, session_id)
        a = json.loads(f.read_text(encoding="utf-8"))
        a["on"] = [i for i in a.get("on", []) if i in shown]
        _write_atomic(f, a)
        return a
    return None


def select(root, session_id, lessons):
    """Lesson dicts to inject this session. Falls back to everything on any failure."""
    if disabled():
        return lessons
    try:
        sync(root, lessons)
        ids = {lesson_id(x.get("text") or "") for x in lessons}
        a = assign(root, session_id, ids)
        keep = set(a["on"]) | set(a["pinned"])
        return [x for x in lessons if lesson_id(x.get("text") or "") in keep]
    except Exception:
        return lessons


def _beta_pmf(a, b):
    xs = [(i + 0.5) / GRID for i in range(GRID)]
    lw = [(a - 1) * math.log(x) + (b - 1) * math.log(1 - x) for x in xs]
    m = max(lw)
    w = [math.exp(v - m) for v in lw]
    s = sum(w)
    return [v / s for v in w]


def _prior(ledger, kind, arm):
    k = (ledger["kinds"].get(kind) or {}).get(arm) or {}
    runs = k.get("runs", 0)
    if runs <= 0:
        return 1.0, 1.0
    w = min(PRIOR_W_CAP, runs)
    rate = k.get("clean", 0) / runs
    return 1 + w * rate, 1 + w * (1 - rate)


def p_better(ledger, les):
    """P(clean rate with the lesson > without), Beta posteriors on a fixed grid."""
    post = []
    for arm in ("on", "off"):
        a0, b0 = _prior(ledger, les.get("kind"), arm)
        c = les[arm]
        post.append(_beta_pmf(a0 + c["clean"], b0 + c["runs"] - c["clean"]))
    pon, poff = post
    below, total = 0.0, 0.0
    for x, y in zip(pon, poff):
        total += x * (below + 0.5 * y)
        below += y
    return total


def _pool(ledger, les):
    if les.get("pooled"):
        return
    k = ledger["kinds"].setdefault(les.get("kind") or "other", {"on": _arm(), "off": _arm()})
    for arm in ("on", "off"):
        k[arm]["runs"] += les[arm]["runs"]
        k[arm]["clean"] += les[arm]["clean"]
    les["pooled"] = True


def _decide(ledger, lid):
    les = ledger["lessons"][lid]
    state = les["state"]
    if state not in ("trial", "proven"):
        return None
    n_on, n_off = les["on"]["runs"], les["off"]["runs"]
    mn = min_runs()
    p = p_better(ledger, les) if n_on >= mn and n_off >= mn else None
    if state == "proven":
        if p is not None and p < demote_below():
            return _move(les, "trial", "p_better %.2f fell below %.2f" % (p, demote_below()))
        return None
    if p is not None and p >= promote_at():
        ch = _move(les, "proven", "p_better %.2f" % p)
        _pool(ledger, les)
        return ch
    if p is not None and p <= retire_at():
        ch = _move(les, "retired", "harmful")
        _pool(ledger, les)
        return ch
    total = n_on + n_off
    # At MAX runs only a lesson not leaning helpful is cut (futility); one between futile_below
    # and promote_at keeps its trial until the hard cap, so a small real lift can still get there.
    if total >= hard_max_runs() or (total >= max_runs() and (p is None or p < futile_below())):
        ch = _move(les, "retired", "no measured lift")
        _pool(ledger, les)
        return ch
    return None


# A lesson that names one of these topics is judged on that failure signal alone
# (outcomes key "topic:<name>"), ahead of its kind's flag and the whole-session flag.
TOPICS = {
    "ratchet": ("ratchet",),
    "final_red": ("failing test", "red test", "tests fail"),
    "blocks": ("completion gate", "gate block"),
}


def _good(les, outcomes, clean):
    text = (les.get("text") or "").lower()
    for name, words in TOPICS.items():
        if "topic:" + name in outcomes and any(w in text for w in words):
            return outcomes["topic:" + name]
    return outcomes.get(les.get("kind"), clean)


def credit(root, session_id, clean, counted=True, outcomes=None):
    """Credit this session's outcome to the arms it was assigned. Idempotent per session.
    outcomes maps a lesson kind to its own good/bad flag; a kind it lacks uses clean."""
    outcomes = outcomes or {}
    res = {"credited": False, "changes": []}
    if disabled() or not counted:
        return res
    try:
        with _locked(root):
            ledger = load(root)
            sid = str(session_id)
            if sid in ledger["credited"]:
                return res
            a = json.loads(_session_file(root, sid).read_text(encoding="utf-8"))
            ledger["credited"] = (ledger["credited"] + [sid])[-CREDITED_CAP:]
            touched = []
            gates = a.get("gates") if isinstance(a.get("gates"), dict) else {}
            for arm in ("on", "off"):
                for lid in list(a.get(arm, [])) + list(gates.get(arm, [])):
                    les = ledger["lessons"].get(lid)
                    if les and les.get("state") in ("trial", "proven"):
                        les[arm]["runs"] += 1
                        les[arm]["clean"] += 1 if _good(les, outcomes, clean) else 0
                        touched.append(lid)
            for lid in touched:
                ch = _decide(ledger, lid)
                if ch:
                    res["changes"].append(dict(ch, id=lid))
            save(root, ledger)
            res["credited"] = True
    except Exception:
        pass
    return res


def gate_on(root, session_id, name):
    """Whether gate condition `name` enforces this session. A gate is a ledger entry of kind "gate", trialed on
    the same randomized on/off split as a lesson; credit() scores both arms and retires one that shows no effect,
    after which it never enforces. Any failure, or the engine off, enforces (a gate never opens by accident)."""
    if disabled():
        return True
    try:
        with _locked(root):
            ledger = load(root)
            lid = lesson_id("gate:" + name)
            if lid not in ledger["lessons"]:
                ledger["lessons"][lid] = _new("gate:" + name, "gate", "gate")
            state = ledger["lessons"][lid]["state"]
            if state == "retired":
                return False
            u = _u(session_id, lid)
            on = u >= holdout() if state == "proven" else (u < 0.5 if state == "trial" else True)
            f = _session_file(root, session_id)
            try:
                a = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                a = {"on": [], "off": [], "pinned": []}
            g = a.setdefault("gates", {"on": [], "off": []})
            if lid not in g["on"] + g["off"] and state in ("trial", "proven"):
                g["on" if on else "off"].append(lid)
                _write_atomic(f, a)
                save(root, ledger)
            return on
    except Exception:
        return True


def summary(root):
    out = {"proven": 0, "trial": 0, "retired": 0, "pinned": 0}
    for les in load(root)["lessons"].values():
        if les.get("state") in out:
            out[les["state"]] += 1
    return out


REPORT_SESSIONS = 50


def _rate(arm):
    return round(arm["clean"] / arm["runs"], 3) if arm.get("runs") else None


def lift_report(root):
    """On and off clean rates per lesson and for the whole set. Read-only; `ready` once REPORT_SESSIONS
    counted sessions are credited (the ledger keeps the last CREDITED_CAP session ids)."""
    ledger = load(root)
    sessions = len(ledger["credited"])
    rows, tot = [], {"on": _arm(), "off": _arm()}
    for lid, les in sorted(ledger["lessons"].items()):
        on, off = les.get("on") or _arm(), les.get("off") or _arm()
        for k, arm in (("on", on), ("off", off)):
            tot[k]["runs"] += arm.get("runs", 0)
            tot[k]["clean"] += arm.get("clean", 0)
        on_rate, off_rate = _rate(on), _rate(off)
        lift = None if on_rate is None or off_rate is None else round(on_rate - off_rate, 3)
        rows.append({"id": lid, "text": les.get("text", ""), "state": les.get("state"), "on": on, "off": off,
                     "on_rate": on_rate, "off_rate": off_rate, "lift": lift})
    on_rate, off_rate = _rate(tot["on"]), _rate(tot["off"])
    total = {"on": tot["on"], "off": tot["off"], "on_rate": on_rate, "off_rate": off_rate,
             "lift": None if on_rate is None or off_rate is None else on_rate - off_rate}
    return {"ready": sessions >= REPORT_SESSIONS, "sessions": sessions, "needed": REPORT_SESSIONS,
            "lessons": rows, "total": total}


def _pct(rate):
    return "n/a" if rate is None else "%.0f%%" % (rate * 100)


def format_lift_report(rep):
    head = "atlas lift report: %d of %d counted sessions" % (rep["sessions"], rep["needed"])
    if not rep["ready"]:
        return head + " (not ready: the report opens at %d)" % rep["needed"]
    lines = [head, "%-10s %-8s %7s %7s %6s  %s" % ("id", "state", "on", "off", "lift", "lesson")]
    for r in rep["lessons"]:
        lines.append("%-10s %-8s %7s %7s %6s  %s" % (
            r["id"], r["state"], _pct(r["on_rate"]), _pct(r["off_rate"]), _pct(r["lift"]), r["text"][:60]))
    t = rep["total"]
    lines.append("whole set: on %s (%d runs), off %s (%d runs), lift %s" % (
        _pct(t["on_rate"]), t["on"]["runs"], _pct(t["off_rate"]), t["off"]["runs"], _pct(t["lift"])))
    return "\n".join(lines)


def boot_line(root, session_id):
    s = summary(root)
    held = len(_split(load(root), session_id)["off"])
    return "atlas trials: %d proven, %d on trial (%d held out this session), %d retired, %d pinned" % (
        s["proven"], s["trial"], held, s["retired"], s["pinned"],
    )


def explain(root, lid):
    ledger = load(root)
    les = ledger["lessons"].get(lid)
    if not les:
        return None
    return {
        "id": lid,
        "text": les["text"],
        "kind": les.get("kind"),
        "state": les["state"],
        "reason": les.get("reason", ""),
        "on": les["on"],
        "off": les["off"],
        "p_better": round(p_better(ledger, les), 3),
        "history": les.get("history", []),
    }


def _manual(root, lid, fn):
    with _locked(root):
        ledger = load(root)
        les = ledger["lessons"].get(lid)
        if not les:
            return False
        fn(les)
        save(root, ledger)
        return True


def main(argv=None):
    ap = argparse.ArgumentParser(prog="atlas_trials")
    ap.add_argument("--root", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    st = sub.add_parser("status")
    st.add_argument("--json", action="store_true")
    rp = sub.add_parser("report")
    rp.add_argument("--json", action="store_true")
    sub.add_parser("explain").add_argument("id")
    sub.add_parser("pin").add_argument("id")
    sub.add_parser("unpin").add_argument("id")
    r = sub.add_parser("retire")
    r.add_argument("id")
    r.add_argument("--reason", required=True)
    sub.add_parser("revive").add_argument("id")
    c = sub.add_parser("credit")
    c.add_argument("--session", required=True)
    g = c.add_mutually_exclusive_group(required=True)
    g.add_argument("--clean", action="store_true")
    g.add_argument("--dirty", action="store_true")
    args = ap.parse_args(argv)

    root = args.root
    if root is None:
        import atlas_paths

        root = atlas_paths.project_root()

    if args.cmd == "status":
        s = summary(root)
        print(json.dumps(s) if args.json else "atlas trials: %(proven)d proven, %(trial)d on trial, %(retired)d retired, %(pinned)d pinned" % s)
        return 0
    if args.cmd == "report":
        rep = lift_report(root)
        print(json.dumps(rep) if args.json else format_lift_report(rep))
        return 0
    if args.cmd == "credit":
        print(json.dumps(credit(root, args.session, args.clean)))
        return 0
    if args.cmd == "explain":
        e = explain(root, args.id)
        print(json.dumps(e, indent=1) if e else "no such lesson: " + args.id)
        return 0 if e else 1
    if args.cmd == "pin":
        ok = _manual(root, args.id, lambda l: _move(l, "pinned", "pinned by user"))
    elif args.cmd == "unpin":
        # a pinned lesson goes on trial with fresh arms, as revive does
        def _unpin(l):
            if l.get("state") != "pinned":
                raise SystemExit("not pinned: " + args.id)
            _move(l, "trial", "unpinned by user")
            l["on"], l["off"], l["pooled"] = _arm(), _arm(), False

        ok = _manual(root, args.id, _unpin)
    elif args.cmd == "retire":
        ok = _manual(root, args.id, lambda l: _move(l, "retired", args.reason))
    else:

        def _revive(l):
            _move(l, "trial", "revived")
            l["on"], l["off"], l["pooled"] = _arm(), _arm(), False

        ok = _manual(root, args.id, _revive)
    print("ok" if ok else "no such lesson: " + args.id)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
