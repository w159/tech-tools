#!/usr/bin/env python3
"""Historical-duplicate detection and a contributor reply for the atlas-brainstorm sweep.

Pure stdlib. `find_duplicates` compares a new item title with the titles already in the
sweep state (open and closed) by token overlap; `reply_for` renders the contributor reply.
CLI: sweep_duplicates.py --state P --title T [--author A] [--exclude ID]
"""

import argparse
import json
import re
import sys

THRESHOLD = 0.5
STOP = {"a", "an", "the", "in", "on", "of", "to", "is", "are", "for", "and", "with", "when", "not"}


def _tokens(text):
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP}


def find_duplicates(title, items, exclude=None, threshold=THRESHOLD):
    """Prior items whose title overlaps `title` (Jaccard over word tokens), best first.

    ponytail: token Jaccard, no stemming or embeddings; swap in a semantic score if recall matters.
    """
    mine = _tokens(title)
    hits = []
    for item_id, item in items.items():
        theirs = _tokens(item.get("title", ""))
        if item_id == exclude or not mine or not theirs:
            continue
        score = len(mine & theirs) / len(mine | theirs)
        if score >= threshold:
            hits.append({"id": item_id, "status": item.get("status", ""), "fix_ref": item.get("fix_ref", ""), "score": round(score, 2)})
    return sorted(hits, key=lambda h: -h["score"])


def reply_for(author, hit):
    """Contributor reply naming the earlier item; claims a fix only when the item is closed with a fix_ref."""
    head = f"Thanks @{author}. This looks like a duplicate of {hit['id']}."
    if hit.get("status") == "closed" and hit.get("fix_ref"):
        return f"{head} It was fixed in {hit['fix_ref']}. If you still see it on the latest release, reply with the version and steps and we will reopen it."
    return f"{head} It is still open, so we are tracking the work there. Add any new detail to that item and we will close this one."


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--state", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--author", default="contributor")
    ap.add_argument("--exclude")
    a = ap.parse_args(argv)
    try:
        state = json.load(open(a.state))
    except (OSError, ValueError) as e:
        print(f"ERROR cannot read state {a.state}: {e}", file=sys.stderr)
        return 2
    hits = find_duplicates(a.title, state.get("items", {}), a.exclude)
    print(json.dumps({"duplicates": hits, "reply": reply_for(a.author, hits[0]) if hits else ""}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
