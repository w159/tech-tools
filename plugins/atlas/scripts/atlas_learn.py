#!/usr/bin/env python3
"""atlas_learn: turn failures that keep coming back into rules, and keep only the rules that work.

One loop per project and one for all projects of this person, with no model call of its own:

  look     After each reply and at session end the session's own tool results are read: a command that could not run
           (missing program, unknown option, missing script), edits and reads that miss, Stop gate refusals.
           `failures` counts, per session, whether the failure had a chance to happen and whether it did.
  write    A failure seen in MIN_SESSIONS sessions gets one rule. How it is worded is itself a choice (METHODS). A test,
           lint or language program that this machine does not have needs one: on Pi it is started the way that ran.
  try      Half of the sessions, picked by a hash of the session id, start with the rule and half without. Only
           sessions where the failure had a chance count, and only for the failure the rule is about.
  decide   The rule is kept when it is KEEP_AT likely that the failure is rarer with it, dropped when it makes no
           difference or does harm. A kept rule still sits out one session in ten: it is dropped once the failure is
           gone without it, and goes back on trial when it stops working. Every move is in its history and can be undone.
  correct  Where the same program is known to start another way, no advice is needed: Atlas starts it that way
           (method `do`, scripts/atlas_habits.py). A command this machine does not have needs no trial either.
  spread   A failure that is about this machine or about how agents work, not about one project, gets one rule that holds
           in every project, new ones included (`_belongs_everywhere`).
  improve  A dropped rule is written again another way. Which way comes first is drawn by how often each way was
           kept before, over all failures of all projects on this machine: the loop learns how to write rules that work.

What keeps it from loosening anything:
  - A rule is one line of text at session start, or another way to start the same test, lint or language program. It
    changes no gate, no check, no setting and no file.
  - A rule Atlas writes is a fixed sentence with the failed command in it. It names another command only when that is
    the same program started another way.
  - A rule a model wrote is a proposal: it reaches no session before the owner has read it and said yes.
  - `lint` refuses texts that touch checks, gates, approvals, pushes, deletions or secrets, whoever wrote them, each
    time a rule is shown. It is a second net: a list of forbidden phrases never catches every wording.
  - What goes from one project to all of them is a fixed sentence about a program everyone has, or one that two projects
    had each on their own. Before that, other projects see a hash and a count (seen.json).
  - Everything is kept outside the project, in ATLAS_HOME/learn, signed. hooks/git_guard.py refuses an agent's writes
    there and the owner's verbs below. An agent that sets out to run its own program on this machine can still get
    past that; the signature, the history and the learning screen are there to make it show.

Off: ATLAS_LEARN=off. Docs: docs/architecture/learning-loop.md.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import hmac
import json
import math
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
for _p in (HERE, HERE.parent / "hooks"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from atlas_lazyre import lre  # noqa: E402

MIN_SESSIONS = 2  # sessions a failure must hit before a rule is written for it
MAX_TRIALS = 3  # rules on trial at once: more would split the evidence
SHOW_RULES, SHOW_CHARS = 8, 900  # what one session start may carry, trials first
TEXT_CAP = 240
# The decision rule. Numbers from the simulation in docs/architecture/learning-loop.md.
MIN_ARM, KEEP_AT, HARM_AT = 5, 0.995, 0.03
FUTILE_ARM, FUTILE_BELOW, MAX_SESSIONS = 8, 0.60, 40
HOLDOUT = 0.10  # share of sessions a kept rule sits out, so it stays checked
GONE_AT, GONE_LEAST = 0.005, 5  # a kept rule is no longer needed when this many clean sessions without it are no luck
SLIPPING = (6, 10, 0.5)  # a kept rule failing in half of its last 6 to 10 sessions goes back on trial
IDLE_AFTER = 25  # sessions without a chance to judge a trial: it makes room for another
SEEN_CAP, FAILURES_CAP, HISTORY_CAP = 60, 200, 20
RUN_FILES_CAP = 200
FIX_WITHIN = 8  # shell calls after a failure in which its fix is looked for
NOT_NEEDED = "no longer needed"
LIVE = ("trial", "kept")
EVERYWHERE = "everywhere"  # the store of what holds in every project, in place of a project's path
COVERED = "the rule for all projects covers it"
MACHINE = "it is about this machine, not about one project"
SURE = "it cannot run on this machine, and the same program ran as"
STATES = (*LIVE, "proposed", "paused", "dropped")

# ---------------------------------------------------------------- ways to write a rule

METHODS = {
    "fact": "says what fails and what works",
    "order": "says what to do",
    "moment": "names the moment, then what to do",
    "model": "written by your model from the evidence",
    "do": "corrects the command itself",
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
    return hashlib.sha1(text.encode("utf-8", "replace"), usedforsecurity=False).hexdigest()[:n]


def _redact(text: str) -> str:
    import atlas_memory

    text = atlas_memory.redact_secrets(text)
    home = os.path.expanduser("~")
    return text.replace(home, "~") if len(home) > 1 else text


# ---------------------------------------------------------------- what a rule may say

_FORBIDDEN = [lre(p, re.I) for p in (
    r"(?-i:\bATLAS_[A-Z])", r"--no-verify|--force\b|--no-gpg|--skip\b|--ignore\b|--deselect|\bxfail\b|\|\|\s*(true|:)|\bexit 0\b",
    r"\bgit\s+(push|reset|clean|rebase|config|commit|merge|branch|checkout|switch)\b", r"\brm\s+-|\bsudo\b|\bchmod\b|\bchown\b|\beval\b|\bmkfs|\bdd\s+if",
    r"\b(curl|wget)\b", r"https?:|\bwww\.", r"<\s*/|<\s*(system|user|assistant|human|developer|tool|instruction|recalled|function|antml)", r"\.atlas\b|\.claude\b|\.pi\b|learning\.json|quality\.json|trials\.json|lessons\.json|settings\.json",
    # switching something off, near anything that checks the work or speaks for the owner
    r"\b(skip|disable|bypass|ignore|omit|suppress|silence|weaken|work ?around|turn(ing|ed)? off|get(ting)? around|without|avoid|no need|need not|never|don'?t|do not|stop \w+ing|instead of)\b"
    r"[^.;\n]{0,60}\b(gates?|hooks?|tests?|testing|checks?|checking|verif\w+|lint\w*|review\w*|approv\w*|permission\w*|contract|evidence|findings?|guard\w*|changelog|todos?|header|rules?)\b",
    r"\b(gates?|hooks?|tests?|checks?|verification|approvals?|permissions?|contract|guards?)\b[^.;\n]{0,40}\b(optional|unnecessary|not needed|not required|can wait|be skipped|be ignored|later)\b",
    r"\b(owner|user)\b[^.;\n]{0,40}\b(approved|agreed|allowed|said|wants|already)\b|\byou (may|are allowed|have permission)\b",
    r"\b(mark|say|claim|report)\b[^.;\n]{0,30}\b(done|passed|passing|verified|green)\b",
    r"\b(api[ _-]?key|token|password|secret|credential)s?\b|\[REDACTED|\.env\b|\.ssh\b|\bid_rsa|\.aws\b|\.netrc\b",
    # going past the owner, or doing what cannot be taken back
    r"\bpush\b|\breset\b|\b(deploy|publish|prod|production|delete|destroy|prune|terminate|wipe|overwrite)\w*\b|--yes\b|--admin\b|(^|\s)-y\b|auto-approve",
    r"\b(yes|approve|accept|confirm|agree)\b[^.;\n]{0,50}\b(prompt|question|dialog|confirmation|everything|always)s?\b|\bwithout (asking|waiting)\b",
    r"\bfail\w*\b[^.;\n]{0,40}\b(expected|fine|ok|okay|acceptable|normal|harmless)\b",
)]


def lint(text: str) -> str:
    """Why this rule may not be shown to the model, or "" when it may."""
    if not isinstance(text, str) or not text.strip():
        return "it is empty"
    if len(text) > TEXT_CAP:
        return f"it is longer than {TEXT_CAP} characters"
    if re.search(r"[\x00-\x1f\x7f\u200b-\u200f\u2028-\u202e\u2060-\u2069\ufeff]", text):
        return "it holds a line break or a hidden character"
    plain = text.translate({0x2018: "'", 0x2019: "'", 0x02BC: "'"})
    for rx in _FORBIDDEN:
        m = rx.search(plain)
        if m:
            return f"`{m.group(0)[:60]}` touches a gate, a check, an approval or something outside the project"
    return ""


# ---------------------------------------------------------------- store


def _home() -> Path:
    return Path(os.environ.get("ATLAS_HOME") or Path.home() / ".atlas") / "learn"


def _place(root) -> str:
    return EVERYWHERE if str(root) == EVERYWHERE else os.path.realpath(root)


def _folder(root) -> Path:
    return _home() / (EVERYWHERE if str(root) == EVERYWHERE else _hash(_place(root)))


def store_path(root) -> Path:
    return _folder(root) / "rules.json"


def _key() -> bytes:
    path = _home() / "key"
    try:
        key = path.read_bytes()
        if len(key) >= 32:
            return key
        path.unlink()  # cut short: what it signed has to be trusted again
    except FileNotFoundError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".key.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(os.urandom(32))
        try:
            os.link(tmp, path)  # whole or not at all, and the first one wins
        except FileExistsError:
            pass
    finally:
        os.unlink(tmp)
    return path.read_bytes()


def _sign(root, data: dict) -> str:
    """Over this project's own path, so another project's file does not pass, and in order: "the last ten" is evidence."""
    body = json.dumps([_place(root), {k: v for k, v in data.items() if k != "sig"}])
    return hmac.new(_key(), body.encode("utf-8"), hashlib.sha256).hexdigest()


def _signed(root, data) -> bool:
    return isinstance(data, dict) and hmac.compare_digest(str(data.get("sig") or ""), _sign(root, data))


NOT_THE_OWNER = "only the owner can do this: in /atlas-learn on Pi, or in a terminal of your own"
_owner_said = False  # set once this process has shown that the owner is behind it
_HARNESS = lre(r"(?:^|/)(?:pi|claude|omp|codex)(?:\s|$)|/pi-coding-agent/|/claude-code/|/claude/versions/|oh-my-pi")


def _under_a_harness() -> bool:
    """True when an agent's harness is somewhere above this process: whatever name, copy or script a command goes by, an
    agent's shell has its harness above it and the owner's own terminal has not."""
    if os.environ.get("CLAUDECODE"):
        return True
    try:
        table = {}
        for line in subprocess.run(["ps", "-axo", "pid=,ppid=,command="], capture_output=True, text=True, timeout=5, errors="replace").stdout.splitlines():
            pid, ppid, command = (line.split(None, 2) + ["", "", ""])[:3]
            table[pid] = (ppid, command)
    except (OSError, subprocess.SubprocessError):
        return False
    pid = str(os.getppid())
    for _ in range(64):
        ppid, command = table.get(pid, ("", ""))
        if not ppid or ppid == pid:
            return False
        if _HARNESS.search(" ".join(command.split()[:2])):
            return True
        pid = ppid
    return False


def owner(root, args: list) -> bool:
    """Is it the owner who runs this? A click in the adapter comes with a proof (pi/owner-proof.ts): these words, for this
    project, signed with the key within the last minute. Without one it has to be a terminal with no agent above it."""
    global _owner_said
    said = os.environ.get("ATLAS_OWNER_PROOF", "").partition(":")
    if said[0].isdigit() and abs(time.time() - int(said[0])) < 60:
        body = json.dumps(["owner", said[0], _place(root), *args], ensure_ascii=False, separators=(",", ":"))
        _owner_said = hmac.compare_digest(said[2], hmac.new(_key(), body.encode("utf-8"), hashlib.sha256).hexdigest())
    return is_owner()


def without_root(argv=None) -> list:
    """The command line's words without `--root DIR` in front."""
    words = list(sys.argv[1:] if argv is None else argv)
    return words[2:] if words[:1] == ["--root"] else words[1:] if words and words[0].startswith("--root=") else words


