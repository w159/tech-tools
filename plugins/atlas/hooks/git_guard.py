#!/usr/bin/env python3
"""PreToolUse guard: protected branches, branch/worktree caps, PR policy (scripts/atlas_git.py).

What it decides, per tool call:
  Bash `git commit|merge|cherry-pick|revert|am` on a protected branch     -> on_protected policy
  Bash `git push` whose destination is a protected branch (or --all)     -> on_protected policy;
                                                                            a force push there: deny
  Bash `git checkout -b|switch -c|branch <new>|worktree add`              -> max_branches / max_worktrees
  Bash `gh pr create|new`, `hub pull-request`, `gh api POST .../pulls`    -> prs policy
  Bash `atlas_git.py allow <branch>`                                      -> deny until the owner approved it
  The same commands through `lean-ctx -c`, ctx_shell, ctx_execute, ctx_batch(_execute), ctx_call -> as in Bash
  (python/javascript code: only a literal argv or command string passed to a process call)
  MCP `*create_pull_request*`, Write `xd://github` {op: pr_create}        -> prs policy
  MCP `push_files|create_or_update_file|delete_file` on a protected branch -> on_protected policy
  Agent/Task with isolation "worktree"                                    -> max_worktrees

Commands are matched statically (bash_advisor._git_invocations): wrappers, sh -c, eval, `g=git; $g`,
`echo ... | sh`, find -exec and python -c os.system/subprocess are seen through. Not seen: a command
built at run time (substitution output, `eval "$x"`, a script written then run), other interpreters,
shell functions and aliases. Only real git pre-commit/pre-push hooks close those.

The decision is deny (Claude reads the reason) or nothing, never "ask": a permission prompt holds the run
open. An owner-only action is denied with the question to put, and passes once the session transcript
shows the owner approved that action (owner_answer.py). Fail-open: any error lets the call through, like
every atlas hook. ATLAS_GIT_GUARD=off disables it.
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
sys.path.insert(0, os.path.join(_HERE, "..", "scripts"))
import atlas_env  # noqa: E402

atlas_env.apply_store_env()
import atlas_hook_guard  # noqa: E402

_REASON_CLASSES = frozenset(
    ("protected", "cap", "pr", "branch", "worktree", "force", "unread", "other")
)
_COMMITTERS = {"commit", "merge", "cherry-pick", "revert", "am"}
_NO_COMMIT_FLAGS = {
    "--abort",
    "--quit",
    "--skip",
    "--dry-run",
    "--no-commit",
    "-n",
    "--show-current-patch",
}
_BRANCH_QUERY_FLAGS = {
    "-d",
    "-D",
    "--delete",
    "-m",
    "-M",
    "--move",
    "-c",
    "-C",
    "--copy",
    "--list",
    "-l",
    "-a",
    "-r",
    "--all",
    "--remotes",
    "--show-current",
    "--set-upstream-to",
    "-u",
    "--unset-upstream",
    "--contains",
    "--no-contains",
    "--merged",
    "--no-merged",
    "-v",
    "-vv",
    "--verbose",
    "--edit-description",
    "--format",
    "--sort",
    "--points-at",
    "--column",
    "--no-column",
}
_PUSH_VALUE_OPTS = {"-o", "--push-option", "--repo", "--receive-pack", "--exec"}
from atlas_lazyre import lre  # noqa: E402
_PR_TOOL = lre(
    r"(?i)(?:^|__)(?:create_pull_request(?:_with_copilot)?|pull_request_create|create_pr|pr_create)$"
)
_API_WRITE_TOOL = lre(
    r"(?i)(?:^|__)(?:push_files|create_or_update_file|delete_file)$"
)
_ATLAS_GIT = lre(r"atlas_git\.py$")


def _decision(kind: str, reason: str, reason_class: str = "other") -> dict:
    return {"decision": kind, "reason": reason, "reason_class": reason_class}


def _reason_class(v: dict) -> str:
    """The closed-enum reason class of a verdict (atlas_git.REASON_CLASSES); anything unmapped is other."""
    rc = v.get("reason_class")
    return rc if rc in _REASON_CLASSES else "other"


def _record(decision: str, v: dict) -> None:
    """hook.git_guard.<decision>.<reason class>: the one place a verdict is counted. Stdlib-only writer."""
    try:
        import atlas_analytics_hot

        atlas_analytics_hot.record(["hook.git_guard.%s.%s" % (decision, _reason_class(v))])
    except Exception:  # noqa: BLE001 -- telemetry never affects the verdict
        pass


def _strongest(verdicts: list) -> dict | None:
    return next((v for v in verdicts if v and v.get("decision") == "deny"), None)


def _owner(v: dict, payload: dict) -> dict:
    """Apply the owner's words from the session transcript to one verdict (hooks/owner_answer.py): an
    asked-and-answered or ordered action passes, a refused one does not."""
    key = v.get("ask_key")
    if not key and not v.get("granted"):
        return v
    import owner_answer
    from atlas_git import ASK_OWNER

    words = owner_answer.load(payload)
    verb = v.get("verb") or "allow"
    if v.get("granted"):
        # a grant never outlives a "don't", and a yes that named only a commit does not push through it
        if words and (words.refused(verb) or words.ended(verb)
                      or (verb == "push" and not words.approved(verb, v["ref"]))):
            return _decision("deny", "atlas git policy: the user did not approve this %s. %s" % (verb, ASK_OWNER),
                             "protected")
        return v
    if words is None:
        return dict(v, reason=v["reason"] + " No owner approval can be read here (a seat, or no session "
                    "transcript), so the owner runs it by hand.")
    if v.get("approvable") and words.approved(verb, key):
        if v.get("allow_cli"):
            try:
                owner_answer.record_approval(str(payload.get("session_id")), key,
                                             payload.get("transcript_path") or payload.get("session_file"))
            except Exception as exc:  # noqa: BLE001 -- no signed approval means the CLI refuses: say why
                return _decision("deny", "atlas git policy: the approval could not be signed (%s)." % exc, "protected")
        return {"decision": "allow", "reason": ""}
    return v


def _resolve_cwd(base: str, chdir: str | None) -> str:
    if not chdir:
        return base
    return (
        chdir if os.path.isabs(chdir) else os.path.normpath(os.path.join(base, chdir))
    )


def _push_targets(args: list, current: str | None, upstream: str | None) -> tuple:
    """(destination branch names, force, deletes) for `git push <args>`."""
    pos, force, delete, every = [], False, False, False
    i = 0
    while i < len(args):
        a = args[i]
        if a in _PUSH_VALUE_OPTS:
            i += 2
            continue
        if (
            a in ("-f", "--force")
            or a.startswith("--force-with-lease")
            or a == "--force-if-includes"
        ):
            force = True
        elif a in ("-d", "--delete"):
            delete = True
        elif a in ("--all", "--mirror", "--branches"):
            every = True
        elif not a.startswith("-"):
            pos.append(a)
        i += 1
    refspecs = pos[1:]
    targets = []
    for spec in refspecs:
        if spec.startswith("+"):
            force, spec = True, spec[1:]
        src, sep, dst = spec.partition(":")
        name = dst if sep else src
        if name in ("HEAD", "@") or (not sep and src in ("HEAD", "@")):
            name = current or ""
        name = name[len("refs/heads/") :] if name.startswith("refs/heads/") else name
        if name and not name.startswith("refs/tags/"):
            targets.append(name)
    if not refspecs and not every:
        targets.append(upstream or current or "")
    return [t for t in targets if t], force, delete, every


def _new_branch(args: list) -> str | None:
    """Name of the branch a checkout/switch/branch/worktree invocation would create, or None."""
    sub, rest = args[0], args[1:]
    if sub in ("checkout", "switch"):
        flags = (
            ("-b", "-B")
            if sub == "checkout"
            else ("-c", "-C", "--create", "--force-create")
        )
        for j, a in enumerate(rest):
            if a in flags and j + 1 < len(rest):
                return rest[j + 1]
            for f in flags:
                if a.startswith(f + "=") and f.startswith("--"):
                    return a.split("=", 1)[1]
        return None
    if sub == "branch":
        if any(
            a in _BRANCH_QUERY_FLAGS
            or a.startswith(("--format=", "--sort=", "--set-upstream-to="))
            for a in rest
        ):
            return None
        pos = [a for a in rest if not a.startswith("-")]
        return pos[0] if pos else None
    if sub == "worktree" and rest[:1] == ["add"]:
        for j, a in enumerate(rest):
            if a in ("-b", "-B") and j + 1 < len(rest):
                return rest[j + 1]
    return None


def _note_branch(root, name: str, payload: dict, g) -> None:
    """Record a branch made with plain git, so close-out knows whose it is. Atlas makes its own through its
    scripts, so this one is the owner's when they typed its name, atlas's under the worker/ prefix, and else
    an open question that close-out asks before it touches the branch."""
    if g._ref_exists(root, g._full(name)):
        return  # not a new branch: the command fails or resets one that already has an owner
    import owner_answer

    words = owner_answer.load(payload)
    whose = "user" if words and words.named(name) else "atlas" if name.startswith("worker/") else g.UNSAID
    g.note_created(root, name, whose, session=str(payload.get("session_id") or ""))


def _bash_verdicts(command: str, cwd: str, g, payload: dict) -> list:
    import bash_advisor as ba

    out = []
    for args, chdir in ba._git_invocations(command):
        sub = args[0]
        if sub not in _COMMITTERS and sub not in (
            "push",
            "checkout",
            "switch",
            "branch",
            "worktree",
        ):
            continue  # status/log/diff/add/...: nothing to guard, no subprocess
        if sub in ("checkout", "switch", "branch", "worktree") and not _new_branch(
            args
        ):
            if not (sub == "worktree" and args[1:2] == ["add"]):
                continue
        here = _resolve_cwd(cwd, chdir)
        try:
            root = g.repo_root(here)
        except g.GitError:
            continue
        pol = g.load_policy(root)
        if sub in _COMMITTERS:
            if any(a in _NO_COMMIT_FLAGS for a in args[1:]):
                continue
            br = g.current_branch(here)
            v = g.check_action(root, "commit", branch=br, policy=pol)
            out.append(dict(v, verb="merge") if sub == "merge" else v)
        elif sub == "push":
            cur = g.current_branch(here)
            up = None
            if cur:
                p = g.git(
                    here,
                    "rev-parse",
                    "--abbrev-ref",
                    "--symbolic-full-name",
                    "@{u}",
                    check=False,
                )
                up = (
                    p.stdout.strip().split("/", 1)[1]
                    if p.returncode == 0 and "/" in p.stdout
                    else None
                )
            targets, force, delete, every = _push_targets(args[1:], cur, up)
            if every:
                targets += [
                    b
                    for b in g._lines(
                        g.git(
                            root,
                            "for-each-ref",
                            "--format=%(refname:short)",
                            "refs/heads",
                            check=False,
                        )
                    )
                ]
            for t in dict.fromkeys(targets):
                why = g.is_protected(root, t, pol)
                if why and (force or delete) and pol["on_protected"] != "allow":
                    out.append(
                        _decision(
                            "deny",
                            "atlas git policy: refusing a %s of protected branch %s (%s). That is never "
                            "automated; the user runs it themselves if they really mean it."
                            % ("delete" if delete else "force push", t, why),
                            "force",
                        )
                    )
                else:
                    out.append(
                        g.check_action(root, "push", branch=cur, target=t, policy=pol)
                    )
        elif sub in ("checkout", "switch", "branch", "worktree"):
            name = _new_branch(args)
            if sub == "worktree" and args[1:2] == ["add"]:
                v = g.check_action(root, "worktree", policy=pol)
                if v["decision"] != "allow":
                    out.append(v)
                    continue
            if name:
                v = g.check_action(root, "branch", policy=pol)
                if v["decision"] == "allow":
                    try:
                        _note_branch(root, name, payload, g)
                    except OSError:
                        pass
                out.append(v)
    for argv in ba._program_invocations(command, ("gh", "hub")):
        prog, rest = argv[0].rsplit("/", 1)[-1], argv[1:]
        is_pr = (prog == "gh" and rest[:2] in (["pr", "create"], ["pr", "new"])) or (
            prog == "hub" and rest[:1] == ["pull-request"]
        )
        if prog == "gh" and rest[:1] == ["api"]:
            joined = " ".join(rest)
            method = next(
                (
                    rest[j + 1].upper()
                    for j, a in enumerate(rest[:-1])
                    if a in ("-X", "--method")
                ),
                None,
            )
            fields = any(
                a in ("-f", "-F", "--field", "--raw-field", "--input") for a in rest
            )
            is_pr = bool(re.search(r"(?:^|/)pulls/?(?:\s|$)", joined)) and (
                method == "POST" or (method is None and fields)
            )
        if is_pr:
            try:
                root = g.repo_root(cwd)
                out.append(g.check_action(root, "pr", policy=g.load_policy(root)))
            except g.GitError:
                out.append(g.check_action(cwd, "pr", policy=g.load_policy(None)))
    return out + _allow_verdicts(command, g)


def _allow_verdicts(command: str, g) -> list:
    """`atlas_git.py allow <branch>` is the owner's call, from any shell tool."""
    import bash_advisor as ba

    out = []
    for body in ba._lean_ctx_bodies(command):
        out += _allow_verdicts(body, g)
    for tokens in ba._command_segments(command):
        tokens = ba._strip_wrappers(tokens)
        idx = next((j for j, t in enumerate(tokens[:3]) if _ATLAS_GIT.search(t)), None)
        if idx is None:
            continue
        rest = tokens[idx + 1 :]
        if rest[:1] == ["--root"]:
            rest = rest[2:]
        if rest[:1] == ["allow"]:
            branch = next((t for t in rest[1:] if not t.startswith("-")), "?")
            out.append(
                dict(
                    _decision(
                        "deny",
                        "atlas git policy: a time-boxed exception to commit/push directly on the protected "
                        "branch %r is the user's call. %s" % (branch, g.ASK_OWNER),
                        "protected",
                    ),
                    ask_key=branch,
                    approvable=True,
                    allow_cli=True,
                )
            )
    return out


