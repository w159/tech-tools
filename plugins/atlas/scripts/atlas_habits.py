#!/usr/bin/env python3
"""atlas_habits: what Atlas does differently in this project, worked out from what happened in it.

  checks   The commands that ran green here, how long each takes and whether it covers everything. The session starts
           with them and with when to run which: a check of 4 seconds after each edit, one of 7 minutes once, in the
           background. The phase gate's plan call names the project's own test command.
  along    Files that change together, mined from git history: "a change under api/ came with docs/api.md in 12 of 13
           commits". Only pairs that also held in the newest quarter of the history, which the mining does not see. The
           agent hears about one at the commit that leaves it out.
  correct  A command that cannot run here is corrected before it runs, when the same program is known to run another way
           (`pytest` -> `uv run pytest`). On Pi only: other harnesses ask the owner by command, and a corrected one
           would answer for them.
  buttons  scripts/atlas_moves.py.

Nothing here opens a gate: a check is still run and judged as before, `correct` only changes how a test, lint or
language program is started, and names from the repository are used only when they are plain file and program names.
The owner switches each habit off with `atlas_learn.py off <habit>` or in /atlas-learn. Docs: docs/architecture/learning-loop.md.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import atlas_learn as learn
from atlas_lazyre import lre

HABITS = {
    "checks": "Runs this project's own checks, by how long they take",
    "along": "Says which files usually change together",
    "correct": "Corrects commands that cannot run here",
    "buttons": "Orders and words the quick buttons by what you do here",
}
SEEN_CAP, CHECKS_CAP = 40, 40
BLOCK_CAP = 620
# how long a check may take to be run after each edit, or at the end of a step; anything longer runs once
SOON, STEP = 12, 75

# ---------------------------------------------------------------- checks

_KIND = (
    ("types", lre(r"^(?:type-?check|tsc|tsgo|mypy|pyright|types)$", re.I)),
    ("lint", lre(r"^(?:lint|eslint|biome|ruff|shellcheck|actionlint|golangci-lint|clippy|flake8|vet)$", re.I)),
    ("test", lre(r"^(?:t|tests?|pytest|unittest|vitest|jest|mocha|ava|tox|nox|nextest|playwright)$", re.I)),
    ("all", lre(r"^(?:checks?|gate|verify|validate|ci|precommit|pre-commit)$", re.I)),
    ("build", lre(r"^(?:build|compile|xcodebuild)$", re.I)),
)
_SCRIPT = lre(r"(?:^|/)(?:run[-_])?([a-z]+)(?:[-_.][\w.-]*)?\.(?:sh|py|ts|js|mjs|ps1)$", re.I)
_ONE = frozenset({"-k", "-t", "-m", "--testNamePattern", "-run", "--run", "--filter", "--grep", "-g", "--only-testing"})  # it runs only some tests
_NO_CHECK = frozenset({"--help", "-h", "--version", "--collect-only", "--co", "--watch", "-c", "-e", "-n", "--fix", "--write", "--exit-zero", "--no-run", "--passWithNoTests", "--if-present", "--list",
                       "--dry-run", "--show-config", "--showConfig", "--init", "-u", "--updateSnapshot", "--update-snapshots", "--snapshot-update", "--fix-only", "--unsafe-fixes", "--allow-no-tests", "--pass-with-no-tests"})
# options that change what is printed or how fast it runs; any other one makes it another check
_SAME = lre(r"^(?:-q+|-v+|-x|-s|--quiet|--verbose|--silent|--maxfail|--tb|--bail|--color|--colour|--no-color|--no-header|--durations|--reporters?|--pretty|--noEmit|-r\w*|--no-summary|--ci|--workspace|--all-targets|--all-features|-j\d*|--jobs|--parallel|--cov[\w-]*|--strict)(?:=|$)")
_TOOLS = frozenset({"make", "just", "cargo", "go", "swift", "dotnet", "deno", "mvn", "gradle", "gradlew", "ruff", "biome"})


# a script that changes something is no check, whatever its name begins with
_ACTS = lre(r"(?:^|[:_.\-/])(?:deploy|push|publish|release|ship|fix|write|update|updat\w*|snapshots?|clean|prod(?:uction)?|install|watch|seed|migrate|apply|upload|send|sync|commit|tag|rollback|reset|delete|remove|dev|serve|start)(?:$|[:_.\-])", re.I)


def _kind_of(word: str) -> str:
    if _ACTS.search(word):
        return ""
    base = re.split(r"[:_-]", word)[0] if not word.startswith("-") else ""
    return next((k for k, rx in _KIND if rx.match(word) or base and k != "build" and rx.match(base)), "")


def check_of(words: list, root=None) -> tuple | None:
    """(kind, form, one) for a command that checks the work: its words without options, a file as <file>. `one`: it
    covers a part only. None when it checks nothing."""
    if not words or _NO_CHECK.intersection(words) and words[:2] != ["swift", "test"]:
        return None
    n = 1
    while n < len(words) and (learn._LAUNCHER.match(os.path.basename(words[n - 1])) or words[n - 1] in ("bash", "sh", "zsh")) and (words[n] == "-m" or not words[n].startswith("-")):
        n += 1
    name = os.path.basename(words[n - 1])
    kind = _kind_of(name) if not learn._LAUNCHER.match(name) else ""
    if name in _TOOLS or learn._RUNNERS.match(words[0]) and not kind:
        sub = next((w for w in words[1:] if not w.startswith("-") and w != "run"), "")
        kind = ("lint" if name in ("ruff", "biome") else "types") if sub == "check" and name in ("ruff", "biome", "cargo", "deno") else _kind_of(sub)
        n = words.index(sub) + 1 if kind else n
        if name == "ruff" and sub == "format" and "--check" in words:
            kind, n = "lint", words.index(sub) + 1
    if any(_ACTS.search(w) for w in words[:n]):
        return None
    m = _SCRIPT.search(words[n - 1])
    if not kind and m:
        kind = _kind_of(m.group(1))
    if not kind:
        return None
    form, one, skip = list(words[:n]), False, False
    for w in words[n:]:
        if skip:
            skip = False
        elif w.split("=")[0] in _ONE:
            one, skip = True, "=" not in w
        elif w.startswith("-"):
            if not _SAME.match(w):
                form.append(w)
        elif re.search(r"\.\w{1,5}(?:::.*)?$", w) or "::" in w or re.match(r"^[\w.]+\.[\w.]+$", w):
            one = True
            if "<file>" not in form:
                form.append("<file>")
        else:
            form.append(w)
    return kind, " ".join(form), one


def _runs(transcript_path: str, root):
    """(directory, words, green, seconds) of each shell command of a session, one by one, that ran on its own or as the
    last part of a line: the exit code and the time of a longer line are those of its parts together."""
    import gate_rerun as gr

    for tool, given, output, is_error, ran, secs in learn._tool_calls(transcript_path):
        if tool not in gr.SHELL_TOOLS or not ran or given.get("run_in_background") or "Command running in background" in output[:200]:
            continue
        for command in gr.shell_commands(tool, given):
            if "<<" in command or "||" in command or re.search(r"(?<!&)&(?!&)\s*$", command):
                continue
            began = os.path.relpath(os.path.realpath(str(given.get(learn.WHERE) or root)), os.path.realpath(root))
            if began.startswith(".."):
                continue  # another project's
            where, parts = "" if began == "." else began, []
            for seg in gr._segments(command):
                cd = re.match(r"^\s*cd\s+([\w./@+-]+)\s*$", seg)
                if cd and not parts and not cd.group(1).startswith(("/", "..")):
                    where = os.path.normpath(os.path.join(where, cd.group(1)))
                elif seg.strip():
                    parts.append(seg)
            if len(parts) == 1 and not re.search(r"(?<!\|)\|(?!\|)", re.sub(r"\|\s*(?:tail|head|cat)\b[^|]*$", "", parts[0])):
                words = learn._words(re.split(r"\s(?:2>|>|<|\|)", parts[0])[0].strip())
                piped = "|" in parts[0]  # `| tail` hides the exit code
                if words:
                    yield where, words, not is_error and not learn._EXIT.match(output), output if piped else "", secs


_WENT_WRONG = lre(r"\bError \d|\bFAILED\b|\bFAIL\b|^\s*(?:error|fatal|panic)\b|\*\*\* |npm (?:ERR!|error)|exited with code [1-9]|Traceback", re.M | re.I)


def session_checks(transcript_path: str, root) -> dict:
    """{form: {kind, cmd, one, green, secs}} of the checks a session ran; the last run of each counts."""
    import atlas_quality

    out = {}
    for where, words, green, piped, secs in _runs(transcript_path, root):
        found = check_of(words, root)
        cmd = learn._plain(words)
        if not found or not cmd or learn._could_not_run([words], "Exit code 127\n" + piped if piped else ""):
            continue
        if piped:
            counts = atlas_quality.parse_counts(piped)
            green = found[0] == "test" and bool(counts and not counts["failed"] and counts["passed"]) and not _WENT_WRONG.search(piped)
        kind, form, one = found
        into = f"cd {where} && " if where and where != "." else ""
        if one:
            cmd = learn._plain([w for w in words if w in form.split(" ") or w.startswith("-") and w not in _ONE]) + (" <file>" if "<file>" in form else "")
            if "<file>" not in form:
                continue  # one test by its name says nothing about the next session
        old = out.get(into + form)
        short = old["cmd"] if old and len(old["cmd"]) <= len(into + cmd) else into + cmd
        out[into + form] = {"kind": kind, "cmd": short, "one": one, "green": int(green), "secs": secs if green and secs is not None else old["secs"] if old else None}
    return out


def note_checks(data: dict, sid: str, found: dict) -> None:
    """Puts one session's checks into the store."""
    kept = data.setdefault("checks", {})
    for form, row in found.items():
        c = kept.setdefault(form, {"kind": row["kind"], "cmd": row["cmd"], "one": row["one"], "seen": {}})
        if row["green"] and len(row["cmd"]) <= len(c["cmd"]):
            c["cmd"] = row["cmd"]
        c["seen"].pop(sid, None)
        c["seen"][sid] = [row["green"], round(row["secs"], 1) if row["secs"] is not None else None]
        c["seen"] = dict(list(c["seen"].items())[-SEEN_CAP:])
        c["at"] = data["count"]
    for form in sorted(kept, key=lambda k: kept[k]["at"])[: max(0, len(kept) - CHECKS_CAP)]:
        del kept[form]


