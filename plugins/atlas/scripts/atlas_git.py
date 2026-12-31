#!/usr/bin/env python3
"""Git hygiene for atlas: one policy for branches, worktrees, PRs and protected branches.

    atlas_git.py policy                 resolved policy (built-in < user < project < env) as JSON
    atlas_git.py protected              protected branches of this repo and why each is protected
    atlas_git.py status                 branches + worktrees inventory, caps, what clean would do
    atlas_git.py clean [--remote] [--dry-run]
                                        remove merged branches / idle clean worktrees (never unmerged work)
    atlas_git.py branch <slug> --for user|atlas [--base B]
                                        reuse or create ONE working branch, honouring the cap. `user`: the
                                        user asked for it, so it gets exactly the name given and close-out
                                        keeps it; `atlas`: atlas/<slug>, close-out merges and deletes it
    atlas_git.py mark <branch> --for user|atlas
                                        say whose a branch is that a session made with plain git
    atlas_git.py finish [--dry-run]     close-out: merge home and remove what atlas made for itself
    atlas_git.py allow <branch> [--minutes N] [--reason TEXT]
                                        one-shot grant to commit/push on a protected branch (the guard
                                        turns this command into a permission prompt the human answers)
    atlas_git.py check <commit|push|branch|worktree|pr> [--branch B] [--target T]
                                        the guard's verdict for an action, as JSON (exit 0 allow, 4 deny)

Why this exists: atlas used to create a branch per ship, a worktree branch per team member per run,
and a PR on every "yes", with three naming schemes no cleaner understood, and nothing stopped a
commit on main while other branches were in use. Every creator now goes through this module.

Safety contract: never deletes a branch whose commits are not reachable from (or squash-equivalent
to) the base; never removes a dirty, locked or recently used worktree; never touches protected
branches; remote deletion only for agent-made branches (prefixes or the creation ledger) and only
when `cleanup_remote` is on; never force-pushes. Stdlib only.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path


DEFAULTS: dict = {
    # caps on what atlas itself creates in one repo
    "max_worktrees": 4,  # linked worktrees (the main checkout does not count)
    "max_branches": 8,  # local non-protected branches before a new one is refused
    "stale_days": 14,  # unmerged + untouched this long -> reported as stale (never deleted)
    "worktree_idle_minutes": 120,  # a clean, merged worktree untouched this long is removable
    # branches made by agents; only these are ever deleted on the remote
    "agent_prefixes": ["atlas/", "worker/", "claude/", "worktree-agent-"],
    # protected beyond the remote's default branch and GitHub branch protection
    "protected": [
        "main",
        "master",
        "trunk",
        "production",
        "prod",
        "live",
        "stable",
        "staging",
        "release",
        "release/*",
        "releases/*",
    ],
    # auto: deny when other branches are active, ask when the protected branch is the only line of work
    "on_protected": "auto",  # auto | deny | ask | allow
    "prs": "ask",  # ask (human confirms each) | off (never) | allow
    "cleanup_local": "merged",  # merged | off
    "cleanup_remote": "merged",  # merged (agent-made branches only) | off
    "auto_clean_hours": 6,  # boot runs a background local clean at most this often (0 = never)
    "active_days": 30,  # a branch with a commit this recent counts as "in use"
}
_CHOICES = {
    "on_protected": ("auto", "deny", "ask", "allow"),
    "prs": ("ask", "off", "allow"),
    "cleanup_local": ("merged", "off"),
    "cleanup_remote": ("merged", "off"),
}
POLICY_REL = (".atlas", "git-policy.json")
RUN_REL = (".atlas", ".run")
LEDGER_NAME = "git-ledger.json"
GRANTS_NAME = "git-grants.json"
CACHE_NAME = "git-cache.json"
STAMP_NAME = "git-clean-stamp.json"
EXIT_DENY = 4


class GitError(Exception):
    """A refusal; the message is the exact reason shown to the user."""


# ---------------------------------------------------------------------------
# git plumbing


def git(
    root, *args: str, check: bool = True, timeout: float = 30
) -> subprocess.CompletedProcess:
    try:
        p = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            env=dict(os.environ, GIT_TERMINAL_PROMPT="0", LC_ALL="C"),
        )
    except subprocess.TimeoutExpired as exc:
        if check:
            raise GitError("git %s timed out" % " ".join(args)) from exc
        # check=False callers (the git guard hook) must fail soft: 124 is the shell timeout code
        return subprocess.CompletedProcess(exc.cmd, 124, "", "timed out")
    if check and p.returncode != 0:
        raise GitError(
            "git %s failed (exit %d): %s"
            % (" ".join(args), p.returncode, (p.stderr or p.stdout).strip()[-400:])
        )
    return p


def repo_root(start) -> Path:
    """Top of the MAIN working tree, even from inside a linked worktree."""
    p = subprocess.run(
        [
            "git",
            "-C",
            str(start),
            "rev-parse",
            "--path-format=absolute",
            "--git-common-dir",
        ],
        capture_output=True,
        text=True,
    )
    if p.returncode != 0:
        raise GitError("not inside a git repository: %s" % start)
    common = Path(p.stdout.strip())
    if common.name == ".git":
        return common.parent
    return Path(git(start, "rev-parse", "--show-toplevel").stdout.strip())


def current_branch(cwd) -> str | None:
    p = git(cwd, "symbolic-ref", "--quiet", "--short", "HEAD", check=False)
    return p.stdout.strip() or None if p.returncode == 0 else None


def _lines(p: subprocess.CompletedProcess) -> list:
    return [ln for ln in p.stdout.splitlines() if ln.strip()]


def remotes(root) -> list:
    return _lines(git(root, "remote", check=False))


def default_branch(root) -> str | None:
    """origin/HEAD, else init.defaultBranch if it exists, else main/master if present."""
    for remote in ("origin", *[r for r in remotes(root) if r != "origin"]):
        p = git(
            root,
            "symbolic-ref",
            "--quiet",
            "--short",
            "refs/remotes/%s/HEAD" % remote,
            check=False,
        )
        if p.returncode == 0 and "/" in p.stdout:
            return p.stdout.strip().split("/", 1)[1]
    cand = git(
        root, "config", "--get", "init.defaultBranch", check=False
    ).stdout.strip()
    for name in ([cand] if cand else []) + ["main", "master", "trunk"]:
        if _ref_exists(root, "refs/heads/" + name):
            return name
    return None


def _ref_exists(root, ref: str) -> bool:
    return (
        git(root, "show-ref", "--verify", "--quiet", ref, check=False).returncode == 0
    )


# ---------------------------------------------------------------------------
# policy


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _user_policy_path() -> Path:
    home = os.environ.get("ATLAS_HOME") or os.path.join(
        os.path.expanduser("~"), ".atlas"
    )
    return Path(home) / "git-policy.json"


def _coerce_list(value) -> list[str]:
    if isinstance(value, str):
        return [v.strip() for v in value.split(",") if v.strip()]
    return [str(v) for v in value] if isinstance(value, list) else []


def _coerce(key: str, value, default):
    if isinstance(default, bool):
        return (
            str(value).lower() in ("1", "true", "yes", "on")
            if isinstance(value, str)
            else bool(value)
        )
    if isinstance(default, int):
        try:
            return max(0, int(value))
        except (TypeError, ValueError):
            return default
    if isinstance(default, list):
        return _coerce_list(value) if isinstance(value, (str, list)) else default
    value = str(value).strip().lower()
    return value if value in _CHOICES.get(key, (value,)) else default


def load_policy(root=None, environ=None) -> dict:
    """Built-in defaults < ~/.atlas/git-policy.json < <repo>/.atlas/git-policy.json < ATLAS_GIT_<KEY>.

    Unknown keys and bad values are ignored (the default stands), so a typo never disables a guard.
    `protected_extra` / `agent_prefixes_extra` append instead of replacing.
    """
    env = os.environ if environ is None else environ
    pol = json.loads(json.dumps(DEFAULTS))
    layers = [_read_json(_user_policy_path())]
    if root is not None:
        layers.append(_read_json(Path(root).joinpath(*POLICY_REL)))
    for layer in layers:
        for key, value in layer.items():
            if key in DEFAULTS:
                pol[key] = _coerce(key, value, pol[key])
            elif key in ("protected_extra", "agent_prefixes_extra"):
                base = key[: -len("_extra")]
                pol[base] = pol[base] + [v for v in _coerce_list(value) if v not in pol[base]]
    for key in DEFAULTS:
        raw = env.get("ATLAS_GIT_" + key.upper())
        if raw not in (None, ""):
            pol[key] = _coerce(key, raw, pol[key])
    return pol


# ---------------------------------------------------------------------------
# protected branches


def _run_dir(root) -> Path:
    return Path(root).joinpath(*RUN_REL)


def _cache(root) -> dict:
    return _read_json(_run_dir(root) / CACHE_NAME)


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.parent.name == ".run":
        gi = path.parent / ".gitignore"  # runtime state must not show up as untracked files
        if not gi.exists():
            gi.write_text("*\n!findings.json\n", encoding="utf-8")
    tmp = path.with_name(path.name + ".%d.tmp" % os.getpid())
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def protected_branches(root, policy=None) -> dict:
    """{name_or_pattern: reason}. Default branch + policy patterns + cached GitHub protection."""
    pol = policy or load_policy(root)
    out = {}
    d = default_branch(root)
    if d:
        out[d] = "default branch"
    for pat in pol["protected"]:
        out.setdefault(pat, "atlas policy")
    for name in _cache(root).get("github_protected") or []:
        out.setdefault(str(name), "GitHub branch protection")
    return out


from atlas_lazyre import lre  # noqa: E402
_GH_URL_RE = lre(
    r"^(?:https?://(?:[^@/]+@)?github\.com/|git@github\.com:|ssh://git@github\.com/)"
    r"([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)


def github_slug(root) -> str | None:
    """owner/repo from the origin URL; None unless origin is on github.com."""
    p = git(root, "remote", "get-url", "origin", check=False)
    m = _GH_URL_RE.match(p.stdout.strip()) if p.returncode == 0 else None
    return "%s/%s" % m.groups() if m else None


def refresh_protected(root, timeout: float = 60) -> list | None:
    """Cache GitHub's protected branch names (plus a timestamp) in git-cache.json.

    Fails open and silently: gh missing, unauthenticated, 403, non-github origin or a timeout
    leave the cache untouched and return None."""
    slug = github_slug(root)
    if not slug or not shutil.which("gh"):
        return None
    try:
        p = subprocess.run(
            [
                "gh", "api", "-X", "GET", "--paginate",
                "repos/%s/branches" % slug,
                "-f", "protected=true", "-f", "per_page=100",
                "-q", ".[].name",
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(root),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if p.returncode != 0:
        return None
    names = sorted({ln.strip() for ln in p.stdout.splitlines() if ln.strip()})
    cache = _cache(root)
    cache["github_protected"] = names
    cache["github_protected_at"] = int(time.time())
    try:
        _write_json(_run_dir(root) / CACHE_NAME, cache)
    except OSError:
        return None
    return names


def is_protected(root, branch: str | None, policy=None, protected=None) -> str | None:
    """Reason the branch is protected, or None. `protected` is a precomputed protected_branches()
    result so a loop over many branches computes it once."""
    if not branch:
        return None
    if protected is None:
        protected = protected_branches(root, policy)
    for pat, why in protected.items():
        if branch == pat or fnmatch.fnmatchcase(branch, pat):
            return why
    return None


def active_other_branches(root, exclude: str | None, policy=None) -> list:
    """Non-protected branches (local or remote) with a commit inside `active_days`."""
    pol = policy or load_policy(root)
    horizon = time.time() - pol["active_days"] * 86400
    p = git(
        root,
        "for-each-ref",
        "--format=%(refname)\t%(committerdate:unix)",
        "refs/heads",
        "refs/remotes",
        check=False,
    )
    seen = []
    for line in _lines(p):
        ref, _, when = line.partition("\t")
        if ref.endswith("/HEAD"):
            continue
        short = (
            ref.split("/", 3)[-1]
            if ref.startswith("refs/remotes/")
            else ref[len("refs/heads/") :]
        )
        if short == exclude or short in seen or is_protected(root, short, pol):
            continue
        try:
            if int(when) >= horizon:
                seen.append(short)
        except ValueError:
            pass
    return seen


# ---------------------------------------------------------------------------
# grants: a human-confirmed, time-boxed exception for one protected branch


def _grants_path(root) -> Path:
    return _run_dir(root) / GRANTS_NAME


def add_grant(root, branch: str, minutes: int, reason: str) -> dict:
    grants = [
        g
        for g in _read_json(_grants_path(root)).get("grants", [])
        if g.get("until", 0) > time.time()
    ]
    grant = {
        "branch": branch,
        "until": int(time.time() + max(1, min(minutes, 240)) * 60),
        "reason": reason[:200],
        "granted_at": int(time.time()),
    }
    grants.append(grant)
    _write_json(_grants_path(root), {"grants": grants})
    return grant


def active_grant(root, branch: str) -> dict | None:
    for g in _read_json(_grants_path(root)).get("grants", []):
        if g.get("branch") == branch and g.get("until", 0) > time.time():
            return g
    return None


# ---------------------------------------------------------------------------
# ledger: branches agents created here (remote cleanup trusts only these + agent prefixes)


def _ledger_path(root) -> Path:
    return _run_dir(root) / LEDGER_NAME


WHOSE = ("user", "atlas")
UNSAID = "?"  # made in a session, and nobody said whose it is: close-out asks and never touches it


def _ledger(root, gone: bool = False) -> dict:
    """{branch: {at, for, into, session}}. `for` is user, atlas or UNSAID; `into` is the branch the work goes home to.
    Rows of branches atlas has since deleted carry `gone` and are left out unless asked for: whoever makes that
    name again starts fresh.
    Up to 18.8.0 an entry was a bare timestamp and also covered branches the user had asked for, so there only
    the prefixes atlas gives its own branches still count as atlas's."""
    out = {}
    for name, row in (_read_json(_ledger_path(root)).get("branches") or {}).items():
        if not isinstance(row, dict):
            row = {"at": row, "for": "atlas" if name.startswith(("atlas/", "worker/")) else "user"}
        if gone or not row.get("gone"):
            out[name] = row
    return out


