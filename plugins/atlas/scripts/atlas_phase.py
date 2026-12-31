#!/usr/bin/env python3
"""Phase ledger for the atlas phase gates (docs/plans/2026-12-21_phase-gates.md sections 1-3, 11).

One signed JSON ledger per session at <root>/.atlas/.run/phase/<sid>.json. The lead drives it through the CLI
verbs (status, record-plan, advance, record-*, name-check, reclass); everything that must come from a real tool result or
the owner's own message (hook_*) is a library function only, so a hand-written entry cannot exist: the HMAC key
lives outside the project ($ATLAS_HOME/phase.key) and `update` refuses an unsigned or tampered ledger.

CLI exit codes: 0 ok, 1 artifact not met or refused, 2 usage or no ledger, 3 hook-only verb or bad signature.
Standard library only.
"""

import argparse
import contextlib
import fcntl
import glob
import hashlib
import hmac
import json
import os
import re
import signal
import sys
import threading
import time
from datetime import datetime
from typing import Any

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.join(_HERE, "..", "hooks")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

CONTRACT_PATH = os.path.join(_HERE, "..", "contracts", "operating-contract.json")
HOOK_ONLY = ("hook_init", "hook_note_read", "hook_capture_red", "hook_capture_green", "hook_note_uncredited", "hook_raise_high", "hook_grant", "hook_waive", "hook_note_verified",
             "hook_note_dispatch", "hook_note_no_recall", "hook_note_code", "hook_widen")
HOOK_ONLY_MSG = "hook-only: recorded from the real tool result or the owner's own message"


class PhaseError(Exception):
    """A refused ledger operation. `code` is the CLI exit code."""

    def __init__(self, msg, code=1):
        super().__init__(msg)
        self.code = code


def _contract():
    with open(CONTRACT_PATH) as f:
        return json.load(f)["phasePaths"]


def _safe(sid):
    # Same sanitizing as hooks/prompt_optimizer_core.py _scope_file, so a hostile sid cannot leave the dir.
    return re.sub(r"[^A-Za-z0-9._-]", "_", str(sid))[:128]


def ledger_path(root, sid):
    return os.path.join(str(root), ".atlas", ".run", "phase", _safe(sid) + ".json")


# -- signing -------------------------------------------------------------------------------------

def _home():
    return os.environ.get("ATLAS_HOME") or os.path.join(os.environ.get("HOME") or os.path.expanduser("~"), ".atlas")


def _key_path():
    return os.path.join(_home(), "phase.key")


KEY_MIN_BYTES = 32


def _key():
    path = _key_path()
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f"{path}.{os.getpid()}.tmp"
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
            f.write(os.urandom(KEY_MIN_BYTES))
        try:
            os.link(tmp, path)  # atomic: a key file is never seen half written
        except FileExistsError:
            pass  # a concurrent first use won the race; read its key below
        finally:
            os.remove(tmp)
    with open(path, "rb") as f:
        data = f.read()
    if len(data) < KEY_MIN_BYTES:  # an empty or short key would let anyone sign a ledger
        raise PhaseError(f"phase key {path} is empty or short, so no ledger can be trusted", 3)
    return data


def _sig(doc):
    body = {k: v for k, v in doc.items() if k != "sig"}
    blob = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    return hmac.new(_key(), blob, hashlib.sha256).hexdigest()


ROW_FIELDS = ("id", "status", "stamped_by", "verified_at")


def sign_row(row):
    """HMAC (the phase key) over the fields of a findings row that decide the verify gate."""
    blob = json.dumps([row.get(k) for k in ROW_FIELDS], separators=(",", ":")).encode()
    return hmac.new(_key(), blob, hashlib.sha256).hexdigest()


def row_sig_ok(row):
    try:
        return isinstance(row.get("sig"), str) and hmac.compare_digest(row["sig"], sign_row(row))
    except (OSError, TypeError, ValueError, AttributeError, PhaseError):
        return False


def verify_sig(doc):
    try:
        return isinstance(doc, dict) and hmac.compare_digest(str(doc.get("sig", "")), _sig(doc))
    except (OSError, TypeError, ValueError, PhaseError):
        return False


# -- storage -------------------------------------------------------------------------------------

def load(root, sid):
    try:
        with open(ledger_path(root, sid)) as f:
            doc = json.load(f)
        return doc if isinstance(doc, dict) else None
    except (OSError, ValueError):
        return None


DENY_TAMPERED = ("DENY (phase gate) - the phase ledger does not verify (edited, emptied or corrupt). "
                 "It resets to research on the owner's next message; nothing can be spawned or edited until then.")


def deny_tampered(sid):
    return f'{DENY_TAMPERED} Check it with: python3 "{os.path.join(_HERE, "atlas_phase.py")}" status --session {sid}.'


def _seen_path(sid):
    return os.path.join(_home(), "phase-seen", _safe(sid))


def load_checked(root, sid) -> tuple[Any, str]:
    """(doc_or_None, status): ok (signature verifies), absent (never gated), lost (marker but no ledger file),
    tampered (unreadable, empty, not an object, or the signature is missing or wrong). The doc is a dict only when the
    status is ok; a type checker can not follow that pair, hence Any."""
    try:
        with open(ledger_path(root, sid)) as f:
            doc = json.load(f)
    except FileNotFoundError:
        return None, ("lost" if os.path.exists(_seen_path(sid)) else "absent")
    except (OSError, ValueError):
        return None, "tampered"
    return (doc, "ok") if verify_sig(doc) else (None, "tampered")


def _write(root, sid, doc):
    path = ledger_path(root, sid)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    doc["seq"] = int(doc.get("seq", 0)) + 1
    doc["sig"] = _sig(doc)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w") as f:
        json.dump(doc, f, indent=1, sort_keys=True)
    os.replace(tmp, path)
    return doc