def _median(values: list) -> float:
    values = sorted(values)
    return values[len(values) // 2] if values else 0.0


def checks(data: dict) -> list:
    """[{cmd, kind, secs, whole, one, runs}]: for each kind the one that is used, then the one that covers everything,
    then how one test file is run. Only what ran green in two sessions or more, and lately."""
    rows = []
    for c in (data.get("checks") or {}).values():
        green = [r for r in c["seen"].values() if r[0]]
        if len(green) >= 2 and data["count"] - c["at"] < 25:
            rows.append({"cmd": c["cmd"], "kind": c["kind"], "secs": _median([r[1] for r in green if r[1] is not None]), "one": c["one"], "runs": len(green), "whole": False})
    full = [r for r in rows if not r["one"]]
    out = []
    for kind in ("test", "types", "lint"):
        best = max((r for r in full if r["kind"] == kind), key=lambda r: (r["runs"], -r["secs"]), default=None)
        if best:
            out.append(best)
    wide = max((r for r in full if r["kind"] in ("test", "all")), key=lambda r: (r["kind"] == "all", r["secs"]), default=None)
    if wide:
        wide["whole"] = True
        if wide not in out:
            out.append(wide)
    one = max((r for r in rows if r["one"] and r["kind"] == "test"), key=lambda r: r["runs"], default=None)
    return out + ([one] if one else [])


def _span(secs: float) -> str:
    return f"{max(1, round(secs))} s" if secs < 90 else f"{round(secs / 60)} min"


def _when(c: dict) -> str:
    if c["one"]:
        return "for one test file"
    if c["secs"] > STEP:
        return "once before the commit, in the background"
    return "after each edit" if c["secs"] <= SOON else "at the end of a step"


# ---------------------------------------------------------------- git history

_NAME = lre(r"^[\w.@+-]+(?:/[\w.@+-]+)*$")
_COMMITS, _BIG = 400, 40  # commits looked at, and files above which a commit says nothing about what belongs together
_SURE, _HELD = 0.8, 0.75
_CONVENTIONAL = lre(r"^(feat|fix|docs|chore|test|refactor|perf|build|ci|style|release|revert)(\([\w./ ,-]{1,30}\))?!?: \S")


def _git(root, *args) -> str:
    try:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=6, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}, errors="replace")
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout if r.returncode == 0 else ""


