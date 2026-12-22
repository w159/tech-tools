#!/usr/bin/env python3
"""Append one verdict to `.atlas/.run/findings.json`.

Why this exists: the completion gate's condition (b) requires an entry with
status "verified" in findings.json, but atlas:verifier runs with
`disallowedTools` blocking Write/Edit/NotebookEdit (and legacy MultiEdit). It had no write path to the file
its verdict is supposed to land in, so verdicts came back as prose, the gate
tripped, and the orchestrator re-dispatched. Bash IS allowed to the verifier,
so this CLI is the write path: one command, no file bytes in context, no
chance of corrupting the ledger with a hand-rolled heredoc.

Schema is the one in atlas-orchestrate/references/scaffolding.md. The `status`
enum is verified | rejected | needs-evidence | open, and only "verified"
satisfies the gate.

Usage:
    python3 atlas_finding.py recent [-n 5]   # newest durable records
    python3 atlas_finding.py --id S3 --status verified \\
        --title "budget read path sums all income rows" \\
        --evidence "backend/tests/test_budget.py::test_multi_income" \\
        --reproduction "pytest backend/tests/test_budget.py -q"

Exits 0 on success and prints the written entry. Exits 1 with a message on a
bad status or an unwritable path -- a silent failure here would recreate the
exact bug this file fixes.

Stdlib only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import atlas_paths  # noqa: E402
from atlas_memory import _file_lock  # noqa: E402

STATUSES = ("verified", "rejected", "needs-evidence", "open")
RELPATH = (".atlas", ".run", "findings.json")
TERMINAL = ("verified", "rejected")
_MARK = ("<!-- atlas-findings:start -->", "<!-- atlas-findings:end -->")
_REC = re.compile(r"^\d{4}-\d\d-\d\d_.+\.md$")


def find_root(start: Path) -> Path | None:
    """Project root for start via the shared resolver (atlas_paths), or None
    when it holds no .git, docs/ or .atlas/ (a bare dir is not a project)."""
    root = Path(atlas_paths.project_root(str(start)))
    markers = (".git", "docs", ".atlas")
    return root if any((root / m).exists() for m in markers) else None


def _quarantine(path: Path) -> Path | None:
    """Move an unparseable ledger aside (findings.json.corrupt-<ns>) so a later
    save cannot silently erase it. Returns the new path, or None if the move failed."""
    dest = path.with_name(f"{path.name}.corrupt-{time.time_ns()}")
    try:
        os.replace(path, dest)
    except OSError:
        return None
    return dest


def load(path: Path) -> list:
    """Existing findings as a list. A missing file starts fresh; a file holding
    {"findings": [...]} is unwrapped so both shapes round-trip. A file that exists
    but is unreadable/corrupt is quarantined with a stderr warning, never dropped."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    # Any other OSError (EACCES, EIO, a transient lock) says nothing about the content: it propagates so a
    # readable-later ledger is never quarantined and replaced by a fresh one.
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("findings"), list):
        return data["findings"]
    moved = _quarantine(path)
    print(
        "atlas_finding: WARNING %s is corrupt or not a findings ledger; %s"
        % (path, "preserved as %s" % moved if moved else "could not be preserved"),
        file=sys.stderr,
    )
    return []


def save(path: Path, findings: list) -> None:
    """Atomic write so a crash mid-append cannot truncate the durable ledger."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / (".%s.tmp%d" % (path.name, os.getpid()))
    tmp.write_text(json.dumps(findings, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _writer(by: str | None) -> str:
    """Who stamped the row. Defaulting to atlas:verifier labelled the lead's own
    test records as independent verification; the honest default is the caller:
    the tmux worker's name when one is set, else the lead."""
    if by and by.strip():
        return by.strip()
    name = (os.environ.get("ATLAS_WORKER_NAME") or "").strip()
    if not name:
        return "lead"
    # The env var alone is not identity: a process can set it. When the board issued this
    # worker an owner token (atlas_mux spawn), the name counts only with a matching token.
    import atlas_todo

    root = os.environ.get("ATLAS_PROJECT_ROOT") or None
    # No issued token, or a wrong one: the name is a claim, not identity, so the row is the lead's.
    if not (
        atlas_todo.owner_token_issued(root, name)
        and atlas_todo.verify_owner_token(root, name, os.environ.get("ATLAS_OWNER_TOKEN"))
    ):
        return "lead"
    return name