def _note_gone(root, branch: str) -> None:
    names = _ledger(root, gone=True)
    if branch in names:
        names[branch] = dict(names[branch], gone=True)
        _write_json(_ledger_path(root), {"branches": names})


def note_created(root, branch: str, whose: str = "atlas", into: str | None = None, session: str = "") -> None:
    names = _ledger(root, gone=True)
    old = _ledger(root).get(branch) or {}
    names[branch] = {
        "at": int(time.time()),
        "for": whose,
        "into": into or old.get("into"),
        "session": session or old.get("session") or "",
    }
    if len(names) > 500:  # keep it bounded: newest 500
        names = dict(sorted(names.items(), key=lambda kv: kv[1].get("at") or 0)[-500:])
    _write_json(_ledger_path(root), {"branches": names})


def agent_made(root, branch: str, policy=None) -> bool:
    row = _ledger(root, gone=True).get(branch)  # its copy on the remote may outlive it
    if row:
        return row.get("for") == "atlas"
    pol = policy or load_policy(root)
    return any(branch.startswith(p) for p in pol["agent_prefixes"])


def closeout_made(root, branch: str) -> bool:
    """Narrower than agent_made(): close-out merges and deletes, so it only owns branches the ledger says atlas
    made for its own work. A name prefix proves nothing: the user may have made atlas/x, worker/x or claude/x."""
    return (_ledger(root).get(branch) or {}).get("for") == "atlas"