def _under(files: set) -> set:
    """Every folder these files are in, the whole repository as "", and the files themselves."""
    out = {""}
    for f in files:
        parts = f.split("/")
        out.update("/".join(parts[:i]) + "/" for i in range(1, min(len(parts), 4)))
        out.add(f)
    return out


def _counted(commits: list, wanted=None) -> dict:
    """{(when, also): (n, of)}: of the commits that changed something else under `when`, how many changed `also`."""
    changed, with_, alone = {}, {}, {}
    often = {}
    for files in commits:
        for f in files:
            often[f] = often.get(f, 0) + 1
    targets = {a for _, a in wanted} if wanted is not None else {f for f, n in often.items() if n >= 5}
    for files in commits:
        places = _under(files)
        for w in places:
            changed[w] = changed.get(w, 0) + 1
        for also in files & targets:
            rest = _under(files - {also}) if len(files) > 1 else set()
            for w in places:
                bag = with_ if w in rest else alone
                bag[(w, also)] = bag.get((w, also), 0) + 1
    return {k: (n, changed[k[0]] - alone.get(k, 0)) for k, n in with_.items()}


def _tellable(name: str) -> bool:
    """A file name is somebody's text: one that is long, or that says what no rule may say, is not repeated to a model."""
    return len(name) <= 80 and all(len(p) <= 40 for p in name.split("/")) and not learn.lint(re.sub(r"[/_.+@-]+", " ", name).strip() or "x") and not learn.lint(name)