def _github_command_op(cmd) -> str | None:
    """The `op` of an omp >= 19.1 github tool command (`github -j '{"op": ...}'`); None when `cmd` is not one."""
    if not isinstance(cmd, str) or not re.match(r"\s*github\s", cmd):
        return None
    m = re.search(r"""\s-j\s+(['"])(.*)\1\s*$""", cmd, re.S)
    try:
        return str(json.loads(m.group(2)).get("op")) if m else ""
    except (ValueError, AttributeError):
        return ""


def _relevant(tool: str, ti: dict) -> bool:
    if tool == "Bash":
        cmd = ti.get("command")
        return _github_command_op(cmd) is not None or isinstance(cmd, str) and bool(
            any(
                re.search(r"\b(?:git|gh|hub)\b|atlas_git\.py", t)
                for t in (cmd, "".join(c for c in cmd if c not in "\"\\" + chr(39)))
            )
        )
    if tool == "Write":
        return str(ti.get("file_path") or "").startswith("xd://github")
    if tool in ("Agent", "Task"):
        return ti.get("isolation") == "worktree"
    return bool(_PR_TOOL.search(tool) or _API_WRITE_TOOL.search(tool))


_FILE_WRITERS = ("Edit", "Write", "MultiEdit", "NotebookEdit", "ctx_patch")
_RUNNERS = ("Bash", "ctx_shell", "ctx_execute", "ctx_execute_file", "ctx_batch_execute", "ctx_batch")


