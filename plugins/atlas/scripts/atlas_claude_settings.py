#!/usr/bin/env python3
"""Check and repair the global Claude Code settings Atlas expects.

The wanted settings live in contracts/claude-global-settings.json (`desired`). They are merged into the user's
settings file (~/.claude/settings.json, or $CLAUDE_CONFIG_DIR/settings.json):

  - a list entry (permissions.deny) is appended when absent; existing entries and their order stay
  - a scalar (disableWorkflows ...) is set to the wanted value
  - every other key in the file is left alone, in its original order

  python3 atlas_claude_settings.py check  [--settings PATH] [--json]   exit 0 ok, 1 drift or missing, 2 invalid
  python3 atlas_claude_settings.py ensure [--settings PATH] [--dry-run] exit 0 ok or repaired, 2 invalid

`ensure` never touches a file that is not valid JSON (it reports it), backs the file up to
settings.json.atlas-bak-<timestamp> before the first change, writes atomically through a symlink, and is idempotent:
a second run finds nothing to do and does not rewrite the file. Session start only reports (`boot_line`); the repair
runs from `atlas_doctor.py --fix` or /atlas:atlas-setup repair. ATLAS_CLAUDE_SETTINGS=off silences the boot report.

Stdlib only.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import shutil
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_PATH = os.path.join(ROOT, "contracts", "claude-global-settings.json")
FIX_CMD = "atlas_doctor.py --fix"

# Atlas paths that call a tool these settings can deny, and what Atlas does instead (adapt_line).
FALLBACKS = (
    (("AskUserQuestion",),
     "AskUserQuestion denied: ask atop the reply under `DECISION NEEDED:` (numbered options, default named), end turn"),
    (("ScheduleWakeup", "CronCreate", "CronDelete", "CronList"),
     "/loop cannot schedule ({names} denied): iterate within this turn to the stop condition or a cap, or hand "
     "the user the /loop line"),
    (("SendMessage",),
     "SendMessage denied: use `atlas_todo.py note` and the final report"),
)
WORKFLOWS_FALLBACK = "Workflows off: run fan-out as a tmux team (`atlas_mux.py spawn-team`, wait, reap)"


def settings_path(env=None):
    env = os.environ if env is None else env
    return os.path.join(env.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "settings.json")


def load_desired(path=None):
    with open(path or DATA_PATH, encoding="utf-8") as f:
        data = json.load(f)
    desired = data.get("desired") if isinstance(data, dict) else None
    if not isinstance(desired, dict):
        raise ValueError(f"{path or DATA_PATH} has no `desired` object")
    return desired


def _read(path):
    """(data, err). A missing file is (None, None); bad JSON or a non-object is (None, why)."""
    if not os.path.exists(path):
        return None, None
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError as e:
        return None, f"{path} is not valid JSON ({e})"
    return _parse(raw, path)


def _no_constant(name):
    raise ValueError(f"non-finite number {name} is not valid JSON")


def _parse(raw, path):
    """(data, err) from the bytes already read; NaN and Infinity are refused."""
    try:
        data = json.loads(raw.decode("utf-8"), parse_constant=_no_constant)
    except (UnicodeDecodeError, ValueError) as e:
        return None, f"{path} is not valid JSON ({e})"
    if not isinstance(data, dict):
        return None, f"{path} is not a JSON object"
    return data, None


def _diff(have, want, prefix=""):
    """(missing_list_entries, wrong_scalars, shape_error) for `want` against `have` (a dict)."""
    missing, wrong = [], []
    for key, wv in want.items():
        name = prefix + key
        hv = have.get(key) if isinstance(have, dict) else None
        if isinstance(wv, dict):
            if hv is not None and not isinstance(hv, dict):
                return [], [], f"{name} is {type(hv).__name__}, not an object"
            m, w, err = _diff(hv or {}, wv, name + ".")
            if err:
                return [], [], err
            missing += m
            wrong += w
        elif isinstance(wv, list):
            if hv is not None and not isinstance(hv, list):
                return [], [], f"{name} is {type(hv).__name__}, not a list"
            present = hv or []
            missing += [(name, item) for item in wv if item not in present]
        elif key not in (have or {}) or hv != wv or type(hv) is not type(wv):
            wrong.append((name, hv, wv))
    return missing, wrong, None


def check(path=None, desired=None):
    """{status: ok|drift|missing|invalid, path, missing_deny, missing_entries, wrong, error}. Never writes."""
    path = path or settings_path()
    desired = load_desired() if desired is None else desired
    data, err = _read(path)
    out = {"path": path, "missing_deny": [], "missing_entries": [], "wrong": [], "error": err}
    if err:
        out["status"] = "invalid"
        return out
    missing, wrong, shape = _diff(data or {}, desired)
    if shape:
        out.update(status="invalid", error=f"{path}: {shape}")
        return out
    out["missing_entries"] = missing
    out["missing_deny"] = [v for k, v in missing if k == "permissions.deny"]
    out["wrong"] = wrong
    if data is None:
        out["status"] = "missing"
    else:
        out["status"] = "ok" if not missing and not wrong else "drift"
    return out


def _merge(have, want, changes, prefix=""):
    for key, wv in want.items():
        name = prefix + key
        if isinstance(wv, dict):
            sub = have.get(key)
            if sub is None:  # null counts as absent
                changes.append(name + ": " + ("<unset>" if key not in have else "null") + " -> {}")
                sub = have[key] = {}
            _merge(sub, wv, changes, name + ".")
        elif isinstance(wv, list):
            lst = have.get(key)
            if lst is None:  # null counts as absent
                if wv:
                    changes.append(name + ": " + ("<unset>" if key not in have else "null") + " -> []")
                lst = have[key] = []
            for item in wv:
                if item not in lst:
                    lst.append(item)
                    changes.append(f"{name} += {item}")
        elif key not in have or have[key] != wv or type(have[key]) is not type(wv):
            old = have.get(key, "<unset>")
            have[key] = copy.deepcopy(wv)
            changes.append(f"{name}: {old} -> {wv}")


def _backup(path):
    stamp = time.strftime("%Y%m%d-%H%M%S")
    bak, n = f"{path}.atlas-bak-{stamp}", 1
    while os.path.exists(bak):
        n += 1
        bak = f"{path}.atlas-bak-{stamp}-{n}"
    shutil.copy2(path, bak)
    return bak


class _Stale(Exception):
    """The settings file changed between our read and our replace."""


def _atomic_write(path, data, still_same=None):
    text = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    json.loads(text)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = f"{path}.atlas-tmp.{os.getpid()}"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        if os.path.exists(path):
            shutil.copymode(path, tmp)
        if still_same is not None and not still_same():
            raise _Stale
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def ensure(path=None, desired=None, dry_run=False):
    """Merge `desired` into the settings file. {status, changed, changes, backup, path, error}.
    Invalid JSON is refused and left byte-identical; a compliant file is not rewritten."""
    path = path or settings_path()
    desired = load_desired() if desired is None else desired
    before = check(path, desired)
    out = {"path": path, "status": before["status"], "changed": False, "changes": [], "backup": None,
           "error": before["error"]}
    if before["status"] in ("ok", "invalid"):
        return out
    target = os.path.realpath(path)  # write through a dotfiles symlink, never replace the link itself
    raw = None
    if os.path.exists(target):
        with open(target, "rb") as f:
            raw = f.read()  # one read: the merge, the compare and the backup all rest on these bytes
    data, err = (None, None) if raw is None else _parse(raw, target)
    if err:
        out.update(status="invalid", error=err)
        return out
    data = {} if data is None else data
    changes = []
    _merge(data, desired, changes)
    out.update(changed=bool(changes), changes=changes)
    if not changes:
        return out
    if raw is not None and not os.stat(target).st_mode & 0o200:
        out.update(status="invalid", changed=False, changes=[],
                   error=f"{target} is read-only; Atlas will not replace it")
        return out
    if dry_run:
        return out

    def _same():  # Claude Code may have rewritten the file since we read it; never clobber that write
        if raw is None:
            return not os.path.exists(target)
        try:
            with open(target, "rb") as f:
                return f.read() == raw
        except OSError:
            return False

    bak = None
    try:
        if raw is not None:
            bak = _backup(target)
        if not _same():
            raise _Stale
        _atomic_write(target, data, _same)
    except (_Stale, OSError) as e:
        if bak and os.path.exists(bak):
            os.remove(bak)
        err = (f"{target} changed while Atlas was merging; re-run" if isinstance(e, _Stale)
               else f"{target} could not be written ({e})")
        out.update(status="invalid", changed=False, changes=[], backup=None, error=err)
        return out
    out["backup"] = bak
    out["status"] = check(path, desired)["status"]
    return out


def summary(result):
    """One clause: what is out of line, e.g. '3 deny entries and 1 flag missing or different'."""
    if result["status"] == "invalid":
        return result["error"]
    parts = []
    n_deny = len(result["missing_deny"])
    n_other = len(result["missing_entries"]) - n_deny
    if n_deny:
        parts.append(f"{n_deny} deny entr{'y' if n_deny == 1 else 'ies'} ({', '.join(result['missing_deny'][:4])}"
                     f"{', ...' if n_deny > 4 else ''})")
    if n_other:
        parts.append(f"{n_other} list entr{'y' if n_other == 1 else 'ies'}")
    if result["wrong"]:
        n = len(result["wrong"])
        parts.append(f"{n} flag{'' if n == 1 else 's'} ({', '.join(k for k, _, _ in result['wrong'][:3])}"
                     f"{', ...' if n > 3 else ''})")
    return " and ".join(parts) + " missing or different"


def boot_line(path=None, env=None):
    """Report-only SessionStart line; empty when compliant or silenced. Never writes."""
    env = os.environ if env is None else env
    if str(env.get("ATLAS_CLAUDE_SETTINGS", "")).strip().lower() in ("off", "0", "false"):
        return ""
    try:
        r = check(path or settings_path(env))
    except Exception:  # noqa: BLE001 -- boot is fail-open
        return ""
    if r["status"] == "ok":
        return ""
    if r["status"] == "invalid":
        return (f"Claude settings: {r['error']} - Atlas will not edit it; fix the JSON by hand, then run "
                f"`{FIX_CMD}` to apply the Atlas settings.")
    where = "absent" if r["status"] == "missing" else "drift"
    return (f"Claude settings {where}: {r['path']} has {summary(r)} vs contracts/claude-global-settings.json - ask the "
            f"user to run /atlas:atlas-setup repair --fix (`{FIX_CMD}`) to merge them (backup first; other keys kept).")


def _deny_rules(path):
    data, _ = _read(path)
    perms = data.get("permissions") if isinstance(data, dict) else None
    deny = perms.get("deny") if isinstance(perms, dict) else None
    return [d for d in deny if isinstance(d, str)] if isinstance(deny, list) else []


def _flag(path, key):
    data, _ = _read(path)
    return isinstance(data, dict) and data.get(key) is True


def effective_denied_tools(user_path=None, project_dir=None):
    """Tool names removed by a bare deny rule in the user, project or local settings. A scoped rule such as
    `Bash(rm *)` keeps the tool, so it does not count."""
    files = [user_path or settings_path()]
    if project_dir:
        files += [os.path.join(project_dir, ".claude", n) for n in ("settings.json", "settings.local.json")]
    names = set()
    for fp in files:
        names.update(r.strip() for r in _deny_rules(fp) if "(" not in r)
    return names


def adapt_line(user_path=None, project_dir=None):
    """SessionStart line telling the model how Atlas runs without the denied tools; empty when none applies."""
    try:
        denied = effective_denied_tools(user_path, project_dir)
        parts = []
        for names, text in FALLBACKS:
            hit = [n for n in names if n in denied]
            if hit:
                parts.append(text.format(names="/".join(hit)))
        files = [user_path or settings_path()] + (
            [os.path.join(project_dir, ".claude", n) for n in ("settings.json", "settings.local.json")]
            if project_dir else [])
        if any(_flag(fp, "disableWorkflows") for fp in files):
            parts.append(WORKFLOWS_FALLBACK)
    except Exception:  # noqa: BLE001 -- boot is fail-open
        return ""
    return ("Denied tools: " + "; ".join(parts) + ".") if parts else ""


def _print_check(r, as_json):
    if as_json:
        print(json.dumps(r, indent=2, default=str))
        return
    if r["status"] == "ok":
        print(f"OK {r['path']} has every Atlas setting")
    elif r["status"] == "invalid":
        print(f"INVALID {r['error']} (Atlas will not edit it)")
    else:
        print(f"DRIFT {r['path']} ({r['status']}): {summary(r)}")
        for k, v in r["missing_entries"]:
            print(f"  missing {k}: {v}")
        for k, have, want in r["wrong"]:
            print(f"  {k}: {'<unset>' if have is None else json.dumps(have)} (want {json.dumps(want)})")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "ensure"):
        p = sub.add_parser(name)
        p.add_argument("--settings", default=None, help="settings file (default: the user's global settings.json)")
        if name == "check":
            p.add_argument("--json", action="store_true")
        else:
            p.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    if args.cmd == "check":
        r = check(args.settings)
        _print_check(r, args.json)
        return {"ok": 0, "invalid": 2}.get(r["status"], 1)
    r = ensure(args.settings, dry_run=args.dry_run)
    if r["status"] == "invalid":
        print(f"REFUSED {r['error']}")
        return 2
    if not r["changed"]:
        print(f"OK {r['path']}: no change (every Atlas setting already present)")
        return 0
    if r["backup"]:
        print(f"backed up {r['path']} to {r['backup']}")
    verb = "would apply" if args.dry_run else "applied"
    for c in r["changes"]:
        print(f"{verb}: {c}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
