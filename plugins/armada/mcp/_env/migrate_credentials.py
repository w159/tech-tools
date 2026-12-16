#!/usr/bin/env python3
"""Move vendor credentials from Claude Code's pluginConfigs into ~/.config/atlas/atlas.env.

Regulated credentials (GLBA / FTC Safeguards) belong in a chmod 600 file, not in
settings.json. The loaders (load.mjs, load.py) already prefer that file and read
pluginConfigs only as a fallback; this script does the one-time copy.

Dry run by default. --apply appends each missing NAME=value to the env file and sets
mode 600. Existing entries and blank options are never touched. Output names variables
only, never values. Removing the old pluginConfigs entries stays a manual step.

Usage: migrate_credentials.py [--apply]
"""

import json
import os
import re
import sys
from pathlib import Path

PLACEHOLDER = re.compile(r"^\$\{user_config\.([^}]+)\}$")
PLUGIN_ROOT = Path(__file__).resolve().parents[2]


def option_to_env() -> dict:
    """Map each userConfig option to its env name using the CFG_<NAME> entries of .mcp.json."""
    servers = json.loads((PLUGIN_ROOT / ".mcp.json").read_text())
    servers = servers.get("mcpServers", servers)
    mapping = {}
    for spec in servers.values():
        for key, value in (spec.get("env") or {}).items():
            match = PLACEHOLDER.match(str(value))
            if key.startswith("CFG_") and match:
                mapping[match.group(1)] = key[4:]
    return mapping


def saved_options() -> dict:
    """Options saved for armada (and the pre-move atlas entry), armada winning per key."""
    try:
        cfg = json.loads((Path.home() / ".claude" / "settings.json").read_text())
    except (OSError, ValueError):
        return {}
    configs = cfg.get("pluginConfigs") or {}
    merged = {}
    for prefix in ("atlas@", "armada@"):  # later wins
        for key, entry in configs.items():
            if key.startswith(prefix):
                merged.update((entry or {}).get("options") or {})
    return merged


def existing_names(path: Path) -> set:
    if not path.is_file():
        return set()
    return {
        line.split("=", 1)[0].strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if "=" in line and not line.strip().startswith("#")
    }


def main() -> int:
    apply = "--apply" in sys.argv[1:]
    target = Path.home() / ".config" / "atlas" / "atlas.env"
    have = existing_names(target)
    mapping = option_to_env()
    pending = {}
    for opt, value in saved_options().items():
        name = mapping.get(opt)
        if name and name not in have and isinstance(value, (str, int, float, bool)) and str(value):
            pending[name] = str(value)
    for name in sorted(pending):
        print(f"{'migrate' if apply else 'would migrate'}: {name}")
    if not pending:
        print("nothing to migrate")
        return 0
    if apply:
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "a", encoding="utf-8") as handle:
            for name in sorted(pending):
                handle.write(f"{name}={pending[name]}\n")
        os.chmod(target, 0o600)
        print(f"wrote {len(pending)} variable(s) to {target}; remove the old pluginConfigs entries by hand")
    else:
        print("dry run; pass --apply to write")
    return 0


if __name__ == "__main__":
    sys.exit(main())
