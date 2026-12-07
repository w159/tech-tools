#!/usr/bin/env python3
"""atlas-setup: detect and repair the plugin-rollback failure mode.

Root cause this guards against (2026-07-01 incident): the tech-tools
marketplace entry in known_marketplaces.json pointed at a stale fork with
autoUpdate on, so every marketplace update silently rolled atlas back to
1.0.1 and the whole subagent/hook engine vanished.

Checks (CHECK), optionally repairs (--fix = SET), then re-checks (VERIFY).
Exit 0: healthy or remediated. Exit 1: problems remain. Exit 2: internal error.
--hook mode always exits 0 and prints a loud warning only when broken, so it
is safe to wire into SessionStart.
"""

import json
import os
import sys
import time
import atlas_env

# The hook entry (--hook) overlays saved knobs onto the environment; importers must not.
if __name__ == "__main__":
    atlas_env.apply_store_env()

# --- environment (overridable so tests never touch the real install) ---
# Claude Code keeps every ~/.claude path under CLAUDE_CONFIG_DIR when it is set
# (https://code.claude.com/docs/en/claude-directory.md), installed_plugins.json included.
PLUGINS_DIR = os.environ.get("ATLAS_PLUGINS_DIR") or os.path.join(
    os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "plugins"
)
# Same resolution as atlas_db.atlas_home(), inlined so the SessionStart stamp
# fast path below can run before atlas_db (sqlite3, ~45 ms) is imported.
STATE_PATH = os.environ.get("ATLAS_DOCTOR_STATE") or os.path.join(
    os.environ.get("ATLAS_HOME") or os.path.join(os.path.expanduser("~"), ".atlas"),
    "doctor-state.json",
)

# --hook runs on every SessionStart. A healthy verdict is reused for this many
# minutes per (plugin install, project) so back-to-back sessions skip the full
# check; an unhealthy verdict is never reused, so its warning repeats. 0 disables.
HOOK_TTL_MIN_DEFAULT = 30
# True only inside the --hook run: the WARN-only TypeSafe scoring-error query is
# invisible there (hook output lists failing non-warn checks only) but costs
# ~35ms of imports, so it is skipped. The explicit CLI keeps it.
HOOK_MODE = False


def _hook_stamp_path():
    # Derived per call: tests (and ATLAS_DOCTOR_STATE) re-point STATE_PATH at runtime.
    return os.path.join(os.path.dirname(STATE_PATH), "doctor-hook-stamp.json")


def _hook_stamp_key(plugin):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    project = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    return "|".join((plugin, root, project))


def _hook_stamp_fresh(plugin):
    """True when the last --hook run for this key was healthy and recent."""
    try:
        ttl = float(os.environ.get("ATLAS_DOCTOR_HOOK_TTL_MIN", HOOK_TTL_MIN_DEFAULT))
        if ttl <= 0:
            return False
        with open(_hook_stamp_path()) as f:
            entry = json.load(f).get(_hook_stamp_key(plugin)) or {}
        age = time.time() - float(entry.get("t", 0))
        return entry.get("ok") is True and 0 <= age < ttl * 60
    except (OSError, ValueError, TypeError, AttributeError):
        return False


# The SessionStart binding is exactly `atlas_doctor.py --hook`; a fresh healthy
# stamp means main() would return 0 right away, so skip the heavy imports too.
# Any other argv takes the normal path through main().
if __name__ == "__main__" and sys.argv[1:] == ["--hook"] and _hook_stamp_fresh("atlas"):
    sys.exit(0)

import argparse  # noqa: E402 -- after the stamp fast path on purpose
import ast  # noqa: E402
import hashlib  # noqa: E402
import re  # noqa: E402
import shlex  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
from datetime import datetime, timezone  # noqa: E402

import atlas_db  # noqa: E402
import atlas_harness  # noqa: E402
import atlas_paths  # noqa: E402
import doctor_layout  # noqa: E402


def _hook_stamp_write(plugin, ok, warned_sig=None, warned_t=None):
    try:
        try:
            with open(_hook_stamp_path()) as f:
                stamps = json.load(f)
            if not isinstance(stamps, dict):
                stamps = {}
        except (OSError, ValueError):
            stamps = {}
        entry = {"t": time.time(), "ok": bool(ok)}
        if warned_sig:
            entry.update(warned_sig=warned_sig, warned_t=warned_t or entry["t"])
        stamps[_hook_stamp_key(plugin)] = entry
        # keep the file bounded: newest 50 keys
        keep = sorted(stamps, key=lambda k: stamps[k].get("t", 0))[-50:]
        _save_json(_hook_stamp_path(), {k: stamps[k] for k in keep})
    except (OSError, ValueError, TypeError, AttributeError):
        pass  # the stamp is an optimization; losing it only costs one full check


def _hook_warn_due(plugin, sig):
    """(due, previous warned_t). A failure already warned about within a day is not repeated;
    a different failure, or the same one a day later, warns again."""
    try:
        with open(_hook_stamp_path()) as f:
            entry = json.load(f).get(_hook_stamp_key(plugin)) or {}
        warned_t = float(entry.get("warned_t", 0))
        if entry.get("warned_sig") == sig and 0 <= time.time() - warned_t < 86400:
            return False, warned_t
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return True, None


# --- maintenance caps (keep the plugin's own footprint bounded across runs) ---
# Per-run trash dirs (apply_fixes quarantines stale assets into one) grow
# forever without a cap; keep the N newest and prune the rest.
TRASH_PREFIX = ".trash-atlas-setup-"
TRASH_KEEP = 5
# atlas.db telemetry tables trimmed oldest-first when a row grows past the cap.
# metrics PK is run_id; every other listed table has an id PK used for ordering.
# `facets` and `findings` are deliberately NOT listed here -- they are atlas's
# long memory (per-session chronicle, cross-session findings ledger), not
# per-event telemetry, so they stay uncapped.
TELEMETRY_TABLES = (
    "runs",
    "events",
    "dispatches",
    "metrics",
    "improvements",
    "signals",
    "friction_events",
)
TELEMETRY_ROW_CAP = 5000


def _load_json(path):
    with open(path) as f:
        return json.load(f)


def _save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def _git(args, cwd):
    return subprocess.run(
        ["git"] + args, cwd=cwd, capture_output=True, text=True, timeout=60
    )


# The repo was renamed w159/atlas -> w159/tech-tools (2026-07-29). GitHub
# redirects the old URL, so a marketplace/clone still pointing at it is not
# broken - accept it too rather than raising a false alarm on unmigrated installs.
LEGACY_REPO_ALIAS = "w159/atlas"


def norm_repo(url):
    """Compare repo URLs by owner/name only (scheme and .git suffix vary)."""
    if not url:
        return ""
    url = url.strip().rstrip("/")
    url = re.sub(r"\.git$", "", url)
    m = re.search(r"(?:github\.com[:/])([^/]+/[^/]+)$", url)
    return (m.group(1) if m else url).lower()


def ver_tuple(v):
    parts = re.findall(r"\d+", str(v))
    return tuple(int(p) for p in parts[:3]) or (0,)


def self_manifest():
    """Manifest of the plugin this script ships inside of."""
    own = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = os.environ.get("CLAUDE_PLUGIN_ROOT")
    if env:
        try:
            manifest = _load_json(os.path.join(env, ".claude-plugin", "plugin.json"))
        except (
            OSError,
            ValueError,
        ):  # stale root from a long-lived process (removed version dir)
            manifest = {}
        # CLAUDE_PLUGIN_ROOT leaks into shells spawned by whichever plugin's hook ran
        # (context-mode's, seen live): trust it only when it names this plugin.
        if manifest.get("name") == "atlas":
            return env, manifest
    return own, _load_json(os.path.join(own, ".claude-plugin", "plugin.json"))


def _harness():
    """Harness running this doctor. Inside Claude Code a stray CODEX_*/OMP_* env var
    must not reclassify it, so CLAUDECODE wins unless ATLAS_HARNESS names one."""
    if os.environ.get("ATLAS_HARNESS") in atlas_harness.HARNESSES:
        return os.environ["ATLAS_HARNESS"]
    if "CLAUDECODE" in os.environ:
        return "claude"
    return atlas_harness.detect_harness()


def _on_codex(root):
    codex_home = os.environ.get("CODEX_HOME") or os.path.join(
        os.path.expanduser("~"), ".codex"
    )
    cache = os.path.realpath(os.path.join(codex_home, "plugins", "cache")) + os.sep
    if root.startswith(cache):
        return True
    return _harness() == "codex"


def detect_load_source(plugin_name="atlas"):
    """How this plugin was loaded when it has no installed_plugins.json entry.

    Returns ("codex", root) on Codex, which has no Claude plugin registry
    (root under <CODEX_HOME>/plugins/cache, or the harness detected as codex
    while not inside Claude Code), ("synced", root) for a claude.ai synced plugin
    (<plugins>/synced/<id>/<name> with a sibling <name>.meta.json), or
    ("plugin-dir", root) for a --plugin-dir load of a marketplace source
    checkout (<repo>/plugins/<name>); else
    (None, root). Root comes from self_manifest(), never guessed paths."""
    root = os.path.realpath(self_manifest()[0])
    parent = os.path.dirname(root)
    if _on_codex(root):
        return "codex", root
    if os.path.basename(os.path.dirname(parent)) == "synced" and os.path.exists(
        os.path.join(parent, f"{plugin_name}.meta.json")
    ):
        return "synced", root
    # --plugin-dir at a marketplace source checkout: <repo>/plugins/<name>
    # with <repo>/.claude-plugin/marketplace.json. Never the consumer cache.
    repo = os.path.dirname(parent)
    if os.path.basename(parent) == "plugins" and os.path.exists(
        os.path.join(repo, ".claude-plugin", "marketplace.json")
    ):
        return "plugin-dir", root
    # --plugin-dir at any other path: Claude Code exports CLAUDE_PLUGIN_ROOT, and a root outside the
    # plugins cache/marketplace dirs is not an installed copy, so it has no installed_plugins.json entry.
    if os.environ.get("CLAUDE_PLUGIN_ROOT") and not any(
        _path_under(root, os.path.join(PLUGINS_DIR, sub)) for sub in ("cache", "marketplaces")
    ):
        return "plugin-dir", root
    return None, root


def _path_under(path, base):
    base = os.path.realpath(base)
    path = os.path.realpath(path)
    return path == base or path.startswith(base.rstrip(os.sep) + os.sep)


def find_registration(installed, plugin_name):
    for key, entries in installed.get("plugins", {}).items():
        if key.split("@")[0] == plugin_name and entries:
            return key, entries[0]
    return None, None


def marketplace_plugin_version(clone_dir, plugin_name):
    mf = os.path.join(
        clone_dir, "plugins", plugin_name, ".claude-plugin", "plugin.json"
    )
    return _load_json(mf)["version"] if os.path.exists(mf) else None


# --- clone-fresh: is the marketplace clone behind GitHub? (read-only, never mutates the clone) ---
UPDATE_NET_TIMEOUT = 5  # seconds, per network call