@contextlib.contextmanager
def _locked(root, sid):
    path = ledger_path(root, sid)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


def update(root, sid, fn):
    """Locked read-modify-write: fn(doc) mutates in place (its return value is ignored); the doc is re-signed.
    Refuses a missing ledger or one whose signature does not verify (section 11 ruling 2)."""
    with _locked(root, sid):
        doc = _need_doc(root, sid)
        fn(doc)
        return _write(root, sid, doc)


def phase_index(doc, name):
    return doc["path"].index(name)


# -- creation and hook-only recorders --------------------------------------------------------------

def _path_for(cls):
    pp = _contract()
    key = pp["classPath"].get(cls)
    if key is None:
        raise PhaseError(f"unknown class `{cls}`; known: {', '.join(sorted(pp['classPath']))}")
    return list(pp["paths"][key])


def hook_init(root, sid, class_name=None, effort=None):
    """Create the ledger (idempotent: an existing valid one is returned). No scope means implement/medium:
    only an effort someone classified as high may demand the owner at validate."""
    cls, eff = class_name or "implement", effort or "medium"
    with _locked(root, sid):
        old, status = load_checked(root, sid)
        if status == "ok":
            return old
        doc = {
            "v": 1, "session": str(sid), "class": cls, "effort": eff, "path": _path_for(cls),
            "phase": "research", "display": "research", "created_at": int(time.time()), "seq": 0,
            "phases": {}, "evidence": {"reads": 0}, "check": None, "grants": [], "waivers": [],
            "defaulted": not class_name, "dispatched": [], "new_product": _is_new(root),
        }
        if status != "absent":  # a lost or tampered ledger restarts at research and says so
            doc["resets"] = [{"at": int(time.time()), "why": status}]
        out = _write(root, sid, doc)
        try:  # the seen-marker is what tells "never gated" from "ledger deleted"
            os.makedirs(os.path.dirname(_seen_path(sid)), exist_ok=True)
            open(_seen_path(sid), "a").close()
        except OSError:
            pass
        return out


def hook_note_read(root, sid):
    def fn(doc):
        ev = doc.setdefault("evidence", {})
        ev["reads"] = int(ev.get("reads", 0)) + 1
        if doc.get("next_task"):
            doc["next_task"]["reads"] += 1

    return update(root, sid, fn)


def hook_next_prompt(root, sid):
    """The owner wrote again after `done`. The ledger stays there, so a thanks or a question costs nothing; the first
    code change that follows starts it again (hook_reopen)."""
    def fn(doc):
        doc["next_task"] = {"at": int(time.time()), "reads": 0}

    return update(root, sid, fn)


def hook_reopen(root, sid):
    """A new task in a session whose last one is done: back to research, with nothing carried over but what the owner
    said and the lead read since that prompt. The finished task stays on record under `cycles`. Returns the ledger."""
    def fn(doc):
        new = doc.pop("next_task")
        since = new["at"]
        doc["cycles"] = [*doc.get("cycles", []), {"class": doc["class"], "phases": doc["phases"], "check": doc.get("check"),
                                                  "closed_by": since}][-5:]
        for key in ("board", "high_after_grants", "high_unapproved"):
            doc.pop(key, None)
        doc.update({"class": "implement", "effort": "medium", "defaulted": True, "path": _path_for("implement"),
                    "phase": "research", "display": "research", "created_at": since, "phases": {}, "check": None, "new_product": _is_new(root),
                    "evidence": {"reads": new["reads"]}, "dispatched": [],
                    "verified": [v for v in doc.get("verified", []) if v.get("at", 0) >= since],
                    "waivers": [w for w in doc.get("waivers", []) if w.get("at", 0) >= since],
                    "grants": [g for g in doc.get("grants", []) if g.get("kind") == "go_ahead" or g.get("at", 0) >= since]})
        if new.get("high"):
            _raise_high(doc)

    return update(root, sid, fn)


def waits_for_next_task(doc):
    """True when the last task is done, the owner has written since, and the main loop (not a team) does the work."""
    import atlas_loop

    return bool(doc and doc.get("phase") == "done" and doc.get("next_task")) and not atlas_loop.team_mode()


def hook_note_verified(root, sid, finding_id, agent_id, tool_use_id=""):
    """Record that an in-process atlas:verifier subagent (payload agent_id/agent_type) ran atlas_finding.py
    --status verified for finding_id. The hook captured it from the real tool call."""
    def fn(doc):
        doc.setdefault("verified", []).append(
            {"id": str(finding_id), "agent_id": str(agent_id), "at": int(time.time()), "tool_use_id": tool_use_id})

    return update(root, sid, fn)


def hook_note_dispatch(root, sid, roles):
    """Record the seat roles an allowed spawn starts (the PreToolUse gate saw the real call)."""
    def fn(doc):
        doc["dispatched"] = sorted(set(doc.get("dispatched", [])) | set(roles))

    return update(root, sid, fn)


def _lengthen(doc, cls):
    """Move `doc` onto the longer path of `cls`: a phase the new path inserts before the current one has not been
    met, so the ledger goes back to it."""
    new = _path_for(cls)
    inserted = [p for p in new[:new.index(doc["phase"])] if p not in doc["path"] and not doc["phases"].get(p, {}).get("met")]
    if inserted:
        doc["phase"] = doc["display"] = inserted[0]
    doc["class"], doc["path"] = cls, new


def _is_new(root):
    import atlas_scope

    return not atlas_scope.has_source(str(root))


