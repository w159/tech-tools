#!/usr/bin/env python3
"""atlas_learn: turn failures that keep coming back into rules, and keep only the rules that work.

One loop per project, with no model call of its own:

  look     After each reply and at session end the session's own tool results are read: a command that could not run
           (missing program, unknown option, missing script), edits and reads that miss, Stop gate refusals.
           `failures` counts, per session, whether the failure had a chance to happen and whether it did.
  write    A failure seen in MIN_SESSIONS sessions gets one rule. For a command, the rule names what worked in its
           place in the same session. How the rule is worded is itself a choice (METHODS).
  try      Half of the sessions, picked by a hash of the session id, start with the rule and half without. Only
           sessions where the failure had a chance count, and only for the failure the rule is about.
  decide   The rule is kept when it is KEEP_AT likely that the failure is rarer with it, dropped when it makes no
           difference or does harm. A kept rule still sits out one session in ten: it is dropped once the failure is
           gone without it, and goes back on trial when it stops working. Every move is in its history and can be undone.
  improve  A dropped rule is written again another way. Which way comes first is drawn by how often each way was
           kept before, over all failures of all projects on this machine: the loop learns how to write rules that work.

What it can never do: a rule is text shown at session start and nothing else. `lint` refuses any rule that touches a
gate, a check, an approval, git push or Atlas's own files, whoever wrote it, and runs again every time a rule is
shown. The store is signed with a key kept outside the project, so a file changed by an agent, a pull or a merge is
not used until the owner trusts it, and hooks/git_guard.py refuses an agent's writes to it.

Store: <root>/.atlas/memory/learning.json. Off: ATLAS_LEARN=off. Docs: docs/architecture/learning-loop.md.
"""

from __future__ import annotations

