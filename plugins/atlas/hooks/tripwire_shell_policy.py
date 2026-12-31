"""Shell command classification (read-only, bookkeeping, integration, exploration) behind the inline-op gates.

Split from dispatch_tripwire_core.py with no behavior change; the core re-exports every name here.
"""

import contextlib
import json
import os
import re
import sys

_HOOKS = os.path.dirname(__file__)
_SCRIPTS = os.path.join(_HOOKS, "..", "scripts")
for _p in (_SCRIPTS, _HOOKS):  # run directly or imported alone: siblings and scripts/ must resolve
    if _p not in sys.path:
        sys.path.insert(0, _p)

from pathlib import Path
from atlas_lazyre import lre
from tripwire_common import SPAWN_TEAM_CMD, load_hint


# Read-only git subcommands: plain usage reads, never writes. `branch`, `tag`,
# `config`, `stash` and friends are deliberately absent (a flag flips them to
# writes), so they keep counting.
_READ_ONLY_GIT = frozenset(
    (
        "status",
        "log",
        "diff",
        "show",
        "blame",
        "rev-parse",
        "ls-files",
        "ls-remote",
        "describe",
        "shortlog",
        "grep",
        "cat-file",
    )
)


_READ_ONLY_TOOLS = frozenset(("Read", "Grep", "Glob"))


def _unwrap_lean_ctx(command):
    """`lean-ctx -c '<cmd>'` (quoted, double-quoted or bare) -> `<cmd>`; anything else is
    returned unchanged. lean-ctx rewrites Bash this way, so the classifier must judge the
    inner command. Any shell operator left outside the quotes stays in the joined text and
    is classified too (`lean-ctx -c 'git status' && rm x` -> `git status && rm x`)."""
    import shlex

    try:
        words = shlex.split(command)
    except ValueError:
        return command
    if (
        len(words) >= 3
        and words[0].rsplit("/", 1)[-1] == "lean-ctx"
        and words[1] == "-c"
        and (len(words) == 3 or "\n" not in command.strip())  # joining would fold a second line into args
    ):
        return " ".join(words[2:])
    return command


# A redirect into scratch space (/tmp, .atlas/.run/) writes no project file. `..` never qualifies.
_SCRATCH_REDIRECT = lre(
    r"\d*>>?\s*(?:/tmp/|/private/tmp/|(?:\S*/)?\.atlas/\.run/)(?!\S*\.\.)\S*"
)


# Binaries that only read or print (the segment is still judged for flags that write).
_READ_ONLY_BINARIES = frozenset(
    (
        "jq", "diff", "cmp", "sort", "uniq", "wc", "file", "stat", "du", "df", "which", "date", "env",
        "printenv", "echo", "printf", "true", "test", "basename", "dirname", "realpath", "column",
    )
)


_GH_READ_ONLY = {
    "pr": frozenset(("view", "list", "diff", "checks", "status")),
    "issue": frozenset(("view", "list")),
    "run": frozenset(("view", "list")),
    "repo": frozenset(("view",)),
}


_GH_API_WRITE_FLAGS = ("-f", "-F", "--field", "--raw-field", "--input")


def _gh_api_read_only(args):
    """`gh api` args are read-only with no body flag and a GET (or no) method."""
    for i, tok in enumerate(args):
        if tok.startswith(_GH_API_WRITE_FLAGS):
            return False
        method = None
        if tok in ("-X", "--method"):
            method = args[i + 1] if i + 1 < len(args) else ""
        elif tok.startswith("--method="):
            method = tok[len("--method=") :]
        elif tok.startswith("-X"):
            method = tok[2:]
        if method is not None and method.upper() != "GET":
            return False
    return True


def _writes_long(arg, *options):
    """True when `arg` is one of the long `options`, or an abbreviation of one (`--outp=f` is `--output=f`)."""
    name = arg.split("=", 1)[0]
    return len(name) > 2 and name.startswith("--") and any(o.startswith(name) for o in options)


def _has_short(arg, letter):
    """True when `letter` is in a short-flag cluster (`-ro` holds `o`)."""
    return arg.startswith("-") and not arg.startswith("--") and letter in arg[1:]


def _is_read_only_segment(tokens):
    """True for one shell segment whose binary only reads (see _READ_ONLY_BINARIES, read-only `gh`
    verbs, `make -n`). Flags that write or run another program (`sort -o`, `date -s`, `env CMD`,
    `uniq IN OUT`) keep it counted. Redirects were already judged by the caller."""
    binary = tokens[0].rsplit("/", 1)[-1]
    args = tokens[1:]
    if binary == "gh":
        if len(args) >= 2 and args[0] in _GH_READ_ONLY:
            return args[1] in _GH_READ_ONLY[args[0]]
        return bool(args) and args[0] == "api" and _gh_api_read_only(args[1:])
    if binary == "make":
        return any(a in ("-n", "--dry-run", "--just-print", "--recon") for a in args)
    if binary not in _READ_ONLY_BINARIES:
        return False
    if binary == "env":
        return not args  # `env CMD ...` runs CMD
    if binary == "sort":
        return not any(_has_short(a, "o") or _writes_long(a, "--output", "--compress-program") for a in args)
    if binary == "date":
        return not any(a.startswith(("-s", "--set")) for a in args)
    if binary == "file":
        return not any(a.startswith("-C") for a in args)
    if binary == "uniq":
        return len([a for a in args if not a.startswith("-")]) <= 1  # a 2nd operand is the output file
    return True


