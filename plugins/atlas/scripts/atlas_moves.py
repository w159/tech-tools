#!/usr/bin/env python3
"""atlas_moves: what the quick buttons learn from what the owner does with them in this project.

  sync         Reads what happened at the buttons (JSON on stdin, written by pi/move-data.ts), keeps it, and prints the
               habits for the buttons as JSON (`Habits` in pi/move-data.ts).
  drop ID      Takes a learned button away for good. For one that is in all projects: in all of them.
  undo ID      Brings it back.

What is kept, per project, signed like the rules (atlas_learn.py), in ATLAS_HOME/learn/<project>/moves.json:
  rows   For each moment (a failed check, changes to commit, ...) the last ROWS times the row was up: what it held, what
         was used. A request typed in the owner's own words counts as a use of the button that says the same.
  asks   Requests the owner types again and again: a button of its own after TIMES times in two sessions.
  adds   What the owner keeps adding to a button's words: the button says it too, after its own words.

A request in two projects or more is the owner's habit and not the project's, and is offered in all of them. Until then
other projects see a hash of it and nothing else.

A learned button only holds words the owner typed and is never sent without a click. Its words have to begin with a verb
of a short list, and none of them may be a go-ahead, an option, a deletion, a deploy, a skipped check, a secret, an
address, a number or a path (`refuse`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys

import atlas_learn as learn
from atlas_lazyre import lre

ROWS = 60  # times the row was up that count, per moment
TIMES, SESSIONS = 3, 2  # a request becomes a button after so many times in so many sessions
ASKS_CAP, TOLD = 80, 6  # requests remembered, and buttons made of them at once
TEXT_CAP, NOTES_CAP = 200, 400
FORGET = 40  # sessions after which a request that did not come again is forgotten
MOMENTS = ("push-failed", "conflict", "check-failed", "unproven", "to-commit", "to-push", "open-work", "quiet")

# what a request may begin with, once "please", "can you" and the like are gone
_BEGINS = lre(r"^(?:explain|describe|summari[sz]e|show|list|tell|what|why|how|which|where|when|who|is|are|do|does|did|has|have|look|check|review|read|write|update|add|run|test|verify|make|draft|compare|find|search|simplify|refactor|shorten|"
              r"finish|improve|plan|think|start|build|commit|push|bump|document|translate|count|measure|audit|investigate|debug|polish|tidy|try|use|note|create|generate|format|lint|benchmark|profile|trace|open|rerun|research|outline|rewrite|reword)\b", re.I)
_REFUSED = tuple(lre(p, re.I) for p in (
    # past the owner's guards, or what cannot be taken back
    r"--?force\b|\bforce[- ]?push|--no-|--yes\b|\bforce\b|\bamend\b|\brebase\b|\breset\b|\bsudo\b|\brm\b|\bmain\b|\bmaster\b|\btrunk\b|\bprod(?:uction)?\b",
    r"(?:^|\s)[-+]\w|\b(?:deploy|publish|delet|remov|destroy|drop|wipe|purge|overwrit|revoke|merg|approv|accept|allow|confirm|grant|pay|buy|send|post|e?mail|tweet|discard|truncat|undo|revert|restor|stash|kill|cancel|clos|launch|ship|roll)\w*\b",
    r"\b(?:tear|teardown|rid of|clear|empty|customers?|users?|clients?|staging|permission|permitted|authori[sz]\w*|fine with|okay with|ok with|go live|live|pin|xfail|comment(?:ed|ing)? out|mute|relax|loosen|lower|rais\w+|threshold|scor\w+|gates?|hooks?|contract|rules?|guards?)\b",
    r"\b(?:skip|disable|bypass|ignore|omit|silence|suppress|weaken|avoid|without|turn(?:ing|ed)? off|work ?around|no need|don'?t|do not|never|stop|instead of|except)\b",
    r"\b(?:api[ _-]?key|token|password|passwd|secret|credential|private key)s?\b|\[REDACTED|\.env\b",
    # what belongs to one time, one person or one place
    r"https?:|www\.|\S@\S|[~\\/]|\d|#|[<>{}`$=|]",
    r"\b(?:atlas_\w+|system|assistant)\b",
))
_WORD = lre(r"[a-z']+|[^\x00-\x7f\W]+")
_FILL = frozenset("a an the this that it its please pls now also just and then all of to in on for my our me i you your can could would will go ahead again so some any is are be with up everything ok okay hey hi thanks thank let's lets".split())
# what a typed request says that a button says too: (button, its words)
_SAME = (
    ("fix-push", lre(r"\bfix\b.{0,20}\bpush\b")),
    ("conflicts", lre(r"\b(?:resolve|fix)\b.{0,20}\bconflicts?\b")),
    ("alerts", lre(r"^(?:[\w']+ ){0,4}?(?:security|dependabot) (?:alerts?|issues?|findings?)\b")),
    ("notes", lre(r"^(?:[\w']+ ){0,4}?advisor(?:'s)? notes?\b")),
    ("clean", lre(r"\b(?:clean|tidy) ?(?:up)?\b.{0,30}\b(?:branch(?:es)?|worktrees?)\b(?: and (?:branches|worktrees))?")),
    ("release", lre(r"\b(?:cut|make|prepare|do)? ?(?:a |the )?(?:new |next )?release\b")),
    ("commit", lre(r"\bcommit(?: (?:and|&|then) push| (?:this|it|these|everything|all|the changes?|the work|your work|my changes))*")),
    ("push", lre(r"^(?:please |now )*push(?: (?:it|this|the commits?|the branch|everything|up))*")),
    ("check", lre(r"\b(?:run|do|rerun) (?:the |a )?(?:full|whole|entire|complete) (?:check|test|gate|suite|ci)s?(?: suite| run)?\b")),
    ("prove", lre(r"\b(?:run|rerun) (?:all )?(?:the |your |my )?(?:tests?|checks?|test suite|linter|lint)\b(?: again)?|\bprove (?:it|this)\b|\b(?:verify|test|check) (?:it|this|that|your work|the work)(?: works)?\b|\bdoes (?:it|this|that) work\b")),
    ("finish", lre(r"\b(?:finish|do|complete) (?:up )?(?:the )?(?:rest|remaining(?: work| tasks?| todos?)?|open todos?|it|everything)\b|\bkeep going\b|\bcontinue\b|\bcarry on\b|\bwhat(?:'s| is) left\b")),
)


def refuse(text: str) -> str:
    """Why these words may not be on a button that Atlas makes by itself, "" when they may."""
    if not text or len(text) > TEXT_CAP or "\n" in text or re.search(r"[\x00-\x1f\x7f\u200b-\u200f\u2028-\u202e\u2060-\u2069\ufeff]", text):
        return "it is not one short line"
    if learn._redact(text) != text:
        return "it holds something private"
    plain = text.translate({0x2018: "'", 0x2019: "'", 0x02BC: "'"})
    for rx in _REFUSED:
        m = rx.search(plain)
        if m:
            return f"`{m.group(0).strip()[:40]}` is for the owner to type"
    if _go_ahead(plain):
        return "it is a go-ahead, which is given each time"
    return "" if _BEGINS.match(_POLITE.sub("", plain)) else "it does not begin like a request"


_POLITE = lre(r"^(?:(?:please|now|also|and|then|just|again|can you|could you|would you|will you|i want you to|let's|lets|we should|you should)\b[ ,]*)+", re.I)
_NOT_ASKED = lre(r"\b(?:don'?t|do not|not|never|no|stop|wait|hold|unless|until|before|without|instead)\b", re.I)
_QUESTION = lre(r"\?\s*$|^(?:what|why|how|which|where|when|who|is|are|does|did|do you|has|have|was|were|should|can i)\b", re.I)
_ASKS = lre(r"^(?:does (?:it|this|that) work|what(?:'s| is) left)\??$", re.I)


def _go_ahead(text: str) -> bool:
    from pathlib import Path

    hooks = str(Path(__file__).resolve().parent.parent / "hooks")
    if hooks not in sys.path:
        sys.path.append(hooks)
    import phase_gate

    return bool(phase_gate.is_go_ahead(text) or re.match(r"(?:yes|no|ok(?:ay)?|sure|yep|nope|right|good|nice|great|thanks?|thank you|hi|hello|hey)\b", text, re.I))


def _clean(text) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _tokens(text: str) -> list:
    return [w for w in _WORD.findall(text.lower().replace("\u2019", "'")) if w not in _FILL]


def _near(a: list, b: list) -> bool:
    """The same request: the same words that matter, at most one of five different."""
    x, y = set(a), set(b)
    return x == y or len(x | y) >= 4 and len(x & y) >= 0.8 * len(x | y)


def same_as(text: str) -> tuple[str, str]:
    """(button that says this, what the text adds to it). A question about a commit is no commit, and "not yet" is none either."""
    low = _POLITE.sub("", text.lower().replace("\u2019", "'").strip(" .!"))
    if len(low.split()) <= 25 and (_ASKS.match(low) or not _QUESTION.search(low) and not _NOT_ASKED.search(low)):
        for button, rx in _SAME:
            m = rx.match(low)
            if m:
                rest = _tokens(low[m.end():])
                return button, text if len(rest) >= 2 else ""
    return "", ""


def _label(text: str) -> str:
    out = []
    for w in re.sub(r"^(?:please|now|ok(?:ay)?|can you|could you|also)\b[ ,]*", "", text.strip(" .!?"), flags=re.I).split():
        if len(" ".join([*out, w])) > 24:
            break
        out.append(w.strip(",;:"))
    while len(out) > 1 and out[-1].lower() in _FILL | {"or", "what", "from", "by", "at"}:
        out.pop()
    label = " ".join(out)
    return label[:1].upper() + label[1:]


def _file(root):
    return learn._folder(root) / "moves.json"


def _read(root) -> dict | None:
    """The store, a new one when there is none, None when somebody else wrote it or it is damaged: what the owner took
    away is in there, so it is not started over by itself."""
    try:
        doc = json.loads(_file(root).read_text(encoding="utf-8"))
        return doc if learn._signed(root, doc) and doc.get("v") == 1 else None
    except FileNotFoundError:
        return _new()
    except (OSError, ValueError):
        return None


def _new() -> dict:
    return {"v": 1, "sessions": [], "rows": {}, "asks": {}, "adds": {}, "gone": []}


def _load(root) -> dict:
    return _read(root) or _new()


def sound(root) -> bool:
    return _read(root) is not None and _read(learn.EVERYWHERE) is not None


def trust(root, fresh: bool = False) -> None:
    """On the owner's word: take over a file that Atlas did not write, or start over when it cannot be read."""
    for at in (root, learn.EVERYWHERE):
        if _read(at) is None:
            try:
                doc = json.loads(_file(at).read_text(encoding="utf-8"))
                doc = _new() if fresh or not isinstance(doc, dict) or not {"rows", "asks", "adds", "gone"} <= set(doc) else {k: v for k, v in doc.items() if k != "sig"}
            except (OSError, ValueError):
                doc = _new()
            _save(at, doc)