def open_build(root, sid, doc):
    """The ledger for a code change that is about to start. In a folder that held no source code when the session began
    there is nothing a test could fail on, so the work takes the `build` path: the owner's approval at high effort and
    the independent verifier stay, the failing test goes. Any other ledger is returned as it is."""
    before_code = "test" in doc["path"] and phase_index(doc, doc["phase"]) < phase_index(doc, "implement")
    if not (doc.get("new_product") and before_code and (doc.get("defaulted") or "high_after_grants" in doc)):
        return doc
    path = _contract()["paths"]["build"]  # no class leads here, so nobody can ask for it by name
    return update(root, sid, lambda d: d.update({"class": "build", "path": path, "phase": "validate", "display": "validate"}))


def hook_widen(root, sid):
    """Put a session nobody classified, that ended as a read-only one, back on the full path: it edits code after
    all. A ledger someone classified, or one already on the full path, is returned as it is."""
    doc = _need_doc(root, sid)
    if not doc.get("defaulted") or "implement" in doc["path"]:
        return doc
    return update(root, sid, lambda d: _lengthen(d, "implement"))


def hook_note_code(root, sid):
    """The Stop hook saw code this session changed, by any tool. It holds for the rest of the session."""
    if not hook_widen(root, sid).get("code"):
        update(root, sid, lambda d: d.update(code=True))


def owner_go_ahead(root, session, within_s=1800):
    """True when the owner's own prompt gave a go-ahead for this session within `within_s` seconds."""
    doc, status = load_checked(root, session)
    return status == "ok" and any(
        g.get("kind") == "go_ahead" and time.time() - g.get("at", 0) <= within_s for g in doc.get("grants", []))


def tail_of(text, lines=200, chars=12000):
    """The last lines of a failure output, control characters stripped, bounded. Kept only for record-validate
    matching (never echoed into a Stop or deny message)."""
    clean = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", str(text or ""))
    return "\n".join(clean.splitlines()[-lines:])[-chars:]


def _result(doc, exit_code, passed, failed, failures, tool_use_id, tail=""):
    # seq is the ledger order (the write that stores this result); `at` is whole seconds and cannot order two runs
    return {"at": int(time.time()), "seq": int(doc.get("seq", 0)) + 1, "exit": exit_code, "passed": passed,
            "failed": failed, "failures": failures or [], "tool_use_id": tool_use_id, "tail": tail_of(tail)}


def hook_capture_red(root, sid, exit_code, passed=0, failed=1, failures=None, tool_use_id="", tail=""):
    """Record the red run of the named check (the caller already matched cmd/key/raw and saw a nonzero exit)."""
    def fn(doc):
        doc["check"] = {**(doc.get("check") or {}), "red": _result(doc, exit_code, passed, failed, failures, tool_use_id, tail), "green": None}  # a fresh red invalidates an older green
        art = ((doc.get("phases") or {}).get("validate") or {}).get("artifact") or {}
        if art.get("regex_ok") and not _reason_hits(doc["check"]["red"], art.get("reason_regex")):
            art["regex_ok"] = False  # the accepted reason was about another failure

    return update(root, sid, fn)


def hook_note_uncredited(root, sid, why):
    """Why the last failing run of the named check was not credited; `advance` prints it."""
    def fn(doc):
        doc["check"] = {**(doc.get("check") or {}), "why_not": why}

    return update(root, sid, fn)


def _raise_high(doc):
    """Make `doc` explicitly high. Only a go-ahead given after this point approves; a raise made after
    validate passed without the owner also has to get one before the next high dispatch."""
    if doc.get("effort") == "high" and not doc.get("defaulted"):
        return
    doc["effort"], doc["defaulted"] = "high", False
    doc["high_after_grants"] = len(doc.get("grants", []))
    doc["high_unapproved"] = ("validate" in doc["path"]
                              and phase_index(doc, doc["phase"]) > phase_index(doc, "validate")
                              and not (_waived(doc, "validate") or _granted(doc, "validate")))


def hook_raise_high(root, sid):
    """A high-effort dispatch (the gate saw the real call), or in the main loop a prompt routed to high effort, makes the
    run explicitly high. Never lowers. After `done` it waits for the next task (hook_reopen)."""
    def fn(doc):
        if doc.get("phase") == "done" and doc.get("next_task"):
            doc["next_task"]["high"] = True
        else:
            _raise_high(doc)

    return update(root, sid, fn)


def hook_high_needs_owner(root, sid):
    """True while a raise to high made after validate still waits for the owner's go-ahead."""
    doc = load(root, sid)
    if not doc or not doc.get("high_unapproved") or _granted(doc, "validate"):
        return False
    return not any(g.get("kind") == "go_ahead" for g in doc["grants"][doc["high_after_grants"]:])


def hook_capture_green(root, sid, exit_code=0, passed=0, failed=0, tool_use_id=""):
    def fn(doc):
        doc["check"] = {**(doc.get("check") or {}), "green": _result(doc, exit_code, passed, failed, [], tool_use_id)}

    return update(root, sid, fn)


def hook_grant(root, sid, kind, phase, msg_sha):
    """An owner grant, e.g. kind="approve", phase="validate"; msg_sha is the sha256 of the owner prompt."""
    def fn(doc):
        doc["grants"].append({"kind": kind, "phase": phase, "at": int(time.time()), "msg_sha": msg_sha})

    return update(root, sid, fn)


def hook_waive(root, sid, phase, reason, msg_sha):
    """An owner waiver of one phase's artifact (the owner said so in their own message)."""
    def fn(doc):
        doc["waivers"].append({"phase": phase, "reason": reason, "at": int(time.time()), "msg_sha": msg_sha})

    return update(root, sid, fn)


# -- exit artifacts --------------------------------------------------------------------------------