def _is_read_only_bash(command):
    """True when a Bash command only reads: exploration-only (cat/ls/rg/find...,
    the same classifier the native-tool deny uses) or a chain of read-only git
    subcommands. Any redirect to a real file, any other binary -> False, so it
    keeps counting."""
    if not isinstance(command, str):
        return False
    command = _unwrap_lean_ctx(command)
    if _is_exploration_shell(command):
        return True
    if _SHELL_SUBSTITUTION.search(command):
        return False
    stripped = _SCRATCH_REDIRECT.sub(" ", _HARMLESS_REDIRECT.sub(" ", command))
    if ">" in stripped:
        return False
    segments = [s.split() for s in _SEGMENT_SPLIT.split(stripped)]
    segments = [s for s in segments if s]
    while segments and segments[0][0] == "cd":
        segments.pop(0)
    if not segments:
        return False
    import shlex

    try:
        shlex.split(command)
        balanced = True
    except ValueError:  # an unterminated quote: the text is ambiguous, so keep it counted
        balanced = False
    for tokens in segments:
        if balanced and _is_read_only_segment(tokens):
            continue
        if tokens[0].rsplit("/", 1)[-1] != "git" or len(tokens) < 2:
            return False
        if tokens[1] not in _READ_ONLY_GIT or any(t in _WRITE_TOKENS for t in tokens):
            return False
        if any(
            t.startswith(_GIT_WRITE_PREFIXES) or _writes_long(t, "--output", "--ext-diff", "--textconv", "--open-files-in-pager")
            for t in tokens[2:]
        ):
            return False
    return True


_RUN_OUTPUT_DIRS = (".atlas/.run/board", ".atlas/.run/briefs")


_RUN_OUTPUT_READERS = frozenset({"cat", "ls", "head", "tail", "jq", "grep", "wc", "stat", "cut"})


def _reads_run_output(command):
    """True when a shell command only reads worker output under .atlas/.run/board/ or briefs/ (collecting a
    team's results is not investigation drift): readers only, no redirect, no substitution, no other binary."""
    if not isinstance(command, str):
        return False
    command = _unwrap_lean_ctx(command)
    if not any(d in command.replace("\\", "/") for d in _RUN_OUTPUT_DIRS):
        return False
    if _SHELL_SUBSTITUTION.search(command):
        return False
    stripped = _HARMLESS_REDIRECT.sub(" ", command)
    if ">" in stripped or "<" in stripped:
        return False
    segments = [s.split() for s in _SEGMENT_SPLIT.split(stripped)]
    segments = [s for s in segments if s]
    while segments and segments[0][0] == "cd":
        segments.pop(0)
    if not segments:
        return False
    return all(s[0].rsplit("/", 1)[-1] in _RUN_OUTPUT_READERS for s in segments)


def _is_read_only_call(tool, tinput):
    """True for read-only investigation: Read/Grep/Glob, or a read-only Bash
    command. Such calls are not inline ops for the threshold; edits, writes and
    mutating Bash still are."""
    if tool in _READ_ONLY_TOOLS:
        return True
    if tool != "Bash":
        return False
    command = (tinput or {}).get("command")
    if _is_read_only_bash(command) or _reads_run_output(command):
        return True
    # Test runners, linters and type checks: the completion gate demands them, so they
    # are never inline drift (atlas_scope.is_verification_command).
    import atlas_scope

    if not isinstance(command, str) or _has_inline_write(command):
        return False
    command = _unwrap_lean_ctx(command)
    return atlas_scope.is_verification_command(command) and _every_part_approved(command)


_MUX_TEAM_VERBS = ("spawn-team", "wait", "reap")


_SHELL_OPS = {"&&", "||", ";", "|", "&", ";;", "|&"}


_BOOKKEEPING_SCRIPTS = ("atlas_todo.py", "atlas_finding.py", "atlas_irc.py", "atlas_phase.py")


def _inline_route(kind):
    # The route the inline-op deny names. With the team gate active an in-process working dispatch is itself
    # denied, so name the launcher; the same predicate the team rule uses keeps the two in step.
    import atlas_hook_guard

    if atlas_hook_guard.team_gate_routes():
        cmd = SPAWN_TEAM_CMD.replace('--paths a,b --task "..."', "--paths P --task-file F")
        return f"run edits as a tmux team: {cmd} (task file under .atlas/.run/briefs/)"
    return "dispatch atlas:implementer (edits)" if kind == "edit" else "dispatch atlas:explorer (investigation) or atlas:implementer (edits)"


def _is_bookkeeping_call(tool, tinput):
    """True when a shell call only runs atlas bookkeeping scripts (atlas_todo.py,
    atlas_finding.py, atlas_resolve.py), optionally after `cd` and piped into a filter.
    Such a call is neither an inline op nor a dispatch: not logged, not denied, no reset."""
    if _team_mux_verb(tool, tinput) in ("bookkeeping", "resolve", "wait", "reap"):
        return True
    command = (tinput or {}).get("command") if _is_shell_tool(tool) else None
    return isinstance(command, str) and _is_wrapped_exempt(command)


# The exact-shape parsers above miss real lead commands (`M=.../atlas_mux.py; python3 $M spawn-team`,
# `T=$(... spawn-team ...)`, `pytest > /tmp/out; tail /tmp/out`, `atlas_mux.py kill`): 50 of 53 inline-op
# denials on 2026-11-21..25 were of that shape, so the gate denied the very commands it demands.
_ATLAS_OR_TEST_RE = lre(
    r"\batlas_(?:mux|crew|todo|finding|resolve|irc|git|wt|phase)\.py\b"
    r"|\b(?:pytest|vitest|jest|mypy|pyright|ruff|eslint|tsc)\b"
    r"|\b(?:bun|npm|pnpm|yarn|go|cargo|swift|deno)\s+(?:run\s+)?test\b"
)