def _save(root, doc: dict) -> None:
    learn._write(_file(root), dict(doc, sig=learn._sign(root, {k: v for k, v in doc.items() if k != "sig"})))


def _count(bag: dict, text: str, moment: str, sid: str, now: int) -> None:
    """One more time for this request, or for one that says the same."""
    if refuse(text) or not _tokens(text) or len(text) < 4 or len(text.split()) > 30:
        return
    toks = _tokens(text)
    key = next((k for k, a in bag.items() if _near(toks, _tokens(a["text"]))), None) or learn._hash(" ".join(toks))
    a = bag.setdefault(key, {"text": text, "ways": {}, "moments": {}, "sessions": [], "times": 0, "at": now})
    a["ways"][text] = a["ways"].get(text, 0) + 1
    a["ways"] = dict(sorted(a["ways"].items(), key=lambda kv: -kv[1])[:4])
    a["text"] = next(iter(a["ways"]))
    a["moments"][moment] = a["moments"].get(moment, 0) + 1
    a["times"] += 1
    a["at"] = now
    if sid not in a["sessions"]:
        a["sessions"] = [*a["sessions"], sid][-20:]


def _tidy(bag: dict, now: int) -> None:
    for k in [k for k, a in bag.items() if now - a["at"] > FORGET]:
        del bag[k]
    for k in sorted(bag, key=lambda k: (bag[k]["times"], bag[k]["at"]))[: max(0, len(bag) - ASKS_CAP)]:
        del bag[k]


