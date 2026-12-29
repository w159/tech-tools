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
import re
import shlex
import shutil
import sqlite3
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import atlas_env  # noqa: E402
import atlas_loop  # noqa: E402


# Boot starts these background daemons every SessionStart (default on); say so and name the switches.
DASHBOARD_OFF_HINT = " - background daemon, started at SessionStart; disable: ATLAS_DASHBOARD=off"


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
                    f"dashboard ensure skipped: {script} missing: atlas install is stale"
                    " (empty/partial scripts dir); reinstall the atlas plugin, then restart"
                    " sessions started before the reinstall",
                )
            return None
        # `ensure` can take up to 15 s, so it never runs on the boot path: a cached result younger than
        # _DASHBOARD_FRESH_S is used as-is, otherwise a detached ensure refreshes the cache for the next boot.
        cache = os.path.join(state, "dashboard-boot-cache.json")
        cached = _dashboard_cached(cache)
        if not cached or cached[1] >= _DASHBOARD_FRESH_S:
            _spawn_dashboard_ensure(script, cache)
        if not cached:
            return None
        # The cache holds scheme://host/path only: `ensure` returns the launch URL
        # (?launch=<owner token>), and this line goes into the model context and the transcript.
        return f"dashboard: {cached[0]} (ready)"
    except Exception:
        return None


_DASHBOARD_FRESH_S = 60  # cached ensure result reused as-is, no respawn
_DASHBOARD_TRUST_S = 3600  # older cached results are ignored


def _dashboard_cached(path):
    """(bare_url, age_s) from the detached-ensure cache, or None when missing, stale or unreadable."""
    try:
        age = time.time() - os.path.getmtime(path)
        with open(path) as f:
            url = json.load(f).get("url")
        if url and age < _DASHBOARD_TRUST_S:
            return str(url), age
    except (OSError, ValueError, AttributeError):
        pass
    return None


def _spawn_dashboard_ensure(script, cache):
    """Run `atlas_dashboard.py ensure` DETACHED and write {"url": <bare url>} to `cache` atomically."""
    import subprocess

    runner = (
        "import json,subprocess,sys,os\n"
        "from urllib.parse import urlsplit\n"
        "r=subprocess.run([sys.executable,sys.argv[1],'ensure'],capture_output=True,text=True,timeout=30)\n"
        "u=json.loads(r.stdout or '{}').get('url') if r.returncode==0 else None\n"
        "p=urlsplit(u or '')\n"
        "if p.scheme and p.netloc:\n"
        "    t=sys.argv[2]+'.tmp'\n"
        "    open(t,'w').write(json.dumps({'url':f'{p.scheme}://{p.netloc}{p.path}'}))\n"
        "    os.replace(t,sys.argv[2])\n"
    )
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    subprocess.Popen(
        [sys.executable, "-c", runner, script, cache],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        env=os.environ.copy(),
    )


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
    if env.get("ATLAS_HARNESS") == "pi":
        return True, "Pi draws the mods from pi/ui.ts"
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


def _is_codex(payload):
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
        import atlas_harness

        return atlas_harness.detect_harness(payload) == "codex"
    except Exception:  # unknown host: keep the full boot text
        return True


def status_contract_lines(active_style="", styled=False):
    """The header rule is always emitted (the mod may hide the header; the hook
    cannot know). When settings.json outputStyle replaces the atlas style, the
    override hedge also restates ledger/done/scope rules. `styled`: the host injects
    the output style, so only the glyph table (which the style lacks) is repeated."""
    style = (active_style or "").strip()
    if not style or style == ATLAS_OUTPUT_STYLE:
        if styled:
            return [f"Every user-visible reply opens {_header_rule()}."]
        return [
            f"Every user-visible reply opens {_header_rule()}. "
            "Before the first tool call, say your plan; at each phase change send only the header; each time `wait` returns, send header, seats reported, work; one full reply when done, blocked, or needing a decision. "
            "The phase is read from the ledger; `atlas_phase.py status` shows what is missing."
        ]
    return [
        f"STYLE OVERRIDE: outputStyle is {style!r}, not {ATLAS_OUTPUT_STYLE!r}; it may suppress the atlas style. "
        f"Every user-visible reply opens {_header_rule()}; "
        "before done re-read the request and show evidence; build only what was named; "
        "without TodoWrite add `LEDGER | n/m | now: ... | left: ...`."
    ]