def mine(commits: list) -> list:
    """[{when, also, n, of}] from commits newest first: found in the older three quarters, and true in the newest quarter."""
    cut = len(commits) // 4
    newest, older = commits[:cut], commits[cut:]
    found = {k: v for k, v in _counted(older).items() if v[1] >= 6 and v[0] >= _SURE * v[1] and k[0] != k[1]}
    held = _counted(newest, found)
    spots = {}
    for files in newest:
        for w in _under(files):
            spots[w] = spots.get(w, 0) + 1
    good = {}
    for (when, also), (n, of) in found.items():
        hn, ho = held.get((when, also), (0, spots.get(when, 0)))
        if ho >= 3 and hn >= _HELD * ho and _NAME.match(also) and (not when or _NAME.match(when.rstrip("/"))):
            good.setdefault(also, []).append({"when": when, "also": also, "n": n + hn, "of": of + ho})
    out = []
    for pairs in (p for also, p in good.items() if _tellable(also)):
        pairs.sort(key=lambda p: (p["when"].count("/") + (not p["when"].endswith("/") and p["when"] != "") * 9, p["when"]))
        kept = []  # the widest place that holds; a folder inside it adds nothing
        for p in pairs:
            if not any(p["when"].startswith(k["when"]) for k in kept):
                kept.append(p)
        out += kept[:3]
    return sorted(out, key=lambda p: -p["of"])[:12]


