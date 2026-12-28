"""Content drift, cmux, behaviour (telemetry) checks, source checkout and operating contract.

Split out of atlas_doctor.py; behavior unchanged. Names owned by atlas_doctor.py (and any
name tests patch there) are read through `ad` at call time so patches keep working.
"""

import hashlib
import os
import re
import shutil
import subprocess
import sys
import time

import atlas_db
from doctor_entry import ad
from doctor_plugin_checks import check_omp_bridge, check_pi_install, omp_orphan_dirs


DRIFT_GLOBS = (
    ("omp", ".ts"),
    ("hooks", ".py"),
    ("contracts", ".json"),
    ("agents", ".md"),
    ("omp/agents", ".md"),
)


DRIFT_REMEDY = "commit, push, then update the plugin in Claude Code and omp and restart"




def _drift_files(root):
    """{rel: sha256} of the runtime-critical files under root (omp/*.ts minus
    *.test.ts, hooks/*.py minus test_*, contracts/*.json, agents/*.md,
    omp/agents/*.md). Read-only, non-recursive per dir, so a few hundred small
    files at most."""
    out = {}
    for sub, ext in DRIFT_GLOBS:
        d = os.path.join(root, sub)
        try:
            names = sorted(os.listdir(d))
        except OSError:
            continue
        for n in names:
            if not n.endswith(ext) or n.endswith(".test.ts") or n.startswith("test_"):
                continue
            try:
                with open(os.path.join(d, n), "rb") as f:
                    out[f"{sub}/{n}"] = hashlib.sha256(f.read()).hexdigest()
            except OSError:
                continue
    return out




def _source_checkout(plugin_name):
    """plugins/<name> of the git checkout to compare against. Order:
    ATLAS_SOURCE, the checkout this doctor file lives in, then a checkout
    containing the cwd or CLAUDE_PROJECT_DIR (--hook reads no payload cwd, so
    it uses os.getcwd()). Uses atlas_doctor's __file__, never CLAUDE_PLUGIN_ROOT: that env
    points at the installed cache, which is the thing under test. The cwd step
    catches a cache-run doctor whose marketplace clone matches the install but
    not the uncommitted/unpushed source."""

    def checkout(start, need_manifest):
        p = os.path.realpath(start)
        while p != os.path.dirname(p):
            plug = os.path.join(p, "plugins", plugin_name)
            if os.path.exists(os.path.join(p, ".git")):
                if not need_manifest or os.path.isfile(
                    os.path.join(plug, ".claude-plugin", "plugin.json")
                ):
                    return plug
                return None
            p = os.path.dirname(p)
        return None

    cands = [
        os.environ.get("ATLAS_SOURCE"),
        checkout(os.path.dirname(os.path.abspath(ad.__file__)), False),
        checkout(os.getcwd(), True),
        checkout(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd(), True),
    ]
    return next((c for c in cands if c and os.path.isdir(c)), None)




def _reference_root(plugin_name):
    """The tree an installed copy should match: the source checkout when the
    doctor runs from one, else the marketplace clone's copy. None when neither
    exists."""
    src = _source_checkout(plugin_name)
    if src:
        return src
    try:
        for m in ad._load_json(
            os.path.join(ad.PLUGINS_DIR, "known_marketplaces.json")
        ).values():
            ref = os.path.join(m.get("installLocation", ""), "plugins", plugin_name)
            if m.get("installLocation") and os.path.isdir(ref):
                return ref
    except Exception:
        pass
    return None




def check_content_drift(label, install_path, plugin_name, reference=None):
    """(ok, detail): does the installed copy match the reference byte-for-byte
    on the runtime-critical files? Read-only; skips (ok) when either side is
    missing."""
    try:
        ref = reference or _reference_root(plugin_name)
    except Exception:
        ref = None
    if not install_path or not os.path.isdir(install_path):
        return True, f"{label}: install path missing, content check skipped"
    if not ref or not os.path.isdir(ref):
        return True, f"{label}: no reference copy, content check skipped"
    if os.path.realpath(install_path) == os.path.realpath(ref):
        return True, f"{label}: running from the reference tree"
    a, b = _drift_files(install_path), _drift_files(ref)
    diff = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
    if not diff:
        return True, f"{label}: {len(b)} runtime files match the reference"
    return False, (
        f"{label} differs from the reference in {len(diff)} file(s): "
        f"{', '.join(diff[:5])}; {DRIFT_REMEDY}"
    )