def _often(a: dict) -> bool:
    return a["times"] >= TIMES and len(a["sessions"]) >= SESSIONS


def _added(text: str, base: str) -> str:
    """What the owner added to a button's words before sending them, "" when nothing or too much changed."""
    old = {_clean(s) for s in re.split(r"(?<=[.!?:])\s+|\n", base)}
    new = [s for s in (_clean(p) for p in re.split(r"(?<=[.!?])\s+|\n", text)) if s and s not in old]
    return " ".join(new) if len(new) <= 2 else ""


def _typed(doc: dict, note: dict, sid: str, now: int) -> None:
    raw, moment = str(note.get("text") or ""), note["moment"]
    can = note.get("can") if isinstance(note.get("can"), list) else []
    base = note.get("base")
    if note.get("from") and isinstance(base, str) and _clean(base)[:60] and _clean(base)[:60] in _clean(raw):
        _use(doc, moment, note["from"])
        _count(doc["adds"].setdefault(str(note["from"]), {}), _added(raw, base), moment, sid, now)
        return
    if len(raw) > 600 or "\n" in raw.strip():
        return
    text = _clean(raw)
    button, more = same_as(text)
    if button:
        _use(doc, moment, button)
        if button in can or not can and moment == "any":
            if more:
                _count(doc["adds"].setdefault(button, {}), more, moment, sid, now)
            return
        if not more:
            return
    mine = next((k for k, a in doc["asks"].items() if _near(_tokens(text), _tokens(a["text"]))), None)
    if mine:
        _use(doc, moment, "learned:" + mine)
    _count(doc["asks"], text, moment, sid, now)


