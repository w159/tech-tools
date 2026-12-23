#!/usr/bin/env python3
"""Atlas tool-routing helpers: stack signals + compact boot lines.

The full matrix lives in skills/atlas-orchestrate/references/tool-routing.md.
This module only emits short, load-bearing lines for session_boot and discovery
so boot context stays tiny while still forcing lean-ctx/context-mode/claude-mem usage
instead of Bash grep/cat bloat.

Stdlib only. Fail-open callers should catch exceptions.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

# One batched ToolSearch paste for dispatch specs / agent first actions.
# Unmatched names are skipped by ToolSearch, so missing servers cost nothing.
TOOLSEARCH_BATCH = (
    'ToolSearch("select:'
    "mcp__lean-ctx__ctx_compose,"
    "mcp__lean-ctx__ctx_search,"
    "mcp__lean-ctx__ctx_read,"
    "mcp__lean-ctx__ctx_glob,"
    "mcp__lean-ctx__ctx_tree,"
    "mcp__lean-ctx__ctx_callgraph,"
    "mcp__plugin_context-mode_context-mode__ctx_batch_execute,"
    "mcp__plugin_context-mode_context-mode__ctx_execute,"
    "mcp__plugin_claude-mem_mcp-search__search,"
    "mcp__plugin_claude-mem_mcp-search__timeline,"
    "mcp__plugin_claude-mem_mcp-search__get_observations"
    '")'
)


def _omp_plugin_state(name: str) -> bool | None:
    """enabled flag of an omp-installed plugin from ~/.omp/plugins/omp-plugins.lock.json
    (`{"plugins": {<name>: {"enabled": bool}}}`), None when the lock does not name it."""
    try:
        entry = (
            json.loads(
                (Path.home() / ".omp" / "plugins" / "omp-plugins.lock.json").read_text()
            ).get("plugins")
            or {}
        ).get(name)
    except (OSError, ValueError, AttributeError):
        return None
    return bool(entry.get("enabled")) if isinstance(entry, dict) else None


def pi_servers(root: str | None = None) -> dict:
    """MCP servers Pi reads: <agent dir>/mcp.json, then the project's .pi/mcp.json (pi docs/mcp.md: a project
    entry replaces the user's, or only flips fields of it). Servers with `enabled: false` are left out."""
    servers: dict = {}
    for path in [_pi_agent_dir() / "mcp.json"] + ([Path(root) / ".pi" / "mcp.json"] if root else []):
        try:
            found = json.loads(path.read_text()).get("mcpServers") or {}
            for name, entry in found.items():
                servers[name] = {**servers.get(name, {}), **entry}
        except (OSError, ValueError, AttributeError, TypeError):
            continue
    return {name: entry for name, entry in servers.items() if entry.get("enabled") is not False}


def _pi_agent_dir() -> Path:
    return Path(os.environ.get("PI_CODING_AGENT_DIR") or Path.home() / ".pi" / "agent").expanduser()


def _pi_has(name: str, root: str | None = None) -> bool:
    """True when Pi loads something called `name`: an MCP server, or a package in settings.json
    (`npm:@scope/name@1`, `git:github.com/owner/name@ref`, a path)."""
    names = set(pi_servers(root))
    for path in [_pi_agent_dir() / "settings.json"] + ([Path(root) / ".pi" / "settings.json"] if root else []):
        try:
            for package in json.loads(path.read_text()).get("packages") or []:
                source = package["source"] if isinstance(package, dict) else package
                names.add(re.sub(r"(\.git)?(@.*)?$", "", source.rstrip("/").split("/")[-1].split(":")[-1]))
        except (OSError, ValueError, AttributeError, TypeError, KeyError):
            continue
    return name.replace("_", "-") in {n.replace("_", "-") for n in names}


def plugin_enabled(name: str, root: str | None = None) -> bool:
    """True when a plugin named `name` is enabled for this session.

    Reads `enabledPlugins` (keys `<name>@<marketplace>`) from ~/.claude/settings.json
    then the project's .claude/settings.json and settings.local.json; the most
    specific file naming the plugin wins, as in Claude Code's settings precedence.
    Under omp (ATLAS_HARNESS=omp, set by the hook bridge) a plugin the omp lock names
    (installed with omp, not Claude Code) decides instead: omp does not read the Claude
    settings for its own installs. Pi loads nothing from Claude Code, so there only Pi's own config counts.
    Any read/parse error counts as "not enabled" so callers stay silent.
    """
    if os.environ.get("ATLAS_HARNESS") == "pi":
        return _pi_has(name, root)
    files = [Path.home() / ".claude" / "settings.json"]
    if root:
        files += [
            Path(root) / ".claude" / "settings.json",
            Path(root) / ".claude" / "settings.local.json",
        ]
    enabled = False
    for path in files:
        try:
            plugins = json.loads(path.read_text()).get("enabledPlugins") or {}
        except (OSError, ValueError, AttributeError):
            continue
        if not isinstance(plugins, dict):
            continue
        for key, value in plugins.items():
            if str(key).split("@", 1)[0] == name:
                enabled = bool(value)
    if os.environ.get("ATLAS_HARNESS") == "omp":
        omp_state = _omp_plugin_state(name)
        if omp_state is not None:
            return omp_state
    return enabled