def _commands(ti: dict) -> list:
    """(shell?, text) of every command or code string a run tool carries."""
    out = [(True, ti["command"])] if isinstance(ti.get("command"), str) else []
    if isinstance(ti.get("code"), str):
        out.append((ti.get("language") in ("shell", "bash", "sh"), ti["code"]))
    for item in ti.get("commands") or []:
        text = item.get("command") if isinstance(item, dict) else item
        if isinstance(text, str):
            out.append((True, text))
    return out


_PY_CALLS = frozenset(("system", "popen", "run", "Popen", "call", "check_call", "check_output", "getoutput",
                       "getstatusoutput"))
# strings and comments are consumed whole, so a call that is only mentioned inside one is not matched
_JS_STRING = r"""'(?:\\.|[^'\\\n])*'|"(?:\\.|[^"\\\n])*"|`(?:\\.|[^`\\])*`"""
_JS_TOKEN = lre(r"(?s)//[^\n]*|/\*.*?\*/|(?<![\w$])(?:execSync|execFileSync|spawnSync|execFile|spawn|exec)\s*\(\s*"
                r"(?P<cmd>" + _JS_STRING + r")(?:\s*,\s*\[(?P<args>(?:\s*(?:" + _JS_STRING + r")\s*,?)*))?|" + _JS_STRING)


