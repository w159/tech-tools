#!/usr/bin/env python3
"""UserPromptSubmit hook - optimize a prompt through a local model before Claude sees it.

Automates the manual loop of "run my prompt through `ollama run prompt-optimizer:latest`
first, then paste the result". When triggered, this pipes the raw prompt through the
optimizer model and injects the rewritten spec into Claude's context as a system reminder
(via hookSpecificOutput.additionalContext) - it augments, it does not replace the prompt.

Design constraints (these drive every decision here):
  * The optimizer is SLOW (tens of seconds) and UserPromptSubmit is SYNCHRONOUS - an async
    hook would deliver the rewrite a turn too late. So we must NOT run on every prompt.
    Default mode is TRIGGER-GATED: only prompts that opt in pay the latency; everything
    else is an instant passthrough (exit 0, no output).
  * It must NEVER block or break prompt submission. Any failure (no ollama, model missing,
    timeout, empty output) -> silent passthrough. The user's prompt always goes through.

The optimizer is reached two ways, in priority order: (1) an explicit command override,
(2) the ollama HTTP API at /api/generate - pristine text, no terminal renderer - falling
back to the `ollama run` CLI if the server is unreachable. The CLI path strips the word-wrap
control noise the renderer emits; the API path needs none.

The optimizer runs ONLY on opt-in: a prompt that starts with a trigger prefix. The
atlas-prompt skill is separate: it rewrites in the main session and has a judge model check the
result. Every other prompt passes through untouched. A bare `SKIP` token returned by the model (its own
trivial-input verdict) is treated as a passthrough rather than injected.

Configuration (environment variables):
  ATLAS_OPTIMIZE          off | trigger            (default: trigger; legacy `always` = trigger)
  ATLAS_OPTIMIZE_TRIGGER  comma-separated prefixes  (default: "opt:,optimize:,++")
  ATLAS_OPTIMIZER_MODEL   ollama model tag          (default: prompt-optimizer:latest)
  ATLAS_OLLAMA_URL        ollama base URL; falls back to $OLLAMA_HOST, then
                                http://127.0.0.1:11434
  ATLAS_OPTIMIZE_CMD      override: run this instead of ollama. "{prompt}" is
                                substituted, else the prompt is appended as the final argv item
  ATLAS_OPTIMIZE_TIMEOUT  total seconds (API + CLI fallback share it) before giving up
                                (default: 25; hooks.json caps UserPromptSubmit at 120)
  ATLAS_OPTIMIZE_MINLEN   skip triggered prompts shorter than this many chars
                                (default: 12)
  ATLAS_OPTIMIZE_VERBOSE  if set, print a one-line stderr banner (quiet by default)
  ATLAS_OPTIMIZE_LOG      if set, append an audit line (orig -> optimized) to this file

Wire it up (settings.json) with a generous timeout so Claude Code does not kill the
optimizer mid-run:
  "UserPromptSubmit": [
    { "hooks": [ { "type": "command",
                   "command": "python3 ~/.claude/hooks/prompt_optimizer.py",
                   "timeout": 120 } ] }
  ]

Stdlib only, so the skill stays portable.
"""

from __future__ import annotations

import contextlib
import functools
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

import prompt_decision
from prompt_decision import _is_loopback  # one loopback definition, shared

urllib = prompt_decision.urllib  # lazy: see prompt_decision._LazyUrllib

sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
)
import atlas_env  # noqa: E402
import atlas_loop  # noqa: E402
import atlas_hook_guard  # noqa: E402

# The ollama CLI renderer rewrites partial words at the wrap boundary using cursor-back +
# erase sequences (e.g. "data c\x1b[1D\x1b[K\nconsistency"). Stripping those codes naively
# leaves the dangling "c"; we must INTERPRET them like a terminal to get clean text. The HTTP
# API path emits no codes, so this is a no-op there.
_CSI = re.compile(r"\x1b\[([0-9;]*)([A-Za-z])")
_OSC = re.compile(r"\x1b\][^\x07]*\x07")  # OSC (e.g. window-title) sequences

DEFAULT_TRIGGERS = ("opt:", "optimize:", "++")
DEFAULT_MODEL = "prompt-optimizer:latest"


def _env(name: str, default: str) -> str:
    val = os.environ.get(name, "").strip()
    return val if val else default


def _env_num(name: str, default, cast):
    """Read a numeric env var, falling back to default on a bad value - never blocks."""
    try:
        return cast(_env(name, str(default)))
    except (ValueError, TypeError):
        return default


def clean(text: str) -> str:
    """Render terminal control sequences (cursor moves, erase) into the text they'd display."""
    text = _OSC.sub("", text)
    out_lines: list[str] = []
    line: list[str] = []
    pos = 0
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == "\x1b":
            m = _CSI.match(text, i)
            if not m:
                i += 1
                continue
            num_s, cmd = m.group(1), m.group(2)
            # Multi-param CSI sequences (e.g. SGR "38;5;108m") aren't single ints -
            # they're not D/C/K anyway, so treat them as the ignored default.
            try:
                num = int(num_s) if num_s else 0
            except ValueError:
                num = 0
            if cmd == "D":  # cursor back
                pos = max(0, pos - (num or 1))
            elif cmd == "C":  # cursor forward
                pos = min(len(line), pos + (num or 1))
            elif cmd == "K":  # erase from cursor to end of line (default mode 0)
                if num == 0:
                    del line[pos:]
            # color/style and other CSI codes are ignored
            i = m.end()
            continue
        if ch == "\r":
            pos = 0
        elif ch == "\n":
            out_lines.append("".join(line))
            line, pos = [], 0
        elif ch == "\x08":  # backspace
            pos = max(0, pos - 1)
        else:
            if pos < len(line):
                line[pos] = ch
            else:
                line.append(ch)
            pos += 1
        i += 1
    out_lines.append("".join(line))
    # drop leading/trailing blank lines without flattening internal structure
    while out_lines and not out_lines[0].strip():
        out_lines.pop(0)
    while out_lines and not out_lines[-1].strip():
        out_lines.pop()
    return "\n".join(ln.rstrip() for ln in out_lines).strip()


def match_trigger(prompt: str, triggers: tuple[str, ...]) -> tuple[bool, str]:
    """Return (matched, prompt_without_trigger). Case-insensitive on the prefix only."""
    stripped = prompt.lstrip()
    low = stripped.lower()
    for t in triggers:
        t = t.strip()
        if t and low.startswith(t.lower()):
            return True, stripped[len(t) :].lstrip()
    return False, prompt


def should_optimize(prompt: str) -> tuple[bool, str]:
    """Decide whether to optimize and return the (possibly de-triggered) prompt to send."""
    mode = _env("ATLAS_OPTIMIZE", "trigger").lower()
    if mode == "off":
        return False, prompt
    # Never touch slash commands - they expand into their own prompts downstream.
    if prompt.lstrip().startswith("/"):
        return False, prompt
    triggers = tuple(
        _env("ATLAS_OPTIMIZE_TRIGGER", ",".join(DEFAULT_TRIGGERS)).split(",")
    )
    matched, body = match_trigger(prompt, triggers)
    minlen = _env_num("ATLAS_OPTIMIZE_MINLEN", 12, int)
    # Opt-in only: no trigger prefix, no optimizer run (legacy `always` mode included).
    if not matched:
        return False, prompt
    if len(body.strip()) < minlen:
        return False, prompt  # too trivial to be worth the latency
    return True, body


OPTIMIZER_TEMPLATE = (
    "Rewrite the request below into a structured task spec. Keep the user's intent and "
    "wording style. "
    "If the request is trivial (a greeting or acknowledgement), output exactly: SKIP\n\n"
    "----- REQUEST -----\n{prompt}\n----- END REQUEST -----"
)


def build_optimizer_prompt(body: str) -> str:
    """Wrap the user's prompt in the optimizer instructions."""
    return OPTIMIZER_TEMPLATE.format(prompt=body)


def override_command(prompt: str) -> list[str] | None:
    """argv for ATLAS_OPTIMIZE_CMD, or None if no override is set."""
    override = os.environ.get("ATLAS_OPTIMIZE_CMD", "").strip()
    if not override:
        return None
    import shlex

    if "{prompt}" in override:
        # Split the template FIRST, then substitute into each token, so a multi-word
        # prompt stays a single argv item instead of being word-split.
        return [tok.replace("{prompt}", prompt) for tok in shlex.split(override)]
    return shlex.split(override) + [prompt]


def _run_argv(cmd: list[str], timeout: float) -> str | None:
    try:
        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        return None
    if proc.returncode != 0:
        return None
    return clean(proc.stdout or "") or None


