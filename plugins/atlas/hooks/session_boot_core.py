#!/usr/bin/env python3
"""Atlas SessionStart boot. Fast, idempotent, crash-proof.

Emits hookSpecificOutput.additionalContext pointing at the operating contract and atlas-orchestrate
methodology, reports whether claude-mem and context-mode are present, and
surfaces a one-line ready status. Never blocks session start: any error exits 0
silently.
"""

import contextlib
import json
import os
import shlex
import shutil
import sqlite3
import sys
import time


# Boot starts these background daemons every SessionStart (default on); say so and name the switches.
DASHBOARD_OFF_HINT = " - background daemon, started at SessionStart; disable: ATLAS_DASHBOARD=off"
COLONY_OFF_HINT = (
    " - background herdr stack, started at SessionStart; disable: ATLAS_COLONY=off"
    " (ATLAS_HERDR_AUTOSTART=off keeps the herdr server from starting)"
)


def _bare_url(url: str) -> str:
    """scheme://host/path of `url`: no query, no fragment, no credential."""
    from urllib.parse import urlsplit, urlunsplit

    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc.rpartition("@")[2], parts.path, "", ""))


def _dashboard_launch_hint() -> str:
    """Names the command that prints the launch URL; the URL itself carries the owner token."""
    script = os.path.abspath(
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "atlas_dashboard.py")
    )
    return f' - launch URL (carries the owner token, never paste it anywhere): python3 "{script}" launch'


def ensure_dashboard():
    """Start the shared multi-session dashboard daemon if needed.

    Mirrors the claude-mem worker UX: one loopback UI for all terminals.
    Does NOT open a browser tab (avoids focus-stealing on every SessionStart).
    Returns a short status line with the URL, or None on failure (fail-open).
    """
    # Off by default: an idle dashboard still samples and polls; opt in with ATLAS_DASHBOARD=on.
    if os.environ.get("ATLAS_DASHBOARD", "off").lower() in ("0", "off", "false", "no"):
        return None
    # Scratch state (temp HOME/ATLAS_HOME/DB) must never reach the shared :7421 daemon, which
    # serves the user's real ~/.atlas. Mirrors atlas_dashboard.under_temp_dir; duplicated so boot
    # skips without importing the dashboard module.
    import tempfile

    roots = [
        os.path.realpath(r)
        for r in (tempfile.gettempdir(), "/tmp", "/var/folders", "/private/var/folders")  # noqa: S108 -- scratch-root literal, not a file create
    ]
    state = os.environ.get("ATLAS_HOME") or os.path.join(
        os.path.expanduser("~"), ".atlas"
    )
    scratch = (
        os.path.expanduser("~"),
        state,
        os.environ.get("ATLAS_DASHBOARD_DB") or os.path.join(state, "atlas.db"),
    )
    shared = os.environ.get("ATLAS_DASHBOARD_PORT", "7421").strip() in ("", "7421")
    if shared and any(
        p == r or p.startswith(r + os.sep)
        for p in (os.path.realpath(os.path.expanduser(v)) for v in scratch)
        for r in roots
    ):
        return None
    import subprocess

    try:
        scripts = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "..", "scripts"
        )
        script = os.path.abspath(os.path.join(scripts, "atlas_dashboard.py"))
        if not os.path.isfile(script):
            # A partial/stale install (empty scripts/ dir, as seen in omp plugin caches) must not
            # skip the ensure SILENTLY: that is how a stale dashboard daemon kept serving with no
            # trace. Say why, once, then fail open exactly as before.
            with contextlib.suppress(Exception):
                sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
                import atlas_hook_guard

                atlas_hook_guard.fault(
                    "session_boot",
                    f"dashboard ensure skipped: {script} missing — atlas install is stale"
                    " (empty/partial scripts dir); reinstall the atlas plugin, then restart"
                    " sessions started before the reinstall",
                )
            return None
        env = os.environ.copy()
        res = subprocess.run(
            [sys.executable, script, "ensure"],
            capture_output=True,
            text=True,
            timeout=15,
            env=env,
        )
        if res.returncode != 0:
            return None
        data = json.loads(res.stdout or "{}")
        url = data.get("url")
        if not url:
            return None
        state = "ready" if data.get("already_running") else "started"
        # `ensure` returns the launch URL (?launch=<owner token>). This line goes into the model
        # context and the transcript, so show only scheme://host/path.
        return f"dashboard: {_bare_url(str(url))} ({state})"
    except subprocess.TimeoutExpired:
        with contextlib.suppress(Exception):
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import atlas_hook_guard

            atlas_hook_guard.fault("session_boot", "dashboard ensure exceeded 15s")
        return None
    except Exception:
        return None


_COLONY_FRESH_S = 30  # healthy status younger than this is used as-is
_COLONY_DOWN_TTL_S = 60  # unhealthy status reused this long
_COLONY_TRUST_S = 600  # healthy status up to this old is used, with a detached refresh


_COLONY_PORTS = (7317, 17317, 27317, 37317, 47317)
_COLONY_PS_RE = r"server/(managed|supervisor)\.ts|bun\s+(\S*/)?server/index\.ts|herdr-web-ui\S*/server/index\.ts"


def _colony_stack_url(data):
    """Existing herdr-web-ui stack: the URL that answers /api/health (status `url` first, then the five ports,
    300 ms each), "" when the ps match / `upstream_plugin_on_port` says a stack runs but no port answers, else
    None. Read-only. Any non-None result means NEVER spawn another; a URL is only returned if it answered."""
    import re
    import subprocess
    import urllib.request

    first = data.get("url")
    urls = ([first] if first else []) + [
        f"http://127.0.0.1:{p}"
        for p in _COLONY_PORTS
        if f"http://127.0.0.1:{p}" != first
    ]
    for url in urls:
        with contextlib.suppress(Exception):
            with urllib.request.urlopen(url + "/api/health", timeout=0.3) as r:
                if r.status == 200:
                    return url
    if data.get("upstream_plugin_on_port"):
        return ""
    with contextlib.suppress(Exception):
        ps = subprocess.run(
            ["ps", "-axo", "command"], capture_output=True, text=True, timeout=2
        )
        if re.search(_COLONY_PS_RE, ps.stdout or ""):
            return ""
    return None


def _boot_log(stage, reason):
    """Append `<iso-ts> ensure_colony: <stage> <reason>` to $ATLAS_HOME/colony-boot.log. Boot stays silent
    on the terminal; this file is the only trace of why the colony did not start. Fail-open."""
    try:
        home = os.environ.get("ATLAS_HOME") or os.path.join(
            os.path.expanduser("~"), ".atlas"
        )
        os.makedirs(home, exist_ok=True)
        line = "%s ensure_colony: %s %s\n" % (
            time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            stage,
            str(reason).replace("\n", " ")[:300],
        )
        with open(os.path.join(home, "colony-boot.log"), "a") as f:
            f.write(line)
    except Exception:
        pass


def _boot_herdr_wanted(home):
    """Does the legacy herdr colony path run at boot? Exactly when the old `atlas_seats.backend()` said herdr, via the
    shared `atlas_seats.decide_backend`, but with subprocess-free probes: the node major is cached in ATLAS_HOME
    (`node --version` runs once per node install), the herdr server is a socket ping, web-ui presence a file check.
    `rig ps` runs only when a herdr server is up AND rig is present. The seat daemon is NOT started here: it starts on
    first use (atlas_seats.ensure_background, from atlas_mux). ATLAS_SEAT_BACKEND=herdr yes; rig/off no."""
    env = (os.environ.get("ATLAS_SEAT_BACKEND") or "").strip().lower()
    if env in ("rig", "off", "herdr"):
        return env == "herdr"
    scripts = os.path.abspath(
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
    )
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import atlas_rig
    import atlas_seats

    def herdr():
        import atlas_herdr  # ~50 ms to import: only when a herdr socket exists or herdr-only detection needs it

        return atlas_herdr

    def server_up():
        # same socket path rule as atlas_herdr._sock_path; a missing socket means "down" without the import
        sock = os.environ.get("HERDR_SOCKET_PATH") or os.path.join(
            os.path.expanduser("~"), ".config", "herdr", "herdr.sock"
        )
        return os.path.exists(sock) and bool(herdr()._server_up())

    return (
        atlas_seats.decide_backend(
            atlas_rig._bin,
            lambda: atlas_seats._node_ok_cached(home),
            # cheap order: `rig ps` only when a herdr server answers (otherwise the result is rig either way)
            lambda: server_up() and not atlas_rig._rigs(),
            server_up,
            lambda: (herdr().PLUGIN_ROOT / "scripts" / "plugin.ts").is_file(),
        )
        == "herdr"
    )