def _python_literals(code: str):
    """The literal command strings and argv lists a python snippet hands to subprocess or os."""
    import ast
    import shlex

    if "subprocess" not in code and not re.search(r"\bos\b", code):
        return
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "attr", getattr(node.func, "id", None))
        arg = node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == "args"), None)
        if name not in _PY_CALLS:
            continue
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            yield arg.value
        elif isinstance(arg, (ast.List, ast.Tuple)):
            # a computed element becomes `?`, so `["git", "commit", "-m", msg]` is still a commit
            yield shlex.join([e.value if isinstance(e, ast.Constant) and isinstance(e.value, str) else "?"
                              for e in arg.elts])


def _javascript_literals(code: str):
    """The same for javascript/typescript child_process calls."""
    import shlex

    if "child_process" not in code:
        return
    for m in _JS_TOKEN.finditer(code):
        if m.group("cmd"):
            cmd = m.group("cmd")[1:-1]
            args = [a[1:-1] for a in re.findall(_JS_STRING, m.group("args") or "")]
            yield " ".join([cmd, shlex.join(args)]) if args else cmd


def _wrapped_commands(ti: dict):
    """(command line, is shell text) a run tool would execute."""
    if not isinstance(ti.get("code"), str):
        yield from ((text, True) for _, text in _commands(ti))
        return
    language = str(ti.get("language") or "shell").lower()
    if language in ("shell", "sh", "bash", "zsh"):
        yield ti["code"], True
    elif language == "python":
        yield from ((c, False) for c in _python_literals(ti["code"]))
    elif language in ("javascript", "typescript"):
        yield from ((c, False) for c in _javascript_literals(ti["code"]))