def ollama_base_url() -> str:
    """Resolve the ollama base URL from config, normalizing a bare host:port."""
    url = (
        os.environ.get("ATLAS_OLLAMA_URL")
        or os.environ.get("OLLAMA_HOST")
        or "http://127.0.0.1:11434"
    ).strip()
    if not url.startswith(("http://", "https://")):
        url = "http://" + url
    return url.rstrip("/")


def _remote_refused(url: str) -> bool:
    """True when `url` is not loopback and prompt_decision's opt-in (ATLAS_DECISION_ALLOW_REMOTE=1) is
    unset. The prompt is user text: it stays on this machine unless the user said otherwise."""
    return (
        not _is_loopback(url)
        and os.environ.get("ATLAS_DECISION_ALLOW_REMOTE", "").strip() != "1"
    )


def _refuse_notice(url: str) -> None:
    """Say why nothing was sent (stderr + fault row); the host only, a URL may carry credentials."""
    try:
        host = urllib.parse.urlsplit(url).hostname or "?"
    except ValueError:
        host = "?"
    msg = (
        "prompt_optimizer: refusing to send the prompt to non-loopback ollama host %s "
        "(set ATLAS_DECISION_ALLOW_REMOTE=1 to allow)" % host
    )
    sys.stderr.write("[atlas] " + msg + "\n")
    try:
        atlas_hook_guard.fault("prompt_optimizer", RuntimeError(msg), None)
    except Exception:  # noqa: BLE001 -- the notice above already went out
        pass


def _cli_host_url() -> str:
    """Where `ollama run` will connect: the CLI reads OLLAMA_HOST itself, never ATLAS_OLLAMA_URL."""
    host = os.environ.get("OLLAMA_HOST", "").strip()
    if not host:
        return "http://127.0.0.1:11434"
    return host if host.startswith(("http://", "https://")) else "http://" + host


# Set by run_via_api: True when its last call died on a timeout, so run_optimizer
# can skip the CLI fallback (a hung server will not answer the CLI either).
_api_timed_out = False


def run_via_api(prompt: str, model: str, timeout: float) -> str | None:
    """Hit the ollama HTTP API (clean text, no terminal renderer). None on any failure."""
    global _api_timed_out
    _api_timed_out = False
    url = ollama_base_url()
    if _remote_refused(url):
        _refuse_notice(url)
        return None
    body = json.dumps({"model": model, "prompt": prompt, "stream": False}).encode(
        "utf-8"
    )
    req = urllib.request.Request(
        ollama_base_url() + "/api/generate",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    # Empty ProxyHandler: urlopen would honor HTTP(S)_PROXY and send the prompt off-machine.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as resp:
            data = json.loads(resp.read())
    except (urllib.error.URLError, OSError, ValueError, TimeoutError) as exc:
        reason = getattr(exc, "reason", None)
        _api_timed_out = isinstance(exc, TimeoutError) or isinstance(
            reason, TimeoutError
        )
        return None
    return clean(data.get("response", "")) or None


def run_optimizer(prompt: str) -> str | None:
    """Optimize via override cmd -> HTTP API -> CLI fallback. Returns cleaned text or None.

    One shared deadline (ATLAS_OPTIMIZE_TIMEOUT, default 25 s) covers the API call and
    the CLI fallback, and an API timeout skips the fallback: the hook must finish well
    inside hooks.json's UserPromptSubmit cap."""
    timeout = _env_num("ATLAS_OPTIMIZE_TIMEOUT", 25.0, float)
    deadline = time.monotonic() + timeout
    override = override_command(prompt)
    if override is not None:
        return _run_argv(override, timeout)
    model = _env("ATLAS_OPTIMIZER_MODEL", DEFAULT_MODEL)
    # Prefer the HTTP API (pristine output); fall back to the CLI if the server is down.
    global _api_timed_out
    _api_timed_out = False  # a stubbed/previous run_via_api must not leak its verdict
    via_api = run_via_api(prompt, model, timeout)
    if via_api:
        return via_api
    remaining = deadline - time.monotonic()
    if _api_timed_out or remaining <= 0:
        return None
    if shutil.which("ollama"):
        if _remote_refused(_cli_host_url()):
            _refuse_notice(_cli_host_url())
            return None
        return _run_argv(["ollama", "run", model, prompt], remaining)
    return None


# --- orchestration arming: classify substantive engineering prompts -----------
#
# The orchestration flag (atlas_db.mark_orchestrating) used to be set only AFTER a
# dispatch had already happened, so a session that opened with real engineering work
# but never dispatched was never nudged to dispatch. This classifier arms the flag up
# front from the UserPromptSubmit text alone. It is deliberately CONSERVATIVE: a
# wrongly-armed chat session gets denied by the dispatch tripwire, so a false positive
# costs more than a false negative. The default verdict is "trivial" unless a real
# engineering signal (an error report, or a strong action verb anchored to code or
# multiple steps) is present. mark_orchestrating stays the single writer of the flag.

ENGINE_NUDGE = (
    "[atlas-orchestrate] Session armed as an orchestration run: invoke the "
    "atlas:atlas-orchestrate skill and dispatch wave 1 to subagents instead of working inline."
)

LOOP_NUDGE = (
    "[atlas-orchestrate] Session armed as an orchestration run: use the atlas:atlas-orchestrate skill and do the "
    "work in this loop. After a code change, one atlas:verifier checks it."
)

# ---- routing: prompt -> (class, effort) -> resolved team -> next command ----
_CLOSING_ROLES = frozenset(
    {"planner", "verifier", "completeness-critic", "docs-curator", "docs-auditor"}
)
# Classes whose workers only read: they size a tmux team, not a writing crew.
_READ_ONLY_CLASSES = frozenset({"audit", "verify", "db", "db-audit", "ui-test"})
# Read-only roles that run in-process when the tripwire's team gate does not route (completion_gate_core.READ_ONLY_ROLES).
_IN_PROCESS_ROLES = frozenset({"explorer", "db-prober"})
_MATRIX_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "contracts", "scope-matrix.json"
)
_FINISH_LINE = (
    "Finish the whole task: work through ordinary errors and timeouts, and stop only for a "
    "deliberate blocker or a decision that is the user's."
)
_NUDGE_MAX_BYTES = 700
# A crew nudge carries the whole runnable command (an absolute plugin path, the session id, the CHANGELOG
# line), and it replaces the lead's planning turns, so it gets a larger budget than an advisory nudge.
_CREW_NUDGE_MAX_BYTES = 900
_WORD_RE = re.compile(r"[a-z][a-z-]*")
_CUE_WORD_RE = re.compile(r"[a-z][a-z_-]*")
_FILE_REF_RE = re.compile(
    r"[\w./-]+\.(?:py|ts|tsx|js|jsx|go|rs|java|rb|php|sql|json|ya?ml|toml|sh|"
    r"c|cc|cpp|h|hpp|css|scss|html|vue|svelte|md)\b",
    re.IGNORECASE,
)
_SYMBOL_REF_RE = re.compile(
    r"`[^`\s]+`|\b[A-Za-z]\w*_\w+\b|\b[a-z]+[A-Z]\w*\b|\b\w+\(\)"
    r"|\b(?:class|def|function|interface|struct|enum)\s+\w+"
)
_HIGH_EFFORT_RE = re.compile(
    r"\b(?:whole|entire|full)\s+(?:repo|repository|codebase|project|tree|plugin)\b"
    r"|\b(?:audit|review|check|scan|sweep)\s+(?:all|every|everything)\b"
    r"|\b(?:across|throughout)\s+(?:the\s+)?(?:whole\s+)?"
    r"(?:repo|repository|codebase|project|tree|plugins?|surfaces|modules|services)\b"
    r"|\b(?:all|every)\s+(?:the\s+)?(?:files?|modules?|hooks?|surfaces?|plugins?|packages?|"
    r"services?|scripts?|components?|endpoints?)\b"
    r"|\bmany\s+(?:files|surfaces|modules)\b|\b(?:repo|codebase)-wide\b",
    re.IGNORECASE,
)


@functools.lru_cache(maxsize=4)
def _load_vocab(path: str) -> dict:
    with open(path) as f:
        matrix = json.load(f)
    vocab = {c: c for c in matrix.get("classes", {})}
    for alias, target in (matrix.get("class_aliases") or {}).items():
        vocab.setdefault(alias, target)
    return vocab


def _scope_vocab() -> dict:
    """The matrix vocab, read once per process (keyed on the path)."""
    return _load_vocab(_MATRIX_PATH)


_ACTION_VERBS = frozenset(
    "add audit build change convert create delete document fix implement "
    "migrate move refactor remove rename replace review rewrite test update "
    "upgrade write".split()
)