def _ls_remote_head(url, timeout=UPDATE_NET_TIMEOUT):
    """Remote default-branch sha via `git ls-remote <url> HEAD`, or None when unreachable."""
    try:
        r = subprocess.run(
            ["git", "ls-remote", url, "HEAD"],
            capture_output=True,
            text=True,
            timeout=timeout,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
    except (OSError, subprocess.SubprocessError):
        return None
    words = r.stdout.split() if r.returncode == 0 else []
    return words[0] if words and re.fullmatch(r"[0-9a-f]{40,64}", words[0]) else None


def _published_plugin_version(repo, plugin_name, timeout=UPDATE_NET_TIMEOUT):
    """Version GitHub offers for the plugin, or None.

    One GET of the raw plugin.json. The alternative, `git fetch --depth=1` into a
    temp ref, writes objects into the user's clone, which a read-only check must
    not do; `git ls-remote` only yields a sha, never file contents. raw.githubusercontent
    needs no auth for the public repo and is a single small request."""
    import urllib.request

    url = (
        f"https://raw.githubusercontent.com/{repo}/HEAD/plugins/{plugin_name}"
        "/.claude-plugin/plugin.json"
    )
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:  # noqa: S310 -- fixed https host
            return str(json.loads(resp.read(65536))["version"])
    except Exception:  # offline, 404, bad JSON: version stays unknown
        return None


def auto_update_disabled_by_env():
    """Claude Code turns the whole auto-update pass off for these variables unless
    FORCE_AUTOUPDATE_PLUGINS is set (plugins/loading.md, "When auto-update runs")."""
    if os.environ.get("FORCE_AUTOUPDATE_PLUGINS"):
        return False
    return any(
        os.environ.get(v)
        for v in (
            "DISABLE_UPDATES",
            "DISABLE_AUTOUPDATER",
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC",
        )
    )


def auto_update_enabled(mkt_name, mkt):
    """Mirror Claude Code's precedence (plugins/loading.md, "When auto-update runs"):
    an extraKnownMarketplaces autoUpdate in settings (local > project > user), then
    known_marketplaces.json, else off (the default for every non-Anthropic marketplace)."""
    project = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    found = None
    for path in (  # lowest precedence first; a later bool wins
        os.path.join(os.path.dirname(PLUGINS_DIR), "settings.json"),
        os.path.join(project, ".claude", "settings.json"),
        os.path.join(project, ".claude", "settings.local.json"),
    ):
        try:
            val = _load_json(path)["extraKnownMarketplaces"][mkt_name]["autoUpdate"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if isinstance(val, bool):
            found = val
    return found if found is not None else mkt.get("autoUpdate") is True


def update_probe(clone, plugin_name):
    """Compare the clone HEAD with the remote default branch. Never raises, never writes.

    Returns {"state": "skipped"|"offline"|"fresh"|"stale", "local", "remote", "published", "repo"}."""
    out = {"state": "skipped", "local": None, "remote": None, "published": None, "repo": ""}
    try:
        if not clone or not os.path.isdir(os.path.join(clone, ".git")):
            return out
        url = _git(["remote", "get-url", "origin"], clone).stdout.strip()
        local = _git(["rev-parse", "HEAD"], clone).stdout.strip()
        if not url or not local:
            return out
        out["local"] = local
        out["repo"] = norm_repo(url) if re.match(r"^(?:[a-z+]+://)?(?:[^@/]+@)?github\.com[:/]", url, re.I) else ""
        out["remote"] = _ls_remote_head(url)
        if not out["remote"]:
            out["state"] = "offline"
            return out
        out["state"] = "fresh" if out["remote"] == local else "stale"
        if out["state"] == "stale" and out["repo"]:
            out["published"] = _published_plugin_version(out["repo"], plugin_name)
    except Exception:  # the check must never crash the doctor or a hook chain
        out["state"] = "skipped"
    return out


def fix_command():
    """The runnable --fix command: absolute, shell-quoted script path."""
    return doctor_layout._fix_command()  # one builder, so every hook line names the same path


# Failures apply_fixes cannot repair: they need an update or a reinstall.
_NOT_FIXABLE = frozenset(
    {"self-manifest", "config-readable", "registered", "hooks-wired", "operating-contract", "output-style"}
)
_NEEDS_CLONE = frozenset({"clone-remote", "version-sync", "clone-fresh", "rollback", "install-path"})


def recommended_remedy(failed, ctx, plugin_name="atlas"):
    """'Run: <command>' for the failures --fix can repair, else the real remedy (the update command)."""
    clone = (ctx or {}).get("clone")
    has_clone = bool(clone and os.path.isdir(os.path.join(clone, ".git")))
    ids = {r["check"] for r in failed}
    unfixable = ids & _NOT_FIXABLE
    if not has_clone:
        unfixable |= ids & _NEEDS_CLONE
    fixable = ids - unfixable
    mkt = (ctx or {}).get("mkt_name")
    update = (
        update_commands(mkt, plugin_name).replace(", then restart Claude Code", "")
        if mkt
        else f"/plugin update {plugin_name}"
    )
    if fixable and unfixable:
        return f"Run: {fix_command()} (repairs {', '.join(sorted(fixable))}); for {', '.join(sorted(unfixable))} run: {update}"
    if fixable:
        return f"Run: {fix_command()}"
    return f"--fix cannot repair this; run: {update}"


def update_commands(mkt_name, plugin_name):
    return (
        f"claude plugin marketplace update {mkt_name} && "
        f"claude plugin update {plugin_name}@{mkt_name}, then restart Claude Code"
    )


def check_clone_fresh(clone, mkt_name, mkt, plugin_name, installed_ver):
    """C3b: returns (ok, detail, severity). `claude plugin update` reads the LOCAL clone's
    catalog, so a clone that fell behind GitHub reads as "already at the latest version"."""
    src = mkt.get("source", {}) if isinstance(mkt, dict) else {}
    if src.get("source") == "directory":
        return True, "skipped: directory-sourced marketplace", "warn"
    if HOOK_MODE:  # SessionStart must stay network-free; the boot notice covers this case
        return True, "skipped: hook mode (no network at session start)", "warn"
    auto = auto_update_enabled(mkt_name, mkt)
    probe = update_probe(clone, plugin_name)
    if probe["state"] == "skipped":
        return True, "skipped: marketplace clone is not a git checkout", "warn"
    if probe["state"] == "offline":
        return True, "skipped: offline", "warn"
    env_off = auto_update_disabled_by_env()
    auto_txt = (
        "auto-update disabled by environment"
        if env_off
        else ("auto-update on" if auto else "auto-update off")
    )
    if probe["state"] == "fresh":
        return True, f"clone at {probe['local'][:7]} matches origin; {auto_txt}", "warn"
    pub = probe["published"]
    pub_txt = f"published {pub}" if pub else "published version unknown"
    detail = (
        f"marketplace clone {probe['local'][:7]} is behind origin {probe['remote'][:7]} "
        f"(installed {installed_ver}, {pub_txt}); {auto_txt}. "
        f"Run: {update_commands(mkt_name, plugin_name)}"
    )
    if not auto and not env_off:
        detail += (
            f". To stop doing this by hand: /plugin > Marketplaces > {mkt_name} > Enable auto-update"
        )
    return False, detail, "warn"


def update_result_path():
    return os.path.join(
        os.environ.get("ATLAS_HOME") or os.path.join(os.path.expanduser("~"), ".atlas"),
        "update-check.json",
    )


def run_update_check(plugin_name="atlas"):
    """Detached probe started by session_boot (<= once per 24 h). Writes update-check.json
    for a later boot to read; offline or unknown leaves the previous result untouched."""
    if os.environ.get("ATLAS_UPDATE_CHECK", "").lower() == "off":
        return 0
    try:
        try:
            installed = _load_json(os.path.join(PLUGINS_DIR, "installed_plugins.json"))
            markets = _load_json(os.path.join(PLUGINS_DIR, "known_marketplaces.json"))
        except (OSError, ValueError):
            return 0  # no registry yet (or a corrupt one): nothing to compare, and not a fault
        key, reg = find_registration(installed, plugin_name)
        if not reg or not key:
            return 0
        mkt_name = key.split("@", 1)[1]
        mkt = markets.get(mkt_name, {})
        if mkt.get("source", {}).get("source") == "directory":
            return 0
        clone = mkt.get("installLocation", "")
        probe = update_probe(clone, plugin_name)
        if probe["state"] == "fresh":
            published = marketplace_plugin_version(clone, plugin_name)
        elif probe["state"] == "stale":
            published = probe["published"]
        else:
            return 0
        if not published:
            return 0
        result = {
            "checked_at": time.time(),
            "plugin": plugin_name,
            "marketplace": mkt_name,
            "installed": reg["version"],
            "published": published,
        }
        path = update_result_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "w") as f:
            json.dump(result, f)
        os.replace(tmp, path)
    except Exception as e:  # background best-effort; leave a trace, never crash
        import atlas_faults

        atlas_faults.record("atlas_doctor", e)
    return 0


# --- checks: each appends (check_id, ok, detail) ---


# Renamed/deprecated asset names that must not shadow the live set anywhere.
# Plugin-era renames (left) and pre-plugin ancestors (right) both linger as
# ghost slash-commands/agents when a stale copy survives an upgrade.
DEPRECATED_SKILLS = {
    "atlas-connectors",
    "atlas-operating-contract",
    "atlas-self-improving",
    "atlas-uxt-swarm",
    "orchestrate",
    "uxt-swarm",
    "self-improving",
    "connector-ops",
}
DEPRECATED_AGENTS = {
    "orc-completeness-critic",
    "orc-db-prober",
    "orc-docs-auditor",
    "orc-docs-curator",
    "orc-explorer",
    "orc-implementer",
    "orc-planner",
    "orc-ui-runtime-tester",
    "orc-verifier",
}


def count_assets(ip):
    """Count only real assets: .md files for commands/agents, dirs holding a
    SKILL.md for skills - so .DS_Store or stray files never skew the count."""
    counts = {}
    for d in ("commands", "agents"):
        p = os.path.join(ip, d)
        counts[d] = (
            len([f for f in os.listdir(p) if f.endswith(".md")])
            if os.path.isdir(p)
            else 0
        )
    sp = os.path.join(ip, "skills")
    counts["skills"] = (
        len(
            [
                s
                for s in os.listdir(sp)
                if os.path.isfile(os.path.join(sp, s, "SKILL.md"))
            ]
        )
        if os.path.isdir(sp)
        else 0
    )
    return counts


def check_codex_wiring(ip):
    """Confirm the Codex compatibility manifest exposes Atlas skills and hooks."""
    path = os.path.join(ip, ".codex-plugin", "plugin.json")
    if not os.path.isfile(path):
        return False, ".codex-plugin/plugin.json absent"
    try:
        manifest = _load_json(path)
        claude = _load_json(os.path.join(ip, ".claude-plugin", "plugin.json"))
    except (OSError, ValueError) as exc:
        return False, f"Codex manifest unreadable: {exc}"
    problems = []
    if manifest.get("name") != "atlas":
        problems.append("name must be atlas")
    if manifest.get("version") != claude.get("version"):
        problems.append("version differs from .claude-plugin/plugin.json")
    if manifest.get("skills") != "./skills/":
        problems.append("skills must be ./skills/")
    if manifest.get("hooks") not in ("./hooks/hooks.codex.json", "./hooks/hooks.json"):
        problems.append("hooks must be ./hooks/hooks.codex.json or ./hooks/hooks.json")
    return (False, "; ".join(problems)) if problems else (True, "skills and hooks exposed to Codex")


def find_stale_assets(ip, clone, plugin_name, user_skills=None, user_agents=None):
    """Locate deprecated/renamed skill dirs and agent files that still exist.

    Scans the installed copy, the marketplace clone's plugin dir, and the
    user-level ~/.claude/skills and ~/.claude/agents dirs (symlinks resolved).
    Returns absolute paths; the fixer quarantines them (reversible move)."""
    stale = []
    plugin_roots = [ip]
    if clone:
        plugin_roots.append(os.path.join(clone, "plugins", plugin_name))
    for root in plugin_roots:
        sk = os.path.join(root or "", "skills")
        if os.path.isdir(sk):
            for name in sorted(os.listdir(sk)):
                if name.split(".backup-")[0] in DEPRECATED_SKILLS:
                    stale.append(os.path.join(sk, name))
    # Derive user-level dirs as siblings of PLUGINS_DIR (~/.claude/plugins ->
    # ~/.claude/{skills,agents}) so tests that patch PLUGINS_DIR stay sandboxed.
    claude_home = os.path.dirname(os.path.realpath(PLUGINS_DIR))
    user_skills = user_skills or os.path.join(claude_home, "skills")
    if os.path.isdir(user_skills):
        for name in sorted(os.listdir(user_skills)):
            if name.split(".backup-")[0] in DEPRECATED_SKILLS:
                stale.append(os.path.join(user_skills, name))
    user_agents = user_agents or os.path.join(claude_home, "agents")
    if os.path.isdir(user_agents):
        for name in sorted(os.listdir(user_agents)):
            if name.split(".", 1)[0] in DEPRECATED_AGENTS:
                stale.append(os.path.join(user_agents, name))
    return stale


def _matcher_covers(matcher, tool):
    """hooks.json matcher semantics: empty or * matches every tool, else fullmatch."""
    if matcher in (None, "", "*"):
        return True
    try:
        return re.fullmatch(matcher, tool) is not None
    except re.error:
        return False


def _dispatcher_tripwire_matcher(ip, event):
    """The matcher event_dispatch.BINDINGS gives dispatch_tripwire for `event`.

    Parsed from the dispatcher source (no import, so no hook side effects).
    Returns None when the file or the binding is absent or unparseable.
    """
    try:
        with open(os.path.join(ip, "hooks", "event_dispatch.py"), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "BINDINGS" for t in node.targets
            ):
                bindings = ast.literal_eval(node.value)
                for name, matcher, _slice in bindings.get(event, ()):
                    if name == "dispatch_tripwire":
                        return matcher
    except (OSError, SyntaxError, ValueError):
        pass
    return None


def check_orchestration_wiring(ip):
    """Verify the wiring that makes subagent discipline actually engage:
    the tripwire must see Skill/Agent/Task events and auto-set the
    orchestration marker - otherwise the gates silently never fire."""
    problems = []
    hooks_file = os.path.join(ip, "hooks", "hooks.json")
    try:
        blob = _load_json(hooks_file)
        direct = ""
        dispatched = []  # (outer matcher, tripwire's inner matcher) pairs
        for grp in blob.get("hooks", {}).get("PostToolUse", []):
            text = json.dumps(grp)
            if "dispatch_tripwire.py" in text:
                direct = grp.get("matcher", "")
            if "event_dispatch.py" in text:
                inner = _dispatcher_tripwire_matcher(ip, "PostToolUse")
                if inner is not None:
                    dispatched.append((grp.get("matcher", ""), inner))
        for tool in ("Agent", "Task", "Skill"):
            if tool in direct:
                continue
            if any(
                _matcher_covers(outer, tool) and _matcher_covers(inner, tool)
                for outer, inner in dispatched
            ):
                continue
            problems.append(f"PostToolUse matcher missing {tool}")
    except Exception as e:
        problems.append(f"hooks.json unreadable: {e}")
    tripwire = os.path.join(ip, "hooks", "dispatch_tripwire.py")
    try:
        # Since 12.4.1 the tripwire is a shim; the markers live in the core
        # module, which older installs lack. Scan whichever exist.
        src = ""
        scanned = []
        for path in (tripwire, os.path.join(ip, "hooks", "dispatch_tripwire_core.py")):
            if path == tripwire or os.path.exists(path):
                scanned.append(os.path.basename(path))
                with open(path, encoding="utf-8") as f:
                    src += f.read() + "\n"
        # Name the file that holds the logic (core when present), not the shim.
        where = scanned[-1]
        if "ORCH_SKILLS" not in src:
            problems.append(f"{where} lacks ORCH_SKILLS auto-marking")
        if "mark_orchestrating" not in src:
            problems.append(f"{where} never calls mark_orchestrating")
    except Exception as e:
        problems.append(f"dispatch_tripwire.py unreadable: {e}")
    return problems


ATLAS_OUTPUT_STYLE = "Atlas Orchestrator"


def check_output_style(settings_path=None):
    """Flag an explicit user outputStyle that may compete with the plugin style.

    Returns (ok, detail). ok True when unset or set to Atlas Orchestrator. Current
    Claude Code docs say force-for-plugin overrides the user setting, but 5.25.0
    observed ATLAS | headers vanishing under an explicit style, so a different
    value is still reported as a risk rather than a confirmed break.
    """
    path = settings_path or os.path.join(
        os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude"),
        "settings.json",
    )
    try:
        data = _load_json(path) if os.path.isfile(path) else {}
    except Exception as e:
        # the user's style is unknown: that is not a pass (boot still injects the header contract)
        return (
            False,
            f"settings unreadable ({e}); cannot tell whether an outputStyle overrides Atlas's; "
            "boot still injects the header contract",
        )
    style = ""
    if isinstance(data, dict):
        style = data.get("outputStyle") or ""
        if not isinstance(style, str):
            style = ""
    style = style.strip()
    if not style:
        return True, "outputStyle unset (plugin force-for-plugin should apply)"
    if style == ATLAS_OUTPUT_STYLE:
        return True, f"outputStyle={style!r}"
    return (
        False,
        f"outputStyle={style!r} differs from {ATLAS_OUTPUT_STYLE!r}; docs say "
        f"force-for-plugin should still apply, but atlas 5.25.0 saw headers vanish "
        f'here. Set outputStyle to "{ATLAS_OUTPUT_STYLE}" to remove the risk '
        f"(SessionStart still injects the contract)",
    )


def check_mod_surface(env=None):
    """(ok, one-line detail): same observable-env check session boot reports. ok False
    means the mod cannot be confirmed here; the host skipping atlas handlers is not detectable."""
    hooks_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks")
    if hooks_dir not in sys.path:
        sys.path.insert(0, hooks_dir)
    try:
        import session_boot_core

        ok, why = session_boot_core.mod_surface_status(env)
    except Exception as exc:
        return False, f"mod surface check failed ({exc!r})"
    return ok, ("mod surface: " if ok else "atlas mod not confirmed active: ") + why


OMP_MECHANIC_ROLES = ("atlas-mechanic", "atlas-worker")


def check_omp_model_roles(config_path=None):
    """(ok, detail): are the omp roles atlas:runner/colony workers prefer set?

    Without `modelRoles.atlas-mechanic` the runner silently falls back to
    the configured @smol model, so the "cheap mechanical tier" is only thinking-off,
    not cheap. Skipped (ok) when no omp config exists. Stdlib only: scans the
    indented `modelRoles:` block, never loads YAML.
    """
    path = config_path or os.path.join(
        os.path.expanduser("~"), ".omp", "agent", "config.yml"
    )
    if not os.path.isfile(path):
        return True, "no omp config; skipped"
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError as e:
        return True, f"omp config unreadable ({e}); skipped"
    roles = {}
    in_block = False
    for line in lines:
        if re.match(r"^modelRoles:\s*$", line):
            in_block = True
            continue
        if in_block:
            if line and not line[0].isspace():
                break
            m = re.match(r"^\s+([A-Za-z0-9_-]+):\s*(\S.*?)\s*$", line)
            if m:
                roles[m.group(1)] = m.group(2)
    missing = [r for r in OMP_MECHANIC_ROLES if r not in roles]
    if not missing:
        return True, "omp modelRoles set for " + ", ".join(OMP_MECHANIC_ROLES)
    smol = roles.get("smol")
    fallback = f"@smol ({smol})" if smol else "@smol (unset)"
    return (
        False,
        "omp modelRoles missing " + ", ".join(missing) + ": atlas:runner and "
        f"colony workers fall back to {fallback}, which may not be a cheap model. "
        "Set modelRoles.atlas-mechanic (and atlas-worker) to a haiku/flash-class "
        "model in ~/.omp/agent/config.yml",
    )


ATLAS_TOOLING_MARKER = "<!-- atlas-tooling -->"


def check_typesafe_scoring(now=None):
    """(ok, detail) for the optional TypeSafe turn-scoring loop: key present
    (name only, never the value), turn_scores rows in the last 7 days, and the
    last scored_at. Never creates or writes the DB."""
    has_key = bool(os.environ.get("TYPESAFE_API_KEY"))
    off = os.environ.get("ATLAS_TYPESAFE_SCORING") == "off"
    path = atlas_db.db_path()
    rows, last, errs, last_err, ctx_errs = 0, None, 0, None, 0
    if os.path.exists(path):
        try:
            conn = atlas_db.connect(path)
            try:
                rows, last = conn.execute(
                    "SELECT COUNT(*), MAX(scored_at) FROM turn_scores "
                    "WHERE scored_at > ? AND judgment != 'scoring_error'",
                    ((now or time.time()) - 7 * 86400,),
                ).fetchone()
                last = conn.execute(
                    "SELECT MAX(scored_at) FROM turn_scores"
                ).fetchone()[0]
                ctx_errs = doctor_layout.context_limit_errors(conn, now)
                if not HOOK_MODE:
                    import turn_scoring  # lazy: pulls in the ingest/client modules

                    errs, last_err = turn_scoring.recent_errors(conn, now)
            finally:
                conn.close()
        except Exception:
            rows, last = 0, None
    last_s = (
        datetime.fromtimestamp(last, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        if last
        else "never"
    )
    detail = (
        f"TYPESAFE_API_KEY {'set' if has_key else 'not set'}; "
        f"ATLAS_TYPESAFE_SCORING={'off' if off else 'on'}; "
        f"{rows or 0} turn_scores row(s) in last 7d; last scored {last_s}"
    )
    if errs:
        detail += (
            f"; {errs} scoring error(s) in last 7d, latest: {(last_err or '')[:200]}"
        )
    if ctx_errs:
        detail += (
            f"; {ctx_errs} of them hit the local model's 2048-token context limit "
            "(prompt too long for the Ollama model; count only, not fixed here)"
        )
    hosted = doctor_layout.hosted_scoring_url()
    if hosted:
        detail += (
            f"; ATLAS_TYPESAFE_URL={hosted} is not loopback: hosted scoring sends "
            "prompt excerpts to a third party (GLBA/Reg S-P disclosure risk); "
            "use http://127.0.0.1:11434 to score locally"
        )
    ok = has_key and not off and bool(rows) and not errs
    return (ok and not hosted), detail


def _repo_root(cwd):
    """git toplevel of cwd, or cwd itself outside a work tree."""
    try:
        r = _git(["rev-parse", "--show-toplevel"], cwd)
    except (OSError, subprocess.SubprocessError):
        return cwd
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else cwd


def check_context_tooling(root_path=None):
    """Detect whether this project's AGENTS.md carries the atlas-tooling
    routing block that tells agents to route through context-mode/lean-ctx/
    claude-mem instead of raw Read/Grep/Bash on source.

    Returns (ok, detail). ok True when the marker is present. A missing
    AGENTS.md or a pre-atlas-tooling AGENTS.md means every agent working in
    this project reads/greps source directly, defeating the context-
    protection stack even when it is installed and reachable - scaffold_docs.py
    (via atlas-setup) is what inserts the block.
    """
    root = root_path or _repo_root(os.getcwd())
    path = os.path.join(root, "AGENTS.md")
    if not os.path.isfile(path):
        return False, f"{path} does not exist; ask the user to run /atlas:atlas-setup to scaffold it"
    try:
        with open(path, encoding="utf-8") as f:
            body = f.read()
    except Exception as e:
        return False, f"AGENTS.md unreadable: {e}"
    if ATLAS_TOOLING_MARKER in body:
        return True, "AGENTS.md carries the atlas-tooling routing block"
    return (
        False,
        "AGENTS.md lacks the atlas-tooling routing block; ask the user to run /atlas:atlas-setup "
        "(scaffold_docs.py) to insert it",
    )


FOOTPRINT_MAIN_MAX = 70_000  # tokens a main session may carry before any work
FOOTPRINT_SUBAGENT_MAX = 40_000  # median for atlas:* subagents
_FOOTPRINT_LINE_CAP = 400  # rows read per transcript; the first usage row sits within ~50


def _first_turn_tokens(path):
    """(tokens, mcp_names) from one transcript. tokens is input + cache read +
    cache creation of the first row with message.usage, or None. mcp_names is
    the set of mcp__* tool names offered before that row (deferred_tools_delta
    attachments). Stops at the usage row or the line cap; malformed lines skip."""
    names = set()
    with open(path, encoding="utf-8", errors="replace") as f:
        for i, line in enumerate(f):
            if i >= _FOOTPRINT_LINE_CAP:
                break
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if not isinstance(row, dict):
                continue
            att = row.get("attachment")
            if isinstance(att, dict) and att.get("type") == "deferred_tools_delta":
                names.update(n for n in att.get("addedNames") or [] if isinstance(n, str) and n.startswith("mcp__"))
            msg = row.get("message")
            usage = msg.get("usage") if isinstance(msg, dict) else None
            if isinstance(usage, dict):
                total = sum(int(usage.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
                return total, names
    return None, names


def _transcript_dir(cm, root):
    """Claude Code's transcript dir for `root`: the `_cwd_slug` name first, else
    the name Claude Code builds (every non-alphanumeric character becomes "-",
    so "." "_" and spaces count). Either may not exist; the caller globs it."""
    base = cm._claude_projects_root()
    first = base / cm._cwd_slug(root)
    return first if first.is_dir() else base / re.sub(r"[^A-Za-z0-9]", "-", str(root))


def check_context_footprint(root_path=None):
    """Report the input tokens a main session and atlas:* subagents carry before
    any work (read from the project's newest Claude Code transcripts) and warn
    when they are high. Returns (ok, detail); never raises. No transcript, or
    an unreadable one, is "(n/a)" and passes."""
    try:
        import statistics

        import atlas_colony_model as cm

        root = root_path or _repo_root(os.getcwd())
        pdir = _transcript_dir(cm, root)
        mains = sorted(pdir.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
        main_tokens, names = None, set()
        for p in mains[:3]:  # newest with a usage row (a just-opened session may have none yet)
            main_tokens, names = _first_turn_tokens(p)
            if main_tokens is not None:
                break
        subs = []
        for p in sorted(pdir.glob("*/subagents/*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)[:40]:
            try:
                kind = json.loads(p.with_suffix(".meta.json").read_text(encoding="utf-8")).get("agentType", "")
            except (OSError, ValueError, AttributeError):
                continue
            if isinstance(kind, str) and kind.startswith("atlas:"):
                t, _ = _first_turn_tokens(p)
                if t is not None:
                    subs.append(t)
            if len(subs) >= 5:
                break
        if main_tokens is None and not subs:
            return True, "no Claude Code transcript with usage for this project (n/a)"
        sub_med = int(statistics.median(subs)) if subs else None
        counts = {}
        for n in names:
            srv = n.split("__")[1] if n.count("__") >= 2 else None
            if srv:
                counts[srv] = counts.get(srv, 0) + 1
        top = ", ".join(f"{s} ({c})" for s, c in sorted(counts.items(), key=lambda kv: -kv[1])[:3])
        nums = (
            f"main session {main_tokens if main_tokens is not None else 'unknown'} tokens"
            f" (limit {FOOTPRINT_MAIN_MAX}), atlas subagent median "
            f"{sub_med if sub_med is not None else 'unknown'} tokens (limit {FOOTPRINT_SUBAGENT_MAX})"
        )
        high = (main_tokens or 0) > FOOTPRINT_MAIN_MAX or (sub_med or 0) > FOOTPRINT_SUBAGENT_MAX
        if not high:
            return True, nums
        return False, (
            f"{nums} before any work" + (f"; most MCP tool names from: {top}" if top else "")
            + ". Disable unused MCP servers for this project in /mcp (Claude Code records it per project "
            "in ~/.claude.json under disabledMcpServers), then update atlas so its agents stop inheriting vendor tools."
        )
    except Exception as e:  # a diagnostic must never break the doctor
        return True, f"context footprint unreadable (n/a): {type(e).__name__}"


def fix_context_tooling(root_path=None):
    """--fix only: append the atlas-tooling block to an EXISTING AGENTS.md that
    lacks the marker. Never creates the file, never touches a file that already
    has any marker (ensure_tooling_block would rewrite it), never runs in a
    non-project root. Returns one line saying what was done or why skipped."""
    root = root_path or _repo_root(os.getcwd())
    path = os.path.join(root, "AGENTS.md")
    if atlas_db.not_a_project_root(root):
        return f"SKIP tooling block: {root} is not a project root"
    if not os.path.isfile(path):
        return f"SKIP tooling block: {path} does not exist (ask the user to run /atlas:atlas-setup)"
    try:
        with open(path, encoding="utf-8") as f:
            has_marker = "atlas-tooling" in f.read()
    except OSError as e:
        return f"SKIP tooling block: {path} unreadable: {e}"
    if has_marker:
        return f"tooling block already present: {path}"
    import importlib.util
    from pathlib import Path

    src = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "skills",
        "atlas-setup",
        "scripts",
        "scaffold_docs.py",
    )
    spec = importlib.util.spec_from_file_location("atlas_scaffold_docs", src)
    if spec is None or spec.loader is None:
        return f"cannot load {src}"
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.ensure_tooling_block(Path(path), mod.AGENTS_TOOLING_BLOCK)


def _omp_plugins_dir():
    """omp's plugin registry. Overridable; otherwise the sibling of the claude
    plugins dir's home (~/.claude/plugins -> ~/.omp/plugins) so a test that
    relocates PLUGINS_DIR relocates this too."""
    if os.environ.get("ATLAS_OMP_PLUGINS_DIR"):
        return os.environ["ATLAS_OMP_PLUGINS_DIR"]
    if not os.environ.get("ATLAS_PLUGINS_DIR"):  # CLAUDE_CONFIG_DIR does not move omp
        return os.path.expanduser("~/.omp/plugins")
    return os.path.join(os.path.dirname(os.path.dirname(PLUGINS_DIR)), ".omp", "plugins")


def check_omp_bridge(plugin_name, version):
    """(ok, detail, severity): can omp actually reach this plugin's bridge, and is it the
    same version? n/a (ok) when omp does not carry the plugin at all. A version skew with a
    reachable install is only a warning (a restart or upgrade fixes it); an unreadable
    registry or missing bridge files are failures."""
    reg_path = os.path.join(_omp_plugins_dir(), "installed_plugins.json")
    if not os.path.exists(reg_path):
        return True, "omp not installed (n/a)", "fail"
    try:
        key, reg = find_registration(_load_json(reg_path), plugin_name)
    except Exception as e:
        return False, f"cannot read {reg_path}: {e}", "fail"
    if not reg:
        return True, f"{plugin_name} not registered with omp (n/a)", "fail"
    ip = reg.get("installPath", "")
    missing = [
        rel
        for rel in ("omp/index.ts", "omp/hook-bridge.ts", "hooks/hooks.json")
        if not os.path.exists(os.path.join(ip, rel))
    ]
    if missing:
        return False, f"omp install {ip or '?'} unreachable: missing {missing}", "fail"
    if version and reg.get("version") != version:
        mkt = key.split("@", 1)[1] if key and "@" in key else "<marketplace>"
        return False, (
            f"omp runs {reg.get('version')} but this plugin is {version}. If omp is behind: "
            f"omp plugin marketplace update {mkt} && omp plugin upgrade {plugin_name}@{mkt}, "
            "then restart omp sessions (running sessions keep the old code)"
        ), "warn"
    return True, f"omp bridge {reg.get('version')} at {ip}", "fail"


def omp_orphan_dirs(plugin_name):
    """omp cache version dirs of this plugin (same marketplace as the omp registration)
    that the omp registry does not point at. Never other plugins or marketplaces."""
    reg_path = os.path.join(_omp_plugins_dir(), "installed_plugins.json")
    try:
        key, reg = find_registration(_load_json(reg_path), plugin_name)
    except Exception:
        return []
    if not (reg and key and "@" in key):
        return []
    cache = os.path.join(_omp_plugins_dir(), "cache", "plugins")
    if not os.path.isdir(cache):
        return []
    live = os.path.realpath(reg.get("installPath", ""))
    prefix = f"{key.split('@', 1)[1]}___{plugin_name}___"
    return [
        p
        for d in sorted(os.listdir(cache))
        if d.startswith(prefix)
        and os.path.isdir(p := os.path.join(cache, d))
        and os.path.realpath(p) != live
    ]


def quarantine_omp_orphans(plugin_name, stamp=None):
    """Move (never delete) orphaned omp cache dirs into a trash dir under the omp plugins dir."""
    orphans = omp_orphan_dirs(plugin_name)
    actions = []
    if not orphans:
        return actions
    omp = _omp_plugins_dir()
    trash = os.path.join(omp, f"{TRASH_PREFIX}{stamp if stamp is not None else int(time.time())}")
    os.makedirs(trash, exist_ok=True)
    for p in orphans:
        dest = os.path.join(trash, os.path.basename(p))
        try:
            shutil.move(p, dest)
            actions.append(f"quarantined orphaned omp cache {p} -> {dest}")
        except Exception as e:
            actions.append(f"could not quarantine {p}: {e}")
    pruned = cap_trash_dirs(omp)
    if pruned:
        actions.append(f"capped omp trash dirs: removed {pruned} old")
    return actions


# --- display checks: why Atlas's TODO tree, Subagents block, band and status line are missing ---
DISPLAY_TODO_ENV = "CLAUDE_CODE_ENABLE_TODO_TOOLS"
DISPLAY_TASKS_ENV = "CLAUDE_CODE_ENABLE_TASKS"
DISPLAY_SWITCHES = ("ATLAS_MOD", "ATLAS_HUD")
DISPLAY_MOD_MODULE = "../mod/register.ts"
DISPLAY_TODO_FALLBACK_TOOLS = ("TodoWrite", "TaskCreate", "TaskUpdate", "Agent", "Task", "Bash")


def _claude_settings_path():
    return os.path.join(
        os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"),
        "settings.json",
    )


def claude_settings_check():
    """Warn row: the global Claude settings carry what contracts/claude-global-settings.json wants. Fail-open."""
    row = {"check": "claude-settings", "ok": True, "detail": "", "severity": "warn"}
    try:
        import atlas_claude_settings as acs

        r = acs.check(_claude_settings_path())
        row["ok"] = r["status"] == "ok"
        if r["status"] == "invalid":
            row["detail"] = f"{r['error']} - fix the JSON by hand, then run atlas_doctor.py --fix"
        elif not row["ok"]:
            row["detail"] = f"{r['path']}: {acs.summary(r)} - run atlas_doctor.py --fix"
        else:
            row["detail"] = f"{r['path']} has every Atlas setting"
    except Exception as e:  # noqa: BLE001 -- a settings problem never breaks doctor
        row.update(ok=True, detail=f"claude-settings check skipped: {e}")
        import atlas_faults

        atlas_faults.record("atlas_doctor", e)
    return row


def fix_claude_settings():
    """`atlas_doctor.py --fix` half: merge the wanted settings (backup first, other keys kept). Returns FIX lines."""
    try:
        import atlas_claude_settings as acs

        r = acs.ensure(_claude_settings_path())
        if r["status"] == "invalid":
            return [f"claude-settings SKIP: {r['error']}"]
        lines = [f"claude-settings: {c}" for c in r["changes"]]
        if r["backup"]:
            lines.append(f"claude-settings: backup {r['backup']}")
        return lines
    except Exception as e:  # noqa: BLE001
        import atlas_faults

        atlas_faults.record("atlas_doctor", e)
        return []


def _display_plugin_root(plugin_root=None):
    return plugin_root or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read_settings(path):
    """(data, err). A missing file is ({}, None); unreadable or non-object JSON is (None, why)."""
    if not os.path.exists(path):
        return {}, None
    try:
        data = _load_json(path)
    except Exception as e:
        return None, f"{path} is not valid JSON ({e})"
    if not isinstance(data, dict):
        return None, f"{path} is not a JSON object"
    return data, None


def _settings_env(data):
    env = data.get("env") if isinstance(data, dict) else None
    return {k: str(v) for k, v in env.items()} if isinstance(env, dict) else {}


def _display_value(name, settings_env, env):
    """Settings env wins over the process env, as Claude Code applies it to its own process."""
    return settings_env.get(name, env.get(name))


def _atlas_statusline_script(plugin_root):
    return os.path.join(plugin_root, "scripts", "atlas_statusline.py")


def _atlas_statusline_command(plugin_root):
    # Same form atlas_statusline.py install writes.
    return 'python3 "%s"' % _atlas_statusline_script(plugin_root)


def _atlas_home_dir(env, atlas_home=None):
    return atlas_home or env.get("ATLAS_HOME") or os.environ.get("ATLAS_HOME") or os.path.join(os.path.expanduser("~"), ".atlas")


def _launcher_path(atlas_home):
    return os.path.join(atlas_home, "bin", "atlas_statusline_launch.py")


def _launcher_command(atlas_home):
    return 'python3 "%s"' % _launcher_path(atlas_home)


def _is_launcher_cmd(cfg):
    cmd = cfg.get("command") if isinstance(cfg, dict) else None
    return isinstance(cmd, str) and "atlas_statusline_launch.py" in cmd


def _same_file(a, b):
    return os.path.realpath(a) == os.path.realpath(b)


def _statusline_script_path(cfg):
    cmd = cfg.get("command") if isinstance(cfg, dict) else None
    m = re.search(r'"?([^"\s]*atlas_statusline\.py)', cmd) if isinstance(cmd, str) else None
    return m.group(1) if m else None


def _todo_capture_tools(plugin_root):
    try:
        with open(os.path.join(plugin_root, "hooks", "event_dispatch.py"), encoding="utf-8") as f:
            m = re.search(r'\(\s*"todo_capture"\s*,\s*"([^"]+)"', f.read())
        if m:
            # the source spells regex escapes (collaboration\\.spawn_agent); check the literal tool name
            return tuple(t.replace("\\", "") for t in m.group(1).split("|"))
    except OSError:
        pass
    return DISPLAY_TODO_FALLBACK_TOOLS


# omp reads `todo.enabled` (default true) from config.yml in its agent dir (PI_CODING_AGENT_DIR, else
# ~/.omp/agent; pi-utils dirs.ts getAgentDir, MAIN_CONFIG_FILENAMES) and from project layers
# .omp/config.yml, .omp/settings.json, .claude/settings.json (pi-coding-agent config/settings.ts watch list).
# The project layer overrides the user layer. tools/index.ts drops the `todo` tool when it is false and
# tools/xdev.ts XDEV_KEEP_TOP_LEVEL pins `todo` top-level in every xdev mode, so only this setting hides it.
_YAML_TRUE = ("true", "yes", "on")
_YAML_FALSE = ("false", "no", "off")
_YAML_FLAT_RE = re.compile(r"""^(["']?)todo\.enabled\1\s*:\s*([A-Za-z]+)""")
_YAML_INLINE_RE = re.compile(r"^todo\s*:\s*\{[^}]*?\benabled\s*:\s*([A-Za-z]+)")
_YAML_BLOCK_RE = re.compile(r"^todo\s*:\s*(#.*)?$")
_YAML_LEAF_RE = re.compile(r"^[ \t]+enabled\s*:\s*([A-Za-z]+)")


def _omp_agent_dir(env, default_ok=True):
    d = env.get("PI_CODING_AGENT_DIR")
    if d:
        return os.path.abspath(os.path.expanduser(d))
    return os.path.expanduser("~/.omp/agent") if default_ok else None


def _omp_settings_files(agent_dir, project_dir):
    """Existing omp settings files in precedence order (later overrides earlier)."""
    out = []
    if agent_dir:
        for name in ("config.yml", "config.yaml"):  # omp reads the first one present
            fp = os.path.join(agent_dir, name)
            if os.path.isfile(fp):
                out.append(fp)
                break
    if project_dir:
        for rel in (".omp/config.yml", ".omp/settings.json", ".claude/settings.json"):
            fp = os.path.join(project_dir, *rel.split("/"))
            if os.path.isfile(fp):
                out.append(fp)
    return out


def _yaml_bool(tok):
    t = tok.lower()
    return True if t in _YAML_TRUE else False if t in _YAML_FALSE else None


def _yaml_todo_hits(text):
    """[(line_index, start, end, bool|None)] for every todo.enabled value token in a YAML file."""
    hits, in_block = [], False
    for i, line in enumerate(text.splitlines()):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[0] not in " \t":
            in_block = False
            m = _YAML_FLAT_RE.match(line)
            if m:
                hits.append((i, m.start(2), m.end(2), _yaml_bool(m.group(2))))
                continue
            m = _YAML_INLINE_RE.match(line)
            if m:
                hits.append((i, m.start(1), m.end(1), _yaml_bool(m.group(1))))
                continue
            in_block = bool(_YAML_BLOCK_RE.match(line))
        elif in_block:
            m = _YAML_LEAF_RE.match(line)
            if m:
                hits.append((i, m.start(1), m.end(1), _yaml_bool(m.group(1))))
    return hits


def _omp_todo_setting(path):
    """(value, err): True/False when the file sets todo.enabled, None when it does not."""
    try:
        if path.endswith(".json"):
            data = _load_json(path)
            if not isinstance(data, dict):
                return None, f"{path} is not a JSON object"
            if isinstance(data.get("todo"), dict) and isinstance(data["todo"].get("enabled"), bool):
                return data["todo"]["enabled"], None
            val = data.get("todo.enabled")
            return (val if isinstance(val, bool) else None), None
        with open(path, encoding="utf-8") as f:
            vals = [h[3] for h in _yaml_todo_hits(f.read()) if h[3] is not None]
        return (vals[-1] if vals else None), None
    except Exception as e:
        return None, f"cannot read {path}: {e}"


def _omp_set_todo_true(path):
    """Set todo.enabled true in place, keeping every other byte of a YAML file. Returns True if changed."""
    if path.endswith(".json"):
        data = _load_json(path)
        if isinstance(data.get("todo"), dict) and data["todo"].get("enabled") is False:
            data["todo"]["enabled"] = True
        elif data.get("todo.enabled") is False:
            data["todo.enabled"] = True
        else:
            return False
        _atomic_write_json(path, data)
        return True
    with open(path, encoding="utf-8", newline="") as f:
        text = f.read()
    lines = text.splitlines(keepends=True)
    changed = False
    for i, a, b, val in _yaml_todo_hits(text):
        if val is False:
            lines[i] = lines[i][:a] + "true" + lines[i][b:]
            changed = True
    if changed:
        tmp = f"{path}.atlas-tmp.{os.getpid()}"
        try:
            with open(tmp, "w", encoding="utf-8", newline="") as f:
                f.write("".join(lines))
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
    return changed


def _hud_off_files(settings_path, project_dir):
    """Claude Code settings files whose env sets ATLAS_HUD to exactly 'off': [(path, value)].
    mod/register.ts hides the HUD only on that exact string (case-sensitive, untrimmed)."""
    paths = [settings_path]
    if project_dir:
        paths += [os.path.join(project_dir, ".claude", n) for n in ("settings.json", "settings.local.json")]
    out = []
    for fp in dict.fromkeys(os.path.abspath(x) for x in paths):
        data, err = _read_settings(fp)
        val = _settings_env(data).get("ATLAS_HUD") if data else None
        if val == "off":
            out.append((fp, val))
    return out


HUD_MIN_ROWS = 30


def _terminal_rows(term_rows):
    if term_rows is not None:
        return term_rows
    try:
        return shutil.get_terminal_size().lines if sys.stdout.isatty() else None
    except OSError:
        return None


def _display_dirs(settings_path, env, project_dir, omp_agent_dir):
    """Real run (no injected settings path): real project dir and omp agent dir. Injected: only what is passed."""
    real = settings_path is None
    proj = project_dir if project_dir is not None else (_project_dir() if real else None)
    omp = omp_agent_dir if omp_agent_dir is not None else _omp_agent_dir(env, default_ok=real)
    return proj, omp


RENDERER_ENV = "CLAUDE_CODE_NO_FLICKER"
RENDERER_OFF_ENV = "CLAUDE_CODE_DISABLE_ALTERNATE_SCREEN"


def _renderer_state(settings_path, proj, env):
    """(mode, layer, why). mode is 'fullscreen' or 'inline'; layer is the settings file that decided it
    (None when the env decided or nothing is set); why names the env var when one decided."""
    paths = [settings_path]
    if proj:
        paths += [os.path.join(proj, ".claude", n) for n in ("settings.json", "settings.local.json")]
    val, layer = None, None
    for fp in dict.fromkeys(os.path.abspath(x) for x in paths):  # low to high precedence
        data, _ = _read_settings(fp)
        if data and isinstance(data.get("tui"), str):
            val, layer = data["tui"], fp
    senv = _settings_env(_read_settings(settings_path)[0] or {})
    off = _display_value(RENDERER_OFF_ENV, senv, env)
    flicker = _display_value(RENDERER_ENV, senv, env)
    if off or str(flicker).strip() == "0":
        return "inline", layer, RENDERER_OFF_ENV if off else f"{RENDERER_ENV}=0"
    if str(flicker).strip() == "1":
        return "fullscreen", None, f"{RENDERER_ENV}=1"
    return ("fullscreen" if val == "fullscreen" else "inline"), layer, None


def display_checks(settings_path=None, env=None, plugin_root=None, plugin_name="atlas", version=None,
                   project_dir=None, omp_agent_dir=None, term_rows=None, atlas_home=None):
    """Checks that explain a missing TODO tree, Subagents block, mission control band or
    status line. Every row is warn severity (these are user configuration, not plugin damage) except an unreadable
    settings.json, which is fail: every other display check is blind without it and --fix cannot repair it.
    Injectable paths/env keep tests off the real ~/.claude. Returns [{check, ok, detail, severity}]."""
    env = os.environ if env is None else env
    root = _display_plugin_root(plugin_root)
    path = settings_path or _claude_settings_path()
    proj, omp_dir = _display_dirs(settings_path, env, project_dir, omp_agent_dir)
    ahome = _atlas_home_dir(env, atlas_home)
    rows = []

    def add(cid, ok, detail, severity="warn"):
        rows.append({"check": cid, "ok": ok, "detail": detail, "severity": severity})

    data, err = _read_settings(path)
    senv = _settings_env(data) if data is not None else {}

    # 1. legacy TodoWrite on every model: TODO_TOOLS=1 alone selects the Task tools, whose checklist
    # Claude Code draws and re-expands above the prompt, squeezing the Atlas TODO tree and band
    want = f'"env": {{"{DISPLAY_TODO_ENV}": "1", "{DISPLAY_TASKS_ENV}": "0"}}'
    if err:
        add("display-todo-tools", False, f"{err}; fix the JSON by hand (--fix will not touch it), then set {want}",
            severity="fail")
    else:
        todo = _display_value(DISPLAY_TODO_ENV, senv, env)
        tasks = _display_value(DISPLAY_TASKS_ENV, senv, env)
        missing = []
        if todo not in ("1", "true"):
            missing.append(f"{DISPLAY_TODO_ENV} is not 1 (the TodoWrite tool is absent on models Claude Code does not list)")
        if str(tasks).strip() != "0":
            missing.append(f"{DISPLAY_TASKS_ENV} is not 0 (the Task tools make Claude Code draw and re-expand its own "
                           "checklist above the prompt, squeezing the Atlas TODO tree and band to about 6 rows)")
        add("display-todo-tools", not missing, (
            "; ".join(missing) + f". `atlas_doctor.py --fix` writes {want} into {path}" if missing
            else f"{DISPLAY_TODO_ENV}=1 and {DISPLAY_TASKS_ENV}=0 (TodoWrite on every model, no Claude Code checklist; "
                 "needs Claude Code 2.1.233+)"))
    if not err and not rows[-1]["ok"]:
        rows[-1]["detail"] += (". Why it matters: without both, Claude Code draws its own checklist above the prompt, "
                               "which takes the rows Atlas needs for the Subagents block")

    # 2. the mod module that draws the band, plus its kill switches
    hooks_file = os.path.join(root, "hooks", "hooks.json")
    problems = []
    try:
        mods = _load_json(hooks_file).get("modules") or []
        if not any(isinstance(m, str) and m.endswith("mod/register.ts") for m in mods):
            problems.append(f"{hooks_file} does not list {DISPLAY_MOD_MODULE} in \"modules\" (reinstall/update the plugin)")
        elif not os.path.isfile(os.path.normpath(os.path.join(root, "hooks", DISPLAY_MOD_MODULE))):
            problems.append(f"{DISPLAY_MOD_MODULE} is listed but mod/register.ts is missing under {root}")
    except Exception as e:
        problems.append(f"cannot read {hooks_file}: {e}")
    for name in DISPLAY_SWITCHES:
        val = _display_value(name, senv, env)
        if val == "off":  # mod/register.ts hides on exactly 'off' (ATLAS_MOD :726, ATLAS_HUD :842)
            problems.append(f"{name}={val} switches the display off (your choice); to undo, remove it from "
                            f"{path} \"env\" and your shell profile")
    add("display-mod", not problems, "; ".join(problems) or f"{DISPLAY_MOD_MODULE} registered; ATLAS_MOD/ATLAS_HUD not off")

    # 3. board mirror wiring
    tools = _todo_capture_tools(root)
    try:
        post = _load_json(hooks_file).get("hooks", {}).get("PostToolUse", [])
        wired = [g.get("matcher") for g in post if any(
            "event_dispatch.py" in h.get("command", "") or "todo_capture.py" in h.get("command", "")
            for h in g.get("hooks", []))]
        missing = [t for t in tools if not any(_matcher_covers(m, t) for m in wired)]
        extra = [t for t in ("TaskCreate", "TaskUpdate") if not any(_matcher_covers(m, t) for m in wired)]
        if missing:
            add("display-todo-mirror", False, f"PostToolUse in {hooks_file} does not cover {missing}: the board "
                "will not mirror those calls (update the plugin)")
        else:
            add("display-todo-mirror", True, f"PostToolUse covers {list(tools)}" + (
                f"; {extra} are not mirrored (todo_capture handles TodoWrite)" if extra else ""))
    except Exception as e:
        add("display-todo-mirror", False, f"cannot read {hooks_file}: {e}")

    # 4. status line
    if err or data is None:
        add("display-statusline", False, f"{err}; cannot check statusLine")
    else:
        cfg = data.get("statusLine")
        script = _statusline_script_path(cfg)
        lpath, lcmd = _launcher_path(ahome), _launcher_command(ahome)
        if cfg in (None, {}, ""):
            add("display-statusline", False, f"statusLine unset in {path}; `atlas_doctor.py --fix` sets it to {lcmd}")
        elif _is_launcher_cmd(cfg):
            if os.path.isfile(lpath):
                add("display-statusline", True, f"statusLine runs the stable launcher {lpath}")
            else:
                add("display-statusline", False, f"statusLine runs {lpath} but it is missing; `atlas_doctor.py --fix` writes it")
        elif script:
            add("display-statusline", False, f"statusLine runs {script}, a versioned path that breaks when the plugin "
                f"updates; `atlas_doctor.py --fix` repoints it to {lcmd}")
        else:
            add("display-statusline", False, f"statusLine in {path} is another tool's command; left untouched. "
                f"To use Atlas's, set it to {lcmd}")

    # 5. omp todo tool: the omp TODO tree renders only from omp's native `todo` tool
    files = _omp_settings_files(omp_dir, proj)
    if not files:
        add("display-omp-todo", True, "omp: no settings file found; todo.enabled defaults to true (n/a)")
    else:
        vals, bad = [], []
        for fp in files:
            val, ferr = _omp_todo_setting(fp)
            if ferr:
                bad.append(ferr)
            elif val is not None:
                vals.append((fp, val))
        off = [fp for fp, v in vals if v is False]
        if vals and vals[-1][1] is False:  # the last layer that sets it wins (project over user)
            add("display-omp-todo", False, f"todo.enabled is false in {', '.join(off)}: omp has no todo tool, so its "
                "TODO tree cannot render. `atlas_doctor.py --fix` sets it to true")
        elif bad:
            add("display-omp-todo", False, "; ".join(bad) + "; fix by hand (--fix will not touch it)")
        else:
            add("display-omp-todo", True, "todo.enabled is not false in " + ", ".join(files)
                if vals else "todo.enabled unset (defaults to true)")

    # 6. Claude Code HUD kill switch, plus an INFO line when the terminal is too short for it
    hud = _hud_off_files(path, proj)
    short = _terminal_rows(term_rows)
    note = (f"; INFO: terminal is {short} rows (< {HUD_MIN_ROWS}); Claude Code caps the area above the prompt at "
            "half the terminal, so the HUD collapses. Enlarge the window") if short is not None and short < HUD_MIN_ROWS else ""
    if hud:
        add("display-hud", False, "; ".join(f"ATLAS_HUD={v} in {fp}" for fp, v in hud) + " hides the TODO tree and "
            "Subagents block together. `atlas_doctor.py --fix` removes the key" + note)
    else:
        add("display-hud", True, "ATLAS_HUD not off in Claude Code settings" + note)

    # 8. Claude Code fullscreen renderer: everything under the transcript shares half the screen
    mode, layer, why = _renderer_state(path, proj, env)
    if mode == "fullscreen":
        shared = ("Claude Code's fullscreen renderer gives the TODO tree, Subagents, prompt and status line together "
                  "at most half the screen, so Atlas's widgets get only the rows left (none on a 24-row terminal); "
                  "the default renderer draws them above the prompt like omp")
        if why:
            add("display-renderer", False, f"{shared}. {why} sets it: unset {RENDERER_ENV} in your shell profile "
                "(--fix does not edit the environment)")
        else:
            add("display-renderer", False, f"{shared}. \"tui\": \"fullscreen\" in {layer}; `atlas_doctor.py --fix` "
                "sets \"tui\": \"default\" there; undo with `/tui fullscreen`")
    else:
        add("display-renderer", True, "default (inline) renderer; " + (
            f"{why} turns fullscreen off" if why else f"\"tui\" is {'set in ' + layer if layer else 'unset'}"))

    # 7. harness
    if env.get("ATLAS_HARNESS") == "omp":
        ok, detail, _ = check_omp_bridge(plugin_name, version)
        add("display-harness", ok, "omp: mission control is drawn by the omp extension; " + detail)
    else:
        add("display-harness", True, "claude-code")
    return rows


def _atomic_write_json(path, data):
    text = json.dumps(data, indent=2) + "\n"
    json.loads(text)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = f"{path}.atlas-tmp.{os.getpid()}"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _backup_settings(path):
    """Copy an existing settings file to <path>.atlas-bak-<timestamp> before --fix rewrites it; returns the backup
    path, or None when there was nothing to copy or the copy failed."""
    if not os.path.isfile(path):
        return None
    stamp = time.strftime("%Y%m%d-%H%M%S")
    bak, n = f"{path}.atlas-bak-{stamp}", 1
    while os.path.exists(bak):
        n += 1
        bak = f"{path}.atlas-bak-{stamp}-{n}"
    try:
        shutil.copy2(path, bak)
    except OSError:
        return None
    return bak


def fix_display(settings_path=None, env=None, plugin_root=None, project_dir=None, omp_agent_dir=None,
                atlas_home=None):
    """--fix only: merge the TodoWrite env vars (TODO_TOOLS=1, TASKS=0) and, when unset or dead, the Atlas statusLine into
    the user settings.json with one atomic write. Never edits unreadable JSON, never overwrites a
    foreign statusLine, removes ATLAS_HUD=off from Claude Code settings env, sets omp todo.enabled true, never touches ATLAS_MOD. Returns a list of lines."""
    env = os.environ if env is None else env
    root = _display_plugin_root(plugin_root)
    path = settings_path or _claude_settings_path()
    proj, omp_dir = _display_dirs(settings_path, env, project_dir, omp_agent_dir)
    ahome = _atlas_home_dir(env, atlas_home)
    notes = []
    backed = []

    def pre_write(fp):
        """Back the user settings file up once, before the first --fix write to it."""
        if backed or os.path.abspath(fp) != os.path.abspath(path):
            return
        backed.append(_backup_settings(path))
        if backed[0]:
            notes.append(f"backed up {path} to {backed[0]}")

    for fp in _omp_settings_files(omp_dir, proj):
        try:
            if _omp_todo_setting(fp)[0] is False and _omp_set_todo_true(fp):
                notes.append(f"set todo.enabled true in {fp}")
        except Exception as e:
            notes.append(f"SKIP {fp}: {e}")
    for fp, val in _hud_off_files(path, proj):
        try:
            hd = _load_json(fp)
            pre_write(fp)
            hd["env"].pop("ATLAS_HUD", None)
            if not hd["env"]:
                hd.pop("env")
            _atomic_write_json(fp, hd)
            notes.append(f"removed env.ATLAS_HUD={val} from {fp}")
        except Exception as e:
            notes.append(f"SKIP {fp}: {e}")
    mode, layer, why = _renderer_state(path, proj, env)
    if mode == "fullscreen" and layer and not why:
        try:
            ld = _load_json(layer)
            pre_write(layer)
            ld["tui"] = "default"
            _atomic_write_json(layer, ld)
            notes.append(f'set "tui": "default" in {layer}')
        except Exception as e:
            notes.append(f"SKIP {layer}: {e}")
    elif mode == "fullscreen" and why:
        notes.append(f"{why} forces the fullscreen renderer; unset it in your shell (left untouched)")
    data, err = _read_settings(path)
    if err or data is None:
        return ["display: " + n for n in notes] + [f"SKIP display fixes: {err}; fix the JSON by hand"]
    senv, changed = data.get("env"), False
    user_set = dict(senv) if isinstance(senv, dict) else {}
    if senv is not None and not isinstance(senv, dict):
        notes.append(f"SKIP {DISPLAY_TODO_ENV}: \"env\" in {path} is not an object")
    else:
        want = {DISPLAY_TODO_ENV: "1", DISPLAY_TASKS_ENV: "0"}
        cur = _settings_env(data)
        todo_ok = _display_value(DISPLAY_TODO_ENV, cur, env) in ("1", "true")
        tasks_ok = str(_display_value(DISPLAY_TASKS_ENV, cur, env)).strip() == "0"
        if not (todo_ok and tasks_ok):
            data["env"] = dict(senv or {}, **want)
            notes.append(f'set env.{DISPLAY_TODO_ENV}="1" and env.{DISPLAY_TASKS_ENV}="0" in {path}')
            notes += [f"overrode your env.{k}: {user_set[k]!r} -> {v!r}" for k, v in want.items()
                      if k in user_set and str(user_set[k]) != v]
            changed = True
    cfg = data.get("statusLine")
    script = _statusline_script_path(cfg)
    is_launcher = _is_launcher_cmd(cfg)
    want = _launcher_command(ahome)
    if os.path.isfile(_atlas_statusline_script(root)) and (cfg in (None, {}, "") or script or is_launcher):
        try:
            import atlas_statusline

            atlas_statusline.write_launcher(ahome)
            # An atlas launcher statusLine carries no refreshInterval: any value costs a python start per tick per
            # idle session. A statusLine that is not the atlas launcher is the user's and is left alone.
            new = dict(cfg if isinstance(cfg, dict) else {}, type="command", command=want)
            new.pop("refreshInterval", None)
            if new != cfg:
                data["statusLine"] = new
                notes.append(f"set statusLine to {want} (no refreshInterval) in {path}")
                changed = True
        except Exception as e:
            notes.append(f"SKIP statusLine launcher: {e}")
    elif cfg not in (None, {}, "") and not script:
        notes.append("statusLine is another tool's command; left untouched")
    if changed:
        pre_write(path)
        _atomic_write_json(path, data)
    return ["display: " + n for n in notes] or ["display settings already correct"]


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
    it uses os.getcwd()). Uses __file__, never CLAUDE_PLUGIN_ROOT: that env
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
        checkout(os.path.dirname(os.path.abspath(__file__)), False),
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
        for m in _load_json(
            os.path.join(PLUGINS_DIR, "known_marketplaces.json")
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
    binary = _cmux_bin()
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
    if sys.platform != "darwin" or not _cmux_bin():
        return True, "cmux browser not applicable (n/a)"
    if not _cmux_active():
        return True, "cmux not the active terminal (info)"
    home = home or os.path.expanduser("~")
    for path in (
        os.path.join(home, ".omp", "agent", "mcp.json"),
        os.path.join(home, ".claude.json"),
    ):
        try:
            doc = _load_json(path)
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

        hooks = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks")
        if hooks not in sys.path:
            sys.path.insert(0, hooks)
        import dispatch_tripwire_core as dt

        root = dt.find_root(Path(cwd))
        if root is None or not (root / "docs").is_dir():
            return False
        return bool(shutil.which("lean-ctx")) and dt._lean_ctx_server_key(root) is not None
    except Exception:  # noqa: BLE001 -- an unprovable cwd is not counted
        return False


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
        and not (k == "ATLAS_MANDATES" and _harness() == "omp")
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
        omp_reg = os.path.join(_omp_plugins_dir(), "installed_plugins.json")
        _, oreg = find_registration(_load_json(omp_reg), plugin_name)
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
            "SELECT s.cwd, SUM(COALESCE(t.denied,0)=0), SUM(COALESCE(t.denied,0)=1) "
            "FROM tool_calls t JOIN session_logs s ON s.session_id=t.session_id "
            "WHERE t.ts>? AND COALESCE(t.is_sidechain,0)=0 AND t.tool_name IN (?,?,?,?) "
            "GROUP BY s.cwd",
            (since, *_GREP_GLOB),
        ).fetchall()
        ran = denied = 0
        for cwd, r, d in rows:
            if cwd and _armed_cwd(cwd) and _deny_capable(cwd):
                ran += r or 0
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
        listed = [p.get("name") for p in _load_json(mkt).get("plugins", [])]
        src_ver = _load_json(os.path.join(d, "plugins", "atlas", ".claude-plugin", "plugin.json"))["version"]
    except Exception:  # not an atlas source tree (or unreadable): nothing to prove
        return True, "cwd is not an atlas source checkout"
    if "atlas" not in listed:
        return True, "marketplace does not list atlas"
    if ver_tuple(src_ver) >= ver_tuple(installed_ver):
        return True, f"source {src_ver} >= installed {installed_ver}"
    return False, (
        f"{d} has atlas {src_ver} but installed is {installed_ver}; base work on the remote "
        "default branch (git fetch && git rebase origin/<default>), edits here do not reach installed users"
    )


def _source_checkout_check(add, installed_ver):
    ok, detail = check_source_checkout_stale(installed_ver)
    add("source-checkout-stale", ok, detail, severity="warn")


def check_operating_contract(plugin_root):
    """Class D: the mod falls back to an empty contract (no stepper, no header
    pill) when contracts/operating-contract.json is unusable. Returns (ok, detail)."""
    path = os.path.join(plugin_root, "contracts", "operating-contract.json")
    fix = "update or reinstall the plugin (/plugin update atlas)"
    try:
        c = _load_json(path)
        pat = c.get("headerFirstLinePattern")
        if not (isinstance(pat, str) and pat):
            return False, f"{path} has no headerFirstLinePattern; {fix}"
        re.compile(pat)
        if not (isinstance(c.get("phases"), list) and c["phases"]):
            return False, f"{path} has empty phases; {fix}"
    except Exception as e:
        return False, f"{path} unusable ({e}); {fix}"
    return True, f"{len(c['phases'])} phases, header pattern compiles"


def run_checks(plugin_name="atlas"):
    """Install checks plus behavioural (runtime) checks."""
    results, ctx = install_checks(plugin_name)
    try:
        version = self_manifest()[1].get("version")
    except Exception:  # self-manifest failure is already an install-check FAIL
        version = None
    behaviour_checks(
        lambda c, ok, d, severity="fail": results.append(
            {"check": c, "ok": ok, "detail": d, "severity": severity}
        ),
        plugin_name,
        version,
    )
    results.extend(display_checks(plugin_name=plugin_name, version=version))
    results.append(claude_settings_check())
    return results, ctx


def binding_problems(ip):
    """Hook modules event_dispatch.BINDINGS runs that are missing, unparseable or without main().

    hooks.json only names event_dispatch.py, so a deleted hook module (git_guard.py ...) would
    otherwise fail silently inside the dispatcher. Read statically (ast), never imported."""
    import ast

    path = os.path.join(ip, "hooks", "event_dispatch.py")
    if not os.path.exists(path):
        return []  # the hooks.json file check already reports event_dispatch.py itself
    try:
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        names, remap = set(), {}
        for node in tree.body:
            target = getattr(node, "targets", [None])[0] if isinstance(node, ast.Assign) else None
            if isinstance(node, ast.Assign) and isinstance(target, ast.Name) and target.id == "BINDINGS":
                for sub in ast.walk(node.value):
                    if isinstance(sub, ast.Tuple) and sub.elts and isinstance(sub.elts[0], ast.Constant) and isinstance(sub.elts[0].value, str) and len(sub.elts) == 3:
                        names.add(sub.elts[0].value)
            if isinstance(node, ast.Assign) and isinstance(target, ast.Name) and target.id == "_MODULES":
                remap = ast.literal_eval(node.value)
    except Exception as e:  # unreadable bindings must not read as healthy
        return [f"cannot read event_dispatch.py ({e})"]
    problems = []
    for name in sorted(names):
        module = remap.get(name, name)
        mod_path = os.path.join(ip, "hooks", module + ".py")
        try:
            with open(mod_path, encoding="utf-8") as fh:
                mod = ast.parse(fh.read())
        except OSError:
            problems.append(f"{module}.py missing")
            continue
        except SyntaxError as e:
            problems.append(f"{module}.py does not parse ({e.msg})")
            continue
        if not any(isinstance(n, ast.FunctionDef) and n.name == "main" for n in mod.body):
            problems.append(f"{module}.py defines no main()")
    return problems


def entry_parse_problems(ip, rels=None):
    """Python hook scripts hooks.json names, plus each one's `<name>_core.py`
    sibling, that do not parse. A thin entry (completion_gate.py ...) imports
    its core unguarded at run time, so a core with a syntax error disarms
    that hook while every file still exists. Read statically (ast), never
    imported. `rels` are plugin-relative paths; None reads hooks.json."""
    import ast

    if rels is None:
        blob = json.dumps(_load_json(os.path.join(ip, "hooks", "hooks.json")))
        rels = re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([^\"\\ ]+)", blob)
    problems, seen = [], set()
    for rel in rels:
        if not rel.endswith(".py"):
            continue
        for cand in (rel, rel[: -len(".py")] + "_core.py"):
            if cand in seen:
                continue
            seen.add(cand)
            try:
                with open(os.path.join(ip, cand), encoding="utf-8") as fh:
                    ast.parse(fh.read())
            except OSError:
                continue  # a missing named file is the `missing:` part's report
            except (SyntaxError, ValueError) as e:
                problems.append(f"{cand} does not parse ({getattr(e, 'msg', e)})")
    return problems


def _content_checks(add, ctx, ip, clone, plugin_name):
    """C6-C13: checks on the plugin tree at `ip` that need no marketplace."""
    # C5b: the mod reads this file; unusable => thin band, no stepper/pill
    c_ok, c_detail = check_operating_contract(ip)
    add("operating-contract", c_ok, c_detail)

    # C6: every hook the plugin declares must exist in the installed copy
    hooks_file = os.path.join(ip, "hooks", "hooks.json")
    if os.path.exists(hooks_file):
        missing = []
        blob = json.dumps(_load_json(hooks_file))
        rels = re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([^\"\\ ]+)", blob)
        for rel in rels:
            if not os.path.exists(os.path.join(ip, rel)):
                missing.append(rel)
        broken = binding_problems(ip)
        unparsed = entry_parse_problems(ip, rels)
        add(
            "hooks-wired",
            not missing and not broken and not unparsed,
            "; ".join(
                part
                for part in (
                    f"missing: {missing}" if missing else "",
                    f"event_dispatch bindings: {broken}" if broken else "",
                    f"hook scripts: {unparsed}" if unparsed else "",
                )
                if part
            )
            or "all hook files present",
        )
    else:
        add("hooks-wired", False, "hooks/hooks.json absent from installed copy")

    # C7: the engine's moving parts are actually there. The plugin ships no
    # commands/ since 5.0.0 (skills replaced the launchers), so only agents
    # and skills are required.
    counts = count_assets(ip)
    add(
        "assets",
        counts["agents"] > 0 and counts["skills"] > 0,
        json.dumps(counts),
    )

    # C7b: Codex must discover the same skills and lifecycle hooks from this plugin.
    codex_ok, codex_detail = check_codex_wiring(ip)
    add("codex-wiring", codex_ok, codex_detail)

    # C8: no deprecated/renamed asset may shadow the live set anywhere
    stale = find_stale_assets(ip, clone, plugin_name)
    ctx["stale_assets"] = stale
    add(
        "stale-assets",
        not stale,
        f"{len(stale)} deprecated asset(s): {stale[:4]}" if stale else "none found",
    )

    # C9: the subagent-discipline wiring must be able to engage
    wiring = check_orchestration_wiring(ip)
    add(
        "orchestration-wiring",
        not wiring,
        "; ".join(wiring)
        if wiring
        else "tripwire sees Skill/Agent/Task and auto-marks",
    )

    # C10: explicit user outputStyle must not hide Atlas Orchestrator headers
    style_ok, style_detail = check_output_style()
    add("output-style", style_ok, style_detail)

    # H5: WARN-only; a surface property, not an install fault.
    mod_ok, mod_detail = check_mod_surface()
    add("mod-surface", mod_ok, mod_detail, severity="warn")

    # C11: the project this doctor runs in should carry the atlas-tooling
    # routing block. WARN-severity: it does not count toward `failed`/exit
    # code or --hook's SessionStart warning, because it is a property of the
    # *consuming project*, not the plugin install, and would otherwise fire
    # on every unscaffolded repo a user opens.
    tooling_ok, tooling_detail = check_context_tooling()
    add("context-tooling", tooling_ok, tooling_detail, severity="warn")

    # C11a: fixed per-turn prefix of a session and of atlas subagents; WARN
    # only, and never in --hook output (the hook prints failed non-warn checks).
    fp_ok, fp_detail = check_context_footprint()
    add("context-footprint", fp_ok, fp_detail, severity="warn")

    # C11b: omp cheap-tier roles; WARN-severity (omp-only, user config).
    mr_ok, mr_detail = check_omp_model_roles()
    add("omp-model-roles", mr_ok, mr_detail, severity="warn")

    # C12: TypeSafe turn scoring is optional; WARN-severity, never a failure.
    ts_ok, ts_detail = check_typesafe_scoring()
    add("typesafe-scoring", ts_ok, ts_detail, severity="warn")

    # C13: cmux browser toolkit is optional (macOS + cmux); WARN-severity.
    cs_ok, cs_detail = check_cmux_socket()
    add("cmux-socket", cs_ok, cs_detail, severity="warn")
    cb_ok, cb_detail = check_cmux_browser_mcp()
    add("cmux-browser", cb_ok, cb_detail, severity="warn")


def install_checks(plugin_name="atlas"):
    results = []
    ctx = {}

    def add(cid, ok, detail, severity="fail"):
        results.append({"check": cid, "ok": ok, "detail": detail, "severity": severity})

    try:
        _, manifest = self_manifest()
    except Exception as e:  # manifest unreadable = cannot even self-describe
        add("self-manifest", False, f"cannot read own plugin.json: {e}")
        return results, ctx
    expected_repo = norm_repo(manifest.get("repository", ""))
    ctx["expected_repo"] = expected_repo

    installed_path = os.path.join(PLUGINS_DIR, "installed_plugins.json")
    markets_path = os.path.join(PLUGINS_DIR, "known_marketplaces.json")
    # Missing config is not an error by itself: synced / --plugin-dir loads have none.
    installed, markets, config_err = {}, {}, None
    try:
        installed = _load_json(installed_path)
        markets = _load_json(markets_path)
    except Exception as e:
        config_err = e
    key, reg = find_registration(installed, plugin_name)
    if not reg or not key:
        source, root = detect_load_source(plugin_name)
        if source:
            ctx["load_source"] = source
            add("registered", True, f"{plugin_name} loaded from {source} ({root})")
            for cid in (
                "marketplace-source",
                "clone-remote",
                "version-sync",
                "clone-fresh",
                "rollback",
                "install-path",
            ):
                add(cid, True, f"skipped: {source} load has no marketplace install")
            _content_checks(add, ctx, root, "", plugin_name)
            return results, ctx
        if config_err:
            add("config-readable", False, f"cannot read plugin config: {config_err}")
        else:
            add("registered", False, f"{plugin_name} not found in installed_plugins.json")
        return results, ctx
    if config_err:
        add("config-readable", False, f"cannot read plugin config: {config_err}")
        return results, ctx
    add("registered", True, f"{key} at {reg['version']}")
    _source_checkout_check(add, reg["version"])
    mkt_name = key.split("@", 1)[1]
    mkt = markets.get(mkt_name, {})
    ctx.update(key=key, reg=reg, mkt_name=mkt_name, mkt=mkt)

    # C1: marketplace source must be the canonical repo, not a fork
    # known_marketplaces.json stores the source as {"source": "github", "repo": "owner/name"}
    # or {"source": "directory", "path": "/local/path"} for local marketplaces
    src = mkt.get("source", {})
    accepted = (expected_repo, LEGACY_REPO_ALIAS)
    repo, url = src.get("repo", ""), src.get("url", "")
    # Claude Code resolves a github source by `repo`; a leftover `url` is unused.
    src_url = repo or url
    # Directory-sourced marketplaces have no repo URL; check the clone remote instead
    if not src_url and src.get("source") == "directory":
        add("marketplace-source", True, f"directory: {src.get('path', '?')}")
    elif norm_repo(repo) in accepted and url and norm_repo(url) not in accepted:
        add(
            "marketplace-source",
            False,
            f"{repo} (stale unused url field {url}; `atlas_doctor.py --fix` rewrites it)",
            severity="warn",
        )
    else:
        ok = norm_repo(src_url) in (expected_repo, LEGACY_REPO_ALIAS)
        add(
            "marketplace-source",
            ok,
            f"{src_url or 'MISSING'} (expected {expected_repo})",
        )

    # C2: the marketplace git clone's origin must match too
    clone = mkt.get("installLocation", "")
    ctx["clone"] = clone
    if clone and os.path.isdir(os.path.join(clone, ".git")):
        r = _git(["remote", "get-url", "origin"], clone)
        remote = r.stdout.strip()
        add(
            "clone-remote",
            norm_repo(remote) == expected_repo,
            f"{remote or r.stderr.strip()}",
        )
    else:
        add("clone-remote", False, f"marketplace clone missing at {clone or '?'}")

    # C3: installed version matches what the marketplace currently offers
    mkt_ver = marketplace_plugin_version(clone, plugin_name) if clone else None
    ctx["mkt_ver"] = mkt_ver
    if mkt_ver:
        add(
            "version-sync",
            reg["version"] == mkt_ver,
            f"installed {reg['version']}, marketplace {mkt_ver}",
        )
    else:
        add("version-sync", False, "marketplace copy has no readable plugin.json")

    # C3b: the clone itself may be behind GitHub (stale catalog => "already latest")
    fresh_ok, fresh_detail, fresh_sev = check_clone_fresh(
        clone, mkt_name, mkt, plugin_name, reg["version"]
    )
    add("clone-fresh", fresh_ok, fresh_detail, severity=fresh_sev)

    # C4: rollback tripwire - never accept a version below the high-water mark.
    # Read-only: the new floor is handed to main() via ctx and persisted only
    # by --fix / --hook, so a plain check never mutates state.
    try:
        state = _load_json(STATE_PATH) if os.path.exists(STATE_PATH) else {}
        if not isinstance(state, dict):
            raise ValueError("doctor state is not a JSON object")
    except Exception as e:  # corrupt state must not crash the check or the hook
        import atlas_faults

        atlas_faults.record("atlas_doctor", e)
        state = {}
    floor = state.get(key, "0")
    if ver_tuple(reg["version"]) < ver_tuple(floor):
        add(
            "rollback",
            False,
            f"installed {reg['version']} is BELOW previously seen {floor} - "
            "a marketplace update downgraded this plugin",
        )
    else:
        add("rollback", True, f"{reg['version']} >= floor {floor}")
        state[key] = max(reg["version"], floor, key=ver_tuple)
        ctx["new_state"] = state

    # C5: install path is intact and not marked for garbage collection
    ip = reg.get("installPath", "")
    ip_mf = os.path.join(ip, ".claude-plugin", "plugin.json")
    if not os.path.exists(ip_mf):
        add("install-path", False, f"missing manifest under {ip}")
    elif os.path.exists(os.path.join(ip, ".orphaned_at")):
        add("install-path", False, f"{ip} is marked .orphaned_at (GC will delete it)")
    else:
        v = _load_json(ip_mf)["version"]
        add(
            "install-path",
            v == reg["version"],
            f"cache manifest {v} vs entry {reg['version']}",
        )
    ok, detail = check_content_drift("claude-code", ip, plugin_name)
    add("install-content", ok, detail, severity="warn")

    _content_checks(add, ctx, ip, clone, plugin_name)

    return results, ctx


# --- fixes (SET) ---


def cap_trash_dirs(plugins_dir, keep=TRASH_KEEP):
    """Remove the oldest per-run trash dirs beyond `keep`, newest kept.

    Trash dirs are named f"{TRASH_PREFIX}{stamp}"; stamps are compared
    numerically when possible (so 200 sorts after 99), falling back to
    lexicographic for any non-numeric suffix. Returns the count removed."""
    if not os.path.isdir(plugins_dir):
        return 0

    def stamp_key(name):
        s = name[len(TRASH_PREFIX) :]
        try:
            return (0, int(s), "")
        except ValueError:
            return (1, 0, s)

    dirs = sorted(
        (d for d in os.listdir(plugins_dir) if d.startswith(TRASH_PREFIX)),
        key=stamp_key,
    )
    removed = 0
    while len(dirs) > keep:
        shutil.rmtree(os.path.join(plugins_dir, dirs.pop(0)), ignore_errors=True)
        removed += 1
    return removed


def purge_telemetry(db_path=None, row_cap=TELEMETRY_ROW_CAP):
    """Trim atlas_db telemetry tables to `row_cap` rows, oldest first.

    Returns {table: {before, after, dropped}} for every table that exists.
    Tables absent from the DB are skipped silently so this is safe to run
    against a fresh or partially-migrated schema."""
    import sqlite3

    path = db_path or atlas_db.db_path()
    if not os.path.exists(path):
        return {}
    # metrics has no id column; its PK run_id is the ordering key.
    order_col = {"metrics": "run_id"}
    conn = sqlite3.connect(path, timeout=5.0)
    try:
        summary = {}
        for table in TELEMETRY_TABLES:
            try:
                before = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            except sqlite3.OperationalError:
                continue  # table absent
            col = order_col.get(table, "id")
            try:
                conn.execute(
                    f"DELETE FROM {table} WHERE {col} NOT IN ("
                    f"SELECT {col} FROM {table} ORDER BY {col} DESC LIMIT ?)",
                    (row_cap,),
                )
            except sqlite3.OperationalError:
                continue  # column absent / schema mismatch
            after = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            summary[table] = {
                "before": before,
                "after": after,
                "dropped": before - after,
            }
        conn.commit()
        return summary
    finally:
        conn.close()


def record_hook_verdict(plugin_name, failed, root_path=None):
    """Persist the --hook path's health verdict to asset_verdicts.

    Before this, --hook only ever printed a warning; it never wrote to the
    DB, which is why asset_verdicts went stale (no row in 27 days) even
    though this hook runs every SessionStart. record_asset_verdicts()
    replaces (not accumulates) the prior non-applied/non-restored row for
    this (project, kind, key), so this stays one row per project rather
    than growing unbounded across sessions.

    Fast + fail-open: any error here must never block a SessionStart hook."""
    try:
        conn = atlas_db.connect()
        atlas_db.init(conn)
        project_id = atlas_db.register_project(
            conn, atlas_paths.project_root(root_path or os.getcwd())
        )
        atlas_db.record_asset_verdicts(
            conn,
            project_id,
            [
                {
                    "kind": "plugin_health",
                    "key": plugin_name,
                    "tags": [],
                    "verdict": "unhealthy" if failed else "healthy",
                    "est_tokens": 0,
                }
            ],
        )
        conn.close()
    except Exception:
        pass  # fail-open


def record_maintenance(action, details=None):
    """Append a maintenance log entry to doctor-state.json.

    The entry always carries a UTC timestamp and `action`; callers pass any
    before/after sizes or row counts in `details`."""
    state = _load_json(STATE_PATH) if os.path.exists(STATE_PATH) else {}
    log = state.setdefault("maintenance_log", [])
    entry = {"timestamp": datetime.now(timezone.utc).isoformat(), "action": action}
    if details:
        entry.update(details)
    log.append(entry)
    _save_json(STATE_PATH, state)
    return entry


def apply_fixes(ctx, plugin_name="atlas", trash_stamp=None):
    actions = []
    if ctx.get("load_source"):  # synced / --plugin-dir: nothing of ours to repair
        return [f"no-op: atlas loaded from {ctx['load_source']}, not a marketplace install"]
    expected = ctx.get("expected_repo")
    mkt_name, key, reg = ctx.get("mkt_name"), ctx.get("key"), ctx.get("reg")
    if not (expected and key):
        return ["cannot fix: context incomplete"]
    url = f"https://github.com/{expected}.git"

    markets_path = os.path.join(PLUGINS_DIR, "known_marketplaces.json")
    markets = _load_json(markets_path)
    # Also handle the "repo" format used by Claude Code's known_marketplaces.json
    if (
        norm_repo(
            markets[mkt_name]["source"].get("url", "")
            or markets[mkt_name]["source"].get("repo", "")
        )
        != expected
    ):
        markets[mkt_name]["source"]["url"] = url
        _save_json(markets_path, markets)
        actions.append(f"repointed marketplace source to {url}")

    clone = ctx.get("clone")
    if clone and os.path.isdir(os.path.join(clone, ".git")):
        _git(["remote", "set-url", "origin", url], clone)
        _git(["fetch", "origin"], clone)
        branch = "main"
        r = _git(["symbolic-ref", "refs/remotes/origin/HEAD"], clone)
        if r.returncode == 0:
            branch = r.stdout.strip().rsplit("/", 1)[-1]
        _git(["reset", "--hard", f"origin/{branch}"], clone)
        actions.append(f"reset marketplace clone to origin/{branch}")

    mkt_ver = marketplace_plugin_version(clone, plugin_name)
    cur_ver_dir = (
        os.path.basename(reg.get("installPath", "").rstrip("/")) if reg else None
    )
    if mkt_ver and reg and reg["version"] != mkt_ver:
        cur_ver_dir = mkt_ver  # cache_dir basename below
        cache_dir = os.path.join(PLUGINS_DIR, "cache", mkt_name, plugin_name, mkt_ver)
        if not os.path.exists(os.path.join(cache_dir, ".claude-plugin", "plugin.json")):
            shutil.copytree(
                os.path.join(clone, "plugins", plugin_name),
                cache_dir,
                dirs_exist_ok=True,
            )
            actions.append(f"staged {mkt_ver} into cache from marketplace clone")
        sha = _git(["rev-parse", "HEAD"], clone).stdout.strip()
        installed_path = os.path.join(PLUGINS_DIR, "installed_plugins.json")
        installed = _load_json(installed_path)
        entry = installed["plugins"][key][0]
        entry.update(
            installPath=cache_dir,
            version=mkt_ver,
            gitCommitSha=sha or entry.get("gitCommitSha", ""),
            lastUpdated=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
        )
        _save_json(installed_path, installed)
        actions.append(f"re-registered {key} at {mkt_ver}")

    # omp keeps its own registry and cache; repair drift the same way.
    omp_reg_path = os.path.join(_omp_plugins_dir(), "installed_plugins.json")
    if mkt_ver and os.path.exists(omp_reg_path):
        omp_installed = _load_json(omp_reg_path)
        _, oreg = find_registration(omp_installed, plugin_name)
        if oreg and oreg.get("version") != mkt_ver:
            omp_dir = os.path.join(
                _omp_plugins_dir(),
                "cache",
                "plugins",
                f"{mkt_name}___{plugin_name}___{mkt_ver}",
            )
            if not os.path.exists(
                os.path.join(omp_dir, ".claude-plugin", "plugin.json")
            ):
                shutil.copytree(
                    os.path.join(clone, "plugins", plugin_name),
                    omp_dir,
                    dirs_exist_ok=True,
                )
            oreg.update(installPath=omp_dir, version=mkt_ver)
            _save_json(omp_reg_path, omp_installed)
            actions.append(f"re-registered omp {plugin_name} at {mkt_ver}")
    actions += quarantine_omp_orphans(plugin_name, trash_stamp)

    # Quarantine every cached version dir the registry no longer points at.
    plugin_cache = os.path.join(PLUGINS_DIR, "cache", mkt_name, plugin_name)
    stale = list(ctx.get("stale_assets") or [])
    if cur_ver_dir and os.path.isdir(plugin_cache):
        stale += [
            os.path.join(plugin_cache, v)
            for v in os.listdir(plugin_cache)
            if v != cur_ver_dir and os.path.isdir(os.path.join(plugin_cache, v))
        ]
    if stale:
        stamp = trash_stamp if trash_stamp is not None else int(time.time())
        trash = os.path.join(PLUGINS_DIR, f"{TRASH_PREFIX}{stamp}")
        os.makedirs(trash, exist_ok=True)
        for p in stale:
            dest = os.path.join(trash, os.path.basename(p.rstrip("/")))
            try:
                shutil.move(p, dest)
                actions.append(f"quarantined stale asset {p} -> {dest}")
            except Exception as e:
                actions.append(f"could not quarantine {p}: {e}")
        # M20: cap per-run trash dirs so they do not accumulate unbounded.
        pruned = cap_trash_dirs(PLUGINS_DIR)
        if pruned:
            actions.append(f"capped trash dirs: removed {pruned} old")

    if reg:
        orphan = os.path.join(reg.get("installPath", ""), ".orphaned_at")
        for path in {
            orphan,
            os.path.join(
                PLUGINS_DIR,
                "cache",
                mkt_name,
                plugin_name,
                mkt_ver or "",
                ".orphaned_at",
            ),
        }:
            if path and os.path.exists(path):
                os.remove(path)
                actions.append(f"cleared {path}")
    # M22: record what this fix run did so there is an audit trail.
    record_maintenance("fix", {"actions": actions})
    return actions


# --- self-improvement: finding miners (PHASE 2 of the /atlas-doctor skill) ----
# One function per miner, registered in MINERS. Each miner(conn, root) returns
# a list of _finding() dicts. To add a new class of defect detection: write a
# miner function, register it in MINERS -- nothing else needs to change; mine()
# fingerprints/upserts/dedupes generically for every entry in the registry.


def _finding(
    dimension,
    severity,
    title,
    detail,
    proposed_action,
    target_path,
    key,
    metric_value,
    **evidence,
):
    """One miner-produced finding, pre-fingerprint. `key` is the part of the
    fingerprint unique within this miner (e.g. a tool name, a category, or a
    fixed literal for a miner that only ever emits one instance). `metric_value`
    is the headline number remeasure() recomputes later to judge improved/
    no_change/regressed -- always a plain float/int, never a formatted string."""
    return {
        "dimension": dimension,
        "severity": severity,
        "title": title,
        "detail": detail,
        "proposed_action": proposed_action,
        "target_path": target_path,
        "key": key,
        "metric_value": metric_value,
        "evidence": evidence,
    }


def mine_memory_capture_silent_drop(conn, root):
    """Static check: memory_capture.py's write path checks atlas_memory.add()'s
    {"success": False} case (raised when MEMORY.md/PROJECT.md is at its char
    cap) but has no `else` branch -- a fact that cannot fit is silently
    dropped instead of surfacing anywhere (not even a friction_event)."""
    path = os.path.join(root, "hooks", "memory_capture.py")
    try:
        with open(path, encoding="utf-8") as f:
            src = f.read()
    except OSError:
        return []
    checks = len(re.findall(r'if result\.get\("success"\):', src))
    handled = len(
        # body lines start with non-blank after indent (`[ \t]+\S`), so repeats cannot overlap
        re.findall(
            r'if result\.get\("success"\):(?:\n[ \t]+\S.*|\n[ \t]*(?=\n))*?\n[ \t]*else:',
            src,
        )
    )
    missing = checks - handled
    if missing <= 0:
        return []
    return [
        _finding(
            dimension="reliability",
            severity="MED",
            title="memory_capture drops facts silently when MEMORY.md/PROJECT.md is at cap",
            detail=(
                f"{missing} call site(s) in hooks/memory_capture.py check "
                'atlas_memory.add()\'s result.get("success") but have no else '
                "branch -- when the char cap (atlas_memory.DEFAULT_MEMORY_LIMIT) "
                "is hit, the fact is discarded with no record anywhere."
            ),
            proposed_action=(
                "Add an else branch at each call site that records the drop via "
                'atlas_db.record_friction(conn, session_id, "memory_capture_dropped", '
                "snippet=fact[:80]) so a capped memory is an observable signal, not "
                "a silent loss."
            ),
            target_path="plugins/atlas/hooks/memory_capture.py",
            key="silent_drop",
            metric_value=missing,
        )
    ]


def mine_doctor_hook_stale_verdicts(conn, root, stale_days=7.0):
    """DB check: asset_verdicts should get a fresh row every SessionStart now
    that record_hook_verdict() runs there. Flags a stale table (no verdict in
    `stale_days`) the same way the pre-fix table went 27 days quiet."""
    row = conn.execute("SELECT MAX(ts) FROM asset_verdicts").fetchone()
    max_ts = row[0] if row else None
    age_days = (time.time() - max_ts) / 86400.0 if max_ts else None
    if age_days is not None and age_days <= stale_days:
        return []
    return [
        _finding(
            dimension="observability",
            severity="LOW",
            title="asset_verdicts table is stale",
            detail=(
                "No asset_verdicts row in over "
                f"{stale_days:.0f} days (age: {age_days!r})."
                " The --hook SessionStart path is the only writer that runs "
                "every session; if it stops writing, this table goes quiet again."
            ),
            proposed_action=(
                "Confirm atlas_doctor.py's --hook branch still calls "
                "record_hook_verdict() every SessionStart (fixed in this run; "
                "verify it stays wired after future edits to main())."
            ),
            target_path="plugins/atlas/scripts/atlas_doctor.py",
            key="stale_verdicts",
            metric_value=age_days if age_days is not None else 999999.0,
        )
    ]


def mine_gate_block_silences_capture(conn, root):
    """DB check: RECENT sessions with an ingested transcript (session_logs)
    but no facets row at all. The historical all-time backlog can never
    clear (sessions ingested before chronicle_facet existed will never grow
    a facet row), so only sessions from the last
    RECENT_WINDOW_DAYS count: a live capture hole keeps this fresh,
    while old backlog stops reading as a permanent regression. The
    historical root cause (stop_hook_active starving capture hooks) was
    fixed by the kind="capture" carve-out in atlas_hook_guard.should_run;
    a fresh nonzero means chronicle_facet is not running for those Stops
    (plugin absent, ATLAS_CHRONICLE off, or the circuit breaker)."""
    window = f"-{RECENT_WINDOW_DAYS} days"
    tmp_sql, tmp_args = atlas_db.tmp_sessions_sql()
    # Not capture holes: transcripts under the OS temp dir (test fixtures) and
    # sessions with no user prompt (omp bridge copies, subagent and empty
    # transcripts; 452 of the 489 missing rows in 14 days). chronicle_facet
    # chronicles sessions a human drove.
    n = conn.execute(
        "SELECT COUNT(*) FROM session_logs "
        "WHERE session_id NOT IN (SELECT session_id FROM facets) "
        f"AND session_id NOT IN ({tmp_sql}) "
        "AND COALESCE(user_prompt_count,0) > 0 "
        "AND started_at > strftime('%s','now', ?)",
        (*tmp_args, window),
    ).fetchone()[0]
    if n <= 0:
        return []
    return [
        _finding(
            dimension="observability",
            severity="MED",
            title="recent sessions with no facet row despite an ingested transcript",
            detail=(
                f"{n} session(s) started within the last "
                f"{RECENT_WINDOW_DAYS} days have an ingested "
                "transcript but no matching facets row. Capture hooks are no "
                "longer silenced on blocked Stops (kind='capture' carve-out "
                "in atlas_hook_guard.should_run), so a fresh nonzero means "
                "chronicle_facet never ran for those sessions."
            ),
            proposed_action=(
                "Check whether chronicle_facet.py is wired for the agent(s) "
                "producing those sessions and that ATLAS_CHRONICLE is not "
                "off / the circuit breaker is not tripped."
            ),
            target_path="plugins/atlas/hooks/chronicle_facet.py",
            key="gate_silences_capture",
            metric_value=n,
        )
    ]


def mine_facet_uningested_hardcoded_zero(conn, root):
    """DB check: legacy facets rows written before chronicle_facet.py NULL'd
    its deterministic columns for un-ingested sessions -- message_count NULL
    (never ingested) but one of the dependent counts still reads a fabricated
    0 rather than NULL."""
    n = conn.execute(
        "SELECT COUNT(*) FROM facets WHERE message_count IS NULL AND ("
        "edit_count=0 OR read_count=0 OR correction_count=0 OR "
        "dispatch_count=0 OR gate_block_count=0)"
    ).fetchone()[0]
    if n <= 0:
        return []
    return [
        _finding(
            dimension="data quality",
            severity="LOW",
            title="facets rows carry fabricated 0s instead of NULL for un-ingested sessions",
            detail=(
                f"{n} facets row(s) have message_count IS NULL (never ingested) "
                "but a dependent column still reads 0 rather than NULL -- data "
                "written before chronicle_facet.py's NULL-for-un-ingested fix."
            ),
            proposed_action=(
                "One-time backfill: UPDATE facets SET edit_count=NULL, "
                "read_count=NULL, correction_count=NULL, dispatch_count=NULL, "
                "gate_block_count=NULL WHERE message_count IS NULL. New rows are "
                "already correct as of chronicle_facet.py's ingested-flag fix."
            ),
            target_path="plugins/atlas/hooks/chronicle_facet.py",
            key="uningested_hardcoded_zero",
            metric_value=n,
        )
    ]


def mine_inline_dispatch_ratio(conn, root, threshold=5.0, limit=50):
    """Behavioral check: average inline_ops/dispatches ratio across recent
    orchestrator runs. High = the dispatch discipline is being bypassed
    ("too small to delegate") rather than fanning out to subagents."""
    rows = conn.execute(
        "SELECT m.inline_ops, m.dispatches FROM metrics m "
        "JOIN runs r ON r.id = m.run_id "
        "WHERE COALESCE(r.kind,'orchestrator')='orchestrator' AND m.dispatches>0 "
        "ORDER BY r.id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    # NULL inline_ops (rows written before the column was derived) are not zero
    ratios = [io / d for io, d in rows if d and io is not None]
    if not ratios:
        return []
    avg_ratio = sum(ratios) / len(ratios)
    if avg_ratio <= threshold:
        out = MinerResult()
        out.values["inline_dispatch_ratio"] = avg_ratio
        return out
    return [
        _finding(
            dimension="orchestration discipline",
            severity="MED",
            title="high inline-op-to-dispatch ratio across recent runs",
            detail=(
                f"Average inline_ops/dispatches over the last {len(ratios)} "
                f"orchestrator run(s) is {avg_ratio:.1f} (threshold {threshold})."
            ),
            proposed_action=(
                "Tighten the dispatch-tripwire threshold or the operating "
                "contract's dispatch rule so more work routes to subagents "
                "instead of running inline in the orchestrator's own context."
            ),
            target_path="plugins/atlas/hooks/dispatch_tripwire.py",
            key="inline_dispatch_ratio",
            metric_value=avg_ratio,
        )
    ]


def mine_low_verifier_coverage(conn, root, threshold=0.7, limit=50):
    """Behavioral check: average verifier_coverage across recent orchestrator
    runs. Below threshold means changes are shipping without an independent
    verifier checking them (engine law 5)."""
    # Pooled over the last `limit` orchestrator runs by the one coverage function
    # (generalists excluded; runs with no implementer dispatch add nothing).
    avg = atlas_db.verifier_coverage(
        conn,
        "SELECT id FROM runs WHERE COALESCE(kind,'orchestrator')='orchestrator' "
        "ORDER BY id DESC LIMIT ?",
        (limit,),
    )
    if avg is None:
        return []
    if avg >= threshold:
        out = MinerResult()
        out.values["verifier_coverage_low"] = avg
        return out
    return [
        _finding(
            dimension="verification discipline",
            severity="HIGH",
            title="low average verifier coverage across recent runs",
            detail=(
                f"Verifier coverage over the last {limit} "
                f"orchestrator run(s) is {avg:.2f} (threshold {threshold})."
            ),
            proposed_action=(
                "Audit recent shipping-agent dispatches lacking a paired "
                "atlas:verifier dispatch; tighten the completion gate's "
                "unpaired_implementer_dispatches check if it is not already "
                "blocking on this."
            ),
            target_path="plugins/atlas/hooks/completion_gate.py",
            key="verifier_coverage_low",
            metric_value=avg,
        )
    ]


_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


class _FindingList(list):
    """A miner's findings plus `evaluated`: keys it judged with enough data.
    mine() auto-resolves open findings whose key was evaluated but no longer fires."""

    def __init__(self, *a):
        super().__init__(*a)
        self.evaluated = set()
        self.values = {}
        # True: the miner judged its whole population, so any untriaged
        # finding of this miner it no longer emits (renamed/dropped keys) is stale.
        self.complete = False


def _norm_tool_target(target):
    """'lean_ctx.ctx_patch' -> 'lean-ctx.ctx_patch': the server part of an MCP
    target is spelled both ways depending on harness; they are one tool."""
    server, dot, tool = (target or "?").partition(".")
    return server.lower().replace("_", "-") + dot + tool


# Sample floor: a rate over a handful of calls from one session is noise, not a
# tool defect (3/7 explorer calls from one session while the fleet ran 37/742).
TOOL_ERROR_MIN_CALLS = 20  # executed (non-denied) calls
TOOL_ERROR_MIN_ERROR_SESSIONS = 2  # distinct sessions contributing real errors


def mine_tool_error_rate(
    conn,
    root,
    threshold=0.2,
    min_calls=TOOL_ERROR_MIN_CALLS,
    window_days=None,
    min_error_sessions=TOOL_ERROR_MIN_ERROR_SESSIONS,
):
    """Behavioral check: per-tool error rate from the tool_calls mirror. One
    finding per tool crossing the threshold, so each can be triaged (and
    remeasured) independently.

    TOOL_ERROR_THRESHOLD_OVERRIDES carves out tools whose counted "errors"
    are largely expected control flow rather than defects: Write's
    read-before-edit gate rejecting a blind write, ctx_patch's stale-anchor
    CONFLICT that routes the caller through a re-read, and WebFetch's
    site-side failures. Their threshold is raised so normal re-reading flow
    does not pollute the findings list; a genuine defect on these tools can
    still surface by exceeding the higher bar."""
    overrides = {
        "Write": 0.35,
        "lean-ctx.ctx_patch": 0.55,
        "WebFetch": 0.60,
    }
    out = _FindingList()
    out.complete = True
    # Collapse spelling variants (lean_ctx vs lean-ctx) and drop connector
    # tools named by a bare UUID: the id carries no readable name to act on.
    agg = {}
    # Recent window, test sessions excluded: an all-time rate barely moves when a
    # tool is fixed, so improvement was unmeasurable (and tmp sessions skewed it).
    since, until = _window_bounds(window_days)
    # The user's own failing code, calls that recovered (claude-mem falling back
    # when Chroma is down) and MCP server outages are not defects of the tool.
    tmp_sql, tmp_args = atlas_db.tmp_sessions_sql()
    excluded = {}
    err_sessions = {}
    for kind, tgt, tool, snip, sid, n in conn.execute(
        "SELECT kind, target, tool_name, error_snippet, session_id, COUNT(*) FROM tool_calls "
        "WHERE COALESCE(is_error,0)=1 AND COALESCE(denied,0)=0 AND ts >= ? AND ts < ? "
        f"AND COALESCE(session_id,'') NOT IN ({tmp_sql}) GROUP BY 1,2,3,4,5",
        (since, until, *tmp_args),
    ):
        cls = atlas_db.classify_error(tool, snip, False)
        key = (kind, _norm_tool_target(tgt))
        if (
            atlas_db.is_recovered_error(snip)
            or cls == "user_code"
            or (cls in ("environment", "model_misuse") and kind == "mcp")
        ):
            excluded[key] = excluded.get(key, 0) + n
        else:
            err_sessions.setdefault(key, set()).add(sid)
    for r in atlas_db.tool_usage(conn, since=since, until=until, exclude_tmp=True):
        target = _norm_tool_target(r.get("target"))
        if r.get("kind") == "mcp" and _UUID_RE.match(target.split(".", 1)[0]):
            continue
        a = agg.setdefault(
            (r.get("kind"), target),
            {"calls": 0, "denied": 0, "errors": 0, "raw": []},
        )
        a["calls"] += r.get("calls") or 0
        a["denied"] += r.get("denied") or 0
        a["errors"] += r.get("real_errors") or 0
        a["raw"].append(r.get("target"))
    for (kind, target), a in agg.items():
        # Gate denials (denied=1) are atlas's own redirects (e.g. the lean-ctx
        # Grep/Glob block), not tool failures: the call never ran. They are
        # removed from BOTH the error numerator and the call population, so the
        # gate's own volume can neither inflate the rate nor dilute a genuinely
        # failing tool's rate. A tool that was only ever blocked is skipped.
        denied = a["denied"]
        errors = max(a["errors"] - excluded.get((kind, target), 0), 0)
        calls = a["calls"] - denied
        if (
            calls < min_calls
            or len(err_sessions.get((kind, target), ())) < min_error_sessions
        ):
            continue
        rate = errors / calls
        out.values[f"{kind}:{target}"] = rate
        tool_threshold = overrides.get(target, threshold)
        # Evaluated with enough data: mine() resolves an open finding for this
        # key when the rate is back under threshold.
        out.evaluated.add(f"{kind}:{target}")
        if rate <= tool_threshold:
            continue
        snippets = []
        for raw in a["raw"]:
            snippets += atlas_db.top_error_snippets(conn, kind, raw, since=since, until=until)
        snippets = sorted(snippets, key=lambda s: -s["count"])[:3]
        detail = (
            f"{errors}/{calls} executed calls to {target} errored "
            f"({rate:.0%}, threshold {tool_threshold:.0%}; {denied} gate-denied "
            "calls excluded)."
        )
        if snippets:
            detail += " Top errors: " + "; ".join(
                f"{s['count']}x {s['snippet'][:120]}" for s in snippets
            )
        out.append(
            _finding(
                dimension="tool reliability",
                severity="MED",
                title=f"high error rate on {kind}:{target}",
                detail=detail,
                proposed_action=(
                    f"Investigate recurring failures calling {target}; check "
                    "for a wrong argument shape, a missing precondition check, "
                    "or a wrapper that should retry/back off."
                ),
                target_path=target,
                key=f"{kind}:{target}",
                metric_value=rate,
                calls=calls,
                errors=errors,
                denied=denied,
                top_errors=snippets,
            )
        )
    return out


CACHE_HIT_MIN = 0.5
# Guard so a thin DB (a handful of sessions, or a codex-only history that
# undercounts cache reads) cannot fire the miner on noise.
CACHE_HIT_MIN_TOKENS = 100_000


def mine_low_cache_hit(conn, root):
    """Behavioral check: the context-protection layer must actually help.
    atlas_db.context_tool_health() computes the session cache-read share, but
    nothing in the doctor's report path surfaced it -- the ratio lived only in
    the manual audit lens. A low cache_hit_ratio on a non-trivial token base
    means the trio (claude-mem/context-mode/ponytail) is configured but the
    cache is not being hit; surface it as a remeasurable finding (the ratio is
    the baseline the self-telemetry lens already prescribes)."""
    health = atlas_db.context_tool_health(conn)
    denom = (health["cache_read_tokens"] or 0) + (health["fresh_input_tokens"] or 0)
    if denom < CACHE_HIT_MIN_TOKENS:
        return []
    ratio = health["cache_hit_ratio"]
    if ratio >= CACHE_HIT_MIN:
        out = MinerResult()
        out.values["cache_hit_ratio_low"] = ratio
        return out
    return [
        _finding(
            dimension="context efficiency",
            severity="MED",
            title=f"cache hit ratio {ratio:.0%} below {CACHE_HIT_MIN:.0%}",
            detail=(
                f"cache_read_tokens={health['cache_read_tokens']} vs "
                f"fresh_input_tokens={health['fresh_input_tokens']} "
                f"(cache_hit_ratio={ratio}). Low cache-read share means the "
                "context-protection layer is not actually helping."
            ),
            proposed_action=(
                "Check whether claude-mem/context-mode/ponytail calls are "
                "actually being issued (context_tool_health.context_tools); "
                "if they are absent, the protection is configured but unused - "
                "propose a CLAUDE.md nudge or a hook with this ratio as the "
                "baseline."
            ),
            target_path="plugins/atlas/scripts/atlas_db.py",
            key="cache_hit_ratio_low",
            metric_value=ratio,
            cache_read_tokens=health["cache_read_tokens"],
            fresh_input_tokens=health["fresh_input_tokens"],
        )
    ]


def gate_block_spike(conn, now=None):
    """Read-only: gate_block friction in the last 24h vs the prior 7-day daily
    mean. Spike = at least 2x that mean AND at least 5 rows. Printed by --mine
    only; never part of mine() findings or counts. SELECTs only."""
    # ponytail: fixed 2x/5 thresholds and one 24h window for gate_block only,
    # no per-category windows or auto-tuning; add them if a second category needs it
    now = time.time() if now is None else now
    tmp_sql, tmp_args = atlas_db.tmp_sessions_sql()

    def count(lo, hi):
        return conn.execute(
            "SELECT COUNT(*) FROM friction_events WHERE category='gate_block' "
            f"AND ts > ? AND ts <= ? AND COALESCE(session_id,'') NOT IN ({tmp_sql})",
            (lo, hi, *tmp_args),
        ).fetchone()[0]

    last = count(now - 86400, now)
    mean = count(now - 8 * 86400, now - 86400) / 7.0
    return {
        "last_24h": last,
        "prior_daily_mean": mean,
        "spike": last >= 5 and last >= 2 * mean,
    }


def mine_recurring_friction(conn, root, min_count=3):
    """Behavioral check: friction_events categories (user_correction,
    assumption_admission, error_report, ...) recurring often enough to be a
    pattern rather than a one-off.

    Windowed to RECENT_WINDOW_DAYS on purpose. A lifetime count can only grow,
    so an improvement baseline taken from it can never be met however well the
    underlying behavior improves - the same defect the missing-facets miner
    had. Recent recurrence is the actionable signal; history stays in the DB.
    """
    w_start, w_end = _window_bounds()
    tmp_sql, tmp_args = atlas_db.tmp_sessions_sql()
    rows = conn.execute(
        "SELECT category, COUNT(*) AS n FROM friction_events "
        "WHERE ts >= ? AND ts < ? "
        f"AND COALESCE(session_id,'') NOT IN ({tmp_sql}) "
        "GROUP BY category ORDER BY n DESC",
        (w_start, w_end, *tmp_args),
    ).fetchall()
    # Raw sliding-window counts track activity volume, not behaviour (a burst of
    # sessions inflated one 55 -> 97). Metric = events per 100 user-driven
    # sessions (subagent/bridge transcripts have no user prompt and are not
    # the sessions these gates fire in).
    sessions = conn.execute(
        "SELECT COUNT(*) FROM session_logs WHERE started_at >= ? AND started_at < ? "
        f"AND session_id NOT IN ({tmp_sql}) AND COALESCE(user_prompt_count,0) > 0",
        (w_start, w_end, *tmp_args),
    ).fetchone()[0]

    def per100(n):
        return n * 100.0 / max(sessions, 1)

    out = MinerResult()
    out.absent_is_zero = True  # a category with no rows in the window IS 0
    out.values = {c: per100(n) for c, n in rows}
    for category, n in rows:
        if n < min_count:
            continue
        out.append(
            _finding(
                dimension="behavioral friction",
                severity="MED" if n >= min_count * 2 else "LOW",
                title=f"recurring {category} friction ({n}x in {RECENT_WINDOW_DAYS}d)",
                detail=(
                    f"{n} friction_events row(s) categorized '{category}' in the "
                    f"last {RECENT_WINDOW_DAYS} days ({per100(n):.1f} per 100 sessions)."
                ),
                proposed_action=(
                    f"Read the recent snippets for category='{category}' "
                    "(atlas_db.signal_rollup or friction_events directly) and "
                    "turn the recurring pattern into a CLAUDE.md rule, a hook "
                    "guard, or a skill fix -- whichever closes the gap."
                ),
                target_path="CLAUDE.md",
                key=category,
                metric_value=per100(n),
                count=n,
                sessions=sessions,
            )
        )
    return out


# Gate blocks: completion-gate and dispatch-tripwire friction categories.
GATE_SPIKE_RATIO = 1.5  # last-24h count must exceed this x the 14-day daily average
GATE_SPIKE_MIN_COUNT = 5  # ...and reach this many blocks, so a quiet gate is not noise
GATE_SPIKE_HISTORY_DAYS = 14


def mine_gate_block_spike(
    conn, root, ratio=GATE_SPIKE_RATIO, min_count=GATE_SPIKE_MIN_COUNT
):
    """ALERT ONLY. A gate (friction category gate_block, gate_block_loop or
    dispatch_denied:<code>) whose blocks in the last 24 h exceed `ratio` x its
    daily average over the preceding 14 days (and reach `min_count`) gets a
    finding whose proposed action is human review. This miner reads
    friction_events and writes nothing else: it never edits gate config."""
    tmp_sql, tmp_args = atlas_db.tmp_sessions_sql()
    rows = conn.execute(
        "SELECT category, "
        "SUM(ts > strftime('%s','now','-1 day')) AS recent, "
        "SUM(ts <= strftime('%s','now','-1 day')) AS history "
        "FROM friction_events "
        "WHERE (category IN ('gate_block','gate_block_loop') "
        "OR category LIKE 'dispatch_denied:%') "
        "AND ts > strftime('%s','now', ?) "
        f"AND COALESCE(session_id,'') NOT IN ({tmp_sql}) "
        "GROUP BY category",
        (f"-{GATE_SPIKE_HISTORY_DAYS + 1} days", *tmp_args),
    ).fetchall()
    out = MinerResult()
    out.absent_is_zero = True
    for category, recent, history in rows:
        recent, history = recent or 0, history or 0
        avg = history / float(GATE_SPIKE_HISTORY_DAYS)
        out.evaluated.add(category)
        out.values[category] = recent
        if recent < min_count or recent <= ratio * avg:
            continue
        out.append(
            _finding(
                dimension="gate friction",
                severity="MED",
                title=f"{category} blocks spiked ({recent} in 24h vs {avg:.1f}/day avg)",
                detail=(
                    f"{recent} '{category}' friction row(s) in the last 24 hours "
                    f"against a {GATE_SPIKE_HISTORY_DAYS}-day daily average of "
                    f"{avg:.1f} (threshold {ratio}x, minimum {min_count}). "
                    "Alert only: no gate configuration was changed."
                ),
                proposed_action="human review",
                target_path="plugins/atlas/hooks",
                key=category,
                metric_value=recent,
                recent_24h=recent,
                daily_average=round(avg, 2),
            )
        )
    return out



# --- colony adherence (lean-ctx/context-mode usage + dispatch discipline) ---
# Thresholds: native_reader_share is measured where LOWER is better (the
# lean-ctx/CLAUDE.md contract wants native Grep/Glob/Read/Bash routed through
# ctx_*), delegation_rate where HIGHER is better. A finding uses a single
# remeasure-friendly metric_value, so it emits violation DEPTH (share over the
# cap plus the delegation deficit), which is always lower-is-better.
COLONY_NATIVE_SHARE_MAX = 0.5  # fire when the native reader share exceeds this
COLONY_DELEGATION_MIN = 0.8  # fire when the delegation rate is below this
# below COLONY_MIN_SESSIONS in the window the miner is silent: "not known to
# be broken" must not read as "fixed".
COLONY_MIN_SESSIONS = 5
# session_ingest.summarize_input() caps input_summary at 500 chars, so a
# capped summary can hide the `name` argument of a dispatch.
COLONY_INPUT_SUMMARY_CAP = 500

_COLONY_EDIT_TOOLS = {
    "Edit",
    "Write",
    "MultiEdit",
    "NotebookEdit",
    "edit",
    "write",
}
_COLONY_DISPATCH_TOOLS = {"Agent", "Task", "task"}
_COLONY_NATIVE_READERS = {
    "claude-code": ("Read", "Grep", "Glob", "Bash"),
    "omp": ("read", "grep", "glob", "bash"),
}
# Named-dispatch contract for omp/colony agents: the task tool takes `name`.
_COLONY_NAME_RE = re.compile(
    r"""(?:"name"\s*:\s*["']?([^"'\n]{1,128})["']?|[\s:]name\s*[=:]\s*["']?"""
    r"""([A-Za-z0-9_.\-]{2,64})["']?)"""
)
_COLONY_NAMES_RE = re.compile(r'"names":\s*"\[(.*?)\]"')

# Internal/URI-ish targets are tool plumbing, not repo edits; a write to
# agent://... or xd://mcp__... never counts toward the delegation denominator.
_COLONY_URI_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*:(?://|\\\\|_)")


_UUIDV7_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[0-9a-f]{4}-[0-9a-f]{12}$"
)


def _colony_classify_harness(session_names, session_id=None):
    """claude-code vs omp from EACH SESSION's tool-name casing (the one
    property both telemetry paths preserve). Claude Code names its bare
    builtins Capitalized (Bash, Read, Agent, ToolSearch); omp names the same
    tools lowercase (bash, read, task, write) and records ctx_* builtins
    lowercase. MCP tool names are always lowercase on both sides
    (mcp__lean-ctx__ctx_search), so mcp__ rows carry no casing evidence and
    are ignored for classification, as are sessions whose window rows are all
    mcp rows (None). Sessions mixing evidence skew claude-code only if they
    show a Capitalized bare name (omp never emits one). Note: codex sessions
    also use lowercase names and are measured inside the omp class; they read
    through the same enforcement surfaces.

    A UUIDv7 session id (third group starts with 7) is omp's id scheme (Claude
    Code mints v4), so it decides first: omp sessions that log Capitalized
    Read/Bash were being counted as claude-code (533 of 580 in 14 days).

    Returns 'claude-code', 'omp', or None (unclassifiable)."""
    names = [n for n in session_names if n and not n.startswith("mcp__")]
    if names and _UUIDV7_RE.match(session_id or ""):
        return "omp"
    if any(n[:1].isupper() for n in names):
        return "claude-code"
    if names:
        return "omp"
    return None


def _colony_is_doc_path(path):
    """docs/ and .atlas/ targets are the orchestrator's own closeout writes
    (same carve-out as atlas_db.unsanctioned_inline_ops_since_last_dispatch:
    LIKE 'docs/%' OR '%/docs/%' OR '.atlas/%' OR '%/.atlas/%')."""
    if not path:
        return False
    p = path.replace("\\", "/")
    return p.startswith(("docs/", ".atlas/")) or "/docs/" in p or "/.atlas/" in p


def _colony_recover_path(tool_name, summary):
    """Pull a file path out of a (possibly truncated) input_summary.

    Claude Code Edit/Write carry file_path; omp write carries a bare `path`
    key; omp edit embeds the target in the patch header `[path#ANCHOR]`. None
    means the row shows no filesystem target at all (internal-URI callers
    return the URI instead, so _is_colony_repo_edit can reject it)."""
    if not summary:
        return None
    m = re.search(r'"file_path"\s*:\s*"([^"\n]+)"', summary)
    if m:
        return m.group(1)
    m = re.search(r'\{"path"\s*:\s*"([^"\n]+)"', summary)
    if m:
        return m.group(1)
    m = re.search(r"\[([^\[\]\n]+?)#[A-Za-z0-9]+\]", summary)
    if m:
        return m.group(1)
    return None


def _colony_is_repo_edit(tool_name, summary):
    """Is this edit/write row a non-docs REPO edit? Unknown-path rows count
    as edits (the same unknown-path-is-work rule the tripwire uses); writes
    to URIs (agent://, xd://...) and docs/.atlas/ targets do not."""
    if summary is None:
        return False  # only reachable with adversarial seeds; not an edit
    path = _colony_recover_path(tool_name, summary)
    if path is not None and _COLONY_URI_SCHEME_RE.match(path):
        return False
    return not (path is not None and _colony_is_doc_path(path))


# `lean-ctx -c '<cmd>'` runs <cmd> through lean-ctx's compressing shell: the
# Claude Code rewrite hook (updatedInput) and agents both produce it, and the
# transcript keeps the command as written, so a Bash/bash row whose command
# starts with it already travelled the ctx route.
_COLONY_LEAN_WRAP_RE = re.compile(r"^\s*(?:\S*/)?lean-ctx\s+-c\b")


def _colony_command(summary):
    """The bash `command` string from an input_summary, '' when none shows."""
    if not summary:
        return ""
    m = re.search(r'"command"\s*:\s*"((?:[^"\\]|\\.)*)', summary)
    if not m:
        return ""
    return m.group(1).replace('\\"', '"').replace("\\'", "'")


def _colony_is_ctx_call(tool_name, summary):
    """Any of the reachable ctx forms:
    1. an MCP call to lean-ctx or context-mode (mcp__lean-ctx__ctx_search,
       mcp__plugin_context-mode_context-mode__ctx_execute, ...),
    2. a bare builtin ctx_* name (omp records `ctx_search`/`ctx_read` as
       builtins once the MCP server's tools are reachable directly),
    3. an omp `write` into the eval harness to reach a ctx_* tool device
       (input_summary paths at xd://mcp__lean_ctx_... or
       xd://mcp__context_mode_...),
    4. a native shell tool whose command is wrapped in `lean-ctx -c`."""
    if tool_name.startswith("mcp__"):
        return "lean-ctx" in tool_name or "context-mode" in tool_name
    if tool_name.startswith("ctx_"):
        return True
    if tool_name == "write" and summary:
        return "xd://mcp__lean_ctx" in summary or "xd://mcp__context_mode" in summary
    if tool_name in ("Bash", "bash"):
        return bool(_COLONY_LEAN_WRAP_RE.match(_colony_command(summary)))
    return False


# Shell writes that change a repo file: `sed -i`, `tee <file>`, and `>`/`>>`
# redirects. Same idea as omp/delegation.ts's git-snapshot gate, but read from
# the command text because the miner only has the transcript.
_COLONY_SED_INPLACE_RE = re.compile(r"\bsed\b[^|;&]*?\s-[A-Za-z]*i")
_COLONY_TEE_RE = re.compile(r"\btee\b((?:\s+-[A-Za-z]+)*)\s+([^\s|;&<>]+)")
_COLONY_REDIRECT_RE = re.compile(r"(?<![&0-9<>])(?<!\d)>>?\s*([^\s|;&<>()]+)")


def _colony_write_target_is_repo(path):
    """A shell write target that counts as a repo edit: not a device/fd, not
    scratch space, not docs/.atlas closeout writes."""
    path = path.strip("'\"")
    if not path or path.startswith(("&", "/dev/", "/tmp/", "/private/tmp/", "/var/")):
        return False
    if path.startswith(("$TMPDIR", "${TMPDIR")):
        return False
    return not _colony_is_doc_path(path)


def _colony_is_shell_edit(command):
    """Does this bash command edit a non-docs repo file through the shell?"""
    if not command:
        return False
    command = re.sub(r"^\s*(?:\S*/)?lean-ctx\s+-c\s+", "", command)
    sed = _COLONY_SED_INPLACE_RE.search(command)
    if sed:
        # sed -i edits its last file operand; take the final word of the sed
        # segment. No visible operand (truncated summary) counts as an edit.
        seg = re.split(r"[|;&]", command[sed.start() :])[0]
        words = [w.strip("'\"") for w in seg.split() if not w.startswith("-")]
        operand = words[-1] if len(words) > 2 else None
        return True if operand is None else _colony_write_target_is_repo(operand)
    for m in _COLONY_TEE_RE.finditer(command):
        if _colony_write_target_is_repo(m.group(2)):
            return True
    for m in _COLONY_REDIRECT_RE.finditer(command):
        if _colony_write_target_is_repo(m.group(1)):
            return True
    return False


def _colony_named_dispatch_stats(rows):
    """(rate, text) over dispatch input_summaries: a dispatch is 'named' when
    its visible summary carries a non-empty `name` (token or JSON key),
    'uncounted' when NULL, or visible-only-truncated (>= cap, so the name
    argument could hide beyond the cap), or 'not named' when the summary is
    short enough to be complete and shows no name token. Rate is
    named/(named + not named); any uncountable row makes the summary carry
    the caveat, and zero countable rows report 'unknown', never 0."""
    named = not_named = uncountable = 0
    for summary in rows:
        s = (summary or "").strip()
        batch = _COLONY_NAMES_RE.search(s)
        if batch:
            # Batched omp `task`: ingest lifts per-item names into `names`
            # (first key, so it survives the cap). Named only if every item is.
            entries = re.findall(r'\\"(.*?)\\"', batch.group(1))
            if entries and all(e.strip() for e in entries):
                named += 1
            else:
                not_named += 1
            continue
        m = _COLONY_NAME_RE.search(s)
        val = (m.group(1) if m and m.group(1) else None) or (
            m.group(2) if m and m.group(2) else None
        )
        if val:
            named += 1
        elif not s or len(s) >= COLONY_INPUT_SUMMARY_CAP:
            uncountable += 1
        else:
            not_named += 1
    determinable = named + not_named
    rate = (named / determinable) if determinable else None
    total = named + not_named + uncountable
    if total == 0:
        text = "no dispatches"
    elif determinable == 0:
        text = (
            f"unknown ({total} dispatch summary/ies NULL or truncated, "
            "so a name argument cannot be ruled in or out)"
        )
    else:
        text = f"{named}/{determinable} named"
        if uncountable:
            text += f" ({uncountable} more with NULL/truncated summaries excluded)"
    return rate, text


def mine_colony_adherence(conn, root, window_days=None, min_sessions=None):
    """Behavioral check: is the colony contract actually binding per harness?

    Three measurements over main-thread (is_sidechain=0) tool_calls in the
    recency window, each session classified claude-code vs omp by tool-name
    casing (see _colony_classify_harness):
      native_reader_share -- native Read/Grep/Glob/Bash against the ctx_*
        routes that should have carried them (lean-ctx/context-mode MCP,
        bare ctx_* builtins, omp writes into xd://mcp tools). The CLAUDE.md
        lean-ctx contract forbids native Grep/Glob in docs/ projects; the
        share must sit at COLONY_NATIVE_SHARE_MAX or below.
      delegation_rate -- of sessions that edited non-docs repo files, the
        share that also dispatched a subagent (Agent/Task/task).
      named_dispatch_rate -- dispatches whose input_summary carries a
        non-empty `name`, informative only (it never fires a finding;
        truncated summaries report 'unknown' rather than 0).
    One finding per harness when native_reader_share > 0.5 or
    delegation_rate < 0.8, naming the enforcement surface for that harness
    (claude-code: dispatch_tripwire + completion_gate; omp: whether the
    plugins/atlas/omp extension is loaded). Silent under COLONY_MIN_SESSIONS
    sessions of that harness in the window."""
    window_days = window_days or RECENT_WINDOW_DAYS
    min_sessions = min_sessions if min_sessions is not None else COLONY_MIN_SESSIONS
    rows = conn.execute(
        "SELECT session_id, tool_name, input_summary FROM tool_calls "
        "WHERE is_sidechain=0 AND ts > strftime('%s','now', ?) "
        "AND tool_name IS NOT NULL AND COALESCE(denied,0)=0 "
        # Zero-prompt session_logs rows are worker/subagent transcripts that
        # cannot dispatch (464 of ~540 non-delegating omp edit sessions in 14
        # days); holding them to the lead contract inflated the shortfall.
        "AND session_id NOT IN (SELECT session_id FROM session_logs "
        "WHERE COALESCE(user_prompt_count,0)=0)",
        (f"-{window_days} days",),
    ).fetchall()
    sessions = {}
    for sid, tool_name, summary in rows:
        s = sessions.setdefault(sid, {"names": [], "rows": []})
        s["names"].append(tool_name)
        s["rows"].append((tool_name, summary))

    per = {}
    for sid, s in sessions.items():
        harness = _colony_classify_harness(s["names"], sid)
        if harness is None:
            continue  # mcp-only session: no casing evidence, not measured
        agg = per.setdefault(
            harness,
            {
                "sessions": 0,
                "native": 0,
                "ctx": 0,
                "repo_edit_sids": set(),
                "dispatch_sids": set(),
                "dispatch_summaries": [],
                "main_edits": 0,
                "shell_edits": 0,
            },
        )
        agg["sessions"] += 1
        for tool_name, summary in s["rows"]:
            if _colony_is_ctx_call(tool_name, summary):
                agg["ctx"] += 1
            elif tool_name in _COLONY_NATIVE_READERS[harness]:
                agg["native"] += 1
            is_edit = tool_name in _COLONY_EDIT_TOOLS and _colony_is_repo_edit(
                tool_name, summary
            )
            is_shell_edit = tool_name in ("Bash", "bash") and _colony_is_shell_edit(
                _colony_command(summary)
            )
            if is_edit or is_shell_edit:
                agg["repo_edit_sids"].add(sid)
                agg["main_edits"] += 1
                agg["shell_edits"] += 1 if is_shell_edit else 0
            if tool_name in _COLONY_DISPATCH_TOOLS:
                agg["dispatch_sids"].add(sid)
                agg["dispatch_summaries"].append(summary)

    out = MinerResult()
    for harness, agg in per.items():
        n = agg["sessions"]
        if n < min_sessions:
            continue  # not measured: too little data is not "fixed"
        denom = len(agg["repo_edit_sids"])
        delegated = len(agg["repo_edit_sids"] & agg["dispatch_sids"])
        delegation_rate = (delegated / denom) if denom else None
        reader_denom = agg["native"] + agg["ctx"]
        native_share = (agg["native"] / reader_denom) if reader_denom else None
        named_rate, named_text = _colony_named_dispatch_stats(agg["dispatch_summaries"])
        out.evaluated.add(harness)
        excess = 0.0
        if native_share is not None and native_share > COLONY_NATIVE_SHARE_MAX:
            excess += native_share - COLONY_NATIVE_SHARE_MAX
        if delegation_rate is not None and delegation_rate < COLONY_DELEGATION_MIN:
            excess += COLONY_DELEGATION_MIN - delegation_rate
        if excess <= 0:
            # Measured and within contract: only a quiet-window note rides in
            # evidence; mine() keeps or resolves open findings via `evaluated`.
            continue
        if harness == "omp":
            surface = (
                "Confirm the plugins/atlas/omp extension is loaded "
                "(plugins/atlas/omp/index.ts gates native grep/glob on "
                "lean-ctx/context-mode being reachable) and that colony "
                "dispatches stay named."
            )
            target = "plugins/atlas/omp/index.ts"
        else:
            surface = (
                "Check the native-Grep/Glob deny in "
                "plugins/atlas/hooks/dispatch_tripwire.py and the dispatch/"
                "completion enforcement in plugins/atlas/hooks/completion_gate.py."
            )
            target = "plugins/atlas/hooks/dispatch_tripwire.py"
        detail = (
            f"{harness}: native_reader_share="
            f"{'n/a' if native_share is None else f'{native_share:g}'} "
            f"({agg['native']}/{reader_denom} reader-route calls), "
            f"delegation_rate="
            f"{'n/a' if delegation_rate is None else f'{delegation_rate:g}'} "
            f"({delegated}/{denom} non-docs edit sessions dispatched; "
            f"{agg['main_edits']} main-thread edit(s), "
            f"{agg['shell_edits']} via shell), "
            f"named_dispatch_rate={named_text} "
            f"({n} sessions in the last {window_days} days)."
        )
        out.append(
            _finding(
                dimension="colony adherence",
                severity="MED" if excess >= 0.3 else "LOW",
                title=(
                    f"{harness} sessions run native readers / dispatch "
                    "outside the colony contract"
                ),
                detail=detail,
                proposed_action=surface,
                target_path=target,
                key=harness,
                metric_value=excess,
                native_reader_share=native_share,
                delegation_rate=delegation_rate,
                named_dispatch_rate=named_rate
                if named_rate is not None
                else named_text,
                native_calls=agg["native"],
                ctx_calls=agg["ctx"],
                sessions=n,
                main_thread_edits=agg["main_edits"],
                shell_edits=agg["shell_edits"],
                edit_sessions=denom,
            )
        )
    return out


# --- turn quality (TypeSafe-scored replies; see docs/architecture/atlas-turn-scoring.md) ---
# Tunable: fraction of scored turns that must hit a failure before a finding
# is emitted. Conservative on purpose; raise to quiet a noisy judgment.
TURN_QUALITY_DEFAULT_THRESHOLD = 0.25
TURN_QUALITY_THRESHOLDS = {}  # judgment id -> override of the default
NOUL_HIGH = 0.7  # noul probability counted as "yes" (hit=high judgments)
NOUL_LOW = 0.35  # noul probability counted as "no" (hit=low judgments)
HEADER_RATE_MIN = 0.8  # header_present rate below this -> finding
BANNED_PUNCT_RATE_MAX = 0.10  # share of replies with banned glyphs
# Agents whose sessions are shown the atlas output style, i.e. the ones the
# deterministic header_present / banned_punct metrics can fairly be held to.
HEADER_SCORED_AGENTS = frozenset({"claude", "omp"})


def _turn_hit(spec, row):
    """Did this scored row hit its judgment's failure direction? Score levels
    are 0-based and the stored value is probability-weighted, so the top level
    is round(value) == len(criteria) - 1."""
    value = row["value"]
    if value is None:
        return False
    if spec["type"] == "score":
        return round(value) >= len(spec["criteria"]) - 1
    if spec.get("hit") == "low":
        return value <= NOUL_LOW
    return value >= NOUL_HIGH


def mine_turn_quality(conn, root, window_days=None, min_turns=20):
    """Behavioral check: model-scored reply failures from turn_scores.

    One finding per (judgment[, project]) whose hit rate exceeds its
    threshold, each naming the atlas surface to fix (JUDGMENTS[j]['surface']).
    Predictive value -- P(next_turn_correction | hit) vs P(... | not hit) --
    rides in the detail so noise judgments are visible. Deterministic metrics
    (header_present, banned_punct) yield style-compliance findings. metric_value
    is always a rate where lower is better, so remeasure() needs no special
    casing. Judgments need min_turns scored turns in the window (per scope)."""
    import turn_scoring

    window_days = window_days or RECENT_WINDOW_DAYS
    cur = conn.execute(
        "SELECT t.session_id, t.message_uuid, t.judgment, t.kind, t.value, "
        "t.label, COALESCE(p.name, p.root_path, '(unknown)'), "
        "COALESCE(s.agent, 'claude'), t.ts "
        "FROM turn_scores t "
        "LEFT JOIN session_logs s ON s.session_id = t.session_id "
        "LEFT JOIN projects p ON p.id = s.project_id "
        "WHERE t.ts > strftime('%s','now', ?) ORDER BY t.ts",
        ("-%d days" % window_days,),
    )
    rows = [
        dict(
            zip(
                (
                    "sid",
                    "uuid",
                    "j",
                    "kind",
                    "value",
                    "label",
                    "project",
                    "agent",
                    "ts",
                ),
                r,
            )
        )
        for r in cur.fetchall()
    ]
    by_j = {}
    for r in rows:
        # header_present / banned_punct measure compliance with the atlas
        # output style, so they are only meaningful for a harness that
        # delivers it: Claude Code (force-for-plugin output style) and omp
        # (omp/style.ts renders the same output-styles/atlas-orchestrator.md
        # into the main session's system prompt). Codex sessions are mirrored
        # by the codex adapter but this plugin has no codex surface, so no
        # style ever reaches them and every codex reply would read as 100%
        # non-compliant. Any harness not listed in HEADER_SCORED_AGENTS is
        # skipped for the same reason: no proof the style reaches it.
        if (
            r["j"] in ("header_present", "banned_punct")
            and r["agent"] not in HEADER_SCORED_AGENTS
        ):
            continue
        by_j.setdefault(r["j"], []).append(r)

    ntc = {
        (r["sid"], r["uuid"]): _turn_hit(
            turn_scoring.JUDGMENTS["next_turn_correction"], r
        )
        for r in by_j.get("next_turn_correction", [])
        if "next_turn_correction" in turn_scoring.JUDGMENTS
    }

    # Deterministic ground truth, independent of Jev: the next real user prompt
    # after a scored reply carries a regex `user_correction` signal. Comparing a
    # Jev judgment only against Jev's own next_turn_correction is circular.
    gt = {}
    sids = {r["sid"] for r in rows}
    for sid in sids:
        prompts = conn.execute(
            "SELECT uuid, ts FROM user_prompts WHERE session_id=? AND ts IS NOT NULL "
            "ORDER BY ts",
            (sid,),
        ).fetchall()
        corrected = {
            u
            for (u,) in conn.execute(
                "SELECT message_uuid FROM signals WHERE session_id=? "
                "AND signal_type='user_correction'",
                (sid,),
            )
        }
        for r in rows:
            if r["sid"] != sid or (sid, r["uuid"]) in gt or r["ts"] is None:
                continue
            nxt = next((u for u, ts in prompts if ts > r["ts"]), None)
            if nxt is not None:
                gt[(sid, r["uuid"])] = nxt in corrected

    def split(truth, hits):
        """(P(corr|hit), n_hit, P(corr|not hit), n_not) over turns that have a
        verdict in `truth`; None where a side is empty."""
        a = [truth[k] for k, h in hits.items() if h and k in truth]
        b = [truth[k] for k, h in hits.items() if not h and k in truth]
        return (
            sum(a) / len(a) if a else None,
            len(a),
            sum(b) / len(b) if b else None,
            len(b),
        )

    def predictive(j, hits):
        return split(ntc, hits)

    def fmt(p):
        return "n/a" if p is None else f"{p:.0%}"

    out = MinerResult()
    for j, spec in turn_scoring.JUDGMENTS.items():
        jr = by_j.get(j, [])
        hits = {(r["sid"], r["uuid"]): _turn_hit(spec, r) for r in jr}
        pred = predictive(j, hits) if j != "next_turn_correction" else None
        pred_gt = split(gt, hits)

        # Zero validity: the next-turn ground truth is measured on both sides and
        # hit turns are no likelier to be corrected, and Jev's own agreement shows
        # no lift either. Such a judgment cannot be told apart from noise.
        def _lift(p):
            return p[1] > 0 and p[3] > 0 and p[0] > p[2]

        zero_validity = (
            pred_gt[1] > 0
            and pred_gt[3] > 0
            and not _lift(pred_gt)
            and not (pred and _lift(pred))
        )
        scopes = [(None, jr)]
        for proj in sorted({r["project"] for r in jr}):
            scopes.append((proj, [r for r in jr if r["project"] == proj]))
        for proj, sub in scopes:
            n = len(sub)
            if n < min_turns:
                continue  # not measured: too little data is not "fixed"
            out.evaluated.add(f"{j}:{proj}" if proj else j)
            hit_rows = [r for r in sub if hits[(r["sid"], r["uuid"])]]
            rate = len(hit_rows) / n
            if zero_validity:
                continue  # no finding and no remeasurable value: never a regression
            out.values[f"{j}:{proj}" if proj else j] = rate
            if not spec.get("validated", True):
                continue  # scored and stored, but shown not to measure what it names
            threshold = TURN_QUALITY_THRESHOLDS.get(j, TURN_QUALITY_DEFAULT_THRESHOLD)
            if rate <= threshold:
                continue
            examples = [[r["sid"], r["uuid"]] for r in hit_rows[:3]]
            scope = f" in {proj}" if proj else ""
            detail = (
                f"{len(hit_rows)}/{n} scored replies{scope} hit '{j}' "
                f"({rate:.0%}, threshold {threshold:.0%}) in the last "
                f"{window_days} days."
            )
            if pred:
                detail += (
                    f" Predictive value (window-wide): P(next-turn correction | hit)="
                    f"{fmt(pred[0])} (n={pred[1]}) vs | not hit={fmt(pred[2])} "
                    f"(n={pred[3]}) per Jev's next_turn_correction (model agreement)."
                )
            detail += (
                f" Ground truth (regex user_correction on the next prompt): "
                f"P(corr | hit)={fmt(pred_gt[0])} (n={pred_gt[1]}) vs | not hit="
                f"{fmt(pred_gt[2])} (n={pred_gt[3]}). A judgment that predicts "
                "neither is noise."
            )
            out.append(
                _finding(
                    dimension="reply quality",
                    severity="MED" if rate >= 2 * threshold else "LOW",
                    title=f"{j} hit in {rate:.0%} of replies{scope}",
                    detail=detail,
                    proposed_action=(
                        f"Read the example turns, then tighten the surface: "
                        f"{spec['surface']}. Baseline with --baseline after the "
                        "change and --remeasure later."
                    ),
                    target_path=spec["surface"],
                    key=f"{j}:{proj}" if proj else j,
                    metric_value=rate,
                    rate=rate,
                    n=n,
                    project=proj,
                    examples=examples,
                    predictive={
                        "p_corr_given_hit": pred[0],
                        "n_hit": pred[1],
                        "p_corr_given_not_hit": pred[2],
                        "n_not_hit": pred[3],
                    }
                    if pred
                    else None,
                    ground_truth={
                        "p_corr_given_hit": pred_gt[0],
                        "n_hit": pred_gt[1],
                        "p_corr_given_not_hit": pred_gt[2],
                        "n_not_hit": pred_gt[3],
                    },
                )
            )

    hdr = by_j.get("header_present", [])
    if len(hdr) >= min_turns:
        out.evaluated.add("metric:header_present")
        missing = [r for r in hdr if not r["value"]]
        miss_rate = len(missing) / len(hdr)
        out.values["metric:header_present"] = miss_rate
        if 1 - miss_rate < HEADER_RATE_MIN:
            out.append(
                _finding(
                    dimension="reply quality",
                    severity="MED",
                    title=f"status header missing in {miss_rate:.0%} of replies",
                    detail=(
                        f"header_present rate {1 - miss_rate:.0%} over {len(hdr)} "
                        f"replies in {window_days}d (min {HEADER_RATE_MIN:.0%}). "
                        "metric_value is the missing rate (lower is better)."
                    ),
                    proposed_action=(
                        "Check the header is injected and the output style is "
                        "active: style: Status header / hooks/session_boot.py"
                    ),
                    target_path="style: Status header / hooks/session_boot.py",
                    key="metric:header_present",
                    metric_value=miss_rate,
                    rate=miss_rate,
                    n=len(hdr),
                    examples=[[r["sid"], r["uuid"]] for r in missing[:3]],
                )
            )
    bp = by_j.get("banned_punct", [])
    if len(bp) >= min_turns:
        out.evaluated.add("metric:banned_punct")
        bad = [r for r in bp if (r["value"] or 0) > 0]
        rate = len(bad) / len(bp)
        out.values["metric:banned_punct"] = rate
        if rate > BANNED_PUNCT_RATE_MAX:
            out.append(
                _finding(
                    dimension="reply quality",
                    severity="LOW",
                    title=f"banned punctuation in {rate:.0%} of replies",
                    detail=(
                        f"{len(bad)}/{len(bp)} replies in {window_days}d contain "
                        "em/en dashes, curly quotes or the ellipsis glyph "
                        f"(max {BANNED_PUNCT_RATE_MAX:.0%})."
                    ),
                    proposed_action="Tighten the style: Characters",
                    target_path="style: Characters",
                    key="metric:banned_punct",
                    metric_value=rate,
                    rate=rate,
                    n=len(bp),
                    examples=[[r["sid"], r["uuid"]] for r in bad[:3]],
                )
            )
    return out


# How far back the recency-windowed miners look (missing-facets backlog,
# recurring friction). Lifetime counts can only grow, so a baseline taken from
# one can never be met however well the behavior improves.
RECENT_WINDOW_DAYS = 14

# A fixed (start, end) epoch window forced onto the windowed miners while a
# baseline or remeasure runs; None means "the last RECENT_WINDOW_DAYS up to now".
_MEASURE_WINDOW = None
_FAR_FUTURE = 4e12
# Miners whose metric honors _MEASURE_WINDOW. Others keep a sliding window, so
# no fixed window is stored for them.
WINDOWED_MINERS = {"recurring_friction", "tool_error_rate_high"}


def _window_bounds(window_days=None):
    """(start, end) epoch bounds, half-open [start, end), for a windowed miner."""
    if _MEASURE_WINDOW is not None:
        return _MEASURE_WINDOW
    return time.time() - (window_days or RECENT_WINDOW_DAYS) * 86400, _FAR_FUTURE


class MinerResult(list):
    """Findings list that also carries `evaluated`: the keys the miner had
    enough data to judge this run. mine() auto-resolves an open finding only
    when its key was evaluated and did not fire, so a quiet or thin window is
    never mistaken for a fix. Miners returning a plain list are never swept."""

    def __init__(self, *a):
        super().__init__(*a)
        self.evaluated = set()
        self.values = {}  # key -> current metric even when below threshold
        self.absent_is_zero = False  # a key with no value means a true count of 0


MINERS = {
    "memory_capture_silent_drop": mine_memory_capture_silent_drop,
    "doctor_hook_stale_verdicts": mine_doctor_hook_stale_verdicts,
    "gate_block_silences_capture": mine_gate_block_silences_capture,
    "facet_uningested_hardcoded_zero": mine_facet_uningested_hardcoded_zero,
    "inline_dispatch_ratio_high": mine_inline_dispatch_ratio,
    "verifier_coverage_low": mine_low_verifier_coverage,
    "tool_error_rate_high": mine_tool_error_rate,
    "cache_hit_ratio_low": mine_low_cache_hit,
    "recurring_friction": mine_recurring_friction,
    "gate_block_spike": mine_gate_block_spike,
    "colony_adherence": mine_colony_adherence,
    "turn_quality": mine_turn_quality,
}


# Miners look back 14 days; after that long, every row they read postdates the fix.
APPLIED_REOPEN_DAYS = 14


def mine(conn, root=None):
    """Run every registered miner, upsert each finding (fingerprint =
    '<miner>:<key>', so re-running updates rather than duplicates), and
    return {miner_name: finding_count}."""
    root = root or self_manifest()[0]
    counts = {}
    for name, fn in MINERS.items():
        try:
            found = fn(conn, root)
        except Exception as e:
            import atlas_faults

            atlas_faults.record(f"miner:{name}", e)
            counts[name] = f"error: {e}"
            continue
        emitted = set()
        for f in found:
            evidence = dict(f["evidence"])
            evidence["miner"] = name
            evidence["metric_value"] = f["metric_value"]
            fp = f"{name}:{f['key']}"
            emitted.add(fp)
            atlas_db.upsert_finding(
                conn,
                fp,
                dimension=f["dimension"],
                severity=f["severity"],
                title=f["title"],
                detail=f["detail"],
                evidence_json=json.dumps(evidence),
                proposed_action=f["proposed_action"],
                target_path=f["target_path"],
            )
            # A finding that fires again after auto-resolving is live again.
            conn.execute(
                "UPDATE findings SET status='open' WHERE fingerprint=? AND status='resolved'",
                (fp,),
            )
            # An applied fix that still fires once a whole miner window has passed
            # since it landed did not work: reopen it so --list-findings stops
            # reporting a false all-clear. applied_at is kept as history.
            conn.execute(
                "UPDATE findings SET status='open' WHERE fingerprint=? AND status='applied' "
                "AND applied_at IS NOT NULL AND applied_at < ?",
                (fp, time.time() - APPLIED_REOPEN_DAYS * 86400),
            )
        # Close only untriaged findings whose key the miner evaluated with
        # enough data and that no longer fire. Miners that do not report
        # `evaluated` are never swept; a user's accepted/rejected/applied/
        # verified verdict is never touched (status must be 'open').
        evaluated = getattr(found, "evaluated", None) or set()
        stale = [f"{name}:{k}" for k in evaluated if f"{name}:{k}" not in emitted]
        if getattr(found, "complete", False):
            stale += [
                r[0]
                for r in conn.execute(
                    "SELECT fingerprint FROM findings WHERE fingerprint LIKE ?",
                    (f"{name}:%",),
                )
                if r[0] not in emitted
            ]
        # 'accepted' counts as untriaged-by-fix too, but never while a fix is live.
        for fp in dict.fromkeys(stale):
            conn.execute(
                "UPDATE findings SET status='resolved', decided_at=? "
                "WHERE fingerprint=? AND status IN ('open','accepted') "
                "AND COALESCE(fix_state,'none') NOT IN "
                "('queued','running','verifying','ready')",
                (time.time(), fp),
            )
        conn.commit()
        counts[name] = len(found)
    return counts


NOT_REPRODUCED = "not_reproduced"
NOT_MEASURED = "not_measured"


def _finding_miner(finding):
    """Miner name recorded on a finding, or the fingerprint prefix."""
    try:
        evidence = json.loads(finding.get("evidence_json") or "{}")
    except (TypeError, ValueError):
        evidence = {}
    return evidence.get("miner") or (finding.get("fingerprint") or "").split(":", 1)[0]


def has_miner(finding):
    return _finding_miner(finding) in MINERS


def _measure(conn, finding, root=None, window=None):
    """(state, value). state: 'measured' (value is the miner's current number,
    whether or not it still fires), 'not_reproduced' (the miner ran clean but
    exposes no current value for this key -- below its min-data/threshold gate),
    or 'unknown' (miner unknown/errored: skip, never guess). `window` is a
    (start, end) epoch pair forced onto windowed miners."""
    global _MEASURE_WINDOW
    try:
        evidence = json.loads(finding.get("evidence_json") or "{}")
    except (TypeError, ValueError):
        return "unknown", None
    fn = MINERS.get(evidence.get("miner"))
    fingerprint = finding.get("fingerprint") or ""
    if not fn or ":" not in fingerprint:
        return "unknown", None
    key = fingerprint.split(":", 1)[1]
    prev = _MEASURE_WINDOW
    _MEASURE_WINDOW = window
    try:
        found = fn(conn, root or self_manifest()[0])
    except Exception as e:
        import atlas_faults

        atlas_faults.record(f"miner:{evidence.get('miner')}", e)
        return "unknown", None
    finally:
        _MEASURE_WINDOW = prev
    for f in found:
        if f["key"] == key:
            return "measured", f["metric_value"]
    value = (getattr(found, "values", None) or {}).get(key)
    if value is None and getattr(found, "absent_is_zero", False):
        value = 0.0
    if value is not None:
        return "measured", value
    return NOT_REPRODUCED, None


def measure_finding_metric(conn, finding, root=None, window=None):
    """Current headline metric of a finding, or None when it cannot be measured
    now (unknown/errored miner, or the miner no longer reports the key). A
    non-reproduction is NEVER scored 0.0: that read as 'improved'."""
    state, value = _measure(conn, finding, root, window)
    return value if state == "measured" else None


# Metrics / miner keys whose improvement direction is upward. Everything else a
# miner emits is a problem count/rate where lower is better.
HIGHER_IS_BETTER_METRICS = {"verifier_coverage", "cache_hit_ratio"}
HIGHER_IS_BETTER_KEYS = {"verifier_coverage_low", "cache_hit_ratio_low"}

# The unit each miner's metric_value is expressed in. A baseline is comparable
# only to a value in the same unit. Improvement notes carry `unit=<name>` for
# every non-raw metric; an unmarked baseline predates units and is "raw"
# (recurring_friction was a raw 14-day count before it became events per 100
# real sessions, so a raw 4 vs a per-100 4.0 is a different quantity).
RAW_UNIT = "raw"
SUPERSEDED = "superseded"
METRIC_UNITS = {"recurring_friction": "per100_sessions"}
_UNIT_RE = re.compile(r"\bunit=(\w+)")


def metric_unit(fingerprint):
    """Unit of the metric behind a finding fingerprint '<miner>:<key>'."""
    return METRIC_UNITS.get((fingerprint or "").split(":", 1)[0], RAW_UNIT)


def baseline_unit(note):
    m = _UNIT_RE.search(note or "")
    return m.group(1) if m else RAW_UNIT


def with_unit(note, unit):
    """`note` tagged with its metric unit (raw stays untagged)."""
    base = _UNIT_RE.sub("", note or "").strip()
    return base if unit == RAW_UNIT else f"{base} unit={unit}".strip()


DEFAULT_MEASURE_AFTER = 5  # runs before a baseline is due; the --after default


def supersede_unit_mismatch(conn, imp, finding, value):
    """If `imp`'s baseline unit differs from the miner's current unit, never
    compare: retire a still-pending row as 'superseded' and record a fresh
    baseline (`value`, in the current unit) linked to the same finding. Rows
    already carrying a real verdict keep it (it was valid in its own unit).
    Returns the new improvement id, or None when units already agree."""
    unit = metric_unit(finding.get("fingerprint"))
    if baseline_unit(imp.get("note")) == unit:
        return None
    pending = imp.get("remeasured_at") is None
    if pending:
        atlas_db.set_improvement_remeasure(conn, imp["id"], None, SUPERSEDED)
    return atlas_db.record_improvement(
        conn,
        imp["run_id"],
        imp.get("dimension"),
        str(value),
        imp.get("target"),
        with_unit(f"re-baselined, supersedes #{imp['id']}", unit),
        finding_id=imp.get("finding_id"),
        metric=imp.get("metric"),
        baseline_value=value,
        target_value=imp.get("target_value"),
        # A NULL source row (never scheduled) would leave the fresh baseline
        # never due; fall back to the CLI's --after default.
        measure_after_runs=imp.get("measure_after_runs") or DEFAULT_MEASURE_AFTER,
    )


def _supersede_stale_units(conn, root=None):
    """Re-baseline the latest improvement of every finding whose stored unit no
    longer matches its miner. Returns report rows (id, finding_id, baseline_unit,
    verdict, rebaselined_as, rebaselined_value)."""
    out = []
    for imp in atlas_db._rows(
        conn.execute(
            "SELECT * FROM improvements WHERE finding_id IS NOT NULL AND id IN "
            "(SELECT MAX(id) FROM improvements WHERE finding_id IS NOT NULL "
            "GROUP BY finding_id)"
        )
    ):
        finding = atlas_db.get_finding(conn, imp["finding_id"])
        if finding is None:
            continue
        if baseline_unit(imp.get("note")) == metric_unit(finding.get("fingerprint")):
            continue
        state, value = _measure(conn, finding, root=root)
        if state != "measured":
            continue  # nothing comparable to baseline with; leave it
        new_id = supersede_unit_mismatch(conn, imp, finding, value)
        row = atlas_db._rows(
            conn.execute("SELECT * FROM improvements WHERE id=?", (imp["id"],))
        )[0]
        out.append(
            dict(
                row,
                old_unit=baseline_unit(imp.get("note")),
                new_unit=metric_unit(finding.get("fingerprint")),
                rebaselined_as=new_id,
                rebaselined_value=value,
            )
        )
    return out


def remeasure_verdict(baseline, value, higher=False):
    """improved|no_change|regressed|no_baseline. Changes inside a noise band
    (max 0.01, 2% of baseline) are no_change, not float-equality artifacts."""
    if baseline is None:
        return "no_baseline"
    if abs(value - baseline) <= max(0.01, 0.02 * abs(baseline)):
        return "no_change"
    return "improved" if (value > baseline) == bool(higher) else "regressed"


def record_baseline(
    conn, finding_id, metric, target, run_id=0, after=DEFAULT_MEASURE_AFTER,
    note=None, root=None, now=None,
):
    """Record an improvement baseline for a finding. Returns (id, state):
    'baseline' (a measured baseline row, with its fixed before-window stored for
    windowed miners), 'not_measured' (the finding's metric has no miner: the row
    is recorded as not_measured at once, never left pending), or
    (None, 'not_reproducible') when the miner cannot reproduce a value now."""
    now = time.time() if now is None else now
    finding = atlas_db.get_finding(conn, finding_id)
    if finding is None:
        return None, "no_finding"
    if not has_miner(finding):
        imp_id = atlas_db.record_improvement(
            conn, run_id, finding["dimension"], None, str(target), note,
            finding_id=finding_id, metric=metric, target_value=target,
            ts=now, remeasured_at=now, verdict=NOT_MEASURED,
            verdict_reason=f"no miner for {metric}",
        )
        return imp_id, NOT_MEASURED
    win_len = atlas_db.IMPROVEMENT_WINDOW_DAYS * 86400
    windowed = _finding_miner(finding) in WINDOWED_MINERS
    window = (now - win_len, now) if windowed else None
    value = measure_finding_metric(conn, finding, root or self_manifest()[0], window)
    if value is None:
        return None, "not_reproducible"
    imp_id = atlas_db.record_improvement(
        conn, run_id, finding["dimension"], str(value), str(target),
        with_unit(note, metric_unit(finding.get("fingerprint"))),
        finding_id=finding_id, metric=metric, baseline_value=value,
        target_value=target, measure_after_runs=after, ts=now,
        baseline_window_start=window[0] if window else None,
        baseline_window_end=window[1] if window else None,
        measurable_at=now + win_len if window else None,
    )
    return imp_id, "baseline"


def remeasure(conn, root=None, now=None):
    """For every improvement due for remeasurement, recompute its metric and
    record improved|no_change|regressed|not_reproduced|no_baseline|not_measured.
    A row with a stored baseline window is measured against the window of the
    same length that starts where the baseline window ended, and only once that
    after-window has fully elapsed (before that it stays pending). Rows without
    a window keep the old rule (measure_after_runs runs elapsed). A finding
    the miner can no longer measure is 'not_reproduced' with a NULL value
    (never a fabricated 0.0); one with no miner at all is 'not_measured'.
    Direction: HIGHER_IS_BETTER_* improve by increasing."""
    now = time.time() if now is None else now
    updated = _supersede_stale_units(conn, root)
    for imp in atlas_db.pending_remeasures(conn):
        finding = (
            atlas_db.get_finding(conn, imp["finding_id"]) if imp["finding_id"] else None
        )
        if finding is None:
            continue  # nothing to remeasure against
        if not has_miner(finding):
            reason = f"no miner for {imp.get('metric') or _finding_miner(finding)}"
            atlas_db.set_improvement_remeasure(
                conn, imp["id"], None, NOT_MEASURED, now, reason=reason
            )
            updated.append(
                dict(imp, remeasured_value=None, verdict=NOT_MEASURED,
                     remeasured_at=now, verdict_reason=reason)
            )
            continue
        window = None
        b_start, b_end = imp.get("baseline_window_start"), imp.get("baseline_window_end")
        if (
            b_start is not None
            and b_end is not None
            and _finding_miner(finding) in WINDOWED_MINERS
        ):
            length = b_end - b_start
            if now < (imp.get("measurable_at") or b_end + length):
                continue  # after-window has not fully elapsed: pending
            window = (b_end, b_end + length)
        else:
            runs_since = conn.execute(
                "SELECT COUNT(*) FROM runs WHERE started_at > ?", (imp["ts"],)
            ).fetchone()[0]
            if runs_since < (imp["measure_after_runs"] or 0):
                continue  # not due yet
        state, value = _measure(conn, finding, root=root, window=window)
        if state == "unknown":
            continue  # leave pending rather than guess
        if state == NOT_REPRODUCED:
            verdict = NOT_REPRODUCED
        else:
            key = (finding.get("fingerprint") or "").split(":", 1)[-1]
            higher = (imp.get("metric") or "") in HIGHER_IS_BETTER_METRICS or (
                key in HIGHER_IS_BETTER_KEYS
            )
            verdict = remeasure_verdict(imp.get("baseline_value"), value, higher)
        remeasured_at = now
        atlas_db.set_improvement_remeasure(
            conn, imp["id"], value, verdict, remeasured_at,
            window_start=window[0] if window else None,
            window_end=window[1] if window else None,
        )
        imp = dict(
            imp, remeasured_value=value, verdict=verdict, remeasured_at=remeasured_at
        )
        updated.append(imp)
    return updated


def _day(ts):
    return time.strftime("%Y-%m-%d", time.gmtime(ts)) if ts is not None else "?"


def ledger_counts(conn):
    """Verdict counts of the improvement ledger. Rows still waiting on a window
    or run count are `pending`; not_measured is never folded into the others."""
    c = dict(improved=0, regressed=0, no_change=0, unmeasurable=0, not_measured=0, pending=0, other=0)
    for (v,) in conn.execute("SELECT verdict FROM improvements"):
        if v is None:
            c["pending"] += 1
        elif v in c:
            c[v] += 1
        else:
            c["other"] += 1
    return c


def format_ledger(conn):
    """Summary line plus, per regressed row, the metric, both windows and both
    values so a reader can check the verdict."""
    c = ledger_counts(conn)
    lines = [
        f"ledger: improved {c['improved']} / regressed {c['regressed']} / "
        f"no change {c['no_change']} / unmeasurable {c['unmeasurable']} / "
        f"not-measured {c['not_measured']} (pending {c['pending']})"
    ]
    for r in atlas_db._rows(
        conn.execute("SELECT * FROM improvements WHERE verdict='regressed' ORDER BY id")
    ):
        def win(a, b):
            return f"{_day(a)}..{_day(b)}" if a is not None else "sliding (not stored)"

        lines.append(
            f"  regressed #{r['id']} {r.get('metric')}: "
            f"before {win(r.get('baseline_window_start'), r.get('baseline_window_end'))} "
            f"= {r.get('baseline_value')}; "
            f"after {win(r.get('remeasure_window_start'), r.get('remeasure_window_end'))} "
            f"= {r.get('remeasured_value')}"
        )
    return "\n".join(lines)


def _project_dir():
    # SessionStart runs in the project cwd; CLAUDE_PROJECT_DIR wins when set.
    return atlas_paths.project_root(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())


def layout_checks(root):
    """Read-only warn-severity results: misplaced .atlas, docs naming, and the
    project-identity counts. Never writes."""
    out = []

    def add(cid, ok, detail, severity="warn"):
        out.append({"check": cid, "ok": ok, "detail": detail, "severity": severity})

    # A non-project root (HOME, Downloads, temp) is never walked and --fix
    # refuses it: report both checks as not applicable, never as passed or
    # as needing a --fix.
    refusal = doctor_layout.layout_refusal(root)
    if refusal:
        add("atlas-layout", True, f"not applicable (n/a): {refusal}")
        add("docs-naming", True, f"not applicable (n/a): {refusal}")
    else:
        found = doctor_layout.check_atlas_layout(root)
        add(
            "atlas-layout",
            not found,
            "all runtime state is at the project root"
            if not found
            else f"{len(found)} misplaced (--fix archives, never deletes):\n      "
            + "\n      ".join(doctor_layout.layout_summary(found)),
        )
        bad, naming_err = doctor_layout.docs_naming_status(root)
        if naming_err:
            add("docs-naming", False, f"docs naming lint could not run: {naming_err}", severity="warn")
        else:
            add(
                "docs-naming",
                not bad,
                "docs names conform"
                if not bad
                else f"{len(bad)} file(s) need renaming; run {fix_command()}",
            )
    missing, tagged = doctor_layout.project_memory_status(root)
    add(
        "project-memory",
        not (missing or tagged),
        f"{missing} terminal finding(s) without a .atlas/findings record, "
        f"{tagged} global memory entr(ies) tagged with this project"
        + (" (--fix migrates)" if missing or tagged else ""),
    )
    db = atlas_db.db_path()
    conn = _ro_conn(db) if os.path.exists(db) else None
    if conn is None:
        add("project-identity", True, "no atlas.db to inspect")
        return out
    try:
        counts, _rows = doctor_layout.check_project_identity(conn)
    except Exception as e:  # missing table on a very old DB
        add("project-identity", False, f"cannot inspect project identity: {e}", severity="warn")
        return out
    finally:
        conn.close()
    add(
        "project-identity",
        not (counts["git_subdir"] or counts["inside_atlas"]),
        f"{counts['git_subdir']} git-subdir, {counts['inside_atlas']} inside-.atlas "
        f"(--fix re-points runs/facets), {counts['worktree_temp']} worktree/temp, "
        f"{counts['missing']} missing-on-disk project row(s)",
    )
    return out


def hook_layout_notes(cwd):
    """SessionStart: report (never fix) .atlas layout, docs naming and project
    memory; only --fix moves anything. Returns printable lines; empty when clean.
    All notes share one line and one trailing `run <cmd>` (the hook prints it
    into the model context, so repeating the command three times is waste)."""
    lines = []
    try:
        line = doctor_layout.hook_layout(cwd, fix_hint=False)
        if line:
            lines.append(line)
        # --fix refuses a non-project root, so never advise it there
        refused = doctor_layout.layout_refusal(atlas_paths.project_root(cwd))
        n = 0 if refused else len(doctor_layout.docs_naming_violations(cwd))
        if n:
            lines.append(
                f"docs naming: {n} files need renaming"
            )
        miss, tagged = doctor_layout.project_memory_status(cwd)
        if miss or tagged:
            lines.append(
                f"project memory: {miss} finding(s) unrecorded, {tagged} global "
                f"memory entr(ies) to migrate"
            )
    except Exception as e:  # a hook never breaks the session
        import atlas_faults

        atlas_faults.record("atlas_doctor", e)
    return [f"{'; '.join(lines)}; run {fix_command()}"] if lines else []


def _fix_project_layout(root):
    for m in doctor_layout.fix_atlas_layout(
        doctor_layout.check_atlas_layout(root), root
    ):
        print(
            f"FIX: layout {m['status']}: {m['src']} -> {m['dest']} {m['reason']}".rstrip()
        )
    try:
        for old, new in doctor_layout.fix_docs_naming(root):
            print(f"FIX: docs rename: {old} -> {new}")
    except Exception as e:
        print(f"FIX: docs rename failed: {e}")
    try:
        for line in doctor_layout.fix_project_memory(root):
            print(f"FIX: {line}")
    except Exception as e:
        print(f"FIX: project memory failed: {e}")


def fix_layout_all(root):
    """--fix: archive stray .atlas, apply docs renames, re-point project rows.
    The project-scoped repairs are skipped, with the reason, when `root` is
    HOME or another non-project folder."""
    refusal = doctor_layout.layout_refusal(root)
    if refusal:
        print(f"FIX: layout repair skipped: {refusal}")
    else:
        _fix_project_layout(root)
    db = atlas_db.db_path()
    if os.path.exists(db):
        conn = atlas_db.connect()
        try:
            for old, new in doctor_layout.fix_project_identity(conn, db):
                print(f"FIX: project row {old} -> {new}")
        finally:
            conn.close()


# (table, column) pairs holding free text that may carry a secret or NPI. Paths
# that act as identity (session_logs.transcript_path) are deliberately absent.
REDACT_COLUMNS = (
    ("messages", "text"),
    ("messages", "thinking"),
    ("user_prompts", "text"),
    ("user_prompts", "norm"),
    ("tool_calls", "input_summary"),
    ("tool_calls", "error_snippet"),
    ("tool_calls", "target"),
    ("session_logs", "cwd"),
    ("session_logs", "git_branch"),
)
REDACT_MEMORY_TARGETS = ("memory", "project")  # MEMORY.md and PROJECT.md


def redact_history(conn, apply=False, batch=500):
    """Run atlas_memory.redact_secrets over text already stored in atlas.db and
    the memory files. Dry run unless apply=True. Each batch is one transaction
    (rolled back on error); rows are only written when redaction changes them,
    so a second run is a no-op. Returns {"table.column": rows_changed,
    "memory.entries": entries_changed}."""
    import atlas_memory

    counts = {}
    for table, column in REDACT_COLUMNS:
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        if column not in cols:
            continue
        changed, last = 0, 0
        while True:
            rows = conn.execute(
                f"SELECT rowid, {column} FROM {table} "
                f"WHERE rowid > ? AND {column} IS NOT NULL ORDER BY rowid LIMIT ?",
                (last, batch),
            ).fetchall()
            if not rows:
                break
            last = rows[-1][0]
            updates = [
                (new, rid)
                for rid, old in rows
                if isinstance(old, str)
                and (new := atlas_memory.redact_secrets(old)) != old
            ]
            changed += len(updates)
            if apply and updates:
                try:
                    conn.execute("BEGIN")
                    conn.executemany(
                        f"UPDATE {table} SET {column}=? WHERE rowid=?", updates
                    )
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise
        counts[f"{table}.{column}"] = changed

    entries_changed = 0
    for target in REDACT_MEMORY_TARGETS:
        path = atlas_memory._path_for(target)
        if not path.is_file():
            continue
        with atlas_memory._file_lock(path):
            entries = atlas_memory._read_file(path)
            fixed = [atlas_memory.redact_secrets(e) for e in entries]
            n = sum(1 for a, b in zip(entries, fixed) if a != b)
            entries_changed += n
            if apply and n:
                atlas_memory._write_file(path, fixed)
    counts["memory.entries"] = entries_changed
    return counts


def _status(r: dict) -> str:
    return "PASS" if r["ok"] else ("WARN" if r.get("severity") == "warn" else "FAIL")


def _not_applicable(r: dict) -> bool:
    """A passing check that did not run here: `skipped: ...`, `...; skipped`, `(n/a)`."""
    d = str(r.get("detail") or "")
    return bool(r["ok"]) and (d.startswith("skipped") or d.endswith("skipped") or "(n/a)" in d)


def render_report(
    results: list,
    failed: list,
    plugin: str,
    verbose: bool = False,
    width: int = 100,
    color: bool = False,
) -> list:
    """The human report: a title, FAIL rows, WARN rows, one folded line for the
    passing checks, one for the not-applicable ones (--verbose lists every row),
    then the verdict with the counts. Details wrap to `width` at the detail
    column; `color` wraps the mark and status word in ANSI, nothing else."""
    import textwrap

    reset = "\x1b[0m"

    def paint(code: str, text: str) -> str:
        return f"{code}{text}{reset}" if color else text

    red, yellow, green, dim, bold = "\x1b[31m", "\x1b[33m", "\x1b[32m", "\x1b[2m", "\x1b[1m"
    na = [r for r in results if _not_applicable(r)]
    passed = [r for r in results if _status(r) == "PASS" and not _not_applicable(r)]
    warns = [r for r in results if _status(r) == "WARN"]
    fails = [r for r in results if _status(r) == "FAIL"]
    check_w = 20
    lead = len("  ✗ FAIL  ") + check_w + 2
    detail_w = max(20, width - lead)

    def row(mark: str, word: str, code: str, r: dict) -> list:
        wrapped = textwrap.wrap(
            str(r.get("detail") or ""), width=detail_w, break_long_words=False, break_on_hyphens=False
        ) or [""]
        head = f"  {paint(code, f'{mark} {word}')}  {r['check']:{check_w}}  "
        out = [(head + wrapped[0]).rstrip()]
        out += [" " * lead + w for w in wrapped[1:]]
        return out

    def fold(text: str) -> list:
        return textwrap.wrap(
            text, width=width, initial_indent="  ", subsequent_indent="    ",
            break_long_words=False, break_on_hyphens=False,
        )

    lines = [f"Atlas doctor  ·  {plugin}", ""]
    for r in fails:
        lines += row("✗", "FAIL", red, r)
    for r in warns:
        lines += row("!", "WARN", yellow, r)
    if verbose:
        for r in results:
            if _status(r) == "PASS" and not _not_applicable(r):
                lines += row("✓", "PASS", green, r)
        for r in na:
            lines += row("·", "SKIP", dim, r)
    else:
        if passed:
            noun = "check passes" if len(passed) == 1 else "checks pass"
            summary = fold(f"✓ {len(passed)} {noun}: " + ", ".join(r["check"] for r in passed))
            summary[0] = summary[0].replace("✓", paint(green, "✓"), 1)
            lines += summary
        if na:
            lines.append(paint(dim, f"  · {len(na)} not applicable here; --verbose lists them"))
    tally = f"{len(passed)} pass, {len(warns)} warnings, {len(fails)} failures, {len(na)} not applicable"
    # A warning never fails the run, but "Healthy" above a WARN row misreports it (baseline D7): name the warnings.
    verdict = (
        f"{len(failed)} problem(s) need attention"
        if failed
        else f"{len(warns)} warning(s) to review"
        if warns
        else "Healthy"
    )
    lines += ["", f"{paint(bold, verdict)}  ·  {tally}"]
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description="atlas plugin health check")
    ap.add_argument("--fix", action="store_true", help="repair what CHECK finds")
    ap.add_argument(
        "--verbose", action="store_true", help="list every check, including the not-applicable ones"
    )
    ap.add_argument(
        "--hook",
        action="store_true",
        help="SessionStart mode: warn only, always exit 0",
    )
    ap.add_argument(
        "--update-check",
        action="store_true",
        help="background probe: record the published plugin version for the boot notice",
    )
    ap.add_argument(
        "--purge",
        action="store_true",
        help="purge atlas.db telemetry tables to the row cap and exit",
    )
    ap.add_argument(
        "--purge-cap",
        type=int,
        default=None,
        help=f"row cap for --purge (default: {TELEMETRY_ROW_CAP})",
    )
    ap.add_argument(
        "--purge-tmp-sessions",
        action="store_true",
        help="remove test/benchmark sessions whose transcript is under the OS "
        "temp dir (dry run unless --apply)",
    )
    ap.add_argument(
        "--apply",
        action="store_true",
        help="make --purge-tmp-sessions delete / --redact-history rewrite",
    )
    ap.add_argument(
        "--redact-history",
        action="store_true",
        help="run the secret/NPI redactor over messages, prompts, tool_calls, "
        "session_logs and memory files (dry run with counts unless --apply)",
    )
    ap.add_argument("--plugin", default="atlas")

    # --- self-improvement loop (the /atlas-doctor skill drives these) ---
    ap.add_argument(
        "--mine", action="store_true", help="run all finding miners and upsert results"
    )
    ap.add_argument(
        "--list-findings",
        action="store_true",
        help="print findings (optionally filtered by --status)",
    )
    ap.add_argument("--status", default=None, help="filter for --list-findings")
    ap.add_argument(
        "--set-status",
        nargs=2,
        metavar=("FINDING_ID", "STATUS"),
        help="transition a finding: " + "|".join(atlas_db.FINDING_STATUSES),
    )
    ap.add_argument(
        "--baseline",
        metavar="FINDING_ID",
        type=int,
        help="record an improvement baseline for an applied finding",
    )
    ap.add_argument("--metric", default=None, help="metric label for --baseline")
    ap.add_argument(
        "--target", type=float, default=None, help="target value for --baseline"
    )
    ap.add_argument(
        "--after",
        type=int,
        default=DEFAULT_MEASURE_AFTER,
        help="runs to wait before --remeasure is due (default: 5)",
    )
    ap.add_argument("--note", default=None, help="free-text note for --baseline")
    ap.add_argument(
        "--run-id", type=int, default=0, help="run id to attach --baseline to"
    )
    ap.add_argument(
        "--remeasure",
        action="store_true",
        help="remeasure every improvement due (measure_after_runs elapsed)",
    )
    ap.add_argument(
        "--ledger",
        action="store_true",
        help="print the improvement ledger counts and each regressed row's windows",
    )
    ap.add_argument(
        "--pending-facets",
        type=int,
        nargs="?",
        const=50,
        default=None,
        metavar="LIMIT",
        help="print facets rows pending LLM enrichment (default limit 50)",
    )
    ap.add_argument(
        "--enrich-facet",
        nargs=2,
        default=None,
        metavar=("SESSION_ID", "JSON"),
        help="write LLM-judged facet columns for one session and mark it enriched "
        "(enriched_at is set automatically unless the JSON supplies it), e.g. "
        '--enrich-facet abc123 \'{"primary_success":"...","brief_summary":"..."}\'',
    )
    ap.add_argument(
        "--json", action="store_true", help="machine-readable output for the above"
    )
    args = ap.parse_args(argv)

    if args.enrich_facet:
        session_id, payload = args.enrich_facet
        try:
            fields = json.loads(payload)
        except (json.JSONDecodeError, ValueError) as exc:
            print("--enrich-facet: JSON is not parseable: %s" % exc, file=sys.stderr)
            return 2
        if not isinstance(fields, dict) or not fields:
            print("--enrich-facet: expected a non-empty JSON object", file=sys.stderr)
            return 2
        unknown = sorted(set(fields) - set(atlas_db.FACET_COLUMNS))
        if unknown:
            print(
                "--enrich-facet: unknown facet column(s): %s" % unknown, file=sys.stderr
            )
            return 2
        conn = atlas_db.connect()
        atlas_db.init(conn)
        # enriched_at is what retires a row from --pending-facets; stamp it here
        # so a caller that only supplies the judged columns does not leave the
        # row pending forever. A caller-supplied value still wins.
        fields.setdefault("enriched_at", time.time())
        atlas_db.upsert_facet(conn, session_id, **fields)
        conn.close()
        print(json.dumps({"session_id": session_id, "written": sorted(fields)}))
        return 0

    if args.redact_history:
        conn = atlas_db.connect()
        atlas_db.init(conn)
        counts = redact_history(conn, apply=args.apply)
        conn.close()
        verb = "REDACTED" if args.apply else "WOULD REDACT (dry run; pass --apply)"
        print(f"{verb}: {json.dumps(counts)}")
        return 0

    if args.mine:
        conn = atlas_db.connect()
        atlas_db.init(conn)
        counts = mine(conn, self_manifest()[0])
        spike = gate_block_spike(conn)
        conn.close()
        print(json.dumps(counts, indent=2) if args.json else counts)
        # stderr under --json keeps stdout a single parseable document
        print(
            "gate_block spike: " + json.dumps(spike),
            file=sys.stderr if args.json else sys.stdout,
        )
        return 0

    if args.list_findings:
        conn = atlas_db.connect()
        atlas_db.init(conn)
        rows = atlas_db.list_findings(conn, status=args.status)
        conn.close()
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            for r in rows:
                print(
                    f"[{r['id']}] {r['status']:10} {r['severity']:4} "
                    f"{r['dimension']:24} {r['title']}"
                )
        return 0

    if args.set_status:
        try:
            finding_id, status = int(args.set_status[0]), args.set_status[1]
        except ValueError:
            print(f"--set-status: finding id must be an integer, got {args.set_status[0]!r}")
            return 2
        if status not in atlas_db.FINDING_STATUSES:
            print(
                f"--set-status: unknown status {status!r}; expected one of "
                + ", ".join(atlas_db.FINDING_STATUSES)
            )
            return 2
        conn = atlas_db.connect()
        atlas_db.init(conn)
        now = time.time()
        updated = atlas_db.set_finding_status(
            conn,
            finding_id,
            status,
            decided_at=now if status in ("accepted", "rejected") else None,
            applied_at=now if status == "applied" else None,
        )
        conn.close()
        if not updated:
            print(f"--set-status: no finding with id {finding_id}")
            return 1
        print(f"finding {finding_id} -> {status}")
        return 0

    if args.baseline is not None:
        if not args.metric or args.target is None:
            print("--baseline requires --metric and --target")
            return 2
        conn = atlas_db.connect()
        atlas_db.init(conn)
        finding = atlas_db.get_finding(conn, args.baseline)
        if finding is None:
            print(f"no finding with id {args.baseline}")
            conn.close()
            return 2
        imp_id, state = record_baseline(
            conn, args.baseline, args.metric, args.target, run_id=args.run_id,
            after=args.after, note=args.note, root=self_manifest()[0],
        )
        if state == "not_reproducible":
            print(
                f"finding {args.baseline}: metric not reproducible now; no baseline recorded"
            )
            conn.close()
            return 2
        row = atlas_db._rows(
            conn.execute("SELECT * FROM improvements WHERE id=?", (imp_id,))
        )[0]
        conn.close()
        if state == NOT_MEASURED:
            print(
                f"improvement {imp_id}: finding {args.baseline} not-measured "
                f"({row['verdict_reason']})"
            )
            return 0
        when = (
            f", measurable {_day(row['measurable_at'])} (before-window "
            f"{_day(row['baseline_window_start'])}..{_day(row['baseline_window_end'])})"
            if row.get("measurable_at") is not None
            else ""
        )
        print(
            f"improvement {imp_id}: finding {args.baseline} "
            f"baseline={row['baseline_value']} target={args.target} "
            f"(remeasure after {args.after} runs{when})"
        )
        return 0

    if args.ledger:
        conn = atlas_db.connect()
        atlas_db.init(conn)
        print(format_ledger(conn))
        conn.close()
        return 0

    if args.remeasure:
        conn = atlas_db.connect()
        atlas_db.init(conn)
        updated = remeasure(conn, self_manifest()[0])
        ledger_text = format_ledger(conn)
        conn.close()
        if args.json:
            print(json.dumps(updated, indent=2))
        else:
            for u in updated:
                if u.get("rebaselined_as"):
                    print(
                        f"improvement {u['id']} (finding {u['finding_id']}): baseline "
                        f"unit {u['old_unit']} -> {u['new_unit']}: "
                        f"re-baselined as #{u['rebaselined_as']} = "
                        f"{u['rebaselined_value']} (verdict {u['verdict'] or 'kept'})"
                    )
                    continue
                print(
                    f"improvement {u['id']} (finding {u['finding_id']}): "
                    f"{u['baseline_value']} -> {u['remeasured_value']} "
                    f"({u['verdict']})"
                )
            if not updated:
                print("no improvements due for remeasurement")
            print(ledger_text)
        return 0

    if args.pending_facets is not None:
        conn = atlas_db.connect()
        atlas_db.init(conn)
        rows = atlas_db.pending_facets(conn, limit=args.pending_facets)
        conn.close()
        print(json.dumps(rows, indent=2))
        return 0

    if args.purge_tmp_sessions:
        conn = atlas_db.connect()
        atlas_db.init(conn)
        counts = atlas_db.purge_tmp_sessions(conn, apply=args.apply)
        conn.close()
        verb = "DELETED" if args.apply else "WOULD DELETE (dry run; pass --apply)"
        print(f"{verb}: {json.dumps(counts)}")
        return 0

    if args.update_check:
        return run_update_check(args.plugin)

    if args.purge:
        # M21/M22: trim telemetry oldest-first to the cap and record the run.
        summary = purge_telemetry(row_cap=args.purge_cap or TELEMETRY_ROW_CAP)
        record_maintenance("purge", {"tables": summary})
        for table, s in summary.items():
            print(
                f"PURGE {table}: {s['before']} -> {s['after']} (dropped {s['dropped']})"
            )
        return 0

    global HOOK_MODE
    if args.hook and not args.fix:
        if _hook_stamp_fresh(args.plugin):
            return 0
        HOOK_MODE = True
    try:
        results, ctx = run_checks(args.plugin)
    except Exception as e:
        if not args.hook:
            raise
        import atlas_faults

        atlas_faults.record("atlas_doctor", e)
        record_hook_verdict(args.plugin, [{"check": "run_checks"}])
        return 0
    finally:
        HOOK_MODE = False  # the light mode covers only the first run_checks
    failed = [r for r in results if not r["ok"] and r.get("severity") != "warn"]

    if args.fix and failed:
        for a in apply_fixes(ctx, args.plugin):
            print(f"FIX: {a}")
        results, ctx = run_checks(args.plugin)  # VERIFY
        failed = [r for r in results if not r["ok"] and r.get("severity") != "warn"]

    if args.fix:
        # own branch: the check is severity "warn", so `failed` never holds it
        for a in quarantine_omp_orphans(args.plugin):  # warn-only drift: apply_fixes may not have run
            print(f"FIX: {a}")
        print(f"FIX: {fix_context_tooling()}")
        for line in fix_display():
            print(f"FIX: {line}")
        results = [r for r in results if not r["check"].startswith("display-")]
        results += display_checks(plugin_name=args.plugin)  # VERIFY the display fixes
        for line in fix_claude_settings():
            print(f"FIX: {line}")
        results = [r for r in results if r["check"] != "claude-settings"]
        results.append(claude_settings_check())  # VERIFY the settings merge
        fix_layout_all(_project_dir())

    if not args.hook:
        results = results + layout_checks(_project_dir())

    if (args.hook or args.fix) and ctx.get("new_state"):
        try:
            _save_json(STATE_PATH, ctx["new_state"])
        except OSError as e:
            import atlas_faults

            atlas_faults.record("atlas_doctor", e)

    if args.hook:
        for line in hook_layout_notes(_project_dir()):
            print(line)
        record_hook_verdict(args.plugin, failed)
        detail = "; ".join(f"{r['check']}: {r['detail']}" for r in failed)
        sig = hashlib.sha256(detail.encode()).hexdigest()[:16] if failed else None
        due, prev_t = _hook_warn_due(args.plugin, sig) if failed else (False, None)
        _hook_stamp_write(args.plugin, not failed, sig, prev_t)
        if failed and due:
            print(
                f"ATLAS-DOCTOR WARNING: {args.plugin} plugin is unhealthy - "
                + detail
                + f". {recommended_remedy(failed, ctx, args.plugin)}"
                + (", then /reload-plugins." if _harness() == "claude" else ".")
            )
        return 0

    width = min(shutil.get_terminal_size((100, 24)).columns, 120)
    color = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
    for line in render_report(
        results, failed, args.plugin, verbose=args.verbose, width=width, color=color
    ):
        print(line)
    return 0 if not failed else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        if "--hook" in sys.argv:  # never crash a hook chain; leave a trace
            import atlas_faults

            atlas_faults.record("atlas_doctor", e)
            sys.exit(0)
        print(f"atlas_doctor internal error: {e}")
        sys.exit(2)