def unsaid(root, session: str) -> list:
    """Branches this session made that nobody has said whose they are. Other sessions' are theirs to answer for."""
    return [
        b
        for b, row in _ledger(root).items()
        if session and row.get("for") == UNSAID and row.get("session") == session and _ref_exists(root, _full(b))
    ]


def _untouched(root, branch: str) -> bool:
    """True while the branch still points where it was created (its reflog holds no second entry)."""
    p = git(root, "rev-list", "--walk-reflogs", "--count", _full(branch), "--", check=False)
    return p.returncode != 0 or p.stdout.strip() in ("", "0", "1")


def _waiting(root, branch: str, tip: str, ledger: dict, pol: dict, base_line) -> bool:
    """A branch of the user's that nobody has used yet: it only looks merged, because it has no commits of its own.
    One made by hand is in no ledger. There the prefixes agents use still count as agents', and the tip must be on
    the default branch's own line (`base_line()`), or it is work fetched from elsewhere that has landed since."""
    row = ledger.get(branch)
    if row:
        return row.get("for") != "atlas" and _untouched(root, branch)
    return (
        not any(branch.startswith(p) for p in pol["agent_prefixes"]) and _untouched(root, branch) and tip in base_line()
    )


def _full(branch: str) -> str:
    """Full ref name: a branch called -x must never be parsed as a git option."""
    return "refs/heads/" + branch


# ---------------------------------------------------------------------------
# merged detection


def is_merged(root, ref: str, base: str) -> bool:
    """True when every change on `ref` is already in `base`: plain ancestry, or squash/rebase
    equivalence (a synthetic squash commit of ref onto merge-base that `git cherry` marks `-`)."""
    if git(root, "merge-base", "--is-ancestor", ref, base, check=False).returncode == 0:
        return True
    mb = git(root, "merge-base", base, ref, check=False).stdout.strip()
    tree = git(root, "rev-parse", ref + "^{tree}", check=False).stdout.strip()
    if not mb or not tree:
        return False
    if git(root, "rev-parse", mb + "^{tree}", check=False).stdout.strip() == tree:
        return True  # ref adds nothing over the merge base
    squash = git(
        root, "commit-tree", tree, "-p", mb, "-m", "atlas squash probe", check=False
    ).stdout.strip()
    if not squash:
        return False
    out = git(root, "cherry", base, squash, check=False).stdout.strip()
    return out.startswith("-")


# ---------------------------------------------------------------------------
# inventory


def worktrees(root) -> list:
    """Linked worktrees (main checkout excluded) from `git worktree list --porcelain`."""
    rows, cur = [], {}
    for line in git(
        root, "worktree", "list", "--porcelain", check=False
    ).stdout.splitlines() + [""]:
        if not line.strip():
            if cur:
                rows.append(cur)
            cur = {}
            continue
        key, _, val = line.partition(" ")
        if key == "worktree":
            cur["path"] = val
        elif key == "branch":
            cur["branch"] = (
                val[len("refs/heads/") :] if val.startswith("refs/heads/") else val
            )
        elif key == "HEAD":
            cur["head"] = val
        elif key in ("locked", "prunable", "detached", "bare"):
            cur[key] = val or True
    main = os.path.realpath(str(root))
    return [r for r in rows if os.path.realpath(r.get("path", "")) != main]


def _wt_idle_minutes(path: str) -> float:
    """Minutes since anything in the worktree's git admin dir or index changed."""
    newest = 0.0
    for cand in (os.path.join(path, ".git"), path):
        try:
            newest = max(newest, os.stat(cand).st_mtime)
        except OSError:
            pass
    gitfile = os.path.join(path, ".git")
    try:
        with open(gitfile, encoding="utf-8") as fh:
            admin = fh.read().split("gitdir:", 1)[1].strip()
        for name in ("HEAD", "index", "logs/HEAD"):
            try:
                newest = max(newest, os.stat(os.path.join(admin, name)).st_mtime)
            except OSError:
                pass
    except (OSError, IndexError):
        pass
    return (time.time() - newest) / 60 if newest else 1e9