def _read_only(doc, no_code=False):
    """A session nobody classified, at theory with nothing recorded, that changed no code and dispatched read-only
    roles only. With no dispatch at all it needs the Stop hook's word (`no_code`) that it changed none."""
    import atlas_todo  # lazy: only an advance or a gate question needs the role list

    roles = set(doc.get("dispatched", []))
    return bool(doc.get("defaulted") and doc.get("phase") == "theory" and (roles or no_code)
                and not doc.get("code") and roles <= atlas_todo.READ_ONLY_ROLES
                and not doc.get("check") and not doc.get("phases", {}).get("theory", {}).get("artifact"))

def _marker(sid):
    tmp = next((os.environ[v] for v in ("TMPDIR", "TEMP", "TMP") if os.environ.get(v)), "/tmp")
    return os.path.join(os.path.abspath(tmp), "atlas-recall-gate", "recall-" + re.sub(r"[^A-Za-z0-9_.-]", "_", str(sid)))


def _home_marker(sid):
    """The recall hook's second copy of its marker: a hook and a shell can disagree on TMPDIR."""
    return os.path.join(_home(), "recall-gate", os.path.basename(_marker(sid)))


def _no_recall_path(sid):
    return os.path.join(_home(), "recall-gate", "norecall-" + re.sub(r"[^A-Za-z0-9_.-]", "_", str(sid)))


def hook_note_no_recall(sid):
    """The harness listed this session's callable tools and none is a claude-mem search (omp)."""
    path = _no_recall_path(sid)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "a").close()


def _recall_possible(root):
    """False when no claude-mem is installed: the marker could never exist, so research does not ask for it."""
    import recall_gate  # lazy: only the research exit asks

    return recall_gate.recall_possible(str(root))


def _reports(root):
    return glob.glob(os.path.join(str(root), ".atlas", ".run", "board", "reports", "*.txt"))


def _waived(doc, phase):
    return any(w.get("phase") == phase for w in doc.get("waivers", []))


def _granted(doc, phase):
    return any(g.get("kind") == "approve" and g.get("phase") == phase for g in doc.get("grants", []))


def _edit_seats_pending(root, sid):
    """Edit-profile members of this session's teams with no report file yet; another session's team never holds it.
    ponytail: a report file named <member>-*.txt is the 'reported' signal; the mux's own exited() is richer."""
    names = {os.path.basename(p) for p in _reports(root)}
    pending = []
    import atlas_todo

    lead = atlas_todo.lead_name(sid)
    for tf in glob.glob(os.path.join(str(root), ".atlas", ".run", "teams", "*.json")):
        try:
            with open(tf) as f:
                team = json.load(f)
        except (OSError, ValueError):
            continue
        if team.get("lead") != lead and (team.get("source") or {}).get("session") != sid:
            continue
        for m in team.get("members", []):
            if m.get("tools_profile") == "edit" and not any(n.startswith(m["name"] + "-") for n in names):
                pending.append(m["name"])
    return pending


def _verified_finding(root, doc=None):
    try:
        with open(os.path.join(str(root), ".atlas", ".run", "findings.json")) as f:
            rows = json.load(f)
    except (OSError, ValueError):
        return False
    # Only a verifier seat counts: the row must carry a signature from atlas_finding.py (phase key) and
    # stamped_by must be a verifier-<id> the board issued an owner token to. An env name or a
    # hand-written row has neither. Rows from before signing carry no sig and do not count.
    import atlas_todo

    def seat(r):
        name = str(r.get("stamped_by") or "")
        return name.startswith("verifier-") and atlas_todo.owner_token_issued(str(root), name)

    # Or an in-process atlas:verifier: the hook noted its atlas_finding.py call in this ledger (hook_note_verified,
    # from the host-written agent_type), and the signed verified row carries that id.
    noted = {e.get("id") for e in (doc or {}).get("verified", []) if isinstance(e, dict)}
    since = (doc or {}).get("created_at", 0) if (doc or {}).get("cycles") else 0  # an earlier task's verdict is not this one's

    def fresh(r):
        try:
            return not since or datetime.fromisoformat(str(r.get("verified_at"))).timestamp() >= since
        except ValueError:
            return False
    return isinstance(rows, list) and any(
        isinstance(r, dict) and r.get("status") == "verified" and row_sig_ok(r) and fresh(r) and (seat(r) or r.get("id") in noted)
        for r in rows)


def red_excerpt(red, tests=3, chars=240):
    """The captured failure in a few lines, for the lead who has to name its reason. Redacted like the lessons."""
    import atlas_lessons

    rows = [f"{f.get('test', '')}: {f.get('text', '')}" for f in (red or {}).get("failures", [])]
    if not rows:  # not pytest: the last lines that say something
        rows = [ln for ln in str((red or {}).get("tail") or "").splitlines() if re.search(r"[A-Za-z]{3}", ln)]
        rows = [ln for ln in rows if re.search(r"error|assert|expected|not ok|fail", ln, re.I)][-tests:] or rows[-tests:]
    more = f" (and {len(rows) - tests} more)" if len(rows) > tests else ""
    return " | ".join(atlas_lessons._redact(r.strip())[:chars] for r in rows[:tests]) + more


def _red_text(red):
    """The captured failure a validate reason is matched against."""
    text = " ".join(str(f.get("text", "")) + " " + str(f.get("test", "")) for f in (red or {}).get("failures", []))
    return text if text.strip() else str((red or {}).get("tail") or "")  # unittest and other non-pytest output parse to no failures


class _TooSlow(Exception):
    """A search was cut short."""


