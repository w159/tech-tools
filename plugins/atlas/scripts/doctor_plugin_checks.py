"""Plugin install checks: update probes, deprecated assets, wiring, output style,
context tooling and the omp bridge.

Split out of atlas_doctor.py; behavior unchanged. Names owned by atlas_doctor.py (and any
name tests patch there) are read through `ad` at call time so patches keep working.
"""

import ast
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

import atlas_db
import doctor_layout
from doctor_entry import ad
from doctor_maintenance import cap_trash_dirs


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
        os.path.join(os.path.dirname(ad.PLUGINS_DIR), "settings.json"),
        os.path.join(project, ".claude", "settings.json"),
        os.path.join(project, ".claude", "settings.local.json"),
    ):
        try:
            val = ad._load_json(path)["extraKnownMarketplaces"][mkt_name]["autoUpdate"]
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
        url = ad._git(["remote", "get-url", "origin"], clone).stdout.strip()
        local = ad._git(["rev-parse", "HEAD"], clone).stdout.strip()
        if not url or not local:
            return out
        out["local"] = local
        out["repo"] = ad.norm_repo(url) if re.match(r"^(?:[a-z+]+://)?(?:[^@/]+@)?github\.com[:/]", url, re.I) else ""
        out["remote"] = ad._ls_remote_head(url)
        if not out["remote"]:
            out["state"] = "offline"
            return out
        out["state"] = "fresh" if out["remote"] == local else "stale"
        if out["state"] == "stale" and out["repo"]:
            out["published"] = ad._published_plugin_version(out["repo"], plugin_name)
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
    if ad.HOOK_MODE:  # SessionStart must stay network-free; the boot notice covers this case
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
            installed = ad._load_json(os.path.join(ad.PLUGINS_DIR, "installed_plugins.json"))
            markets = ad._load_json(os.path.join(ad.PLUGINS_DIR, "known_marketplaces.json"))
        except (OSError, ValueError):
            return 0  # no registry yet (or a corrupt one): nothing to compare, and not a fault
        key, reg = ad.find_registration(installed, plugin_name)
        if not reg or not key:
            return 0
        mkt_name = key.split("@", 1)[1]
        mkt = markets.get(mkt_name, {})
        if mkt.get("source", {}).get("source") == "directory":
            return 0
        clone = mkt.get("installLocation", "")
        probe = update_probe(clone, plugin_name)
        if probe["state"] == "fresh":
            published = ad.marketplace_plugin_version(clone, plugin_name)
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
        manifest = ad._load_json(path)
        claude = ad._load_json(os.path.join(ip, ".claude-plugin", "plugin.json"))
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
    claude_home = os.path.dirname(os.path.realpath(ad.PLUGINS_DIR))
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
        blob = ad._load_json(hooks_file)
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
        data = ad._load_json(path) if os.path.isfile(path) else {}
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
    hooks_dir = os.path.join(os.path.dirname(os.path.abspath(ad.__file__)), "..", "hooks")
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




def _repo_root(cwd):
    """git toplevel of cwd, or cwd itself outside a work tree."""
    try:
        r = ad._git(["rev-parse", "--show-toplevel"], cwd)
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
    root = root_path or ad._repo_root(os.getcwd())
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




CONTEXT_TOOLS = ("claude-mem", "context-mode", "lean-ctx", "ponytail")


def _norm_tool(name):
    return str(name).lower().replace("_", "-")