def inventory(root, policy=None) -> dict:
    pol = policy or load_policy(root)
    base = default_branch(root)
    here = current_branch(root)
    wts = worktrees(root)
    checked_out = {w.get("branch") for w in wts if w.get("branch")} | (
        {here} if here else set()
    )
    now = time.time()
    branches = []
    prot = protected_branches(root, pol)  # once per inventory, not per branch
    ledger = _ledger(root)
    line_of_base: list = []  # filled by the first branch that needs it

    def base_line() -> set:
        if not line_of_base:
            p = git(root, "rev-list", "--first-parent", _full(str(base)), "--", check=False)
            line_of_base.append(set(p.stdout.split()))
        return line_of_base[0]

    refs = git(
        root,
        "for-each-ref",
        "--format=%(refname:short)\t%(committerdate:unix)\t%(objectname)",
        "refs/heads",
        check=False,
    )
    for line in _lines(refs):
        name, stamp, tip = line.split("\t")
        why = is_protected(root, name, pol, prot)
        row = {
            "branch": name,
            "protected": why,
            "agent_made": agent_made(root, name, pol),
            "checked_out": name in checked_out,
            "age_days": round((now - (int(stamp) if stamp.isdigit() else 0)) / 86400, 1),
        }
        if not why and base and name != base:
            row["merged"] = is_merged(root, name, base)
            row["waiting"] = row["merged"] and _waiting(root, name, tip, ledger, pol, base_line)
            ahead = git(
                root, "rev-list", "--count", "%s..%s" % (base, name), check=False
            ).stdout.strip()
            row["ahead"] = int(ahead) if ahead.isdigit() else None
            row["stale"] = (not row["merged"]) and row["age_days"] >= pol["stale_days"]
        branches.append(row)
    wt_rows = []
    for w in wts:
        path = w.get("path", "")
        exists = os.path.isdir(path)
        dirty = bool(
            exists and git(path, "status", "--porcelain", check=False).stdout.strip()
        )
        br = w.get("branch")
        merged = bool(base and br and is_merged(root, br, base))
        if base and not br and w.get("head"):
            merged = (
                git(
                    root, "merge-base", "--is-ancestor", w["head"], base, check=False
                ).returncode
                == 0
            )
        wt_rows.append(
            {
                "path": path,
                "branch": br,
                "exists": exists,
                "dirty": dirty,
                "locked": bool(w.get("locked")),
                "merged": merged,
                "idle_minutes": round(_wt_idle_minutes(path), 1) if exists else None,
            }
        )
    unprotected = [b for b in branches if not b["protected"]]
    return {
        "root": str(root),
        "default_branch": base,
        "current": here,
        "branches": branches,
        "worktrees": wt_rows,
        "counts": {
            "branches": len(unprotected),
            "max_branches": pol["max_branches"],
            "worktrees": len(wt_rows),
            "max_worktrees": pol["max_worktrees"],
        },
    }


# ---------------------------------------------------------------------------
# clean


def plan_clean(inv: dict, policy: dict) -> dict:
    """What a clean would remove, and what it would only report. Pure over the inventory."""
    remove_wt, keep_wt = [], []
    for w in inv["worktrees"]:
        if not w["exists"]:
            remove_wt.append({**w, "why": "missing on disk (prune metadata)"})
        elif w["locked"]:
            keep_wt.append({**w, "why": "locked"})
        elif w["dirty"]:
            keep_wt.append({**w, "why": "uncommitted changes"})
        elif not w["merged"]:
            keep_wt.append({**w, "why": "unmerged commits"})
        elif (w["idle_minutes"] or 0) < policy["worktree_idle_minutes"]:
            keep_wt.append(
                {**w, "why": "in use (touched %.0f min ago)" % (w["idle_minutes"] or 0)}
            )
        else:
            remove_wt.append({**w, "why": "clean and merged"})
    freed = {w["branch"] for w in remove_wt if w.get("branch")}
    remove_br, report_br = [], []
    for b in inv["branches"]:
        if b["protected"] or b["branch"] == inv["current"] or b.get("waiting"):
            continue
        if b["checked_out"] and b["branch"] not in freed:
            continue
        if b.get("merged"):
            remove_br.append(
                {"branch": b["branch"], "why": "merged into %s" % inv["default_branch"]}
            )
        elif b.get("stale"):
            report_br.append(
                {
                    "branch": b["branch"],
                    "why": "stale: unmerged, %s days old" % b["age_days"],
                }
            )
    return {
        "remove_worktrees": remove_wt,
        "keep_worktrees": keep_wt,
        "remove_branches": remove_br,
        "report": report_br,
    }


def remote_candidates(root, policy, remote: str = "origin") -> list:
    """Agent-made remote branches fully merged into the default branch."""
    base = default_branch(root)
    if not base or remote not in remotes(root):
        return []
    base_ref = (
        "%s/%s" % (remote, base)
        if _ref_exists(root, "refs/remotes/%s/%s" % (remote, base))
        else base
    )
    out = []
    for ref in _lines(
        git(
            root,
            "for-each-ref",
            "--format=%(refname:short)",
            "refs/remotes/" + remote,
            check=False,
        )
    ):
        name = ref.split("/", 1)[1] if "/" in ref else ref
        if (
            name in ("HEAD", base)
            or is_protected(root, name, policy)
            or not agent_made(root, name, policy)
        ):
            continue
        if is_merged(root, ref, base_ref):
            out.append({"remote": remote, "branch": name})
    return out


def clean(root, policy=None, remote: bool = False, dry_run: bool = False) -> dict:
    pol = policy or load_policy(root)
    if pol["cleanup_local"] == "off" and not remote:
        return {"ok": True, "skipped": "cleanup_local=off"}
    git(root, "worktree", "prune", check=False)
    inv = inventory(root, pol)
    plan = plan_clean(inv, pol)
    done = {
        "worktrees_removed": [],
        "branches_deleted": [],
        "remote_deleted": [],
        "errors": [],
    }
    if not dry_run and pol["cleanup_local"] != "off":
        for w in plan["remove_worktrees"]:
            if not w["exists"]:
                continue  # prune above already dropped its metadata
            p = git(root, "worktree", "remove", w["path"], check=False)  # never --force
            (done["worktrees_removed"] if p.returncode == 0 else done["errors"]).append(
                w["path"]
                if p.returncode == 0
                else "%s: %s" % (w["path"], p.stderr.strip()[-200:])
            )
        for b in plan["remove_branches"]:
            # -d first (refuses unmerged); a squash-merged branch needs -D, allowed only because
            # is_merged proved every change is already in the base.
            p = git(root, "branch", "-d", b["branch"], check=False)
            if (
                p.returncode != 0
                and inv["default_branch"]
                and is_merged(root, b["branch"], inv["default_branch"])
            ):
                p = git(root, "branch", "-D", b["branch"], check=False)
            if p.returncode == 0:
                _note_gone(root, b["branch"])
            (done["branches_deleted"] if p.returncode == 0 else done["errors"]).append(
                b["branch"]
                if p.returncode == 0
                else "%s: %s" % (b["branch"], p.stderr.strip()[-200:])
            )
    rplan = []
    if remote and pol["cleanup_remote"] != "off":
        git(root, "fetch", "--prune", "--quiet", check=False, timeout=60)
        rplan = remote_candidates(root, pol)
        if not dry_run:
            for r in rplan:
                p = git(
                    root,
                    "push",
                    r["remote"],
                    "--delete",
                    r["branch"],
                    check=False,
                    timeout=60,
                )
                (
                    done["remote_deleted"] if p.returncode == 0 else done["errors"]
                ).append(
                    "%s/%s" % (r["remote"], r["branch"])
                    if p.returncode == 0
                    else "%s/%s: %s"
                    % (r["remote"], r["branch"], p.stderr.strip()[-200:])
                )
    # The stamp is what session boot reads (no git on the boot path): when we last cleaned and what is left.
    if not dry_run:  # a dry run must not postpone the real clean
        nwt, cwt, _ = _over_cap(root, "worktree", pol)
        nbr, cbr, _ = _over_cap(root, "branch", pol)
        _write_json(
            _run_dir(root) / STAMP_NAME,
            {
                "at": int(time.time()),
                "worktrees": nwt,
                "max_worktrees": cwt,
                "branches": nbr,
                "max_branches": cbr,
            },
        )
    _analytics("git.clean.worktrees", len(done["worktrees_removed"]))
    _analytics("git.clean.branches", len(done["branches_deleted"]))
    _analytics("git.clean.remote", len(done["remote_deleted"]))
    return {
        "ok": not done["errors"],
        "dry_run": dry_run,
        "plan": plan,
        "remote_plan": rplan,
        **done,
    }