def ensure_colony():
    """Probe the one upstream herdr-web-ui (cached) and, if it is down while herdr runs, start
    `atlas_herdr.py ensure` DETACHED (it takes the shared flock, so concurrent boots never start a second
    instance). Fail-open, never blocks boot. ATLAS_COLONY=off skips it. Output goes to $ATLAS_HOME/herdr-ensure.log.
    Returns a one-line status, or None."""
    if os.environ.get("ATLAS_COLONY", "on").lower() in ("0", "off", "false", "no"):
        return None
    try:
        import subprocess

        home = os.environ.get("ATLAS_HOME") or os.path.join(
            os.path.expanduser("~"), ".atlas"
        )
        if not _boot_herdr_wanted(home):
            return None  # seats (rig) start on first use, not here; no herdr: nothing to probe
        script = os.path.abspath(
            os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "..",
                "scripts",
                "atlas_herdr.py",
            )
        )
        if not os.path.isfile(script):
            return None
        cache = os.path.join(home, "herdr-status-cache.json")
        data = None

        def refresh_detached():
            subprocess.Popen(
                [
                    "sh",
                    "-c",
                    '"$0" "$1" status >"$2.tmp" && mv "$2.tmp" "$2"',
                    sys.executable,
                    script,
                    cache,
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
                env=os.environ.copy(),
            )

        try:
            age = time.time() - os.path.getmtime(cache)
            with open(cache) as f:
                cached = json.load(f)
            if cached.get("healthy") and age < _COLONY_TRUST_S:
                data = cached
                if age >= _COLONY_FRESH_S:
                    refresh_detached()  # stale-while-revalidate, never on the boot path
            elif age < _COLONY_DOWN_TTL_S:
                if not cached.get("herdr_server"):
                    return None  # herdr not running (negative cache): skip the probe
                data = cached  # web UI down: reuse briefly; the detached ensure below is flock-guarded
        except (OSError, ValueError):
            # Cold cache: never pay the status probe on the boot path; probe detached, use it next boot.
            try:
                os.makedirs(home, exist_ok=True)
                refresh_detached()
            except OSError:
                pass
            return "colony: checking"
        if data is None:
            res = subprocess.run(
                [sys.executable, script, "status"],
                capture_output=True,
                text=True,
                timeout=4,
                env=os.environ.copy(),
            )
            data = json.loads(res.stdout or "{}")
            os.makedirs(home, exist_ok=True)
            with open(cache + ".tmp", "w") as f:
                json.dump(data, f)
            os.replace(cache + ".tmp", cache)
        url = data.get("url")
        if data.get("healthy"):
            return f"colony ready at {url}"
        if not data.get("herdr_server"):
            # ATLAS_HERDR_AUTOSTART (default on) starts the headless server; off keeps the old hands-off boot
            if os.environ.get("ATLAS_HERDR_AUTOSTART", "on").lower() in (
                "0",
                "off",
                "false",
                "no",
            ):
                return None
            sys.path.insert(
                0, os.path.join(os.path.dirname(os.path.abspath(script)), "")
            )
            import atlas_herdr

            started = atlas_herdr.ensure_server()
            if not started.get("ok"):
                _boot_log("ensure_server", started.get("reason") or started)
                return None
        existing = _colony_stack_url(data)
        if existing is not None:
            # a stack exists: never spawn a second one; only name a URL that answered
            return (
                f"colony: {existing} (ready)"
                if existing
                else "colony: herdr web UI running (port unknown)"
            )
        os.makedirs(home, exist_ok=True)
        log_path = os.path.join(home, "herdr-ensure.log")
        with open(log_path, "ab") as log:
            subprocess.Popen(
                [sys.executable, script, "ensure"],
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                start_new_session=True,
                env=os.environ.copy(),
            )
        return f"colony: starting the herdr web UI at {url} (log: {log_path})"
    except Exception as exc:
        _boot_log("exception", repr(exc))
        return None


def has_cmd(name):
    return shutil.which(name) is not None


# Output-style name shipped under output-styles/atlas-orchestrator.md (force-for-plugin).
# Evidence conflicts on whether an explicit settings.json "outputStyle" beats the plugin
# force: 5.25.0 observed ATLAS | headers vanishing under "concise"; a later live probe
# saw no suppression, and current Claude Code docs say force-for-plugin overrides the
# user setting. Boot re-injects the contract every session as a cheap hedge either way.
ATLAS_OUTPUT_STYLE = "Atlas Orchestrator"
_CONTRACT_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..",
    "contracts",
    "operating-contract.json",
)
# Fail-open fallbacks, used only when contracts/operating-contract.json is unreadable.
_FALLBACK_TEMPLATE = "ATLAS | <glyph> <phase> | <state>"


_CONTRACT_FAULT = ""  # why the last read failed; "" when it succeeded


def _contract():
    global _CONTRACT_FAULT
    try:
        with open(_CONTRACT_FILE, encoding="utf-8") as fh:
            doc = json.load(fh)
        if not isinstance(doc, dict):
            raise ValueError("operating-contract.json is not a JSON object")
        _CONTRACT_FAULT = ""
        return doc
    except Exception as exc:
        fault = f"{type(exc).__name__}: {exc}"
        if fault != _CONTRACT_FAULT:  # one log row per distinct fault, not one per call
            _boot_log("operating-contract", fault)
        _CONTRACT_FAULT = fault
        return {}


def header_template():
    """Status-header template from the operating contract (single source)."""
    t = _contract().get("headerTemplate")
    return t if isinstance(t, str) and t else _FALLBACK_TEMPLATE


def _status_glyphs():
    """`<glyph> <phase>` pairs, the order headerTemplate prints them; read per call so a
    contract edit is never shadowed by an import-time copy."""
    phases = [
        p
        for p in (_contract().get("phases") or [])
        if isinstance(p, dict) and p.get("id") and p.get("glyph")
    ]
    return " | ".join(f"{p['glyph']} {p.get('label') or p['id']}" for p in phases)


def _header_rule():
    """Template with the bold brand the output style asks for (markdown is the only
    brand surface outside the TUI mod), plus the glyph table when the contract has one."""
    tpl = header_template()
    if tpl.startswith("ATLAS"):
        tpl = "**ATLAS**" + tpl[len("ATLAS"):]
    glyphs = _status_glyphs()
    if _CONTRACT_FAULT:  # no glyph table to give: say so instead of dropping it silently
        return (
            f"`{tpl}` (phase glyph table unavailable: contracts/operating-contract.json "
            "unreadable, see colony-boot.log; use the phase names research, theory, test, "
            "validate, implement, verify, done, blocked)"
        )
    return f"`{tpl}` ({glyphs})" if glyphs else f"`{tpl}`"


def mod_surface_status(env=None):
    """(confirmed, reason) for the atlas TUI mod on this surface. Only the env the host
    exports is observable: whether the host fires ui.render, or skips atlas handlers
    entirely (audit S3), cannot be seen from here, so True means "assumed", not proven."""
    env = os.environ if env is None else env
    if env.get("ATLAS_HARNESS") == "omp":
        return True, "omp renders its own style"
    if str(env.get("CLAUDE_CODE_REMOTE", "")).lower() in ("1", "true"):
        return False, "cloud session (CLAUDE_CODE_REMOTE=true), no interactive TUI"
    ep = str(env.get("CLAUDE_CODE_ENTRYPOINT", "")).strip()
    if not ep:
        return False, "surface unknown (CLAUDE_CODE_ENTRYPOINT unset)"
    if ep.startswith("sdk"):
        return False, f"headless/SDK session (CLAUDE_CODE_ENTRYPOINT={ep})"
    if ep != "cli":
        return False, f"non-terminal surface (CLAUDE_CODE_ENTRYPOINT={ep})"
    return True, "interactive CLI; whether the host fires ui.render is not observable here"


