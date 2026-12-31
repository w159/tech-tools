"""Shared constants and fail-open helpers for the dispatch tripwire modules.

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


DISPATCH_TOOLS = {"Agent", "Task"}


def on_pi():
    """Pi has no ToolSearch and dispatches with atlas_agent, so its denials need their own wording."""
    return os.environ.get("ATLAS_HARNESS") == "pi"


def load_hint(selector):
    """How this harness loads a deferred MCP tool, for a denial that names one."""
    if on_pi():
        return f"`tool_search`, or `tools.{selector.replace('-', '_')}` in codemode"
    return f'ToolSearch("select:{selector}")'


# Codex app-server collaboration tool; bare spawn_agent is normalized upstream by atlas_harness.
CODEX_DISPATCH_TOOL = "collaboration.spawn_agent"


# The dispatch spec every atlas:* prompt must carry (subagent-kit.md, "The
# dispatch spec (use this shape, nothing extra)"). These six blocks are what
# bound a subagent's scope and runtime, and they are exactly what went missing
# on the dispatches that sprawled into 30-60 minute sessions: without
# DELIVERABLE/SUCCESS CRITERIA there is no finish line, without OUT OF SCOPE it
# wanders into neighbouring code, without STOP CONDITIONS it pushes through a
# blocker instead of reporting back. The sixth, REPORT, is the fixed result
# container from contracts/worker-protocol.json. The skill has said this for
# versions; only a deny makes it true.
REQUIRED_SPEC_BLOCKS = (
    ("GOAL:",),
    ("DELIVERABLE:", "DELIVERABLES:", "DELIVERABLE(S):"),
    ("SUCCESS CRITERIA:", "SUCCESS CRITERION:"),
    ("OUT OF SCOPE:",),
    ("STOP CONDITIONS:", "STOP CONDITION:"),
    ("REPORT:",),
)


def _norm_agent(value):
    # stripped; `atlas:` prefix and role lower-cased (ATLAS:Implementer -> atlas:implementer)
    agent = str(value or "").strip()
    if agent.lower().startswith("atlas:"):
        return "atlas:" + agent[len("atlas:") :].strip().lower()
    return agent


def _in_subagent(payload):
    """True when this hook is firing inside a dispatched subagent.

    Claude Code stamps `agent_id` on every hook fired inside a subagent and
    documents it as THE marker (absent on the main thread). Builds that still
    hand a subagent the parent's transcript_path would otherwise read as the
    lead, so `agent_id` is checked first; the `/subagents/` transcript path
    is kept for builds that predate the field.
    """
    if payload.get("agent_id"):
        return True
    return "/subagents/" in str(payload.get("transcript_path") or "").replace("\\", "/")


def _is_uri_path(path):
    """URI-scheme path (`agent://`, `xd://`, ...): one shared definition lives in
    atlas_db.is_uri_path, which the inline-op counter and completion gate also use."""
    from atlas_db import is_uri_path

    return is_uri_path(path)


def _deny(reason):
    # Documented PreToolUse blocking form (code.claude.com/docs/en/hooks.md):
    # exit 0 with hookSpecificOutput.permissionDecision "deny" plus a reason.
    out = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }
    print(json.dumps(out))


_SCOPE_LINE = lre(r"^SCOPE:\s*([\w-]+)/(\w+)\s*$", re.M)


# Absolute paths of THIS plugin's scripts: ${CLAUDE_PLUGIN_ROOT} is expanded only by the hook runner,
# never in the lead's Bash, where it ran the repo's scripts instead of the installed ones (live-230).
def _user_facing_scripts_dir():
    """Scripts dir as the user's CLAUDE_PLUGIN_ROOT spells it (the same value SessionStart
    prints), NOT symlink-resolved: the cache path is often a symlink and a resolved realpath
    in deny text reads as a different plugin. realpath stays for internal comparisons only."""
    root = os.environ.get("CLAUDE_PLUGIN_ROOT", "").strip()
    base = Path(root) if root else Path(os.path.abspath(__file__)).parents[1]
    return base / "scripts"


_OWN_SCRIPTS = _user_facing_scripts_dir()


RESOLVE_CMD = (
    f'python3 "{_OWN_SCRIPTS / "atlas_resolve.py"}" <class> <effort> --paths a,b'
)


SPAWN_TEAM_CMD = (
    f'python3 "{_OWN_SCRIPTS / "atlas_mux.py"}" spawn-team --class C --effort E '
    '--paths a,b --task "..."'
)


def _scope_matrix():
    """(resolve, {class: [efforts]}, roles seen anywhere in the matrix, (class aliases, effort aliases))
    from scripts/atlas_resolve.py and contracts/scope-matrix.json."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import atlas_resolve

    matrix = json.loads(atlas_resolve.MATRIX.read_text())
    classes = matrix["classes"]
    roles = {
        t["role"] for c in classes.values() for cell in c.values() for t in cell["team"]
    }
    aliases = (matrix.get("class_aliases", {}), matrix.get("effort_aliases", {}))
    return atlas_resolve.resolve, {k: sorted(v) for k, v in classes.items()}, roles, aliases


LEAN_CTX_TOKENS = ("lean-ctx", "lean_ctx")


def _read_json(path):
    """Unreadable/invalid config is 'no data': the availability gate must fail
    open to the nudge, never deny, on a file it could not parse."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def _lean_hits(servers):
    """Server keys (dict) or enabled names (list) that look like lean-ctx:
    the key, or a dict spec's command, containing 'lean-ctx' or 'lean_ctx'."""
    with contextlib.suppress(Exception):
        if isinstance(servers, dict):
            return [
                key
                for key, spec in servers.items()
                if any(
                    token
                    in "{} {}".format(
                        key, spec.get("command", "") if isinstance(spec, dict) else ""
                    )
                    for token in LEAN_CTX_TOKENS
                )
            ]
        if isinstance(servers, list):
            return [
                name
                for name in servers
                if isinstance(name, str)
                and any(token in name for token in LEAN_CTX_TOKENS)
            ]
    return []


_PAYLOAD_CWD = [None]


_PAYLOAD_TUID = [None]  # tool_use_id of the payload being handled; keys the burst slot to its dispatch


def _record_fault(exc, hook="dispatch_tripwire"):
    """Persist a fail-open crash (never raises)."""
    import atlas_hook_guard

    atlas_hook_guard.fault(hook, exc, _PAYLOAD_CWD[0] or os.getcwd())