_NEGATORS = frozenset({"not", "no", "without", "skip", "never", "nor", "stop", "avoid", "ignore"})
# "dont", "shouldnt" ... typed without the apostrophe; "n't" forms are split by _normalize.
_NEG_CONTRACTIONS = frozenset(
    "dont doesnt didnt shouldnt wouldnt couldnt wont cant isnt arent wasnt werent".split()
)
# Words a negator skips to reach the word it governs: "no need to test", "without a review",
# "don't just review it", "not only audit".
_NEG_FILLERS = frozenset(
    "to need for of a an the any more further really even actually also be just only full "
    "another".split()
)
# "has no tests" / "there is no review": existence, not a negation of a verb.
_NO_EXISTENCE_BEFORE = frozenset("has have had having with there is are was were got getting".split())
# After a negator a state word is the subject's condition, not a class verb: "login does not work".
_STATE_WORDS = frozenset(
    "work works working worked pass passes passing passed fail fails failing failed run runs "
    "running start starts starting load loads loading compile compiles compiling".split()
)
# Words that open the positive half of "not X, just Y" / "not X but Y".
_POSITIVE_MARKERS = frozenset({"just", "only", "but", "rather"})
_NEG_REACH = 3  # a negated non-class verb ("break", "touch") shields the next few words of its clause
_WRITE_VERBS = frozenset(
    "fix add implement build change ship create drop alter update rename refactor".split()
)
_PHRASES = {
    "double check": "double_check",
    "make sure": "make_sure",
    "check that": "check_that",
    "look over": "look_over",
    "read through": "read_through",
    "go through": "go_through",
    "what does": "what_does",
    "how does": "how_does",
    "what is": "what_is",
    "should we": "should_we",
    "click through": "click_through",
    "walk through": "walk_through",
    "real browser": "real_browser",
    "migration guide": "migration_guide",
    "release notes": "release_notes",
    "stack trace": "stack_trace",
    "does nothing": "does_nothing",
    "sort it out": "sort_it_out",
    "regression test": "regression_test",
    "read only": "read_only",
    "instead of": "instead_of",
    "rather than": "rather_than",
}
# Cue words beyond the scope-matrix class names and aliases: word -> (class, weight). A class name or alias
# not listed here counts 2.0 for its own class. The class with the highest total weight wins; ties go to the
# earliest cue. Weights only need to order competing signals ("fix the audit script" is fix: both 2.0, fix
# comes first; "add a changelog entry for the proxy fix" is docs: changelog 2.5 beats fix 2.0).
_CUES: dict[str, tuple[str, float]] = {}


def _cues(cls: str, weight: float, words: str) -> None:
    for w in words.split():
        _CUES[w] = (cls, weight)


_cues("implement", 2.0, "implement build feature refactor")
_cues("implement", 1.0, "add create rename port wire move tidy change update ship ship_it")
_cues("implement", 0.8, "write make")
_cues("fix", 2.0, "fix fixes fixed fixing repair crash crashes crashing crashed broken traceback stack_trace "
      "does_nothing sort_it_out stabilise stabilize")
_cues("fix", 1.8, "bug bugs wrong patch patches patched patching")
_cues("fix", 1.5, "fails failing failed flaky")
_cues("fix", 1.2, "exception exceptions")
_cues("fix", 1.0, "regression error errors")
_cues("verify", 2.2, "verify confirm validate double_check make_sure check_that")
_cues("audit", 2.0, "audit review investigate explore research explain look_over read_through what_does "
      "how_does what_is should_we recommendation")
_cues("docs", 2.5, "readme changelog migration_guide")
_cues("docs", 2.0, "doc docs documentation document")
_cues("docs", 1.5, "guide release_notes")
_cues("db", 2.0, "db migration query sql")
_cues("db", 1.5, "column table tables index")
_cues("db-audit", 3.5, "rls")
_cues("db-audit", 2.5, "database")
_cues("db-audit", 2.0, "schema roles privileges read_only")
_cues("db-audit", 1.5, "drift")
_cues("ui-test", 2.5, "ui uitest browser click_through real_browser")
_cues("ui-test", 2.0, "drive walk_through")
_cues("ui-test", 1.5, "keyboard screens")
_cues("ui-test", 1.0, "form flow")
_cues("test", 2.0, "test tests coverage")
_cues("test", 3.0, "regression_test")
_cues("test", 1.0, "pytest")


def _normalize(text: str) -> str:
    text = text.lower().replace("\u2019", "'")
    text = re.sub(r"\bwon't\b", "will not", text)
    text = re.sub(r"\bcan't\b", "can not", text)
    text = re.sub(r"(\w+)n't\b", r"\1 not", text)
    text = re.sub(r"\b(%s)\b" % "|".join(_NEG_CONTRACTIONS), "do not", text)
    # "I don't think we need an audit": the negator governs what follows "think we need".
    text = re.sub(
        r"\bdo not (?:think|believe|reckon) (?:that )?(?:we|you|i|it)(?: really)? (?:need|have to|should)\b",
        "do not",
        text,
    )
    for phrase, token in _PHRASES.items():
        text = re.sub(r"\b%s\b" % phrase.replace(" ", r"\s+"), token, text)
    return text


def _cue_of(word: str, vocab: dict) -> tuple[str, float] | None:
    for form in (word, word[:-1] if word.endswith("s") else None):
        if form is None:
            continue
        if form in _CUES:
            return _CUES[form]
        if form in vocab:
            return vocab[form], 2.0
    if word.endswith("error") and len(word) > 5:  # KeyError, TypeError ...
        return "fix", 2.0
    return None


def _heuristic_class(words_text: str, vocab: dict) -> str:
    """Class of a prompt by weighted cue words, with negation that removes only the negated class verb.

    A negator ("not", "don't", "shouldn't", "no need to", "without", "skip", "never", "stop", "instead of")
    governs the next content word: a class cue there is dropped ("do not audit, just implement x" is
    implement), a state word ("login does not work") is no negation at all and counts as a failure cue, and
    any other verb ("don't break the build") shields the next few words. Cues after just/only/but/rather
    once something was negated count 1.5x. A negation never turns a write ask into a read-only class."""
    text = _normalize(words_text)
    entries: list[tuple[int, str, float]] = []  # (position, class, weight)
    write_present = False
    negated_any = False
    pos = 0
    for clause in re.split(r"[,.;:!?\n()]+", text):
        words = [w.strip("-") for w in _CUE_WORD_RE.findall(clause)]
        dead: set[int] = set()
        boost = False
        for i, word in enumerate(words):
            if i in dead:
                continue
            if word in _POSITIVE_MARKERS and negated_any:
                boost = True
                continue
            is_neg = word in _NEGATORS or word in ("instead_of", "rather_than")
            if word == "no" and i and words[i - 1] in _NO_EXISTENCE_BEFORE:
                is_neg = False
            if is_neg:
                negated_any = True
                j = i + 1
                while j < len(words) and words[j] in _NEG_FILLERS:
                    j += 1
                if j >= len(words):
                    continue
                target = words[j]
                if target in _STATE_WORDS:
                    entries.append((pos + j, "fix", 2.0))
                    dead.add(j)
                elif _cue_of(target, vocab):
                    dead.add(j)
                    while j + 2 < len(words) and words[j + 1] in ("or", "nor") and _cue_of(words[j + 2], vocab):
                        dead.add(j + 2)
                        j += 2
                else:
                    dead.update(range(j, min(len(words), j + _NEG_REACH)))
                continue
            cue = _cue_of(word, vocab)
            if cue:
                entries.append((pos + i, cue[0], cue[1] * (1.5 if boost else 1.0)))
            if word in _WRITE_VERBS or word.rstrip("s") in _WRITE_VERBS:
                write_present = True
        pos += len(words) + 1
    if not entries:
        return "implement"
    totals: dict[str, list] = {}
    for p, cls, weight in entries:
        t = totals.setdefault(cls, [0.0, p])
        t[0] += weight
    best = max(totals, key=lambda c: (round(totals[c][0], 6), -totals[c][1]))
    if negated_any and write_present and best in ("audit", "db-audit"):
        best = "db" if best == "db-audit" else ("fix" if "fix" in totals else "implement")
    return best


