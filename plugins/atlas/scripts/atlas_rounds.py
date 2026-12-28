#!/usr/bin/env python3
"""One loop per session: a task done in rounds until a command proves it finished. The same engine and the same state
file for Pi, omp and Claude Code; the host only sends the prompt this script hands it and reports how a turn ended.

  say    --session S "<what the person typed after /atlas-loop>"   start, status, pause, resume or stop, in words
  start  --session S --until 'CMD' [--every 5m] [--max N] [--for 2h] [--stall N] [--agent ROLE] TASK
  step   --session S --runner R [--ended ok|aborted|error|asked] [--note TEXT]   what the host does next
  open   --session S --runner R      a session was opened: a loop its last process left behind comes back paused
  pause | resume | stop | show  --session S

`step` prints {"loop": state, "do": "round"|"wait"|"none", "prompt"?, "at"?}. A round is written down before its prompt is
handed out and counts from then on, so a crash can cut a round short but never run it twice.

A loop ends by itself when
  met     the check command exits 0 (run by this script, never the model's word) and Atlas's Stop gate has nothing open
  capped  the rounds or the time given to it are used up
  stuck   `stall` rounds in a row changed neither the files nor the check, or the check itself cannot run
and it pauses, for the person to resume, when they stop a turn, a turn fails, the reply asks them something, or the
session closes. It approves nothing: every round is an ordinary turn behind every gate, sent as Atlas and not as the person.

State: <root>/.atlas/.run/loops/<session>.json, written under a file lock. Ended loops: .atlas/.run/loops.jsonl. A check
that failed and later passed goes to atlas_lessons.py like a crew worker's.
Exit codes: 0 ok, 1 refused, 2 usage. Standard library only.
"""

import argparse
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (HERE, os.path.join(HERE, "..", "hooks")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import atlas_paths  # noqa: E402
from atlas_memory import _file_lock  # noqa: E402

LIVE = ("running", "waiting", "paused")
MAX_ROUNDS, MAX_TIMED, MAX_LIMIT = 10, 50, 500
STALL, STALL_TIMED = 2, 12
MIN_EVERY = 5
CHECK_TIMEOUT = 570  # Claude Code ends a command of its mod at ten minutes
TAIL = 1500
KEEP_ROUNDS = 30
UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400}
VERBS = ("pause", "resume", "stop", "status")
SESSION_ENV = ("ATLAS_LEAD_SESSION", "CLAUDE_CODE_SESSION_ID", "CLAUDE_SESSION_ID", "PI_SESSION_ID")
USAGE = ("Say what to do and what proves it: /atlas-loop --until 'bun test' fix the failing tests. Also: every 5m, --max 10, "
         "--for 2h, --agent implementer. With only a task, Atlas works out the check. pause, resume and stop do what they say.")


class LoopError(Exception):
    pass


# ---- the state file ------------------------------------------------------------------------------------------------------

def _safe(sid: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", str(sid))[:128]


def state_path(root, sid) -> Path:
    return Path(root) / ".atlas" / ".run" / "loops" / f"{_safe(sid)}.json"


def load(root, sid) -> dict | None:
    try:
        doc = json.loads(state_path(root, sid).read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) and doc.get("v") == 1 else None
    except (OSError, ValueError):
        return None


def _save(root, loop: dict) -> dict:
    path = state_path(root, loop["session"])
    path.parent.mkdir(parents=True, exist_ok=True)
    loop["rev"] = loop.get("rev", 0) + 1
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(loop, indent=1), encoding="utf-8")
    os.replace(tmp, path)
    return loop