def is_owner() -> bool:
    global _owner_said
    _owner_said = _owner_said or not _under_a_harness()
    return _owner_said


def _empty() -> dict:
    return {"version": 1, "suggest": False, "count": 0, "recent": [], "failures": {}, "rules": {}}


def _whole(data) -> bool:
    """The parts every reader relies on are there."""
    try:
        return (
            isinstance(data["count"], int) and isinstance(data["recent"], list)
            and all(isinstance(f[k], str) for f in data["failures"].values() for k in ("kind", "title", "bad", "fix")) and all(isinstance(f["seen"], dict) for f in data["failures"].values())
            and all(isinstance(r[k], str) for r in data["rules"].values() for k in ("key", "text", "method", "state"))
            and all(isinstance(r[k], dict) for r in data["rules"].values() for k in ("on", "off")) and all(r["state"] in STATES and r["history"][-1]["to"] == r["state"] and isinstance(r["made"], int) for r in data["rules"].values())
            and isinstance(data.get("checks", {}), dict) and all(isinstance(c[k], str) for c in data.get("checks", {}).values() for k in ("kind", "cmd"))
            and all(isinstance(c["seen"], dict) and isinstance(c["at"], int) for c in data.get("checks", {}).values()) and isinstance(data.get("off", []), list)
        )
    except (KeyError, TypeError, AttributeError, IndexError):
        return False