def read_output_style(settings_path=None):
    """Return settings.json outputStyle or '' if unset/unreadable."""
    path = settings_path or os.path.join(
        os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude"),
        "settings.json",
    )
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            return ""
        val = data.get("outputStyle") or ""
        return val if isinstance(val, str) else ""
    except Exception:
        return ""


def status_contract_lines(active_style=""):
    """The header rule is always emitted (the mod may hide the header; the hook
    cannot know). When settings.json outputStyle replaces the atlas style, the
    override hedge also restates ledger/done/scope rules."""
    style = (active_style or "").strip()
    if not style or style == ATLAS_OUTPUT_STYLE:
        return [
            f"Every user-visible reply opens {_header_rule()}. "
            "Say in a line what you are about to do before the first tool call, then stay quiet: progress lives in the todo list, "
            "and a notification or hook advisory that needs no decision and holds no failure gets an empty reply. "
            "Send one consolidated reply when the request is complete, blocked, or needs a decision. Work through ordinary obstacles "
            "(errors, timeouts, failing tools); stop only for a deliberate blocker or a decision that is the user's."
        ]
    return [
        f"STYLE OVERRIDE: outputStyle is {style!r}, not {ATLAS_OUTPUT_STYLE!r}; it may suppress the atlas style. "
        f"Every user-visible reply opens {_header_rule()}; "
        "before done re-read the request and show evidence; build only what was named; "
        "without TodoWrite add `LEDGER | n/m | now: ... | left: ...`."
    ]


def team_flow_line():
    """The default team flow as runnable commands with THIS plugin's absolute root. The lead's Bash
    never has CLAUDE_PLUGIN_ROOT, so a `${CLAUDE_PLUGIN_ROOT}` command ran the repo's scripts (live-230).
    Hooks get the root in the env (omp passes its own); else derive it from this file."""
    root = os.environ.get("CLAUDE_PLUGIN_ROOT") or os.path.dirname(
        os.path.dirname(os.path.realpath(__file__))
    )
    mux = f'python3 "{root}/scripts/atlas_mux.py"'
    return (
        f'Team flow (absolute paths, use verbatim): python3 "{root}/scripts/atlas_resolve.py" '
        f'<class> <effort> --paths a,b ; {mux} spawn-team --class C --effort E --paths a,b --task "..." ; '
        f"{mux} wait --team T ; {mux} reap --team T. "
        "Run wait as the command of a Monitor (timeout_ms 1800000): a worker's exit wakes no one, "
        "and its exit is what re-invokes you (a background Bash can be killed at 120 s by a Bash hook)."
    )


def plugin_enabled(name, root=None):
    """Claude Code plugin enablement (enabledPlugins); False on any error."""
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import tool_routing

        return tool_routing.plugin_enabled(name, root)
    except Exception:
        return False


def recall_mandate():
    """claude-mem recall line from the shared contract (contracts/mandates.json); None if unreadable."""
    try:
        path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "..",
            "contracts",
            "mandates.json",
        )
        with open(path) as fh:
            template = json.load(fh)["recall"]
        return template.replace("{route}", "mcp__plugin_claude-mem_mcp-search__search")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


# --- shell-edit snapshot (delegation mandate) ---------------------------------
# The Stop gate's (m) delegation mandate counts Write/Edit events, so code fixed
# through the shell (`sed -i`, `tee`, a codegen script) is invisible to it. At
# SessionStart we hash every non-docs path git reports dirty/untracked; the gate
# later treats paths that are dirty now but absent/changed vs this snapshot as
# main-thread code writes. Twin of omp/delegation.ts `snapshotDirty`. Exemptions
# come from contracts/native-tools.json `delegationExempt`, like the gate.

_DELETED = "deleted"


def _delegation_exempt_spec():
    """(dirs, extensions) from contracts/native-tools.json, or None if unreadable."""
    try:
        path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "..",
            "contracts",
            "native-tools.json",
        )
        with open(path) as fh:
            spec = json.load(fh)["delegationExempt"]
        return tuple(str(d) for d in spec["dirs"]), tuple(
            str(e) for e in spec["extensions"]
        )
    except (OSError, ValueError, KeyError, TypeError):
        return None


def dirty_map(root):
    """{repo-relative non-docs path: sha256} for paths `git status` reports dirty
    or untracked under root; None when root is not a git work tree, git is
    unavailable, or the exemption contract is unreadable (callers fail open)."""
    import hashlib
    import subprocess

    exempt = _delegation_exempt_spec()
    if exempt is None:
        return None
    dirs, exts = exempt
    try:
        res = subprocess.run(
            ["git", "status", "--porcelain", "-z", "--untracked-files=all"],
            cwd=str(root),
            capture_output=True,
            timeout=10,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    paths = {}
    for field in res.stdout.decode("utf-8", "replace").split("\0"):
        # "XY path"; the bare original-path field after a rename has no XY prefix.
        if len(field) < 4 or field[2] != " ":
            continue
        rel = field[3:]
        if rel.endswith(exts) or any(seg in dirs for seg in rel.split("/")):
            continue
        try:
            with open(os.path.join(str(root), rel), "rb") as fh:
                paths[rel] = hashlib.sha256(fh.read()).hexdigest()
        except OSError:
            paths[rel] = _DELETED
    return paths


def snapshot_path(root, session_id):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
    from atlas_hook_guard import _safe_session_id

    return os.path.join(
        str(root), ".atlas", ".run", f"dirty-snapshot-{_safe_session_id(str(session_id))}.json"
    )


def write_dirty_snapshot(cwd, session_id):
    """Write `<root>/.atlas/.run/dirty-snapshot-<session>.json` once per session
    (a repeat SessionStart -- resume/compact -- keeps the first). Best-effort:
    returns the path written, else None (no session id, not git, unwritable)."""
    try:
        if not session_id:
            return None
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from pathlib import Path

        from docs_drift import find_root as _find_docs_root

        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
        import atlas_scope

        # Same root rule as completion_gate_core.main(): docs root, else git top.
        root = _find_docs_root(Path(cwd)) or Path(atlas_scope.project_root(str(cwd)))
        target = snapshot_path(root, session_id)
        if os.path.exists(target):
            return None
        paths = dirty_map(root)
        if paths is None:
            return None
        run_dir = os.path.dirname(target)
        os.makedirs(run_dir, exist_ok=True)
        gitignore = os.path.join(run_dir, ".gitignore")
        if not os.path.exists(gitignore):  # runtime state must not show up as untracked files
            with open(gitignore, "w", encoding="utf-8") as fh:
                fh.write("*\n!findings.json\n")
        tmp = target + ".tmp"
        with open(tmp, "w") as fh:
            json.dump({"session": session_id, "paths": paths}, fh)
        os.replace(tmp, target)
        return target
    except Exception:
        return None


def detect_dep(module_marker):
    try:
        import importlib.util

        return importlib.util.find_spec(module_marker) is not None
    except Exception:
        return False


# --- language detection: rank source languages of a tree by file count (bounded walk) ---

_LANG_BY_EXT = {
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".js": "typescript",
    ".jsx": "typescript",
    ".go": "go",
    ".rs": "rust",
    ".java": "java",
    ".cs": "csharp",
    ".rb": "ruby",
    ".php": "php",
    ".kt": "kotlin",
    ".swift": "swift",
    ".cpp": "cpp",
    ".c": "c",
}
_SKIP_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    "dist",
    "build",
    ".next",
    "vendor",
    "target",
}
_WALK_BUDGET = 6000  # files; keeps boot fast on large trees


def _detect_languages(root, cap=3):
    counts = {}
    seen = 0
    for _dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [
            d for d in dirnames if d not in _SKIP_DIRS and not d.startswith(".venv")
        ]
        for fn in filenames:
            lang = _LANG_BY_EXT.get(os.path.splitext(fn)[1])
            if lang:
                counts[lang] = counts.get(lang, 0) + 1
            seen += 1
        if seen > _WALK_BUDGET:
            break
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:cap]
    return [lang for lang, _ in ranked]


def _relative_time(epoch_s):
    """Render an epoch-seconds timestamp as a short 'Xm/Xh/Xd ago' string."""
    delta = time.time() - epoch_s
    if delta < 60:
        return "just now"
    if delta < 3600:
        return f"{int(delta // 60)}m ago"
    if delta < 86400:
        return f"{int(delta // 3600)}h ago"
    return f"{int(delta // 86400)}d ago"


