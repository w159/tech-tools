#!/usr/bin/env python3
"""Docs conformance for ANY project atlas runs in: check, and fix.

Two checks, one fixer, no project-specific knowledge.

**Naming.** `docs-ssot.md` says an artifact that records an *event* (a plan, an
audit, a spec, a lesson, a decision, a finding, an evidence capture) is named
`<YYYY-MM-DD>_<slug>` (underscore after the date) so a plain directory listing sorts chronologically. An
artifact that describes *living state* (architecture, features, wiki) is a bare
slug, because it is revised in place and a date would lie. Nothing enforced
this, and the convention itself had drifted: plans were specified both ways in
two different files, and audits were specified date-LAST.

A loose file directly in `docs/` that is not a canonical root file (README,
CHANGELOG, ROADMAP, ...) is also a violation: a classifiable one (plan, spec,
audit, ...) is moved into its dated subfolder; the rest are reported only.

**Structure.** `docs/` is the SSOT, and a project with no `docs/` (or missing a
base subfolder) has nowhere for the curator to write. The required set is the
scaffolder's own durable list, imported from it so the two cannot diverge; a
contract test pins that.

**Fixing.** `--fix` renames a misnamed artifact to its date-first form and then
rewrites every reference to it across the whole tree -- paths in markdown, in
code, and in comments -- because a rename that leaves dangling references has
traded one defect for a worse one. The date is *derived*, never invented: the
file's first commit date, else a date already embedded in the name, else its
mtime. Renames use `git mv` inside a repo so history follows the file.

Only the immediate child of a dated directory is judged. Anything deeper is
that artifact's internal structure (an audit hub's own `plans/`, `evidence/`)
and is none of this linter's business.

Stdlib only. Pure helpers for tests and hooks; git-backed helpers for
run-scoped use.
"""

from __future__ import annotations

import datetime
import os
import re
import subprocess
import sys
import time
from pathlib import Path

__all__ = [
    "DATED_DIRS",
    "LIVING_DIRS",
    "EXEMPT_NAMES",
    "is_dated_name",
    "violations",
    "changed_paths",
    "committed_paths",
    "all_artifact_paths",
    "derive_date",
    "plan_renames",
    "apply_renames",
    "rewrite_references",
    "structure_gaps",
    "required_docs_entries",
]

# Directories whose immediate children are dated event records.
DATED_DIRS = (
    "docs/plans",
    "docs/specs",
    "docs/lessons",
    "docs/decisions",
    "docs/audits",
    "docs/pulses",
    "docs/meetings",
    "docs/handoffs",
    ".atlas/findings",
    ".atlas/decisions",
    ".atlas/audits",
    ".atlas/evidence",
)
# Revised in place, so a date in the name would be a lie, not an ordering key.
LIVING_DIRS = (
    "docs/architecture",
    "docs/features",
    "docs/wiki",
    "docs/standards",
    "docs/reference",
    "docs/api",
)
# Index/placeholder files a scaffolder owns and the shared image folder; they are not event records.
EXEMPT_NAMES = frozenset({"README.md", "INDEX.md", "img", ".gitkeep", ".DS_Store"})

# <YYYY-MM-DD>_<slug>. The slug may itself start with a sequence number, which
# is how a same-day ordered set keeps its order (2026-06-23_01-packer-...).
from atlas_lazyre import lre  # noqa: E402
_DATED = lre(r"^(\d{4})-(\d{2})-(\d{2})_[a-z0-9][a-z0-9._-]*$")
# The retired hyphen form (YYYY-MM-DD-slug): migrated by the fixer, keeping its date.
_DATED_HYPHEN = lre(r"^(\d{4})-(\d{2})-(\d{2})-[A-Za-z0-9]")
_DATE_PREFIX_UNDERSCORE = lre(r"^\d{4}-\d{2}-\d{2}_")