CMUX_DEFAULT_BIN = "/Applications/cmux.app/Contents/Resources/bin/cmux"


CMUX_INSTALL = (
    "git clone https://github.com/jasonraz/cmux-browser-mcp && cd cmux-browser-mcp "
    "&& ./install.sh; then register it: claude mcp add cmux-browser --scope user -- "
    "node ~/.claude/mcp-servers/cmux-browser/server.mjs (omp: same command under "
    "mcpServers in ~/.omp/agent/mcp.json). Atlas never installs it."
)




def _cmux_bin():
    """The cmux CLI (CMUX_CLI_PATH like the MCP server, then PATH, then the app
    bundle), or None when this machine has no cmux."""
    for cand in (
        os.environ.get("CMUX_CLI_PATH"),
        shutil.which("cmux"),
        CMUX_DEFAULT_BIN,
    ):
        if cand and os.access(cand, os.X_OK):
            return cand
    return None




def _cmux_active():
    """True when this session runs under cmux (its env hooks are set): only then
    is an unreachable cmux socket or missing cmux-browser MCP a real problem."""
    env = os.environ
    return env.get("TERM_PROGRAM") == "cmux" or any(k.startswith("CMUX_") for k in env)




def check_cmux_socket():
    """(ok, detail): cmux's control socket answers `cmux capabilities`
    (read-only, 3 s). n/a (ok) off macOS or without cmux: it is optional."""
    if sys.platform != "darwin":
        return True, "cmux browser is macOS-only (n/a)"
    binary = ad._cmux_bin()
    if not binary:
        return True, "cmux not installed (n/a)"
    if not _cmux_active():
        return True, "cmux installed but not the active terminal (info)"
    try:
        r = subprocess.run(
            [binary, "capabilities"], capture_output=True, text=True, timeout=3
        )
    except (OSError, subprocess.SubprocessError) as e:
        return False, f"{binary} capabilities failed: {type(e).__name__}"
    if r.returncode != 0:
        return (
            False,
            f"cmux socket not reachable (exit {r.returncode}); is cmux running?",
        )
    return True, f"cmux socket reachable via {binary}"




def check_cmux_browser_mcp(home=None):
    """(ok, detail): is the cmux-browser MCP server registered in
    ~/.omp/agent/mcp.json or ~/.claude.json? Read-only; reports only the file
    path, never the entry (its env/args may hold paths or tokens). n/a (ok)
    when cmux itself is absent."""
    if sys.platform != "darwin" or not ad._cmux_bin():
        return True, "cmux browser not applicable (n/a)"
    if not _cmux_active():
        return True, "cmux not the active terminal (info)"
    home = home or os.path.expanduser("~")
    for path in (
        os.path.join(home, ".omp", "agent", "mcp.json"),
        os.path.join(home, ".claude.json"),
    ):
        try:
            doc = ad._load_json(path)
        except Exception:
            continue
        if not isinstance(doc, dict):
            continue
        scopes = [doc] + [
            p for p in (doc.get("projects") or {}).values() if isinstance(p, dict)
        ]
        if any(
            isinstance(s.get("mcpServers"), dict) and "cmux-browser" in s["mcpServers"]
            for s in scopes
        ):
            return True, f"cmux-browser MCP registered in {path}"
    return False, f"cmux-browser MCP not registered. Install: {CMUX_INSTALL}"




def _ro_conn(path):
    """Read-only sqlite connection that works on a read-only copy too (mode=ro
    needs the -shm; immutable=1 does not), or None."""
    import sqlite3
    from urllib.parse import quote

    for q in ("mode=ro", "immutable=1"):
        try:
            c = sqlite3.connect(f"file:{quote(path)}?{q}", uri=True, timeout=1)
            c.execute("SELECT 1 FROM sqlite_master LIMIT 1")
            return c
        except sqlite3.Error:
            continue
    return None