def _search(regex, text, seconds=0.25):
    """re.search that gives up after `seconds` and counts as no match. The lead writes this regex and a gate hook
    runs it: one that backtracks for longer than the hook's own slice would make the hook expire, and an expired
    hook allows the call."""
    if not hasattr(signal, "SIGALRM") or threading.current_thread() is not threading.main_thread():
        return re.search(regex, text)

    def stop(*_):
        raise _TooSlow

    start = time.monotonic()
    old = signal.signal(signal.SIGALRM, stop)
    left = signal.setitimer(signal.ITIMER_REAL, seconds)[0]  # the slice event_dispatch.py had running
    try:
        return re.search(regex, text)
    except _TooSlow:
        return None
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)
        if left:
            signal.setitimer(signal.ITIMER_REAL, max(left - (time.monotonic() - start), 0.001))


def _reason_hits(red, regex):
    """True when the reason regex matches the captured red failure. A bad or empty-matching regex raises."""
    try:
        if re.search(regex, ""):
            raise PhaseError("the regex matches the empty string; name the failure")
        return bool(red) and _search(regex, _red_text(red)) is not None
    except re.error as e:
        raise PhaseError(f"bad regex: {e}")


def _cli(verb, sid):
    """A runnable call: the lead's shell has no plugin path, so a bare script name sends it looking for one."""
    return f'python3 "{os.path.join(_HERE, "atlas_phase.py")}" {verb} --session {sid}'


def _plan_cmd(sid, root=None):
    """`root`: names the test command this project is known to run (scripts/atlas_habits.py), not a placeholder."""
    check = ""
    if root is not None:
        try:
            import atlas_habits

            check = atlas_habits.plan_check(root)
        except Exception:  # noqa: BLE001 -- the placeholder is the fallback
            check = ""
    return (_cli("record-plan", sid) + ' --claim "<cause>" '
            f'--evidence <path:line> --check "{check or "<test command>"}" --reason-regex "<text of the failure>"')


_BUILD_LOOP = os.path.normpath(os.path.join(_HERE, "..", "skills", "atlas-orchestrate", "references", "build-loop.md"))
BUILD_NOTE = (f"This folder has no source code yet. To build a new product here, read `{_BUILD_LOOP}` first and work that way. "
              "No failing test is needed before the first file; an independent atlas:verifier still closes the work.")


def _missing(root, doc, to_edit=False, no_code=False):
    """(missing artifact, command that supplies it) for the current phase's exit, or None when met.
    `to_edit`: the caller is on its way to a code edit, so the read-only shortcut to `done` does not apply."""
    sid, phase, art = doc["session"], doc["phase"], doc["phases"].get(doc["phase"], {}).get("artifact", {})
    check = doc.get("check") or {}
    if _waived(doc, phase) or (_read_only(doc, no_code) and not to_edit):
        return None
    if phase == "research":
        miss = []
        if not any(map(os.path.exists, (_marker(sid), _home_marker(sid), _no_recall_path(sid)))) and _recall_possible(root):
            miss.append("claude-mem recall marker")
        created = doc.get("created_at", 0)
        if not (doc.get("evidence", {}).get("reads", 0) >= 1
                or any(os.path.getmtime(p) >= created for p in _reports(root))):
            miss.append("one read or an explorer report")
        if miss:
            search = "run one claude-mem search, then " if "claude-mem recall marker" in miss else ""
            return " and ".join(miss), search + "read a file or collect an explorer report"
    elif phase == "theory":
        miss = []
        if not art.get("claim") or not art.get("evidence"):
            miss.append("record-theory")
        if not art.get("stages"):
            miss.append("record-stages")
        if not check.get("cmd"):
            miss.append("name-check")
        if miss:
            return "theory not fully recorded (" + ", ".join(miss) + ")", (
                _plan_cmd(sid, root) if len(miss) == 3 else " and ".join(_cli(v, sid) + " ..." for v in miss))
    elif phase == "test":
        if not check.get("red"):
            why = f" (last failing run not credited: {check['why_not']})" if check.get("why_not") else ""
            return "a red run of the named check", (
                f"run `{check.get('cmd', '<named check>')}` yourself with the Bash tool in the lead session and let it "
                f"fail{why}. Not credited: a seat's run, a lean-ctx or context-mode MCP shell run, a run piped or "
                "chained with `||`/`;`, a different command, or a run older than a test-file edit")
    elif phase == "validate":
        pp = _contract()
        # `defaulted` covers ledgers written when the unclassified default was still high
        high = doc.get("effort") in pp["validateOwnerEfforts"] and not doc.get("defaulted")
        # record-stages files the flag with the theory artifact
        owner = high or doc["phases"].get("theory", {}).get("artifact", {}).get("owner_choice")
        after = doc.get("high_after_grants")
        late_go = after is not None and any(g.get("kind") == "go_ahead" for g in doc.get("grants", [])[after:])
        # a regex recorded with the plan is judged here, against the red run the hook captured
        planned = art.get("reason_regex")
        if check.get("cmd") and not check.get("red") and not owner and doc["class"] != "build" and not (_granted(doc, "validate") or late_go):
            # the check was renamed here: nothing has failed yet under its new name, so no reason can be about it
            return "a red run of the named check", f"run `{check.get('cmd', '<named check>')}` with the Bash tool and let it fail"
        if _granted(doc, "validate") or late_go or (
                not owner and (doc["class"] == "build" or art.get("regex_ok") or (planned and _reason_hits(check.get("red"), planned)))):
            return None
        if owner:
            return "owner approval", "ask the owner; any plain go-ahead reply counts (or `validate: approve`)"
        why = " (the regex recorded with the plan does not match the captured red failure)" if planned else ""
        return "a validate reason" + why, \
            _cli("record-validate", sid) + ' --reason-regex "<text of the failure>"'
    elif phase == "implement":
        pending = _edit_seats_pending(root, sid)
        red, green = check.get("red"), check.get("green")
        if pending:
            return "reports from edit seats " + ", ".join(pending), "wait for the seats to report"
        if doc["class"] == "build" and not red:
            return None
        if not red and check.get("named_at") == "implement":
            return "a red run of the named check, then a green one", (
                f"run `{check['cmd']}` with the Bash tool and let it fail, fix, then run it until it passes")
        # order by ledger seq; results without one (older ledgers) fall back to the clock
        k = "seq" if "seq" in (green or {}) and "seq" in (red or {}) else "at"
        if not green or not red or green.get(k, 0) <= red.get(k, 0):
            return "a green run of the named check after the red one", f"run `{check.get('cmd', '<named check>')}` until it passes"
    elif phase == "verify":
        if not _verified_finding(root, doc):
            script = os.path.join(_HERE, "atlas_finding.py")
            return "a verified finding recorded through atlas_finding.py by a verifier seat (a signed row stamped by a token-verified verifier-<id>) or by an in-process atlas:verifier subagent (the hook notes its call); lead, implementer, hand-written or unsigned rows do not count", \
                f'dispatch atlas:verifier (`SCOPE: verify/medium`); it runs python3 "{script}" --status verified'
    # docs -> done is judged by the existing Stop rules a..w, so the ledger does not block it.
    return None