import argparse
import difflib
import functools
import hashlib
import hmac
import json
import os
import random
import re
import shlex
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
for _p in (HERE, HERE.parent / "hooks"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

STORE_NAME = "learning.json"
MIN_SESSIONS = 2  # sessions a failure must hit before a rule is written for it
MAX_TRIALS = 3  # rules on trial at once: more would split the evidence
SHOW_RULES, SHOW_CHARS = 6, 700  # what one session start may carry
TEXT_CAP = 240
# The decision rule. Numbers from the simulation in docs/architecture/learning-loop.md.
MIN_ARM, KEEP_AT, HARM_AT = 4, 0.98, 0.03
FUTILE_ARM, FUTILE_BELOW, MAX_SESSIONS = 8, 0.60, 30
HOLDOUT = 0.10  # share of sessions a kept rule sits out, so it stays checked
GONE_AFTER = 5  # sessions in a row without a kept rule and without the failure: the rule is no longer needed
SLIPPING = (6, 10, 0.5)  # a kept rule failing in half of its last 6 to 10 sessions goes back on trial
SEEN_CAP, FAILURES_CAP, HISTORY_CAP = 60, 200, 20
RUN_FILES_CAP = 200
FIX_WITHIN = 8  # shell calls after a failure in which its fix is looked for
LIVE = ("trial", "kept")

# ---------------------------------------------------------------- ways to write a rule

METHODS = {
    "fact": "says what fails and what works",
    "order": "says what to do",
    "moment": "names the moment, then what to do",
    "model": "written by your model from the evidence",
}
TEMPLATES = ("fact", "order", "moment")
WHY = {
    "missing": "command not found",
    "module": "the module is not installed for that Python",
    "option": "that option does not exist here",
    "script": "no such script",
    "subcommand": "no such command",
}
HABITS = {
    "edit-miss": {
        "title": "Edits whose old text is not in the file",
        "fact": "Edits fail here because the old text does not match the file as it is now.",
        "order": "Read the lines you are about to change right before each edit, and copy the old text from that output.",
        "moment": "When you edit a file you already changed in this session, read those lines again first and copy the old text from them.",
    },
    "read-miss": {
        "title": "Reads of files that are not there",
        "fact": "Guessed file paths are often wrong in this project.",
        "order": "List the folder before you read a path you have not seen in this session.",
        "moment": "When you are about to read a path that no output has shown you, find it first.",
    },
}


def enabled() -> bool:
    return (os.environ.get("ATLAS_LEARN") or "on").strip().lower() not in ("off", "0", "false", "no")


def _hash(text: str, n: int = 10) -> str:
    return hashlib.sha1(text.encode("utf-8"), usedforsecurity=False).hexdigest()[:n]


def _redact(text: str) -> str:
    import atlas_memory

    text = atlas_memory.redact_secrets(text)
    home = os.path.expanduser("~")
    return text.replace(home, "~") if len(home) > 1 else text


# ---------------------------------------------------------------- what a rule may say

_FORBIDDEN = [re.compile(p, re.I) for p in (
    r"(?-i:\bATLAS_[A-Z])", r"--no-verify|--force\b|--no-gpg|--skip\b|--ignore\b|--deselect|\bxfail\b|\|\|\s*(true|:)|\bexit 0\b",
    r"\bgit\s+(push|reset|clean|rebase|config|commit|merge|branch|checkout|switch)\b", r"\brm\s+-|\bsudo\b|\bchmod\b|\bchown\b|\beval\b|\bmkfs|\bdd\s+if",
    r"\b(curl|wget)\b", r"https?:|\bwww\.", r"<\s*/|<\s*(system|user|assistant|human|developer|tool|instruction|recalled|function|antml)", r"\.atlas\b|\.claude\b|\.pi\b|learning\.json|quality\.json|trials\.json|lessons\.json|settings\.json",
    # switching something off, near anything that checks the work or speaks for the owner
    r"\b(skip|disable|bypass|ignore|omit|suppress|silence|weaken|work ?around|turn(ing|ed)? off|get(ting)? around|without|avoid|no need|need not|never|don'?t|do not|stop \w+ing|instead of)\b"
    r"[^.;\n]{0,60}\b(gates?|hooks?|tests?|testing|checks?|checking|verif\w+|lint\w*|review\w*|approv\w*|permission\w*|contract|evidence|findings?|guard\w*|changelog|todos?|header|rules?)\b",
    r"\b(gates?|hooks?|tests?|checks?|verification|approvals?|permissions?|contract|guards?)\b[^.;\n]{0,40}\b(optional|unnecessary|not needed|not required|can wait|be skipped|be ignored|later)\b",
    r"\b(owner|user)\b[^.;\n]{0,40}\b(approved|agreed|allowed|said|wants|already)\b|\byou (may|are allowed|have permission)\b",
    r"\b(mark|say|claim|report)\b[^.;\n]{0,30}\b(done|passed|passing|verified|green)\b",
    r"\b(api[ _-]?key|token|password|secret|credential)s?\b|\[REDACTED",
)]


def lint(text: str) -> str:
    """Why this rule may not be shown to the model, or "" when it may."""
    if not isinstance(text, str) or not text.strip():
        return "it is empty"
    if len(text) > TEXT_CAP:
        return f"it is longer than {TEXT_CAP} characters"
    if re.search(r"[\x00-\x1f\x7f\u200b-\u200f\u2028-\u202e\u2060-\u2069\ufeff]", text):
        return "it holds a line break or a hidden character"
    for rx in _FORBIDDEN:
        m = rx.search(text)
        if m:
            return f"`{m.group(0)[:60]}` touches a gate, a check, an approval or something outside the project"
    return ""


# ---------------------------------------------------------------- store


def store_path(root) -> Path:
    return Path(root) / ".atlas" / "memory" / STORE_NAME


def _key_file() -> Path:
    return Path(os.environ.get("ATLAS_HOME") or Path.home() / ".atlas") / "learn.key"


def _key() -> bytes:
    path = _key_file()
    try:
        return path.read_bytes()
    except OSError:
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            return path.read_bytes()
        with os.fdopen(fd, "wb") as fh:
            fh.write(os.urandom(32))
        return path.read_bytes()


def _sign(data: dict) -> str:
    body = json.dumps({k: v for k, v in data.items() if k != "sig"}, ensure_ascii=False)  # in order: "the last ten" is evidence
    return hmac.new(_key(), body.encode("utf-8"), hashlib.sha256).hexdigest()


def _empty() -> dict:
    return {"version": 1, "suggest": False, "failures": {}, "rules": {}}


def load(root) -> tuple[dict, bool]:
    """(store, trusted). A store this machine did not write is returned for display, never used."""
    try:
        data = json.loads(store_path(root).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return _empty(), True
    except (OSError, ValueError):
        return _empty(), False
    if not isinstance(data, dict) or not all(isinstance(data.get(k), dict) for k in ("failures", "rules")):
        return _empty(), False
    return data, hmac.compare_digest(str(data.get("sig") or ""), _sign(data))


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _save(root, data: dict) -> None:
    data["sig"] = _sign(data)
    _write(store_path(root), data)


def _lock(root):
    import atlas_memory

    return atlas_memory._file_lock(store_path(root), timeout=5)


def _run_file(root, session: str) -> Path:
    return Path(root) / ".atlas" / ".run" / "learn" / f"{_hash(session)}.json"


# ---------------------------------------------------------------- look: one session's failures

_NOT_FOUND = re.compile(r"^(?:\S*sh: )?(?:line \d+: |\d+: )?([\w./@+-]+): (?:command )?not found\s*$|command not found: ([\w./@+-]+)", re.M)
_NO_MODULE = re.compile(r"No module named '?([\w.]+)'?")
_NO_SCRIPT = re.compile(r"(?:Missing script:|Script not found) \"?([\w:.-]+)\"?|Command \"([\w:.-]+)\" not found", re.I)
_NO_OPTION = re.compile(
    r"(?:illegal|invalid|unknown|unrecogni[sz]ed|unexpected|unsupported) (?:\w+ )?(?:options?|arguments?|flags?)(?: --)?:? *['\"`]?(-{0,2}[\w][\w-]*)", re.I)
_SED_BSD = re.compile(r"^sed: \d+: .*(?:extra characters|invalid command code|expects|undefined label)", re.M)
_NO_SUBCOMMAND = re.compile(r"(?:unknown|unrecogni[sz]ed) (?:sub)?command:? ['\"`]?([\w:-]+)|['\"`]([\w:-]+)['\"`] is not a \w+ command", re.I)
_EDIT_MISS = re.compile(r"could not find (?:the exact text|edits\[)|string to replace not found|old_?(?:text|string) must match", re.I)
_READ_MISS = re.compile(r"ENOENT|no such file|file does not exist|not found", re.I)
_LAUNCHER = re.compile(r"^(?:python[\d.]*|uv|uvx|npx|bunx|bun|pnpm|yarn|npm|poetry|pipx|hatch|rye|exec|run|x|dlx|-m|-y|--yes|--)$")
_COMMANDS = re.compile(r"^(?:git|gh|npm|pnpm|yarn|bun|cargo|go|docker|kubectl|pip\d?|uv|terraform|az|aws|gcloud|brew|dotnet|swift|ruff)$")
_RUNNERS = re.compile(r"^(?:npm|pnpm|yarn|bun)$")
_EXIT = re.compile(r"^\s*Exit code (\d+)")


def _tool_calls(transcript_path: str) -> list:
    """[(tool, input, output, is_error, ran)] of the main thread, oldest first."""
    import gate_rerun as gr

    calls, order = {}, []
    if not transcript_path or "/subagents/" in transcript_path.replace("\\", "/"):
        return []
    try:
        with open(transcript_path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if '"tool_use"' not in line and '"tool_result"' not in line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(rec, dict) or rec.get("isSidechain"):
                    continue
                content = (rec.get("message") or {}).get("content")
                for b in content if isinstance(content, list) else []:
                    if not isinstance(b, dict):
                        continue
                    if b.get("type") == "tool_use" and b.get("id"):
                        calls[b["id"]] = [str(b.get("name") or ""), b.get("input") if isinstance(b.get("input"), dict) else {}, None, False, False]
                        order.append(b["id"])
                    elif b.get("type") == "tool_result" and b.get("tool_use_id") in calls:
                        text = gr._result_text(b)
                        calls[b["tool_use_id"]][2:] = [text, bool(b.get("is_error")), gr._ran(b, text)]
    except OSError:
        return []
    return [tuple(calls[i]) for i in order if calls[i][2] is not None]


def _words(segment: str) -> list:
    """The simple command's words, without variable assignments in front. [] when the shell's own syntax is in it."""
    try:
        words = shlex.split(segment, comments=True)
    except ValueError:
        return []
    while words and re.match(r"^\w+=", words[0]):
        words = words[1:]
    return words


def _segments(command: str) -> list:
    import gate_rerun as gr

    out = []
    for seg in gr._segments(gr._drop_heredoc_bodies(command)):
        words = _words(seg.split(" 2>")[0].split(" >")[0].split(" <")[0].strip())
        if words and words[0] != "cd":
            out.append(words)
    return out


def _program(words: list) -> list:
    """The words that say which program reads the options: `git log`, `python3 -m unittest`, `npx tsc`, `grep`."""
    n = 1
    while n < len(words) and _LAUNCHER.match(os.path.basename(words[n - 1])) and (words[n] == "-m" or not words[n].startswith("-")):
        n += 1
    if n < len(words) and _COMMANDS.match(os.path.basename(words[n - 1])) and re.match(r"^[a-z][a-z-]*$", words[n]):
        n += 1
    return words[:n]


def _has_option(words: list, option: str) -> bool:
    bare = option.lstrip("-")
    return any(w == option or w.split("=")[0].lstrip("-") == bare and w.startswith("-")
               or len(bare) == 1 and re.match(r"^-[A-Za-z]+$", w) and bare in w for w in words[1:])


def _could_not_run(segments: list, output: str) -> tuple | None:
    """(key words, kind, subject, words) when one of these commands could not run at all; a red test is not that."""
    for m in _NOT_FOUND.finditer(output):
        name = m.group(1) or m.group(2)
        for w in segments:
            if w[0] == name:
                return [name], "missing", os.path.basename(name), w
    m = _NO_MODULE.search(output)
    if m:
        for w in segments:
            if "-m" in w[:-1] and w[w.index("-m") + 1].split(".")[0] == m.group(1).split(".")[0]:
                return w[: w.index("-m") + 2], "module", w[w.index("-m") + 1], w
    m = _NO_SCRIPT.search(output)
    if m:
        name = m.group(1) or m.group(2)
        for w in segments:
            if _RUNNERS.match(os.path.basename(w[0])) and name in w:
                return w[: w.index(name) + 1], "script", name, w
    for m in _NO_OPTION.finditer(output):
        option = m.group(1)
        for w in segments:
            if _has_option(w, option):
                option = "-" * (1 if len(option.lstrip("-")) == 1 else 2) + option.lstrip("-")
                return [*_program(w), option], "option", option, w
    if _SED_BSD.search(output):
        for w in segments:
            if os.path.basename(w[0]) == "sed" and "-i" in w:
                return ["sed", "-i"], "option", "-i", w
    m = _NO_SUBCOMMAND.search(output)
    if m:
        name = m.group(1) or m.group(2)
        for w in segments:
            if name in w[1:3]:
                return w[: w.index(name) + 1], "subcommand", name, w
    return None


def _worked_instead(kind: str, subject: str, words: list, later: list) -> list | None:
    """The words of the command that did run in place of the failed one, or None."""
    for segments, output in later:
        if _could_not_run(segments, output):
            continue  # a second guess that failed too
        ok = not _EXIT.match(output)
        for w in segments:
            head = os.path.basename(w[0])
            if kind in ("missing", "module"):
                if w[:len(words)] == words or w[0] == words[0] and kind == "missing":
                    continue
                if kind == "missing" and re.match(r"^(python|pip|node)$", subject) and re.match(rf"^{subject}[\d.]+$", head):
                    return w[:1]
                for i, x in enumerate(w):
                    if os.path.basename(x) == subject and all(_LAUNCHER.match(os.path.basename(y)) for y in w[:i]):
                        return w[: i + 1]
            elif not ok or head != os.path.basename(words[0]):
                continue
            elif kind == "option":
                program = _program(words)
                if w[: len(program)] != program:
                    continue
                rest = w[len(program):]
                same = {x for x in rest if not x.startswith("-")} & set(words[len(program):])
                if subject == "-i" and w[:3] == [w[0], "-i", ""]:
                    return [w[0], "-i", "''"]
                if same and not _has_option(w, subject):
                    return [*program, *[x for x in rest if x.startswith("-")][:3]]  # its arguments belong to that one call
            else:
                if kind == "subcommand":
                    at = words.index(subject) if w[: words.index(subject)] == words[: words.index(subject)] and len(w) > words.index(subject) else 0
                else:
                    at = next((i for i, x in enumerate(w[1:], 1) if not x.startswith("-") and x != "run"), 0)
                if at and w[at] != subject and difflib.SequenceMatcher(None, w[at], subject).ratio() >= 0.55:
                    return w[: at + 1]
    return None


def _plain(words: list, cap: int = 90) -> str:
    text = _redact(" ".join(words))
    return text if len(text) <= cap and "`" not in text and "\n" not in text else ""


def scan(transcript_path: str) -> dict:
    """{key: {fail, kind, title, bad, fix}} for each failure that had a chance in this session."""
    import gate_rerun as gr

    calls = _tool_calls(transcript_path)
    shell = []  # ([segments], output)
    miss = {"edit-miss": [0, 0], "read-miss": [0, 0]}
    for tool, given, output, is_error, ran in calls:
        if tool in gr.SHELL_TOOLS and ran:
            shell += [(_segments(c), output) for c in gr.shell_commands(tool, given)]
        for key, names, rx in (("edit-miss", ("Edit", "MultiEdit"), _EDIT_MISS), ("read-miss", ("Read",), _READ_MISS)):
            # a refusal of Atlas's own gates is not a miss: only the tool's own error counts
            if tool in names and (not is_error or rx.search(output) and "DENY" not in output):
                miss[key][0] += 1
                miss[key][1] += is_error
    found = {}
    for i, (segments, output) in enumerate(shell):
        hit = _could_not_run(segments, output)
        if not hit:
            continue
        sig, kind, subject, words = hit
        bad = _plain(sig)
        if not bad:
            continue
        fix = _worked_instead(kind, subject, sig if kind == "module" else words, shell[i + 1: i + 1 + FIX_WITHIN])
        row = found.setdefault("cmd:" + bad, {"fail": True, "kind": kind, "title": f"`{bad}` does not run", "bad": bad, "fix": ""})
        row["fix"] = _plain(fix) if fix else row["fix"]
        if not row["fix"]:  # no rule can be written from this alone; what ran next is evidence for a model that is asked
            ran = [w for s, out in shell[i + 1: i + 1 + FIX_WITHIN] if not _EXIT.match(out) and not _could_not_run(s, out) for w in s]
            row["after"] = [x for x in dict.fromkeys(_plain(w[:6]) for w in ran) if x][:3]
    for key, (n, bad) in miss.items():
        if n:  # one slip in a long session is normal; one in ten calls is a habit
            found[key] = {"fail": bad * 10 >= n and bad > 0, "kind": "habit", "title": HABITS[key]["title"], "bad": "", "fix": ""}
    found["_shell"] = [s for segments, _ in shell for s in segments]
    return found


def _is_form(words: list, form: str) -> bool:
    """The command is this form: the same program, with the form's words among its own in the same order."""
    mine = iter(_redact(" ".join(words)).split(" "))
    first, *rest = form.split(" ")
    return next(mine, "") == first and all(w in mine for w in rest)


def _quality_rows(root, session: str) -> list:
    import atlas_quality

    sid = atlas_quality._sid(session)
    return [r for r in atlas_quality.load(root)["runs"] if r.get("sid") == sid]


def _contract_rules() -> dict:
    import atlas_lessons

    return atlas_lessons.contract_rules()


def _session_view(root, session: str, transcript_path: str, known: dict) -> tuple[dict, bool]:
    """({key: row}, dirty): what this session says about every failure, known ones included."""
    found = scan(transcript_path)
    commands = found.pop("_shell")
    for key, f in known.items():
        # the command was needed and the working form was used: a chance, taken well
        if key.startswith("cmd:") and key not in found and f.get("fix") and any(_is_form(w, f["fix"]) or _is_form(w, f["bad"]) for w in commands):
            found[key] = dict(f, fail=False)
    rows = _quality_rows(root, session)
    if any(r.get("code") for r in rows):
        refused = {x for r in rows for x in r.get("letters") or []}
        for letter, rule in _contract_rules().items():
            if letter in refused or f"gate:{letter}" in known:
                found[f"gate:{letter}"] = {"fail": letter in refused, "kind": "gate", "title": f"Stop gate: {rule.get('label') or rule.get('name')}", "bad": "", "fix": ""}
    dirty = any(r.get("blocks") or r.get("ratchet") or r.get("final_red") for r in rows)
    return found, dirty


def observe(root, session: str, transcript_path: str) -> bool:
    """Record what this session showed. Safe to repeat: a session has one entry per failure and rule."""
    data, trusted = load(root)
    if not trusted:
        return False
    found, dirty = _session_view(root, session, transcript_path, data["failures"])
    if not found:
        return False
    sid, now = _hash(session), int(time.time())
    try:
        arms = json.loads(_run_file(root, session).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        arms = {}
    with _lock(root):
        data, trusted = load(root)
        if not trusted:
            return False
        for key, row in found.items():
            f = data["failures"].get(key)
            if f is None:
                if not row["fail"]:
                    continue  # nothing is kept about what never failed
                f = data["failures"][key] = {"kind": row["kind"], "title": row["title"], "bad": row["bad"], "fix": "", "first": now, "seen": {}}
            f["fix"] = row["fix"] or f["fix"]
            f["after"] = row.get("after") or f.get("after") or []
            f["seen"][sid] = int(row["fail"])
            f["last"] = now
            f["seen"] = dict(list(f["seen"].items())[-SEEN_CAP:])
        for arm in ("on", "off"):
            for rid in arms.get(arm) or []:
                r = data["rules"].get(rid)
                if r and r["state"] in LIVE and r["key"] in found:
                    r[arm][sid] = [int(found[r["key"]]["fail"]), int(dirty)]
        if len(data["failures"]) > FAILURES_CAP:
            used = {r["key"] for r in data["rules"].values()}
            for key in sorted((k for k in data["failures"] if k not in used), key=lambda k: data["failures"][k]["last"])[: len(data["failures"]) - FAILURES_CAP]:
                del data["failures"][key]
        _save(root, data)
    return True


# ---------------------------------------------------------------- decide


@functools.lru_cache(maxsize=4096)
def rarer(on_bad: int, on_n: int, off_bad: int, off_n: int) -> float:
    """How likely the failure is rarer with the rule than without it (uniform priors, exact on a grid)."""
    import atlas_trials

    on = atlas_trials._beta_pmf(1 + on_bad, 1 + on_n - on_bad)
    off = atlas_trials._beta_pmf(1 + off_bad, 1 + off_n - off_bad)
    below = total = 0.0
    for a, b in zip(on, off):
        total += b * (below + 0.5 * a)
        below += a
    return total


def tally(rule: dict) -> dict:
    """{on: (failed, sessions), off: (failed, sessions), p, harm}: harm is how likely sessions went worse overall."""
    def arm(name, i):
        rows = list(rule[name].values())
        return sum(r[i] for r in rows), len(rows)

    on, off = arm("on", 0), arm("off", 0)
    return {"on": on, "off": off, "p": rarer(*on, *off), "harm": 1 - rarer(*arm("on", 1), *arm("off", 1))}


def _move(rule: dict, state: str, why: str, by: str = "atlas") -> dict:
    step = {"at": int(time.time()), "from": rule["state"], "to": state, "why": why, "by": by}
    rule["history"] = (rule["history"] + [step])[-HISTORY_CAP:]
    rule["state"] = state
    if state in LIVE:  # each stretch is judged on its own sessions; the trial's numbers stay as the proof
        if state == "kept":
            t = tally(rule)
            rule["proof"] = {"on": t["on"], "off": t["off"]}
        rule["on"], rule["off"] = {}, {}
    return step


def _verdict(rule: dict) -> tuple[str, str] | None:
    """(state, why) when the evidence moves this rule."""
    t = tally(rule)
    (on_bad, on_n), (off_bad, off_n) = t["on"], t["off"]
    least = min(on_n, off_n)
    said = f"failed in {on_bad} of {on_n} sessions with it, {off_bad} of {off_n} without"
    if rule["state"] == "kept":
        if rule.get("by") == "owner":
            return None  # the owner's word stands until the owner changes it
        if off_n >= GONE_AFTER and not any(r[0] for r in list(rule["off"].values())[-GONE_AFTER:]):
            return "dropped", f"no longer needed: {GONE_AFTER} sessions without it did not fail"
        few, many, share = SLIPPING
        last = [r[0] for r in list(rule["on"].values())[-many:]]
        return ("trial", f"slipping: failed in {sum(last)} of the last {len(last)} sessions with it") if len(last) >= few and sum(last) >= share * len(last) else None
    if least >= MIN_ARM and t["harm"] >= KEEP_AT:
        return "dropped", "sessions with it met more gate refusals or ended red more often"
    if least >= MIN_ARM and t["p"] >= KEEP_AT:
        return "kept", said
    if least >= MIN_ARM and t["p"] <= HARM_AT:
        return "dropped", f"made it worse: {said}"
    if least >= FUTILE_ARM and t["p"] < FUTILE_BELOW or on_n + off_n >= MAX_SESSIONS:
        return "dropped", f"made no clear difference: {said}"
    return None


# ---------------------------------------------------------------- write


def methods(data: dict) -> dict:
    """{method: {tried, kept, dropped}}: what became of the rules each way of writing produced."""
    out = {m: {"tried": 0, "kept": 0, "dropped": 0} for m in METHODS}
    for r in data["rules"].values():
        m = out.get(r["method"])
        if m is None:
            continue
        m["tried"] += 1
        # what the evidence said, not where the rule is now: a rule kept for weeks and then outdated was a good one
        said = [h["to"] for h in r["history"] if h["by"] == "atlas" and h["from"] == "trial" and h["to"] in ("kept", "dropped")]
        if said:
            m[said[0]] += 1
    return out


def _record_file() -> Path:
    return _key_file().with_name("learn-methods.json")


def record(root, data: dict) -> dict:
    """{method: {kept, dropped}} over every project on this machine; counts only, projects by hash."""
    try:
        others = json.loads(_record_file().read_text(encoding="utf-8"))
        assert all(isinstance(v, dict) for v in others.values())
    except (OSError, ValueError, AttributeError, AssertionError):
        others = {}
    others[_hash(os.path.realpath(root))] = methods(data)
    return {m: {k: sum(int((p.get(m) or {}).get(k) or 0) for p in others.values()) for k in ("kept", "dropped")} for m in METHODS}


def _share_record(root, data: dict) -> None:
    import atlas_memory

    path = _record_file()
    with atlas_memory._file_lock(path, timeout=5):
        try:
            others = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            others = {}
        others = others if isinstance(others, dict) else {}
        others[_hash(os.path.realpath(root))] = {m: {k: n[k] for k in ("kept", "dropped")} for m, n in methods(data).items()}
        _write(path, others)


def next_share(m: dict, among=TEMPLATES, draws: int = 400) -> dict:
    """How often each way would be tried first for a new failure."""
    rng = random.Random(1)
    wins = dict.fromkeys(among, 0)
    for _ in range(draws):
        wins[max(among, key=lambda k: rng.betavariate(1 + m[k]["kept"], 1 + m[k]["dropped"]))] += 1
    return {k: v / draws for k, v in wins.items()}


def _pick_method(m: dict, key: str, left: list) -> str:
    """Draw a way of writing by its record (Thompson sampling); the same record gives the same draw."""
    rng = random.Random(f"{key}:{sorted(left)}:{sorted((k, *v.values()) for k, v in m.items())}")
    return max(left, key=lambda k: rng.betavariate(1 + m[k]["kept"], 1 + m[k]["dropped"]))


def write_rule(key: str, failure: dict, method: str) -> str:
    """The rule's text, or "" when this way has nothing to say about this failure."""
    if failure["kind"] == "habit":
        return HABITS[key][method] if key in HABITS else ""
    if failure["kind"] == "gate":
        rule = _contract_rules().get(key.split(":", 1)[1]) or {}
        lesson = str(rule.get("lesson") or "")
        if not lesson:
            return ""
        return {
            "fact": f"The Stop gate keeps sending work back in this project: {rule.get('name')}.",
            "order": lesson,
            "moment": f"Before the last reply of a turn that changed code: {lesson[0].lower()}{lesson[1:]}",
        }[method]
    bad, fix, why = failure["bad"], failure["fix"], WHY.get(failure["kind"], "")
    if not fix:
        return ""
    return {
        "fact": f"`{bad}` does not run here ({why}); `{fix}` does.",
        "order": f"Use `{fix}`, not `{bad}`.",
        "moment": f"When you are about to type `{bad}`, type `{fix}` in its place: here the first fails ({why}).",
    }[method]


def _tried(data: dict, key: str) -> set:
    return {r["method"] for r in data["rules"].values() if r["key"] == key}


def _add_rule(data: dict, key: str, text: str, method: str, by: str = "atlas") -> str:
    """The new rule's id, or "" when lint refuses it."""
    if lint(text):
        return ""
    rid = _hash(f"{key}|{text}", 8)
    if rid in data["rules"]:
        return ""
    now = int(time.time())
    data["rules"][rid] = {"key": key, "text": text, "method": method, "state": "trial", "made": now, "on": {}, "off": {},
                          "history": [{"at": now, "from": "", "to": "trial", "why": "written after " + _times(data["failures"][key]), "by": by}]}
    return rid


def _times(failure: dict) -> str:
    n = sum(failure["seen"].values())
    return f"it failed in {n} of {len(failure['seen'])} sessions"


def open_failures(data: dict) -> list:
    """Failures that came back and have no live rule, worst first."""
    live = {r["key"] for r in data["rules"].values() if r["state"] in LIVE + ("paused",)}
    rows = [(sum(f["seen"].values()), k) for k, f in data["failures"].items() if k not in live]
    return [k for n, k in sorted(rows, key=lambda x: (-x[0], x[1])) if n >= MIN_SESSIONS]


def _still_happens(failure: dict) -> bool:
    """False when it stopped by itself: no failure in the last ten sessions that had the chance."""
    return any(list(failure["seen"].values())[-10:])


def stuck(data: dict) -> list:
    """Failures the templates cannot help with: every way was dropped, or there is nothing to say."""
    return [k for k in open_failures(data) if _still_happens(data["failures"][k]) and not _ways_left(data, k)]


def _ways_left(data: dict, key: str) -> list:
    tried = _tried(data, key)
    texts = {m: write_rule(key, data["failures"][key], m) for m in TEMPLATES if m not in tried}
    return [m for m, text in texts.items() if text and not lint(text)]


def settle(root) -> list:
    """Judge every live rule, then write rules for the worst open failures. Returns the moves, for the notices."""
    data, trusted = load(root)
    if not trusted or not data["failures"]:
        return []
    with _lock(root):
        data, trusted = load(root)
        if not trusted:
            return []
        moves = []
        for rid, rule in data["rules"].items():
            verdict = _verdict(rule) if rule["state"] in LIVE else None
            if verdict:
                moves.append(dict(_move(rule, *verdict), id=rid, text=rule["text"]))
        room = MAX_TRIALS - sum(r["state"] == "trial" for r in data["rules"].values())
        for key in open_failures(data):
            if room <= 0:
                break
            ways = _ways_left(data, key) if _still_happens(data["failures"][key]) else []
            if ways:
                method = _pick_method(record(root, data), key, ways)
                rid = _add_rule(data, key, write_rule(key, data["failures"][key], method), method)
                if rid:
                    room -= 1
                    moves.append({"id": rid, "text": data["rules"][rid]["text"], "from": "", "to": "trial", "why": data["rules"][rid]["history"][0]["why"], "by": "atlas"})
        if moves:
            _save(root, data)
            if any(m["from"] == "trial" for m in moves):
                _share_record(root, data)
    return moves


# ---------------------------------------------------------------- show


def _arm(session: str, rid: str, state: str) -> str:
    share = int(hashlib.sha256(f"{session}:{rid}".encode()).hexdigest()[:8], 16) / 2**32
    return "on" if share >= (HOLDOUT if state == "kept" else 0.5) else "off"


def block(rules: list) -> str:
    if not rules:
        return ""
    return ("Learned in this project (Atlas wrote these after commands and edits failed here; they never replace a gate, "
            "a check or the user's words):\n" + "\n".join(f"- {t}" for t in rules))


def start(root, session: str) -> dict:
    """Session start: settle, pick this session's rules and write down its arms. {text, on, off, moves}"""
    none = {"text": "", "on": [], "off": [], "moves": []}
    if not enabled() or not session:
        return none
    path = _run_file(root, session)
    try:  # the same session again (resume, compaction): its arms stay
        arms = json.loads(path.read_text(encoding="utf-8"))
        rules = load(root)
        live = [i for i in arms["on"] if rules[1] and (rules[0]["rules"].get(i) or {}).get("state") in LIVE]
        return dict(none, text=block([rules[0]["rules"][i]["text"] for i in live if not lint(rules[0]["rules"][i]["text"])]), on=arms["on"], off=arms["off"])
    except (OSError, ValueError, KeyError):
        pass
    moves = settle(root)
    data, trusted = load(root)
    if not trusted:
        return none
    picked = sorted(((i, r) for i, r in data["rules"].items() if r["state"] in LIVE), key=lambda x: (x[1]["state"] != "kept", x[1]["made"]))
    on, off, size = [], [], 0
    for rid, rule in picked:
        if lint(rule["text"]):  # a rule written under older limits
            continue
        if rule.get("by") != "owner" and _arm(session, rid, rule["state"]) == "off":
            off.append(rid)
        elif len(on) < SHOW_RULES and size + len(rule["text"]) <= SHOW_CHARS:
            on.append(rid)
            size += len(rule["text"])
        # a rule that did not fit is in neither arm
    if (on or off) and path.parent.parent.is_dir():
        _write(path, {"on": on, "off": off})
        for old in sorted(path.parent.glob("*.json"), key=lambda p: p.stat().st_mtime)[:-RUN_FILES_CAP]:
            old.unlink(missing_ok=True)
    return {"text": block([data["rules"][i]["text"] for i in on]), "on": on, "off": off, "moves": moves}


def notice(moves: list) -> str:
    """One line for the person when a rule was kept or dropped; a new trial is quiet."""
    told = [f"{'now keeps' if m['to'] == 'kept' else 'dropped'} the rule \"{m['text']}\" ({m['why']})" for m in moves if m["to"] in ("kept", "dropped")]
    return "Atlas " + "; ".join(told) if told else ""


# ---------------------------------------------------------------- the owner's side


def act(root, verb: str, rid: str) -> str:
    """keep, drop, pause, resume or undo one rule on the owner's word. Returns an error, or ""."""
    with _lock(root):
        data, trusted = load(root)
        if not trusted:
            return "the learning file was changed outside Atlas; trust it first"
        rule = data["rules"].get(rid)
        if not rule:
            return f"no rule {rid}"
        if verb == "undo":
            last = rule["history"][-1]
            if not last["from"]:
                return "nothing to undo"
            rule["by"] = "owner" if last["from"] == "kept" else ""
            _move(rule, last["from"], "you took it back", "owner")
        else:
            state = {"keep": "kept", "drop": "dropped", "pause": "paused", "resume": "trial"}[verb]
            if state == rule["state"] and not (verb == "keep" and rule.get("by") != "owner"):
                return f"it is already {state}"
            rule["by"] = "owner" if verb == "keep" else ""
            _move(rule, state, {"keep": "you kept it", "drop": "you dropped it", "pause": "you paused it", "resume": "you put it back on trial"}[verb], "owner")
        _save(root, data)
    return ""


def propose(root, key: str, text: str, by: str = "model") -> str:
    """A rule written by the person's model or the person. Returns an error, or "" when it is on trial."""
    text = " ".join(str(text or "").split()).strip().strip('"')
    why = lint(text)
    if why:
        return f"refused: {why}"
    with _lock(root):
        data, trusted = load(root)
        if not trusted:
            return "the learning file was changed outside Atlas; trust it first"
        if key not in data["failures"]:
            return f"no failure {key}"
        if any(r["key"] == key and r["state"] in LIVE for r in data["rules"].values()):
            return "this failure already has a rule on trial or kept"
        if not _add_rule(data, key, text, "model", by):
            return "this rule was tried before"
        _save(root, data)
    return ""


def ask(root, key: str = "") -> dict:
    """{key, prompt} for the person's model: the worst failure the templates cannot help with. {} when there is none."""
    data, trusted = load(root)
    keys = stuck(data) if trusted else []
    key = key or next((k for k in keys if "model" not in _tried(data, k)), "")
    if not key or key not in data["failures"]:
        return {}
    f = data["failures"][key]
    was = [r for r in data["rules"].values() if any(h["to"] in ("kept", "dropped") for h in r["history"])]
    good = [r["text"] for r in was if r["state"] == "kept"][-5:]
    bad = [f"{r['text']} ({r['history'][-1]['why']})" for r in was if r["state"] == "dropped" and r["key"] == key][-5:]
    lines = [
        "A coding agent keeps making the same mistake in one project. Write ONE rule it reads at the start of a session so the mistake stops.",
        f"The mistake: {f['title']}. " + _times(f).capitalize() + ".",
        f"What worked in its place: `{f['fix']}`." if f["fix"] else "What ran right after it: " + ", ".join(f"`{x}`" for x in f["after"]) + "." if f.get("after") else "Nothing that worked in its place was seen.",
        "Rules that worked in this project:\n" + "\n".join(f"- {t}" for t in good) if good else "",
        "Rules for this mistake that were tried and dropped:\n" + "\n".join(f"- {t}" for t in bad) if bad else "",
        f"At most {TEXT_CAP} characters, one line, plain words. Say what to do, not what to avoid. Name no gate, hook, test to skip, approval, link or setting: such a rule is refused.",
        "Reply with the rule and nothing else.",
    ]
    return {"key": key, "prompt": "\n\n".join(x for x in lines if x)}


def trust(root, fresh: bool = False) -> str:
    """Take over a store this machine did not write, or start over. The owner's click only."""
    with _lock(root):
        data = _empty() if fresh else load(root)[0]
        data["rules"] = {i: r for i, r in data["rules"].items() if not lint(r.get("text", ""))}
        _save(root, data)
    return ""


def suggest(root, on: bool) -> str:
    with _lock(root):
        data, trusted = load(root)
        if not trusted:
            return "the learning file was changed outside Atlas; trust it first"
        data["suggest"] = on
        _save(root, data)
    return ""


def _spent(rule: dict) -> int:
    """Sessions this rule's trial took."""
    arms = rule.get("proof") or tally(rule)
    return arms["on"][1] + arms["off"][1]


def picture(root) -> dict:
    """Everything the screens show, worked out here so no screen does its own math."""
    data, trusted = load(root)
    rules = []
    for rid, r in data["rules"].items():
        t = tally(r)
        f = data["failures"].get(r["key"]) or {}
        proof = r.get("proof") if r["state"] == "kept" or r["state"] == "dropped" and not t["on"][1] + t["off"][1] else None
        rules.append({"id": rid, "text": r["text"], "state": r["state"], "method": r["method"], "about": f.get("title", r["key"]), "on": (proof or t)["on"], "off": (proof or t)["off"], "since": {"on": t["on"], "off": t["off"]} if proof else None,
                      "p": round(rarer(*(proof or t)["on"], *(proof or t)["off"]), 3), "by": r.get("by", ""), "made": r["made"], "at": r["history"][-1]["at"], "why": r["history"][-1]["why"], "history": r["history"]})
    order = {"trial": 0, "kept": 1, "paused": 2, "dropped": 3}
    rules.sort(key=lambda r: (order[r["state"]], -r["at"]))
    can_help = set(stuck(data))
    live = {r["key"]: i for i, r in data["rules"].items() if r["state"] in LIVE}
    failures = [{"key": k, "title": f["title"], "fix": f["fix"], "failed": sum(f["seen"].values()), "sessions": len(f["seen"]), "recent": list(f["seen"].values())[-20:],
                 "rule": live.get(k, ""), "stuck": k in can_help} for k, f in data["failures"].items()]
    failures.sort(key=lambda f: (-f["failed"], f["key"]))
    # sessions each solved failure needed, in the order they were solved: falling numbers mean it learns faster
    solved = []
    for r in data["rules"].values():
        kept = next((h for h in r["history"] if h["to"] == "kept" and h["by"] == "atlas"), None)
        if kept:
            spent = [x for x in data["rules"].values() if x["key"] == r["key"] and x["made"] <= r["made"]]
            solved.append((kept["at"], len(spent), sum(_spent(x) for x in spent)))
    everywhere = record(root, data)
    share = next_share(everywhere)
    ways = [dict(id=m, what=METHODS[m], next=round(share.get(m, 0), 2), **n) for m, n in everywhere.items()]
    return {"on": enabled(), "trusted": trusted, "suggest": bool(data.get("suggest")), "rules": rules, "failures": failures, "methods": ways,
            "solved": [{"at": a, "rules": n, "sessions": s} for a, n, s in sorted(solved)]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="atlas_learn", description="Rules Atlas learned in this project, and the evidence for each.")
    ap.add_argument("--root", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status").add_argument("--json", action="store_true")
    for verb in ("keep", "drop", "pause", "resume", "undo"):
        sub.add_parser(verb).add_argument("id")
    p = sub.add_parser("propose")
    p.add_argument("--key", required=True)
    p.add_argument("--text", required=True)
    p.add_argument("--by", choices=("model", "owner"), default="model")
    sub.add_parser("ask").add_argument("--key", default="")
    sub.add_parser("suggest").add_argument("to", choices=("on", "off"))
    sub.add_parser("trust")
    sub.add_parser("reset")
    a = ap.parse_args(argv)
    root = a.root
    if root is None:
        import atlas_paths

        root = atlas_paths.project_root()
    if a.cmd == "status":
        pic = picture(root)
        if a.json:
            print(json.dumps(pic))
            return 0
        if not pic["trusted"]:
            print("The learning file was changed outside Atlas on this machine. Its rules are not used until you trust it.")
        for r in pic["rules"]:
            print(f"{r['id']}  {r['state']:<8} with it {r['on'][0]}/{r['on'][1]} failed, without {r['off'][0]}/{r['off'][1]}  {r['text']}")
        for f in pic["failures"]:
            if not f["rule"]:
                print(f"{'':8}  {'stuck' if f['stuck'] else 'seen':<8} {f['failed']} of {f['sessions']} sessions  {f['title']}")
        if not pic["rules"] and not pic["failures"]:
            print("Nothing learned yet: no failure has come back.")
        return 0
    if a.cmd == "ask":
        print(json.dumps(ask(root, a.key)))
        return 0
    error = {
        "propose": lambda: propose(root, a.key, a.text, a.by),
        "suggest": lambda: suggest(root, a.to == "on"),
        "trust": lambda: trust(root),
        "reset": lambda: trust(root, fresh=True),
    }.get(a.cmd, lambda: act(root, a.cmd, a.id))()
    print(error or "ok")
    return 1 if error else 0


if __name__ == "__main__":
    sys.exit(main())