_TMP_PREFIXES = ("/tmp/", "/private/tmp/", "/var/folders/", "/private/var/folders/")
_PATHLIKE_RE = re.compile(r"/|::|\.[A-Za-z]\w*(:\d+)*$")


def _only_tmp_evidence(evidence: list) -> bool:
    """True when the evidence cites paths or test ids and every one lives in a scratch directory."""
    cited = [t for e in evidence for t in (w.strip("\"'`()[],;:.") for w in str(e).split()) if _PATHLIKE_RE.search(t)]
    return bool(cited) and all(t.startswith(_TMP_PREFIXES) for t in cited)


def build_entry(args: argparse.Namespace) -> dict:
    row = {
        "id": args.id,
        "surface": args.surface,
        "category": args.category,
        "severity": args.severity,
        "title": args.title,
        "evidence": args.evidence or [],
        "doc_refs": args.doc_ref or [],
        "reproduction": args.reproduction or "",
        "proposed_fix": args.proposed_fix or "",
        "blast_radius": args.blast_radius,
        "status": args.status,
        "verified_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "verified_by": _writer(args.by),
        # who actually ran this stamper (--by cannot change it): the completion gate reads
        # verified_by == stamped_by as a self-stamp.
        "stamped_by": _writer(None),
    }
    # The phase ledger's verify gate accepts only a row signed here (phase key under $ATLAS_HOME).
    try:
        import atlas_phase

        row["sig"] = atlas_phase.sign_row(row)
    except OSError as exc:
        print("atlas_finding: WARNING row not signed (%s)" % exc, file=sys.stderr)
    return row


# --- durable per-finding records ----------------------------------------------
# findings.json is run scratch; a terminal verdict is also written to
# <root>/.atlas/findings/<date>_<slug>.md so later sessions can retrieve it.


def _slug(fid) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(fid).lower()).strip("-") or "finding"


def _as_list(v) -> list:
    return [str(x) for x in v] if isinstance(v, list) else ([str(v)] if v else [])


def _record_id(path: Path) -> str:
    try:
        for line in path.read_text(encoding="utf-8").splitlines()[:12]:
            if line.startswith("- id: "):
                return line[6:].strip()
    except OSError:
        pass
    return ""


def _find_record(fdir: Path, fid: str) -> Path | None:
    """The one record for fid, or None. A slug collision between two different
    ids gets a numeric suffix, so the id line (not the name) is the identity."""
    base = _slug(fid)
    for cand in sorted(fdir.glob("*_%s.md" % base)) + sorted(fdir.glob("*_%s-[0-9]*.md" % base)):
        if _record_id(cand) == str(fid):
            return cand
    return None


def _render(fid, entries: list) -> str:
    last = entries[-1]
    ev = _as_list(last.get("evidence"))
    refs = _as_list(last.get("doc_refs"))
    hist = [
        "- %s %s by %s: %s"
        % (e.get("verified_at", "?"), e.get("status"), e.get("verified_by") or e.get("verifier", "?"),
           str(e.get("title") or e.get("claim") or "")[:120])
        for e in entries[:-1]
    ]
    out = [
        "# %s: %s" % (fid, last.get("title") or last.get("claim") or ""),
        "",
        "- id: %s" % fid,
        "- status: %s" % last.get("status"),
        "- verified_by: %s" % (last.get("verified_by") or last.get("verifier", "")),
        "- verified_at: %s" % last.get("verified_at", ""),
        "",
        "## Evidence",
        *(["- %s" % x for x in ev] or ["- none recorded"]),
        "",
        "## Reproduction",
        str(last.get("reproduction") or "none recorded"),
        "",
        "## Proposed fix",
        str(last.get("proposed_fix") or "none recorded"),
        "",
        "## Doc refs",
        *(["- %s" % x for x in refs] or ["- none"]),
        "",
        "## History",
        *(hist or ["- no earlier verdicts"]),
        "",
    ]
    return "\n".join(out)


def sync_record(root: Path, findings: list, fid, apply: bool = True) -> Path | None:
    """Write or update the single record for fid from its ledger entries.
    Returns the path, or None when fid has no terminal verdict yet."""
    entries = [e for e in findings if isinstance(e, dict) and e.get("id") == fid]
    term = [e for e in entries if e.get("status") in TERMINAL]
    if not term:
        return None
    fdir = Path(root) / ".atlas" / "findings"
    path = _find_record(fdir, fid)
    if path is None:
        date = str(term[0].get("verified_at") or "")[:10]
        if not re.match(r"^\d{4}-\d\d-\d\d$", date):
            date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        base, n = _slug(fid), 1
        path = fdir / ("%s_%s.md" % (date, base))
        while path.exists():  # same slug, different id
            n += 1
            path = fdir / ("%s_%s-%d.md" % (date, base, n))
    if apply:
        fdir.mkdir(parents=True, exist_ok=True)
        path.write_text(_render(fid, entries), encoding="utf-8")
    return path