def classify_scope(prompt: str) -> tuple[str, str]:
    """Keyword (task_class, effort) for a prompt.

    ponytail: keyword heuristic over scope-matrix class names and aliases, with
    clause-local negation ("do not audit, just implement x" is implement), and
    a count of distinct action verbs (2+ jobs is never low); the ceiling is
    word matching (no deeper intent). route_scope asks the decision model first
    and falls back to this when it is off, slow or unsure.
    """
    text = prompt or ""
    files = {m.lower() for m in _FILE_REF_RE.findall(text)}
    rest = _FILE_REF_RE.sub(" ", text)
    rest = _CODE_ANCHOR.sub(" ", rest)
    symbols = {m.lower() for m in _SYMBOL_REF_RE.findall(rest)}
    words_text = _SYMBOL_REF_RE.sub(" ", rest).lower()
    try:
        vocab = _scope_vocab()
    except Exception:
        vocab = {}
    task_class = _heuristic_class(words_text, vocab)
    if _HIGH_EFFORT_RE.search(text) or len(files) >= 4:
        effort = "high"
    elif (
        len(files) <= 1
        and len(symbols) <= 1
        and (files or symbols)
        and len(text) <= 240
        and len(_ACTION_VERBS.intersection(_WORD_RE.findall(words_text))) <= 1
    ):
        effort = "low"
    else:
        effort = "medium"
    return task_class, effort


def route_scope(prompt: str) -> tuple[str, str]:
    """(task_class, effort): the decision model's answer when it is confident (>= 0.8) and valid,
    else classify_scope for whichever of the two it did not settle. One request serves this and the
    arming band (prompt_decision.prompt_answers). ATLAS_DECISION=off skips the model."""
    task_class, effort = classify_scope(prompt)
    model = {"task_class": None, "effort": None}
    if not atlas_env.knob_off("ATLAS_DECISION"):
        try:
            model = prompt_decision.route_choice(prompt)
        except Exception:
            pass
    used_model = bool(model["task_class"] or model["effort"])
    try:
        import atlas_analytics

        atlas_analytics.record("decision.route.model" if used_model else "decision.route.fallback")
        if model["task_class"]:  # the model answered a class: does it agree with the keyword router?
            atlas_analytics.record(
                "decision.route.agree" if model["task_class"] == task_class else "decision.route.disagree"
            )
    except Exception:  # noqa: BLE001, S110 -- telemetry never changes a route
        pass
    return model["task_class"] or task_class, model["effort"] or effort


ROUTING_CORPUS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "routing_corpus.jsonl")


def eval_routing(corpus_path: str | None = None, use_model: bool = False, url: str | None = None) -> dict:
    """Score task-class routing on the labeled corpus (jsonl rows: prompt, class, effort).

    {"total": n, "heuristic": {"correct", "accuracy", "misses": [(want, got, prompt)]}, "model": ...}.
    "model" is None unless use_model; {"available": False} when no decision endpoint answered (no number
    is made up); else {"available": True, "answered", "correct" (of answered), "accuracy" (of answered),
    "combined_correct" (model class when confident, else the keyword class), "misses"}."""
    with open(corpus_path or ROUTING_CORPUS, encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh if line.strip()]
    misses = []
    for r in rows:
        got = classify_scope(r["prompt"])[0]
        if got != r["class"]:
            misses.append((r["class"], got, r["prompt"]))
    out: dict = {
        "total": len(rows),
        "heuristic": {
            "correct": len(rows) - len(misses),
            "accuracy": (len(rows) - len(misses)) / len(rows) if rows else None,
            "misses": misses,
        },
        "model": None,
    }
    if not use_model:
        return out
    saved = os.environ.get("ATLAS_DECISION_URL")
    if url:
        os.environ["ATLAS_DECISION_URL"] = url
    try:
        prompt_decision.reset_cache()
        probe = prompt_decision.task_class_question()
        if not probe or prompt_decision.ask("probe", {"task_class": probe}) is None:
            out["model"] = {"available": False}
            return out
        answered = correct = combined = 0
        model_misses = []
        for r in rows:
            prompt_decision.reset_cache()
            picked = prompt_decision.route_choice(r["prompt"])["task_class"]
            fallback = classify_scope(r["prompt"])[0]
            if picked:
                answered += 1
                if picked == r["class"]:
                    correct += 1
                else:
                    model_misses.append((r["class"], picked, r["prompt"]))
            combined += (picked or fallback) == r["class"]
        out["model"] = {
            "available": True,
            "answered": answered,
            "correct": correct,
            "accuracy": correct / answered if answered else None,
            "combined_correct": combined,
            "misses": model_misses,
        }
        return out
    finally:
        if url:
            if saved is None:
                os.environ.pop("ATLAS_DECISION_URL", None)
            else:
                os.environ["ATLAS_DECISION_URL"] = saved


def _eval_cli(argv: list[str]) -> int:
    result = eval_routing(use_model="--model" in argv)
    n, h = result["total"], result["heuristic"]
    print("corpus: %d prompts (%s)" % (n, os.path.basename(ROUTING_CORPUS)))
    print("heuristic: %d/%d = %.3f" % (h["correct"], n, h["accuracy"] or 0.0))
    m = result["model"]
    if m is None:
        print("model: skipped (pass --model to score the decision endpoint)")
    elif not m["available"]:
        print("model: unavailable (no decision endpoint answered)")
    else:
        print(
            "model: %d/%d = %.3f of the %d it answered with confidence >= %.1f; with keyword fallback %d/%d = %.3f"
            % (m["correct"], m["answered"], m["accuracy"] or 0.0, m["answered"],
               prompt_decision.ROUTE_CONFIDENCE_MIN, m["combined_correct"], n, m["combined_correct"] / n)
        )
    for label, misses in (("heuristic", h["misses"]), ("model", (m or {}).get("misses") or [])):
        if misses:
            print("%s confusions (want -> got):" % label)
            for want, got, prompt in misses:
                print("  %s -> %s | %s" % (want, got, prompt))
    return 0


def _working_seats(team: list) -> int:
    return sum(
        int(s.get("count", 1) or 1)
        for s in team
        if s.get("role") and s["role"] not in _CLOSING_ROLES
    )


def _scope_root(cwd) -> str:
    base = cwd or os.getcwd()
    try:
        import atlas_paths

        return atlas_paths.project_root(base) or base
    except Exception:
        return base


_SCOPE_TTL_S = 12 * 3600  # a stored scope outlives short follow-ups, not a new working day


def _scope_file(session_id: str, root: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", session_id)[:128]
    return os.path.join(root, ".atlas", ".run", "atlas-scope", safe + ".json")


def _root_is_project(root: str) -> bool:
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        return atlas_db.is_existing_project(root)
    except Exception:
        return False


def _prune_scopes(path: str) -> None:
    """Drop scope files older than the TTL: resolved_scope ignores them anyway."""
    d = os.path.dirname(path)
    cutoff = time.time() - _SCOPE_TTL_S
    for name in os.listdir(d):
        p = os.path.join(d, name)
        try:
            if name.endswith(".json") and os.path.getmtime(p) < cutoff:
                os.remove(p)
        except OSError:
            pass


def _store_scope(session_id: str, cwd, record: dict | None) -> None:
    try:
        root = _scope_root(cwd)
        path = _scope_file(session_id, root)
        if record is None:
            if os.path.exists(path):
                os.remove(path)
            return
        if not _root_is_project(root):
            return  # .atlas is a project marker: never turn a plain dir into one
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _prune_scopes(path)
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(record, f)
        os.replace(tmp, path)
    except Exception:
        pass


def resolved_scope(session_id: str, root: str | None = None) -> dict | None:
    """The scope arm_orchestration resolved for this session, else None.

    Keys: task_class, effort, working_seats. Never raises."""
    try:
        sid = (session_id or "").strip()
        if not sid:
            return None
        base = root or os.getcwd()
        for cand in dict.fromkeys((base, _scope_root(base))):
            path = _scope_file(sid, cand)
            if not os.path.isfile(path):
                continue
            with open(path) as f:
                rec = json.load(f)
            # A non-arming prompt ("ok") keeps the scope; only its own timestamp expires it.
            if rec.get("ts") and time.time() - float(rec["ts"]) > _SCOPE_TTL_S:
                continue
            return {
                "task_class": str(rec["task_class"]),
                "effort": str(rec["effort"]),
                "working_seats": int(rec["working_seats"]),
            }
    except Exception:
        return None
    return None


_CREW_SRC_EXTS = ("py", "ts", "tsx", "js", "go", "rs")
_DIR_REF_RE = re.compile(r"(?<![\w./-])([A-Za-z_][\w.-]*(?:/[\w.-]+)*)/")
_RUNNER_REF_RE = re.compile(
    r"`((?:python3?\s+-m\s+pytest|pytest|uv\s+run\s+pytest|npm\s+(?:run\s+)?test|yarn\s+test|"
    r"pnpm\s+test|bun\s+test|go\s+test|cargo\s+test|make\s+test)[^`]*)`"
)
_NOT_WORK_DIRS = frozenset({"docs", "tests", "test", ".atlas", ".git", "node_modules", ".claude"})


def _scripts_dir() -> str:
    """The plugin's scripts dir as an absolute path: the lead pastes the nudge into a Bash call, where
    ${CLAUDE_PLUGIN_ROOT} is not set, so a placeholder there is a command that cannot run."""
    root = os.environ.get("CLAUDE_PLUGIN_ROOT", "").strip()
    if root:
        return os.path.join(root, "scripts")
    return os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))