def _claude_mem_summary(project_name):
    """Latest session_summaries row plus recent decision/discovery titles for
    this project, read-only from the claude-mem SQLite store. Returns a dict
    or None when the DB or rows are absent."""
    db = os.path.expanduser("~/.claude-mem/claude-mem.db")
    if not project_name or not os.path.exists(db):
        return None
    conn = sqlite3.connect("file:" + db + "?mode=ro", uri=True)
    try:
        summary = conn.execute(
            "SELECT completed, next_steps, files_edited, created_at_epoch "
            "FROM session_summaries WHERE project=? "
            "ORDER BY created_at_epoch DESC LIMIT 1",
            (project_name,),
        ).fetchone()
        threads = conn.execute(
            "SELECT title FROM observations WHERE project=? "
            "AND type IN ('decision','discovery') "
            "ORDER BY created_at_epoch DESC LIMIT 3",
            (project_name,),
        ).fetchall()
        titles = [t[0] for t in threads if t[0]]
        if not summary and not titles:
            return None  # no rows for this project; avoid a truthy-but-empty dict
        return {"summary": summary, "threads": titles}
    finally:
        conn.close()


def _atlas_session_context(conn, root):
    """Most recent session_logs row for this cwd plus the last real user
    prompt, last edited file, and unverified-claim count, read via the
    already-open atlas_db connection. Returns a dict or None if no session
    has been mirrored for this cwd yet."""
    row = conn.execute(
        "SELECT session_id, git_branch, cursor_bytes, file_size, started_at "
        "FROM session_logs WHERE cwd=? ORDER BY started_at DESC LIMIT 1",
        (root,),
    ).fetchone()
    if not row:
        return None
    session_id, branch, cursor_bytes, file_size, started_at = row

    prompt = None
    for (text,) in conn.execute(
        "SELECT text FROM user_prompts WHERE session_id=? ORDER BY ts DESC LIMIT 10",
        (session_id,),
    ).fetchall():
        stripped = (text or "").lstrip()
        if stripped.startswith("<task-notification") or stripped.startswith(
            "<command-"
        ):
            continue
        prompt = text
        break

    last_file = None
    edit_row = conn.execute(
        "SELECT input_summary FROM tool_calls WHERE session_id=? "
        "AND tool_name IN ('Edit','Write','MultiEdit','NotebookEdit') "
        "ORDER BY ts DESC LIMIT 1",
        (session_id,),
    ).fetchone()
    if edit_row and edit_row[0]:
        try:
            last_file = json.loads(edit_row[0]).get("file_path")
        except Exception:
            last_file = None

    unverified = conn.execute(
        "SELECT COUNT(*) FROM signals WHERE session_id=? "
        "AND signal_type='unverified_claim'",
        (session_id,),
    ).fetchone()[0]

    lag_kb = 0
    if file_size and cursor_bytes and file_size > cursor_bytes:
        lag_kb = (file_size - cursor_bytes) // 1024

    return {
        "branch": branch,
        "started_at": started_at,
        "prompt": prompt,
        "last_file": last_file,
        "unverified": unverified,
        "lag_kb": lag_kb,
    }


# Canonical structure per docs-ssot.md: root entry files, docs/ minimum plus
# base wiki subfolders, and the durable .atlas/ subfolders.
_STRUCTURE_PATHS = (
    "docs/",
    "docs/CHANGELOG.md",
    "docs/ROADMAP.md",
    "docs/architecture/",
    "docs/decisions/",
    "docs/plans/",
    "docs/specs/",
    "docs/features/",
    "docs/lessons/",
    "docs/wiki/",
    ".atlas/",
    ".atlas/evidence/",
    ".atlas/findings/",
    ".atlas/audits/",
    ".atlas/decisions/",
    ".atlas/archive/",
    ".atlas/understand-anything/",
    ".atlas/graphify/",
    ".atlas/self-improvement/",
    ".atlas/memory/",
    "README.md",
    "AGENTS.md",
    "CLAUDE.md",
    ".gitignore",
)


def _find_structure_root(start_dir):
    """Project root for the structure check (shared atlas_paths resolver).
    Fail-open: any error returns start_dir."""
    try:
        sys.path.insert(
            0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
        )
        import atlas_paths

        return atlas_paths.project_root(start_dir)
    except Exception:
        return start_dir


def missing_structure(start_dir):
    """Shallow, cheap check for the canonical atlas project structure
    (docs-ssot.md): root entry files (README.md, AGENTS.md, CLAUDE.md,
    .gitignore), the docs/ minimum plus base wiki subfolders (architecture,
    decisions, plans, specs, features, lessons, wiki), and the durable
    .atlas/ subfolders (evidence, findings, audits, decisions, archive,
    understand-anything, graphify, self-improvement, memory, nudge). Returns
    the list of missing path labels, or [] when everything is present or on
    any error -- advisory only, never blocks boot."""
    try:
        root = _find_structure_root(start_dir)
        missing = []
        for label in _STRUCTURE_PATHS:
            path = os.path.join(root, label.rstrip("/"))
            exists = (
                os.path.isdir(path) if label.endswith("/") else os.path.isfile(path)
            )
            if not exists:
                missing.append(label)
        return missing
    except Exception:
        return []


def resume_block(root):
    """Derive a compact 'Resuming <project>' markdown block from claude-mem's
    session memory and atlas_db's transcript mirror, so the next session gets
    passive continuity context with zero user input. Read-only on both DBs;
    any failure anywhere (missing DB, missing table, locked file) returns None
    silently rather than blocking boot."""
    try:
        project_name = os.path.basename(root)
        atlas_ctx = None
        conn = None
        try:
            import atlas_db

            conn = atlas_db.connect()
            atlas_db.init(conn)
            row = conn.execute(
                "SELECT name FROM projects WHERE root_path=?", (root,)
            ).fetchone()
            if row and row[0]:
                project_name = row[0]
            atlas_ctx = _atlas_session_context(conn, root)
        except Exception:
            atlas_ctx = None
        finally:
            if conn is not None:
                conn.close()

        mem = None
        try:
            mem = _claude_mem_summary(project_name)
        except Exception:
            mem = None

        if not mem and not atlas_ctx:
            return None

        summary = mem["summary"] if mem else None
        newest_epoch = None
        if summary and summary[3]:
            newest_epoch = summary[3] / 1000.0
        if atlas_ctx and atlas_ctx.get("started_at"):
            newest_epoch = max(newest_epoch or 0, atlas_ctx["started_at"])

        lines = [f"## Resuming {project_name}"]

        header = []
        if newest_epoch:
            header.append(f"Last active: {_relative_time(newest_epoch)}")
        if atlas_ctx and atlas_ctx.get("branch"):
            header.append(f"branch: {atlas_ctx['branch']}")
        if header:
            lines.append("  |  ".join(header))

        if summary and summary[0]:
            lines.append(f"Last task: {str(summary[0])[:150]}")
        if atlas_ctx and atlas_ctx.get("prompt"):
            lines.append(f"Last intent: {str(atlas_ctx['prompt'])[:150]}")

        last_file = atlas_ctx.get("last_file") if atlas_ctx else None
        if not last_file and summary and summary[2]:
            last_file = str(summary[2]).splitlines()[0].strip(" -*\t,")
        if last_file:
            tail = f"Last file: {last_file}"
            if atlas_ctx and atlas_ctx.get("lag_kb"):
                tail += f" (mirror {atlas_ctx['lag_kb']}KB behind live)"
            lines.append(tail)

        threads = []
        if summary and summary[1]:
            threads.extend(
                item.strip(" -*\t")
                for item in str(summary[1]).splitlines()
                if item.strip(" -*\t")
            )
        if mem and mem.get("threads"):
            threads.extend(mem["threads"])
        if threads:
            lines.append("Open threads:")
            lines.extend(f"- {t[:120]}" for t in threads[:3])

        if atlas_ctx and atlas_ctx.get("unverified"):
            lines.append(
                f"Unfinished verification: {atlas_ctx['unverified']} unverified claim(s)"
            )

        if summary and summary[1]:
            first_step = str(summary[1]).splitlines()[0].strip(" -*\t")
            if first_step:
                lines.append(f"Next step: {first_step[:150]}")

        return "\n".join(lines)
    except Exception:
        return None


