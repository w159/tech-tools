#!/usr/bin/env python3
"""Move done items from docs/ROADMAP.md to docs/CHANGELOG.md (clears Stop-gate letter (h)).

Usage: atlas_roadmap.py reconcile [--root R] [--dry-run] [--json]

Done-item detection is the gate's own `_roadmap_done_lines`, so a reconciled
ROADMAP always passes `_check_roadmap_reconciled`. Idempotent: a second run
prints `0 moved` and writes nothing. Exit 0 on success, 1 with a one-line
reason on error.
"""
import argparse
import datetime
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
from completion_gate_core import _roadmap_done_lines  # noqa: E402

SUFFIX = " (moved from ROADMAP)"


def _item_text(lines: list, i: int) -> str:
    """The item text of done line `lines[i]`, without its checkbox/status marker."""
    s = lines[i].strip()
    m = re.match(r"[-*]\s*\[(?:x|done)\]\s*(.*)", s, re.I)
    if m:
        return m.group(1).strip() or "(untitled item)"
    if s.startswith("|"):
        cells = [c.strip() for c in s.strip("|").split("|")]
        cells = [c for c in cells if c and c.lower() != "done"]
        return " - ".join(cells) or "(untitled item)"
    # `status: done` marks the item described by the nearest line above it
    for j in range(i - 1, -1, -1):
        prev = lines[j].strip()
        if prev:
            return re.sub(r"^(?:#+\s*|[-*]\s+(?:\[.?\]\s*)?)", "", prev).strip() or "(untitled item)"
    return "(untitled item)"


def reconcile(root: Path, dry_run: bool) -> dict:
    roadmap = root / "docs" / "ROADMAP.md"
    result = {"moved": 0, "items": [], "dry_run": dry_run}
    if not roadmap.is_file():
        return result
    text = roadmap.read_text(encoding="utf-8")
    lines = text.splitlines()
    # A line is done when adding it to the prefix raises the gate's done count
    # (table rows need their header line for context, so lines cannot be tested alone).
    done_idx, seen = [], 0
    for i in range(len(lines)):
        n = len(_roadmap_done_lines("\n".join(lines[: i + 1])))
        if n > seen:
            done_idx.append(i)
        seen = n
    if not done_idx:
        return result
    items = [_item_text(lines, i) for i in done_idx]
    result["moved"] = len(items)
    result["items"] = items
    if dry_run:
        return result
    drop = set(done_idx)
    kept = [ln for i, ln in enumerate(lines) if i not in drop]
    roadmap.write_text("\n".join(kept) + ("\n" if text.endswith("\n") else ""), encoding="utf-8")
    entry = [f"## {datetime.date.today().isoformat()} -- ROADMAP items moved"]
    entry += [f"- {t}{SUFFIX}" for t in items]
    cl = root / "docs" / "CHANGELOG.md"
    old = cl.read_text(encoding="utf-8") if cl.is_file() else ""
    m = re.match(r"(#[^\n]*\n+)", old)
    head, rest = (m.group(1), old[m.end():]) if m else ("# Changelog\n\n", old)
    cl.write_text(head + "\n".join(entry) + "\n\n" + rest, encoding="utf-8")
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    rc = sub.add_parser("reconcile", help="move done ROADMAP items to CHANGELOG")
    rc.add_argument("--root", default=".")
    rc.add_argument("--dry-run", action="store_true")
    rc.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        res = reconcile(Path(args.root), args.dry_run)
    except (OSError, UnicodeDecodeError) as exc:
        print(f"atlas_roadmap: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(res))
    else:
        verb = "would move" if args.dry_run and res["moved"] else "moved"
        for t in res["items"]:
            print(f"  {t}")
        print(f"{res['moved']} moved" if verb == "moved" else f"{res['moved']} would move (dry run)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
