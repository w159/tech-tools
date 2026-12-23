"""Candidate tasks for atlas_history_bench, mined from this repo's merged fix commits.

A candidate is only a proposal: `atlas_history_bench.py validate` decides whether it fails before the fix and passes
after it. Tier, flags and rank are computed from git alone, so mining needs no model call.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SLOW_TEST_RE = re.compile(r"tui|dashboard|panefeed|tmux|colony|mux|team|dash_|omp_")
SRC_RE = re.compile(r"^plugins/atlas/(hooks|scripts)/[^/]+\.py$")
TEST_RE = re.compile(r"(^|/)(test_[^/]*\.py|[^/]*_test\.py|conftest\.py)$")
FIX_RE = re.compile(r"fix|bug|regress|crash|leak|wrong|false|race|stale|never|survive", re.I)
GENERATED_RE = re.compile(
    r"(\.lock|\.mcpb|\.min\.js|\.snap|package-lock\.json|server\.mjs)$|(^|/)(dist|build|__snapshots__)/"
)
EASY_MAX_FILES, EASY_MAX_LINES, HARD_LINES, HUGE_LINES = 3, 100, 400, 2000
# Under this many words a commit message cannot seed a task statement without rereading the diff.
THIN_WORDS = 15
EXCLUDING_FLAGS = ("revert", "generated_only", "huge")


def git(*args, cwd=REPO):
    p = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, timeout=300)
    if p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed in {cwd}: {p.stderr.strip()[:400]}")
    return p.stdout


def is_test_path(path: str) -> bool:
    return bool(TEST_RE.search(path)) or "/tests/" in "/" + path


def classify_files(name_status_lines):
    """Split `git show --name-status` rows into (src, tests, other_count). src = modified atlas hook/script modules."""
    src, tests, other = [], [], 0
    for row in name_status_lines:
        if "\t" not in row:
            continue
        status, path = row.split("\t", 1)
        if is_test_path(path) and path.startswith("plugins/atlas/") and status[:1] in ("M", "A"):
            tests.append(path)
        elif SRC_RE.match(path) and not is_test_path(path) and status[:1] == "M":
            src.append(path)
        else:
            other += 1
    return src, tests, other


def parse_numstat(text: str) -> dict:
    """path -> added plus deleted lines. Binary files report `-` and count 0."""
    out = {}
    for row in text.splitlines():
        parts = row.split("\t", 2)
        if len(parts) == 3:
            out[parts[2]] = sum(int(n) for n in parts[:2] if n.isdigit())
    return out


def area(path: str) -> str:
    """plugins/<name>/<dir> for plugin files, else the top directory."""
    parts = path.split("/")
    keep = 3 if parts[0] == "plugins" else 1
    return "/".join(parts[:-1][:keep]) or "."


def tier(src: list, tests: list, numstat: dict) -> str:
    """Size of the code the fix touches; docs, versions and changelogs in the same commit do not make a task harder."""
    files = [*src, *tests]
    lines = sum(numstat.get(f, 0) for f in files)
    areas = {area(f) for f in src or tests}
    if len(areas) >= 2 or lines > HARD_LINES:
        return "hard"
    if len(files) <= EASY_MAX_FILES and lines <= EASY_MAX_LINES:
        return "easy"
    return "medium"


def flags(subject: str, body: str, numstat: dict) -> list:
    out = []
    if subject.startswith("Revert") or "This reverts commit" in body:
        out.append("revert")
    if numstat and all(GENERATED_RE.search(p) for p in numstat):
        out.append("generated_only")
    if sum(numstat.values()) > HUGE_LINES:
        out.append("huge")
    if len(f"{subject} {body}".split()) < THIN_WORDS:
        out.append("thin_description")
    return out


def rank(src: list, tests: list, numstat: dict, found: list) -> dict:
    """Higher is a better task: more test evidence, a small focused change, a described symptom. Each part is 0..1."""
    lines = sum(numstat.get(f, 0) for f in (*src, *tests))
    parts = {
        "tests": round(min(len(tests), 3) / 3, 2),
        "small": round(1 - min(lines, HARD_LINES) / HARD_LINES, 2),
        "one_area": 1.0 if len({area(f) for f in src}) == 1 else 0.0,
        "described": 0.0 if "thin_description" in found else 1.0,
    }
    return {"score": round(sum(parts.values()), 2), "parts": parts}


def mine(since: str = "2026-09-15", repo: Path = REPO, include_excluded: bool = False):
    """Fix commits with 1..3 source and 1..3 test files and a fix-like subject, best rank first."""
    out = git("log", f"--since={since}", "--no-merges", "--format=%H|%P|%s", "--", "plugins/atlas", cwd=repo)
    cands = []
    for line in out.splitlines():
        sha, parents, subject = line.split("|", 2)
        rows = git("show", "--no-renames", "--name-status", "--format=", sha, cwd=repo).splitlines()
        src, tests, other = classify_files(rows)
        if not (1 <= len(src) <= 3 and 1 <= len(tests) <= 3 and parents):
            continue
        if not FIX_RE.search(subject) and not subject.startswith("Revert"):
            continue
        if any(SLOW_TEST_RE.search(t) for t in tests):
            continue
        numstat = parse_numstat(git("show", "--no-renames", "--numstat", "--format=", sha, cwd=repo))
        body = git("show", "-s", "--format=%b", sha, cwd=repo)
        found = flags(subject, body, numstat)
        excluded = any(f in EXCLUDING_FLAGS for f in found)
        if excluded and not include_excluded:
            continue
        cands.append(
            {
                "commit": sha,
                "parent": parents.split()[0],
                "subject": subject,
                "src_files": src,
                "test_files": tests,
                "other_files": other,
                "tier": tier(src, tests, numstat),
                "flags": found,
                "excluded": excluded,
                "rank": rank(src, tests, numstat, found),
            }
        )
    return sorted(cands, key=lambda c: -c["rank"]["score"])


# ---------------------------------------------------------------- other repos (read-only)

PROJECT_TEST_RE = re.compile(r"\.(test|spec)\.[cm]?[tj]sx?$|(^|/)(test_[^/]*\.py|[^/]*_test\.py)$")
CODE_RE = re.compile(r"\.(py|[cm]?[tj]sx?|vue|css|sql)$")
DATABASE_RE = re.compile(r"(^|/)(migrations?|alembic|schemas?|queries|db|database)(/|$)|(schema|quer(y|ies))[^/]*$|\.sql$")
FRONTEND_RE = re.compile(r"\.(tsx|jsx|vue|css)$")
FEATURE_RE = re.compile(r"^(feat|add|implement|support|introduce)\b", re.I)
VENV_DIRS = (".venv", ".venv.nosync.noindex")


def task_area(src_files: list) -> str:
    if any(DATABASE_RE.search(p) for p in src_files):
        return "database"
    return "frontend" if any(FRONTEND_RE.search(p) for p in src_files) else "backend"


def task_kind(subject: str) -> str | None:
    if FEATURE_RE.search(subject):
        return "feature"
    return "bugfix" if FIX_RE.search(subject) else None


def runner_setup(repo: Path, test_files: list):
    """(runner, workdir, deps) from the nearest package.json or pyproject.toml, or None without installed deps."""
    python = all(t.endswith(".py") for t in test_files)
    if not python and any(t.endswith(".py") for t in test_files):
        return None
    marker = "pyproject.toml" if python else "package.json"
    workdirs = set()
    for test in test_files:
        parents = Path(test).parents
        workdirs.add(next((str(p) for p in parents if (repo / p / marker).is_file()), None))
    if len(workdirs) != 1 or None in workdirs:
        return None
    wd = workdirs.pop()
    if python:
        venv = next((v for v in VENV_DIRS if (repo / wd / v / "bin" / "python").exists()), None)
        return ("pytest", wd, [str(Path(wd) / venv)]) if venv else None
    manifest = json.loads((repo / wd / "package.json").read_text())
    declared = {**manifest.get("dependencies", {}), **manifest.get("devDependencies", {})}
    runner = next((r for r in ("vitest", "jest") if r in declared), None)
    deps = sorted({str(Path(d) / "node_modules") for d in (wd, ".") if (repo / d / "node_modules").is_dir()})
    return (runner, wd, deps) if runner and deps else None


def mine_project(repo: Path, since: str = "2026-01-01", limit: int = 0) -> list:
    """Fix and feature commits of another repo with 1..3 test files and 1..6 source files, best rank first."""
    repo = Path(repo).resolve()
    out = git("log", f"--since={since}", "--no-merges", "--format=%H|%P|%s", cwd=repo)
    cands = []
    for line in out.splitlines():
        sha, parents, subject = line.split("|", 2)
        kind = task_kind(subject)
        if not (parents and kind):
            continue
        rows = git("show", "--no-renames", "--name-status", "--format=", sha, cwd=repo).splitlines()
        changed = [r.split("\t", 1) for r in rows if "\t" in r]
        live = [p for status, p in changed if status[:1] in ("A", "M")]
        tests = [p for p in live if PROJECT_TEST_RE.search(p)]
        src = [p for p in live if CODE_RE.search(p) and not is_test_path(p) and not PROJECT_TEST_RE.search(p)
               and not GENERATED_RE.search(p)]
        if not (1 <= len(tests) <= 3 and 1 <= len(src) <= 6):
            continue
        setup = runner_setup(repo, tests)
        if not setup:
            continue
        numstat = parse_numstat(git("show", "--no-renames", "--numstat", "--format=", sha, cwd=repo))
        body = git("show", "-s", "--format=%b", sha, cwd=repo)
        found = flags(subject, body, numstat)
        if any(f in EXCLUDING_FLAGS for f in found):
            continue
        cands.append(
            {
                "commit": sha, "parent": parents.split()[0], "subject": subject, "src_files": src,
                "test_files": tests, "repo": str(repo), "area": task_area(src), "kind": kind,
                "runner": setup[0], "workdir": setup[1], "deps": setup[2],
                "tier": tier(src, tests, numstat), "flags": found, "rank": rank(src, tests, numstat, found),
            }
        )
        if limit and len(cands) >= limit:
            break
    return sorted(cands, key=lambda c: -c["rank"]["score"])