def history(root, stale_ok: bool = False) -> dict:
    """{head, along, branch, commit}, worked out again only when HEAD moved. `stale_ok`: somebody waits, and what was
    worked out some commits ago is as good."""
    head = _git(root, "rev-parse", "HEAD").strip()
    none = {"head": head, "along": [], "branch": "", "commit": ""}
    if not head:
        return none
    path = learn._folder(root) / "history.json"
    try:
        old = learn.json.loads(path.read_text(encoding="utf-8"))
        if learn._signed(root, old) and (stale_ok or old.get("head") == head):
            return old
    except (OSError, ValueError):
        pass
    commits, subjects = [], []
    for part in _git(root, "log", f"-{_COMMITS}", "--no-merges", "--name-only", "--pretty=format:%x01%s").split("\x01")[1:]:
        subject, *files = part.split("\n")
        subjects.append(subject)
        named = {f for f in files if f}
        if 0 < len(named) <= _BIG:
            commits.append(named)
    tree = set(_git(root, "ls-files").split("\n"))
    styled = [m for m in map(_CONVENTIONAL.match, subjects[:30]) if m]
    branches = {b.split("/", 1)[-1] for b in _git(root, "for-each-ref", "--format=%(refname:short)", "refs/heads", "refs/remotes/origin").split("\n") if b}
    out = {
        "head": head, "along": [p for p in mine(commits) if p["also"] in tree and _tellable(p["when"])],
        "branch": next((b for b in ("develop", "development", "dev") if b in branches or f"origin/{b}" in branches), ""),
        # the form alone: a subject is somebody's text and is not repeated to a model
        "commit": f"{styled[0].group(1)}{styled[0].group(2) or ''}: ..." if len(styled) >= 5 and len(styled) >= 0.7 * len(subjects[:30]) else "",
    }
    learn._write(path, dict(out, sig=learn._sign(root, out)))
    return out


def left_behind(root, files: list) -> list:
    """The pairs of `along` that these changed files leave half done."""
    names = set(files)
    return [p for p in history(root, stale_ok=True)["along"] if p["also"] not in names and any(f.startswith(p["when"]) for f in names)]


def _say_pair(p: dict) -> str:
    return f"`{p['also']}` ({p['n']} of {p['of']} commits" + (f" under `{p['when']}`)" if p["when"] else ")")


# ---------------------------------------------------------------- what the session is told and what is corrected


def on(data: dict, habit: str) -> bool:
    return habit not in (data.get("off") or [])


def block(root, data: dict) -> str:
    """The lines for the session start, "" when nothing was measured yet. Files that go together are not in it: they
    matter at the commit, and are told there."""
    found = checks(data) if on(data, "checks") else []
    out = []
    for c in found:
        line = f"`{c['cmd']}` ({_span(c['secs'])}): {_when(c)}"
        if sum(map(len, out)) + len(line) < BLOCK_CAP - 150:
            out.append(line)
    return "Checks that ran green in this project (measured by Atlas; no gate asks for less because of it): " + "; ".join(out) + "." if out else ""


def plan_check(root) -> str:
    """The project's own test command for the phase gate's plan call: one file when that is known, "" when nothing is."""
    if not learn.enabled():
        return ""
    data, trusted = learn.load(root)
    if not trusted or not on(data, "checks"):
        return ""
    tests = [c for c in checks(data) if c["kind"] == "test"]
    return next((c["cmd"] for c in tests if c["one"]), tests[0]["cmd"] if tests else "")


def _bare(command: str) -> str:
    """The command with everything quoted, and every line after a heredoc opens, blanked out, same length."""
    cut = command.find("<<")
    if cut >= 0:
        end = command.find("\n", cut)
        cut = len(command) if end < 0 else end
    head = command if cut < 0 else command[:cut]
    masked = re.sub(r"'[^']*'|\"(?:\\.|[^\"\\])*\"|\\.", lambda m: "\0" * len(m.group(0)), head, flags=re.S)
    masked = re.sub(r"['\"].*", lambda m: "\0" * len(m.group(0)), masked, flags=re.S)  # a quote left open
    return masked + "\0" * (len(command) - len(head))


def _swap(command: str, bad: str, fix: str) -> str:
    """`bad` replaced by `fix` wherever it starts a command."""
    rx = re.compile(r"(?:^|&&|\|\||[;|(\n])[ \t]*(?:\w+=[\w./:-]*[ \t]+)*(" + re.escape(bad) + r")(?=[ \t;|&)\n]|$)")
    out, at = [], 0
    for m in rx.finditer(_bare(command)):
        out += [command[at: m.start(1)], fix]
        at = m.end(1)
    return "".join(out) + command[at:]


# where a word is not simply the start of a command, or where the shell may find the program after all
_LEAVE = lre(r"\$\(|`|\$'|#|\bcase\b|=\(|\[\[|\(\)|\w[ \t]+\(|[<>]\(|\bactivate\b|\bPATH=|\bconda\b|\balias\b|\bfunction\b")