def _use(doc: dict, moment: str, button) -> None:
    rows = doc["rows"].setdefault(moment, [])
    if not rows or button in rows[-1][1]:
        rows.append([[], []])
    rows[-1][1].append(str(button)[:80])


def take(root, notes: list, session: str) -> None:
    """Put what happened into the store."""
    import atlas_memory

    if not learn.is_owner() or not sound(root):
        return
    with atlas_memory._file_lock(_file(root), timeout=5):
        doc = _load(root)
        before = json.dumps(doc)
        sid = learn._hash(session)
        if not doc.get("looked"):
            doc["looked"] = True
            for path, text in _typed_before(root, session):
                _seen(doc, path)
                _typed(doc, {"text": text, "moment": "any"}, path, len(doc["sessions"]))
        if notes:
            _seen(doc, sid)
        now = doc.get("count", 0)
        for n in notes[-NOTES_CAP:]:
            if not isinstance(n, dict) or n.get("moment") not in MOMENTS:
                continue
            if n.get("k") == "shown" and isinstance(n.get("ids"), list):
                doc["rows"].setdefault(n["moment"], []).append([[str(i)[:80] for i in n["ids"][:8]], []])
            elif n.get("k") == "used" and isinstance(n.get("id"), str):
                _use(doc, n["moment"], n["id"])
            elif n.get("k") == "typed":
                _typed(doc, n, sid, now)
        doc["rows"] = {m: r[-ROWS:] for m, r in doc["rows"].items()}
        for bag in (doc["asks"], *doc["adds"].values()):
            _tidy(bag, now)
        if json.dumps(doc) != before:
            _save(root, doc)


def _seen(doc: dict, sid: str) -> None:
    if sid not in doc["sessions"]:
        doc["sessions"] = [*doc["sessions"], sid][-60:]
        doc["count"] = doc.get("count", 0) + 1