_SKIP = {
    ".git",
    "node_modules",
    ".venv",
    ".venv.nosync.noindex",
    "venv",
    "dist",
    "build",
    "__pycache__",
    ".next",
    ".nuxt",
    "target",
    "vendor",
}

_CODE_EXTS = {
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".js": "typescript",
    ".jsx": "typescript",
    ".mjs": "typescript",
    ".cjs": "typescript",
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


def scan_stack(root: str | Path, budget: int = 4000) -> dict:
    """Cheap stack signals for routing. Never walks deep vendor trees."""
    root = os.path.abspath(str(root))
    out = {
        "root": root,
        "has_code": False,
        "js_ts": False,
        "python": False,
        "languages": [],
        "has_package_json": False,
        "has_pyproject": False,
        "docs": False,
    }
    counts: dict[str, int] = {}
    seen = 0
    try:
        for dp, dns, fns in os.walk(root):
            dns[:] = [d for d in dns if d not in _SKIP and not d.startswith(".venv")]
            rel = os.path.relpath(dp, root)
            if rel == "docs" or rel.startswith("docs" + os.sep):
                out["docs"] = True
            for fn in fns:
                seen += 1
                if fn == "package.json":
                    out["has_package_json"] = True
                    out["js_ts"] = True
                    out["has_code"] = True
                if fn in ("pyproject.toml", "setup.py", "requirements.txt"):
                    out["has_pyproject"] = True
                    out["python"] = True
                    out["has_code"] = True
                ext = os.path.splitext(fn)[1].lower()
                lang = _CODE_EXTS.get(ext)
                if lang:
                    out["has_code"] = True
                    counts[lang] = counts.get(lang, 0) + 1
                    if lang == "typescript":
                        out["js_ts"] = True
                    if lang == "python":
                        out["python"] = True
            if seen >= budget:
                break
    except Exception:
        pass
    ranked = sorted(counts.items(), key=lambda kv: -kv[1])
    out["languages"] = [name for name, _ in ranked[:5]]
    out["docs"] = out["docs"] or os.path.isdir(os.path.join(root, "docs"))
    return out


def mcp_configured(name: str, root: str | None = None) -> bool:
    """True when an MCP server (or plugin) called `name` is configured for this project.

    Looks at ~/.claude.json (user and per-project `mcpServers`), the project's
    .mcp.json, then enabled plugins; any read error counts as absent. Under Pi: Pi's own config."""
    if os.environ.get("ATLAS_HARNESS") == "pi":
        return _pi_has(name, root)
    sources = [Path.home() / ".claude.json"]
    if root:
        sources.append(Path(root) / ".mcp.json")
    for path in sources:
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        scopes = [data]
        projects = data.get("projects")
        if root and isinstance(projects, dict) and isinstance(projects.get(root), dict):
            scopes.append(projects[root])
        for scope in scopes:
            servers = scope.get("mcpServers")
            if isinstance(servers, dict) and name in servers:
                return True
    return plugin_enabled(name, root)


def boot_lines(
    stack: dict | None = None,
    root: str | None = None,
    present: set[str] | None = None,
) -> list[str]:
    """Compact lines for SessionStart additionalContext. No essay.

    `present` names the tools that exist (lean-ctx, context-mode, claude-mem);
    only those are routed to. None means all are assumed present. Absent tools are
    reported once, by the caller's setup-gap line, not here."""
    if stack is None:
        stack = scan_stack(root or os.getcwd())

    def has(tool: str) -> bool:
        return present is None or tool in present

    routes = [
        text
        for tool, text in (
            ("lean-ctx", "orient/search/symbols -> lean-ctx ctx_compose/ctx_search/ctx_read"),
            ("context-mode", "output >~20 lines -> context-mode ctx_batch_execute"),
            ("claude-mem", "prior lessons -> claude-mem search/timeline/get_observations"),
        )
        if has(tool)
    ]
    lines = ["Tool routing: " + "; ".join(routes) + "."] if routes else []
    if stack.get("has_code") and has("lean-ctx"):
        langs = ",".join(stack.get("languages") or []) or "code"
        lines.append(
            "Code stack (%s): ToolSearch-load the batch first. See atlas-orchestrate/references/tool-routing.md"
            % langs
        )
    if stack.get("js_ts"):
        lines.append("JS/TS: fallow for dead-code/dupes/audit (CLI or fallow-mcp).")
    return lines


def main() -> int:
    import sys

    if any(a in ("-h", "--help") for a in sys.argv[1:]):
        import argparse

        p = argparse.ArgumentParser(
            prog="tool_routing.py",
            description="Print the detected code stack, the SessionStart tool-routing lines and the ToolSearch batch as JSON.",
        )
        p.add_argument("root", nargs="?", default=".", help="project root to scan (default: current directory)")
        p.print_help()
        return 0
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    stack = scan_stack(root)
    print(
        json.dumps(
            {
                "stack": stack,
                "boot_lines": boot_lines(stack),
                "toolsearch": TOOLSEARCH_BATCH,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