def _analytics(key: str, n: int = 1) -> None:
    if n <= 0:
        return
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import atlas_analytics

        atlas_analytics.record(key, n)
    except Exception:  # noqa: BLE001 -- analytics never breaks git hygiene
        pass


# ---------------------------------------------------------------------------
# one working branch per piece of work


_SLUG_RE = lre(r"[^a-z0-9._-]+")


def slugify(text: str) -> str:
    s = _SLUG_RE.sub("-", text.lower()).strip("-.")
    s = re.sub(r"-{2,}", "-", s)[:48].strip("-.")
    return s or "work"


def ensure_branch(
    root, slug: str, base: str | None = None, policy=None, switch: bool = True, whose: str | None = None, session: str = ""
) -> dict:
    """Reuse the branch for this work if it exists, else create it from base, after a clean if at the cap.
    whose="user" takes the name as given; otherwise it is atlas/<slug>. Reuse only answers an open question:
    it never turns a branch the user asked for, or made by hand, into one close-out may delete."""
    pol = policy or load_policy(root)
    if whose == "user":
        name = slug
        if git(root, "check-ref-format", "--branch", name, check=False).returncode != 0:
            raise GitError("not a valid branch name: %s" % name)
    else:
        name = (
            slug
            if slug.startswith(tuple(pol["agent_prefixes"])) or slug in _ledger(root)
            else "atlas/" + slugify(slug)
        )
    if is_protected(root, name, pol):
        raise GitError("refusing: %s is a protected branch name" % name)
    created = False
    if not _ref_exists(root, _full(name)):
        verdict = check_action(root, "branch", policy=pol)
        if verdict["decision"] == "deny":
            raise GitError(verdict["reason"])
        start = base or default_branch(root) or "HEAD"
        git(root, "branch", name, start)
        note_created(root, name, whose or UNSAID, start if _ref_exists(root, _full(start)) else None, session)
        created = True
        _analytics("git.branch.created")
    else:
        if whose == "user" or (whose and (_ledger(root).get(name) or {}).get("for") == UNSAID):
            note_created(root, name, whose)
        _analytics("git.branch.reused")
    if switch and current_branch(root) != name:
        git(root, "switch", name)
    out = {"branch": name, "created": created, "switched": switch}
    if (_ledger(root).get(name) or {}).get("for") == UNSAID:
        out["next"] = say_whose(name)
    return out


def say_whose(branch: str) -> str:
    """The one question close-out cannot answer from git: did the user ask for this branch?"""
    cmd = "python3 %s mark %s --for" % (shlex.quote(os.path.abspath(__file__)), shlex.quote(branch))
    return (
        "say whose it is. The user asked, in any words, for a branch or a PR, or for this work to stay apart from the "
        "default branch: `%s user` (it stays as it is). You made it for your own work and nobody asked: `%s atlas` "
        "(close-out merges and deletes it). In doubt: user." % (cmd, cmd)
    )


def mark(root, branch: str, whose: str, policy=None) -> dict:
    if not _ref_exists(root, _full(branch)):
        raise GitError("no local branch %s" % branch)
    if is_protected(root, branch, policy):
        raise GitError("refusing: %s is a protected branch" % branch)
    if whose == "atlas" and branch not in _ledger(root):
        raise GitError("%s was not made in an atlas session, so it is the user's" % branch)
    note_created(root, branch, whose)
    return {"branch": branch, "for": whose}


# ---------------------------------------------------------------------------
# the verdict the guard hook applies


def _over_cap(root, kind: str, pol: dict) -> tuple:
    if kind == "worktree":
        n, cap = len(worktrees(root)), pol["max_worktrees"]
    else:
        n = sum(
            1
            for b in _lines(
                git(
                    root,
                    "for-each-ref",
                    "--format=%(refname:short)",
                    "refs/heads",
                    check=False,
                )
            )
            if not is_protected(root, b, pol)
        )
        cap = pol["max_branches"]
    return n, cap, (cap > 0 and n >= cap)


ASK_OWNER = (
    "Atlas never opens a permission prompt. Finish the work that does not depend on this, then put the question "
    "under `DECISION NEEDED:` in your reply, naming the action (commit, push, PR or merge) and the branch for a "
    "push, and end the turn; rerun this command after the owner's plain go-ahead. Where the `atlas_ask` tool exists, "
    "ask with it instead, with the action and the branch in the option's `allows`."
)

# Closed set of why a verdict fired (the schema's "reason" enum). Every deny from check_action carries
# exactly one in "reason_class"; the hook records it as hook.git_guard.<decision>.<class>. "cap" and
# "other" are part of the enum; no rule here maps to them (other is the hook's fallback).
REASON_CLASSES = ("protected", "cap", "pr", "branch", "worktree", "force", "unread", "other")


def check_action(
    root, action: str, branch: str | None = None, target: str | None = None, policy=None
) -> dict:
    """{"decision": allow|deny, "reason": str[, "reason_class": one of REASON_CLASSES on deny]}.
    action: commit | push | branch | worktree | pr. Rule -> class: pr policy -> pr; branch cap -> branch;
    worktree cap -> worktree; commit/push on a protected branch -> protected."""
    v = _check(root, action, branch, target, policy or load_policy(root))
    return dict(v, verb=action)