# The test-runner words may sit anywhere; an atlas script counts only as the command being run (or as a
# `M=.../atlas_mux.py` assignment that `python3 $M` runs), never as an argument or a quoted word.
_ATLAS_SCRIPT = r"atlas_(?:mux|crew|todo|finding|resolve|irc|git|wt|phase)\.py"
_ATLAS_RUN_RE = lre(
    r"(?:^|[;&|\n({]|\$\(|`|\b(?:then|do|else)\s)\s*(?:\w+=(?:\$\(|\S*)\s*)*"
    r"(?:(?:timeout\s+\S+|env|nohup|time|exec|uv\s+run)\s+(?:\w+=\S*\s+)*)*"
    r"(?:\S*python[\d.]*[\"']?\s+(?:-\S+\s+)*)?[\"']?(?:[^\s\"';&|]*/)?" + _ATLAS_SCRIPT + r"\b"
)
_ATLAS_ASSIGN_RE = lre(r"\b(\w+)=[\"']?[^\s\"';&|]*" + _ATLAS_SCRIPT + r"\b")
# The runner must be the command itself (after wrappers), not a word in an argument or a comment.
_TEST_RUNNER_RE = lre(
    r"(?:^|[;&|\n({]|\$\(|`|\b(?:then|do|else)\s)\s*(?:\w+=(?:\$\(|\S*)\s*)*"
    r"(?:(?:timeout\s+\S+|env|nohup|time|exec|xargs|npx|bunx|(?:uv|poetry)\s+run|pnpm\s+exec)\s+(?:(?:-\S+|\w+=\S*)\s+)*)*"
    r"(?:(?:\S*python[\d.]*|\$\{?\w+\}?|\"\")\s+(?:-(?!m\b)\S+\s+)*-m\s+)?(?:(?:ba)?sh\s+)?(?:[^\s\"';&|]*/)?"
    r"(?:(?:pytest|vitest|jest|mypy|pyright|ruff|eslint|tsc)(?![\w.-])"
    r"|(?:bun|npm|pnpm|yarn|go|cargo|swift|deno)\s+(?:run\s+)?test\b"
    r"|(?:gate\.sh\s+(?:commit|push|full)|(?:npm\s+run|yarn|swift)\s+build|make\s+(?:test|build))(?![\w.:-]))"
)
_COMMENT_RE = lre(r"(?<![^\s;&|(])#[^\n]*")


def _runs_atlas_script(command):
    # a quoted string is data unless it is a lone script path
    bare = _QUOTED_RE.sub(lambda m: m[0] if re.fullmatch(r"[\"'][^\s;&|]*\.py[\"']", m[0]) else '""', command)
    if _ATLAS_RUN_RE.search(bare):
        return True
    return any(
        re.search(r"python[\d.]*\s+(?:-\S+\s+)*[\"']?\$\{?" + m[1] + r"\b", command)
        for m in _ATLAS_ASSIGN_RE.finditer(command)
    )


# In-place edits and writes outside scratch space keep the command counted.
_INLINE_WRITE_RE = lre(
    r"\bsed\s+(?:-\S*\s+)*-i|\bperl\s+-\S*i|\b(?:mv|cp|rm|touch|truncate|patch)\s"
    r"|\s-(?:delete|exec|execdir|ok|okdir|fprint0?|fprintf|fls)\b|\bgit\s+(?:checkout|restore|reset|clean)\b"
    r"|\btee\s+(?!-a\s+/tmp/|/tmp/|/private/tmp/|\S*\.atlas/)"
    r"|(?<![0-9&>])>>?(?![>&])(?!\s*(?:/dev/null|/tmp/|/private/tmp/|\$?\S*\.atlas/))"
)


_QUOTED_RE = lre(r"\"(?:[^\"\\]|\\.)*\"|'[^']*'")


# inline `python -c` code that writes or deletes; quoted text is otherwise treated as data
_PY_WRITE_RE = lre(
    r"\bpython[\d.]*\s+(?:-\S+\s+)*-c\b[\s\S]*?"
    r"(?:\bopen\([^)]*,\s*\\?[\"'][wax]|\.write_(?:text|bytes)\(|\bunlink\(|\brmtree\()"
)


def _has_inline_write(command):
    # Quoted text (finding titles, evidence strings) is data, not a write; a quoted redirect target
    # collapses to `> ""` and still counts.
    unquoted = _QUOTED_RE.sub('""', command.replace("2>&1", " "))
    return bool(_INLINE_WRITE_RE.search(unquoted) or _PY_WRITE_RE.search(command))


def _runs_atlas_or_tests(tool, tinput):
    """True when a shell call runs atlas bookkeeping/team scripts or a test/lint/type-check runner, whatever
    its shell shape (variables, substitutions, loops, redirects to /tmp), and writes no project file inline."""
    command = (tinput or {}).get("command") if _is_shell_tool(tool) else None
    if not isinstance(command, str):
        return False
    command = _unwrap_lean_ctx(command)
    bare = _COMMENT_RE.sub("", _QUOTED_RE.sub('""', command))
    if "<<" in command or not (_TEST_RUNNER_RE.search(bare) or _runs_atlas_script(command)):
        return False
    return not _has_inline_write(command) and _every_part_approved(command)