def _spec_heads(text: str) -> list:
    """Markdown heading texts outside fenced code blocks (atlas_crew._headings, kept local to the hook)."""
    out, fence = [], None
    for line in text.splitlines():
        st = line.strip()
        if fence:
            if re.fullmatch(re.escape(fence[0]) + "{%d,}" % len(fence), st):
                fence = None
            continue
        m = re.match(r"(`{3,}|~{3,})(.*)$", st)
        if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
            fence = m.group(1)
            continue
        h = re.match(r"^#{1,6}\s+(.*?)\s*#*\s*$", line)
        if h:
            out.append(h.group(1).strip())
    return out


def _spec_covers(spec_path: Path, rels: list) -> bool:
    """True when the spec has a section heading naming at least 2 of `rels`, and at least half of them.
    A heading names a file the way atlas_crew._heading_for finds it: it holds the path, else the file
    name, else the stem as a whole word. An unreadable spec covers nothing."""
    try:
        heads = _spec_heads(spec_path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return False
    hit = 0
    for rel in rels:
        name, stem = Path(rel).name, Path(rel).stem
        if any(rel in h or name in h or re.search(rf"\b{re.escape(stem)}\b", h, re.I) for h in heads):
            hit += 1
    return hit >= 2 and hit * 2 >= len(rels)


def crew_command(cwd, prompt: str, session: str = "") -> str | None:
    """The exact `atlas_crew.py run` command for a spec-driven multi-file job in this repo, else None.

    Repo-aware: the spec is a .md the prompt names (or SPEC.md / spec.md / docs/SPEC.md); the files are
    the dominant source extension of a directory the prompt names, two or more files; the check is a
    backticked test command from the prompt, else `python3 -m pytest -q` when tests/ holds test_*.py.
    The spec must be a per-file spec for those files: it needs a section heading naming at least 2 of the
    planned files (the glob minus __init__.py, conftest.py, test_*) and at least half of them, matched as
    atlas_crew._heading_for matches (path, else file name, else stem as a word). The first candidate spec
    that passes is used; none passes -> None; an unreadable spec does not match.
    None when any piece is missing, so a guess never reaches the lead as a runnable command."""
    try:
        root = Path(_scope_root(cwd))
        text = prompt or ""
        specs = [
            m
            for m in _FILE_REF_RE.findall(text)
            if m.lower().endswith(".md")
            and (root / m).is_file()
            and Path(m).name.upper() not in ("CHANGELOG.MD", "README.MD", "ROADMAP.MD")
        ] or [c for c in ("SPEC.md", "spec.md", "docs/SPEC.md") if (root / c).is_file()]
        if not specs:
            return None
        best = None
        best_rels: list = []
        for d in dict.fromkeys(_DIR_REF_RE.findall(text)):
            if d.split("/")[0] in _NOT_WORK_DIRS or not (root / d).is_dir():
                continue
            for ext in _CREW_SRC_EXTS:
                rels = [
                    f.relative_to(root).as_posix()
                    for f in sorted((root / d).glob("*." + ext))
                    if f.is_file()
                    and f.name not in ("__init__.py", "conftest.py")
                    and not f.name.startswith("test_")
                ]
                n = len(rels)
                if n >= 2 and (best is None or n > best[2]):
                    best, best_rels = (d, ext, n), rels
        if best is None:
            return None
        d, ext, _ = best
        spec = next((c for c in specs if _spec_covers(root / c, best_rels)), None)
        if spec is None:
            return None
        m = _RUNNER_REF_RE.search(text)
        check = m.group(1).strip() if m else None
        tests_dir = root / "tests"
        if check is None and ext == "py" and any(tests_dir.glob("test_*.py")):
            check = "python3 -m pytest -q"
        if not check:
            return None
        stems = [f.stem for f in (root / d).glob("*." + ext) if f.name != "__init__.py"]
        tests = ""
        if ext == "py" and stems and sum((tests_dir / f"test_{s}.py").is_file() for s in stems) * 2 >= len(stems):
            tests = " --tests 'tests/test_{stem}.py'"
        sess = f" --session {shlex.quote(session)}" if session else ""
        return (
            f'python3 "{os.path.join(_scripts_dir(), "atlas_crew.py")}" run --spec {shlex.quote(spec)} '
            f"--files '{d}/*.{ext}'{tests} --check {shlex.quote(check)}{sess} --wait 110 "
            "--changelog '<one line: what changed>'"
        )
    except Exception:
        return None


def _loop_nudge(task_class: str, effort: str, team: list) -> str:
    """Loop mode: what the main agent does itself, what it calls after, and where the methods are."""
    split = atlas_loop.split([s.get("role") for s in team])
    if "implementer" in split["self"] and "verifier" not in split["after"]:
        split["after"].append("verifier")  # the phase gate wants a verifier's finding whatever the size of the change
    scope = "%s/%s" % (task_class, effort)
    parts = ["[atlas-orchestrate] Session armed: use the atlas:atlas-orchestrate skill. Route %s." % scope]
    if split["self"]:
        parts.append(
            "Do the work yourself in this conversation, not in a subagent. Methods to load when you need one: "
            "%s/{%s}.md." % (atlas_loop.PLUGIN / atlas_loop.PROCEDURES, ",".join(split["self"]))
        )
    if split["after"]:
        parts.append(
            "%s one %s, SCOPE: %s."
            % ("Then" if split["self"] else "Call", " and one ".join("atlas:" + r for r in split["after"]), scope)
        )
    parts.append("Independent slices at the same time: atlas_mux.py spawn-team --role R --count N.")
    if effort in ("low", "medium"):
        parts.append(_FINISH_LINE)
    return " ".join(parts)


def _route_nudge(task_class: str, effort: str, team: list, crew_cmd: str | None = None) -> str:
    seats = ", ".join(
        "%s x%d (%s)" % (s["role"], int(s.get("count", 1) or 1), s.get("model") or "default")
        for s in team
    )
    working = [s for s in team if s.get("role") not in _CLOSING_ROLES]
    n = _working_seats(team)
    scope = "%s/%s" % (task_class, effort)
    # The tripwire's team gate routes every atlas: dispatch to tmux (same predicate), so name that route.
    routed = atlas_hook_guard.team_gate_routes()
    # Without routing, read-only seats (explorer, db-prober) may run in-process and in parallel. A read-only
    # class with another worker (ui-test: ui-runtime-tester) keeps the team route.
    in_process = not routed and task_class in _READ_ONLY_CLASSES and all(
        s.get("role") in _IN_PROCESS_ROLES for s in working
    )
    if not in_process and (
        (n >= 2 and (task_class in _READ_ONLY_CLASSES or (routed and not crew_cmd))) or (n <= 1 and routed)
    ):
        # A single-seat team (closing-only teams included) names the role, so exactly that seat starts.
        role_flag = " --role %s" % (working or team)[0]["role"] if len(team) == 1 else ""
        nxt = (
            'Next: python3 "%s/atlas_mux.py" spawn-team%s '
            "--class %s --effort %s --task '<task>' (full tmux team; in-process is only for a "
            "single-slice lookup or a closing role)." % (_scripts_dir(), role_flag, task_class, effort)
        )
        if n <= 1 and effort in ("low", "medium"):
            nxt += " " + _FINISH_LINE
    elif in_process and n >= 2:
        nxt = (
            "Next: dispatch the %d read-only seats as parallel in-process atlas:* Agent calls in one "
            "message, each with SCOPE: %s (read-only roles need no tmux team)." % (n, scope)
        )
    elif n >= 2 and crew_cmd:
        nxt = (
            "Don't write those files or read them. ONE Bash call now: `%s` (a crew in THIS tree: "
            "worker per file, leases, live IRC; it adds your CHANGELOG line when green). Exit 0: its "
            "gate re-ran the check; don't re-run tests. Reply in two or three short sentences: pass count, "
            "files changed, what is next, so a reader who saw none of the work can follow. Exit 3: run the `wait` it prints. "
            "Exit 1: fix from check_tail." % crew_cmd
        )
    elif n >= 2:
        # No spec/files/check to build a runnable crew command from: never print one with
        # <placeholders> (crew_command must not reach the lead as a guess), name the route instead.
        nxt = (
            "Next: dispatch the %d working seats as atlas:* calls, each with SCOPE: %s; "
            "write a spec .md first to run them as a tmux crew with atlas_crew.py." % (n, scope)
        )
    else:
        role = (working or team)[0]["role"]
        nxt = (
            "Next: one in-process atlas:%s call with SCOPE: %s is the right size."
            % (role, scope)
        )
        if effort in ("low", "medium"):
            nxt += " " + _FINISH_LINE
    head = (
        "[atlas-orchestrate] Session armed: use the atlas:atlas-orchestrate skill "
        "and dispatch, not inline work."
    )
    if routed and not (crew_cmd and n >= 2):
        head = (
            "[atlas-orchestrate] Session armed: use the atlas:atlas-orchestrate skill "
            "and route to a tmux team, not inline work."
        )
    if crew_cmd and n >= 2 and task_class not in _READ_ONLY_CLASSES:
        head = "[atlas-orchestrate] Session armed."
        seats = "atlas crew"
    cap = _CREW_NUDGE_MAX_BYTES if crew_cmd and n >= 2 and task_class not in _READ_ONLY_CLASSES else _NUDGE_MAX_BYTES
    msg = " ".join((head, "Route %s -> %s." % (scope, seats), nxt))
    if len(msg.encode()) >= cap:
        msg = " ".join((head, "Route %s." % scope, nxt))
    if len(msg.encode()) >= cap:
        raise ValueError("route nudge too long")
    return msg


_MULTI_WORD_RE = re.compile(r"\b(?:files|modules|packages|across|every|each|all)\b", re.IGNORECASE)


def _names_one_file(prompt: str) -> bool:
    """True when the prompt names exactly one (non-markdown) file and no plural/sweeping scope word."""
    files = {
        m.lower()
        for m in _FILE_REF_RE.findall(prompt or "")
        if not m.lower().endswith(".md")
    }
    return len(files) == 1 and not _MULTI_WORD_RE.search(prompt or "")


def _single_worker_team(team: list) -> list:
    """The team with exactly one working seat (count 1); closing roles are kept."""
    out, kept = [], False
    for seat in team:
        if seat.get("role") in _CLOSING_ROLES:
            out.append(seat)
        elif not kept:
            out.append(dict(seat, count=1))
            kept = True
    return out


def _once_per_session(data: dict, nudge: str) -> str | None:
    """The nudge, or None when this session already received identical text."""
    try:
        session = (data.get("session_id") or "").strip()
        if not session:
            return nudge
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db
        import hashlib

        state = os.path.join(os.path.dirname(atlas_db.db_path()), "hookstate")
        os.makedirs(state, exist_ok=True)
        safe = re.sub(r"[^A-Za-z0-9_-]", "_", session)[:100]
        path = os.path.join(state, "routenudge-" + safe)
        digest = hashlib.sha1(nudge.encode()).hexdigest()  # noqa: S324 -- dedupe key, not security
        seen = []
        with contextlib.suppress(OSError):
            with open(path, encoding="utf-8") as fh:
                seen = fh.read().split()
        if digest in seen:
            return None
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("\n".join((seen + [digest])[-20:]))
        return nudge
    except Exception:
        return nudge  # dedupe is an optimization; never lose the nudge over it


def _routed_nudge(data: dict, prompt: str) -> str:
    session = (data.get("session_id") or "").strip()
    cwd = data.get("cwd")
    try:
        import atlas_resolve

        task_class, effort = route_scope(prompt)
        res = atlas_resolve.resolve(task_class, effort)
        team = list(res["team"])
        task_class, effort = res["task_class"], res["effort"]
        if task_class not in _READ_ONLY_CLASSES and _names_one_file(prompt):
            team = _single_worker_team(team)  # one named file: one worker, not a crew
        crew_cmd = (
            crew_command(cwd, prompt, session)
            if task_class not in _READ_ONLY_CLASSES and _working_seats(team) >= 2
            else None
        )
        # A spec with many files is parallel work: the crew command stays in both modes.
        msg = (
            _route_nudge(task_class, effort, team, crew_cmd)
            if crew_cmd or atlas_loop.team_mode()
            else _loop_nudge(task_class, effort, team)
        )
    except Exception as exc:
        try:
            atlas_hook_guard.fault("prompt_optimizer", "route resolve failed: %s" % exc)
        except Exception:
            pass
        _store_scope(session, cwd, None)
        return ENGINE_NUDGE if atlas_loop.team_mode() else LOOP_NUDGE
    _store_scope(
        session,
        cwd,
        {
            "task_class": task_class,
            "effort": effort,
            "working_seats": _working_seats(team),
            "team": team,
            "ts": time.time(),
        },
    )
    return msg


# Bare acknowledgements / greetings - always trivial regardless of other signals.
_TRIVIAL_ACKS = {
    "thanks",
    "thank you",
    "ty",
    "thx",
    "ok",
    "okay",
    "k",
    "kk",
    "cool",
    "nice",
    "great",
    "perfect",
    "awesome",
    "yes",
    "no",
    "yep",
    "nope",
    "yeah",
    "sure",
    "got it",
    "gotcha",
    "done",
    "lgtm",
    "hi",
    "hello",
    "hey",
    "yo",
    "sup",
}

# Strong engineering verbs: unambiguously technical intent on their own. A prompt
# carrying one of these is a work order even without a named file. Deliberately
# excludes verbs that also read as everyday chores in any domain.
_STRONG_ENGINEERING_VERBS = re.compile(
    r"\b(rebuild|implement|debug|refactor|audit|investigate|migrate|"
    r"optimi[sz]e|rewrite|integrate|deploy|patch|diagnose|troubleshoot|harden|"
    r"configure|scaffold|instrument|paralleli[sz]e|redesign|restructure|"
    r"reorgani[sz]e|provision|benchmark|profile)\b",
    re.IGNORECASE,
)

# Common action verbs that dominate everyday, non-engineering chatter as much as
# code work ("fix a sandwich", "add a bow", "remove the onions", "build a
# treehouse"). These signal engineering ONLY when anchored to a concrete code
# reference; on their own - even stacked into a multi-step list - they are chat.
_COMMON_VERBS = re.compile(
    r"\b(build|fix|add|remove|delete|create|resolve|wire\s+up)\b",
    re.IGNORECASE,
)

# Error-report / failing-command signals - a strong standalone signal.
_ERROR_SIGNAL = re.compile(
    r"(traceback \(most recent call last\)"
    r"|\b\w*(?:error|exception)\b\s*:"
    r"|\bfile \".*\", line \d+"
    r"|(?:^|\s)at\s+\S+\(.*:\d+\)"
    r"|\b[\w./-]+\.\w{1,5}:\d+\b"
    r"|command not found"
    r"|npm err!"
    r"|\bexit(?:ed)?\s+(?:code|status)\s+\d+"
    r"|segmentation fault"
    r"|\bpanic:"
    r"|assertionerror|stack ?trace)",
    re.IGNORECASE | re.MULTILINE,
)

# Concrete code references: filenames with code extensions, source paths, call
# syntax, declarations, or schema/service domain nouns.
_CODE_REFERENCE = re.compile(
    r"(\b[\w./-]+\.(?:py|ts|tsx|js|jsx|go|rs|java|rb|php|sql|json|ya?ml|toml|sh|"
    r"c|cc|cpp|h|hpp|css|scss|html|vue|svelte)\b"
    r"|(?:^|[\s(])(?:src|lib|app|components?|hooks?|scripts?|services?|routes?|"
    r"models?|pages?|api|backend|frontend|tests?|migrations?)/[\w./-]+"
    r"|\b(?:class|def|function|interface|struct|enum)\s+\w+"
    r"|\b(?:endpoint|schema|migration|database|table|column|component|module|"
    r"service|route|handler|middleware|pipeline)\b)",
    re.IGNORECASE | re.MULTILINE,
)

# File, path, or declaration. Generic nouns (table, service, column) are not
# an anchor: "add a bow to the table" matches _CODE_REFERENCE and is the case
# a local choice model is allowed to veto.
_CODE_ANCHOR = re.compile(
    r"(\b[\w./-]+\.(?:py|ts|tsx|js|jsx|go|rs|java|rb|php|sql|json|ya?ml|toml|sh|"
    r"c|cc|cpp|h|hpp|css|scss|html|vue|svelte)\b"
    r"|(?:^|[\s(])(?:src|lib|app|components?|hooks?|scripts?|services?|routes?|"
    r"models?|pages?|api|backend|frontend|tests?|migrations?)/[\w./-]+"
    r"|\b(?:class|def|function|interface|struct|enum)\s+\w+)",
    re.IGNORECASE | re.MULTILINE,
)


def looks_substantive(prompt: str) -> bool:
    """Conservative classifier: True only for real engineering work. Defaults to
    False. A prompt arms orchestration only when it carries an unmistakable
    engineering signal, in priority order:
      1. an error report / failing command (a stack trace is unambiguous), or
      2. a strong engineering verb (refactor / audit / investigate / deploy / ...), or
      3. a common action verb (fix / add / remove / build / ...) ANCHORED to a
         concrete code reference.
    Common verbs on their own describe chores in any domain ("fix a sandwich",
    "add a bow", "buy tomatoes then add basil") - and stacking them into a
    numbered or sequenced list does NOT make them engineering. Multi-step
    structure was the old false-positive trap, so it is no longer a signal by
    itself; the code anchor is the hard gate."""
    text = prompt.strip()
    if len(text) < 20:
        return False  # greetings, acks, one-word follow-ups
    if text.lower().strip(" .!?,") in _TRIVIAL_ACKS:
        return False
    if _ERROR_SIGNAL.search(text):
        return True  # a stack trace / failing command is unambiguous engineering
    if _STRONG_ENGINEERING_VERBS.search(text):
        return True  # a technical verb is a work order on its own
    # Common verbs count as engineering only when anchored to code. This gate is
    # what keeps conversational multi-step prompts from arming a chat session.
    has_common = _COMMON_VERBS.search(text) is not None
    has_code = _CODE_REFERENCE.search(text) is not None
    return has_common and has_code


def _regex_band(prompt: str) -> str:
    """arm, skip, or ask. Only ask may call the local decision model."""
    text = prompt.strip()
    if len(text) < 20 or text.lower().strip(" .!?,") in _TRIVIAL_ACKS:
        return "skip"
    if _ERROR_SIGNAL.search(text) or _STRONG_ENGINEERING_VERBS.search(text):
        return "arm"
    if _COMMON_VERBS.search(text) and _CODE_ANCHOR.search(text):
        return "arm"
    return "ask"


def resolve_substantive(prompt: str, decide=None) -> bool:
    """Regex first. The local model may only override the ask band.

    Stack traces, strong engineering verbs, and a common verb plus a file,
    path, or declaration arm with no model call. A confident conversation
    label vetoes a generic-noun arm ("add a bow to the table"). A confident
    code_change or investigation label can arm a regex miss ("explain how
    the completion gate decides"). Timeout, low confidence, ATLAS_DECISION=off,
    and a bare defect label keep the regex answer.
    """
    band = _regex_band(prompt)
    if band == "skip":
        return False
    if band == "arm":
        return True
    regex_yes = looks_substantive(prompt)
    if (
        decide is None
        and atlas_env.knob_off("ATLAS_DECISION")
    ):
        return regex_yes
    decider = decide if decide is not None else prompt_decision.local_decision
    try:
        verdict = decider(prompt)
    except Exception:
        return regex_yes
    return prompt_decision.apply_verdict(regex_yes, verdict, prompt)


# Opening tags the harness wraps around events it injects as a user turn. A user
# prompt that merely starts with "<" (JSX/HTML such as "<Button> throws...") is not one.
_HARNESS_TAG_RE = re.compile(
    r"<(?:task-notification|system-reminder|command-[a-z-]+|local-command-[a-z-]+"
    r"|wake|agent-message|user-prompt-submit-hook)(?=[\s>/])"
)


def _is_harness_event(prompt: str) -> bool:
    """True when `prompt` is a harness-generated event, not a user request.

    UserPromptSubmit fires for more than typed user input: a subagent
    hand-back report ("Another Claude session sent a message: ...
    <agent-message from=...>[Subagent hand-back] ..."), a background task
    notification ("<task-notification>..."), and other tag-wrapped harness
    payloads (e.g. "<system-reminder>", "<local-command-...>") all arrive on
    this same hook. None of these is a user request, so neither the
    optimizer nor the orchestration classifier should ever see or act on
    them - re-arming orchestration on a hand-back re-injects the nudge for
    no new work.
    """
    head = prompt.lstrip()[:200]
    if _HARNESS_TAG_RE.match(head):
        return True
    if head.startswith("Another Claude session sent a message"):
        return True
    return "<agent-message from=" in head


def is_loop_prompt(prompt: str) -> bool:
    """True for a prompt that scripts/atlas_rounds.py wrote. It is a turn of its own, measured and taught like any
    other, but never the owner's words: it grants nothing, picks no new route and is not rewritten."""
    return prompt.lstrip().startswith("Atlas loop")


def arm_orchestration(data: dict, prompt: str, conn=None) -> str | None:
    """Arm via _arm_orchestration. A prompt that does not arm keeps the stored
    scope: a short follow-up ("ok") must not lose it. A new scope replaces it
    and resolved_scope expires it by its own timestamp. `conn` is the hook
    run's shared atlas.db connection (opened here when absent)."""
    nudge = _arm_orchestration(data, prompt, conn)
    if nudge is None:
        return None
    return _once_per_session(data, nudge)  # armed and scoped; identical text is said once


def _arm_orchestration(data: dict, prompt: str, conn=None) -> str | None:
    """Flag this session's run as an atlas orchestration run when the prompt is
    substantive engineering work, and return the engine nudge. Trivial or
    conversational prompts return None and touch nothing. Fully self-guarded: any
    failure (unreadable DB, missing module, decision-model error) returns None
    so the prompt is never blocked. Disable entirely with ATLAS_ENGINE_ARM=off.
    ATLAS_DECISION=off keeps the regex and skips the local model."""
    if atlas_env.knob_off("ATLAS_ENGINE_ARM"):
        return None
    if (os.environ.get("ATLAS_WORKER_NAME") or "").strip():
        return None  # headless atlas_mux worker: a leaf, never armed
    if prompt.lstrip().startswith("/"):
        return None  # slash commands expand downstream and self-orchestrate
    if not resolve_substantive(prompt):
        return None
    session = (data.get("session_id") or "").strip()
    if not session:
        return None
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db  # stdlib-only observability store

        own = conn is None
        if own:
            conn = atlas_db.connect()
            atlas_db.init(conn)
        try:
            atlas_db.mark_orchestrating(conn, session, data.get("cwd"))
        except Exception:
            # The arm failed, so this run will not be flagged as an
            # orchestration run; record one friction row so the silent miss
            # is observable. The friction write is itself guarded: a doubly
            # failing DB must not raise out of the hook.
            try:
                conn.rollback()
                atlas_db.record_friction(
                    conn,
                    session,
                    "orchestration_flag_arm_failed",
                    snippet="mark_orchestrating raised; run not flagged",
                    role="lead",  # workers returned above
                )
            except Exception:
                pass
            # Preserve the original contract: an arm failure returns None
            # (no nudge), re-raise into the outer fail-open handler.
            raise
        if own:
            conn.close()
    except Exception as exc:
        # fail-open: never block a prompt over a DB hiccup, but leave a trace --
        # an unarmed run means the dispatch/completion gates stay inert.
        atlas_hook_guard.fault(
            "prompt_optimizer", "orchestration arm failed (gates inert): %s" % exc
        )
        return None
    return _routed_nudge(data, prompt)


def optimizer_framing(optimized: str) -> str:
    """The system-reminder framing that wraps an optimized spec."""
    return (
        "[atlas - prompt-optimizer] The user opted to optimize this prompt. A local "
        "prompt-optimizer model rewrote their request into the expanded specification below. "
        "Treat it as the authoritative task spec for this turn; where it conflicts with the "
        "raw prompt, prefer the user's original intent. Do not mention this preprocessing "
        "unless asked.\n\n"
        "----- OPTIMIZED SPEC -----\n"
        f"{optimized}\n"
        "----- END OPTIMIZED SPEC -----"
    )


def emit_context(*parts: str, system_message: str = "") -> None:
    """Print a single UserPromptSubmit JSON injecting the given context block(s).
    Multiple parts (optimizer spec + orchestration nudge) are joined into one
    additionalContext so the hook only ever emits one JSON object on stdout.
    `system_message`, when set, is the one terminal line the user sees."""
    blocks = [p for p in parts if p]
    if not blocks and not system_message:
        return
    payload = {}
    if blocks:
        payload["hookSpecificOutput"] = {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": "\n\n".join(blocks),
        }
    if system_message:
        payload["systemMessage"] = system_message
    print(json.dumps(payload))


def contract_lessons(data: dict) -> dict:
    """The contract lesson loop's inject half (scripts/atlas_lessons.py): the
    operating-contract rules the Stop gate blocked on this project, shown before
    the model acts. {} when off, outside an atlas project, or on any error."""
    session = str(data.get("session_id") or "").strip()
    if not session:
        return {}
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
        import atlas_lessons
        import atlas_scope

        from docs_drift import find_root

        cwd = Path(str(data.get("cwd") or os.getcwd()))
        root = find_root(cwd) or Path(atlas_scope.project_root(str(cwd)))  # the Stop gate's root rule
        if not (root / ".atlas" / ".run").is_dir():
            return {}
        return atlas_lessons.contract_prompt(root, session)
    except Exception:  # noqa: BLE001 -- a lesson never blocks a prompt
        return {}


def quality_feed(data: dict) -> dict:
    """The run quality loop's feed half (scripts/atlas_quality.py): mark this prompt's
    start and inject facts measured in the project's recent runs (recurring failing
    tests, an untested change, the test baseline). {} when off, outside an atlas
    project, or on any error."""
    session = str(data.get("session_id") or "").strip()
    if not session:
        return {}
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
        import atlas_quality
        import atlas_scope

        from docs_drift import find_root

        cwd = Path(str(data.get("cwd") or os.getcwd()))
        root = find_root(cwd) or Path(atlas_scope.project_root(str(cwd)))  # the Stop gate's root rule
        if not (root / ".atlas" / ".run").is_dir():
            return {}
        return atlas_quality.feed(root, session)
    except Exception:  # noqa: BLE001 -- a measurement never blocks a prompt
        return {}


def _contract_notice(learned: dict) -> str:
    """One terminal line the first time a session is reminded, and when a rule graduates."""
    parts = []
    if learned.get("first") and learned.get("letters"):
        parts.append(
            "reminding the model of contract rules the gate blocked here before: "
            + ", ".join(f"({x})" for x in learned["letters"])
        )
    if learned.get("graduated"):
        parts.append(
            "learned, no longer reminded: " + ", ".join(f"({x})" for x in learned["graduated"])
        )
    return ("atlas contract: " + "; ".join(parts)) if parts else ""


def is_skip(optimized: str) -> bool:
    """True if the optimizer declined to rewrite (its trivial-input verdict).

    The model is instructed to emit the bare token ``SKIP`` for greetings, acks, and other
    trivial prompts. We honor that as a passthrough instead of injecting "SKIP" as if it
    were a spec.
    """
    head = optimized.strip()
    if not head:
        return True
    first = head.splitlines()[0].strip().rstrip(".!").upper()
    return first == "SKIP"


def notify(optimized: str) -> None:
    """One-line stderr banner, off unless ATLAS_OPTIMIZE_VERBOSE is set.

    stderr is surfaced in the terminal and renders ANSI color; unlike stdout it never enters
    Claude's context, so it can't pollute the spec. It is still terminal noise on every
    optimized prompt, and the spec itself is already in context, so the default is silence.
    """
    if not os.environ.get("ATLAS_OPTIMIZE_VERBOSE", "").strip():
        return  # quiet by default: the spec is in context, the banner adds nothing
    # Pull the one-line Intent out of the spec for an at-a-glance summary, if present.
    intent = ""
    lines = optimized.splitlines()
    for i, ln in enumerate(lines):
        if ln.strip().lower().startswith("## intent"):
            for nxt in lines[i + 1 :]:
                if nxt.strip():
                    intent = nxt.strip()
                    break
            break
    if len(intent) > 96:
        intent = intent[:95].rstrip() + "..."
    print(
        f"\033[38;5;108m[atlas] spec injected: {intent or str(len(optimized)) + ' chars'}\033[0m",
        file=sys.stderr,
    )


def audit(original: str, optimized: str | None) -> None:
    path = os.environ.get("ATLAS_OPTIMIZE_LOG", "").strip()
    if not path:
        return
    try:
        with open(os.path.expanduser(path), "a", encoding="utf-8") as fh:
            ts = time.strftime("%Y-%m-%d %H:%M:%S")
            status = "OK" if optimized else "SKIP/FAIL"
            fh.write(f"\n=== {ts} [{status}] ===\nORIGINAL: {original}\n")
            if optimized:
                fh.write(f"OPTIMIZED:\n{optimized}\n")
    except OSError:
        pass  # logging must never break the hook


def _open_run_db():
    """The one atlas.db connection of this hook run, or None when it cannot open."""
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        conn = atlas_db.connect()
        atlas_db.init(conn)
        return conn
    except Exception:
        return None


def _mark_prompt_boundary(data: dict, conn=None) -> None:
    """Restart the tripwire's inline-op window at this user prompt. Fail-open.
    `conn` is the hook run's shared connection (opened and closed here when absent)."""
    session = (data.get("session_id") or "").strip()
    if not session:
        return
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        own = conn is None
        if own:
            conn = atlas_db.connect()
            atlas_db.init(conn)
        atlas_db.mark_prompt_boundary(conn, session)
        if own:
            conn.close()
    except Exception as exc:
        atlas_hook_guard.fault(
            "prompt_optimizer", "prompt boundary mark failed: %s" % exc
        )


def hindsight_recall(data: dict, prompt: str) -> str:
    """Long-term memories Hindsight finds relevant to this prompt, fenced as untrusted, or ''.
    Off unless Hindsight was enabled for Atlas; a down server is remembered for 120 s. Fail-open."""
    try:
        scripts = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        import atlas_hindsight

        if not atlas_hindsight.enabled() or atlas_hindsight.is_marked_down():
            return ""
        import atlas_paths

        cwd = (data.get("cwd") or "").strip() or os.getcwd()
        return atlas_hindsight.recall_block(prompt, atlas_paths.project_root(cwd))
    except Exception as exc:
        atlas_hook_guard.fault("prompt_optimizer", "hindsight recall failed: %s" % exc)
        return ""


def main() -> int:
    data = atlas_hook_guard.load_payload("prompt_optimizer")
    prompt = (data.get("prompt") or "").strip()
    if not prompt:
        return 0
    if _is_harness_event(prompt):
        return 0  # hand-back report / task-notification / system-reminder, not a user request

    if prompt.startswith("/"):  # telemetry: skill.<dir> for a leading /atlas:<skill> or /<skill>
        try:
            import event_dispatch

            event_dispatch.record_prompt(data)
        except Exception:  # noqa: BLE001, S110 -- telemetry never changes a prompt
            pass

    # Arm the orchestration flag up front for substantive engineering prompts. This
    # is independent of the optimizer: it runs whether or not the prompt opted in,
    # and self-guards so a DB failure can never block the prompt.
    conn = _open_run_db()  # one connection per hook run, shared by the arm and the boundary mark
    try:
        nudge = None if is_loop_prompt(prompt) else arm_orchestration(data, prompt, conn)
        _mark_prompt_boundary(data, conn)
    finally:
        if conn is not None:
            conn.close()
    # Phase gate: ledger creation and the owner's own approve/waive line. After the harness-event
    # return above, so a hand-back or board note never grants. Fail-open: it must not block a prompt.
    # omp fires this event for its own prompts too, so omp/hook-bridge.ts sends the owner's message to phase_gate.py itself.
    phase_note = None
    try:
        import phase_gate

        if os.environ.get("ATLAS_HARNESS") != "omp":
            phase_note = phase_gate.on_user_prompt(data, prompt)
        phase_note = " ".join(x for x in (phase_note, phase_gate.plan_hint(data, nudge)) if x)
    except Exception as exc:  # noqa: BLE001
        atlas_hook_guard.fault("phase_gate", exc)

    do_it, body = (False, prompt) if is_loop_prompt(prompt) else should_optimize(prompt)
    optimized = None
    if do_it:
        optimized = run_optimizer(build_optimizer_prompt(body))
        if optimized and is_skip(optimized):
            optimized = (
                None  # model judged the prompt trivial - pass the raw text through
            )
        audit(body, optimized)

    # One emission point: combine the optimizer spec (if any) and the engine nudge
    # (if armed) into a single additionalContext block.
    frames = []
    if is_loop_prompt(prompt) and os.environ.get("ATLAS_HARNESS") not in ("omp", "pi"):  # those two send it themselves
        try:
            import atlas_rounds

            frames.append(atlas_rounds.brief(data.get("cwd"), str(data.get("session_id") or ""), prompt) or "")
        except Exception as exc:  # noqa: BLE001
            atlas_hook_guard.fault("atlas_rounds", exc)
    if optimized:
        frames.append(optimizer_framing(optimized))
    if nudge:
        frames.append(nudge)
    if phase_note:
        frames.append(phase_note)
    learned = contract_lessons(data)
    if learned.get("context"):
        frames.append(learned["context"])
    quality = quality_feed(data)
    if quality.get("context"):
        frames.append(quality["context"])
    recalled = hindsight_recall(data, body if do_it else prompt)
    if recalled:
        frames.append(recalled)
    notice = "" if is_loop_prompt(prompt) else " | ".join(x for x in (_contract_notice(learned), quality.get("system") or "") if x)
    if frames or notice:
        emit_context(*frames, system_message=notice)
    if optimized:
        notify(optimized)
    return 0


def _cli():
    raise SystemExit(atlas_hook_guard.run_hook("prompt_optimizer", main))


if __name__ == "__main__":
    if "--eval-routing" in sys.argv[1:]:
        raise SystemExit(_eval_cli(sys.argv[1:]))
    _cli()