def _check(root, action: str, branch: str | None, target: str | None, pol) -> dict:
    script = "python3 %s" % os.path.abspath(__file__)
    if action == "pr":
        if pol["prs"] == "allow":
            return {"decision": "allow", "reason": ""}
        if pol["prs"] == "off":
            return {
                "decision": "deny",
                "reason_class": "pr",
                "reason": "atlas git policy: opening pull requests is off for this repo (prs=off). Push the "
                "branch and give the user the compare URL instead; the user can open the PR, or set "
                '"prs": "ask" in .atlas/git-policy.json.',
            }
        return {
            "decision": "deny",
            "reason_class": "pr",
            "ask_key": "pr",
            "approvable": True,  # git_guard lets it through once the owner approved it
            "reason": "atlas git policy (prs=ask): opening a pull request is the user's call. " + ASK_OWNER,
        }
    if action in ("branch", "worktree"):
        n, cap, over = _over_cap(root, action, pol)
        if over and pol["cleanup_local"] != "off":
            clean(root, pol)
            n, cap, over = _over_cap(root, action, pol)
        if over:
            noun = (
                "linked worktrees"
                if action == "worktree"
                else "unprotected local branches"
            )
            return {
                "decision": "deny",
                "reason_class": action,
                "reason": "atlas git policy: %d %s already (cap %d; merged ones were cleaned). Reuse an "
                "existing one (`%s status`), merge or remove finished work, or raise %s in "
                ".atlas/git-policy.json." % (n, noun, cap, script, "max_worktrees" if action == "worktree" else "max_branches"),
            }
        return {"decision": "allow", "reason": ""}
    # commit / push: protected-branch rule
    ref = target or branch
    why = is_protected(root, ref, pol)
    if not ref or not why or pol["on_protected"] == "allow":
        return {"decision": "allow", "reason": ""}
    grant = active_grant(root, ref)
    if grant:
        return {
            "decision": "allow",
            "reason": "grant until %d: %s" % (grant["until"], grant["reason"]),
            "granted": True,  # a later "don't push" from the owner still wins (git_guard)
            "ref": ref,
        }
    mode = pol["on_protected"]
    others = active_other_branches(root, exclude=ref, policy=pol)
    if mode == "auto":
        mode = "deny" if others else "ask"
    verb = "commit on" if action == "commit" else "push to"
    if mode == "ask":
        return {
            "decision": "deny",
            "reason_class": "protected",
            "ask_key": ref,
            "approvable": True,
            "reason": "atlas git policy: this would %s %s (%s). %s" % (verb, ref, why, ASK_OWNER),
        }
    in_use = (" Other branches in use: %s." % ", ".join(others[:6])) if others else ""
    return {
        "decision": "deny",
        "reason_class": "protected",
        "ask_key": ref,  # `allow` still needs the owner's answer to this question
        "reason": "atlas git policy: refusing to %s %s (%s).%s Work on a branch instead: `%s branch <slug> --for atlas` "
        "(reuses atlas/<slug> if it exists; `branch <name> --for user` when the user asked for a branch or a PR). Only if the user explicitly asked for %s in this conversation: "
        'ask the owner (put the question under `DECISION NEEDED:`, naming the action and %s, and end the turn). After their go-ahead run `%s allow %s --reason "<their words>"` '
        "and retry."
        % (verb, ref, why, in_use, script, ref, ref, script, ref),
    }


# ---------------------------------------------------------------------------
# close-out: leftovers + finish


def _wt_dirty(path: str) -> bool:
    """Any uncommitted, untracked or ignored file in a worktree (a missing directory has none).
    Ignored counts: `git worktree remove` deletes those without asking."""
    return os.path.isdir(path) and bool(
        git(path, "status", "--porcelain", "--ignored", check=False).stdout.strip()
    )


def leftovers(root, policy=None) -> list:
    """Every agent-made branch or worktree still open. Empty list means the repo is clean.

    Agent-made = closeout_made() (creation ledger) plus any linked worktree under <root>/.atlas/wt. Such a
    worktree can hold a branch atlas did not make for itself: then `branch` is None and `keeps` names it, so
    only the worktree goes. The default branch and worktrees atlas did not make never appear. `home` is the
    branch the work goes back to (_home)."""
    root = Path(root)
    pol = policy or load_policy(root)
    base = default_branch(root)
    here = current_branch(root)

    ledger = _ledger(root)

    def merged(ref, base=base) -> bool:
        return bool(base and ref) and is_merged(root, ref, base)

    rows, seen = [], set()
    wt_root = os.path.realpath(str(root / ".atlas" / "wt")) + os.sep
    for w in worktrees(root):
        path = w.get("path", "")
        if not (os.path.realpath(path) + os.sep).startswith(wt_root):
            continue
        br = w.get("branch")
        whose = (ledger.get(br) or {}).get("for") if br else None
        keeps = br if br and whose != "atlas" and (whose or not br.startswith(("atlas/", "worker/"))) else None
        home = _home(root, br, base, ledger) if br and not keeps else base
        if _wt_dirty(path):
            state, why = "dirty", "worktree has uncommitted, untracked or ignored files"
        elif keeps:
            state, why = "open", "the worktree is still open; its branch %s stays" % br
        elif merged(_full(br) if br else w.get("head"), home):
            state, why = "merged", "work is merged but the worktree is still open"
        else:
            state, why = "unmerged", "worktree holds commits not in %s" % home
        rows.append(
            {
                "kind": "worktree",
                "name": br or os.path.basename(path),
                "branch": None if keeps else br,
                "keeps": keeps,
                "home": home,
                "path": path,
                "state": state,
                "reason": why,
            }
        )
        if br:
            seen.add(br)
    refs = git(root, "for-each-ref", "--format=%(refname:short)", "refs/heads", check=False)
    # split on \n only: git allows U+2028 in a ref name and splitlines() would cut it in two
    for name in filter(None, refs.stdout.split("\n")):
        if name == base or name in seen or not closeout_made(root, name):
            continue
        home = _home(root, name, base, ledger)
        done = merged(_full(name), home)
        rows.append(
            {
                "kind": "session-branch" if name == here else "branch",
                "name": name,
                "branch": name,
                "home": home,
                "state": "merged" if done else "unmerged",
                "reason": (
                    "branch is merged but still exists"
                    if done
                    else "branch holds commits not in %s" % home
                ),
            }
        )
    return rows


def _home(root, branch: str, base: str | None, ledger: dict) -> str | None:
    """The branch atlas's own `branch` is merged into: the default branch, unless the work belongs to a branch
    close-out keeps. That is the case when it was started from one, or carries commits of one that the default
    branch lacks; merging it into the default branch would land the kept branch there too."""
    seen, into = {branch}, (ledger.get(branch) or {}).get("into")
    while into and into not in seen and (ledger.get(into) or {}).get("for") == "atlas":
        seen.add(into)
        into = (ledger.get(into) or {}).get("into")
    if into in seen or not into or not _ref_exists(root, _full(into)):
        into = None
    if not base or (into and into != base):
        return into or base
    near = None
    prefixes = tuple(DEFAULTS["agent_prefixes"])
    for other in git(root, "for-each-ref", "--format=%(refname:short)", "refs/heads", check=False).stdout.split("\n"):
        whose = (ledger.get(other) or {}).get("for")
        if not other or other in seen or other == base or whose == "atlas":
            continue
        # a hand-made branch says nothing about work atlas is known to have cut from the default branch
        if not whose and (into or other.startswith(prefixes)):
            continue
        fork = git(root, "merge-base", _full(other), _full(branch), check=False).stdout.strip()
        if not fork or git(root, "merge-base", "--is-ancestor", fork, _full(base), check=False).returncode == 0:
            continue
        gap = git(root, "rev-list", "--count", "%s..%s" % (fork, _full(branch)), check=False).stdout.strip()
        if gap.isdigit() and (near is None or int(gap) < near[0]):
            near = (int(gap), other)
    return near[1] if near else base


