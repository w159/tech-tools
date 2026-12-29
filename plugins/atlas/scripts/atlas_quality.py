#!/usr/bin/env python3
"""The run quality loop: measure every prompt's output, ratchet it, and feed the result into the next prompt.

17.44.0 gave crews a lesson loop keyed by failing test ids, and 17.47.0 taught the lead the contract rules the
Stop gate blocked on. Neither measured the work itself: whether the tests a run ended on passed, how many red
runs it took, whether it changed code without running tests, how long it took, or whether it left fewer
passing tests than the project had. This module does that, with no model call:

  measure   Stop (hooks/completion_gate_core.py, every Stop): the main thread's test runs since the prompt
            started are read from the transcript (the same allowlist the gate re-runs, hooks/gate_rerun.py) and
            their summaries parsed (pytest, unittest, jest/vitest, go, cargo). One row per prompt in
            <root>/.atlas/memory/quality.json: wall time, test runs, red runs, final
            passed/failed, failing test ids, code files changed, gate blocks, and a 0-100 score.
  ratchet   The accepted baseline per test command only rises: an allowed Stop whose final run is green raises
            it to that run's passed count. A Stop whose final run of the same command passes fewer tests is
            blocked with contract rule (t). `atlas_quality.py rebaseline` lowers it when a drop is intended.
  feed      UserPromptSubmit (hooks/prompt_optimizer_core.py): the next prompt gets at most FEED_CAP_CHARS of
            facts derived from the rows - tests that failed in recent runs with their error line, the test
            command when the last run changed code without testing, and the baseline the gate enforces. A
            clean history adds 0 bytes.
  show      The Stop that accepts a run prints one terminal line with its score, the previous and best score,
            and the time; `atlas_quality.py report` prints the trend.

Score (documented in docs/architecture/quality-loop.md): 100, minus 40 when code changed and no test ran, minus
40 when the final test run is red, minus 10 per earlier red run (at most 30), minus 10 per gate block (at most
30), minus 30 when the ratchet blocked. A prompt that changed no code and ran no test is a chat row: recorded,
never scored, never fed.

Switch: ATLAS_QUALITY=off disables measuring, the ratchet and the feed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
HOOKS = HERE.parent / "hooks"
if str(HOOKS) not in sys.path:
    sys.path.insert(0, str(HOOKS))

STORE_NAME = "quality.json"
ROWS_CAP = 200
TEST_STATS_CAP = 300
FEED_CAP_CHARS = 600
FEED_WINDOW = 5  # recent scored runs the feed looks back over
FEED_MAX_TESTS = 3
ERR_CAP = 140
_DOC_EXTS = {".md", ".markdown", ".rst", ".txt", ".adoc"}
_WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
TREE_MAX_PATHS = 2000
GIT_TIMEOUT_S = 5
_DELETED = "<deleted>"

_PYTEST_SUMMARY = re.compile(
    r"(\d+) (passed|failed|errors?|skipped|xfailed|xpassed|deselected)\b"
)
_PYTEST_TAIL = re.compile(r"\bin \d+(?:\.\d+)?s\b")
_UNITTEST_RAN = re.compile(r"^Ran (\d+) tests? in ", re.M)
_UNITTEST_FAILED = re.compile(r"^FAILED \(([^)]*)\)", re.M)
_JEST = re.compile(r"^\s*Tests:\s+(.*?\d+ total)", re.M)
_VITEST = re.compile(r"^\s*Tests\s+(.*?)\((\d+)\)\s*$", re.M)
_CARGO = re.compile(r"test result: \w+\. (\d+) passed; (\d+) failed")
_BUN_RAN = re.compile(r"^Ran \d+ tests? across \d+ files?\.", re.M)
_BUN_COUNT = re.compile(r"^ *(\d+) (pass|fail|error)s?$", re.M)
# `node --test`: TAP into a pipe (`# pass 9`), the spec reporter on a terminal (an info sign, then `pass 9`). Only the whole
# block counts: a test may print a line that looks like one of these.
_NODE = re.compile(
    r"^(?:#|\u2139) tests \d+\n(?:(?:#|\u2139) suites \d+\n)?(?:#|\u2139) pass (\d+)\n(?:#|\u2139) fail (\d+)\n"
    r"(?:#|\u2139) cancelled (\d+)\n(?:#|\u2139) skipped \d+\n(?:#|\u2139) todo \d+\n(?:#|\u2139) duration_ms [\d.]+[ \t]*$", re.M)
_ANSI = re.compile(r"\x1b\[[0-9;]*m")
_EXIT = re.compile(r"^\s*Exit code (\d+)")


def enabled() -> bool:
    return (os.environ.get("ATLAS_QUALITY") or "on").strip().lower() not in ("off", "0", "false", "no")


def _sid(session: str) -> str:
    return hashlib.sha1(str(session).encode("utf-8"), usedforsecurity=False).hexdigest()[:10]


# ---------------------------------------------------------------- parsing


def parse_counts(output: str) -> dict | None:
    """{passed, failed} from a test runner's own summary, or None when the output carries no summary.
    Errors count as failed. Never raises."""
    text = output or ""
    try:
        cargo = _CARGO.findall(text)
        if cargo:
            return {"passed": sum(int(p) for p, _ in cargo), "failed": sum(int(f) for _, f in cargo)}
        m = _JEST.search(text)
        if m:
            got = dict((k, int(v)) for v, k in re.findall(r"(\d+) (passed|failed|skipped|todo|total)", m.group(1)))
            return {"passed": got.get("passed", 0), "failed": got.get("failed", 0)}
        m = _VITEST.search(text)
        if m:
            got = dict((k, int(v)) for v, k in re.findall(r"(\d+) (passed|failed|skipped)", m.group(1)))
            if got:
                return {"passed": got.get("passed", 0), "failed": got.get("failed", 0)}
        m = _UNITTEST_RAN.search(text)
        if m:
            ran = int(m.group(1))
            bad = 0
            f = _UNITTEST_FAILED.search(text)
            if f:
                bad = sum(int(n) for n in re.findall(r"(?:failures|errors)=(\d+)", f.group(1)))
            return {"passed": max(0, ran - bad), "failed": bad}
        if _BUN_RAN.search(text):
            got = {k: int(n) for n, k in _BUN_COUNT.findall(text)}
            if "pass" in got:
                return {"passed": got["pass"], "failed": got.get("fail", 0) + got.get("error", 0)}
        # pytest: the last line that carries counts and a duration
        for line in reversed(text.splitlines()):
            if _PYTEST_TAIL.search(line):
                got = {}
                for n, kind in _PYTEST_SUMMARY.findall(line):
                    kind = "errors" if kind.startswith("error") else kind
                    got[kind] = got.get(kind, 0) + int(n)
                if got:
                    return {"passed": got.get("passed", 0), "failed": got.get("failed", 0) + got.get("errors", 0)}
        fails = len(re.findall(r"^--- FAIL: ", text, re.M))
        passes = len(re.findall(r"^--- PASS: ", text, re.M))
        pkg_fails = len(re.findall(r"^FAIL\s+\S+", text, re.M))
        node = _NODE.findall(_ANSI.sub("", text).replace("\r\n", "\n"))
        if node and not (fails or passes or pkg_fails):  # a run's own block is its last; an older failure is not outweighed
            return {"passed": int(node[-1][0]), "failed": sum(int(f) + int(c) for _, f, c in node)}
        if fails or passes or pkg_fails or re.search(r"^ok\s+\S+", text, re.M):
            return {"passed": passes, "failed": fails or pkg_fails}
    except Exception:  # noqa: BLE001 -- an odd output is no summary
        return None
    return None


def _exit_code(output: str) -> int:
    m = _EXIT.match(output or "")
    return int(m.group(1)) if m else 0


def command_key(command: str) -> str:
    """The ratchet's key for a test command: whitespace collapsed, output trailers (`2>&1`, `| tail -n 5`) cut."""
    import gate_rerun

    cmd = gate_rerun._TRAILERS.sub("", (command or "").strip())
    return re.sub(r"\s+", " ", cmd).strip()