# Allow list behind the test/atlas exemptions: they cover a chain only when every part of it is one of
# these or read-only. It is only ever ANDed with an exemption, so it can narrow one and never add one.
_SHELL_LEX = lre(
    r"""(?P<single>'[^']*')|(?P<double>"(?:\\.|[^"\\])*")|(?P<join>\\\n)|(?P<escape>\\.)"""
    r"""|(?P<comment>(?<![^\s;&|(])#[^\n]*)|(?P<newline>\n)"""
    r"""|(?P<sub>\$\((?:[^()'"]|"[^"]*"|'[^']*')*\)|`[^`]*`)"""
)
_SUBSTITUTION_BODY = lre(r"""(?<!\\)(?:\$\((?:[^()'"]|'[^']*')*\)|`[^`]*`)""")
_QUIET_TARGET = lre(r"/dev/null|(?!.*\.\.)(?:/tmp/|/private/tmp/|(?:.*/)?\.atlas/).*")
_PART_NEUTRAL = frozenset(
    ("test", "[", "[[", "set", "export", "unset", "wait", "exit", "return", "read", "false", "pwd", "cut", "tr")
)
_RUNNERS = frozenset(
    ("pytest", "py.test", "vitest", "jest", "mypy", "pyright", "tsc", "eslint", "shellcheck", "flake8", "pylint", "tox", "nox")
)
_RUNNER_MODULES = frozenset(("pytest", "unittest", "mypy", "pyright", "flake8", "pylint", "tox", "nox"))
_TOOL_VERBS = {
    **{name: ("test", "tests", "lint", "typecheck", "type-check", "check", "build") for name in ("npm", "pnpm", "yarn", "bun", "deno")},
    "cargo": ("test", "check", "clippy", "build"),
    "go": ("test", "vet", "build"),
    **{name: ("test", "build") for name in ("swift", "dotnet", "mvn", "rake", "gradle", "gradlew")},
}
_SOURCE_FIX_FLAGS = ("--fix", "--unsafe-fixes", "--write", "--in-place")
# wrapper flags whose value is the next word
_WRAPPER_VALUE_FLAGS = frozenset(("-u", "-n", "-I", "-P", "-s", "-k", "--with", "--python", "--project", "--directory"))
_PURE_MODULES = frozenset(("json", "sys", "re", "collections", "itertools", "datetime", "time", "math"))
_IMPURE_NAMES = frozenset(
    ("open", "exec", "eval", "compile", "__import__", "getattr", "setattr", "delattr", "globals", "vars", "locals", "breakpoint")
)


def _pure_python(code):
    """True when inline python can only compute and print: pure stdlib imports, no open/exec/dunder."""
    import ast

    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(a.name not in _PURE_MODULES for a in node.names):
            return False
        if isinstance(node, ast.ImportFrom) and node.module not in _PURE_MODULES:
            return False
        if isinstance(node, ast.Name) and node.id in _IMPURE_NAMES:
            return False
        if isinstance(node, ast.Attribute) and (node.attr.startswith("_") or node.attr == "modules"):
            return False
    return True


def _lift_substitutions(command):
    """(command with each `$(..)`/backtick replaced by `_` and newlines by `;`, their bodies), or None
    when a substitution cannot be isolated."""
    bodies, unclear = [], []

    def take(match):
        text = match.group(0)
        bodies.append(text[2:-1] if text.startswith("$(") else text[1:-1])
        return "_"

    def scan(match):
        kind = match.lastgroup
        if kind == "sub":
            return take(match)
        if kind == "double":
            left = _SUBSTITUTION_BODY.sub(take, match.group(0))
            if re.search(r"(?<!\\)(?:\$\(|`)", left):
                unclear.append(left)
            return left
        return {"join": " ", "newline": " ; ", "comment": ""}.get(kind, match.group(0))

    text = _SHELL_LEX.sub(scan, command)
    return None if unclear else (text, bodies)