def _behind_notes(root, base: str) -> list:
    """Local-only check (no fetch): is the default branch behind a remote-tracking ref?"""
    notes = []
    for remote in remotes(root):
        ref = "refs/remotes/%s/%s" % (remote, base)
        if not _ref_exists(root, ref):
            continue
        n = git(root, "rev-list", "--count", "%s..%s" % (base, ref), check=False).stdout.strip()
        if n.isdigit() and int(n) > 0:
            notes.append(
                "%s is %s commit(s) behind %s/%s (local refs only); pull before pushing"
                % (base, n, remote, base)
            )
    return notes


def _refusals(root, base, here) -> list:
    """Reasons finish must change nothing. Each is {name, reason, fix}."""
    out = []

    def add(name, reason, fix):
        out.append({"name": name, "reason": reason, "fix": fix})

    if git(root, "rev-parse", "--verify", "-q", "HEAD", check=False).returncode != 0:
        add("repo", "the repository has no commits", "make a first commit")
    elif not base:
        add("repo", "no default branch found", "create or name a main/master branch")
    if here is None and not out:
        add("HEAD", "HEAD is detached", "check out a branch")
    for marker in ("MERGE_HEAD", "rebase-merge", "rebase-apply"):
        p = git(root, "rev-parse", "--git-path", marker, check=False).stdout.strip()
        if p and (Path(root) / p).exists():
            add("repo", "a merge or rebase is in progress", "finish or abort it first")
            break
    if not out and git(root, "status", "--porcelain", "--untracked-files=no", check=False).stdout.strip():
        add(
            "lead tree",
            "uncommitted changes to tracked files",
            "commit them (needs the owner's ask), then rerun",
        )
    return out


def finish(root, dry_run: bool = False, session: str = "") -> dict:
    """Bring every leftover home, locally: merge it into its home branch (_home; the default branch unless the
    work belongs to a branch the user keeps), then remove worktree and branch. A branch atlas did not make for
    itself is never merged, never deleted. Never pushes, fetches, rebases or resets. A refusal changes nothing;
    a conflict is aborted and leaves that branch and worktree as they were. A branch is only deleted after
    is_merged() proves it is in its home, a worktree only removed without force and only when it holds no work."""
    root = Path(root)
    pol = load_policy(root)
    base = default_branch(root)
    here = current_branch(root)
    out = {"ok": False, "default": base, "merged": [], "removed": [], "kept": [], "blocked": [], "note": []}
    out["blocked"] = _refusals(root, base, here)
    if out["blocked"]:
        return out
    assert base  # _refusals blocks when there is no default branch
    out["note"] = _behind_notes(root, base)
    if not dry_run:
        git(root, "worktree", "prune", check=False)
    rows = leftovers(root, pol)
    asked = unsaid(root, session)
    # the session branch's home goes last: merging it moves the lead tree there
    mine = next((r["home"] for r in rows if r["kind"] == "session-branch"), None)
    for home in sorted(dict.fromkeys(r["home"] for r in rows if r["branch"]), key=lambda h: h == mine):
        _finish_into(root, home, [r for r in rows if r["branch"] and r["home"] == home], pol, dry_run, out)

    def block(name, reason, fix):
        out["blocked"].append({"name": name, "reason": reason, "fix": fix})

    for r in rows:  # worktrees with no branch to merge or delete
        if r["branch"]:
            continue
        if r["state"] in ("merged", "open"):
            if not dry_run:
                p = git(root, "worktree", "remove", r["path"], check=False)
                if p.returncode != 0:
                    block(r["name"], "worktree remove refused: %s" % p.stderr.strip()[-200:], "inspect %s" % r["path"])
                    continue
            out["removed"].append("worktree " + r["path"])
        elif r["keeps"]:
            block(r["name"], "worktree %s: %s" % (r["path"], r["reason"]),
                  "commit, move or discard them yourself, then rerun")
        else:
            block(r["name"], "detached worktree %s: %s" % (r["path"], r["reason"]),
                  "commit its work to a branch, then rerun")
    for b in asked:
        block(b, "nobody said whose branch this is, so it was left alone", say_whose(b))
    ledger = _ledger(root)
    kept = [b for b, row in ledger.items() if row.get("for") != "atlas" and b not in asked]
    kept += [r["keeps"] for r in rows if r.get("keeps") and r["keeps"] not in ledger]
    out["kept"] = sorted(b for b in kept if _ref_exists(root, _full(b)))
    out["note"] += ["%s is kept: another session made it and nobody said whose it is" % b
                    for b in out["kept"] if (ledger.get(b) or {}).get("for") == UNSAID]
    if dry_run:
        out["ok"] = not out["blocked"]
    else:
        git(root, "worktree", "prune", check=False)
        out["ok"] = not asked and not leftovers(root, pol)
    return out