def _scan(root: Path) -> list:
    """[{date, id, status, title, path}] for every record, newest first."""
    fdir = Path(root) / ".atlas" / "findings"
    rows = []
    for f in fdir.glob("*.md") if fdir.is_dir() else []:
        if not _REC.match(f.name):
            continue
        meta = {}
        try:
            lines = f.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines[:12]:
            m = re.match(r"^- (id|status): (.*)$", line)
            if m:
                meta[m.group(1)] = m.group(2).strip()
        title = lines[0].split(": ", 1)[-1] if lines else ""
        rows.append({"date": f.name[:10], "id": meta.get("id", ""), "status": meta.get("status", ""),
                     "title": title, "path": str(f)})
    return sorted(rows, key=lambda r: (r["date"], r["path"]), reverse=True)


def rebuild_index(root: Path) -> Path:
    """Rewrite the generated table in findings/INDEX.md; text outside the
    markers (the hand-kept header and legacy rows) is left alone."""
    idx = Path(root) / ".atlas" / "findings" / "INDEX.md"
    rows = _scan(root)
    table = ["| Date | Id | Status | Title | Link |", "|---|---|---|---|---|"]
    for r in rows:
        title = r["title"].replace("|", "/")
        table.append("| %s | %s | %s | %s | [%s](%s) |" % (
            r["date"], r["id"].replace("|", "/"), r["status"], title,
            Path(r["path"]).name, Path(r["path"]).name))
    block = "\n".join([_MARK[0], *table, _MARK[1]])
    try:
        text = idx.read_text(encoding="utf-8")
    except OSError:
        text = "# Findings index\n\nDurable, dated record of stamped findings.\n"
    if _MARK[0] in text and _MARK[1] in text:
        a, b = text.index(_MARK[0]), text.index(_MARK[1]) + len(_MARK[1])
        text = text[:a] + block + text[b:]
    else:
        text = text.rstrip("\n") + "\n\n## Stamped records\n\n" + block + "\n"
    idx.parent.mkdir(parents=True, exist_ok=True)
    idx.write_text(text, encoding="utf-8")
    return idx


def _record_index(fdir: Path) -> tuple[dict, dict]:
    exact, suffixed = {}, {}
    try:
        names = sorted(n for n in os.listdir(fdir) if n.endswith(".md"))
    except OSError:
        return exact, suffixed
    for name in names:
        stem = name[:-3]
        for m in re.finditer("_", stem):
            rest = stem[m.end():]
            exact.setdefault(rest, []).append(fdir / name)
            for d in re.finditer(r"-(?=[0-9])", rest):
                suffixed.setdefault(rest[:d.start()], []).append(fdir / name)
    return exact, suffixed


def backfill_findings(root, apply: bool = False) -> dict:
    """Records for every terminal finding already in findings.json that has none.
    Dry-run unless apply. Entries without an id (older batch/claim shape) cannot
    be keyed per id and are counted in `no_id`, not written."""
    root = Path(root)
    findings = load(root.joinpath(*RELPATH))
    dicts = [e for e in findings if isinstance(e, dict)]
    ids = list(dict.fromkeys(e["id"] for e in dicts if e.get("id")))
    no_id = sum(1 for e in dicts if not e.get("id") and e.get("status") in TERMINAL)
    terminal = {e["id"] for e in dicts if e.get("id") and e.get("status") in TERMINAL}
    exact, suffixed = _record_index(root / ".atlas" / "findings")
    ids_cache: dict = {}

    def _has(fid) -> bool:
        base = _slug(fid)
        seen = set()
        for cand in sorted(set(exact.get(base, ()))) + sorted(set(suffixed.get(base, ()))):
            if cand in seen:
                continue
            seen.add(cand)
            if cand not in ids_cache:
                ids_cache[cand] = _record_id(cand)
            if ids_cache[cand] == str(fid):
                return True
        return False

    todo, have = [], 0
    for fid in ids:
        if fid not in terminal:
            continue
        if _has(fid):
            have += 1
        else:
            todo.append(fid)
    if apply:
        for fid in todo:
            sync_record(root, findings, fid)
        if todo:
            rebuild_index(root)
    return {"would_write" if not apply else "wrote": len(todo), "already_recorded": have, "no_id_skipped": no_id}