_WRAPPER_TOOL = lre(r"(?:(?:^|_)ctx_(?:shell|execute|execute_file|batch_execute|batch)|lean[-_]?ctx__shell)$")


def _wrapper_verdicts(payload: dict, ti: dict, g) -> list:
    """Each command a wrapper tool carries gets the verdict the same command gets in Bash."""
    import bash_advisor as ba

    cwd = str(payload.get("cwd") or os.getcwd())
    if isinstance(ti.get("cwd"), str):
        cwd = _resolve_cwd(cwd, ti["cwd"])
    out = []
    for text, shell in _wrapped_commands(ti):
        inner = dict(payload, tool_name="Bash", cwd=cwd, tool_input={"command": ba._drop_data_heredocs(text)})
        out += _verdicts(inner, g)
        if shell and "atlas_git.py" in text:  # on the whole text: refused before heredocs were dropped, still is
            if g is None:
                import atlas_git as g  # noqa: N813
            out += _allow_verdicts(text, g)
    return out


def _prints_only(words, readers) -> bool:
    """True when this simple command cannot write a file it is handed."""
    if os.path.basename(words[0]) in readers or os.path.basename(words[0]) == "cut":
        return True
    # only `sed -n <address>p files`: a later option (-i) or an expansion that could become one stays refused
    return (words[:2] == ["sed", "-n"] and len(words) > 2 and re.fullmatch(r"[\d$]*(,[\d$]+)?p", words[2]) is not None
            and not any(w.startswith("-") or set(w) & set("${") for w in words[3:]))


