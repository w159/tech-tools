#!/usr/bin/env python3
"""The working method of an agent role, for the main loop to load when it does that work itself.

One source: agents/<role>.md. This takes the sections that say HOW the work is done and leaves out what only a
subagent needs (dispatch rules, tool loading, the report container).

    atlas_procedures.py show <role>     print one procedure
    atlas_procedures.py write           rewrite skills/atlas-orchestrate/references/procedures/<role>.md (folded roles)
    atlas_procedures.py check           exit 1 when a written file differs from its agent

Which roles are folded into the loop: `loop.roles` in contracts/scope-matrix.json. Standard library only.
"""

import json
import re
import sys
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
AGENTS = PLUGIN / "agents"
OUT = PLUGIN / "skills" / "atlas-orchestrate" / "references" / "procedures"
MATRIX = PLUGIN / "contracts" / "scope-matrix.json"
WORKER_ONLY = ("You do not dispatch", "Tools", "Report back", "Report (", "Communication", "Record the verdict")
# Worker wording that would mislead the lead: (pattern, replacement), applied in order.
FOR_THE_LEAD = (
    (r"(?ms)^- \*\*Worktree dispatch\.\*\*.*?(?=^- |^\*\*|^## |\Z)", ""),
    (r"(?m)^1\. Read your dispatch once\. Find the STEPS block and the REPORT block\.$",
     "1. Write the steps down first, numbered, each with the check that shows it worked."),
    (r"(?m)^4\. After the last step, send the report in the exact format below\.$",
     "4. After the last step, state the result with the command and output that show it."),
    (r"(?m)^- Follow the TOOLS line of your dispatch.*\n", ""),
    (r"Do not dispatch other agents; the tripwire denies it\.", ""),
    (r"\byour dispatch\b", "the task"),
    (r"\bthe brief\b", "the task"),
    (r"[ \t]+$", ""),
    (r"\n+\*\*Before you move on", "\n\n**Before you move on"),
)
HEAD = (
    "<!-- Generated from agents/{role}.md by scripts/atlas_procedures.py write. Edit the agent, not this file. -->\n"
    "# {title}\n\n"
    "Load this when the main loop does {role} work itself. You are the lead: where the text says to report, stop or\n"
    "hand back, act on it in this loop, or ask the user when the decision is theirs.\n"
)


def folded_roles():
    roles = json.loads(MATRIX.read_text(encoding="utf-8")).get("loop", {}).get("roles", {})
    return sorted(r for r, v in roles.items() if v.get("run") == "loop")


def procedure(role):
    """The procedure text of one role; FileNotFoundError when there is no such agent."""
    body = (AGENTS / f"{role}.md").read_text(encoding="utf-8").split("\n---\n", 1)[1]
    parts = re.split(r"(?m)^## ", body)[1:]
    kept = ["## " + p.strip() for p in parts if not p.startswith(WORKER_ONLY)]
    text = "\n\n".join(kept)
    text = re.sub(r"(?m)^Finishing work: ", "**Before you move on:** ", text)
    for pattern, new in FOR_THE_LEAD:
        text = re.sub(pattern, new, text, flags=re.M)
    return HEAD.format(role=role, title=role.replace("-", " ").capitalize() + " procedure") + "\n" + text + "\n"


def main(argv):
    if argv[:1] in (["-h"], ["--help"]):
        print("usage: atlas_procedures.py show <role> | write | check\n" + __doc__)
        return 0
    if len(argv) == 2 and argv[0] == "show":
        try:
            sys.stdout.write(procedure(argv[1]))
        except OSError:
            print(f"no agent named {argv[1]!r}", file=sys.stderr)
            return 2
        return 0
    if argv not in (["write"], ["check"]):
        print(__doc__, file=sys.stderr)
        return 2
    want = {f"{r}.md": procedure(r) for r in folded_roles()}
    have = {p.name: p.read_text(encoding="utf-8") for p in OUT.glob("*.md")} if OUT.is_dir() else {}
    if argv == ["check"]:
        off = sorted(n for n in want.keys() | have.keys() if want.get(n) != have.get(n))
        if off:
            print("out of date: " + ", ".join(off) + "; run atlas_procedures.py write", file=sys.stderr)
        return 1 if off else 0
    OUT.mkdir(parents=True, exist_ok=True)
    for name in have.keys() - want.keys():
        (OUT / name).unlink()
    for name, text in want.items():
        (OUT / name).write_text(text, encoding="utf-8")
    print(f"wrote {len(want)} procedures")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