# Root files a project legitimately keeps loose in docs/ (stem, case-insensitive).
ROOT_CANONICAL = frozenset(
    {
        "readme",
        "changelog",
        "roadmap",
        "agents",
        "claude",
        "glossary",
        "contributing",
        "security",
        "development",
        "index",
    }
)
_ROOT_DOC_SUFFIXES = (".md", ".markdown", ".txt", ".rst")
# (keywords, target folder); first match wins. "adr" is matched as a whole
# token so "quadrant" does not route to decisions.
_ROOT_ROUTES = (
    (("plan",), "docs/plans"),
    (("spec",), "docs/specs"),
    (("audit", "review", "inventory"), "docs/audits"),
    (("decision", "adr"), "docs/decisions"),
    (("lesson", "retro", "postmortem"), "docs/lessons"),
    (("meeting", "notes", "transcript"), "docs/meetings"),
    (("handoff",), "docs/handoffs"),
)
# A date anywhere but the front: the reported failure mode. Named separately
# because the fix is "move it", not "add one".
_DATE_ANYWHERE = lre(r"(\d{4})-(\d{2})-(\d{2})")
# Dates people type into loose file names. YYYYMMDD, then US month-first
# (M.D.YY, M-D-YYYY, M_D_YYYY). D.M is ambiguous and is read as US M.D.
_COMPACT_DATE = lre(r"(?<!\d)((?:19|20)\d{2})(\d{2})(\d{2})(?!\d)")
_US_DATE = lre(r"(?<!\d)(\d{1,2})[._-](\d{1,2})[._-](\d{4}|\d{2})(?!\d)")

# Text suffixes worth rewriting references inside. A rename that updates only
# markdown leaves the code and the comments pointing at a path that is gone.
_TEXT_SUFFIXES = frozenset(
    {
        ".md",
        ".markdown",
        ".txt",
        ".py",
        ".js",
        ".mjs",
        ".cjs",
        ".ts",
        ".tsx",
        ".jsx",
        ".json",
        ".jsonc",
        ".yaml",
        ".yml",
        ".toml",
        ".ini",
        ".cfg",
        ".sh",
        ".bash",
        ".zsh",
        ".ps1",
        ".rb",
        ".go",
        ".rs",
        ".java",
        ".cs",
        ".sql",
        ".html",
        ".css",
        ".env",
        ".gitignore",
        # .env.template / .env.example: the dotted name makes the suffix ".template", not ".env"
        ".template",
        ".example",
        "",
    }
)
_SKIP_DIRS = frozenset(
    {
        ".git",
        "node_modules",
        "__pycache__",
        ".venv",
        "venv",
        "dist",
        "build",
        ".mypy_cache",
    }
)
# This module and its tests cite example artifact names ("atlas-harden-2026-07-07")
# as documentation and as fixtures. A tree-wide bare-name rewrite would edit those
# citations and silently invert the tool's own meaning -- observed once: the fixer
# rewrote its test fixture so `is_dated_name("<compliant name>")` was asserted
# False, and three of its own tests failed. A fixer must never rewrite its own
# definition of the thing it fixes.
_SELF_OWNED = frozenset({"lint_docs_names.py", "test_lint_docs_names.py"})


def _norm(path: str) -> str:
    return str(path).replace("\\", "/").strip().lstrip("./")


def is_dated_name(name: str) -> bool:
    """True when `name` (basename, file suffix already stripped) is
    `<YYYY-MM-DD>_<slug>` with a calendar-shaped date and a safe slug."""
    m = _DATED.match(name)
    if not m:
        return False
    month, day = int(m.group(2)), int(m.group(3))
    return 1 <= month <= 12 and 1 <= day <= 31


def _dated_dir_for(rel: str) -> str | None:
    """The dated directory `rel` sits under, else None."""
    for d in DATED_DIRS:
        if rel.startswith(d + "/") and rel[len(d) + 1 :]:
            return d
    return None


def _is_root_file(rel: str) -> bool:
    """A doc-like file sitting directly in docs/ (not in a subfolder)."""
    return (
        rel.startswith("docs/")
        and "/" not in rel[5:]
        and rel.lower().endswith(_ROOT_DOC_SUFFIXES)
    )


def _root_target_dir(rel: str) -> str | None:
    """The dated folder a loose docs/ root file belongs in, else None."""
    low = rel[5:].lower()
    tokens = set(re.split(r"[^a-z0-9]+", low))
    for words, folder in _ROOT_ROUTES:
        for w in words:
            if (w in tokens) if w == "adr" else (w in low):
                return folder
    return None


def _slugify(text: str) -> str:
    """Filesystem-safe, Windows-safe, lowercase-kebab. Same derivation the
    docs-ssot naming rule specifies: a colon in a composed name makes the whole
    repo un-checkout-able on Windows."""
    out = re.sub(r"[^a-z0-9._-]+", "-", str(text).lower())
    out = re.sub(r"-{2,}", "-", out).strip("-._")
    return out or "untitled"