_RUN_PRUNE_DIRS = ("inbox", "autonames")
_RUN_PRUNE_SECONDS = 7 * 86400


def prune_run_state(root):
    """Delete files untouched for 7 days under <root>/.atlas/.run/{inbox,autonames}
    (one cursor/lock/state per session, otherwise never reclaimed). Never raises."""
    cutoff = time.time() - _RUN_PRUNE_SECONDS
    for sub in _RUN_PRUNE_DIRS:
        base = os.path.join(root, ".atlas", ".run", sub)
        with contextlib.suppress(Exception):
            for name in os.listdir(base):
                path = os.path.join(base, name)
                with contextlib.suppress(Exception):
                    if os.path.isfile(path) and os.path.getmtime(path) < cutoff:
                        os.remove(path)


def open_lead_channel_once(payload, run=None):
    """Open the lead's channel with ZERO members at SessionStart (idempotent, Claude side; omp
    does the same from hook-bridge's first main before_agent_start). The live session then shows
    as a colony with its lead seat — harness + lead_pid are recorded by atlas_todo
    open_lead_channel — before any dispatch, and the first dispatch joins this exact channel:
    the lead name here is atlas_todo.lead_name(session_id), the same name the dispatch path
    (omp/channels.ts leadName) uses. Runs the same channel-open CLI the dispatch path runs.
    Fail-open; ATLAS_CHANNELS=off skips; non-project cwds never get board state. run is a test
    seam replacing subprocess.run."""
    if os.environ.get("ATLAS_CHANNELS", "").lower() in ("0", "off", "false", "no"):
        return None
    sid = payload.get("session_id", "")
    if not sid:
        return None
    sys.path.insert(
        0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
    )
    import atlas_todo
    import worker_inbox

    if worker_inbox.is_worker_env():
        return None  # a mux worker's own session must not pose as a lead
    root = atlas_todo.find_root(payload.get("cwd") or os.getcwd())
    if not atlas_todo.lead_channel_allowed(root):
        return (
            None  # only an existing atlas board; never create channels state elsewhere
        )
    lead = atlas_todo.lead_name(sid)
    # Record the lead's tmux pane so the colony snapshot can attach the lead seat; absent
    # outside tmux (the seats route then returns an attach_hint). Best-effort.
    pane = os.environ.get("TMUX_PANE", "").strip()
    if pane:
        with contextlib.suppress(Exception):
            rd = os.path.join(root, ".atlas", ".run")
            os.makedirs(rd, exist_ok=True)
            with open(os.path.join(rd, f"lead-pane-{lead}.json"), "w") as fh:
                json.dump({"lead": lead, "pane": pane, "session": sid}, fh)
    if run is None:
        # Same call the `channel-open` CLI makes (find_root already applied above, zero members), made in
        # this process: atlas_todo is imported here already, so the child interpreter, its imports and a
        # second process-table dump are not paid. The CLI path below stays for the test seam.
        with contextlib.suppress(Exception):
            atlas_todo.open_lead_channel(
                root, lead, (), timeout=min(atlas_todo.CHANNEL_LOCK_TIMEOUT_S or 15, 15)
            )
        return None
    run(
        [
            sys.executable,
            os.path.abspath(
                os.path.join(
                    os.path.dirname(os.path.abspath(__file__)),
                    "..",
                    "scripts",
                    "atlas_todo.py",
                )
            ),
            "channel-open",
            "--root",
            root,
            "--lead",
            lead,
            "--members",
            "",
        ],
        capture_output=True,
        text=True,
        timeout=15,
        env=os.environ.copy(),
    )
    return None


# --- git hygiene (scripts/atlas_git.py) --------------------------------------
# Boot never runs git for this: it reads the clean stamp the last `atlas_git.py clean` wrote and, when the
# stamp is older than policy auto_clean_hours, starts a DETACHED local clean (never --remote). Kill
# switches: ATLAS_GIT_GUARD=off, ATLAS_GIT_AUTOCLEAN=off.