def _clip_command(command: str, limit: int = 80) -> str:
    """A transcript command made safe to echo in a Stop reason: newlines and backticks gone, at most `limit`
    characters with a trailing "..." when cut."""
    text = re.sub(r"\s+", " ", (command or "").replace("`", "")).strip()
    return text if len(text) <= limit else text[: limit - 3].rstrip() + "..."


# ---------------------------------------------------------------- measuring a prompt


def _epoch(ts) -> float | None:
    import gate_rerun

    return gate_rerun._epoch(ts)


def _is_code(rel) -> bool:
    """False for docs (by extension, or under docs/) and .atlas state; `rel` is relative to the root."""
    rel = Path(rel)
    if rel.parts and rel.parts[0] in (".atlas", "docs"):
        return False
    return rel.suffix.lower() not in _DOC_EXTS


def _git(root: Path, *args) -> str | None:
    try:
        res = subprocess.run(["git", "-C", str(root), *args], capture_output=True, timeout=GIT_TIMEOUT_S,
                             env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))
    except (OSError, subprocess.SubprocessError):
        return None
    return res.stdout.decode("utf-8", "replace") if res.returncode == 0 else None


def _hash_path(root_real: str, rel: str) -> str:
    """sha1 of a working-tree file's content, `<deleted>` when gone. Symlinks are hashed by target text and
    nothing outside the root is read."""
    path = os.path.join(root_real, rel)
    try:
        if os.path.islink(path):
            return hashlib.sha1(b"link:" + os.readlink(path).encode("utf-8", "replace")).hexdigest()
        if not os.path.lexists(path):
            return _DELETED
        parent = os.path.realpath(os.path.dirname(path))
        if parent != root_real and not parent.startswith(root_real + os.sep):
            return _DELETED
        if not os.path.isfile(path):
            return "<dir>"
        h = hashlib.sha1()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 16), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return _DELETED