_LEADING = ("{", "do", "then", "else")
_NOT_A_WRITER = ("for", "while", "until", "if", "elif", "read", "case", "[", "[[", "test", "printf", "done", "fi")


def _writes_where_the_shell_says(words, readers) -> bool:
    """True when a write goes to a path only the running shell knows: `> $f`, `> $(cat n)`, `tee "$f"`."""
    def unknown(w):
        return bool(set(os.path.basename(w.rstrip("/"))) & set("$`"))
    for i, w in enumerate(words):
        # nothing after the `>` is a backtick substitution the splitter cut off
        if ">" in w and set(w) <= set("<>&|") and (i + 1 == len(words) or unknown(words[i + 1])):
            return True
    head = os.path.basename(words[0])
    return (head not in _NOT_A_WRITER and not re.match(r"\w+=", words[0]) and not _prints_only(words, readers)
            and any(unknown(w) for w in words[1:]))


def _xargs_reads(words, readers) -> bool:
    """True when the command xargs starts can only read; an unknown option counts as a writer."""
    i = 1
    while i < len(words) and words[i].startswith("-"):
        i += 2 if words[i] in ("-n", "-P", "-I", "-L", "-s", "-d", "-E") else 1
    return i < len(words) and _prints_only(words[i:], readers)


def _writes(command: str, named, home: str = "") -> bool:
    """True unless every use of a matching name in this shell command only reads it. `home`: the transcripts' folder."""
    import phase_gate_pre as pre

    segments = pre._segments(command)
    # xargs takes its file names from a pipe nobody can read here: a writer is refused when transcripts are in reach
    if (named(command) or re.search(r"jsonl|sessions?\b|\.claude|\.codex|\.pi\b|\.omp\b", command) or home and home in command) and any(
            os.path.basename(s[0]) == "xargs" and not _xargs_reads(s, pre._READ_ONLY_WORDS) for s in segments):
        return True
    for words in segments:
        if any(">" in w and set(w) <= set("<>&|") and named(words[i + 1]) for i, w in enumerate(words[:-1])):
            return True
        while len(words) > 1 and words[0] in _LEADING:  # `{ cat x; } > out` runs cat, not "{"
            words = words[1:]
        if named(command) and _writes_where_the_shell_says(words, pre._READ_ONLY_WORDS):
            return True
        if any(named(w) for w in words) and not _prints_only(words, pre._READ_ONLY_WORDS):
            return True
    return False


def _transcript_write(payload: dict) -> bool:
    """A shell or file-tool write to the file the owner's words are read from: a forged "yes" would approve."""
    paths = [p for p in (payload.get("transcript_path"), payload.get("session_file")) if isinstance(p, str) and p]
    ti = payload.get("tool_input")
    if not paths or not isinstance(ti, dict):
        return False
    tool = str(payload.get("tool_name") or "").rsplit("__", 1)[-1]
    if tool in _FILE_WRITERS:
        cwd = str(payload.get("cwd") or os.getcwd())
        items = [ti, *(o for o in ti.get("ops") or [] if isinstance(o, dict))]
        targets = [i[k] for i in items for k in ("file_path", "path", "notebook_path") if isinstance(i.get(k), str)]
        if isinstance(ti.get("input"), str):  # omp's hashline edit carries the file in a `[path#tag]` header
            targets += re.findall(r"^\[([^\]\n#]+)(?:#\w+)?\]", ti["input"], re.M)
        real = {os.path.realpath(p) for p in paths}
        return any(os.path.realpath(os.path.join(cwd, os.path.expanduser(t))) in real for t in targets)
    if tool not in _RUNNERS:
        return False
    sid = re.escape(str(payload.get("session_id") or "")) or "(?!)"
    # ponytail: a name the shell assembles (cd there, then `>> *.jsonl`) is not seen; an OS sandbox would be
    names = re.compile("|".join([re.escape(os.path.basename(p)) for p in paths]
                                + [sid + r"(?:\.jsonl|[\w.-]*[*?\[])", r"SESSION_ID\}?\.jsonl"]))
    def named(text):
        if names.search(text):
            return True
        base = os.path.basename(text)  # a glob that expands to it: `>> .../s-a*.jsonl`
        return ".jsonl" in base and any(c in base for c in "*?[") and any(
            fnmatch.fnmatch(os.path.basename(p), base) for p in paths)

    home = os.path.dirname(paths[0])
    return any(_writes(text, named, home) if shell else named(text) for shell, text in _commands(ti))