FAULT_FAIL_24H = 5  # hook faults in 24h at/above which the install is unhealthy


INGEST_STALE_DAYS = 7


RATE_WINDOW_DAYS = 7


INERT_MIN_NATIVE = 20  # executed native grep/glob in armed cwds with 0 denies


_GREP_GLOB = ("Grep", "Glob", "grep", "glob")


_DISPATCH_TOOLS = ("Task", "task", "Agent")




def _armed_cwd(cwd):
    """atlas_scope.gates_armed(cwd) against THIS doctor's DB, not ~/.atlas."""
    import atlas_scope

    old = os.environ.get("ATLAS_DB")
    os.environ["ATLAS_DB"] = atlas_db.db_path()
    try:
        return atlas_scope.gates_armed(cwd)
    finally:
        if old is None:
            os.environ.pop("ATLAS_DB", None)
        else:
            os.environ["ATLAS_DB"] = old




def _deny_capable(cwd):
    """True when the native Grep/Glob deny can fire for sessions in `cwd`: the tripwire's own preconditions
    (hooks/dispatch_tripwire_core._native_tool_policy) are a docs/ dir at the project root, ATLAS_TRIPWIRE_HARD
    not off, the lean-ctx binary on PATH and a lean-ctx MCP server configured for the project. Anywhere else the
    gate only nudges, so a native call there says nothing about whether the gate works. Unreadable: False (not counted:
    a doctor-side error must not inflate the INERT verdict)."""
    if os.environ.get("ATLAS_TRIPWIRE_HARD", "on").lower() == "off":
        return False
    try:
        from pathlib import Path

        hooks = os.path.join(os.path.dirname(os.path.abspath(ad.__file__)), "..", "hooks")
        if hooks not in sys.path:
            sys.path.insert(0, hooks)
        import dispatch_tripwire_core as dt

        root = dt.find_root(Path(cwd))
        if root is None or not (root / "docs").is_dir():
            return False
        return bool(shutil.which("lean-ctx")) and dt._lean_ctx_server_key(root) is not None
    except Exception:  # noqa: BLE001 -- an unprovable cwd is not counted
        return False




def _hook_allowed(cwd, session, tool):
    """True when the hook itself let this session's native call pass because lean-ctx was not loadable then: it
    leaves a native_nudges marker (hooks/dispatch_tripwire_core._native_tool_policy). `_deny_capable` asks about
    today's configuration, so without this a later lean-ctx setup turns old allowed calls into INERT gates."""
    import hashlib
    from pathlib import Path

    import dispatch_tripwire_core as dt  # on sys.path since _deny_capable

    root = dt.find_root(Path(cwd))
    name = f"{hashlib.sha256(str(session).encode()).hexdigest()}-{tool}"
    return root is not None and (root / ".atlas" / ".run" / "native_nudges" / name).exists()


def _live_faults(faults, version):
    import atlas_faults

    return atlas_faults.live_faults(faults, version)




def _dir_creatable(directory):
    """(ok, reason): `directory` exists and is writable, or can be created under its nearest existing
    ancestor. Proven by creating and removing a scratch dir, because os.access lies for root and /proc."""
    import tempfile

    cur = os.path.abspath(directory)
    while not os.path.exists(cur):
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    if not os.path.isdir(cur):
        return False, f"{cur} is not a directory"
    try:
        os.rmdir(tempfile.mkdtemp(dir=cur, prefix=".atlas-doctor-probe-"))
    except OSError as e:
        return False, f"cannot create under {cur}: {e.strerror or e}"
    return True, ""