def violations(paths) -> list:
    """[(artifact_path, reason)] for every path breaking the dated-name rule.

    Pure: takes relative path strings, does no I/O. A living directory, a path
    deeper than the artifact, and an exempt name all pass. One artifact is
    reported once however many of its files changed.
    """
    out = []
    seen = set()
    for raw in paths or []:
        rel = _norm(raw)
        if not rel:
            continue
        if _is_root_file(rel):
            name = rel[5:]
            stem = name.rsplit(".", 1)[0]
            if name in EXEMPT_NAMES or stem.lower() in ROOT_CANONICAL or rel in seen:
                continue
            seen.add(rel)
            folder = _root_target_dir(rel)
            if folder:
                out.append(
                    (
                        rel,
                        "loose file in docs/ root: move into %s/ as "
                        "<YYYY-MM-DD>_<slug>" % folder,
                    )
                )
            else:
                # No dated keyword: a living subsystem doc. Filed undated.
                found = _name_date(stem)
                note = " (name date %s not kept)" % found[0] if found else ""
                out.append(
                    (
                        rel,
                        "loose file in docs/ root: move into docs/architecture/ "
                        "under its bare name%s" % note,
                    )
                )
            continue
        dated_dir = _dated_dir_for(rel)
        if dated_dir is None:
            continue
        artifact = rel[len(dated_dir) + 1 :].split("/", 1)[0]
        if artifact in EXEMPT_NAMES:
            continue
        key = dated_dir + "/" + artifact
        if key in seen:
            continue
        seen.add(key)
        stem = artifact[:-3] if artifact.endswith(".md") else artifact
        if is_dated_name(stem):
            continue
        if _DATED_HYPHEN.match(stem):
            reason = (
                "date separator must be '_' (%r): rename to <YYYY-MM-DD>_<slug>"
                % artifact
            )
        elif _DATE_PREFIX_UNDERSCORE.match(stem):
            reason = (
                "slug must be lowercase kebab-case (%r): rename to <YYYY-MM-DD>_<slug>"
                % artifact
            )
        elif _DATE_ANYWHERE.search(stem):
            reason = (
                "date is not first (%r): rename to <YYYY-MM-DD>_<slug> so a "
                "listing sorts by time, not by subject" % artifact
            )
        elif stem != stem.lower():
            reason = (
                "not lowercase and not dated (%r): rename to <YYYY-MM-DD>_<slug>"
                % artifact
            )
        else:
            reason = (
                "missing a leading date (%r): rename to <YYYY-MM-DD>_<slug>" % artifact
            )
        out.append((key, reason))
    return out


# --- discovery -----------------------------------------------------------------