def _typed_before(root, session: str):
    """(session, text) of what the owner typed in earlier sessions of this project, once, so that it does not start empty."""
    from pathlib import Path

    import atlas_habits

    for path in atlas_habits.past_transcripts(root):
        if Path(path).stem == session:
            continue
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if '"human"' not in line:
                    continue
                try:
                    row = json.loads(line)
                    text = row["message"]["content"]
                    if row["type"] != "user" or row["origin"]["kind"] != "human":
                        continue
                except (ValueError, KeyError, TypeError):
                    continue
                if isinstance(text, list):
                    text = " ".join(p.get("text", "") for p in text if isinstance(p, dict))
                if isinstance(text, str):
                    yield learn._hash(Path(path).stem), text


def _own_names(root) -> set:
    """Words that name this project: its folder and its remote."""
    import atlas_habits

    remote = " ".join(line.split()[1] for line in atlas_habits._git(root, "remote", "-v").splitlines() if len(line.split()) > 1)
    names = f"{learn._place(root).rsplit('/', 1)[-1]} {re.sub(r'^.*?[:/]+|[.]git', ' ', remote)}"
    return {w for w in re.findall(r"[^\W\d_]+", names.lower()) if len(w) > 1} - {"com", "org", "io", "github", "gitlab", "git", "the", "my", "of", "and", "project", "projects"}


def _names_a_project(text: str, own: set, known: set) -> bool:
    """True when it holds the name of this project, or of any other one Atlas has seen (those are known by hash)."""
    words = re.findall(r"[^\W\d_]+", re.sub(r"'s\b", "", text.lower().replace("\u2019", "'")))
    flat = "".join(words)
    return any(w in own or learn._hash("name|" + w) in known for w in words) or any(len(n) > 3 and n in flat for n in own)


def _wide(root, doc: dict) -> dict:
    """{key: ask} offered in every project. A request gets there when two projects had it; until then the shared file has
    its hash and the hash of the project."""
    import atlas_memory

    if _read(learn.EVERYWHERE) is None:
        return {}
    here, own = learn._hash(learn._place(root)), _own_names(root)
    with atlas_memory._file_lock(_file(learn.EVERYWHERE), timeout=5):
        wide = _load(learn.EVERYWHERE)
        before, seen = json.dumps(wide), wide.setdefault("seen", {})
        known = wide["names"] = sorted({*wide.get("names", []), *(learn._hash("name|" + w) for w in own)})
        mine = {learn._hash(" ".join(sorted(set(_tokens(a["text"])))), 16): a for a in doc["asks"].values() if not refuse(a["text"]) and not _names_a_project(a["text"], own, set(known))}
        for h, a in mine.items():
            seen.setdefault(h, {})[here] = a["times"]
        for h in [h for h, p in seen.items() if here in p and h not in mine]:
            if h not in wide["asks"]:
                del seen[h][here]
                if not seen[h]:
                    del seen[h]
        for h, a in mine.items():
            if len(seen[h]) >= 2 and sum(seen[h].values()) >= TIMES and h not in wide["gone"]:
                old = wide["asks"].get(h) or {"text": a["text"], "moments": {}}
                for m, n in a["moments"].items():
                    old["moments"][m] = max(n, old["moments"].get(m, 0))
                wide["asks"][h] = dict(old, times=sum(seen[h].values()))
        if json.dumps(wide) != before:
            _save(learn.EVERYWHERE, wide)
    return {h: a for h, a in wide["asks"].items() if h not in wide["gone"] and not refuse(a["text"]) and not _names_a_project(a["text"], set(), set(known))}


def _moments(a: dict) -> dict:
    """When it was asked. `any` stands for sessions from before the buttons learned, until enough is known."""
    known = {m: n for m, n in a["moments"].items() if m != "any"}
    return known if sum(known.values()) >= TIMES else dict(a["moments"])