def behaviour_checks(add, plugin_name, version, now=None):
    """Runtime checks: is enforcement actually live, not merely installed?
    Each is read-only and bounded (one DB open, two indexed-ish scans)."""
    import atlas_faults

    now = now or time.time()
    # B1: swallowed hook crashes (fail-open hooks leave a trace here)
    loaded = atlas_faults.load(now - 86400)
    faults = _live_faults(loaded, atlas_faults._plugin_version())
    n, ignored = len(faults), len(loaded) - len(faults)
    last = faults[-1] if faults else {}
    faults_dir_ok, faults_dir_why = _dir_creatable(os.path.dirname(atlas_faults._path()))
    add(
        "hook-faults",
        n == 0 and faults_dir_ok,
        (f"hook faults cannot be recorded: {faults_dir_why}; " if not faults_dir_ok else "")
        + f"{n} hook fault(s) in 24h"
        + (f"; last {last.get('hook')}: {last.get('error', '')[:80]}" if n else "")
        + (
            f" ({ignored} ignored: formatter skips, breaker bypasses or other installs)"
            if ignored
            else ""
        ),
        severity="fail" if n >= FAULT_FAIL_24H or not faults_dir_ok else "warn",
    )
    # B2: env kill switches / scope make the gates inert
    off = [
        f"{k}=off"
        for k in ("ATLAS_GATES", "ATLAS_MANDATES")
        if os.environ.get(k, "").strip().lower() == "off"
        # omp/hook-bridge.ts sets ATLAS_MANDATES=off for every bridged hook by design
        # (omp's own extension enforces natively); it is not a user disarm there.
        and not (k == "ATLAS_MANDATES" and ad._harness() == "omp")
    ]
    if off:
        add("gates-armed", False, "enforcement disabled by env: " + ", ".join(off))
    else:
        armed = _armed_cwd(os.getcwd())
        add(
            "gates-armed",
            armed,
            "gates armed in " + os.getcwd()
            if armed
            else f"gates not armed in {os.getcwd()} (scratch dir or no project marker)",
            severity="warn",
        )
    # B3: omp bridge
    ok, detail, sev = check_omp_bridge(plugin_name, version)
    add("omp-bridge", ok, detail, severity=sev)
    ok, detail, sev = check_pi_install(plugin_name, version)
    add("pi-install", ok, detail, severity=sev)
    orphans = omp_orphan_dirs(plugin_name)
    add(
        "omp-orphan-cache",
        not orphans,
        f"{len(orphans)} orphaned omp cache dir(s) the omp registry does not use: "
        f"{[os.path.basename(p) for p in orphans]}; --fix quarantines them"
        if orphans
        else "no orphaned omp cache dirs",
        severity="warn",
    )
    # B3b: omp copy matches the reference in content, not only version
    try:
        omp_reg = os.path.join(ad._omp_plugins_dir(), "installed_plugins.json")
        _, oreg = ad.find_registration(ad._load_json(omp_reg), plugin_name)
        if oreg:
            dok, ddetail = check_content_drift(
                "omp", oreg.get("installPath", ""), plugin_name
            )
            add("omp-content", dok, ddetail, severity="warn")
    except Exception:  # no/unreadable omp registry: nothing to compare
        pass
    # B4/B5/B6: the DB the hooks write to
    path = atlas_db.db_path()
    if not os.path.isfile(path):
        dir_ok, dir_why = _dir_creatable(os.path.dirname(path))
        add(
            "db-writable",
            dir_ok,
            f"no atlas.db yet at {path}" if dir_ok else f"no atlas.db at {path} and it cannot be created: {dir_why}",
        )
        return
    writable = os.access(path, os.W_OK) and os.access(os.path.dirname(path), os.W_OK)
    add(
        "db-writable",
        writable,
        f"{path} writable" if writable else f"{path} (or its dir) is not writable",
    )
    conn = _ro_conn(path)
    if conn is None:
        add("db-recent-writes", False, f"cannot open {path} read-only")
        return
    try:
        last_ingest = conn.execute(
            "SELECT MAX(last_ingest_at) FROM session_logs"
        ).fetchone()[0]
        age = (now - last_ingest) / 86400 if last_ingest else None
        add(
            "db-recent-writes",
            age is not None and age <= INGEST_STALE_DAYS,
            "no ingest ever recorded"
            if age is None
            else f"last ingest {age:.1f}d ago (limit {INGEST_STALE_DAYS}d)",
            severity="warn",
        )
        since = now - RATE_WINDOW_DAYS * 86400
        rows = conn.execute(
            "SELECT s.cwd, t.session_id, t.tool_name, SUM(COALESCE(t.denied,0)=0), SUM(COALESCE(t.denied,0)=1) "
            "FROM tool_calls t JOIN session_logs s ON s.session_id=t.session_id "
            "WHERE t.ts>? AND COALESCE(t.is_sidechain,0)=0 AND t.tool_name IN (?,?,?,?) "
            "GROUP BY s.cwd, t.session_id, t.tool_name",
            (since, *_GREP_GLOB),
        ).fetchall()
        ran = denied = 0
        capable = {c: bool(c and _armed_cwd(c) and _deny_capable(c)) for c in {row[0] for row in rows}}
        for cwd, sid, tool, r, d in rows:
            if capable[cwd]:
                ran += 0 if _hook_allowed(cwd, sid, tool) else r or 0
                denied += d or 0
        disp = conn.execute(
            "SELECT COUNT(*), SUM(COALESCE(denied,0)) FROM tool_calls "
            "WHERE ts>? AND tool_name IN (?,?,?)",
            (since, *_DISPATCH_TOOLS),
        ).fetchone()
    except Exception as e:  # old/partial schema: report, never crash the doctor
        add("enforcement-rates", False, f"cannot read deny rates: {e}", severity="warn")
        return
    finally:
        conn.close()
    total = ran + denied
    inert = ran >= INERT_MIN_NATIVE and denied == 0
    add(
        "enforcement-rates",
        not inert,
        f"{RATE_WINDOW_DAYS}d armed projects where the deny can fire (docs/, lean-ctx): native grep/glob {ran} ran, "
        f"{denied} denied ({(denied / total if total else 0):.0%})"
        + (" -- gates are INERT" if inert else "")
        + f"; dispatch calls {disp[0]}, denied {disp[1] or 0}",
    )