def display_phase(doc):
    """The phase the header must show: the docs phase is judged by the Stop rules, so it displays as verify."""
    ph = doc.get("phase")
    return "verify" if ph == "docs" else (doc.get("display") or ph)


def _pending(root, doc):
    if doc["phase"] == "done":
        return "none", "none"
    # the hooks settle the ledger; naming `advance` here cost the lead one request per phase
    return _missing(root, doc) or ("artifact met: the ledger moves on by itself at your next edit or reply", "none")


def outstanding(root, doc, need, no_code=False):
    """[(missing, command)] from the current phase up to `need`, so one refusal can name the whole way there.
    record-plan carries the validate reason, so a missing reason is not listed beside a missing plan. A `need`
    that is not on the path (an `implement` header in an audit) lists the current phase alone. So does a session that changed no code: research is all it owes."""
    if no_code and _read_only({**doc, "phase": "theory"}, True):
        miss = _missing(root, doc, no_code=True)
        return [miss] if miss else []
    out, plan, now = [], False, phase_index(doc, doc["phase"])
    for p in doc["path"][now:phase_index(doc, need) if need in doc["path"] else now + 1]:
        miss = _missing(root, {**doc, "phase": p}, to_edit=True)
        if miss and not (plan and miss[0].startswith("a validate reason")):
            out.append(miss)
            plan = plan or miss[1] == _plan_cmd(doc["session"], root)
    return out


def settle(root, sid, need, no_code=False):
    """Walk the ledger toward `need` through every phase whose exit artifact is already there; return the ledger.
    It asks `_missing`, the test `advance` asks, so it opens nothing `advance` would refuse. It only saves the
    lead one call per phase to say so. `no_code`: the Stop hook found no code change, so an unclassified session with
    no plan and no edit seat may end after research."""
    while True:
        doc, status = load_checked(root, sid)
        if status != "ok" or need not in doc["path"] or phase_index(doc, doc["phase"]) >= phase_index(doc, need) \
                or _missing(root, doc, to_edit=need != "done" and not no_code, no_code=no_code):
            return doc
        advance(root, sid, no_code)


def mirror_plan(root, sid):
    """Put the recorded plan on a board that holds no row for this session; True when it did. `advance` closes
    each row when its phase is met, so the board moves on the ledger's evidence and not on the lead's word."""
    doc, status = load_checked(root, sid)
    art = (doc or {}).get("phases", {}).get("theory", {}).get("artifact", {})
    cmd = ((doc or {}).get("check") or {}).get("cmd")
    if status != "ok" or not (art.get("claim") and art.get("stages") and cmd):
        return False
    import atlas_todo

    # one line each: the board strips a row's text, and the rows are found again by it
    text = {"test": f"red run of {cmd}", "implement": " ".join(art["claim"].split()), "verify": f"independent check of {cmd}"}
    now = phase_index(doc, doc["phase"])
    todos = [{"content": f"[{p}] {t}", "status": "completed" if doc["phases"].get(p, {}).get("met") else
              "in_progress" if phase_index(doc, p) <= now else "pending"} for p, t in text.items() if p in doc["path"]]
    atlas_todo.mirror(root, todos, sid)
    ids = {i["content"]: i["id"] for i in atlas_todo.load(root)["items"] if i.get("session_id") == sid}
    for t in todos:
        if t["status"] == "completed":
            atlas_todo.set_status(root, ids[t["content"]], "completed", evidence=_proof(doc, t["content"][1:].split("]")[0]))
    update(root, sid, lambda d: d.update(board={p: ids[f"[{p}] {t}"] for p, t in text.items() if f"[{p}] {t}" in ids}))
    return True


def _proof(doc, phase):
    """What the ledger holds for a met phase, as the evidence of its board row."""
    check = doc.get("check") or {}
    if _waived(doc, phase):
        return "waived by the owner"
    return {"test": "red run captured, exit %s" % (check.get("red") or {}).get("exit"),
            "implement": "green run captured, %s passed" % (check.get("green") or {}).get("passed"),
            "verify": "verified finding from atlas:verifier"}[phase]


def _close_row(root, doc, phase, nxt):
    """The mirrored board row of a phase just met closes with the ledger's own evidence; the next one starts."""
    rows = doc.get("board") or {}
    if not rows:
        return
    import atlas_todo

    if phase in rows:
        atlas_todo.set_status(root, rows[phase], "completed", evidence=_proof(doc, phase))
    if nxt in rows:
        atlas_todo.set_status(root, rows[nxt], "in_progress")