def _close(root, loop: dict, status: str, why: str, now: float) -> dict:
    """The loop is over. The person reads `why`."""
    last = _open_round(loop)
    if last:
        last.update(end=now, said="stopped")
    loop.update(status=status, why=why, ended=now, next_at=None, checking=None, prompt=None)
    _save(root, loop)
    row = {k: loop.get(k) for k in ("id", "session", "task", "until", "status", "why", "started", "ended")}
    with open(Path(root) / ".atlas" / ".run" / "loops.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({**row, "rounds": loop["round"]}) + "\n")
    return loop


def _pause(root, loop: dict, why: str, now: float) -> dict:
    last = _open_round(loop)
    if last:
        last.update(end=now, cut=True, said="cut off")
    loop.update(status="paused", why=why, next_at=None, checking=None, paused_at=now)
    return _save(root, loop)


def _open_round(loop: dict) -> dict | None:
    rounds = loop.get("rounds") or []
    return rounds[-1] if rounds and rounds[-1].get("end") is None else None


# ---- what the person types -------------------------------------------------------------------------------------------------

def duration(text: str) -> int | None:
    if not re.fullmatch(r"(?:\d+[smhd])+", text.strip().lower()):
        return None
    return sum(int(n) * UNITS[u] for n, u in re.findall(r"(\d+)([smhd])", text.lower()))


def words(secs: float) -> str:
    secs = int(secs)
    for size, unit in ((86400, "d"), (3600, "h"), (60, "m")):
        if secs >= size and secs % size == 0:
            return f"{secs // size}{unit}"
    return f"{secs // 3600}h{secs % 3600 // 60}m" if secs >= 3600 else f"{secs // 60}m{secs % 60}s" if secs >= 60 else f"{secs}s"


_FLAG = re.compile(r"(?:^|\s)--(until|max|for|every|stall|agent)(?:=|\s+)(\"(?:[^\"\\]|\\.)*\"|'[^']*'|\S+)")
_EVERY = re.compile(r"^\s*(?:every\s+)?((?:\d+[smhd])+)(?=\s|$)", re.I)


def parse(raw: str) -> dict:
    """The words after /atlas-loop: flags anywhere, `every 5m` or `5m` first, the rest is the task."""
    out: dict = {}

    def take(m):
        value = m.group(2)
        if value[:1] in "\"'":
            value = re.sub(r"\\(.)", r"\1", value[1:-1]) if value[0] == '"' else value[1:-1]
        out[m.group(1)] = value
        return " "

    rest = _FLAG.sub(take, raw)
    m = _EVERY.match(rest)
    if m:
        out["every"], rest = m.group(1), rest[m.end():]
    stray = re.search(r"(?:^|\s)(--\w[\w-]*)", rest)
    if stray:
        raise LoopError(f"{stray.group(1)} is not an option of a loop, or has no value. {USAGE}")
    out["task"] = " ".join(rest.split())
    return out


# ---- the check -------------------------------------------------------------------------------------------------------------

_TIMES = re.compile(r"\b\d+(?:\.\d+)?\s?(?:ms|s|sec|seconds)\b|\b\d\d:\d\d(?::\d\d)?(?:\.\d+)?\b|0x[0-9a-f]+", re.I)
_TALLY = re.compile(r"\b\d+\s+(?:failed|fail|failures?|errors?|passed|pass|passing)\b|\bFAILED\b|\bOK\b|\berror\b", re.I)
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def _summary(text: str, code: int) -> str:
    """The one line of a check's output worth showing."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    hit = next((ln for ln in reversed(lines) if _TALLY.search(ln)), lines[-1] if lines else "")
    return re.sub(r"^[\W_]+|[=\s]+$", "", hit)[:120] or f"exit {code}"


def run_check(root, command: str) -> dict:
    """{exit, text, said, broken?}. The command runs in the project, with a time limit, in a process group of its own."""
    limit = float(os.environ.get("ATLAS_LOOP_CHECK_S") or CHECK_TIMEOUT)
    try:
        p = subprocess.Popen(command, shell=True, cwd=str(root), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True)
    except OSError as exc:
        return {"exit": None, "text": str(exc), "said": str(exc), "broken": f"the check cannot start: {exc}"}
    try:
        text, _ = p.communicate(timeout=limit)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        p.communicate()
        return {"exit": None, "text": "", "said": "no answer", "broken": f"the check gave no answer in {words(limit)}"}
    text = _ANSI.sub("", text or "").strip()
    said = _summary(text, p.returncode)
    out = {"exit": p.returncode, "text": text[-TAIL:], "said": "passes" if p.returncode == 0 else said}
    if p.returncode in (126, 127):
        out["broken"] = f"the check cannot run: {said}"
    return out


def _git(root, *args) -> str:
    try:
        p = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, errors="replace", timeout=20)
        return p.stdout if p.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def fingerprint(root, check: dict) -> str:
    """The project's files and the check's answer, without its timings: equal means nothing moved."""
    h = hashlib.sha256()
    outside = (":(top)", ":(top,exclude).atlas")
    h.update(_git(root, "rev-parse", "HEAD").encode())
    h.update(_git(root, "diff", "HEAD", "--", *outside).encode())
    top = _git(root, "rev-parse", "--show-toplevel").strip() or str(root)
    for name in _git(root, "ls-files", "-o", "--exclude-standard", "--full-name", "--", *outside).splitlines():
        try:
            st = os.stat(os.path.join(top, name))
            h.update(f"{name}:{st.st_size}:{st.st_mtime_ns}\n".encode())
        except OSError:
            pass
    h.update(f"{check['exit']}\n{_TIMES.sub('', check['text'])}".encode())
    return h.hexdigest()[:16]


def gate_open(root, sid, since: float) -> list:
    """What Atlas's Stop gate still held open at the last stop of this session (mod/ui/sources.ts sentBackOf)."""
    try:
        doc = json.loads((Path(root) / ".atlas" / ".run" / "stop-verdict.json").read_text(encoding="utf-8"))
        v = doc["sessions"][sid]
        if float(v.get("at") or 0) < since:
            return []
        return [str(x) for x in (v.get("open") or (v.get("why") or v.get("letters") if v.get("blocked") else []) or [])]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


# ---- the loop -------------------------------------------------------------------------------------------------------------

def _number(value, name: str, top: int) -> int:
    if not re.fullmatch(r"\d+", str(value)) or not 1 <= int(value) <= top:
        raise LoopError(f"--{name} takes a whole number from 1 to {top}")
    return int(value)


def start(root, sid, spec: dict, now=None, cwd=None) -> dict:
    now = time.time() if now is None else now
    task = " ".join(str(spec.get("task") or "").split())
    if not task:
        raise LoopError(USAGE)
    every = limit = None
    for key in ("every", "for"):
        if spec.get(key):
            secs = duration(str(spec[key]))
            if not secs or (key == "every" and secs < MIN_EVERY):
                raise LoopError(f"--{key} takes a time such as 30s, 5m or 2h" + (f", at least {MIN_EVERY}s" if key == "every" else ""))
            every, limit = (secs, limit) if key == "every" else (every, secs)
    until = str(spec.get("until") or "").strip()
    if not until and not (every and (spec.get("max") or limit)):
        raise LoopError("A loop needs something that proves it is done: --until '<command that exits 0>'"
                        + (", or for a timed loop --max or --for" if every else ""))
    if until:
        import git_guard

        verdict = git_guard.verdict({"tool_name": "Bash", "tool_input": {"command": until}, "cwd": str(cwd or root), "session_id": sid})
        if verdict:
            raise LoopError("The check may only look. " + str(verdict.get("hookSpecificOutput", {}).get("permissionDecisionReason") or "The git rules refuse it."))
    with _file_lock(state_path(root, sid), timeout=10):
        old = load(root, sid)
        if old and old["status"] in LIVE:
            raise LoopError(f"This session already has a loop: {old['task']}. Stop it first.")
        return _save(root, {
            "v": 1, "id": f"L{int(now)}", "session": sid, "cwd": str(cwd or root), "task": task, "until": until or None, "every": every,
            "max": _number(spec.get("max") or (MAX_TIMED if every else MAX_ROUNDS), "max", MAX_LIMIT), "for": limit,
            # a watch that proves nothing may find nothing new for as long as it was given
            "stall": _number(spec.get("stall") or (STALL if not every else STALL_TIMED if until else MAX_LIMIT), "stall", MAX_LIMIT),
            "agent": re.sub(r"^atlas:", "", str(spec.get("agent") or "")) or None, "status": "waiting", "why": None,
            "round": 0, "rounds": [], "started": now, "next_at": now, "runner": None, "rev": 0,
        })


def _prompt(loop: dict, n: int, check: dict | None, held: list) -> str:
    """What the model reads for one round. The check's output is data, fenced as such."""
    out = [f"Atlas loop, round {n} of {loop['max']}.", f"Task: {loop['task']}"]
    if loop["until"]:
        out.append(f"The loop ends when this command exits 0 (Atlas runs it itself after your turn): {loop['until']}")
    if check and held:
        out.append("The command passes now. Atlas's own checks before done are still open: " + "; ".join(held))
    elif check:
        out.append(f"It exits {check['exit']} now. The end of its output:\n```\n{check['text'].replace('```', '')}\n```")
    before = loop["rounds"][-1] if loop["rounds"] else None
    if before and before.get("cut"):
        out.append(f"Round {before['n']} was cut off. See what it already did before you go on, and do not do it again.")
    if loop.get("same"):
        out.append("The last round changed nothing. Take another way than the one before, or say what stands in the way and end with a question.")
    if loop["agent"]:
        out.append(f"Give this round to one atlas:{loop['agent']} worker with a brief of its own that holds the line `WHY: context`, and report what it brought back.")
    out.append("Do what brings the task forward this round, then end your turn. Do not change the check to make it pass. If you need the person, ask them and end the turn: the loop waits.")
    return "\n\n".join(out)


def brief(cwd, sid, line: str) -> str | None:
    """The whole brief of the round whose first line a host sent as the prompt (Claude Code shows a plugin's prompt in full)."""
    loop = load(atlas_paths.project_root(cwd), sid)
    if not loop or loop["status"] != "running" or line.strip() != f"Atlas loop, round {loop['round']} of {loop['max']}: {loop['task']}":
        return None
    return loop.get("prompt")


def _learn(root, loop: dict, check: dict | None = None) -> None:
    """A failing check is kept; once the loop is met, atlas_lessons turns the failures that were fixed into lessons."""
    import atlas_lessons

    d = state_path(root, loop["session"]).parent / loop["id"]
    if check:
        atlas_lessons.note_failure(d, "loop", check["text"])
    elif d.is_dir():
        changed = [ln[3:] for ln in _git(loop["cwd"], "status", "--porcelain").splitlines()]
        atlas_lessons.learn(d, {"workers": [{"name": "loop", "owns": changed}]}, str(root))


def step(root, sid, runner: str, ended: str | None = None, note: str = "", now=None) -> dict:
    """What happens next. Runs the check without holding the lock, so that a stop pressed meanwhile wins."""
    clock = (lambda: time.time()) if now is None else (lambda: now)
    path = state_path(root, sid)
    none = lambda loop: {"loop": loop, "do": "none"}  # noqa: E731
    with _file_lock(path, timeout=10):
        loop = load(root, sid)
        if not loop or loop["status"] not in ("running", "waiting") or loop["runner"] not in (None, runner):
            return none(loop)
        loop["runner"] = runner
        opened = _open_round(loop)
        if opened and ended is None:
            return none(loop)  # its turn still runs
        if opened and ended != "ok":
            why = {"aborted": f"You stopped round {opened['n']}", "asked": "It has a question for you"}.get(str(ended)) or f"Round {opened['n']} failed: {note or 'an error'}"[:200]
            return none(_pause(root, loop, why, clock()))
        if not opened and (loop["next_at"] or 0) > clock():
            return {"loop": loop, "do": "wait", "at": loop["next_at"]}
        loop["checking"] = clock()
        rev = _save(root, loop)["rev"]
    check = run_check(loop["cwd"], loop["until"]) if loop["until"] else None
    mark = fingerprint(loop["cwd"], check or {"exit": 0, "text": ""})
    held = gate_open(root, sid, opened["start"]) if opened else []
    with _file_lock(path, timeout=10):
        fresh = load(root, sid)
        if not fresh or fresh["rev"] != rev:
            return none(fresh)
        loop, at = fresh, clock()
        loop["checking"] = None
        opened = _open_round(loop)
        if opened:
            same = mark == loop.get("mark")
            loop["same"] = (loop.get("same") or 0) + 1 if same else 0
            opened.update(end=at, exit=check["exit"] if check else None, said=("gate: " + held[0])[:120] if held and check and check["exit"] == 0 else check["said"] if check else "done", same=same)
        loop.update(mark=mark, last=check and {"exit": check["exit"], "said": check["said"], "at": at})
        if check and check["exit"] == 0 and not held:
            _learn(root, loop)
            return none(_close(root, loop, "met", "The check passed before any round was needed" if not loop["round"] else f"The check passes after {loop['round']} round{'s' if loop['round'] > 1 else ''}", at))
        if check and check.get("broken"):
            return none(_close(root, loop, "stuck", check["broken"][0].upper() + check["broken"][1:], at))
        if check and check["exit"]:
            _learn(root, loop, check)
        end = ("stuck", f"{loop['same']} rounds in a row changed nothing") if (loop.get("same") or 0) >= loop["stall"] \
            else ("capped", f"All {loop['max']} rounds are used") if loop["round"] >= loop["max"] \
            else ("capped", f"The {words(loop['for'])} given to it are over") if loop["for"] and at - loop["started"] >= loop["for"] else None
        if end:
            passes = "The check passes, but Atlas's own checks before done stayed open. " if check and check["exit"] == 0 else ""
            return none(_close(root, loop, end[0], passes + end[1], at))
        due = loop["rounds"][-1]["start"] + loop["every"] if loop["every"] and loop["rounds"] else at
        if opened and due > at:
            loop.update(status="waiting", next_at=due)
            return {"loop": _save(root, loop), "do": "wait", "at": due}
        n = loop["round"] + 1
        prompt = _prompt(loop, n, check, held)
        loop["rounds"] = [*loop["rounds"], {"n": n, "start": at, "end": None}][-KEEP_ROUNDS:]
        loop.update(status="running", round=n, next_at=None, why=None, prompt=prompt)
        return {"loop": _save(root, loop), "do": "round", "prompt": prompt}


def change(root, sid, verb: str, now=None, why: str = "") -> dict:
    now = time.time() if now is None else now
    with _file_lock(state_path(root, sid), timeout=10):
        loop = load(root, sid)
        if not loop or loop["status"] not in LIVE:
            raise LoopError("There is no loop to " + verb)
        if verb == "stop":
            return _close(root, loop, "stopped", why or "You stopped it", now)
        if verb == "pause":
            return loop if loop["status"] == "paused" else _pause(root, loop, why or "You paused it", now)
        if loop["status"] != "paused":
            raise LoopError("The loop is not paused")
        if loop["for"]:  # the time it was paused does not count
            loop["started"] += now - (loop.get("paused_at") or now)
        loop.update(status="waiting", why=None, next_at=now, same=0, runner=None)  # whoever is there takes it up
        return _save(root, loop)


def reopen(root, sid, runner: str, now=None) -> dict | None:
    """A session was opened. A loop that another process still runs is left alone; one that a dead process left is paused."""
    now = time.time() if now is None else now
    with _file_lock(state_path(root, sid), timeout=10):
        loop = load(root, sid)
        if not loop or loop["status"] not in ("running", "waiting") or loop["runner"] in (None, runner):
            return loop
        opened = _open_round(loop)
        return _pause(root, loop, f"The session ended in round {opened['n']}" if opened else "The session ended", now)


def status_line(loop: dict | None, now=None) -> str:
    now = time.time() if now is None else now
    if not loop:
        return "No loop in this session. " + USAGE
    head = f"{loop['task']}: "
    until = f" until `{loop['until']}` passes" if loop["until"] else ""
    if loop["status"] == "waiting" and (loop["next_at"] or 0) > now:
        state = f"round {loop['round'] + 1} of {loop['max']} in {words(loop['next_at'] - now)}"
    elif loop["status"] in ("waiting", "running"):
        state = f"round {max(1, loop['round'])} of {loop['max']}"
    else:
        state = f"{loop['status']}. {loop['why']}"
    return head + state + until


def say(root, sid, raw: str, cwd=None) -> dict:
    """The words after /atlas-loop, answered in words. `ask` is a prompt for the model when only a task was given."""
    word = raw.strip().lower()
    if word in ("", "status"):
        return {"say": status_line(load(root, sid)), "loop": load(root, sid)}
    if word in VERBS:
        loop = change(root, sid, word)
        return {"say": {"pause": "Loop paused. /atlas-loop resume goes on.", "resume": "The loop goes on.", "stop": "Loop stopped."}[word], "loop": loop}
    spec = parse(raw)
    if not spec["task"]:
        raise LoopError(USAGE)
    if not spec.get("until") and not (spec.get("every") and (spec.get("max") or spec.get("for"))):
        given = "".join(f" --{k} {spec[k]}" for k in ("every", "max", "for", "stall", "agent") if spec.get(k))
        cmd = f'python3 "{os.path.join(HERE, "atlas_rounds.py")}" start --root "{cwd or root}" --session {sid}{given} --until \'<check>\' "<task>"'
        return {"say": "Working out what proves it is done.", "ask": (
            f"Atlas loop, to set up. The person wants this done in a loop: {spec['task']}\n\nWork out the one command that exits 0 only when it is really done "
            f"(the project's own tests or a command that measures it; it may only look, never write). Run it once: it must fail now. Then start the loop with\n\n{cmd}\n\n"
            "and end your turn: Atlas sends the rounds. Do not start on the task yourself. If nothing can measure it, ask what would prove it.")}
    loop = start(root, sid, spec, cwd=cwd)
    return {"say": "Loop started" + (f": it ends when `{loop['until']}` passes, after {loop['max']} rounds at most." if loop["until"] else f": every {words(loop['every'])}, {loop['max']} rounds at most."), "loop": loop}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="atlas_rounds.py", description=__doc__.split("\n\n")[0], epilog=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("verb", choices=("say", "start", "step", "open", "pause", "resume", "stop", "show"))
    ap.add_argument("text", nargs="*")
    for flag in ("--root", "--session", "--runner", "--note", "--why", "--until", "--every", "--max", "--for", "--stall", "--agent"):
        ap.add_argument(flag, dest=flag[2:])
    ap.add_argument("--ended", choices=("ok", "aborted", "error", "asked"))
    a = vars(ap.parse_args(argv))
    cwd = os.path.abspath(a["root"] or os.getcwd())
    root = atlas_paths.project_root(cwd)  # a linked worktree keeps its state in the main one, and is checked where it is
    sid = (a["session"] or next((os.environ[n] for n in SESSION_ENV if os.environ.get(n)), "")).strip()
    text = " ".join(a["text"])
    if not sid:
        print("--session is required", file=sys.stderr)
        return 2
    try:
        verb = a["verb"]
        if verb == "say":
            out = say(root, sid, text, cwd)
        elif verb == "start":
            loop = start(root, sid, {**a, "task": text}, cwd=cwd)
            out = {"say": "Loop started. End your turn: Atlas sends the rounds.", "loop": loop}
        elif verb == "step":
            out = step(root, sid, a["runner"] or "cli", a["ended"], a["note"] or "")
        elif verb == "open":
            out = {"loop": reopen(root, sid, a["runner"] or "cli")}
        elif verb == "show":
            out = {"say": status_line(load(root, sid)), "loop": load(root, sid)}
        else:
            out = {"loop": change(root, sid, verb, why=a["why"] or "")}
    except LoopError as exc:
        print(json.dumps({"error": str(exc)}))
        return 1
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