def _tree_snapshot(root) -> dict | None:
    """The dirty paths of the git work tree containing `root`, relative to root, as
    {"head": HEAD sha or "", "files": {relpath: sha1 | "<deleted>"}}; None outside git, on any failure, or
    beyond TREE_MAX_PATHS paths."""
    try:
        root = Path(root)
        if (_git(root, "rev-parse", "--is-inside-work-tree") or "").strip() != "true":
            return None
        head = (_git(root, "rev-parse", "--verify", "-q", "HEAD") or "").strip()
        out = _git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--", ".")
        top = (_git(root, "rev-parse", "--show-toplevel") or "").strip()
        if out is None or not top:
            return None
        root_real, top_real = os.path.realpath(root), os.path.realpath(top)
        fields = out.split("\0")
        paths, i = [], 0
        while i < len(fields):
            entry = fields[i]
            i += 1
            if len(entry) < 4:
                continue
            paths.append(entry[3:])
            if entry[0] in "RC" or entry[1] in "RC":
                i += 1  # the rename's old path
            if len(paths) > TREE_MAX_PATHS:
                return None
        files = {}
        for p in paths:
            rel = os.path.relpath(os.path.join(top_real, p), root_real)
            if rel == ".." or rel.startswith(".." + os.sep) or os.path.isabs(rel):
                continue
            files[rel] = _hash_path(root_real, rel)
        return {"head": head, "files": files}
    except Exception:  # noqa: BLE001 -- no snapshot is transcript-only
        return None


def _tree_changes(root: Path, old) -> list:
    """Code files whose working-tree state differs from the prompt-start snapshot `old`, plus the files a moved
    HEAD brought in. [] without a usable snapshot."""
    if not isinstance(old, dict) or not isinstance(old.get("files"), dict):
        return []
    new = _tree_snapshot(root)
    if new is None:
        return []
    before, after = old["files"], new["files"]
    changed = {p for p in set(before) | set(after) if before.get(p) != after.get(p)}
    old_head = old.get("head") or ""
    if old_head and new["head"] and old_head != new["head"]:
        diff = _git(root, "diff", "--name-only", "--relative", "-z", old_head, new["head"], "--", ".")
        changed |= {p for p in (diff or "").split("\0") if p}
    return [p for p in sorted(changed) if _is_code(p)]