def advance(root, sid, no_code=False):
    doc = _need_doc(root, sid)
    cur = doc["phase"]
    if cur == "done":
        raise PhaseError("NOT MET done: nothing after done; supply: none")
    miss = _missing(root, doc, no_code=no_code)
    if miss:
        raise PhaseError(f"NOT MET {cur}: {miss[0]}; supply: {miss[1]}")
    read_only = _read_only(doc, no_code)
    nxt = "done" if read_only else doc["path"][phase_index(doc, cur) + 1]

    def fn(d):
        if read_only:
            d["class"], d["path"] = "audit", _path_for("audit")
        ph = d["phases"].setdefault(cur, {})
        ph.update(met=not read_only, at=int(time.time()))  # a skipped theory gate was not met
        ph.setdefault("artifact", {})
        d["phase"], d["display"] = nxt, ("verify" if nxt == "docs" else nxt)

    update(root, sid, fn)
    with contextlib.suppress(Exception):  # the board is a view: it never holds the ledger back
        _close_row(root, doc, cur, nxt)
    return cur, nxt


def supply_text(items):
    """`Supply it: <command> (missing: <artifact>)`, numbered when more than one artifact is missing."""
    if len(items) == 1:
        return f"Supply it: {items[0][1]} (missing: {items[0][0]})."
    return "Supply it, in order: " + " ".join(f"({n}) {cmd} (missing: {miss})." for n, (miss, cmd) in enumerate(items, 1))


def need_of(roles):
    """The latest phase any of these seats waits for (contract seatMinPhase), or None."""
    seats = _contract()["seatMinPhase"]
    return max((seats[r] for r in roles if r in seats), key=_rank, default=None)


def check_spawn(root, sid, roles):
    """None = allowed; else the deny text. Each gated role needs the ledger at or past its seatMinPhase."""
    doc, status = load_checked(root, sid)
    if status == "absent":
        return None
    if status == "tampered":
        return deny_tampered(sid)
    if status == "lost":  # judged as a fresh research ledger until the next hook call re-creates it
        doc = {"class": "implement", "path": _path_for("implement"), "phase": "research", "session": str(sid),
               "phases": {}, "evidence": {}, "check": None, "grants": [], "waivers": []}
    need = need_of(roles)
    if need is None:
        return None
    if status == "ok" and need not in doc["path"] and doc["class"] != "build":
        doc = hook_widen(root, sid)
    if status == "ok" and (need in ("test", "implement") or need == "verify" and not _is_new(root)):  # built by a script, no edit call
        doc = open_build(root, sid, doc)
    if doc["class"] == "build" and need == "test":
        need = "implement"  # nothing has to fail first in a new product
    if need not in doc["path"]:
        return (f"A `{doc['class']}` session has no `{need}` phase, so this spawn is refused. "
                f"Supply it: reclass with `atlas_phase.py reclass --class implement` if the work edits code.")
    if status == "ok":
        doc = settle(str(root), sid, need) or doc
    cur = doc["phase"]
    if phase_index(doc, cur) >= phase_index(doc, need):
        return None
    return (f"Spawning {', '.join(roles)} needs ledger phase `{need}` but the phase ledger is at `{cur}`. "
            f"{supply_text(outstanding(str(root), doc, need))} Then send the spawn again.")


def _rank(phase):
    return _contract()["paths"]["full"].index(phase)


# -- CLI -------------------------------------------------------------------------------------------

def _status_line(root, doc):
    pend, fix = _pending(root, doc)
    return f"phase={doc['phase']} path={'>'.join(doc['path'])} pending={pend} fix={fix}"


def _need_doc(root, sid):
    doc, status = load_checked(root, sid)
    if status == "absent":
        raise PhaseError("no phase ledger for this session; run hook_init first", 2)
    if status == "lost":
        raise PhaseError("phase ledger lost: the file was deleted; treated as phase research until the owner's next message re-creates it", 3)
    if status == "tampered":
        raise PhaseError("phase ledger tampered: the signature does not verify; the owner's next message resets it to research", 3)
    return doc


def _cmd_theory(a):
    root = a.root
    for ev in a.evidence:
        path, _, line = ev.rpartition(":")
        full = os.path.join(root, path)
        try:
            n = int(line)
            with open(full) as f:
                total = sum(1 for _ in f)
        except (ValueError, OSError):
            raise PhaseError(f"evidence `{ev}` must be an existing path:line")
        if not path or n < 1 or n > total:
            raise PhaseError(f"evidence `{ev}` is past the end of the file ({total} lines)")

    def fn(d):
        art = d["phases"].setdefault("theory", {}).setdefault("artifact", {})
        art.update(claim=a.claim, evidence=list(a.evidence))

    update(root, a.session, fn)


def _cmd_stages(a):
    with open(a.file) as f:
        _write_stages(a, json.load(f))


def _write_stages(a, stages):
    if not isinstance(stages, list) or not stages:
        raise PhaseError("stages must be a non-empty JSON list")
    for s in stages:
        if not isinstance(s, dict) or not s.get("id") or not str(s.get("check", "")).strip():
            raise PhaseError("every stage needs an id and a non-empty check")
    owner = any(s.get("owner_choice") for s in stages)

    def fn(d):
        art = d["phases"].setdefault("theory", {}).setdefault("artifact", {})
        art["stages"] = len(stages)
        art["owner_choice"] = owner

    update(a.root, a.session, fn)