def team_flow_line(harness=""):
    """The default team flow as runnable commands with THIS plugin's absolute root. The lead's Bash
    never has CLAUDE_PLUGIN_ROOT, so a `${CLAUDE_PLUGIN_ROOT}` command ran the repo's scripts (live-230).
    Hooks get the root in the env (omp passes its own); else derive it from this file."""
    root = os.environ.get("CLAUDE_PLUGIN_ROOT") or os.path.dirname(
        os.path.dirname(os.path.realpath(__file__))
    )
    mux = 'python3 "$S/atlas_mux.py"'
    if not atlas_loop.team_mode():
        return (
            f'Team flow, parallel slices only (in Bash: S="{root}/scripts"): python3 "$S/atlas_todo.py" set \'<json>\' '
            f"--session <id> ; {mux} spawn-team{harness} --role R --count N --task-file F (a `## member:` heading per "
            f"slice) ; {mux} wait --team T --max-s 120 (foreground); reap --team T."
        )
    return (
        f'Team flow (in Bash: S="{root}/scripts"): python3 "$S/atlas_resolve.py" '
        f'<class> <effort> ; python3 "$S/atlas_todo.py" set \'<json>\' --session <id> before the first dispatch ; {mux} spawn-team{harness} --class C --effort E --task "..." ; '
        f"{mux} wait --team T --max-s 120 (foreground); reap --team T."
    )


def plugin_enabled(name, root=None):
    """Claude Code plugin enablement (enabledPlugins); False on any error."""
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import tool_routing

        return tool_routing.plugin_enabled(name, root)
    except Exception:
        return False


def recall_mandate(root=None):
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
        import recall_gate

        return template.replace("{route}", recall_gate.recall_route(root))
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


def git_state(root):
    """What a session can change in this repository without leaving dirt at `root`: the tips of HEAD and every local
    branch, and the dirty non-docs files of every other worktree ({path: dirty_map}, None for one git cannot read), and the time.
    None when git fails."""
    import subprocess

    at = int(time.time())

    def git(*args):
        return subprocess.run(["git", *args], cwd=str(root), capture_output=True, text=True, timeout=10)

    try:
        tips = git("for-each-ref", "--format=%(objectname)", "refs/heads")
        trees = git("worktree", "list", "--porcelain")
        if tips.returncode or trees.returncode:
            return None
        head = git("rev-parse", "-q", "--verify", "HEAD").stdout.split()  # empty before the first commit
        here = os.path.realpath(git("rev-parse", "--show-toplevel").stdout.strip() or str(root))
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    others = [ln[len("worktree "):] for ln in trees.stdout.splitlines() if ln.startswith("worktree ")]
    return {"at": at, "tips": sorted(set(tips.stdout.split()) | set(head)),
            "worktrees": {p: dirty_map(p) for p in others if os.path.realpath(p) != here
                          and os.path.exists(os.path.join(p, ".git"))}}  # a bare repo lists its git directory too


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
            json.dump({"session": session_id, "paths": paths, "git": git_state(root)}, fh)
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


# Appended to the one "Tool routing:" boot line when either server is present.
TOOL_PREFERENCE = (
    "Use lean-ctx (ctx_read/search/shell/patch) and context-mode (ctx_execute) over native "
    "Read/Grep/Glob/Bash/Write/Edit when connected."
)