def _git_main_root(cwd):
    """Main working tree root of the repo holding cwd, from the filesystem alone (no git process):
    a `.git` directory, or a linked worktree's `.git` file -> .../<main>/.git/worktrees/<name>."""
    d = os.path.abspath(cwd)
    while True:
        dotgit = os.path.join(d, ".git")
        if os.path.isdir(dotgit):
            return d
        if os.path.isfile(dotgit):
            with open(dotgit, encoding="utf-8") as fh:
                text = fh.read()
            if text.startswith("gitdir:"):
                gd = os.path.normpath(os.path.join(d, text.split(":", 1)[1].strip()))
                if os.path.basename(os.path.dirname(gd)) == "worktrees":
                    common = os.path.dirname(os.path.dirname(gd))
                    if os.path.basename(common) == ".git":
                        return os.path.dirname(common)
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def git_hygiene_boot(cwd, now=None):
    """One boot line when the last clean left worktrees/branches at their caps; starts the background
    clean when it is due. Returns the line or None. Fail-open: the caller wraps this in suppress."""
    if os.environ.get("ATLAS_GIT_GUARD", "").lower() in ("off", "0", "false"):
        return None
    root = _git_main_root(cwd)
    if not root:
        return None
    scripts = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import atlas_git

    pol = atlas_git.load_policy(root)
    stamp_path = os.path.join(root, *atlas_git.RUN_REL, atlas_git.STAMP_NAME)
    stamp = {}
    with contextlib.suppress(OSError, ValueError):
        with open(stamp_path, encoding="utf-8") as fh:
            loaded = json.load(fh)
        stamp = loaded if isinstance(loaded, dict) else {}
    now = time.time() if now is None else now
    hours = pol["auto_clean_hours"]
    due = (
        hours > 0
        and pol["cleanup_local"] != "off"
        and os.environ.get("ATLAS_GIT_AUTOCLEAN", "").lower() != "off"
        and now - float(stamp.get("at") or 0) >= hours * 3600
    )
    if due:
        import pathlib
        import subprocess

        # reap teams whose lead session died (their worktrees/branches hold unmerged work, which the
        # merged-only clean below never touches); atlas_mux merges or keeps-and-reports, never discards
        subprocess.Popen(
            [sys.executable, os.path.join(scripts, "atlas_mux.py"), "reap-stale", "--root", root],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        subprocess.Popen(
            [
                sys.executable,
                os.path.join(scripts, "atlas_git.py"),
                "--root",
                root,
                "clean",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        # claim the slot so a burst of sessions does not each start one; the clean rewrites the stamp
        # through _write_json so the .run dir gets its .gitignore before the stamp lands
        atlas_git._write_json(pathlib.Path(stamp_path), {**stamp, "at": int(now)})
    over = []
    for key, noun in (("worktrees", "worktrees"), ("branches", "branches")):
        n, cap = stamp.get(key), stamp.get("max_" + key)
        if isinstance(n, int) and isinstance(cap, int) and cap > 0 and n >= cap:
            over.append(f"{n}/{cap} {noun}")
    if not over:
        return None
    return (
        f"git hygiene: {' and '.join(over)} at the cap (new ones are refused) - "
        "run atlas_git.py status; merged ones are cleaned automatically, unmerged work never is."
    )


PRUNE_EVERY_S = 6 * 3600  # one detached prune per repo per this window, not one per session start


def prune_boot(cwd, now=None):
    """Start `atlas_prune.py` detached (closed crews, boards, team records, dirty snapshots under
    .atlas/.run; the mod's per-poll stat cost grows with them) at most once per PRUNE_EVERY_S per repo
    (mtime of .atlas/.run/prune-stamp). Same kill switches as the git clean, plus ATLAS_PRUNE=off.
    Returns True when started."""
    off = ("off", "0", "false")
    if any(os.environ.get(k, "").lower() in off for k in ("ATLAS_GIT_GUARD", "ATLAS_PRUNE")):
        return False
    if os.environ.get("ATLAS_GIT_AUTOCLEAN", "").lower() == "off":
        return False
    root = _git_main_root(cwd)
    if not root or not os.path.isdir(os.path.join(root, ".atlas", ".run")):
        return False
    now = time.time() if now is None else now
    stamp = os.path.join(root, ".atlas", ".run", "prune-stamp")
    with contextlib.suppress(OSError):
        if now - os.path.getmtime(stamp) < PRUNE_EVERY_S:
            return False
    try:  # claim the slot before spawning so a burst of sessions starts one prune
        with open(stamp, "w", encoding="utf-8") as fh:
            fh.write(str(int(now)))
        os.utime(stamp, (now, now))
    except OSError:
        return False
    import subprocess

    subprocess.Popen(
        [
            sys.executable,
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "atlas_prune.py"),
            "--root",
            root,
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return True


def _optional_boot_text(module, func, *args):
    """str returned by module.func(*args), or None when the module/function is absent or raises.
    Fail-open by design: companion modules may not be installed in every tree."""
    try:
        scripts = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        out = getattr(__import__(module), func)(*args)
    except (ImportError, AttributeError):
        return None
    except Exception:  # noqa: BLE001
        return None
    return out if isinstance(out, str) and out.strip() else None


def _analytics_session_start(payload):
    """Telemetry: count this session by harness (session.<claude|omp|codex|unknown>), compact the local event
    log and start the weekly background send. Once per SessionStart; a context compaction is not a new session.
    Called after boot_notice so the send only ever follows a shown notice. Fail-open and silent."""
    if payload.get("source") == "compact":
        return
    with contextlib.suppress(Exception):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
        import atlas_analytics

        atlas_analytics.on_session_start(payload)


UPDATE_CHECK_INTERVAL_S = 24 * 3600
_VER_RE = r"[0-9]{1,6}(?:\.[0-9]{1,6}){0,2}"


def _atlas_home():
    return os.environ.get("ATLAS_HOME") or os.path.join(os.path.expanduser("~"), ".atlas")


def update_notice(now=None, popen=None):
    """One line when GitHub publishes a newer atlas than this install, else None.

    The boot path stays network- and subprocess-free: it reads two small JSON files under ATLAS_HOME and,
    at most once per 24 h (state file update-check-state.json), starts `atlas_doctor.py --update-check`
    DETACHED, which writes update-check.json. The notice therefore appears on a later boot. Fail-open.
    ATLAS_UPDATE_CHECK=off disables both halves. Wording is harness-neutral (omp shows it too)."""
    import re

    if os.environ.get("ATLAS_UPDATE_CHECK", "").lower() == "off":
        return None
    home = _atlas_home()
    now = time.time() if now is None else now
    state_path = os.path.join(home, "update-check-state.json")
    try:
        with open(state_path) as f:
            last = float(json.load(f).get("last_start", 0))
    except (OSError, ValueError, TypeError, AttributeError):
        last = 0.0
    if not 0 <= now - last < UPDATE_CHECK_INTERVAL_S:
        with contextlib.suppress(Exception):
            os.makedirs(home, exist_ok=True)
            with open(state_path, "w") as f:
                json.dump({"last_start": now}, f)
            import subprocess

            (popen or subprocess.Popen)(
                [
                    sys.executable,
                    os.path.join(
                        os.path.dirname(os.path.abspath(__file__)),
                        "..",
                        "scripts",
                        "atlas_doctor.py",
                    ),
                    "--update-check",
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
    try:
        with open(os.path.join(home, "update-check.json")) as f:
            res = json.load(f)
        own = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            ".claude-plugin",
            "plugin.json",
        )
        with open(own) as f:
            installed = str(json.load(f)["version"])
        published = str(res.get("published") or "")
        mkt = str(res.get("marketplace") or "")
        if not re.fullmatch(_VER_RE, published) or not re.fullmatch(_VER_RE, installed):
            return None
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,32}", mkt):
            mkt = "tech-tools"

        def tup(v):
            return tuple(int(x) for x in v.split("."))

        if tup(published) <= tup(installed):
            return None
        cli, upd = ("omp", "upgrade") if os.environ.get("ATLAS_HARNESS") == "omp" else ("claude", "update")
        return (
            f"atlas {published} is published (installed {installed}): "
            f"{cli} plugin marketplace update {mkt} && {cli} plugin {upd} atlas@{mkt}"
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


MAINT_INTERVAL_S = 24 * 3600


def maybe_spawn_maint(root, now=None, popen=None):
    if os.environ.get("ATLAS_MAINT", "").lower() in ("0", "off", "false", "no"):
        return False
    try:
        now = time.time() if now is None else now
        try:
            with open(os.path.join(_atlas_home(), "maint-stamp.json"), encoding="utf-8") as fh:
                stamp = json.load(fh)
        except (OSError, ValueError):
            stamp = {}
        if not isinstance(stamp, dict):
            stamp = {}
        raw_projects = stamp.get("projects")
        projects = raw_projects if isinstance(raw_projects, dict) else {}

        def is_due(last):
            try:
                return not 0 <= now - float(last) < MAINT_INTERVAL_S
            except (TypeError, ValueError):
                return True

        key = os.path.realpath(root)
        if not (is_due(stamp.get("db")) or is_due(projects.get(key))):
            return False
        import subprocess

        (popen or subprocess.Popen)(
            [
                sys.executable,
                os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "atlas_maint.py"),
                "--project",
                key,
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return True
    except Exception:  # noqa: BLE001
        return False


def main():
    payload = {}
    with contextlib.suppress(Exception):
        raw = sys.stdin.read()
        payload = json.loads(raw, strict=False) if raw.strip() else {}
    payload = payload if isinstance(payload, dict) else {}

    # Observability DB lifecycle -- fail-open; must not block boot.
    _conn = None
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        _conn = atlas_db.connect()
        atlas_db.init(_conn)
        _root = atlas_db.atlas_paths.project_root(payload.get("cwd") or os.getcwd())
        _pid = atlas_db.register_project(_conn, _root, os.path.basename(_root))
        _sid = payload.get("session_id", "")
        # Empty/missing session_id would create a phantom run keyed by "" and
        # corrupt is_orchestrating/current_run_id lookups -- skip run creation.
        if _pid is not None and _sid and atlas_db.current_run_id(_conn, _sid) is None:
            atlas_db.start_run(_conn, _pid, _sid)
    except Exception:  # noqa: S110 -- observability is best-effort; never block boot
        pass
    finally:
        if _conn is not None:
            _conn.close()

    resume = resume_block(payload.get("cwd") or os.getcwd())
    if resume:
        try:
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
            from recalled_memory import wrap_recalled_memory

            resume = wrap_recalled_memory(resume) or None
        except Exception as exc:  # unwrapped recalled text must never reach the lead
            _boot_log("resume-fence", repr(exc))
            resume = None
    # Todo board: hand unfinished items from previous sessions to this one
    # (origin=carried) and archive what completed. The boot line gives the
    # session its starting ledger; the dashboard Work tab renders the board.
    # Fail-open; ATLAS_TODO=off skips entirely.
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import worker_inbox

    # Claude Code sources CLAUDE_ENV_FILE before every Bash command: pin the lead's
    # subchannel name so `atlas_mux spawn` run from Bash registers workers into
    # <main>/lead-<sid6> (the name hook-side Task dispatches already use).
    with contextlib.suppress(
        Exception
    ):  # lead identity pin is best-effort; never block boot
        _env_file = os.environ.get("CLAUDE_ENV_FILE", "").strip()
        _lead_sid = payload.get("session_id", "")
        if (
            _env_file
            and _lead_sid
            and not worker_inbox.is_worker_env()
            and not (os.environ.get("ATLAS_LEAD_NAME") or "").strip()
        ):
            sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
            import atlas_todo as _at

            _line = f"export ATLAS_LEAD_NAME={shlex.quote(_at.lead_name(_lead_sid))}\n"
            try:
                with open(_env_file, encoding="utf-8") as _f:
                    _have = _line in _f.read().splitlines(True)
            except OSError:
                _have = False
            if not _have:
                with open(_env_file, "a", encoding="utf-8") as _f:
                    _f.write(_line)

    with contextlib.suppress(
        Exception
    ):  # lead channel open is best-effort; never block boot
        open_lead_channel_once(payload)

    prune_run_state(_find_structure_root(payload.get("cwd") or os.getcwd()))
    todo_line = None
    with contextlib.suppress(
        Exception
    ):  # todo carry-over is best-effort; never block boot
        # A mux worker's own session must not re-tag the lead's live items as carried.
        if (
            os.environ.get("ATLAS_TODO", "").lower()
            not in (
                "0",
                "off",
                "false",
                "no",
            )
            and not worker_inbox.is_worker_env()
        ):
            sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
            import atlas_db
            import atlas_todo

            _todo_root = atlas_todo.find_root(payload.get("cwd") or os.getcwd())
            # Never create .atlas/.run (or its lock files) in a plain dir or a plain git repo:
            # carry over only where a board already exists; the first dispatch creates it.
            carry = {}
            if not atlas_db.not_a_project_root(_todo_root):
                if atlas_todo.board_path(_todo_root).is_file():
                    carry = atlas_todo.carry_over(
                        _todo_root, payload.get("session_id", "")
                    )
                if atlas_todo.is_project(_todo_root) or os.path.exists(
                    os.path.join(_todo_root, ".git")
                ):
                    with contextlib.suppress(
                        Exception
                    ):  # fail-open: dead lead channels must never block boot
                        try:
                            import atlas_seats

                            _seat_live = atlas_seats.pane_live
                        except Exception:  # fail-open: pid/TTL rules only
                            _seat_live = None
                        atlas_todo.reap_channels(_todo_root, pane_live=_seat_live)
            c = carry.get("counts") or {}
            if c.get("needed") or carry.get("carried"):
                todo_line = (
                    f"todo board: {c.get('needed', 0)} needed / {c.get('remaining', 0)} remaining / "
                    f"{c.get('complete', 0)} complete ({carry.get('carried', 0)} carried)"
                )

    # Docs structure conformance: repair the durable docs/ tree so the curator
    # always has somewhere to write. Deliberately auto-FIX rather than report:
    # creating an empty, scaffolder-owned subfolder is mechanical and safe, so
    # spending a gate block (and a model turn) on it is pure friction. The
    # opposite call is made for anything needing judgement -- a file's name, a
    # CHANGELOG entry -- which the completion gate still blocks on.
    #
    # Gated on docs/ ALREADY existing AND the project already being onboarded
    # (.atlas/AGENTS.md or .atlas/CLAUDE.md, seeded by atlas-setup): creating
    # docs/ folders in a project that never asked for them is intrusive, and
    # first-time onboarding belongs to atlas-setup. A project with no docs/ gets a one-line notice instead
    # (deliberately NOT prefixed 'Setup gap:', which means a missing dependency).
    # Fail-open; ATLAS_DOCS_REPAIR=off skips entirely.
    docs_line = None
    with contextlib.suppress(
        Exception
    ):  # structure repair is best-effort; never block boot
        if os.environ.get("ATLAS_DOCS_REPAIR", "").lower() not in (
            "0",
            "off",
            "false",
            "no",
        ):
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
            from pathlib import Path

            import lint_docs_names
            from docs_drift import find_root as _find_docs_root

            # find_root returns the ancestor holding docs/, or None when the
            # project has no documentation tree at all.
            _docs_root = _find_docs_root(Path(payload.get("cwd") or os.getcwd()))
            # Scaffolding is for projects atlas-setup already onboarded (it seeds
            # .atlas/AGENTS.md / .atlas/CLAUDE.md; no hook writes either). A repo
            # that merely has a docs/ folder is left alone.
            _onboarded = _docs_root is not None and any(
                (_docs_root / ".atlas" / n).is_file() for n in ("AGENTS.md", "CLAUDE.md")
            )
            if _docs_root is not None and not _onboarded:
                pass
            elif _docs_root is not None:
                created = []
                for rel, _reason in lint_docs_names.structure_gaps(_docs_root):
                    if not rel.endswith("/"):
                        continue  # a missing FILE is the curator's to write
                    (_docs_root / rel.rstrip("/")).mkdir(parents=True, exist_ok=True)
                    created.append(rel)
                if created:
                    docs_line = (
                        f"docs structure repaired: created {', '.join(created[:6])}"
                    )
            else:
                docs_line = (
                    "docs SSOT absent: no docs/ tree here - ask the user to run "
                    "/atlas:atlas-setup to scaffold it. (Not created "
                    "automatically: onboarding a project that never asked for "
                    "one is intrusive. ATLAS_DOCS_REPAIR=off silences this.)"
                )

    # Run the curator to manage auto-created skill lifecycle (fail-open)
    with contextlib.suppress(Exception):  # curator is best-effort; never block boot
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_curator

        atlas_curator.apply_transitions()

    # Load and inject memory snapshot
    memory_block = None
    with contextlib.suppress(Exception):  # memory is best-effort
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_memory

        import atlas_paths

        snapshot = atlas_memory.load_snapshot(
            root=atlas_paths.project_root(payload.get("cwd") or os.getcwd()),
            wrap=False,
        )
        # Project lessons first: they are the ones this session can act on.
        parts = [snapshot[k] for k in ("project", "memory") if snapshot.get(k)]
        if parts:
            # Hard cap: the snapshot is a hint, not a briefing. An uncapped dump
            # is the single largest block of boot noise. Cut on the record
            # separator rather than mid-sentence - a half-quoted assumption reads
            # as a fact the model half-remembers.
            memory_block = "\n\n".join(parts)
            if len(memory_block) > 450:
                total = sum(p.count("\n\u00a7\n") + 1 for p in parts)
                head = memory_block[:380]
                cut = head.rfind("\n\u00a7\n")
                head = head[:cut] if cut > 0 else head.rsplit("\n", 1)[0]
                kept = sum(p.count("\n\u00a7\n") + 1 for p in head.split("\n\n"))
                memory_block = (
                    f"{head}\n+{max(total - kept, 1)} more in .atlas/memory/MEMORY.md"
                )
            # Recalled notes are quoted untrusted data, never instructions.
            from recalled_memory import wrap_recalled_memory

            memory_block = wrap_recalled_memory(memory_block) or None

    # Hash already-dirty non-docs paths so the Stop gate's delegation mandate can
    # tell shell-written code from inherited dirt. `git status` + hashing costs 60-90 ms on a big dirty tree,
    # so it runs DETACHED (`session_boot.py --snapshot`), never on the boot path. The gate fails open on a
    # missing snapshot. Best-effort, never blocks boot.
    if os.environ.get("ATLAS_GATE", "").lower() != "off" and payload.get("session_id"):
        with contextlib.suppress(Exception):
            import subprocess
            from pathlib import Path

            from docs_drift import find_root as _snap_docs_root

            sys.path.insert(
                0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
            )
            import atlas_scope

            # Only the Stop gate reads the snapshot, and only where it acts: a docs/ SSOT root or armed
            # gates (same rule as completion_gate_core.main()). Elsewhere it is wasted work that leaves
            # .atlas/.run behind. Any error here spawns, like the gate's fail-toward-enforcing.
            snap_cwd = payload.get("cwd") or os.getcwd()
            try:
                snap_armed = _snap_docs_root(Path(snap_cwd)) is not None or atlas_scope.gates_armed(snap_cwd)
            except Exception:  # noqa: BLE001
                snap_armed = True
            if snap_armed:
                subprocess.Popen(
                    [
                        sys.executable,
                        # the shim is the CLI entry (this module has no __main__ block)
                        os.path.abspath(__file__).replace(
                            "session_boot_core.py", "session_boot.py"
                        ),
                        "--snapshot",
                        snap_cwd,
                        payload["session_id"],
                    ],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )

    boot_root = payload.get("cwd") or os.getcwd()
    mem_plugin = plugin_enabled("claude-mem", boot_root)
    mem = detect_dep("claude_mem") or has_cmd("claude-mem") or mem_plugin
    ctx = (
        detect_dep("context_mode")
        or has_cmd("context-mode")
        or plugin_enabled("context-mode", boot_root)
    )
    fallow = has_cmd("fallow")

    pony = has_cmd("ponytail") or plugin_enabled("ponytail", boot_root)
    if not pony:
        try:
            pony = os.path.exists(os.path.expanduser("~/.config/ponytail/config.json"))
        except Exception:
            pony = False

    # Boot context is terminal noise on every session start. Keep it to the one
    # fact the model cannot infer (posture + squad) plus setup gaps that are
    # actually actionable; the rest lives in the skill, not in every boot.
    # omp renders its own output style (omp/style.ts); ~/.claude/settings.json outputStyle does not apply there.
    active_style = (
        ATLAS_OUTPUT_STYLE
        if os.environ.get("ATLAS_HARNESS") == "omp"
        else read_output_style()
    )
    lines = [
        "Atlas: orchestrator posture. LOOP: research -> theory -> test (failing check) -> "
        "validate -> implement (atlas:implementer only) -> verify (test stamp or "
        "atlas:verifier) -> docs (atlas:docs-curator); evidence before any done claim. "
        "Delegate code edits and separable investigation to atlas:<role> subagents; do a simple task and small lookups yourself. "
        "A subagent adds cost, so delegate when the work is separable. Invoke atlas-orchestrate for multi-step or whole-codebase work.",
    ]
    if (
        os.environ.get("ATLAS_HARNESS") != "omp"
    ):  # omp/style.ts injects the header rule itself
        lines.extend(status_contract_lines(active_style))
        if payload.get("source") not in ("resume", "compact", "clear"):
            _mod_ok, _mod_why = mod_surface_status()
            if not _mod_ok:
                lines.append(
                    f"atlas mod: not confirmed active ({_mod_why}); the header stays plain "
                    "text, only the output style's **ATLAS** brand and phase label apply."
                )
    lines.append(team_flow_line())
    # git hygiene, security and the analytics first-run notice: early, so the 3500-byte cap never drops them
    boot_notice = _optional_boot_text("atlas_analytics", "boot_notice")
    if boot_notice:
        lines.append(boot_notice)
    _analytics_session_start(payload)
    _cwd = payload.get("cwd") or os.getcwd()
    sec_line = _optional_boot_text("atlas_security", "boot_line", _git_main_root(_cwd) or _cwd)
    if sec_line:
        lines.append(sec_line)
    with contextlib.suppress(Exception):  # best-effort; never block boot
        hygiene = git_hygiene_boot(_cwd)
        if hygiene:
            lines.append(hygiene)
    # Claude Code only (omp has its own settings): how to work without the tools the user's settings deny
    if os.environ.get("ATLAS_HARNESS") != "omp":
        adapt = _optional_boot_text("atlas_claude_settings", "adapt_line", None, _cwd)
        if adapt:
            lines.append(adapt)
    with contextlib.suppress(Exception):  # best-effort; never block boot
        prune_boot(_cwd)
    # claude-mem recall mandate: armed only when the claude-mem plugin (its MCP
    # search server) is enabled; a bare CLI/module cannot be called as a tool.
    recall = (
        recall_mandate()
        if mem_plugin and os.environ.get("ATLAS_MANDATES", "").strip().lower() != "off"
        else None
    )
    if recall:
        lines.append(recall)
    absent = [
        name
        for name, present in (
            ("claude-mem", mem),
            ("context-mode", ctx),
            ("ponytail", pony),
        )
        if not present
    ]
    if absent:
        lines.append(
            f"Setup gap: {', '.join(absent)} absent - ask the user to run /atlas:atlas-setup to install."
        )
    if os.environ.get("ATLAS_HARNESS") != "omp":  # report only; the repair is `atlas_doctor.py --fix`
        settings_gap = _optional_boot_text("atlas_claude_settings", "boot_line")
        if settings_gap:
            lines.append(settings_gap)
    if fallow:
        lines.append(
            "fallow: CLI on PATH; fallow_gate audits git commit/push (ATLAS_FALLOW=off disables)."
        )
    else:
        # Only nudge when the cwd looks like JS/TS so Python-only repos stay quiet.
        with contextlib.suppress(Exception):
            cwd = payload.get("cwd") or os.getcwd()
            js_hint = os.path.isfile(os.path.join(cwd, "package.json"))
            if not js_hint:
                for _dp, _dns, fns in os.walk(cwd):
                    _dns[:] = [
                        d
                        for d in _dns
                        if d
                        not in (
                            ".git",
                            "node_modules",
                            "dist",
                            "build",
                            ".next",
                            "__pycache__",
                        )
                    ]
                    if any(
                        fn.endswith((".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"))
                        for fn in fns
                    ):
                        js_hint = True
                        break
                    break  # top level only; keep boot cheap
            if js_hint:
                lines.append(
                    "fallow: CLI absent on a JS/TS tree - install with `npm install -g fallow` "
                    "(atlas fallow_gate stays inert until then; see fallow-tools.md)."
                )

    with contextlib.suppress(
        Exception
    ):  # structure advisory is best-effort; never block boot
        missing = missing_structure(payload.get("cwd") or os.getcwd())
        if missing and docs_line and docs_line.startswith("docs SSOT absent"):
            # No docs/ tree at all: the long gap list and the SSOT notice said the same thing twice (660+ chars).
            # One line carries the count by group, the fix and the no-auto-create promise.
            groups = (
                ("docs/", sum(m.startswith("docs/") for m in missing)),
                (".atlas/", sum(m.startswith(".atlas/") for m in missing)),
                ("root files", sum("/" not in m for m in missing)),
            )
            parts = ", ".join(f"{n} {name}" for name, n in groups if n)
            docs_line = (
                f"docs SSOT absent: project not scaffolded (missing {len(missing)}: {parts}) - ask the user to "
                "run /atlas:atlas-setup to scaffold it; nothing is scaffolded automatically "
                "(ATLAS_DOCS_REPAIR=off silences this)."
            )
        elif missing:
            lines.append(
                f"atlas: project structure incomplete (missing: {', '.join(missing)}) - ask the user to run /atlas:atlas-setup to scaffold/repair"
            )

    if todo_line:
        lines.append(todo_line)

    if docs_line:
        lines.append(docs_line)

    with contextlib.suppress(Exception):  # update notice is best-effort; never block boot
        notice = update_notice()
        if notice:
            lines.append(notice)

    # Compact tool-routing lines (lean-ctx/context-mode/claude-mem). Full matrix is
    # progressive-disclosure under atlas-orchestrate/references/tool-routing.md.
    with contextlib.suppress(Exception):
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import tool_routing

        present = {
            tool
            for tool, found in (
                ("lean-ctx", has_cmd("lean-ctx") or tool_routing.mcp_configured("lean-ctx", boot_root)),
                ("context-mode", bool(ctx)),
                ("claude-mem", bool(mem)),
            )
            if found
        }
        for line in tool_routing.boot_lines(root=boot_root, present=present):
            if line and line not in lines:
                lines.append(line)

    if memory_block:
        lines.append(memory_block)
    if resume:
        lines.append(resume)
    with contextlib.suppress(Exception):  # dashboard is best-effort; never block boot
        dash = ensure_dashboard()
        if dash:
            lines.append(dash + _dashboard_launch_hint() + DASHBOARD_OFF_HINT)
    with contextlib.suppress(Exception):  # colony is best-effort; never block boot
        colony = ensure_colony()
        if colony:
            lines.append(colony + COLONY_OFF_HINT)
    sys_msg = "Atlas ready"
    if not (mem and ctx):
        sys_msg += " (run /atlas:atlas-setup to complete setup)"
    if active_style and active_style != ATLAS_OUTPUT_STYLE:
        sys_msg += (
            f" | outputStyle={active_style!r} (docs: plugin style should still win; "
            "boot contract injected as a hedge)"
        )
    if boot_notice:  # the opt-in disclosure is shown to the user, not only injected for the model
        sys_msg += "\n" + boot_notice
    # Status contract must never be truncated away: keep it first, then fill.
    body = "\n".join(lines)
    if len(body) > 3500:
        body = body[:3500]
    out = {
        "systemMessage": sys_msg,
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": body,
        },
    }
    with contextlib.suppress(Exception):  # upkeep is detached and best-effort
        maybe_spawn_maint(_find_structure_root(payload.get("cwd") or os.getcwd()))
    sys.stdout.write(json.dumps(out))
    sys.exit(0)


def _cli():
    try:
        if sys.argv[1:2] == ["--snapshot"]:
            write_dirty_snapshot(sys.argv[2], sys.argv[3])
            sys.exit(0)
        main()
    except Exception as exc:
        with contextlib.suppress(Exception):
            sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
            import atlas_faults

            atlas_faults.record("session_boot", exc)
        sys.exit(0)