def check_source_checkout_stale(installed_ver, cwd=None):
    """Class A: cwd is inside an atlas marketplace SOURCE checkout whose plugin
    version is lower than the installed one, so edits here never reach users.
    Read-only; --fix never acts on it. Returns (ok, detail)."""
    d = os.path.abspath(cwd or os.getcwd())
    while True:
        mkt = os.path.join(d, ".claude-plugin", "marketplace.json")
        if os.path.isfile(mkt):
            break
        if os.path.dirname(d) == d:
            return True, "cwd is not a marketplace source checkout"
        d = os.path.dirname(d)
    try:
        listed = [p.get("name") for p in ad._load_json(mkt).get("plugins", [])]
        src_ver = ad._load_json(os.path.join(d, "plugins", "atlas", ".claude-plugin", "plugin.json"))["version"]
    except Exception:  # not an atlas source tree (or unreadable): nothing to prove
        return True, "cwd is not an atlas source checkout"
    if "atlas" not in listed:
        return True, "marketplace does not list atlas"
    if ad.ver_tuple(src_ver) >= ad.ver_tuple(installed_ver):
        return True, f"source {src_ver} >= installed {installed_ver}"
    return False, (
        f"{d} has atlas {src_ver} but installed is {installed_ver}; base work on the remote "
        "default branch (git fetch && git rebase origin/<default>), edits here do not reach installed users"
    )




def _source_checkout_check(add, installed_ver):
    ok, detail = ad.check_source_checkout_stale(installed_ver)
    add("source-checkout-stale", ok, detail, severity="warn")




def check_operating_contract(plugin_root):
    """Class D: the mod falls back to an empty contract (no stepper, no header
    pill) when contracts/operating-contract.json is unusable. Returns (ok, detail)."""
    path = os.path.join(plugin_root, "contracts", "operating-contract.json")
    fix = "update or reinstall the plugin (/plugin update atlas)"
    try:
        c = ad._load_json(path)
        pat = c.get("headerFirstLinePattern")
        if not (isinstance(pat, str) and pat):
            return False, f"{path} has no headerFirstLinePattern; {fix}"
        re.compile(pat)
        if not (isinstance(c.get("phases"), list) and c["phases"]):
            return False, f"{path} has empty phases; {fix}"
    except Exception as e:
        return False, f"{path} unusable ({e}); {fix}"
    return True, f"{len(c['phases'])} phases, header pattern compiles"