def check_mcp_servers(claude_json=None, plugins_dir=None):
    """(ok, detail): are claude-mem, context-mode, lean-ctx and ponytail registered?

    Reads what Claude Code reads, never $PATH: user and per-project `mcpServers` in
    ~/.claude.json, each installed plugin's name and its .mcp.json. A tool counts as
    registered when its name appears in one of those. When no config can be read the
    answer is "not identified in this pass" and ok, so a fresh box never fails on it."""
    claude_json = claude_json or os.path.join(
        os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~"), ".claude.json"
    )
    plugins_dir = plugins_dir or ad.PLUGINS_DIR
    names, readable = set(), False

    def servers_of(doc):
        s = doc.get("mcpServers") if isinstance(doc, dict) else None
        return s if isinstance(s, dict) else {}

    try:
        doc = ad._load_json(claude_json)
        readable = isinstance(doc, dict)
        names.update(servers_of(doc))
        for proj in (doc.get("projects") or {}).values() if readable else ():
            names.update(servers_of(proj))
    except Exception:
        pass  # unreadable or absent: fall through to the plugin registry
    try:
        installed = ad._load_json(os.path.join(plugins_dir, "installed_plugins.json"))
        for key, entries in (installed.get("plugins") or {}).items():
            readable = True
            names.add(key.split("@")[0])
            for e in entries if isinstance(entries, list) else ():
                mcp = os.path.join(str((e or {}).get("installPath") or ""), ".mcp.json")
                if os.path.isfile(mcp):
                    names.update(servers_of(ad._load_json(mcp)))
    except Exception:
        pass
    if not readable:
        return True, "Claude MCP config not found or unreadable: not identified in this pass"
    have = {_norm_tool(n) for n in names}
    missing = [t for t in CONTEXT_TOOLS if not any(t in h for h in have)]
    if not missing:
        return True, "registered: " + ", ".join(CONTEXT_TOOLS)
    return (
        False,
        "not registered as an MCP server or plugin: " + ", ".join(missing)
        + "; install per install.md Stage 1 (--fix cannot register them)",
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

        root = root_path or ad._repo_root(os.getcwd())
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
    root = root_path or ad._repo_root(os.getcwd())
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
        os.path.dirname(os.path.dirname(os.path.abspath(ad.__file__))),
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
    return os.path.join(os.path.dirname(os.path.dirname(ad.PLUGINS_DIR)), ".omp", "plugins")




def check_omp_bridge(plugin_name, version):
    """(ok, detail, severity): can omp actually reach this plugin's bridge, and is it the
    same version? Pass rows carry severity "info" (severity only ranks failures). n/a (ok) when omp does not carry the plugin at all. A version skew with a
    reachable install is only a warning (a restart or upgrade fixes it); an unreadable
    registry or missing bridge files are failures."""
    reg_path = os.path.join(ad._omp_plugins_dir(), "installed_plugins.json")
    if not os.path.exists(reg_path):
        return True, "omp not installed (n/a)", "info"
    try:
        key, reg = ad.find_registration(ad._load_json(reg_path), plugin_name)
    except Exception as e:
        return False, f"cannot read {reg_path}: {e}", "fail"
    if not reg:
        return True, f"{plugin_name} not registered with omp (n/a)", "info"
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
    return True, f"omp bridge {reg.get('version')} at {ip}", "info"




def check_pi_install(plugin_name, version):
    """(ok, detail, severity): does Pi's own git install carry this version? Pi updates it
    apart from Claude Code, so it can stay behind unseen."""
    base = os.path.join(os.environ.get("PI_CODING_AGENT_DIR") or os.path.expanduser("~/.pi/agent"), "git")
    tail = os.path.join("plugins", plugin_name, ".claude-plugin", "plugin.json")
    behind = []
    found = glob.glob(os.path.join(glob.escape(base), "*", "*", "*", tail))
    for path in found:
        try:
            has = ad._load_json(path)["version"]
        except Exception as e:
            return False, f"cannot read {path}: {e}", "warn"
        if version and has != version:
            source = os.path.relpath(path, base).replace(os.sep, "/").split("/plugins/")[0]
            behind.append(
                f"Pi runs {has} but this plugin is {version}. If Pi is behind: "
                f"pi update git:{source}, then restart Pi"
            )
    if behind:
        return False, "; ".join(behind), "warn"
    return True, f"Pi install {version}" if found else f"{plugin_name} not installed in Pi (n/a)", "info"




def omp_orphan_dirs(plugin_name):
    """omp cache version dirs of this plugin (same marketplace as the omp registration)
    that the omp registry does not point at. Never other plugins or marketplaces."""
    reg_path = os.path.join(ad._omp_plugins_dir(), "installed_plugins.json")
    try:
        key, reg = ad.find_registration(ad._load_json(reg_path), plugin_name)
    except Exception:
        return []
    if not (reg and key and "@" in key):
        return []
    cache = os.path.join(ad._omp_plugins_dir(), "cache", "plugins")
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
    omp = ad._omp_plugins_dir()
    trash = os.path.join(omp, f"{ad.TRASH_PREFIX}{stamp if stamp is not None else int(time.time())}")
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