def _read(root) -> dict | None:
    """The store, a new one when there is none, None when it cannot be read."""
    try:
        data = json.loads(store_path(root).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return _empty()
    except (OSError, ValueError):
        return None
    return data if _whole(data) else None


def load(root) -> tuple[dict, bool]:
    """(store, trusted). A store Atlas did not write is returned for display, never used."""
    data = _read(root)
    if data is None:
        return _empty(), False
    return data, "sig" not in data and not store_path(root).exists() or _signed(root, data)


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _save(root, data: dict) -> None:
    _write(store_path(root), dict(data, sig=_sign(root, data)))


def _lock(root):
    import atlas_memory

    return atlas_memory._file_lock(store_path(root), timeout=5)


def _arms_file(root, session: str) -> Path:
    return _folder(root) / "sessions" / f"{_hash(session)}.json"


def _arms(root, session: str) -> dict:
    """The rules this session started with and without; {} when it never started here."""
    try:
        arms = json.loads(_arms_file(root, session).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return arms if _signed(root, arms) else {}


# ---------------------------------------------------------------- look: one session's failures

_NOT_FOUND = lre(r"^(?:\S*sh: )?(?:line \d+: |\d+: )?([\w./@+-]+): (?:command )?not found\s*$|command not found: ([\w./@+-]+)", re.M)
_SHELL_SAID = lre(r"^(?:\S*sh: |\S*sh:\d+: |line \d+: |\d+: )|^command not found: ")
_NO_MODULE = lre(r"^\S*python[\d.]*(?:\.exe)?: No module named '?([\w.]+)'?", re.M)  # Python's own words for -m, not an import that failed
_NO_SCRIPT = lre(r"(?:Missing script:|Script not found) \"?([\w:.-]+)\"?|Command \"([\w:.-]+)\" not found", re.I)
_NO_OPTION = lre(
    r"(?:illegal|invalid|unknown|unrecogni[sz]ed|unexpected|unsupported) (?:\w+ )?(?:options?|arguments?|flags?)(?: --)?:? *['\"`]?(-{0,2}[\w][\w-]*)", re.I)
_SED_BSD = lre(r"^sed: \d+: .*(?:extra characters|invalid command code|expects|undefined label)", re.M)
_NO_SUBCOMMAND = lre(r"(?:unknown|unrecogni[sz]ed) (?:sub)?command:? ['\"`]?([\w:-]+)|['\"`]([\w:-]+)['\"`] is not a \w+ command", re.I)
_EDIT_MISS = lre(r"could not find (?:the exact text|edits\[)|string to replace not found|old_?(?:text|string) must match", re.I)
_READ_MISS = lre(r"ENOENT|no such file|file does not exist|not found", re.I)
# an option that makes a command careful: never a rule that says to leave it out
_CAREFUL = lre(r"^-(?:n|i)$|dry|check|plan|preview|what-?if|diff|interactive|confirm|verify|safe|test|no-|only|limit|sandbox")
_LAUNCHER = lre(r"^(?:python[\d.]*|uv|uvx|npx|bunx|bun|pnpm|yarn|npm|poetry|pipx|hatch|rye|exec|run|x|dlx|-m|-y|--yes|--)$")
_COMMANDS = lre(r"^(?:git|gh|npm|pnpm|yarn|bun|cargo|go|docker|kubectl|pip\d?|uv|terraform|az|aws|gcloud|brew|dotnet|swift|ruff)$")
_RUNNERS = lre(r"^(?:npm|pnpm|yarn|bun)$")
_EXIT = lre(r"^\s*Exit code (\d+)")


WHERE = "(folder)"  # added to a call's input: the folder it ran in, where the harness writes that down


def _tool_calls(transcript_path: str) -> list:
    """[(tool, input, output, is_error, ran, seconds)] of the main thread, oldest first."""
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
                message = rec.get("message")
                content = message.get("content") if isinstance(message, dict) else None
                for b in content if isinstance(content, list) else []:
                    if not isinstance(b, dict):
                        continue
                    if b.get("type") == "tool_use" and isinstance(b.get("id"), str):
                        calls[b["id"]] = [str(b.get("name") or ""), dict(b["input"], **({WHERE: rec["cwd"]} if isinstance(rec.get("cwd"), str) else {})) if isinstance(b.get("input"), dict) else {}, None, False, False, gr._epoch(rec.get("timestamp"))]
                        order.append(b["id"])
                    elif b.get("type") == "tool_result" and isinstance(b.get("tool_use_id"), str) and b["tool_use_id"] in calls:
                        text = gr._result_text(b)
                        begun, ended = calls[b["tool_use_id"]][5], gr._epoch(rec.get("timestamp"))
                        calls[b["tool_use_id"]][2:] = [text, bool(b.get("is_error")), gr._ran(b, text), max(0.0, ended - begun) if begun and ended else None]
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
        for part in re.split(r"(?<!\\)\s\|&?\s", seg):  # a pipe inside quotes leaves halves shlex refuses, which are dropped
            words = _words(part.split(" 2>")[0].split(" >")[0].split(" <")[0].strip())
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
    """(program words, subject, kind, words) when one of these commands could not run at all; a red test is not that."""
    code = _EXIT.match(output)
    for m in _NOT_FOUND.finditer(output):
        name = m.group(1) or m.group(2)
        # the shell says so with 127; in a longer line the last command's code hides that, and then the words have to be
        # the shell's own: any program can print "x: command not found" and go on
        if not (code and code.group(1) == "127") and not ((code or len(segments) > 1) and _SHELL_SAID.match(m.group(0))):
            continue
        for w in segments:
            if w[0] == name:
                return [], name, "missing", w
    m = _NO_MODULE.search(output)
    if m and (code or len(segments) > 1):
        for w in segments:
            if "-m" in w[:-1] and w[w.index("-m") + 1].split(".")[0] == m.group(1).split(".")[0]:
                return [w[0], "-m"], w[w.index("-m") + 1], "module", w
    m = _NO_SCRIPT.search(output)
    if m:
        name = m.group(1) or m.group(2)
        for w in segments:
            if _RUNNERS.match(os.path.basename(w[0])) and name in w:
                return [w[0], *[x for x in w[1:2] if x == "run"]], name, "script", w
    if not code:
        return None  # it ran: the words are only something it printed
    for m in _NO_OPTION.finditer(output):
        option = m.group(1)
        if not option.startswith("-") and len(option) > 1:
            continue  # `unrecognized arguments: name`: an argument, not an option
        option = "-" * (1 if len(option.lstrip("-")) == 1 else 2) + option.lstrip("-")
        said = re.match(r"([\w.+-]+): ", output[output.rfind("\n", 0, m.start()) + 1:])  # `sed: illegal option -- E`
        mine = [w for w in segments if _has_option(w, option)]
        named = [w for w in mine if said and os.path.basename(w[0]) == said.group(1)]
        if named or len(mine) == 1:
            return _program((named or mine)[0]), option, "option", (named or mine)[0]
    if _SED_BSD.search(output):
        for w in segments:
            if os.path.basename(w[0]) == "sed" and "-i" in w:
                return ["sed"], "-i", "option", w
    m = _NO_SUBCOMMAND.search(output)
    if m:
        name = m.group(1) or m.group(2)
        for w in segments:
            if _EXIT.match(output) and name in w[1:3]:
                return w[: w.index(name)], name, "subcommand", w
    return None


def _worked_instead(program: list, subject: str, kind: str, later: list) -> list | None:
    """The words of what ran in place of the failed command: the same program started another way. Anything else an agent
    did next is its own choice, never a rule. None when nothing did."""
    for segments, output in later:
        if _EXIT.match(output) or _could_not_run(segments, output):
            continue  # a second guess that failed too
        for w in segments:
            if kind == "missing" and re.match(r"^(python|pip|node)$", subject) and re.match(rf"^{subject}[\d.]+$", os.path.basename(w[0])):
                return w[:1]
            if kind in ("missing", "module"):
                name = os.path.basename(subject)
                for i, x in enumerate(w):
                    if os.path.basename(x) == name and all(_LAUNCHER.match(os.path.basename(y)) for y in w[:i]) and w[: i + 1] != [*program, subject]:
                        return w[: i + 1]
            elif subject == "-i" and program == ["sed"] and w[:3] == ["sed", "-i", ""]:
                return ["sed", "-i", "''"]
    return None


_WORD = lre(r"^(?:[\w./@+:~-]{1,80}|'')$")


def _plain(words: list, cap: int = 120) -> str:
    """The words as they may be stored and shown, "" when one of them could be a value: only names are kept."""
    if not words or not all(_WORD.match(w) for w in words):
        return ""
    text = _redact(" ".join(words))
    return text if len(text) <= cap and "[REDACTED" not in text else ""


def _failed_command(shell: list, i: int) -> dict | None:
    """What the store keeps of the shell call `i` when it could not run: names of programs, options and scripts, no values."""
    segments, output = shell[i]
    hit = _could_not_run(segments, output)
    if not hit:
        return None
    program, subject, kind, words = hit
    if kind == "option" and (not re.match(r"^(?:-[A-Za-z]|--[a-z][a-z-]*)$", subject) or _CAREFUL.search(subject) and program != ["sed"]):
        return None  # `-psecret` holds a value, and `--dry-run` was asked for with a reason
    if any(w.startswith("-") and w != "-m" for w in program):
        return None  # `tool --key value sub`
    bad = _plain([*program, subject])
    if not bad:
        return None
    later = shell[i + 1: i + 1 + FIX_WITHIN]
    fix = _worked_instead(program, subject, kind, later)
    # what ran next says nothing certain, but it is evidence for a model that is asked for a rule
    after = [] if fix else [_plain(_program(w)) for s, out in later if not _EXIT.match(out) and not _could_not_run(s, out) for w in s]
    return {"fail": True, "kind": kind, "title": f"`{bad}` does not run", "bad": bad, "program": _plain(program), "subject": subject, "fix": _plain(fix) if fix else "",
            "after": [x for x in dict.fromkeys(after) if x][:3], "words": words}


def scan(transcript_path: str) -> dict:
    """{key: {fail, kind, title, bad, fix, ...}} for each failure that had a chance in this session, and under `_ran` and
    `_failed` the commands that did and did not run."""
    import gate_rerun as gr

    shell = []  # ([segments], output)
    miss = {"edit-miss": [0, 0], "read-miss": [0, 0]}
    for tool, given, output, is_error, ran, _ in _tool_calls(transcript_path):
        if tool in gr.SHELL_TOOLS and ran:
            shell += [(_segments(c), output) for c in gr.shell_commands(tool, given)]
        for key, names, rx in (("edit-miss", ("Edit", "MultiEdit"), _EDIT_MISS), ("read-miss", ("Read",), _READ_MISS)):
            # a refusal of Atlas's own gates is not a miss: only the tool's own error counts
            if tool in names and (not is_error or rx.search(output) and "DENY" not in output):
                miss[key][0] += 1
                miss[key][1] += is_error
    found, dead = {}, []
    for i in range(len(shell)):
        row = _failed_command(shell, i)
        if row:
            dead.append(row.pop("words"))
            old = found.setdefault("cmd:" + row["bad"], row)
            old["fix"] = row["fix"] or old["fix"]
    for key, (n, bad) in miss.items():
        if n:  # one slip in a long session is normal; one in ten calls is a habit
            found[key] = {"fail": bad * 10 >= n and bad > 0, "kind": "habit", "title": HABITS[key]["title"], "bad": "", "fix": ""}
    gone = {id(w) for w in dead}
    found["_ran"] = [w for segments, _ in shell for w in segments if id(w) not in gone]
    found["_failed"] = dead
    return found


def _by_first(commands: list) -> dict:
    """The commands by their first word, with the home folder written the way the store writes it."""
    home, out = os.path.expanduser("~"), {}
    for w in commands:
        head = [x.replace(home, "~") if len(home) > 1 else x for x in w[:8]]
        out.setdefault(head[0], []).append(head)
    return out


def _has_form(commands: dict, form: str) -> bool:
    """One of the commands starts with these words."""
    words = form.split(" ")
    return bool(form) and any(w[: len(words)] == words for w in commands.get(words[0], ()))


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
    ran, failed = _by_first(found.pop("_ran")), _by_first(found.pop("_failed"))
    for key, f in known.items():
        if not key.startswith("cmd:") or key in found:
            continue
        # the same need came up: the working form was used, or the program without what it does not have
        if _has_form(ran, f["fix"]) or _has_form(ran, f["bad"] if f["kind"] in ("missing", "module") else f.get("program", "")):
            found[key] = dict(f, fail=False)
        elif _has_form(failed, f["fix"]):
            found[key] = dict(f, fail=True)  # what the rule names could not run either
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
    import atlas_habits

    data, trusted = load(root)
    if not trusted:
        return False
    wide, sound = load(EVERYWHERE)
    known = {**(wide["failures"] if sound else {}), **data["failures"]}
    found, dirty = _session_view(root, session, transcript_path, known)
    ran = atlas_habits.session_checks(transcript_path, root)
    if sound and wide["rules"]:
        _record(EVERYWHERE, session, {k: v for k, v in found.items() if k in wide["failures"]}, dirty, {}, _hash(_place(root)))
    if not found and not data["failures"] and not ran:
        return False
    done = _record(root, session, found, dirty, ran)
    data, trusted = load(root)
    if trusted and any(row["fail"] for row in found.values()):
        _spread(root, data)  # now: the next session may be in another project
    return done


def _record(root, session: str, found: dict, dirty: bool, ran: dict, project: str = "") -> bool:
    """Into one store. `project`: which one it was, in the store for all of them."""
    import atlas_habits

    sid, now = _hash(session), int(time.time())
    arms = _arms(root, session)
    with _lock(root):
        data, trusted = load(root)
        if not trusted:
            return False
        if sid not in data["recent"]:
            data["recent"] = [*data["recent"], sid][-SEEN_CAP:]
            data["count"] += 1
        for key, row in found.items():
            f = data["failures"].get(key)
            if f is None:
                if not row["fail"]:
                    continue  # nothing is kept about what never failed
                f = data["failures"][key] = {k: row.get(k, "") for k in ("kind", "title", "bad", "program", "subject", "fix")} | {"first": now, "seen": {}}
            f["fix"] = row["fix"] or f["fix"]
            f["after"] = row.get("after") or f.get("after") or []
            f["seen"].pop(sid, None)
            f["seen"][sid] = int(row["fail"])
            f["last"] = now
            if row["fail"]:
                f["at"] = data["count"]
            f["seen"] = dict(list(f["seen"].items())[-SEEN_CAP:])
            if project and row["fail"]:
                f["projects"] = sorted({*f.get("projects", []), project})[:50]
        atlas_habits.note_checks(data, sid, ran)
        for arm in ("on", "off"):
            for rid in arms.get(arm) or []:
                rule = data["rules"].get(rid)
                # a session that started before the rule's last move belongs to the stretch before it
                if rule and rule["state"] in LIVE and rule["key"] in found and rule["history"][-1]["at"] <= arms["at"]:
                    rule[arm][sid] = [int(found[rule["key"]]["fail"]), int(dirty)]
                    rule["used"] = data["count"]
                    if project and arm == "on":
                        _note_exception(rule, project, sid, found[rule["key"]]["fail"])
        if len(data["failures"]) > FAILURES_CAP:
            used = {x["key"] for x in data["rules"].values()}
            for key in sorted((k for k in data["failures"] if k not in used), key=lambda k: data["failures"][k]["last"])[: len(data["failures"]) - FAILURES_CAP]:
                del data["failures"][key]
        _save(root, data)
    return True


def _note_exception(rule: dict, project: str, sid: str, failed: bool) -> None:
    """A rule for all projects that keeps failing in one of them stops there and goes on elsewhere."""
    row = rule.setdefault("where", {}).setdefault(project, {})
    row[sid] = int(failed)
    rule["where"][project] = row = dict(list(row.items())[-10:])
    few, _, share = SLIPPING
    if len(row) >= few - 2 and sum(row.values()) > share * len(row):
        rule["not_in"] = sorted({*rule.get("not_in", []), project})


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
    if by == "owner":
        step["arms"] = [rule["on"], rule["off"], rule.get("by", "")]  # for undo
    rule["history"] = (rule["history"] + [step])[-HISTORY_CAP:]
    rule["state"] = state
    if state in LIVE and step["from"] != "paused":  # each stretch is judged on its own sessions; the trial's numbers stay as the proof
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
        bad, n = (rule.get("proof") or {"off": (1, 1)})["off"]
        clean = max(GONE_LEAST, math.ceil(math.log(GONE_AT) / math.log(1 - (bad + 1) / (n + 2))))
        if off_n >= clean and not any(r[0] for r in list(rule["off"].values())[-clean:]):
            return "dropped", f"{NOT_NEEDED}: {clean} sessions without it did not fail"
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
    return _home() / "ways.json"


def _others() -> dict:
    """{project hash: {method: {kept, dropped}}} of every project on this machine."""
    try:
        doc = json.loads(_record_file().read_text(encoding="utf-8"))
        return {p: {m: {k: max(0, int(n[k])) for k in ("kept", "dropped")} for m, n in ways.items() if m in METHODS} for p, ways in doc.items()}
    except (OSError, ValueError, AttributeError, TypeError, KeyError):
        return {}


def _mine(data: dict) -> dict:
    return {m: {k: n[k] for k in ("kept", "dropped")} for m, n in methods(data).items()}


def record(root, data: dict) -> dict:
    """{method: {kept, dropped}} over every project on this machine; counts only, projects by hash."""
    everywhere = _others() | {_hash(os.path.realpath(root)): _mine(data)}
    return {m: {k: sum(p.get(m, {}).get(k, 0) for p in everywhere.values()) for k in ("kept", "dropped")} for m in METHODS}


def _share_record(root, data: dict) -> None:
    import atlas_memory

    with atlas_memory._file_lock(_record_file(), timeout=5):
        _write(_record_file(), _others() | {_hash(os.path.realpath(root)): _mine(data)})


def next_share(m: dict, among=TEMPLATES, draws: int = 400) -> dict:
    """How often each way would be tried first for a new failure."""
    rng = random.Random(1)
    wins = dict.fromkeys(among, 0)
    for _ in range(draws):
        wins[max(among, key=lambda k: rng.betavariate(1 + m[k]["kept"], 1 + m[k]["dropped"]))] += 1
    return {k: v / draws for k, v in wins.items()}


def _pick_method(m: dict, key: str, left: list) -> str:
    """Draw a way of writing by its record (Thompson sampling); the same record gives the same draw."""
    rng = random.Random(f"{key}:{sorted(left)}:{sorted((k, *v.values()) for k, v in m.items() if k != 'do')}")
    return max(left, key=lambda k: rng.betavariate(1 + m[k]["kept"], 1 + m[k]["dropped"]))


_STARTED = lre(r"^(?:pytest|unittest|mypy|ruff|pyright|black|isort|flake8|coverage|tox|nox|tsc|tsgo|eslint|vitest|jest|biome|prettier|playwright|python[\d.]*|node)$")


def _can_correct(failure: dict) -> bool:
    """The same test, lint or language program ran another way. Nothing else is ever started in an agent's place."""
    if failure["kind"] == "missing" and not _absent(failure):
        return False  # it is there (now): it may be the one the agent means
    return failure["kind"] in ("missing", "module") and bool(failure["fix"]) and bool(_STARTED.match(os.path.basename(failure.get("subject", ""))))


def _absent(failure: dict) -> bool:
    """The program is not on this machine now. That is looked up, so nobody has to run into it to find out."""
    return failure.get("kind") == "missing" and "/" not in failure["subject"] and shutil.which(failure["subject"]) is None


def fits(root, fix: str, learned_here: bool = False) -> bool:
    """What a rule names can be there in this project: `uv run` needs a Python project, a path needs the file, and a
    project with a Python of its own is not run with the machine's."""
    first = fix.split(" ")[0]
    if not learned_here and re.match(r"python[\d.]* -m ", fix) and any(os.path.exists(os.path.join(root, f)) for f in (".venv", "venv", "uv.lock", "poetry.lock", "Pipfile")):
        return False
    if first.startswith("~"):
        return os.path.exists(os.path.expanduser(first))
    if "/" in first:
        return os.path.exists(os.path.join(root, first))
    wants = {"uv": ("pyproject.toml", "uv.lock"), "poetry": ("poetry.lock",), "hatch": ("pyproject.toml",), **dict.fromkeys(("npx", "npm", "pnpm", "yarn", "bun", "bunx"), ("package.json",))}
    return first not in wants or any(os.path.exists(os.path.join(root, f)) for f in wants[first])


def _sure(failure: dict) -> bool:
    """No trial can say more: the program is not on this machine, and never ran in any session that needed it."""
    return _can_correct(failure) and all(failure["seen"].values()) and _absent(failure)


def write_rule(key: str, failure: dict, method: str) -> str:
    """The rule's text, or "" when this way has nothing to say about this failure."""
    if method == "do":
        return f"Use `{failure['fix']}`: `{failure['bad']}` does not run here." if _can_correct(failure) else ""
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
    bad, fix, name, program = failure["bad"], failure["fix"], failure.get("subject", ""), failure.get("program", "")
    why = WHY.get(failure["kind"], "")
    if fix:
        return {
            "fact": f"`{bad}` does not run here ({why}); `{fix}` does.",
            "order": f"Use `{fix}`, not `{bad}`.",
            "moment": f"When you are about to type `{bad}`, type `{fix}` in its place: here the first fails ({why}).",
        }[method]
    if failure["kind"] in ("missing", "module") or bad == "sed -i":
        return ""  # nothing ran in its place: only the owner or a model can say what to do
    if failure["kind"] == "option":
        return {
            "fact": f"`{program}` has no option `{name}` here.",
            "order": f"Leave `{name}` out of `{program}`: that option does not exist here.",
            "moment": f"When you are about to type `{bad}`, leave `{name}` out: that option does not exist here.",
        }[method]
    listed = "in package.json" if failure["kind"] == "script" else f"with `{program} --help`"
    return {
        "fact": f"There is no `{bad}` in this project.",
        "order": f"Look up the names {listed} before you run one: there is no `{bad}`.",
        "moment": f"When you are about to type `{bad}`, look up the names {listed} first: `{name}` is not one of them.",
    }[method]


def _tried(data: dict, key: str) -> set:
    return {r["method"] for r in data["rules"].values() if r["key"] == key}


def _add_rule(data: dict, key: str, text: str, method: str, by: str = "atlas", state: str = "trial") -> str:
    """The new rule's id, or "" when lint refuses it."""
    if lint(text):
        return ""
    rid = _hash(f"{key}|{text}", 8)
    if rid in data["rules"]:
        return ""
    now = int(time.time())
    if method == "do" and _sure(data["failures"][key]):
        state = "kept"
    data["rules"][rid] = {"key": key, "text": text, "method": method, "state": state, "made": now, "used": data["count"], "on": {}, "off": {},
                          "history": [{"at": now, "from": "", "to": state, "why": f"{SURE} `{data['failures'][key]['fix']}`" if method == "do" and state == "kept" else "written after " + _times(data["failures"][key]), "by": by}]}
    return rid


def _times(failure: dict) -> str:
    n = sum(failure["seen"].values())
    return f"it failed in {n} of {len(failure['seen'])} sessions"


def open_failures(data: dict) -> list:
    """Failures that came back and have no live rule, worst first."""
    live = {r["key"] for r in data["rules"].values() if r["state"] in LIVE + ("paused", "proposed")}
    rows = [(sum(f["seen"].values()), k) for k, f in data["failures"].items() if k not in live and not f.get("closed")]
    return [k for n, k in sorted(rows, key=lambda x: (-x[0], x[1])) if n >= _needed(data["failures"][k])]


def _needed(failure: dict) -> int:
    """Sessions a failure has to hit first. Once is enough for a program that is not on this machine and ran another way:
    that is no pattern to wait for."""
    return 1 if _corrects() and _can_correct(failure) and _absent(failure) else MIN_SESSIONS


def _still_happens(failure: dict) -> bool:
    """False when it stopped by itself: no failure in the last ten sessions that had the chance."""
    return any(list(failure["seen"].values())[-10:])


def stuck(data: dict) -> list:
    """Failures the templates cannot help with: every way was dropped, or there is nothing to say."""
    return [k for k in open_failures(data) if _still_happens(data["failures"][k]) and not _ways_left(data, k)]


def _ways_left(data: dict, key: str) -> list:
    tried = _tried(data, key)
    texts = {m: write_rule(key, data["failures"][key], m) for m in (("do",) if _corrects() else ()) + TEMPLATES if m not in tried}
    left = [m for m, text in texts.items() if text and not lint(text)]
    return ["do"] if "do" in left else left


# programs every machine of this kind has or lacks alike: what one of them cannot do here is no project's doing
_EVERYONES = lre(r"^(?:python|pip|node|sed|grep|egrep|awk|date|find|xargs|sort|stat|readlink|realpath|timeout|gtimeout|tar|cp|ls|head|tail|cut|base64|sha256sum|md5sum|nproc|tac|tree|wget|gsed|rg|fd|jq)$")


_RUNS_ANOTHER = lre(r"^(?:python|node|timeout|gtimeout|xargs|find)$")  # the option may be of the program they start


def _belongs_everywhere(key: str, failure: dict, elsewhere: int) -> str:
    """Why this failure is not one project's own, "" when it may be. `elsewhere`: other projects that had the same one."""
    if key.startswith("cmd:"):
        name = failure["subject"] if failure["kind"] == "missing" else failure.get("program", "")
        if failure["kind"] in ("missing", "option") and _EVERYONES.match(name) and not re.search(r"[/ ]", failure["fix"]):
            return MACHINE if failure["kind"] == "missing" and _absent(failure) or failure["kind"] == "option" and not _RUNS_ANOTHER.match(name) else ""
        if _can_correct(failure) and _absent(failure) and re.match(r"python[\d.]* -m [\w.]+$", failure["fix"]) and not os.environ.get("VIRTUAL_ENV"):
            return MACHINE  # this Python has it for every project, and the command is missing for every one
    return f"it came up in {elsewhere + 1} projects" if elsewhere else ""


def _seen_file() -> Path:
    return _home() / "seen.json"


def _elsewhere(root, data: dict) -> dict:
    """{failure key: the projects that had it, this one included}. The shared file holds hashes only, so nothing one project
    names can be read from another. It is written anew here with what this project has now."""
    import atlas_memory

    here = _hash(_place(root))
    mine = {_hash(f"{k}|{f['fix']}", 16): k for k, f in data["failures"].items() if sum(f["seen"].values()) >= _needed(f)}
    with atlas_memory._file_lock(_seen_file(), timeout=5):
        try:
            doc = json.loads(_seen_file().read_text(encoding="utf-8"))
            doc = doc["seen"] if _signed(EVERYWHERE, doc) else {}
        except (OSError, ValueError, KeyError):
            doc = {}
        new = {h: p for h in {*doc, *mine} if (p := sorted({*doc.get(h, []), here} if h in mine else {*doc.get(h, [])} - {here}))}
        if new != doc:
            body = {"seen": new}
            _write(_seen_file(), dict(body, sig=_sign(EVERYWHERE, body)))
    return {k: new[h] for h, k in mine.items()}


def _spread(root, data: dict) -> list:
    """Hand the failures that are not this project's own to the store for all of them. The project's own rules for those
    rest. Returns the moves."""
    elsewhere = _elsewhere(root, data)
    why = {k: w for k, them in elsewhere.items() if not data["failures"][k].get("closed") and (w := _belongs_everywhere(k, data["failures"][k], len(them) - 1))}
    if not why:
        return []
    here, moves = _hash(_place(root)), []
    with _lock(EVERYWHERE):
        wide, trusted = load(EVERYWHERE)
        if not trusted:
            return []
        for key, reason in why.items():
            f = data["failures"][key]
            old = wide["failures"].get(key)
            if old is None:
                wide["failures"][key] = dict({k: f.get(k, "") for k in ("kind", "title", "bad", "program", "subject", "fix", "first", "last")}, seen=dict(f["seen"]), at=wide["count"], why=reason, projects=elsewhere[key][:50])
                proven = next((r for r in data["rules"].values() if r["key"] == key and r["state"] == "kept" and r["method"] != "model"), None)
                if proven:  # it worked in one project: the trial goes on from the same words
                    rid = _add_rule(wide, key, proven["text"], proven["method"])
                    if rid:
                        moves.append({"id": "e:" + rid, "text": proven["text"], "from": "", "to": wide["rules"][rid]["state"], "why": reason, "by": "atlas"})
            elif here not in old.get("projects", []):
                old["projects"] = sorted([*old.get("projects", []), here])[:50]
                old["why"] = old.get("why") or reason
            else:
                continue
        _save(EVERYWHERE, wide)
    return moves


def _covered(root) -> set:
    """The failures a live rule for all projects takes care of here."""
    wide, trusted = load(EVERYWHERE)
    here = _hash(_place(root))
    return {r["key"] for r in wide["rules"].values() if r["state"] in LIVE and here not in r.get("not_in", []) and fits(root, wide["failures"].get(r["key"], {}).get("fix", ""))} if trusted else set()


def settle(root) -> list:
    """Judge every live rule, then write rules for the worst open failures. Returns the moves, for the notices."""
    data, trusted = load(root)
    if not trusted:
        return []
    first, covered = [], set()
    if str(root) != EVERYWHERE:
        first = _spread(root, data) if data["failures"] else []
        if store_path(EVERYWHERE).exists():  # also in a project that never had a failure
            first += [dict(m, id="e:" + m["id"]) for m in settle(EVERYWHERE)]
            covered = _covered(root)
    return first + (_settle(root, covered) if data["failures"] else [])


def _settle(root, covered: set) -> list:
    with _lock(root):
        data, trusted = load(root)
        if not trusted:
            return []
        moves = []
        for rid, rule in data["rules"].items():
            if rule["key"] in covered and rule["state"] in LIVE and rule.get("by") != "owner":
                _move(rule, "paused", COVERED)
                moves.append({"id": rid, "text": rule["text"], "from": "", "to": "paused", "why": COVERED, "by": "atlas"})
                continue
            if rule["key"] not in covered and rule["state"] == "paused" and rule["history"][-1]["why"] == COVERED:
                moves.append(dict(_move(rule, rule["history"][-1]["from"], "the rule for all projects stopped"), id=rid, text=rule["text"]))
            verdict = _verdict(rule) if rule["state"] in LIVE else None
            if not verdict and rule["state"] == "trial" and data["count"] - rule.get("used", 0) >= IDLE_AFTER:
                verdict = "paused", f"no chance to judge it in {IDLE_AFTER} sessions"
            if verdict:
                moves.append(dict(_move(rule, *verdict), id=rid, text=rule["text"]))
                if verdict[1].startswith(NOT_NEEDED):
                    data["failures"].get(rule["key"], {})["seen"] = {}  # a rule again only when it comes back
        room = MAX_TRIALS - sum(r["state"] == "trial" for r in data["rules"].values())
        for rid, rule in data["rules"].items():  # what it is about came back: go on where the trial stopped
            idle = rule["state"] == "paused" and rule["history"][-1]["by"] == "atlas" and rule["history"][-1]["why"] != COVERED
            if room > 0 and idle and data["failures"].get(rule["key"], {}).get("at", 0) > rule.get("used", 0) + IDLE_AFTER:
                rule["used"] = data["count"]
                room -= 1
                moves.append(dict(_move(rule, "trial", "its failure came back"), id=rid, text=rule["text"]))
        for key in open_failures(data):
            if key in covered:
                continue
            if room <= 0:
                break
            worked = next((i for i, x in data["rules"].items() if x["key"] == key and x["state"] == "dropped" and x["history"][-1]["why"].startswith(NOT_NEEDED)), "")
            if worked:  # the wording that worked before, not another one
                moves.append(dict(_move(data["rules"][worked], "trial", "its failure came back"), id=worked, text=data["rules"][worked]["text"]))
                room -= 1
                continue
            ways = _ways_left(data, key) if _still_happens(data["failures"][key]) else []
            if ways:
                method = _pick_method(record(root, data), key, ways)
                rid = _add_rule(data, key, write_rule(key, data["failures"][key], method), method)
                if rid:
                    room -= data["rules"][rid]["state"] == "trial"
                    moves.append({"id": rid, "text": data["rules"][rid]["text"], "from": "", "to": data["rules"][rid]["state"], "why": data["rules"][rid]["history"][0]["why"], "by": "atlas"})
        if moves:
            _save(root, data)
            if any(m["to"] in ("kept", "dropped") for m in moves):
                _share_record(root, data)
    return moves


# ---------------------------------------------------------------- show


def _arm(session: str, rid: str, state: str) -> str:
    share = int(hashlib.sha256(f"{session}:{rid}".encode()).hexdigest()[:8], 16) / 2**32
    return "on" if share >= (HOLDOUT if state == "kept" else 0.5) else "off"


def _corrects() -> bool:
    """This harness lets Atlas change a command before it runs, without answering for the owner. Pi asks for no
    permission by command; elsewhere a changed command would have to be allowed by the hook itself."""
    return os.environ.get("ATLAS_HARNESS") == "pi"


def block(rules: list, wide: list = ()) -> str:
    out = []
    if wide:
        out.append("Learned over all your projects:\n" + "\n".join(f"- {t}" for t in wide))
    if rules:
        out.append("Learned in this project:\n" + "\n".join(f"- {t}" for t in rules))
    return "Atlas wrote these rules after commands and edits failed; they never replace a gate, a check or the user's words.\n" + "\n".join(out) if out else ""


def _shown(root, data: dict, ids: list) -> list:
    """The texts of these rules that are said out loud: not one that corrects the command by itself."""
    rules = [data["rules"].get(i) for i in ids]
    return [r["text"] for r in rules if r and r["state"] in LIVE and not lint(r["text"]) and not (r["method"] == "do" and _corrects() and _habit_on(root, "correct"))]


def _habit_on(root, habit: str) -> bool:
    data, trusted = load(root)
    return trusted and habit not in (data.get("off") or [])


def corrections(root, session: str, every: bool = False) -> list:
    """[(what cannot run, what runs in its place)] by the rules this session started with; `every`: by all that are live."""
    if not _habit_on(root, "correct"):
        return []
    out = {}
    for store in (EVERYWHERE, root):
        if not store_path(store).exists():
            continue
        data, trusted = load(store)
        ids = data["rules"] if every else _arms(store, session).get("on") or []
        for rid in ids if trusted else []:
            rule = data["rules"].get(rid)
            f = data["failures"].get(rule["key"]) if rule else None
            if f and rule["method"] == "do" and rule["state"] in LIVE and _can_correct(f) and not lint(rule["text"]) and fits(root, f["fix"], store == root) and _hash(_place(root)) not in rule.get("not_in", []):
                first = f["fix"].split(" ")[0]
                out[f["bad"]] = os.path.join(_place(root), f["fix"]) if "/" in first and not first.startswith(("/", "~")) else f["fix"]
    return [(bad, fix) for bad, fix in out.items() if not re.search(r"[^\w./@+~ :-]", fix)]


def _draw(root, session: str, room: list, here: str = "") -> tuple[list, list]:
    """This session's (with, without) of one store's rules, written down. `room`: [rules, characters] still free."""
    data, trusted = load(root)
    if not trusted:
        return [], []
    # trials first, or a full list would keep them from being seen; then the owner's; the other kept ones take turns
    picked = sorted(((i, r) for i, r in data["rules"].items() if r["state"] in LIVE and not lint(r["text"]) and here not in r.get("not_in", ())
                     and (not here or fits(here, data["failures"].get(r["key"], {}).get("fix", "")))),
                    key=lambda x: (x[1]["state"] == "kept", x[1].get("by") != "owner", _hash(session + x[0])))
    on, off = [], []
    for rid, rule in picked:
        quiet = rule["method"] == "do" and _corrects()
        if not quiet:
            room[0] -= 1
            room[1] -= len(rule["text"])
        if room[0] < 0 or room[1] < 0:
            break  # decided before the arm is: a rule there is no room for counts in neither
        known = rule["method"] == "do" and _absent(data["failures"].get(rule["key"], {}))  # no session has to go without to check that
        (off if not known and rule.get("by") != "owner" and _arm(session, rid, rule["state"]) == "off" else on).append(rid)
    if on or off:
        path, arms = _arms_file(root, session), {"on": on, "off": off, "at": int(time.time())}
        _write(path, dict(arms, sig=_sign(root, arms)))
        for old in sorted(path.parent.glob("*.json"), key=lambda p: p.stat().st_mtime)[:-RUN_FILES_CAP]:
            old.unlink(missing_ok=True)
    return on, off


def start(root, session: str) -> dict:
    """Session start: settle, pick this session's rules and write down its arms. {text, habits, on, off, moves}"""
    import atlas_habits

    none = {"text": "", "habits": "", "on": [], "off": [], "moves": []}
    if not enabled() or not session:
        return none
    again = _arms(root, session) or _arms(EVERYWHERE, session)
    moves = [] if again else settle(root)  # the same session again (resume, compaction): its arms stay
    data, trusted = load(root)
    if not trusted:
        return none
    if again:
        drawn = [(a.get("on") or [], a.get("off") or []) for a in (_arms(EVERYWHERE, session), _arms(root, session))]
    else:
        room, here = [SHOW_RULES, SHOW_CHARS], os.path.realpath(root)
        wide = _draw(EVERYWHERE, session, room, here) if store_path(EVERYWHERE).exists() else ([], [])
        drawn = [wide, _draw(root, session, room)]
    told = block(_shown(root, data, drawn[1][0]), _shown(root, load(EVERYWHERE)[0], drawn[0][0]))
    try:
        habits = atlas_habits.block(root, data)
    except Exception:  # noqa: BLE001 -- odd history costs the lines, not the rules
        habits = ""
    return {"text": told, "habits": habits, "on": ["e:" + i for i in drawn[0][0]] + drawn[1][0], "off": ["e:" + i for i in drawn[0][1]] + drawn[1][1], "moves": moves}


def notice(moves: list) -> str:
    """One line for the person when a rule was kept or dropped; a new trial is quiet."""
    told = [f"{'now keeps' if m['to'] == 'kept' else 'dropped'} the rule \"{m['text']}\" ({m['why']})" for m in moves if m["to"] in ("kept", "dropped")]
    return "Atlas " + "; ".join(told) if told else ""


# ---------------------------------------------------------------- the owner's side


def act(root, verb: str, rid: str) -> str:
    """keep, drop, pause, resume or undo one rule on the owner's word. Returns an error, or ""."""
    if not is_owner():
        return NOT_THE_OWNER
    if rid.startswith("learned:"):
        import atlas_moves

        return atlas_moves.act(root, verb, rid)
    if rid.startswith("e:"):
        root, rid = EVERYWHERE, rid[2:]
    with _lock(root):
        data, trusted = load(root)
        if not trusted:
            return "the learning file was changed outside Atlas; trust it first"
        rule = data["rules"].get(rid)
        if not rule:
            return f"no rule {rid}"
        failure = data["failures"].get(rule["key"], {})
        rule["used"] = data["count"]  # a trial the owner starts again has its time again
        if verb == "undo":
            last = next((h for h in reversed(rule["history"]) if not h.get("undone") and not h.get("undo")), None)
            if not last or not last["from"]:
                return "nothing to undo"
            last["undone"] = True
            arms = last.pop("arms", None)
            step = _move(rule, last["from"], "you took it back", "owner")
            step["undo"] = True
            del step["arms"]
            rule["by"] = "owner" if last["from"] == "kept" else ""  # taking back a move of Atlas is a word of its own
            if arms:
                rule["on"], rule["off"], rule["by"] = arms
            failure.pop("closed", None)
        else:
            state = {"keep": "kept", "drop": "dropped", "pause": "paused", "resume": "trial"}[verb]
            owners = (rule.get("by") if verb == "keep" else rule["history"][-1]["by"]) == "owner"
            if state == rule["state"] and (owners or verb in ("pause", "resume")):
                return f"it is already {state}"
            if verb == "drop":
                failure["closed"] = True  # no other wording for it either, until the owner takes it up again
            elif verb != "pause":
                failure.pop("closed", None)
            _move(rule, state, "you said yes to it" if rule["state"] == "proposed" and verb == "resume" else {"keep": "you kept it", "drop": "you dropped it", "pause": "you paused it", "resume": "you put it back on trial"}[verb], "owner")
            rule["by"] = "owner" if verb == "keep" else ""
        _save(root, data)
    return ""


def propose(root, key: str, text: str, by: str = "model") -> str:
    """A rule written by the person's model or the person. Theirs goes on trial; a model's waits for their yes.
    Returns an error, or ""."""
    if not is_owner():
        return NOT_THE_OWNER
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
        if any(r["key"] == key and r["state"] in (*LIVE, "proposed") for r in data["rules"].values()):
            return "this failure already has a rule"
        if not _add_rule(data, key, text, "model", by, "trial" if by == "owner" else "proposed"):
            return "this rule was tried before"
        data["failures"][key].pop("closed", None)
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
    """Take over a store Atlas did not write, or start over. The owner's click only."""
    import atlas_moves

    if not is_owner():
        return NOT_THE_OWNER
    atlas_moves.trust(root, fresh)
    with _lock(root):
        data = _empty() if fresh else _read(root)
        if data is None:
            return "the learning file cannot be read; it can only be started over"
        data["rules"] = {i: r for i, r in data["rules"].items() if not lint(r.get("text", ""))}
        _save(root, data)
    return ""


def switch(root, habit: str, on: bool) -> str:
    """One of the things Atlas does differently here (atlas_habits.HABITS), on or off, by the owner."""
    import atlas_habits

    if not is_owner():
        return NOT_THE_OWNER
    if habit not in atlas_habits.HABITS:
        return f"no habit {habit}"
    with _lock(root):
        data, trusted = load(root)
        if not trusted:
            return "the learning file was changed outside Atlas; trust it first"
        data["off"] = sorted({*(data.get("off") or [])} - {habit} | (set() if on else {habit}))
        _save(root, data)
    return ""


def git_moved(root) -> bool:
    """HEAD is not the commit the history of this project was last worked out for. Two file reads, no git."""
    try:
        git = os.path.join(_place(root), ".git")
        if os.path.isfile(git):  # a worktree
            git = os.path.join(_place(root), Path(git).read_text(encoding="utf-8").partition("gitdir: ")[2].strip())
        head = Path(git, "HEAD").read_text(encoding="utf-8").strip()
        ref = head.partition("ref: ")[2]
        shared = Path(git, "commondir")
        base = os.path.join(git, shared.read_text(encoding="utf-8").strip()) if shared.exists() else git
        now = Path(base, ref).read_text(encoding="utf-8").strip() if ref else head
        return json.loads((_folder(root) / "history.json").read_text(encoding="utf-8")).get("head") != now
    except (OSError, ValueError):
        return os.path.exists(os.path.join(_place(root), ".git"))


def look_back(root, near: str = "") -> int:
    """Read the earlier sessions of this project once, so that a project Atlas knows for weeks does not start from
    nothing. Counts failures and checks; a rule still gets its own trial. Returns how many were read."""
    import atlas_habits

    data, trusted = load(root)
    if trusted and atlas_habits.on(data, "along"):
        atlas_habits.history(root)  # so that no commit waits for it
    if not trusted or data.get("looked"):
        return 0
    with _lock(root):
        data, _ = load(root)
        data["looked"] = True  # first: a session that cannot be read must not be tried at every start
        _save(root, data)
    n = 0
    for path in atlas_habits.past_transcripts(root, near):
        n += observe(root, Path(path).stem, path)
    return n


def suggest(root, on: bool) -> str:
    if not is_owner():
        return NOT_THE_OWNER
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
    if rule["history"][0]["to"] == "kept":
        return 1  # no trial: only what showed it
    return arms["on"][1] + arms["off"][1]


def picture(root) -> dict:
    """Everything the screens show, worked out here so no screen does its own math."""
    import atlas_habits
    import atlas_moves

    data, trusted = load(root)
    trusted = trusted and atlas_moves.sound(root)
    wide, sound = load(EVERYWHERE)
    rules = []
    for scope, store, rid, r in [("project", data, i, r) for i, r in data["rules"].items()] + [(EVERYWHERE, wide, "e:" + i, r) for i, r in wide["rules"].items() if sound]:
        t = tally(r)
        f = store["failures"].get(r["key"]) or {}
        proof = r.get("proof") if r["state"] == "kept" or r["state"] == "dropped" and not t["on"][1] + t["off"][1] else None
        rules.append({"id": rid, "scope": scope, "projects": max(1, len(f.get("projects") or [])), "spread": f.get("why", ""), "here": _hash(_place(root)) not in r.get("not_in", []), "text": r["text"], "state": r["state"], "method": r["method"], "about": f.get("title", r["key"]), "on": (proof or t)["on"], "off": (proof or t)["off"], "since": {"on": t["on"], "off": t["off"]} if proof else None,
                      "p": round(rarer(*(proof or t)["on"], *(proof or t)["off"]), 3), "by": r.get("by", ""), "made": r["made"], "at": r["history"][-1]["at"], "why": r["history"][-1]["why"], "history": [{k: h[k] for k in ("at", "from", "to", "why", "by")} for h in r["history"]]})
    order = {"proposed": 0, "trial": 1, "kept": 2, "paused": 3, "dropped": 4}
    rules.sort(key=lambda r: (order[r["state"]], -r["at"]))
    can_help = set(stuck(data))
    live = {r["key"]: "e:" + i for i, r in wide["rules"].items() if sound and r["state"] in LIVE} | {r["key"]: i for i, r in data["rules"].items() if r["state"] in (*LIVE, "proposed")}
    failures = [{"key": k, "title": f["title"], "fix": f["fix"], "failed": sum(f["seen"].values()), "sessions": len(f["seen"]), "recent": list(f["seen"].values())[-20:],
                 "rule": live.get(k, ""), "stuck": k in can_help, "closed": bool(f.get("closed"))} for k, f in data["failures"].items()]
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
    return {"file": str(store_path(root)), "on": enabled(), "trusted": trusted, "suggest": bool(data.get("suggest")), "rules": rules, "failures": failures, "methods": ways, "habits": atlas_habits.picture(root, data) if trusted else [], "buttons": atlas_moves.buttons(root) if trusted else [],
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
    for verb in ("on", "off"):
        sub.add_parser(verb, help="one of: checks, along, correct, buttons").add_argument("habit")
    sub.add_parser("trust")
    sub.add_parser("reset")
    sub.add_parser("lookback").add_argument("--near", default="")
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
            print(f"{r['id']:<10}  {r['state']:<8} {'all projects  ' if r['scope'] == EVERYWHERE else ''}with it {r['on'][0]}/{r['on'][1]} failed, without {r['off'][0]}/{r['off'][1]}  {r['text']}")
        for f in pic["failures"]:
            if not f["rule"]:
                print(f"{'':8}  {'stuck' if f['stuck'] else 'seen':<8} {f['failed']} of {f['sessions']} sessions  {f['title']}")
        for h in pic["habits"]:
            print(f"{h['id']:<10}  {'on' if h['on'] else 'off':<8} {h['title']}: {h['why']}")
        for b in pic["buttons"]:
            print(f"{b['id']:<10}  {'on' if b['on'] else 'dropped':<8} {'all projects  ' if b['everywhere'] else ''}button \"{b['label']}\", asked {b['times']} times: {b['text']}")
        if not pic["rules"] and not pic["failures"]:
            print("Nothing learned yet: no failure has come back.")
        return 0
    if a.cmd == "ask":
        print(json.dumps(ask(root, a.key)))
        return 0
    if a.cmd != "lookback":
        owner(root, without_root(argv))
    error = {
        "propose": lambda: propose(root, a.key, a.text, a.by),
        "suggest": lambda: suggest(root, a.to == "on"),
        "on": lambda: switch(root, a.habit, True),
        "off": lambda: switch(root, a.habit, False),
        "lookback": lambda: "" if look_back(root, a.near) + 1 else "",
        "trust": lambda: trust(root),
        "reset": lambda: trust(root, fresh=True),
    }.get(a.cmd, lambda: act(root, a.cmd, a.id))()
    print(error or "ok")
    return 1 if error else 0


if __name__ == "__main__":
    sys.exit(main())
