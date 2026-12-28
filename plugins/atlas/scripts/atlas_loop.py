"""One main loop or a team: the mode switch and which agent roles the loop does itself.

ATLAS_MODE unset (or anything but `team`): the main agent does the work in one loop. It loads a role's procedure
when it needs one and calls a subagent only for parallel work, bulky output, a check by fresh eyes, or because the
user asked. ATLAS_MODE=team: every working role goes to a subagent or a tmux team, the default before Atlas 19.
ATLAS_MODE=solo is the loop plus the (g) test-run credit (hooks/gate_docs_todos.py). Twin: omp/knobs.ts teamMode.

Data: `loop` in contracts/scope-matrix.json. Standard library only; every read fails open to "not folded".
"""

import json
import os
import re
from pathlib import Path

PLUGIN = Path(os.path.abspath(__file__)).parents[1]
MATRIX = PLUGIN / "contracts" / "scope-matrix.json"
PROCEDURES = "skills/atlas-orchestrate/references/procedures"
WHY_LINE = re.compile(r"(?im)^[ \t]*WHY[ \t]*:[ \t]*([a-z]+)\b")


def team_mode(environ=None):
    env = os.environ if environ is None else environ
    return (env.get("ATLAS_MODE") or "").strip().lower() == "team"


def spec():
    """The `loop` block of the scope matrix, {} when unreadable."""
    try:
        got = json.loads(MATRIX.read_text(encoding="utf-8")).get("loop")
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def folded(role, loop=None):
    """True when the main loop does this role's work itself."""
    return ((spec() if loop is None else loop).get("roles", {}).get(role) or {}).get("run") == "loop"


def kept(role, loop=None):
    """True when this role stays a subagent the loop calls like a tool."""
    return ((spec() if loop is None else loop).get("roles", {}).get(role) or {}).get("run") == "subagent"


def reason(prompt):
    """The word after a line-start `WHY:`, lowercased; "" when there is none."""
    m = WHY_LINE.search(str(prompt or ""))
    return m.group(1).lower() if m else ""


def split(roles, loop=None):
    """{"self": [...], "after": [...]}: what the loop does itself and what it calls as a subagent, for a team's roles."""
    loop = spec() if loop is None else loop
    seen = list(dict.fromkeys(roles))
    return {"self": [r for r in seen if folded(r, loop)], "after": [r for r in seen if not folded(r, loop)]}


def refusal(role, prompt):
    """Why a dispatch of `role` ("" for a type that is not an atlas role) should be done in the loop instead, or ""
    when it may go ahead: a kept role, or a brief whose WHY: line gives a reason that applies."""
    loop = spec()
    if not loop or (role and not folded(role, loop)):
        return ""
    reasons = loop.get("reasons", {})
    why = reason(prompt)
    if why in reasons and (why != "check" or role in loop.get("check_roles", [])):
        return ""
    ways = "\n".join(
        f"  WHY: {k} - {v}" for k, v in reasons.items() if k != "check" or role in loop.get("check_roles", [])
    )
    how = f" The method: {PLUGIN / PROCEDURES / (role + '.md')}" if role else ""
    return (
        "LOOP - do this work yourself in this conversation: you already hold the context a subagent would have to "
        f"rebuild.{how}\n"
        "A subagent is right when one of these is true. Then send it again with that line in the prompt:\n"
        f"{ways}"
    )