def open_lead_channel_once(payload, run=None):
    """Open the lead's channel with ZERO members at SessionStart (idempotent, Claude side; omp
    does the same from hook-bridge's first main before_agent_start). The live session then shows
    as a colony with its lead seat, harness + lead_pid are recorded by atlas_todo
    open_lead_channel, before any dispatch, and the first dispatch joins this exact channel:
    the lead name here is atlas_todo.lead_name(session_id), the same name the dispatch path
    (omp/channels.ts leadName) uses. Runs the same channel-open CLI the dispatch path runs.
    Fail-open; ATLAS_CHANNELS=off skips; non-project cwds never get board state. run is a test
    seam replacing subprocess.run."""
    if atlas_env.knob_off("ATLAS_CHANNELS"):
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
    if atlas_env.knob_off("ATLAS_GIT_GUARD"):
        return None
    root = _git_main_root(cwd)
    if not root:
        return None
    scripts = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import atlas_git

    stranded, teams = "", False
    with contextlib.suppress(Exception):  # fail-open: a report, never a boot failure
        if any(f.endswith(".json") for f in os.listdir(os.path.join(root, ".atlas", ".run", "teams"))):
            teams = True
            import atlas_mux

            stranded = atlas_mux.stranded_note(root)
    pol = atlas_git.load_policy(root)
    stamp_path = os.path.join(root, *atlas_git.RUN_REL, atlas_git.STAMP_NAME)
    stamp = {}
    with contextlib.suppress(OSError, ValueError):
        with open(stamp_path, encoding="utf-8") as fh:
            loaded = json.load(fh)
        stamp = loaded if isinstance(loaded, dict) else {}
    now = time.time() if now is None else now
    hours = pol["auto_clean_hours"]
    enabled = hours > 0 and pol["cleanup_local"] != "off" and not atlas_env.knob_off("ATLAS_GIT_AUTOCLEAN")
    due = enabled and now - float(stamp.get("at") or 0) >= hours * 3600
    # reap teams whose lead session died or whose panes are all dead (their worktrees/branches hold unmerged work,
    # which the merged-only clean below never touches); atlas_mux merges or keeps-and-reports, never discards.
    # Team records trigger it whatever the clean stamp says. A team just reported as stranded is the owner's to reap
    if (due or (enabled and teams)) and not stranded:
        import subprocess

        subprocess.Popen(
            [sys.executable, os.path.join(scripts, "atlas_mux.py"), "reap-stale", "--root", root],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    if due:
        import pathlib
        import subprocess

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
        return stranded or None
    return (stranded + "\n" if stranded else "") + (
        f"git hygiene: {' and '.join(over)} at the cap (new ones are refused) - "
        "atlas_git.py status lists them; at done run atlas_git.py finish (merges and removes atlas-made branches and worktrees, no question)."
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
    if atlas_env.knob_off("ATLAS_GIT_AUTOCLEAN"):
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

    if atlas_env.knob_off("ATLAS_UPDATE_CHECK"):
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
    if atlas_env.knob_off("ATLAS_MAINT"):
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
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
        import atlas_db

        # A non-project root is never stamped, so it must not read as "due" forever.
        project_due = not atlas_db.not_a_project_root(key) and is_due(projects.get(key))
        if not (is_due(stamp.get("db")) or project_due):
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


def _lesson_kind(entry):
    """Trial kind of one MEMORY.md entry: correction, assumption or other."""
    head = entry[:80]
    if "User correction (" in head:
        return "correction"
    if head.startswith("Assumption to avoid ("):
        return "assumption"
    return "other"


def _learning():
    """True while the learning loop (scripts/atlas_learn.py) is on."""
    try:
        import atlas_learn

        return atlas_learn.enabled()
    except Exception:  # noqa: BLE001
        return False


def _look_back(root, near):
    """The first session with the loop reads this project's earlier ones, and each one looks through commits made since
    the last, on its own time: nobody waits for it."""
    import atlas_learn

    data, trusted = atlas_learn.load(root)
    if trusted and (not data.get("looked") or atlas_learn.git_moved(root)):
        import subprocess

        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "atlas_learn.py")
        subprocess.Popen([sys.executable, script, "--root", str(root), "lookback", "--near", str(near or "")],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def _learned(root, session_id, payload_path=""):
    """(rules block, notice for the person) of the learning loop for this session. Never breaks boot."""
    try:
        import atlas_learn
        import worker_inbox

        if not session_id or worker_inbox.is_worker_env() or not os.path.isdir(os.path.join(root, ".atlas", ".run")):
            return "", ""
        begun = atlas_learn.start(root, session_id)
        _look_back(root, payload_path)
        return "\n".join(x for x in (begun["text"], begun["habits"]) if x), atlas_learn.notice(begun["moves"])
    except Exception as exc:  # noqa: BLE001
        with contextlib.suppress(Exception):
            import atlas_faults

            atlas_faults.record("session_boot._learned", exc)
        return "", ""


_ENTRY_PROJECT = re.compile(r"^(?:\[review\]\s*)?(?:User correction|Assumption to avoid)\s*\(([^)]+)\):")


def _foreign_entry(entry, project):
    """True when a MEMORY.md entry is labeled with another project's name. Unlabeled
    entries and ones labeled with this project stay (the global file mixes projects)."""
    m = _ENTRY_PROJECT.match(entry.strip())
    return bool(m) and m.group(1).strip().lower() != project.lower()


MEMORY_SLOT_CHARS = 380  # the 17.x memory block cap, also the floor for ATLAS_TRIALS_SLOT_CHARS
MEMORY_SLOT_WHOLE_SLACK = 70  # a block up to cap + this is shown whole, uncut (450 at the 17.x cap)
TRIALS_SLOT_CHARS_DEFAULT = 900  # lessons slot with trials on: room for most assigned-on lessons


def trials_slot_chars():
    """Lessons slot cap with trials on: ATLAS_TRIALS_SLOT_CHARS (default 900), never below the 17.x cap.
    0 or a bad value means the 17.x cap."""
    raw = os.environ.get("ATLAS_TRIALS_SLOT_CHARS")
    if raw is None or not raw.strip():
        return TRIALS_SLOT_CHARS_DEFAULT
    try:
        return max(int(raw), MEMORY_SLOT_CHARS)
    except ValueError:
        return MEMORY_SLOT_CHARS


def _trial_filter(parts, root, session_id):
    """Apply lesson trials to the recalled-memory parts. Returns (parts, boot_line, block).

    Each part is "header\\n" + entries joined by the section sign delimiter. The boot slot is
    capped (trials_slot_chars(), 900 by default), so trials decide who gets it: one pinned
    correction picked by a hash of the session id, then proven lessons, then lessons on trial
    assigned on, each group in a per-session hashed order. Whole entries only; retired and
    held-out lessons never show. Only the ids really shown stay in the session's on set, so
    they are the only ones credited. block is a list of (text, lesson ids) candidates, best first, or None when trials do
    not apply (then parts are untouched and the caller caps as before). Any failure, a worker
    seat or no session id leaves today's behavior: trials never break boot."""
    try:
        import atlas_trials
        import worker_inbox

        if not session_id or worker_inbox.is_worker_env() or atlas_trials.disabled():
            return parts, "", None
        if not os.path.isdir(os.path.join(root, ".atlas")):
            return parts, "", None  # never create .atlas/ in a project atlas has not touched
        slot = trials_slot_chars()
        delim = "\n\u00a7\n"
        split = []
        lessons = []
        for part in parts:
            head, nl, body = part.partition("\n")
            if not nl:
                return parts, "", None  # not a rendered snapshot block: leave everything as is
            project = os.path.basename(os.path.normpath(root))
            # a captured "I did not check X" is a sentence about one day, not a rule; scripts/atlas_learn.py writes the rules
            scraps = _learning()
            entries = [e for e in body.split(delim) if not _foreign_entry(e, project) and not (scraps and _lesson_kind(e) == "assumption")]
            split.append((head, entries))
            lessons += [{"text": e, "kind": _lesson_kind(e), "source": "MEMORY.md"} for e in entries]
        kept_lessons = atlas_trials.select(root, session_id, lessons)
        keep = {atlas_trials.lesson_id(x["text"]) for x in kept_lessons}
        ledger = atlas_trials.load(root)
        order = _slot_order(atlas_trials, ledger, session_id, keep)
        by_id = {}
        for pi, (_, entries) in enumerate(split):
            for e in entries:
                by_id.setdefault(atlas_trials.lesson_id(e), (pi, e))
        total = sum(len(e) for _, e in split)

        def render(ids):
            out = []
            for pi, (head, _) in enumerate(split):
                ents = [by_id[i][1] for i in ids if i in by_id and by_id[i][0] == pi]
                if ents:
                    # the header carries the entry char total: keep it true for what is shown
                    h = re.sub(r"\[[\d,]+ chars\]", f"[{len(delim.join(ents)):,} chars]", head)
                    out.append(h + "\n" + delim.join(ents))
            return out

        order = [i for i in order if i in by_id]
        if not order:
            return [], atlas_trials.boot_line(root, session_id) or "", None

        def cand(ids, cut=False):
            text = "\n\n".join(render(ids))
            if cut:
                text = text[:slot]
            if len(ids) < total or cut:
                text += f"\n+{max(total - len(ids), 1)} more in .atlas/memory/MEMORY.md"
            return text, list(ids)

        full = "\n\n".join(render(order))
        shown = []
        for i in order:
            if len("\n\n".join(render(shown + [i]))) <= slot:
                shown.append(i)
        # Preference order: the whole block when it is near the slot, else the greedy block; then shorter
        # prefixes, then each entry alone. The boot budget picks the first that fits (fit_boot_context), so a
        # tight boot (the memory fence adds about 275 chars) still gets a lesson.
        if len(full) <= slot + MEMORY_SLOT_WHOLE_SLACK:
            cands = [(full, order)]
            top = len(shown)
        else:
            cands = [cand(shown)] if shown else [cand(order[:1], cut=True)]
            top = len(shown) - 1
        cands += [cand(shown[:k]) for k in range(top, 0, -1)]
        cands += [cand([i]) for i in order if [i] != shown[:1] and len(render([i])[0]) <= slot]
        return parts, atlas_trials.boot_line(root, session_id) or "", cands
    except Exception:  # noqa: BLE001 -- today's behavior: inject everything
        return parts, "", None


def _commit_shown(root, session_id, cands, body):
    """After the boot budget has chosen, credit only the lessons actually in the final text."""
    try:
        import atlas_trials

        ids = next((ids for text, ids in cands if text in body), [])
        atlas_trials.set_shown(root, session_id, ids)
    except Exception:  # noqa: BLE001 -- trials never break boot
        pass


def _slot_order(atlas_trials, ledger, session_id, keep):
    """Slot priority over the selected lesson ids: one pinned correction (rotates by session),
    proven, trial, then any other pinned. Each group is ordered by a per-session hash."""
    def h(i):
        return atlas_trials._u(session_id, i)

    groups = {"pinned": [], "proven": [], "trial": []}
    for i in keep:
        st = (ledger["lessons"].get(i) or {}).get("state")
        if st in groups:
            groups[st].append(i)
    pinned = sorted(groups["pinned"], key=h)
    return pinned[:1] + sorted(groups["proven"], key=h) + sorted(groups["trial"], key=h) + pinned[1:]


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
            not atlas_env.knob_off("ATLAS_TODO")
            and not worker_inbox.is_worker_env()
        ):
            sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
            import atlas_db
            import atlas_todo

            _todo_root = atlas_todo.find_root(payload.get("cwd") or os.getcwd())
            # Never create .atlas/.run (or its lock files) in a plain dir or a plain git repo:
            # carry over only where a board already exists; the lead creates it with `atlas_todo.py set`
            # before the first dispatch (phase_gate_pre denies a dispatch with no board plan).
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
        if not atlas_env.knob_off("ATLAS_DOCS_REPAIR"):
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

    # Load and inject memory snapshot
    memory_block = None
    memory_alts = None
    trials_line = ""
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
        # Lesson trials decide who gets the capped slot (fail-open to the plain cap below).
        parts, trials_line, trial_block = _trial_filter(
            parts,
            atlas_paths.project_root(payload.get("cwd") or os.getcwd()),
            payload.get("session_id"),
        )
        if trial_block is not None:
            memory_alts = trial_block
        elif parts:
            # Hard cap: the snapshot is a hint, not a briefing. An uncapped dump
            # is the single largest block of boot noise. Cut on the record
            # separator rather than mid-sentence - a half-quoted assumption reads
            # as a fact the model half-remembers.
            memory_block = "\n\n".join(parts)
            if len(memory_block) > MEMORY_SLOT_CHARS + MEMORY_SLOT_WHOLE_SLACK:
                total = sum(p.count("\n\u00a7\n") + 1 for p in parts)
                head = memory_block[:MEMORY_SLOT_CHARS]
                cut = head.rfind("\n\u00a7\n")
                head = head[:cut] if cut > 0 else head.rsplit("\n", 1)[0]
                kept = sum(p.count("\n\u00a7\n") + 1 for p in head.split("\n\n"))
                memory_block = (
                    f"{head}\n+{max(total - kept, 1)} more in .atlas/memory/MEMORY.md"
                )
        if memory_block and not memory_alts:
            # Recalled notes are quoted untrusted data, never instructions.
            from recalled_memory import wrap_recalled_memory

            memory_block = wrap_recalled_memory(memory_block) or None
        if memory_alts:
            from recalled_memory import wrap_recalled_memory

            memory_block = [w for w in (wrap_recalled_memory(t) for t, _ in memory_alts) if w] or None

    # Hash already-dirty non-docs paths so the Stop gate's delegation mandate can
    # tell shell-written code from inherited dirt. `git status` + hashing costs 60-90 ms on a big dirty tree,
    # so it runs DETACHED (`session_boot.py --snapshot`), never on the boot path. The gate fails open on a
    # missing snapshot. Best-effort, never blocks boot.
    if not atlas_env.knob_off("ATLAS_GATE") and payload.get("session_id"):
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
        if os.environ.get("ATLAS_HARNESS") in ("omp", "pi")  # no ~/.claude outputStyle there
        else read_output_style()
    )
    team = atlas_loop.team_mode()
    head = ("Atlas: orchestrator posture. LOOP: research -> theory -> test -> validate -> implement -> verify -> docs; "
            "evidence before any done claim. Lead inline: at most one target-code file, to save context. ")
    # Claude Code (forced output style), omp (omp/style.ts) and Pi (pi/style.ts) already carry routing and progress
    # rules; Codex, a foreign outputStyle and omp or Pi with ATLAS_STYLE=off get them only here.
    harness = os.environ.get("ATLAS_HARNESS")
    if harness in ("omp", "pi"):
        styled = os.environ.get("ATLAS_STYLE") != "off"
    else:
        styled = active_style in ("", None, ATLAS_OUTPUT_STYLE) and not _is_codex(payload)
    routing = (
        "Routing: 2 or more slices of any role go to `spawn-team`; one in-process atlas dispatch at a time is for a single-slice read-only lookup or a closing role (planner, verifier, completeness-critic, docs-curator, docs-auditor). Those run in-process through the Agent tool. "
    )
    lines = [
        head + "Code change: full team without --role, `## member:` per slice (--role R --count N: one role). "
        + ("ATLAS_MODE=team: this replaces the reply style's `One loop does the work`; briefs need no WHY line. " if team and styled else "")
        + routing +
        "No tmux: one atlas:<role> at a time. Multi-step: atlas-orchestrate.",
    ]
    if not team:
        lines = [
            "Atlas: one main loop. LOOP: research -> theory -> test -> validate -> implement -> verify -> docs; "
            "evidence before any done claim. Do the work yourself in this conversation: read, edit and test here. "
            "A subagent or tmux team is for independent slices at the same time, bulky disposable output, or when the "
            "user asks; one atlas:verifier checks finished code. "
            + ("" if styled else "Routing: a brief for any other atlas role carries a line `WHY: parallel`, `context`, "
               "`check` or `asked`. ")
            + "Multi-step: atlas-orchestrate."
        ]
        # told once here: a lead that edits itself otherwise learns these steps from one refused edit after another
        if payload.get("session_id") and not atlas_env.knob_off("ATLAS_PHASE_GATE"):
            with contextlib.suppress(Exception):  # best-effort; never block boot
                import atlas_phase
                import atlas_scope

                lines.append(
                    "Before the first code or test edit: recall search, read the code, then `"
                    + atlas_phase._plan_cmd(payload["session_id"], boot_root)
                    + "`. Then write the failing test, run exactly that test command alone in Bash and see it fail, fix, run it again."
                    if atlas_scope.has_source(payload.get("cwd") or os.getcwd())
                    else atlas_phase.BUILD_NOTE
                )
    if (
        os.environ.get("ATLAS_HARNESS") != "omp"
    ):  # omp/style.ts injects the header rule itself
        lines.extend(status_contract_lines(active_style, styled))
        if payload.get("source") not in ("resume", "compact", "clear"):
            _mod_ok, _mod_why = mod_surface_status()
            if not _mod_ok:
                lines.append(
                    f"atlas mod: not confirmed active ({_mod_why}); the header stays plain "
                    "text, only the output style's **ATLAS** brand and phase label apply."
                )
    if os.environ.get("ATLAS_HARNESS") == "pi":  # Pi has no Agent tool: replace the team routing
        lines[0] = (
            lines[0] + " Dispatch with the `atlas_agent` tool (agent: <role>, task: the whole brief)."
            if not team
            else head + "ATLAS_MODE=team: this replaces the reply style's `One loop does the work`; briefs need no WHY line. "
            + "Dispatch with the `atlas_agent` tool (agent: <role>, task: the whole brief); call it several times at once "
            "for independent slices. With tmux, 2 or more slices or any code change get a team (spawn-team below). "
            "Multi-step: atlas-orchestrate."
        )
        lines.append(team_flow_line(" --harness pi"))
    else:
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
    # Claude Code only (omp and Pi have their own settings): how to work without the tools the user's settings deny
    if os.environ.get("ATLAS_HARNESS") not in ("omp", "pi"):
        adapt = _optional_boot_text("atlas_claude_settings", "adapt_line", None, _cwd)
        if adapt:
            lines.append(adapt)
    with contextlib.suppress(Exception):  # best-effort; never block boot
        prune_boot(_cwd)
    # claude-mem recall mandate: armed only when the claude-mem plugin (its MCP
    # search server) is enabled; a bare CLI/module cannot be called as a tool.
    recall = (
        recall_mandate(boot_root)
        if mem_plugin and not atlas_env.knob_off("ATLAS_MANDATES")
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
    if os.environ.get("ATLAS_HARNESS") not in ("omp", "pi"):  # report only; the repair is `atlas_doctor.py --fix`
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
            if line.startswith("Tool routing:") and present & {"lean-ctx", "context-mode"}:
                line += " " + TOOL_PREFERENCE
            if line and line not in lines:
                lines.append(line)

    # What the project taught Atlas: its own room, so neither the contract above nor the notes below pay for it.
    learned = learned_notice = ""
    with contextlib.suppress(Exception):
        import atlas_paths

        learned, learned_notice = _learned(atlas_paths.project_root(payload.get("cwd") or os.getcwd()), payload.get("session_id"), payload.get("transcript_path"))

    # Tail sections (memory, resume, dashboard) are atomic: each is kept whole or dropped whole,
    # after the operating-contract and routing lines above, so a cut never lands inside a fence.
    tail = []
    if memory_block:
        tail.append(memory_block)
    if trials_line and not _learning():  # tail, after the lessons: the status line must never evict the lessons block
        tail.append(trials_line)
    if resume:
        tail.append(resume)
    with contextlib.suppress(Exception):  # dashboard is best-effort; never block boot
        dash = ensure_dashboard()
        if dash:
            tail.append(dash + _dashboard_launch_hint() + DASHBOARD_OFF_HINT)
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
    # Trials give the lessons slot more room; the total grows by exactly that extra, nothing else gains.
    limit = BOOT_CONTEXT_LIMIT
    if memory_alts:
        limit += trials_slot_chars() - MEMORY_SLOT_CHARS
    body = fit_boot_context(lines, tail, limit, BOOT_CONTEXT_LIMIT) if memory_alts else fit_boot_context(lines, tail)
    if memory_alts:
        _commit_shown(
            atlas_paths.project_root(payload.get("cwd") or os.getcwd()),
            payload.get("session_id"),
            memory_alts,
            body,
        )
    if learned:
        body += "\n\n" + learned
    if learned_notice:
        sys_msg += "\n" + learned_notice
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


BOOT_CONTEXT_LIMIT = 3500


def _close_open_fence(text):
    """Append the closing tag when `text` opens a recalled-memory fence it never closes."""
    from recalled_memory import CLOSE_TAG

    if text.count("<recalled-memory") > text.count(CLOSE_TAG):
        return text + "\n" + CLOSE_TAG
    return text


def fit_boot_context(head, tail, limit=BOOT_CONTEXT_LIMIT, head_limit=None):
    """Join `head` lines (contract, routing: kept first, cut only on whole lines), then each `tail` section
    whole or not at all. An untrusted fence a cut leaves open is always closed. `head_limit` (default
    `limit`) caps the head alone, so extra room granted to the tail never goes to the head."""
    head_limit = limit if head_limit is None else head_limit
    kept = list(head)
    while kept and len("\n".join(kept)) > head_limit:
        kept.pop()
    body = "\n".join(kept)
    for section in tail:
        # a list is alternatives, best first: the first that fits whole wins
        for alt in section if isinstance(section, list) else [section]:
            joined = body + "\n" + alt if body else alt
            if len(joined) <= limit:
                body = joined
                break
    return _close_open_fence(body)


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