def habits(root) -> dict:
    """What the buttons are told."""
    import atlas_habits

    data, trusted = learn.load(root)
    on = trusted and atlas_habits.on(data, "buttons")
    out = {"rates": {}, "asks": [], "words": {}, "project": {"checks": [], "along": [], "branch": "", "commit": ""}}
    if trusted:
        past = atlas_habits.history(root)
        out["project"] = {
            "checks": [{k: c[k] for k in ("cmd", "kind", "secs", "whole")} for c in atlas_habits.checks(data) if not c["one"]] if atlas_habits.on(data, "checks") else [],
            "along": past["along"] if atlas_habits.on(data, "along") else [], "branch": past["branch"], "commit": past["commit"],
        }
    if not on:
        return out
    doc = _load(root)
    for moment, rows in doc["rows"].items():
        rates = out["rates"].setdefault(moment, {})
        for shown, used in rows:
            for b in {*shown, *used}:
                r = rates.setdefault(b, [0, 0])
                r[0] += b in used
                r[1] += b in shown
    out["asks"] = [{k: b[k] for k in ("id", "label", "text", "moments", "times", "everywhere")} for b in buttons(root, doc) if b["on"]][:TOLD]
    for button, bag in doc["adds"].items():
        best = max((a for a in bag.values() if _often(a) and not refuse(a["text"])), key=lambda a: a["times"], default=None)
        if best:
            out["words"][button] = best["text"]
    return out


def buttons(root, doc: dict | None = None) -> list:
    """Every learned button, the most asked first: [{id, label, text, moments, times, everywhere, on}]."""
    doc = doc or _load(root)
    wide = _wide(root, doc)
    out = [{"id": "learned:e" + h, "label": _label(a["text"]), "text": a["text"], "moments": _moments(a), "times": a["times"], "everywhere": True, "on": True} for h, a in wide.items()]
    gone = _load(learn.EVERYWHERE)
    out += [dict(out_of(gone["asks"][h]), id="learned:e" + h, everywhere=True, on=False) for h in gone["gone"] if h in gone["asks"]]
    known = [set(_tokens(b["text"])) for b in out]
    for k, a in doc["asks"].items():
        if _often(a) and not refuse(a["text"]) and set(_tokens(a["text"])) not in known:
            out.append(dict(out_of(a), id="learned:" + k, everywhere=False, on=k not in doc["gone"]))
    return sorted(out, key=lambda b: (not b["on"], -b["times"]))


def out_of(a: dict) -> dict:
    return {"label": _label(a["text"]), "text": a["text"], "moments": _moments(a), "times": a["times"]}


def act(root, verb: str, bid: str) -> str:
    """drop or undo one learned button, on the owner's word. Returns an error, or ""."""
    import atlas_memory

    if not learn.is_owner():
        return learn.NOT_THE_OWNER
    key = bid.removeprefix("learned:")
    at = learn.EVERYWHERE if key.startswith("e") and len(key) == 17 else root
    key = key[1:] if at == learn.EVERYWHERE else key
    with atlas_memory._file_lock(_file(at), timeout=5):
        doc = _load(at)
        if key not in doc["asks"]:
            return f"no button {bid}"
        if verb not in ("drop", "undo"):
            return "a learned button can be dropped and brought back"
        doc["gone"] = [k for k in doc["gone"] if k != key] + ([key] if verb == "drop" else [])
        _save(at, doc)
    return ""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="atlas_moves", description="What the quick buttons learned in this project.")
    ap.add_argument("--root", required=True)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sync").add_argument("--session", default="")
    for verb in ("drop", "undo"):
        sub.add_parser(verb).add_argument("id")
    a = ap.parse_args(argv)
    raw = sys.stdin.read() if a.cmd == "sync" else ""
    learn.owner(a.root, learn.without_root(argv) + ([hashlib.sha256(raw.encode("utf-8")).hexdigest()] if raw else []))
    if a.cmd != "sync":
        error = act(a.root, a.cmd, a.id)
        print(error or "ok")
        return 1 if error else 0
    if not learn.enabled():
        return 1
    try:
        notes = json.loads(raw or "[]")
    except ValueError:
        notes = []
    data, trusted = learn.load(a.root)
    if trusted and "buttons" not in (data.get("off") or []):
        take(a.root, notes if isinstance(notes, list) else [], a.session)
    print(json.dumps(habits(a.root)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