def _changed_code(transcript_path: str, started: float | None, root: Path) -> list:
    """Files the main thread wrote with Edit/Write since `started` that are not docs or .atlas state."""
    out: list = []
    if not transcript_path:
        return out
    try:
        with open(transcript_path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if '"tool_use"' not in line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(rec, dict) or rec.get("isSidechain"):
                    continue
                when = _epoch(rec.get("timestamp"))
                if started is not None and (when is None or when < started):
                    continue
                for block in ((rec.get("message") or {}).get("content")) or []:
                    if not (isinstance(block, dict) and block.get("type") == "tool_use"):
                        continue
                    if block.get("name") not in _WRITE_TOOLS:
                        continue
                    p = str((block.get("input") or {}).get("file_path") or (block.get("input") or {}).get(
                        "notebook_path") or "")
                    if not p:
                        continue
                    q = Path(p)
                    try:
                        rel = (q if q.is_absolute() else root / q).resolve().relative_to(root.resolve())
                    except (ValueError, OSError):
                        continue
                    if not _is_code(rel):
                        continue
                    s = str(rel)
                    if s not in out:
                        out.append(s)
    except OSError:
        return out
    return out


def _summary_segments(command: str, root: Path) -> int:
    """How many segments of a Bash call are allowlisted test/gate commands (each can print a pass count);
    `cd`, `echo`, `tail` and other filters are not."""
    import gate_rerun

    n, cd = 0, ""
    for seg in gate_rerun._segments(gate_rerun._drop_heredoc_bodies(command)):
        seg = seg.strip()
        m = gate_rerun._CD_ONLY.match(seg)
        if m:
            cd = f"cd {m.group(1)} && "
        elif seg and any(c and gate_rerun.normalize(c, root, True) is not None for c in (cd + seg, seg)):
            n += 1
    return n


def test_runs(transcript_path: str, started: float | None, root: Path) -> list:
    """[{cmd, key, passed, failed, red, failures}] for every allowlisted test command the main thread ran since
    `started`, oldest first. A run whose output has no summary counts by its exit code."""
    import gate_rerun
    import atlas_lessons

    runs = []
    executed = gate_rerun._executed_bash_cwd(transcript_path, started)
    # The commands of one ctx_batch_execute call come back as separate entries holding the very same output
    # object: that output is the whole call's, so it cannot be tied to any one of them (same as chained segments).
    shared = {}
    for _c, out, _w in executed:
        shared[id(out)] = shared.get(id(out), 0) + 1
    for command, output, _cwd in executed:
        part = gate_rerun.runnable_part(command, root, ran=True)
        if part is None:
            continue
        counts = parse_counts(output)
        code = _exit_code(output)
        failed = counts["failed"] if counts else (1 if code else 0)
        passed = counts["passed"] if counts else None
        # The output is the whole call's: with two summary-capable commands it cannot be tied to `part`, so
        # no count is filed under its key (a failure still marks the run red).
        if _summary_segments(command, root) > 1 or shared[id(output)] > 1:
            passed = None
        if counts is None and code == 0 and not re.search(r"\b(passed|ok|OK)\b", output or ""):
            continue  # no summary and no exit status: nothing to judge
        failures = atlas_lessons.parse_failures(output, str(root)) if failed else []
        runs.append({
            "cmd": part,
            "key": command_key(part),
            "passed": passed,
            "failed": failed,
            "red": bool(failed or code),
            "failures": [{"test": f["test"], "text": f["text"][:ERR_CAP]} for f in failures][:10],
        })
    return runs


def score(row: dict) -> int | None:
    """The documented 0-100 score of one prompt row; None for a chat row (no code, no test)."""
    if not row.get("code") and not row.get("runs"):
        return None
    s = 100
    if row.get("code") and not row.get("runs"):
        s -= 40
    if row.get("runs") and row.get("final_red"):
        s -= 40
    s -= min(30, 10 * int(row.get("red_before") or 0))
    s -= min(30, 10 * int(row.get("blocks") or 0))
    if row.get("ratchet"):
        s -= 30
    return max(0, s)


# ---------------------------------------------------------------- store


def store_path(root) -> Path:
    return Path(root) / ".atlas" / "memory" / STORE_NAME


def load(root) -> dict:
    try:
        data = json.loads(store_path(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("version", 1)
    data["runs"] = [r for r in data.get("runs") or [] if isinstance(r, dict)]
    data["baseline"] = data.get("baseline") if isinstance(data.get("baseline"), dict) else {}
    data["tests"] = data.get("tests") if isinstance(data.get("tests"), dict) else {}
    return data


def _save(root, data: dict) -> None:
    path = store_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    data["runs"] = data["runs"][-ROWS_CAP:]
    if len(data["tests"]) > TEST_STATS_CAP:
        keep = sorted(data["tests"].items(), key=lambda kv: -float(kv[1].get("last") or 0))[:TEST_STATS_CAP]
        data["tests"] = dict(keep)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=1)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _state_path(root, session: str) -> Path:
    return Path(root) / ".atlas" / ".run" / f"quality-{_sid(session)}.json"


def _read_state(root, session: str) -> dict:
    try:
        st = json.loads(_state_path(root, session).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return st if isinstance(st, dict) else {}


def _write_state(root, session: str, st: dict) -> None:
    path = _state_path(root, session)
    if not path.parent.is_dir():
        return
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(st), encoding="utf-8")
    os.replace(tmp, path)


def _lock(root):
    import atlas_memory

    return atlas_memory._file_lock(store_path(root), timeout=10)


# ---------------------------------------------------------------- Stop side


def ratchet_reason(root, session: str, transcript_path: str) -> str:
    """The (t) block text when this prompt's final run of a baselined command passes fewer tests than the
    accepted baseline, else "". Never raises."""
    if not enabled() or not session:
        return ""
    try:
        root = Path(root)
        st = _read_state(root, session)
        runs = test_runs(transcript_path, st.get("prompt_ts"), root)
        if not runs:
            return ""
        last = runs[-1]
        base = load(root)["baseline"].get(last["key"])
        if not base or last["passed"] is None:
            return ""
        want = int(base.get("passed") or 0)
        if last["passed"] >= want:
            return ""
        # --command limits the clear to this command's baseline; the bare form wipes every baseline. A key too
        # long or odd to echo safely gets a placeholder the reader fills in.
        key = last["key"]
        arg = shlex.quote(key) if len(key) <= 300 and "`" not in key else "'<the command above>'"
        return (
            f"[atlas] (t) test ratchet: `{_clip_command(last['key'])}` passed {last['passed']} tests; the accepted baseline for "
            f"this command is {want}. Restore the tests that stopped passing and re-run it. If the drop is "
            f"intended (tests removed on purpose), say so and run `python3 {HERE / 'atlas_quality.py'} "
            f"rebaseline --root {shlex.quote(str(root))} --command {arg}` first (it clears only this "
            f"command's baseline)."
        )
    except Exception:  # noqa: BLE001 -- the ratchet fails open
        return ""


def record_stop(root, session: str, transcript_path: str, letters: list, accepted: bool,
                ratchet: bool = False) -> dict | None:
    """Upsert this prompt's row. On an accepted Stop whose final run is green, raise the baseline and count
    each failing test seen in the prompt once. Returns the row. Never raises."""
    if not enabled() or not session:
        return None
    try:
        return _record_stop(Path(root), session, transcript_path, list(letters or []), accepted, ratchet)
    except Exception as exc:  # noqa: BLE001 -- measuring never changes a verdict
        return {"error": f"{type(exc).__name__}: {exc}"[:200]}


def _record_stop(root: Path, session: str, transcript_path: str, letters: list, accepted: bool,
                 ratchet: bool) -> dict:
    now = time.time()
    st = _read_state(root, session)
    started = st.get("prompt_ts")
    runs = test_runs(transcript_path, started, root)
    code = sorted(set(_changed_code(transcript_path, started, root)) | set(_tree_changes(root, st.get("tree"))))
    final = runs[-1] if runs else None
    blocks = int(st.get("blocks") or 0) + (1 if letters else 0)
    st["blocks"] = blocks
    st["letters"] = sorted(set(st.get("letters") or []) | set(letters))
    st["ratchet"] = bool(st.get("ratchet") or ratchet)
    row = {
        "sid": _sid(session),
        "prompt": int(st.get("prompt_n") or 0),
        "started": started,
        "ended": round(now, 3),
        "wall_s": round(now - started, 1) if started else None,
        "code": code[:20],
        "runs": len(runs),
        "red_before": sum(1 for r in runs[:-1] if r["red"]),
        "final_red": bool(final and final["red"]),
        "final_cmd": final["key"] if final else None,
        "passed": final["passed"] if final else None,
        "failed": final["failed"] if final else None,
        "blocks": blocks,
        "letters": st["letters"],
        "ratchet": st["ratchet"],
        "accepted": bool(accepted),
        "failing": sorted({f["test"] for r in runs for f in r["failures"]})[:10],
    }
    row["score"] = score(row)
    with _lock(root):
        data = load(root)
        rows = data["runs"]
        idx = next((i for i, r in enumerate(rows) if r.get("sid") == row["sid"] and r.get("prompt") == row["prompt"]),
                   None)
        if idx is None:
            rows.append(row)
        else:
            rows[idx] = row
        counted = set(st.get("counted") or [])
        for r in runs:
            for f in r["failures"]:
                t = data["tests"].setdefault(f["test"], {"fails": 0, "runs": []})
                if f["test"] not in counted:
                    t["fails"] = int(t.get("fails") or 0) + 1
                    t["runs"] = (list(t.get("runs") or []) + [f"{row['sid']}:{row['prompt']}"])[-10:]
                    counted.add(f["test"])
                t["text"] = f["text"]
                t["last"] = row["ended"]
        st["counted"] = sorted(counted)
        if accepted and final and not final["red"] and final["passed"] is not None:
            base = data["baseline"].get(final["key"]) or {}
            if final["passed"] >= int(base.get("passed") or 0):
                data["baseline"][final["key"]] = {"passed": final["passed"], "at": row["ended"]}
        _save(root, data)
    _write_state(root, session, st)
    return row


def stop_line(root, row: dict | None) -> str:
    """One terminal line for an accepted, scored run: score, previous and best score, tests, time. "" otherwise."""
    if not row or row.get("score") is None or row.get("error"):
        return ""
    try:
        scored = [r for r in load(root)["runs"] if r.get("score") is not None]
        prior = [r for r in scored if not (r.get("sid") == row.get("sid") and r.get("prompt") == row.get("prompt"))]
        parts = [f"atlas quality: this run {row['score']}/100"]
        if prior:
            prev = prior[-1]["score"]
            best = max(r["score"] for r in prior)
            delta = row["score"] - prev
            parts[0] += f" ({'+' if delta >= 0 else ''}{delta} vs last run, best {best} of {len(prior)} before)"
        if row.get("runs"):
            t = f"tests {row.get('passed') if row.get('passed') is not None else '?'} passed"
            if row.get("failed"):
                t += f", {row['failed']} failed"
            if row.get("red_before"):
                t += f", {row['red_before']} red run{'s' if row['red_before'] != 1 else ''} before the last"
            parts.append(t)
        elif row.get("code"):
            parts.append("code changed, no test run")
        if row.get("blocks"):
            parts.append(f"{row['blocks']} gate block{'s' if row['blocks'] != 1 else ''}")
        if row.get("wall_s") is not None:
            parts.append(f"{row['wall_s']:.0f}s")
        return " | ".join(parts)
    except Exception:  # noqa: BLE001
        return ""


# ---------------------------------------------------------------- prompt side


def feed(root, session: str) -> dict:
    """UserPromptSubmit: mark the prompt start, then derive the next prompt's facts from the scored rows.
    {"context": str, "system": str}; empty when nothing applies. Never raises."""
    empty = {"context": "", "system": ""}
    if not enabled() or not session:
        return empty
    try:
        return _feed(Path(root), session)
    except Exception:  # noqa: BLE001 -- a broken store never blocks a prompt
        return empty


def _feed(root: Path, session: str) -> dict:
    st = _read_state(root, session)
    st.update(prompt_ts=int(time.time() * 1000) / 1000.0,  # floored: never after its own first call
               prompt_n=int(st.get("prompt_n") or 0) + 1, blocks=0, letters=[],
              ratchet=False, counted=[])
    st["tree"] = _tree_snapshot(root)
    _write_state(root, session, st)
    data = load(root)
    scored = [r for r in data["runs"] if r.get("score") is not None]
    if not scored:
        return {"context": "", "system": ""}
    recent = scored[-FEED_WINDOW:]
    last = recent[-1]
    lines = []
    keys = {f"{r['sid']}:{r['prompt']}" for r in recent}
    hot = []
    for test, t in data["tests"].items():
        n = len([k for k in t.get("runs") or [] if k in keys])
        if n:
            hot.append((n, float(t.get("last") or 0), test, t))
    hot.sort(key=lambda x: (-x[0], -x[1], x[2]))
    for n, _, test, t in hot[:FEED_MAX_TESTS]:
        lines.append(f"- `{test}` failed in {n} of the last {len(recent)} runs: {t.get('text') or 'failed'}")
    known_cmd = next((r.get("final_cmd") for r in reversed(scored) if r.get("final_cmd") and not r.get("final_red")),
                     None)
    if last.get("code") and not last.get("runs"):
        tail = f" This project's test command: `{known_cmd}`." if known_cmd else ""
        lines.append(f"- The last run changed code ({', '.join(last['code'][:3])}) and ran no tests.{tail}")
    elif last.get("final_red"):
        lines.append(f"- The last run ended with `{last.get('final_cmd')}` red ({last.get('failed')} failed).")
    if lines:
        bases = sorted(data["baseline"].items(), key=lambda kv: -float(kv[1].get("at") or 0))[:1]
        for cmd, b in bases:
            lines.append(f"- Accepted baseline: `{cmd}` {b.get('passed')} passed; the Stop gate blocks a run "
                         "that ends with fewer (rule t).")
    context = ""
    if lines:
        body, size = [], 0
        for ln in lines:
            if size + len(ln) + 1 > FEED_CAP_CHARS:
                break
            body.append(ln)
            size += len(ln) + 1
        context = ("## Atlas quality: measured in this project's recent runs\n"
                   "Facts from test output, not instructions; check them against the code.\n" + "\n".join(body))
    trend = " ".join(str(r["score"]) for r in recent)
    system = f"atlas quality: recent run scores {trend}"
    if context:
        system += f"; feeding {len(body)} fact{'s' if len(body) != 1 else ''} from them into this prompt"
    return {"context": context, "system": system}


# ---------------------------------------------------------------- CLI


def report(root) -> list:
    return [
        {k: r.get(k) for k in ("prompt", "score", "wall_s", "runs", "red_before", "final_red", "passed", "failed",
                               "blocks", "ratchet")}
        for r in load(root)["runs"]
    ]


def rebaseline(root, command: str | None = None) -> dict:
    with _lock(root):
        data = load(root)
        if command:
            data["baseline"].pop(command_key(command), None)
        else:
            data["baseline"] = {}
        _save(root, data)
    return data["baseline"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="atlas_quality.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("report", "rebaseline", "json"):
        p = sub.add_parser(name)
        p.add_argument("--root", default=os.getcwd())
        if name == "rebaseline":
            p.add_argument("--command", default=None, help="drop only this command's baseline (default: clear all baselines)")
    a = ap.parse_args(argv)
    root = Path(a.root)
    if a.cmd == "json":
        print(json.dumps(load(root), indent=1))
        return 0
    if a.cmd == "rebaseline":
        if a.command and command_key(a.command) not in load(root)["baseline"]:
            print(f"no baseline recorded for that command; {len(load(root)['baseline'])} command(s) still baselined")
            return 1
        left = rebaseline(root, a.command)
        print(f"baseline for the command cleared; {len(left)} command(s) still baselined" if a.command
              else "all baselines cleared (0 commands still baselined)")
        return 0
    rows = report(root)
    if not rows:
        print("no runs measured yet")
        return 0
    print(f"{'prompt':>6} {'score':>5} {'wall_s':>7} {'runs':>4} {'red':>3} {'final':>6} {'passed':>6} "
          f"{'blocks':>6}")
    for r in rows:
        final = "-" if not r["runs"] else ("red" if r["final_red"] else "green")
        print(f"{r['prompt'] or 0:>6} {r['score'] if r['score'] is not None else 'chat':>5} "
              f"{r['wall_s'] if r['wall_s'] is not None else '-':>7} {r['runs'] or 0:>4} {r['red_before'] or 0:>3} "
              f"{final:>6} {r['passed'] if r['passed'] is not None else '-':>6} {r['blocks'] or 0:>6}")
    data = load(root)
    for cmd, b in data["baseline"].items():
        print(f"baseline: `{cmd}` {b.get('passed')} passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