def _repo_root(root: Path) -> str | None:
    try:
        out = subprocess.check_output(
            ["git", "-C", str(root), "rev-parse", "--show-toplevel"],
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        return out.decode(errors="replace").strip() or None
    except Exception:
        return None


def changed_paths(root: Path) -> list:
    """Paths changed in the working tree, index, and untracked.

    Run-scoped on purpose: the completion gate must not block on historical
    names nobody is touching, or a naming guard becomes a wedge.
    """
    repo_root = _repo_root(root)
    if repo_root is None:
        return []
    found: set = set()
    for args in (
        ["git", "-C", repo_root, "diff", "--name-only", "HEAD"],
        ["git", "-C", repo_root, "diff", "--name-only", "--cached"],
        ["git", "-C", repo_root, "ls-files", "--others", "--exclude-standard"],
    ):
        try:
            out = subprocess.check_output(args, stderr=subprocess.DEVNULL, timeout=5)
        except Exception:
            continue
        for line in out.decode(errors="replace").splitlines():
            line = line.strip()
            if line:
                found.add(line)
    return sorted(found)


def committed_paths(root: Path, paths, before: int = 0) -> set:
    """Those of `paths` (repo-relative) that the last commit has, a file as itself and a folder as itself. With `before`
    (epoch seconds) the last commit made until then. Empty without such a commit."""
    repo_root = _repo_root(root)
    wanted = sorted({p for q in paths for p in (q, *map(str, Path(q).parents)) if p not in ("", ".")})
    if repo_root is None or not wanted:
        return set()
    try:
        rev = "HEAD"
        if before:
            rev = subprocess.check_output(["git", "-C", repo_root, "rev-list", "-1", f"--before=@{before}", "HEAD"],
                                          stderr=subprocess.DEVNULL, timeout=5, text=True).strip()
            if not rev:
                return set()
        out = subprocess.check_output(  # -t: a folder is listed even when a path inside it is asked for too
            ["git", "-C", repo_root, "ls-tree", "-t", "-z", "--name-only", rev, "--", *wanted],
            stderr=subprocess.DEVNULL, timeout=5)
    except Exception:
        return set()
    return {p for p in out.decode(errors="replace").split("\0") if p}


def all_artifact_paths(root: Path) -> list:
    """Every immediate child of every dated directory, plus loose docs/ root files.

    Whole-tree mode, for a one-off migration rather than the run-scoped gate.
    """
    out = []
    for d in DATED_DIRS:
        base = Path(root) / d
        if not base.is_dir():
            continue
        try:
            for child in sorted(base.iterdir()):
                if child.name in EXEMPT_NAMES:
                    continue
                out.append("%s/%s" % (d, child.name))
        except OSError:
            continue
    docs = Path(root) / "docs"
    if docs.is_dir():
        try:
            out.extend("docs/" + c.name for c in sorted(docs.iterdir()) if c.is_file())
        except OSError:
            pass
    return out


# --- date derivation -----------------------------------------------------------


def _valid_ymd(y: int, m: int, d: int) -> str | None:
    try:
        return datetime.date(y, m, d).isoformat()
    except ValueError:
        return None


def _name_date(stem: str):
    """(iso, start, end) for the first real date embedded in `stem`, else None.
    Impossible dates (13.40.26, 20261340) are rejected, not guessed."""
    for m in _DATE_ANYWHERE.finditer(stem):
        iso = _valid_ymd(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if iso:
            return iso, m.start(), m.end()
    for m in _COMPACT_DATE.finditer(stem):
        iso = _valid_ymd(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if iso:
            return iso, m.start(), m.end()
    for m in _US_DATE.finditer(stem):
        year = int(m.group(3))
        year += 2000 if year < 100 else 0
        iso = _valid_ymd(year, int(m.group(1)), int(m.group(2)))
        if iso:
            return iso, m.start(), m.end()
    return None


def derive_date(root: Path, rel: str) -> str:
    """A real date for `rel`, never an invented one, in priority order:

    1. the date already embedded in its name (the author's own claim);
    2. the date of the commit that added it (git);
    3. its mtime.

    (1) outranks (2) because a trailing-date name like `atlas-harden-2026-07-07`
    already states the date the artifact is *about*, which is more accurate than
    when the file happened to be committed.
    """
    name = rel.rsplit("/", 1)[-1]
    stem = name[:-3] if name.endswith(".md") else name
    found = _name_date(stem)
    if found:
        return found[0]
    repo_root = _repo_root(root)
    if repo_root:
        try:
            out = subprocess.check_output(
                [
                    "git",
                    "-C",
                    repo_root,
                    "log",
                    "--diff-filter=A",
                    "--format=%ad",
                    "--date=short",
                    "-1",
                    "--",
                    rel,
                ],
                stderr=subprocess.DEVNULL,
                timeout=10,
            )
            stamp = out.decode(errors="replace").strip().splitlines()
            if stamp and re.fullmatch(r"\d{4}-\d{2}-\d{2}", stamp[0]):
                return stamp[0]
        except Exception:
            pass
    try:
        return time.strftime(
            "%Y-%m-%d", time.localtime((Path(root) / rel).stat().st_mtime)
        )
    except OSError:
        return time.strftime("%Y-%m-%d")


def plan_renames(root: Path, viols) -> list:
    """[(old_rel, new_rel)] for each violation, date-first and de-duplicated.

    The slug keeps everything the old name carried except the date it already
    had, so `atlas-harden-2026-07-07` becomes `2026-07-07_atlas-harden` rather
    than losing its subject. A loose docs/ root file moves into its dated
    folder; an unclassifiable one goes to docs/architecture/ undated.
    """
    plans = []
    taken = set()
    for old_rel, _reason in viols:
        parent, name = old_rel.rsplit("/", 1)
        if _is_root_file(old_rel) and _root_target_dir(old_rel) is None:
            # Living doc: bare lowercase-kebab name, no date. A collision is
            # skipped (reported by the caller), never overwritten.
            slug = re.sub(r"-{2,}", "-", _slugify(name).replace("_", "-")).strip("-")
            candidate = "docs/architecture/" + slug
            if candidate in taken or (Path(root) / candidate).exists():
                continue
            taken.add(candidate)
            plans.append((old_rel, candidate))
            continue
        if _is_root_file(old_rel):
            parent = _root_target_dir(old_rel)
        suffix = ".md" if name.endswith(".md") else ""
        stem = name[: -len(suffix)] if suffix else name
        date = derive_date(root, old_rel)
        # Strip the date the name already carried, wherever it sat.
        body = _DATE_ANYWHERE.sub("", stem)
        found = _name_date(body)
        if found:
            body = body[: found[1]] + body[found[2] :]
        slug = _slugify(body)
        if _is_root_file(old_rel):
            # loose names use snake case; slugs are kebab
            slug = (
                re.sub(r"-{2,}", "-", slug.replace("_", "-")).strip("-") or "untitled"
            )
        candidate = "%s/%s_%s%s" % (parent, date, slug, suffix)
        n = 2
        while candidate in taken or (
            (Path(root) / candidate).exists() and candidate != old_rel
        ):
            candidate = "%s/%s_%s-%d%s" % (parent, date, slug, n, suffix)
            n += 1
        if candidate == old_rel:
            continue
        taken.add(candidate)
        plans.append((old_rel, candidate))
    return plans


# --- applying ------------------------------------------------------------------


def apply_renames(root: Path, plans) -> list:
    """Rename each planned path. `git mv` inside a repo so history follows the
    file; plain rename otherwise. Returns the plans that actually moved."""
    repo_root = _repo_root(root)
    moved = []
    for old_rel, new_rel in plans:
        old = Path(root) / old_rel
        new = Path(root) / new_rel
        if not old.exists():
            continue
        new.parent.mkdir(parents=True, exist_ok=True)
        done = False
        if repo_root:
            try:
                subprocess.check_call(
                    ["git", "-C", repo_root, "mv", old_rel, new_rel],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=15,
                )
                done = True
            except Exception:
                done = False
        if not done:
            try:
                os.rename(old, new)
            except OSError:
                continue
        moved.append((old_rel, new_rel))
    return moved


def _text_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
        for fn in filenames:
            if fn in _SELF_OWNED:
                continue  # never rewrite our own examples/fixtures
            if Path(fn).suffix.lower() in _TEXT_SUFFIXES:
                yield Path(dirpath) / fn


def _distinctive(stem: str) -> bool:
    """A name that opens with a number or carries a date (`00-MASTER-plan`, `harden-2026-07-07`) means the
    artifact wherever it stands. Any other word (`img`, `dark-mode`, `utf-8`) is also an identifier in code,
    and a date or number alone (`2026-07-07`, `1-1`) is a value."""
    return bool(re.search(r"^\d+[-_]|\d{4}-\d{2}-\d{2}|\d{8}", stem) and re.search(r"[A-Za-z]{2}", stem))


def _join(folder: str, rel: str) -> str:
    return os.path.normpath(os.path.join(folder, rel)).replace(os.sep, "/")


def _new_reference(root: Path, was: str, now: str, lead: str, name: str, hits, linked: bool, opened: bool, taken):
    """The new text for `lead + name`, or None when it is not a reference to a moved artifact.

    `was` and `now` are the folder of the file that holds it, before and after the renames; `hits` are the
    (old_rel, new_rel, is_stem) whose name or stem this is; `linked` says it stands as a Markdown link target,
    `opened` that a `/` follows it; `taken` holds the names other files still have."""
    if lead.startswith("//"):
        return None  # a web address: nothing says it is this repository
    token = lead + name
    here = _join(was, token)
    for old, new, stem in hits:
        target = old[:-3] if stem else old
        plain_folder = not lead and "." not in name and not _distinctive(name)
        if here == target and (linked or opened or not plain_folder):
            return os.path.relpath(new[:-3] if stem else new, now or ".").replace(os.sep, "/")
    for path in {here, token} if lead else {here}:
        spot = root / path.lstrip("/")
        # `./plans/pricing` in an import is `plans/pricing.ts`.
        if spot.exists() or (spot.parent.is_dir() and any(p.stem == spot.name for p in spot.parent.iterdir())):
            return None  # another file of the same name
    body = re.sub(r"^(?:\.\.?/)+", "", token)
    for old, new, stem in hits:
        old, new = (old[:-3], new[:-3]) if stem else (old, new)
        if body == old or body.endswith("/" + old):
            return token[: -len(old)] + new
        if "/" in body and old.endswith("/" + body):
            return token[: -len(body)] + new.split("/", old[: -len(body)].count("/"))[-1]
    if lead or len(hits) != 1:
        return None
    old, new, stem = hits[0]
    if old.rsplit("/", 1)[-1] in taken:
        return None
    if _distinctive(name) or ("." in name and not stem):
        new = new.rsplit("/", 1)[-1]
        return new[:-3] if stem else new
    return None


def _rebase_links(root: Path, text: str, was: str, now: str) -> str:
    """Relative Markdown links of a file that moved from folder `was` to `now`, pointed at the same files."""

    def fix(m):
        target = _join(was, m[2])
        return m[1] + os.path.relpath(target, now).replace(os.sep, "/") if (root / target).exists() else m[0]

    return re.sub(r"(\]\(<?|^\[[^\]\n]+\]:[ \t]*<?)(?![/#])([^\s()<>#:]+)", fix, text, flags=re.M)


def rewrite_references(root: Path, moved) -> list:
    """Rewrite every reference to a moved artifact, tree-wide, in prose, code and comments.

    Each mention is resolved from the file that holds it, then as a full or partial path, so another file
    of the same name is left alone. A name on its own changes when it is a filename with an extension or is
    distinctive (see _distinctive). Relative links inside a file that changed folder are pointed anew.

    shortcut: a path that code joins from pieces (`ROOT / "docs" / "X.md"`) is not seen as a path; read the
    listed files after a move to another folder.

    Returns the list of files changed.
    """
    if not moved:
        return []
    root = Path(root)
    names: dict = {}
    for old, new in moved:
        name = old.rsplit("/", 1)[-1]
        names.setdefault(name, []).append((old, new, False))
        if " " in name:
            names.setdefault(name.replace(" ", "%20"), []).append((old, new, False))
        if name.endswith(".md"):
            names.setdefault(name[:-3], []).append((old, new, True))
    taken = set()  # names on disk after the renames: a bare mention of one may mean that file
    for _, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
        taken.update(filenames)
    # Longest first: `plan.md` before its stem. A stem before another extension (`plan.html`) is no match.
    pattern = re.compile(
        r"(?<![\w./%~-])((?:[^\s/\"'`()\[\]<>{}|,:;@*=!#]*/)*)("
        + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
        + r")(?![\w-]|\.\w)"
    )
    touched = []
    for path in _text_files(root):
        try:
            original = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        rel = path.relative_to(root).as_posix() if path.is_relative_to(root) else str(path)
        before = next((old + rel[len(new):] for old, new in moved if rel == new or rel.startswith(new + "/")), rel)
        was, now = os.path.dirname(before), os.path.dirname(rel)
        markdown = path.suffix.lower() in (".md", ".markdown")

        def swap(m, was=was, now=now, markdown=markdown):
            linked = markdown and re.search(r"(?:\]\(<?|\]:[ \t]*<?)$", m.string[max(0, m.start() - 8) : m.start()])
            opened = m.string[m.end() : m.end() + 1] == "/"
            new = _new_reference(root, was, now, m[1], m[2].replace("%20", " "), names[m[2]], bool(linked), opened, taken)
            return m[0] if new is None else new

        updated = original
        if markdown and was != now and rel in {new for _, new in moved}:
            updated = _rebase_links(root, updated, was, now)
        if any(n in updated for n in names):
            updated = pattern.sub(swap, updated)
        if updated != original:
            try:
                path.write_text(updated, encoding="utf-8")
            except OSError as exc:
                # A read-only or immutable file (chflags uchg) kept a dangling reference; say so.
                print("lint_docs_names: could not rewrite %s: %s" % (path, exc), file=sys.stderr)
                continue
            touched.append(rel)
    return sorted(touched)


# --- structure -----------------------------------------------------------------


def required_docs_entries() -> list:
    """The durable `docs/` entries a project must have, taken from the
    scaffolder's own list so the check and the creator cannot diverge.

    Falls back to a literal copy only if the scaffolder cannot be imported; a
    contract test asserts the two agree.
    """
    fallback = [
        "CHANGELOG.md",
        "ROADMAP.md",
        "architecture",
        "decisions",
        "plans",
        "specs",
        "features",
        "lessons",
        "wiki",
    ]
    try:
        import importlib.util

        scaffold = (
            Path(__file__).resolve().parent.parent
            / "skills"
            / "atlas-setup"
            / "scripts"
            / "scaffold_docs.py"
        )
        spec = importlib.util.spec_from_file_location("_atlas_scaffold", scaffold)
        if spec is None or spec.loader is None:
            return fallback
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return [name for name, _is_dir in mod.DURABLE_ENTRIES]
    except Exception:
        return fallback


def structure_gaps(root: Path) -> list:
    """Missing durable `docs/` entries, as [(relpath, reason)].

    Project-adaptive subfolders (`api/`, `standards/`, `glossary.md`) are NOT
    required: they exist only when the project needs them, and demanding them
    everywhere is the busywork the SSOT rules explicitly avoid. The root
    `README.md` is included because gate condition (e) already requires it.
    """
    gaps = []
    base = Path(root)
    if not (base / "docs").is_dir():
        return [("docs/", "no docs/ tree: the project documentation SSOT is missing")]
    for entry in required_docs_entries():
        target = base / "docs" / entry
        if entry.endswith(".md"):
            if not target.is_file():
                gaps.append(("docs/" + entry, "required docs file is missing"))
        elif not target.is_dir():
            gaps.append(("docs/" + entry + "/", "required docs subfolder is missing"))
    if not (base / "README.md").is_file():
        gaps.append(("README.md", "root README is missing"))
    return gaps


# --- CLI -----------------------------------------------------------------------


def _cli(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--help" in args or "-h" in args:
        print(
            "usage: lint_docs_names.py [--root DIR] [--all] [--fix] [--structure] [paths...]"
        )
        return 0
    root = Path(os.getcwd())
    if "--root" in args:
        i = args.index("--root")
        root = Path(args[i + 1]) if i + 1 < len(args) else root
        del args[i : i + 2]
    do_fix = "--fix" in args
    whole = "--all" in args
    with_structure = "--structure" in args
    args = [a for a in args if not a.startswith("-")]
    explicit = bool(args)

    if whole:
        paths = all_artifact_paths(root)
        scope = "whole tree"
    elif explicit:
        paths = args
        scope = "explicit"
    else:
        paths = changed_paths(root)
        scope = "changed files"

    rc = 0
    if with_structure:
        gaps = structure_gaps(root)
        if gaps:
            rc = 1
            print("docs structure gaps (%d):" % len(gaps))
            for path, reason in gaps:
                print("  %s -- %s" % (path, reason))
            print(
                "  -> ask the user to run /atlas:atlas-setup, or "
                'python3 "%s" <repo-root> (idempotent)'
                % (
                    Path(__file__).resolve().parent.parent
                    / "skills"
                    / "atlas-setup"
                    / "scripts"
                    / "scaffold_docs.py"
                )
            )
        else:
            print("docs structure OK")

    bad = violations(paths)
    if not bad:
        print("docs naming OK (%d path(s) checked, %s)" % (len(paths), scope))
        return rc

    if not do_fix:
        print("docs naming violations (%d):" % len(bad))
        targets = dict(plan_renames(root, bad))  # read-only: nothing is moved
        for path, reason in bad:
            print("  %s -- %s" % (path, reason))
            if path in targets:
                print("      -> %s" % targets[path])
        print(
            "\nDated records are <YYYY-MM-DD>_<slug> so a listing sorts chronologically. "
            "See docs-ssot.md 'Naming conventions'. Re-run with --fix to rename "
            "them and rewrite every reference."
        )
        return 1

    plans = plan_renames(root, bad)
    moved = apply_renames(root, plans)
    touched = rewrite_references(root, moved)
    print("renamed %d artifact(s):" % len(moved))
    for old_rel, new_rel in moved:
        print("  %s -> %s" % (old_rel, new_rel))
    print("rewrote references in %d file(s)%s" % (len(touched), ":" if touched else ""))
    for path in touched:
        print("  %s" % path)
    planned = {old for old, _new in plans}
    by_hand = [(p, r) for p, r in bad if p not in planned]
    if by_hand:
        rc = 1
        print("NEEDS A HUMAN (%d), not auto-moved:" % len(by_hand))
        for path, reason in by_hand:
            print("  %s -- %s" % (path, reason))
    remaining = violations([new for _old, new in moved])
    if remaining:
        print("STILL NON-CONFORMANT (%d):" % len(remaining))
        for path, reason in remaining:
            print("  %s -- %s" % (path, reason))
        return 1
    return rc


if __name__ == "__main__":
    raise SystemExit(_cli())