def _every_part_approved(command, depth=0):
    """True when each part of a shell command is a test, gate, build or atlas run, sanctioned git, or
    read-only, and every output redirect goes to /dev/null or a log under .atlas/ or /tmp/."""
    import shlex

    lifted = _lift_substitutions(command)
    if lifted is None or depth > 3:
        return False
    text, bodies = lifted
    text = re.sub(r"(?<![^\s;&|])\d(?=[<>])", "", _HARMLESS_REDIRECT.sub(" ", text))
    try:
        lex = shlex.shlex(text, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        lex.commenters = ""
        tokens = list(lex)
    except ValueError:
        return False
    parts, words, redirect = [], [], ""
    for token in tokens:
        if token and set(token) <= set("();<>&|"):
            if "<" in token or ">" in token:
                if redirect or "(" in token or ")" in token:
                    return False
                redirect = token
            else:
                parts.append(words)
                words = []
        elif redirect:
            if ">" in redirect and not _QUIET_TARGET.fullmatch(token):
                return False
            redirect = ""
        else:
            words.append(token)
    parts.append(words)
    known = {}
    return all(_part_approved(part, known) for part in parts) and all(
        _every_part_approved(body, depth + 1) for body in bodies
    )


def _part_approved(words, known):
    """One simple command of a chain (see _every_part_approved). `known` collects plain assignments."""
    words = list(words)
    while words and (words[0] in _CLAUSE_WORDS or words[0] in ("{", "}")):
        words.pop(0)
    while words and re.match(r"[A-Za-z_]\w*\+?=", words[0]):
        name, _, value = words.pop(0).partition("=")
        known[name] = value
    words = [re.sub(r"\$\{?([A-Za-z_]\w*)\}?", lambda m: known.get(m[1], m[0]), w) for w in words]
    words = _unwrapped(words)
    if not words:
        return True
    name, args = words[0].rsplit("/", 1)[-1], words[1:]
    if words[0] in _NEUTRAL_WORDS or words[0] in _PART_NEUTRAL:
        return True
    if words[0] in ("source", "."):
        return bool(args) and args[0].endswith("/activate")
    if re.match(r"python[\d.]*$", name) or (name.startswith("$") and "-m" in args):
        return _python_part_approved(args)
    if re.fullmatch(_ATLAS_SCRIPT, name):
        return True
    fixes = any(a.split("=", 1)[0] in _SOURCE_FIX_FLAGS for a in args)
    if name in ("awk", "gawk", "mawk", "nawk"):
        # quoted metacharacters are program text to awk, so they are not neutralised as data below
        return not any(_AWK_UNSAFE.search(a) for a in args)
    if name in _RUNNERS:
        return not fixes
    if name == "ruff":
        return not fixes and (args[:1] == ["check"] or (args[:1] == ["format"] and ("--check" in args or "--diff" in args)))
    if name in _TOOL_VERBS:
        verbs = [a for a in args if not a.startswith("-") and a != "run"]
        if verbs and verbs[0] in _TOOL_VERBS[name]:
            return not fixes
    if name == "gate.sh":
        return True
    if name in ("bash", "sh"):
        return bool(args) and args[0].rsplit("/", 1)[-1] == "gate.sh"
    if name == "make" and args and all(a in ("test", "check", "lint", "build", "gate") for a in args):
        return True
    if name in ("tee", "mkdir"):
        return all(a.startswith("-") or _QUIET_TARGET.fullmatch(a) for a in args)
    # git, gh and read-only binaries; metacharacters left in an argument were quoted, so they are data
    return _integration_segment_ok([re.sub(r"""[;&|<>\n`$()"'\\]+""", "_", w) for w in words])


def _unwrapped(words):
    """`words` without leading run wrappers (`timeout 60`, `env X=1`, `uv run`, `xargs`, ...)."""
    while words:
        name = words[0].rsplit("/", 1)[-1]
        if name in ("uv", "poetry", "pnpm") and words[1:2] in (["run"], ["exec"]) and (name != "pnpm" or words[1] == "exec"):
            words = words[2:]
        elif name in ("timeout", "env", "nohup", "time", "exec", "xargs", "npx", "bunx", "nice", "command"):
            words = words[1:]
        else:
            return words
        while words and (words[0].startswith("-") or re.match(r"[A-Za-z_]\w*=", words[0])):
            words = words[2:] if words[0] in _WRAPPER_VALUE_FLAGS else words[1:]
        if name == "timeout":
            words = words[1:]  # the duration
    return words


def _python_part_approved(args):
    """`python ...` args: a test/lint module, a print-only `-c`, or an atlas script."""
    while args and args[0].startswith("-") and args[0] not in ("-m", "-c"):
        args = args[1:]
    if not args:
        return False
    if args[0] == "-c":
        return len(args) > 1 and _pure_python(args[1])
    if args[0] == "-m":
        module = args[1:2]
        if module == ["ruff"]:
            return args[2:3] == ["check"] and not any(a in _SOURCE_FIX_FLAGS for a in args)
        if module == ["json.tool"]:
            return all(a.startswith("-") for a in args[2:])
        return bool(module) and module[0] in _RUNNER_MODULES
    script = args[0].rsplit("/", 1)[-1]
    if script == "atlas_test.py":
        return args[1:2] in (["run"], ["select"])
    return bool(re.fullmatch(_ATLAS_SCRIPT, script))


def _is_shell_tool(tool):
    """Bash, or lean-ctx's ctx_shell under any MCP server prefix."""
    tool = str(tool or "")
    return tool == "Bash" or tool == "ctx_shell" or tool.endswith("__ctx_shell")


def _team_mux_verb(tool, tinput):
    """'spawn-team' / 'wait' / 'reap' / 'resolve' when a Bash call is solely an atlas_mux.py team call
    or an atlas_resolve.py lookup
    (`[cd ... &&] [VAR=v] python3 .../atlas_mux.py <verb> ...`, optionally piped into read-only
    commands, /dev/null and fd redirects allowed); "" otherwise. spawn-team IS the dispatch path,
    so the inline-op gate must treat it as one (live-230: it denied the launcher itself)."""
    import shlex

    command = (tinput or {}).get("command") if _is_shell_tool(tool) else None
    if not isinstance(command, str):
        return ""
    # lean-ctx's PreToolUse rewrites Bash to `lean-ctx -c '<cmd>'`; PostToolUse sees the wrapped form.
    with contextlib.suppress(ValueError):
        words = shlex.split(command)
        if (
            len(words) == 3
            and words[0].rsplit("/", 1)[-1] == "lean-ctx"
            and words[1] == "-c"
        ):
            command = words[2]
    if _SHELL_SUBSTITUTION.search(command):
        return ""
    stripped = _HARMLESS_REDIRECT.sub(" ", command)
    try:  # quote-aware, so a `;` or `&&` inside --task "..." is not an operator
        lex = shlex.shlex(stripped, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        tokens = list(lex)
    except ValueError:
        return ""
    segments, cur, op = [], [], ""
    for tok in tokens:
        if tok in _SHELL_OPS:
            segments.append((op, cur))
            cur, op = [], tok
        elif tok and set(tok) <= set("<>&|();"):
            return ""  # any redirect left after stripping /dev/null + fd dups writes a file
        else:
            cur.append(tok)
    segments = [(o, s) for o, s in segments + [(op, cur)] if s]
    verb = ""
    for op, seg in segments:
        while seg and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", seg[0]):
            seg = seg[1:]  # env assignment prefix (LEAN_CTX_DISABLED=1 ...)
        if not seg or seg[0] == "cd":
            continue
        is_python = re.match(r"^python3?(\.\d+)?$", seg[0].rsplit("/", 1)[-1])
        script = seg[1].rsplit("/", 1)[-1] if is_python and len(seg) > 1 else ""
        if script == "atlas_mux.py" and len(seg) > 2 and seg[2] in _MUX_TEAM_VERBS:
            verb = "spawn-team" if "spawn-team" in (verb, seg[2]) else seg[2]
        elif script == "atlas_crew.py" and len(seg) > 2 and seg[2] == "run":
            verb = "spawn-team"  # a crew launch is a team dispatch
        elif (
            script in ("atlas_crew.py", "atlas_mux.py")
            and len(seg) > 2
            and seg[2] in ("wait", "status")
        ):
            verb = verb or "bookkeeping"  # the lead observing its own team
        elif (
            script == "atlas_resolve.py"
        ):  # the read-only resolver step that precedes spawn-team
            verb = verb or "resolve"
        elif script in _BOOKKEEPING_SCRIPTS:
            # The lead's own todo/finding bookkeeping (the Stop gate demands it): never inline work.
            verb = verb or "bookkeeping"
        elif op == "|" and is_python and len(seg) > 2 and seg[1] == "-c" and _pure_python(seg[2]):
            continue  # `| python3 -c ...` only filters the piped output (JSON pretty-print)
        elif not _is_exploration_shell(shlex.join(seg)):
            return ""
    # the lexer above reads a newline as a space, so a second line would pass as arguments
    return verb if verb and _every_part_approved(command) else ""


# Integration: the lead merging and shipping worker branches. Plain git plumbing writes no file
# content the lead authored, so it is neither inline work nor a dispatch (no count, no reset).
# `git checkout` stays counted: `checkout <branch>` and `checkout <path>` cannot be told apart
# without asking git, and the path form discards work. `switch -f/--discard-changes` likewise.
_INTEGRATION_GIT = frozenset(
    {"add", "commit", "merge", "push", "switch", "branch", "fetch", "pull", "tag"}
)


_INTEGRATION_GIT_DISCARD = frozenset({"-f", "--force", "--discard-changes"})


_INTEGRATION_GH = {"run": ("list", "view", "watch"), "release": ("list", "view")}


def _integration_segment_ok(seg):
    """True when one tokenized shell segment is an integration command or read-only."""
    import shlex

    base = seg[0].rsplit("/", 1)[-1]
    if base == "git":
        args = seg[1:]
        while len(args) > 1 and args[0] in ("-c", "-C"):
            args = args[2:]  # `git -c k=v <sub>`, `git -C dir <sub>`
        if not args:
            return False
        sub, rest = args[0], args[1:]
        if sub == "switch":
            return not any(t in _INTEGRATION_GIT_DISCARD for t in rest)
        if sub == "worktree":
            return bool(rest) and rest[0] in ("list", "prune", "remove")
        if sub in _INTEGRATION_GIT:
            return True
    elif re.match(r"^python3?(\.\d+)?$", base):
        if len(seg) > 1 and seg[1].rsplit("/", 1)[-1] == "atlas_git.py":
            return True
    elif base == "gh":
        if len(seg) > 2 and seg[2] in _INTEGRATION_GH.get(seg[1], ()):
            return True
    return _is_read_only_bash(shlex.join(seg))


def _is_integration_call(tool, tinput):
    """True when a shell call is only integration commands (see _INTEGRATION_GIT, atlas_git.py,
    read-only gh), optionally after `cd`, env prefixes and a `lean-ctx -c` wrapper, mixed only with
    read-only commands. Any redirect/heredoc, substitution or other command -> False (stays counted)."""
    import shlex

    command = (tinput or {}).get("command") if _is_shell_tool(tool) else None
    if not isinstance(command, str):
        return False
    command = _unwrap_lean_ctx(command)
    if "<<" in command:
        return _is_wrapped_exempt(command)  # a brief heredoc body may hold any text
    if _SHELL_SUBSTITUTION.search(command):
        return False
    try:  # quote-aware, so `;`, `&&` or `<` inside a commit message is not an operator
        lex = shlex.shlex(_HARMLESS_REDIRECT.sub(" ", command), posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        tokens = list(lex)
    except ValueError:
        return False
    segments, cur = [], []
    for tok in tokens:
        if tok in _SHELL_OPS:
            segments.append(cur)
            cur = []
        elif tok and set(tok) <= set("<>&|();"):
            return False  # redirect or heredoc left: writes a file
        else:
            cur.append(tok)
    segments.append(cur)
    checked = 0
    for seg in segments:
        while seg and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", seg[0]):
            seg = seg[1:]
        if not seg or seg[0] == "cd":
            continue
        if not _integration_segment_ok(seg):
            return _is_wrapped_exempt(command)
        checked += 1
    # a newline is a space to the lexer above: judge every line
    return (checked > 0 and _every_part_approved(command)) or _is_wrapped_exempt(command)


# Shell words that carry no work of their own: loop/branch scaffolding, waits and no-ops.
_NEUTRAL_WORDS = frozenset({"done", "fi", "break", "continue", "true", ":", "sleep", "for", "cd"})


_CLAUSE_WORDS = frozenset({"do", "then", "else", "elif", "while", "until", "if", "!"})


def _brief_heredoc_only(command):
    # `cat > .atlas/.run/briefs/X <<'EOF' ... EOF` and nothing else. The delimiter must be quoted (no
    # expansion in the body) and the path free of `..`, so the only file written is a dispatch brief.
    lines = command.strip("\n").split("\n")
    m = re.match(r"^\s*cat\s*>>?\s*(\S+)\s*<<-?\s*(['\"])(\w+)\2\s*$", lines[0])
    if not m:
        return False
    path = m.group(1).strip("'\"")
    if ".." in path.split("/") or any(c in path for c in "$`;&|<>()* \t"):
        return False
    if not (path.startswith(".atlas/.run/briefs/") or "/.atlas/.run/briefs/" in path):
        return False
    for i, line in enumerate(lines[1:], 1):
        if line.strip() == m.group(3):
            return i == len(lines) - 1  # text after the terminator is another command: not exempt
    return False


def _is_wrapped_exempt(command):
    # A compound command is exempt only when every segment is exempt or neutral (loops, sleep, cd,
    # assignments, `timeout N`, env prefixes), or it is a brief heredoc write. Earlier assignments are
    # substituted so `F=.../atlas_finding.py && python3 $F` is judged by its real target.
    import shlex

    import atlas_scope

    command = _unwrap_lean_ctx(command)
    if "<<" in command:
        return _brief_heredoc_only(command)
    if _SHELL_SUBSTITUTION.search(command):
        return False
    try:
        lex = shlex.shlex(
            _HARMLESS_REDIRECT.sub(" ", command).replace("\n", ";"), posix=True, punctuation_chars=True
        )
        lex.whitespace_split = True
        tokens = list(lex)
    except ValueError:
        return False
    segments, cur = [], []
    for tok in tokens:
        if tok in _SHELL_OPS:
            segments.append(cur)
            cur = []
        elif tok and set(tok) <= set("<>&|();"):
            return False
        else:
            cur.append(tok)
    segments.append(cur)
    known, checked = {}, 0
    for seg in segments:
        seg = [
            re.sub(r"\$\{?([A-Za-z_]\w*)\}?", lambda m: known.get(m.group(1), m.group(0)), t) for t in seg
        ]
        while seg and seg[0] in _CLAUSE_WORDS:
            seg = seg[1:]
        assigned = {}
        while seg and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", seg[0]):
            k, _, v = seg[0].partition("=")
            assigned[k] = v
            seg = seg[1:]
        if not seg:
            known.update({k: v for k, v in assigned.items() if "$" not in v})
            continue
        if seg[0] == "timeout":
            seg = seg[1:]
            while seg and seg[0].startswith("-"):
                seg = seg[1:]
            seg = seg[1:]  # the duration
            if not seg:
                return False
        if seg[0] in _NEUTRAL_WORDS:
            continue
        cmd = shlex.join(seg)
        if (
            _team_mux_verb("Bash", {"command": cmd})
            or _integration_segment_ok(seg)
            or atlas_scope.is_verification_command(cmd)
        ):
            checked += 1
            continue
        return False
    return checked > 0


NATIVE_TOOLS_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "contracts", "native-tools.json"
)


def _native_tool_contract():
    """{claude tool name: (mode, primary replacement)} from contracts/native-tools.json.

    Shared with omp/contracts.ts. Unreadable or malformed -> {} so every native
    call is allowed silently (fail open)."""
    try:
        with open(NATIVE_TOOLS_PATH) as fh:
            kinds = json.load(fh)["kinds"]
        return {
            spec["claude"]: (spec["mode"], spec["replacements"][0]["tool"])
            for spec in kinds.values()
        }
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return {}


# Twin of omp/contracts.ts explorationSegments/EXPLORATION_TOOL: same split
# regex, same token rules, same ctx_* mapping. Both iterate
# contracts/native-tools.json explorationShell.cases.
#
# Fail-closed rules (a miss only ever costs an inline-op count, never a free
# pass): any token below makes a segment a write. `find` write/exec predicates
# (`-delete -exec -execdir -ok -okdir -fprint -fprint0 -fprintf -fls`) and `tee`
# are exact tokens; `rg --pre*` (runs an arbitrary preprocessor) and `tree -o`
# (writes a file) are scoped per tool so `grep -o` / `ls -o` stay reads.
_WRITE_TOKENS = frozenset(
    (
        "tee",
        "-delete",
        "-exec",
        "-execdir",
        "-ok",
        "-okdir",
        "-fprint",
        "-fprint0",
        "-fprintf",
        "-fls",
    )
)


_TOOL_WRITE_PREFIXES = {"rg": ("--pre",), "tree": ("-o",)}


# git flags that write a file (`--output`), spawn a program (`--ext-diff`,
# `--textconv`, `-O`/`--open-files-in-pager`). Prefix match covers `--output=f`,
# `--output f` and `-Ocmd`. Checked on git segments only.
_GIT_WRITE_PREFIXES = (
    "--output",
    "--ext-diff",
    "--textconv",
    "--open-files-in-pager",
    "-O",
)


# Command/process substitution runs arbitrary commands: `$(..)`, backticks,
# `<(..)`, `>(..)`. Matched on the raw text, so a quoted occurrence fails closed too.
_SHELL_SUBSTITUTION = lre(r"\$\(|`|<\(|>\(")


# sed program text that writes or executes: a standalone (or address-prefixed,
# `2w f`) `w`/`W`/`e` command. Backslash-escaped letters (`\bw`) and letters
# inside words (`error`) do not match. Over-matching only fails closed.
_SED_WRITE_CMD = lre(r"(?<![\w\\])[wWe](?![\w])|(?<=\d)[wWe](?![\w])")


# awk programs that can run commands or write: system(), getline, close(),
# any pipe, any redirect, -f program file. A program carrying none of these is
# a pure print/filter. Twin: omp/contracts.ts AWK_UNSAFE.
_AWK_UNSAFE = lre(
    r"system|getline|close\s*\(|[|>]|^-f|^--file|^--include|^--load"
)


_EXPLORATION_TOOL = {
    "cat": "ctx_read",
    "head": "ctx_read",
    "tail": "ctx_read",
    "grep": "ctx_search",
    "rg": "ctx_search",
    "ag": "ctx_search",
    "ls": "ctx_tree",
    "tree": "ctx_tree",
    "find": "ctx_glob",
    "fd": "ctx_glob",
}


_SEGMENT_SPLIT = lre(r"&&|\|\||[;|\n&]")


# Redirections that write nothing: fd duplications (`2>&1`, `1>&2`) and redirects
# to exactly /dev/null (`>/dev/null`, `2>/dev/null`, `&>/dev/null`, `>>/dev/null`).
# Stripped before the "any `>` is a write" check; whatever `>` is left
# (`> out.txt`, `2>err.log`, `2>1`, `> /dev/nullx`) still counts as a write.
# Twin: omp/contracts.ts HARMLESS_REDIRECT.
_HARMLESS_REDIRECT = lre(r"\d*>&\d+|(?:\d*|&)>>?\s*/dev/null(?![\w./-])")


def _exploration_segments(command):
    """[[command-basename, *args], ...] when `command` is exploration-only, else
    None. Splits the RAW text, so quoted operators (`grep 'a && b'`) over-split
    and every such misparse lands on 'not exploration' - the allow direction.
    Command/process substitution, `&` backgrounding, non-/dev/null redirects,
    write predicates and per-tool escape flags all fail closed.
    Missing/malformed contract section -> None (fail open)."""
    if not isinstance(command, str):
        return None
    if _SHELL_SUBSTITUTION.search(command):
        return None
    command = _HARMLESS_REDIRECT.sub(" ", command)
    if ">" in command:
        return None
    try:
        with open(NATIVE_TOOLS_PATH) as fh:
            commands = json.load(fh)["explorationShell"]["commands"]
        if not isinstance(commands, list) or not all(
            isinstance(c, str) for c in commands
        ):
            return None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    segments = [s.split() for s in _SEGMENT_SPLIT.split(command)]
    segments = [s for s in segments if s]
    while segments and segments[0][0] == "cd":
        segments.pop(0)
    if not segments:
        return None
    for tokens in segments:
        name = tokens[0].rsplit("/", 1)[-1]
        if any(t in _WRITE_TOKENS for t in tokens):
            return None
        prefixes = _TOOL_WRITE_PREFIXES.get(name)
        if prefixes and any(t.startswith(prefixes) for t in tokens[1:]):
            return None
        in_place = any(t.startswith("-i") for t in tokens[1:])
        if name == "sed":
            ok = (
                len(tokens) > 1
                and tokens[1].startswith("-n")
                and not in_place
                and not any(_SED_WRITE_CMD.search(t) for t in tokens[1:])
            )
        elif name == "awk":
            ok = not in_place and not any(_AWK_UNSAFE.search(t) for t in tokens[1:])
        else:
            ok = name in commands
        if not ok:
            return None
        tokens[0] = name
    return segments


def _is_exploration_shell(command):
    """True when a Bash command only reads/inspects (see omp isExplorationShell)."""
    return _exploration_segments(command) is not None


def _outside_project_only(command, segments, root):
    """True when every path argument of every segment is an absolute path outside
    `root` (neither inside it nor an ancestor of it): a listing there is not code
    navigation, so lean-ctx is the wrong redirect. A first segment, or any segment
    after a non-pipe separator, with no path argument reads the cwd and stays
    denied; a piped later segment (`| head -50`) reads stdin. Any relative or
    flag-valued argument (`grep pat /x`) fails closed. Twin: omp/contracts.ts
    explorationOutsideRoot."""
    root = os.path.normpath(str(root))
    piped_only = not re.search(r"&&|\|\||[;\n&]", command)
    for i, tokens in enumerate(segments):
        paths = [t for t in tokens[1:] if not t.startswith("-")]
        if not paths:
            if i == 0 or not piped_only:
                return False
            continue
        for p in paths:
            if not p.startswith("/"):
                return False
            p = os.path.normpath(p)
            if p == root or p.startswith(root + os.sep) or root.startswith(p.rstrip(os.sep) + os.sep):
                return False
    return True


def _exploration_deny(command, server, root=None):
    """Deny text for an exploration-only Bash command, or None. The ctx_* tool is
    ctx_read (cat/head/tail), ctx_search (grep/rg/ag), ctx_tree (ls/tree),
    ctx_glob (find/fd), else ctx_shell; mixed pipelines -> ctx_shell. With a
    `root`, a command that only touches absolute paths outside it is allowed."""
    segments = _exploration_segments(command)
    if segments is None:
        return None
    if root is not None and _outside_project_only(command, segments, root):
        return None
    tools = {_EXPLORATION_TOOL.get(t[0], "ctx_shell") for t in segments}
    tool = tools.pop() if len(tools) == 1 else "ctx_shell"
    hint = _exploration_rewrite(segments[0]) if len(segments) == 1 else None
    return (
        f"DENY - this Bash command only reads files: use lean-ctx `{tool}`"
        f"{' as ' + hint if hint else ''} "
        f"(not loaded? {load_hint(f'mcp__{server}__{tool}')})."
    )


def _exploration_rewrite(tokens):
    """Concrete ctx_* call for one simple read command, or None (text only)."""
    name, args = tokens[0], [t for t in tokens[1:] if not t.startswith("-")]
    if name in ("cat", "head", "tail") and args:
        return f"`ctx_read path={args[-1]}`"
    if name in ("grep", "rg", "ag") and args:
        where = f" path={args[1]}" if len(args) > 1 else ""
        return f"`ctx_search pattern={args[0]}{where}`"
    if name in ("ls", "tree"):
        return f"`ctx_tree path={args[0] if args else '.'}`"
    if name in ("find", "fd") and args:
        return f"`ctx_glob pattern={args[-1]}`"
    return None


def _targets_outside_root(root, tool, tinput):
    """True when the call names an absolute path outside `root`: ctx_search/ctx_glob
    fail there with 'path escapes project root' (e.g. /Users/jerry/worktrees)."""
    if not isinstance(tinput, dict):
        return False
    p = tinput.get("path")
    if tool == "Bash" or not isinstance(p, str) or not p:
        return False  # Bash args are not reliably paths: keep the deny
    p = Path(p).resolve()
    return root.resolve() not in (p, *p.parents)