def missing_records(root) -> int:
    return backfill_findings(root, apply=False).get("would_write", 0)


def recent(root, n: int = 5) -> list:
    """Newest n records as [{id, title, status, path}]."""
    return [{k: r[k] for k in ("id", "title", "status", "path")} for r in _scan(Path(root))[:n]]


def _log_verified(root: Path, fid: str) -> None:
    """One event on the current run, so verifier coverage counts a test-verified
    finding. Fail-soft: the ledger is already written and nothing here may undo that."""
    try:
        import atlas_db
        from atlas_mux import _lead_run

        run_id = _lead_run(str(root), None)[0]
        if run_id is None:
            return
        conn = atlas_db.connect()
        try:
            atlas_db.log_event(conn, run_id, atlas_db.VERIFIED_EVENT, str(fid), False)
        finally:
            conn.close()
    except Exception:
        pass


def main(argv: list | None = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["recent"]:
        rp = argparse.ArgumentParser(prog="atlas_finding.py recent")
        rp.add_argument("-n", type=int, default=5)
        rp.add_argument("--root")
        ra = rp.parse_args(argv[1:])
        rroot = Path(ra.root) if ra.root else find_root(Path.cwd())
        for r in recent(rroot, ra.n) if rroot else []:
            print("%s [%s] %s -> %s" % (r["id"], r["status"], r["title"], r["path"]))
        return 0
    p = argparse.ArgumentParser(description="Append a verdict to findings.json")
    p.add_argument("--id", required=True, help="stage or finding id, e.g. S3 or BE-014")
    p.add_argument("--status", required=True, choices=STATUSES)
    p.add_argument("--title", required=True, help="one line")
    p.add_argument("--evidence", action="append", help="repeatable: path, test id, log")
    p.add_argument("--reproduction", help="exact command that demonstrates it")
    p.add_argument("--proposed-fix", dest="proposed_fix")
    p.add_argument("--doc-ref", action="append")
    p.add_argument("--surface", default="backend")
    p.add_argument("--category", default="correctness")
    p.add_argument("--severity", default="medium")
    p.add_argument("--blast-radius", dest="blast_radius", default="module")
    p.add_argument(
        "--by",
        default=None,
        help="writer identity; default: $ATLAS_WORKER_NAME, else 'lead'. "
        "atlas:verifier passes --by atlas:verifier explicitly",
    )
    p.add_argument("--root", help="project root; defaults to detection from cwd")
    p.add_argument("--json", action="store_true", help="also print the written entry as JSON")
    args = p.parse_args(argv)

    if args.status == "verified" and _only_tmp_evidence(args.evidence or []):
        print(
            "atlas_finding: refused: every cited evidence path is in a temporary directory and will vanish. "
            "Cite a test id, a repo file, or a file under .atlas/evidence/.",
            file=sys.stderr,
        )
        return 1
    root = Path(args.root) if args.root else find_root(Path.cwd())
    if root is None:
        print(
            "atlas_finding: no project root (no docs/ or .atlas/ above cwd). "
            "Pass --root explicitly.",
            file=sys.stderr,
        )
        return 1

    path = root.joinpath(*RELPATH)
    entry = build_entry(args)
    try:
        with _file_lock(path):
            findings = load(path)
            findings.append(entry)
            save(path, findings)
            if entry["status"] in TERMINAL:
                # inside the lock: two concurrent stamps would otherwise race on the record and INDEX.md
                try:  # fail open: the ledger write above is the gate's source of truth
                    if sync_record(root, findings, entry["id"]):
                        rebuild_index(root)
                except Exception as exc:
                    print("atlas_finding: record not written: %s" % exc, file=sys.stderr)
    except OSError as exc:
        print("atlas_finding: could not write %s: %s" % (path, exc), file=sys.stderr)
        return 1
    if entry["status"] == "verified":
        _log_verified(root, entry["id"])
    # The caller passed every field, so the default confirms in one line (the output stays in its context).
    if args.json:
        print("wrote %s -> %s" % (path, json.dumps(entry)))
    else:
        print("wrote %s [%s] -> %s" % (entry["id"], entry["status"], path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