def _finish_into(root, base: str, rows: list, pol: dict, dry_run: bool, out: dict) -> None:
    """finish() for the rows whose home is `base`; adds to out's merged, removed, blocked and note."""
    here = current_branch(root)
    blocked = out["blocked"]
    # workers first, the session branch last, so it carries everything home
    order = [r for r in rows if r["kind"] != "session-branch"]
    order += [r for r in rows if r["kind"] == "session-branch"]
    session = next((r["branch"] for r in rows if r["kind"] == "session-branch"), None)
    elsewhere = next((w["path"] for w in worktrees(root) if w.get("branch") == base), None)
    default = base == out["default"]
    title = "the default branch" if default else "branch %s" % base

    def block(name, reason, fix):
        blocked.append({"name": name, "reason": reason, "fix": fix})

    pending = [r["branch"] for r in order if not is_merged(root, _full(r["branch"]), _full(base))]
    why = None if default else is_protected(root, base, pol)
    if why and pending:
        for b in pending:
            block(b, "it was started from %s, which is protected (%s)" % (base, why),
                  "ask the owner whether to merge it into %s" % base)
        return
    # where the merges happen
    merge_dir, lead_after = root, here
    if here != base:
        if elsewhere:
            merge_dir = Path(elsewhere)
        elif session:
            lead_after = base  # the lead tree moves to the home branch and stays there
        else:
            merge_dir = None
            block(here, "%s is not checked out and the lead tree is on %s" % (title, here),
                  "git checkout %s, then rerun" % shlex.quote(base))
    if merge_dir and merge_dir != root and _wt_dirty_tracked(merge_dir):
        block(base, "the worktree %s that has %s checked out has uncommitted changes" % (merge_dir, title),
              "commit or clean it, then rerun")
        merge_dir = None
    if merge_dir:
        clash = _untracked_clash(merge_dir, [base] if lead_after != here else [], pending)
        if clash:
            block(base, "untracked file(s) in %s would be overwritten: %s" % (merge_dir, ", ".join(clash)),
                  "move or delete them (they are not tracked), then rerun")
            merge_dir = None
    if merge_dir is None:
        return
    if dry_run:
        out["merged"] += pending
    else:
        if lead_after == base and here != base:
            git(root, "checkout", "-q", base)
        for b in pending:
            p = git(merge_dir, "merge", "--no-edit", _full(b), check=False)
            if p.returncode == 0:
                out["merged"].append(b)
                if not default:
                    out["note"].append("%s was merged into %s, not into %s" % (b, base, out["default"]))
                continue
            files = git(merge_dir, "diff", "--name-only", "--diff-filter=U", check=False).stdout.split()
            git(merge_dir, "merge", "--abort", check=False)
            block(b, "merge into %s conflicts in %s" % (base, ", ".join(files) or (p.stderr or p.stdout).strip()[-200:]),
                  "resolve in the branch worktree (merge %s into it), then rerun" % base)
    # remove what is now merged
    for r in order:
        b, path = r["branch"], r.get("path")
        if any(x["name"] == b for x in blocked):
            continue
        if not dry_run and not is_merged(root, _full(b), _full(base)):
            continue
        if path and os.path.isdir(path):
            if _wt_dirty(path):
                block(b, "worktree %s has uncommitted, untracked or ignored files" % path,
                      "commit, move or discard them yourself, then rerun")
                continue
            if not dry_run:
                note_created(root, b)  # the branch stays ours if it outlives its worktree
                p = git(root, "worktree", "remove", path, check=False)  # no --force, ever
                if p.returncode != 0:
                    block(b, "worktree remove refused: %s" % p.stderr.strip()[-200:], "inspect %s" % path)
                    continue
            out["removed"].append("worktree " + path)
        if b == lead_after:
            block(b, "%s is merged into %s but stays: the lead tree is on it and %s has %s checked out"
                  % (b, base, elsewhere, base),
                  "switch %s off %s or remove it, then rerun finish" % (elsewhere, base))
            continue
        # -D is safe here: is_merged() just proved the branch is in its home (-d would judge against HEAD)
        if not dry_run:
            p = git(root, "branch", "-D", "--", b, check=False)
            if p.returncode != 0:
                block(b, "branch delete refused: %s" % p.stderr.strip()[-200:], "inspect %s, then rerun" % b)
                continue
            _note_gone(root, b)
        out["removed"].append("branch " + b)


def _untracked_clash(cwd, switch_to: list, branches: list) -> list:
    """Untracked files in `cwd` that a checkout of `switch_to` or a merge of `branches` would overwrite."""
    untracked = set(_lines(git(cwd, "ls-files", "--others", "--exclude-standard", check=False)))
    if not untracked:
        return []
    hit = set()
    for b in list(switch_to) + list(branches):
        tree = git(cwd, "ls-tree", "-r", "--name-only", _full(b), check=False)
        hit |= untracked & set(_lines(tree))
    return sorted(hit)


def _wt_dirty_tracked(path) -> bool:
    return bool(git(path, "status", "--porcelain", "--untracked-files=no", check=False).stdout.strip())


# ---------------------------------------------------------------------------
# CLI


def _session() -> str:
    """The session running this command, by the names the harnesses export (as in atlas_mux.SESSION_ENV)."""
    names = ("CLAUDE_CODE_SESSION_ID", "CLAUDE_SESSION_ID", "ATLAS_SESSION_ID", "PI_SESSION_ID")
    return next((os.environ[n] for n in names if os.environ.get(n)), "")


def _emit(obj, code: int = 0) -> int:
    print(json.dumps(obj, indent=2, sort_keys=True))
    return code


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        prog="atlas_git", description=(__doc__ or "").splitlines()[0]
    )
    p.add_argument("--root", help="repo path (default: cwd)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("policy")
    pr = sub.add_parser("protected")
    pr.add_argument(
        "--refresh",
        action="store_true",
        help="re-read GitHub branch protection via gh into the cache (fails open)",
    )
    sub.add_parser("status")
    c = sub.add_parser("clean")
    c.add_argument(
        "--remote",
        action="store_true",
        help="also delete merged agent-made remote branches",
    )
    c.add_argument("--dry-run", action="store_true")
    f = sub.add_parser("finish")
    f.add_argument("--dry-run", action="store_true")
    f.add_argument("--json", action="store_true", help="accepted for symmetry; output is always JSON")
    b = sub.add_parser("branch")
    b.add_argument("slug")
    b.add_argument("--base")
    b.add_argument("--no-switch", action="store_true")
    b.add_argument("--for", dest="whose", choices=WHOSE, help="who asked for it: decides what close-out does with it")
    m = sub.add_parser("mark")
    m.add_argument("branch")
    m.add_argument("--for", dest="whose", choices=WHOSE, required=True)
    a = sub.add_parser("allow")
    a.add_argument("branch")
    a.add_argument("--minutes", type=int, default=30)
    a.add_argument("--reason", default="")
    a.add_argument("--session", help="default: the session running this command")
    k = sub.add_parser("check")
    k.add_argument("action", choices=("commit", "push", "branch", "worktree", "pr"))
    k.add_argument("--branch")
    k.add_argument("--target")
    args = p.parse_args(argv)
    try:
        root = repo_root(Path(args.root or os.getcwd()))
        pol = load_policy(root)
        if args.cmd == "policy":
            return _emit(pol)
        if args.cmd == "protected":
            if args.refresh:
                refresh_protected(root)
            return _emit(protected_branches(root, pol))
        if args.cmd == "status":
            inv = inventory(root, pol)
            return _emit({**inv, "clean_plan": plan_clean(inv, pol)})
        if args.cmd == "clean":
            out = clean(root, pol, remote=args.remote, dry_run=args.dry_run)
            return _emit(out, 0 if out.get("ok") else 1)
        if args.cmd == "finish":
            out = finish(root, dry_run=args.dry_run, session=_session())
            return _emit(out, 0 if out["ok"] else 1)
        if args.cmd == "branch":
            return _emit(
                ensure_branch(
                    root,
                    args.slug,
                    args.base,
                    pol,
                    switch=not args.no_switch,
                    whose=args.whose,
                    session=_session(),
                )
            )
        if args.cmd == "mark":
            return _emit(mark(root, args.branch, args.whose, pol))
        if args.cmd == "allow":
            if not args.reason.strip():
                raise GitError("allow needs --reason quoting the user's request")
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks"))
            import owner_answer

            sid = args.session or _session()
            if not owner_answer.has_approval(sid, args.branch):
                raise GitError("no approval for %s in this session: ask the owner, naming the commit or push and "
                               "the branch, then run this command as a shell tool call so the guard can check "
                               "their answer and sign it" % args.branch)
            return _emit(
                {
                    "ok": True,
                    "grant": add_grant(root, args.branch, args.minutes, args.reason),
                }
            )
        branch = args.branch or current_branch(root)
        v = check_action(
            root, args.action, branch=branch, target=args.target, policy=pol
        )
        return _emit(v, {"allow": 0, "deny": EXIT_DENY}[v["decision"]])
    except GitError as exc:
        print("atlas_git: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