def verdict(payload: dict, g=None) -> dict | None:
    """The denial for this tool call, or None to let it through."""
    if not atlas_env.knob_off("ATLAS_GIT_GUARD") and _transcript_write(payload):
        return _decision("deny", "atlas git policy: the session transcript is written only by the harness, because "
                         "the user's git approvals are read from it. Read it, do not write it.", "protected")
    return _strongest([_owner(v, payload) for v in _verdicts(payload, g) if v])


def _verdicts(payload: dict, g=None) -> list:
    """What the git policy says about this tool call, before the owner's words are applied."""
    if atlas_env.knob_off("ATLAS_GIT_GUARD"):
        return []
    tool = str(payload.get("tool_name") or "")
    ti = payload.get("tool_input") or {}
    if not isinstance(ti, dict):
        return []
    if tool.endswith("ctx_call") and isinstance(ti.get("arguments"), dict):
        return _verdicts(dict(payload, tool_name=str(ti.get("name") or ""), tool_input=ti["arguments"]), g)
    if _WRAPPER_TOOL.search(tool):
        return _wrapper_verdicts(payload, ti, g)
    if not _relevant(tool, ti):
        return []  # most tool calls: no atlas_git import, no subprocess
    if g is None:
        import atlas_git as g  # noqa: N813
    cwd = str(payload.get("cwd") or os.getcwd())
    if tool == "Bash":
        op = _github_command_op(ti["command"])
        if op is not None:  # omp >= 19.1 runs the github device as a bash tool command: same PR policy as the xd:// write
            return [g.check_action(cwd, "pr", policy=g.load_policy(_safe_root(g, cwd)))] if op == "pr_create" else []
        return _bash_verdicts(ti["command"], cwd, g, payload)
    if _PR_TOOL.search(tool):
        return [g.check_action(cwd, "pr", policy=g.load_policy(_safe_root(g, cwd)))]
    if tool == "Write" and str(ti.get("file_path") or "").startswith("xd://github"):
        try:
            op = json.loads(ti.get("content") or "{}").get("op")
        except (ValueError, AttributeError):
            op = None
        if op == "pr_create":
            return [g.check_action(cwd, "pr", policy=g.load_policy(_safe_root(g, cwd)))]
        return []
    if _API_WRITE_TOOL.search(tool):
        branch = ti.get("branch")
        root = _safe_root(g, cwd)
        if not isinstance(branch, str) or not branch or root is None:
            return []
        v = g.check_action(root, "push", target=branch, policy=g.load_policy(root))
        return [v]
    if tool in ("Agent", "Task") and ti.get("isolation") == "worktree":
        root = _safe_root(g, cwd)
        if root is None:
            return []
        v = g.check_action(root, "worktree", policy=g.load_policy(root))
        return [v]
    return []


def _safe_root(g, cwd):
    try:
        return g.repo_root(cwd)
    except Exception:  # noqa: BLE001
        return None


def main() -> int:
    payload = atlas_hook_guard.load_payload("git_guard")
    if (
        not isinstance(payload, dict)
        or payload.get("hook_event_name", "PreToolUse") != "PreToolUse"
    ):
        return 0
    v = verdict(payload)
    if not v:
        return 0
    _record("deny", v)
    sys.stdout.write(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": v["reason"],
                }
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(atlas_hook_guard.run_hook("git_guard", main))