def correct(root, session: str, command: str) -> tuple[str, list]:
    """(the command as it can run here, [what was changed]) by the rules this session has."""
    done = []
    if len(command) > 20_000 or _LEAVE.search(command):
        return command, done
    for bad, fix in learn.corrections(root, session):
        new = _swap(command, bad, fix)
        # the check named to the phase gate has to be the one that will run
        new = re.sub(r"(atlas_phase\.py\b[^\n]*?--(?:check|cmd)[ =])(['\"])(.*?)\2", lambda m: m.group(1) + m.group(2) + _swap(m.group(3), bad, fix) + m.group(2), new)
        if new != command:
            done.append((bad, fix))
            command = new
    return command, done


def _committing(command: str) -> bool:
    return bool(re.search(r"(?:^|[;&|\n(])[ \t]*git(?:[ \t]+-[cC][ \t]+\S+)*[ \t]+commit\b", _bare(command)))


def at_shell(root, session: str, command: str, corrects: bool) -> tuple[str | None, str]:
    """(corrected command or None, what the agent is told) before a shell command runs."""
    if not learn.enabled() or not learn._home().is_dir():
        return None, ""
    new, said = command, []
    if corrects:
        new, done = correct(root, session, command)
        said += [f"[atlas] `{bad}` does not run on this machine; Atlas ran `{fix}` in its place. Use that from now on." for bad, fix in done]
    if _committing(command) and not re.search(r"\bgit[ \t]+(?:-\S+[ \t]+\S+[ \t]+)*-C\b|\b(?:cd|pushd)\b|--git-dir|GIT_DIR|--work-tree", _bare(command)):
        data, trusted = learn.load(root)
        mark = learn._folder(root) / "sessions" / f"{learn._hash(session)}.along"
        if trusted and on(data, "along") and not mark.exists():
            files = [f for f in _git(root, "status", "--porcelain", "-uall").split("\n") if f]
            pairs = left_behind(root, [f[3:].split(" -> ")[-1].strip('"') for f in files])[:3]
            if pairs:
                mark.parent.mkdir(parents=True, exist_ok=True)
                mark.touch()
                said.append("[atlas] Files that usually change with these and did not: " + ", ".join(_say_pair(p) for p in pairs) + ". Update each one this work affects.")
    return new if new != command else None, "\n".join(said)


def picture(root, data: dict) -> list:
    """[{id, title, why, on}] for the learning screen."""
    found, pairs = checks(data), history(root)["along"]
    fixes = [f"`{b}` -> `{f}`" for b, f in learn.corrections(root, "", every=True)]
    why = {
        "checks": "; ".join(f"{c['cmd']} ({_span(c['secs'])}): {_when(c)}" for c in found) or "no check ran green in two sessions yet",
        "along": ", ".join(_say_pair(p).replace("`", "") for p in pairs[:4]) or "no files that nearly always change together",
        "correct": ", ".join(fixes).replace("`", "") or "nothing to correct yet",
        "buttons": "by what you click and type at each moment",
    }
    return [{"id": k, "title": t, "why": why[k], "on": on(data, k)} for k, t in HABITS.items()]


def past_transcripts(root, near: str = "") -> list:
    """Transcripts of earlier sessions in this project, oldest first: Atlas's copies of Pi's, and those beside `near`."""
    home = Path(os.environ.get("ATLAS_HOME") or Path.home() / ".atlas")
    folders = {home / "pi-transcripts"} | ({Path(near).parent} if near else set())
    real, out = os.path.realpath(root), []
    for path in {p for d in folders if d.is_dir() for p in d.glob("*.jsonl")}:
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                cwd = next((m.group(1) for m in (re.search(r'"cwd":\s*"([^"]+)"', line) for _, line in zip(range(40), fh)) if m), "")
            where = os.path.realpath(cwd) if cwd else ""
            if where == real or where.startswith(real + os.sep):
                out.append((path.stat().st_mtime, str(path)))
        except OSError:
            continue
    return [p for _, p in sorted(out)][-30:]
