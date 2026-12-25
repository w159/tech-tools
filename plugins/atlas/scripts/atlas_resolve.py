#!/usr/bin/env python3
"""Deterministic subagent scope resolver: (task_class, effort) -> team shape.

Pure stdlib. Data lives in contracts/scope-matrix.json, shared with
omp/resolve.ts (identical semantics). CLI: atlas_resolve.py <class> <effort> [--paths a,b]
"""

import json
import os
import posixpath
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atlas_loop  # noqa: E402

MATRIX = Path(__file__).resolve().parents[1] / "contracts" / "scope-matrix.json"
AGENTS = MATRIX.parents[1] / "agents"


def default_model(role):
    """The `model:` pin in agents/<role>.md frontmatter ("" when unreadable)."""
    try:
        head = (AGENTS / f"{role}.md").read_text().split("\n---", 1)[0]
    except OSError:
        return ""
    for line in head.splitlines():
        if line.startswith("model:"):
            return line.partition(":")[2].strip().strip("\"'")
    return ""


def tier_allow(role):
    """The `tier_allow:` models of agents/<role>.md frontmatter (empty when unreadable)."""
    try:
        head = (AGENTS / f"{role}.md").read_text().split("\n---", 1)[0]
    except OSError:
        return []
    for line in head.splitlines():
        if line.startswith("tier_allow:"):
            return [m.strip() for m in line.partition(":")[2].strip().strip("[]").split(",") if m.strip()]
    return []


def load_routing():
    """Per-role model overrides from $ATLAS_ROUTING_FILE (default .atlas/routing.json); {} when absent or bad."""
    try:
        data = json.loads(Path(os.environ.get("ATLAS_ROUTING_FILE") or ".atlas/routing.json").read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def learn_routing(outcomes, min_n=5):
    """{role: model} from [{role, model, ok}] outcomes: the best pass rate among tier-allowed models with
    >= min_n runs; ties go to the earlier (cheaper) tier_allow entry. Roles without enough data are omitted."""
    tally = {}
    for o in outcomes:
        key = (o["role"], o["model"])
        n, ok = tally.get(key, (0, 0))
        tally[key] = (n + 1, ok + bool(o["ok"]))
    best = {}
    for (role, model), (n, ok) in tally.items():
        allowed = tier_allow(role)
        if n < min_n or model not in allowed:
            continue
        score = (ok / n, -allowed.index(model))
        if role not in best or score > best[role][0]:
            best[role] = (score, model)
    return {role: m for role, (_, m) in best.items()}


def _routing_path():
    return Path(os.environ.get("ATLAS_ROUTING_FILE") or ".atlas/routing.json")


def record_outcome(role, model, ok):
    """Append one seat outcome next to the routing file (routing.outcomes.jsonl)."""
    p = _routing_path().with_suffix(".outcomes.jsonl")
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a") as fh:
        fh.write(json.dumps({"role": role, "model": model, "ok": ok}) + "\n")


def learn_from_outcomes():
    """Fold the recorded outcomes into the routing file, keeping hand-set roles the data does not cover."""
    p = _routing_path()
    try:
        runs = [json.loads(x) for x in p.with_suffix(".outcomes.jsonl").read_text().splitlines() if x.strip()]
    except (OSError, ValueError):
        runs = []
    merged = {**load_routing(), **learn_routing(runs)}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(merged, indent=2, sort_keys=True) + "\n")
    return merged


def normalize_paths(paths):
    """Sorted, de-duplicated, posix-normalized, no leading './'."""
    return sorted(
        {posixpath.normpath(p.strip()) for p in (paths or []) if p and p.strip()}
    )


def check_paths(raw, root=None):
    """The paths of a `--paths a,b` value. ValueError when it names no path at all (an empty value must not
    silently widen the scope to the whole project) or a path that resolves outside the project root."""
    parts = [p.strip() for p in (raw or "").split(",") if p.strip()]
    if not parts:
        raise ValueError("--paths was given but names no path; omit it for whole-project scope")
    # realpath (non-strict) follows symlinks yet still resolves a not-yet-existing tail, so a new file is accepted
    base = os.path.realpath(root or os.getcwd())
    for p in parts:
        full = os.path.realpath(os.path.join(base, p))
        if os.path.commonpath([base, full]) != base:
            raise ValueError(f"path {p!r} resolves outside the project root {base}")
    return parts


def resolve(task_class, effort, paths=None, routing=None):
    matrix = json.loads(MATRIX.read_text())
    classes = matrix["classes"]
    task_class = matrix.get("class_aliases", {}).get(task_class.lower(), task_class)
    effort = matrix.get("effort_aliases", {}).get(effort.lower(), effort)
    if task_class not in classes:
        raise ValueError(f"unknown task_class {task_class!r}; known: {sorted(classes)}")
    cell = classes[task_class].get(effort)
    if cell is None:
        raise ValueError(
            f"unknown effort {effort!r}; known: {sorted(classes[task_class])}"
        )
    # The orchestrator copies each seat's model into its Agent call; a cell
    # value wins, else the role's frontmatter default.
    # A routing override (learned or hand-set) wins only when the role's tier_allow permits that model.
    routing = routing or {}

    def seat_model(s):
        m = routing.get(s["role"])
        return m if m in tier_allow(s["role"]) else s.get("model") or default_model(s["role"])

    team = [{**s, "model": seat_model(s)} for s in cell["team"]]
    out = {
        "task_class": task_class,
        "effort": effort,
        **cell,
        "team": team,
        "file_scope": normalize_paths(paths),
    }
    if matrix.get("loop") and not atlas_loop.team_mode():
        # `self`: roles whose work the main loop does; `after`: subagents it calls. `team` is for parallel slices.
        out["loop"] = atlas_loop.split([s["role"] for s in team], matrix["loop"])
    return out


USAGE = "usage: atlas_resolve.py <class> <effort> [--paths a,b]"


def _fail(msg):
    """Every error path prints ONE JSON object on stdout (callers pipe it to a JSON parser) plus the text on stderr."""
    print(json.dumps({"ok": False, "error": msg}))
    print(msg, file=sys.stderr)
    return 2


def main(argv):
    if argv[:1] in (["-h"], ["--help"]):
        print(USAGE)
        return 0
    if argv[:1] == ["record"]:
        if len(argv) != 4 or argv[3] not in ("ok", "fail"):
            return _fail("usage: atlas_resolve.py record <role> <model> ok|fail")
        record_outcome(argv[1], argv[2], argv[3] == "ok")
        return 0
    if argv == ["learn"]:
        print(json.dumps(learn_from_outcomes(), sort_keys=True))
        return 0
    if "--paths" in argv:
        i = argv.index("--paths")
        if i + 1 >= len(argv):
            return _fail(f"--paths needs a value (a,b). {USAGE}")
        raw = argv[i + 1]
        argv = argv[:i] + argv[i + 2 :]
        try:
            paths = check_paths(raw)
        except ValueError as e:
            return _fail(str(e))
    else:
        paths = None
    if len(argv) != 2:
        return _fail(USAGE)
    try:
        print(json.dumps(resolve(argv[0], argv[1], paths, load_routing()), sort_keys=True))
    except ValueError as e:
        return _fail(str(e))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
