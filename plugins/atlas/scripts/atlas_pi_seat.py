"""How a tmux seat runs on Pi: which tools it gets, and a run folder that lets a seat that was cut off continue.

The seat's Pi runs under pi/durable-worker.mjs (Pi Durable keeps the attempt count and the finished report, Pi's own
saved session keeps the work). Same folder layout as the atlas_agent tool (pi/runs.ts):
$ATLAS_HOME/pi-runs/<project>-<hash>/seat-<team>-<name>/. Standard library only.
"""

from __future__ import annotations

import functools
import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path

# <checkout>/plugins/atlas/scripts/ -> <checkout>/pi/. A Claude Code install ships plugins/atlas alone: no worker there.
WORKER = Path(__file__).resolve().parents[3] / "pi" / "durable-worker.mjs"
_ALWAYS = ("read", "bash", "grep", "find", "ls")
_WRITES = ("edit", "write")


def tools(profile: str) -> str:
    """`--tools` of a seat: `+name` and `-name` change Pi's default selection and keep every extension and MCP tool
    (pi 1.11.0 docs/cli.md, "Tools"). A plain list would replace it: a seat then had no lean-ctx and could not
    compact its own context."""
    sign = "+" if profile in ("edit", "exec") else "-"
    return ",".join([f"+{t}" for t in _ALWAYS] + [f"{sign}{t}" for t in _WRITES])


def excluded(blocked: str) -> str:
    """`--exclude-tools` from a role's `disallowedTools`: its MCP rules under Pi's names (mcp__<server>__<tool>)."""
    names = ["atlas_agent"]
    for rule in re.findall(r"mcp__[\w-]+", blocked):
        _, server, *tool = rule.split("__")
        names.append("mcp__" + re.sub(r"\W", "_", re.sub(r"^plugin_[^_]+_", "", server)) + "__" + (tool[0] if tool else "*"))
    return ",".join(dict.fromkeys(names))


def run_dir(cwd: str, team: str, name: str) -> Path:
    base = os.environ.get("ATLAS_HOME") or os.path.join(os.path.expanduser("~"), ".atlas")
    cwd = os.path.abspath(cwd)
    project = re.sub(r"[^\w.-]", "_", os.path.basename(cwd), flags=re.ASCII) + "-" + hashlib.sha256(cwd.encode()).hexdigest()[:8]
    return Path(base) / "pi-runs" / project / f"seat-{team}-{name}"


@functools.lru_cache(maxsize=1)
def _node() -> str | None:
    """Node with node:sqlite, which Pi Durable's storage needs."""
    node = shutil.which("node")
    try:
        ok = node and subprocess.run([node, "-e", "require('node:sqlite')"], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        ok = False
    return node if ok else None


def durable_argv(argv: list, folder: Path, resume: bool = False) -> list:
    """`argv` is the plain command, `pi -p ... -- <brief>`; the result runs it so that it can be continued. A new seat
    starts with an empty folder: a stored report of an earlier seat of the same name must not come back as its own."""
    *command, _, brief = argv
    if not resume:
        shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    prompt = folder / "prompt.md"
    if not prompt.exists():
        prompt.write_text(brief, encoding="utf-8")
    if WORKER.is_file() and (node := _node()):
        return [node, str(WORKER), "--dir", str(folder), "--prompt-file", str(prompt), "--", *command]
    session = ["--mode", "json", "--session-dir", str(folder / "session"), "--session-id", folder.name]
    return [*command, *session, "--", "Continue the task. Do not repeat finished steps." if resume else brief]