def _cmd_name_check(a):
    import atlas_quality
    import gate_rerun
    from pathlib import Path

    if gate_rerun.runnable_part(a.cmd, Path(a.root)) is None:
        raise PhaseError(f"`{a.cmd}` is not a test runner the gate can re-run")
    raw = a.cmd.strip()

    def fn(d):
        old = d.get("check") or {}
        # `named_at`: a check named at implement still gets its red run there (phase_gate._red)
        d["check"] = {"named_at": d.get("phase"), "cmd": raw, "key": atlas_quality.command_key(raw), "raw": raw,
                      "red": old.get("red") if old.get("cmd") == raw else None,
                      "green": old.get("green") if old.get("cmd") == raw else None}

    update(a.root, a.session, fn)


def _cmd_validate(a):
    doc = _need_doc(a.root, a.session)
    red = (doc.get("check") or {}).get("red")
    if not _reason_hits(red, a.reason_regex):
        raise PhaseError("the regex does not match the captured red failure text. " + (
            f"Captured: {red_excerpt(red)}" if red else "Nothing is captured: run the named check and let it fail"))

    def fn(d):
        art = d["phases"].setdefault("validate", {}).setdefault("artifact", {})
        art.update(reason_regex=a.reason_regex, regex_ok=True)

    update(a.root, a.session, fn)


def _cmd_plan(a):
    """record-theory, record-stages, name-check and the validate reason in one call, each with its own checks.
    Without --stages the plan is one stage whose check is the named check. The reason is judged against the
    captured red run (_missing), so it may be recorded before or after that run."""
    if a.reason_regex:
        _reason_hits(None, a.reason_regex)  # refuses a bad or empty-matching regex now
    _cmd_name_check(a)
    if a.file:
        _cmd_stages(a)
    else:
        _write_stages(a, [{"id": "S1", "check": a.cmd, "owner_choice": a.owner_choice}])
    _cmd_theory(a)

    def fn(d):
        art = d["phases"].setdefault("validate", {}).setdefault("artifact", {})
        art.pop("regex_ok", None)
        art["reason_regex"] = a.reason_regex

    if a.reason_regex:
        update(a.root, a.session, fn)


def _cmd_reclass(a):
    doc = _need_doc(a.root, a.session)
    new = _path_for(a.cls)
    # Lengthen only: the new path must contain the old one as an ordered subsequence and be longer.
    it = iter(new)
    if not (len(new) >= len(doc["path"]) and all(p in it for p in doc["path"])):
        raise PhaseError("reclass can only lengthen the path")
    efforts = ("low", "medium", "high")
    if a.effort and (a.effort not in efforts
                     or (doc["effort"] in efforts and efforts.index(a.effort) < efforts.index(doc["effort"]))):
        raise PhaseError(f"reclass can only raise effort (now `{doc['effort']}`; one of {', '.join(efforts)})")

    def fn(d):
        _lengthen(d, a.cls)
        if a.effort == "high":
            _raise_high(d)  # judged against the new path, at the phase it now stands in
        d["defaulted"] = False
        if a.effort:
            d["effort"] = a.effort

    update(a.root, a.session, fn)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0].replace("-", "_") in HOOK_ONLY:
        print(HOOK_ONLY_MSG, file=sys.stderr)
        return 3
    ap = argparse.ArgumentParser(prog="atlas_phase.py", description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--session", required=False)
    ap.add_argument("--root", default=os.getcwd())
    sub = ap.add_subparsers(dest="verb", required=True)
    s = sub.add_parser("status")
    s.add_argument("--json", action="store_true")
    sub.add_parser("advance")
    s = sub.add_parser("record-theory")
    s.add_argument("--claim", required=True)
    s.add_argument("--evidence", nargs="+", required=True)
    s = sub.add_parser("record-stages")
    s.add_argument("--file", required=True)
    s = sub.add_parser("name-check")
    s.add_argument("--cmd", required=True)
    s = sub.add_parser("record-validate")
    s.add_argument("--reason-regex", required=True)
    s = sub.add_parser("record-plan")
    s.add_argument("--claim", required=True)
    s.add_argument("--evidence", nargs="+", required=True)
    s.add_argument("--check", dest="cmd", required=True)
    s.add_argument("--reason-regex")
    s.add_argument("--stages", dest="file")
    s.add_argument("--owner-choice", action="store_true")
    s = sub.add_parser("reclass")
    s.add_argument("--class", dest="cls", required=True)
    s.add_argument("--effort")
    try:
        # --session/--root may follow the verb (the tests append them), so parse interspersed by re-adding to subparsers.
        for sp in sub.choices.values():
            sp.add_argument("--session", dest="session", default=argparse.SUPPRESS)
            sp.add_argument("--root", dest="root", default=argparse.SUPPRESS)
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    if not a.session:
        print("--session is required", file=sys.stderr)
        return 2
    try:
        if a.verb == "status":
            doc = _need_doc(a.root, a.session)
            print(json.dumps({**doc, "pending": _pending(a.root, doc)[0]}) if a.json else _status_line(a.root, doc))
        elif a.verb == "advance":
            print("advanced %s -> %s" % advance(a.root, a.session))
        elif a.verb == "record-plan":
            _need_doc(a.root, a.session)
            _cmd_plan(a)
            print("plan recorded; " + _status_line(a.root, settle(a.root, a.session, "implement")))
        else:
            _need_doc(a.root, a.session)
            {"record-theory": _cmd_theory, "record-stages": _cmd_stages, "name-check": _cmd_name_check,
             "record-validate": _cmd_validate, "reclass": _cmd_reclass}[a.verb](a)
            print("ok")
    except PhaseError as e:
        print(str(e), file=sys.stderr if e.code in (2, 3) else sys.stdout)
        return e.code
    return 0


if __name__ == "__main__":
    sys.exit(main())
