#!/usr/bin/env python3
"""Recommend-then-confirm context/cost tuning: autocompact, thinking budget, subagent model.

`recommend` only prints. `apply` prints too, and writes the env keys into the given
settings.json only with --yes. Existing values are never overwritten.
"""

import argparse
import json
import sys
from pathlib import Path

# key -> (value, why). Opt-in values chosen conservatively.
RECS = {
    "CLAUDE_AUTOCOMPACT_PCT_OVERRIDE": ("70", "compact earlier so long runs keep headroom"),
    "MAX_THINKING_TOKENS": ("16000", "cap thinking spend on routine edits"),
    "CLAUDE_CODE_SUBAGENT_MODEL": ("sonnet", "route subagents to the cheaper model"),
}


def recommend(settings: dict) -> list:
    env = settings.get("env") or {}
    return [{"key": k, "value": v, "why": w} for k, (v, w) in RECS.items() if k not in env]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cmd", choices=["recommend", "apply"])
    ap.add_argument("--settings", default=str(Path.home() / ".claude" / "settings.json"))
    ap.add_argument("--yes", action="store_true", help="confirm the write (apply only)")
    a = ap.parse_args(argv)
    path = Path(a.settings)
    try:
        settings = json.loads(path.read_text()) if path.exists() else {}
    except (OSError, ValueError) as exc:
        print(f"cannot read {path}: {exc}", file=sys.stderr)
        return 1
    recs = recommend(settings)
    for r in recs:
        print(f"{r['key']}={r['value']}  # {r['why']}")
    if not recs:
        print("nothing to recommend")
    if a.cmd == "apply" and recs:
        if not a.yes:
            print("not applied: re-run with --yes to write", path)
            return 0
        settings.setdefault("env", {}).update({r["key"]: r["value"] for r in recs})
        path.write_text(json.dumps(settings, indent=2) + "\n")
        print("wrote", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
