#!/usr/bin/env python3
"""Tests for the colony mux (atlas_mux.py): the tmux fallback suite, plus HerdrTransportTests for the default transport.

Every tmux/claude/omp call is served by tiny fake binaries on a private PATH:
the fake `tmux` logs argv, models session/window existence as marker files,
and runs `new-window` commands detached so board files fill asynchronously;
the fake harnesses log argv (NUL-separated) + worker env and emit canned report
lines. Worker output is read back ONLY through atlas_todo.notes(root, to="lead"):
run-worker is not allowed to write the board itself.
"""
# Real-tmux smoke lives in docs (subagent-kit.md "Colony mux mode"); these
# tests never touch a real tmux server.

import argparse
import contextlib
import io
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)

SCRIPT = pathlib.Path(__file__).resolve().parent / "atlas_mux.py"

FAKE_TMUX = r"""#!/bin/bash
# Fake tmux: logs argv; state dir from FAKE_TMUX_STATE.
STATE="${FAKE_TMUX_STATE:?}"
LOG="${FAKE_HARNESS_LOG}"
echo "tmux $*" >>"$LOG"
cmd="$1"; shift
mkdir -p "$STATE"
case "$cmd" in
  has-session)
    [ -f "$STATE/session" ] ;;
  new-session)
    : > "$STATE/session"; : > "$STATE/window.lead" ;;
  new-window)
    name=""
    rest=("$@")
    args=()
    i=0
    while [ $i -lt ${#rest[@]} ]; do
      w="${rest[$i]}"
      case "$w" in
        -d) ;;
        -t) i=$((i+1)) ;;
        -n) i=$((i+1)); name="${rest[$i]}" ;;
        *) break ;;
      esac
      i=$((i+1))
    done
    [ -f "$STATE/session" ] || { echo "no session" >&2; exit 1; }
    : > "$STATE/window.$name"
    out="$STATE/out.$name"
    ( bash -c "${rest[$i]}" >"$out" 2>&1 & ) ;;
  set-option)
    : ;;
  list-windows)
    if [ ! -f "$STATE/session" ]; then exit 1; fi
    for f in "$STATE"/window.*; do
      [ -e "$f" ] || continue
      printf '%s\t0\t64911\n' "$(basename "$f" | sed "s/^window\.//")"
    done ;;
  kill-session)
    rm -f "$STATE/session" "$STATE"/window.* ;;
  *)
    echo "unknown-fake-tmux-cmd: $cmd" >&2; exit 1 ;;
esac
"""

FAKE_HARNESS = r"""#!/bin/bash
# Fake claude/omp: log argv + worker env; canned report lines.
# claude-bg mode: --bg returns a backgrounded line, `agents --json` replays
# $FAKE_TMUX_STATE/agents.json, `stop`/`logs` answer from the same state dir.
L="${FAKE_HARNESS_LOG:?}"
echo "argv[basename=$(basename "$0")]: $*" >>"$L"
: > "$(dirname "$L")/argv.$(basename "$0")"
for a in "$@"; do printf '%s\0' "$a" >>"$(dirname "$L")/argv.$(basename "$0")"; done
case "$1" in
  agents)
    if [ -f "$FAKE_TMUX_STATE/agents.json" ]; then cat "$FAKE_TMUX_STATE/agents.json"; else echo "[]"; fi
    exit 0 ;;
  stop)
    echo "stopped $2"; exit "${FAKE_STOP_EXIT:-0}" ;;
  logs)
    cat "$FAKE_TMUX_STATE/logs.out" 2>/dev/null; exit 0 ;;
esac
if [ "$1" = "--bg" ]; then
  NAME=""; prev=""
  for a in "$@"; do [ "$prev" = "--name" ] && NAME="$a"; prev="$a"; done
  echo "backgrounded · fakebg42 · $NAME"
  echo "  claude agents             list sessions"
  echo "env: ATLAS_LEAD_AGENT=[$ATLAS_LEAD_AGENT] ATLAS_WORKER_NAME=[$ATLAS_WORKER_NAME] ATLAS_LEAD_NAME=[$ATLAS_LEAD_NAME] ATLAS_CHANNEL=[$ATLAS_CHANNEL] ATLAS_TASKS_MIRROR=[$ATLAS_TASKS_MIRROR]" >>"$L"
  echo "tok: [$ATLAS_OWNER_TOKEN]" >>"$L"
  exit "${FAKE_BG_EXIT:-0}"
fi
echo "env: ATLAS_WORKER_NAME=[$ATLAS_WORKER_NAME] ATLAS_PROJECT_ROOT=[$ATLAS_PROJECT_ROOT]" >>"$L"
echo "tok: [$ATLAS_OWNER_TOKEN]" >>"$L"
echo "fake-report-1"
echo "fake-report-2"
exit "${FAKE_HARNESS_EXIT:-0}"
"""


def _run(*argv, env=None, cwd=None, stdin_text=None):
    p = subprocess.run(
        [sys.executable, str(SCRIPT), *argv],
        capture_output=True,
        text=True,
        env=env,
        cwd=cwd,
        input=stdin_text,
        timeout=120,
    )
    try:
        data = json.loads(p.stdout)
    except ValueError:
        data = {}
    return p.returncode, data, p.stdout, p.stderr


def _tmux_log_calls(state):
    log = pathlib.Path(state) / "log"
    if not log.exists():
        return []
    with open(log, encoding="utf-8") as fh:
        return [line.rstrip("\n") for line in fh if line.startswith("tmux ")]


def _fake_harness_argv(state):
    """Return (basename, argv_tokens) of the fake harness log's argv line."""
    for base in ("claude", "omp", "codex"):
        path = pathlib.Path(state) / f"argv.{base}"
        if path.exists():
            return base, path.read_text(encoding="utf-8").split("\0")[:-1]
    raise AssertionError("fake harness was never invoked")


def _read_board(path):
    out = []
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            with contextlib.suppress(ValueError):
                rec = json.loads(line)
                if isinstance(rec, dict):
                    out.append(rec)
    return out


_TODO_MOD = None


def _atlas_todo():
    global _TODO_MOD
    if _TODO_MOD is None:
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "atlas_todo_for_mux_tests", str(SCRIPT.parent / "atlas_todo.py")
        )
        if spec is None or spec.loader is None:
            raise AssertionError(
                f"cannot load {SCRIPT.parent / 'atlas_todo.py'} as a module"
            )
        _TODO_MOD = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_TODO_MOD)
    return _TODO_MOD


def _notes(root, owner=None, to="lead"):
    recs = _atlas_todo().notes(root, to=to)
    # run-worker's automatic start note is covered by test_atlas_colony_notes; these tests pin the report contract
    return [
        r
        for r in recs
        if r.get("kind") != "start" and (owner is None or r.get("owner") == owner)
    ]


def _texts(recs):
    return [r.get("text") for r in recs]


def _wait_exit(root, owner, timeout=20.0):
    """Block until `owner` posted its final `exit N` note; return all its notes."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        recs = _notes(root, owner)
        if recs and str(recs[-1].get("text", "")).splitlines()[-1:][0].startswith(
            "exit "
        ):
            return recs
        time.sleep(0.05)
    raise AssertionError(f"no exit note from {owner!r}: {_texts(_notes(root, owner))}")


def _pairs(argv):
    return [list(pair) for pair in zip(argv, argv[1:], strict=False)]


def installed_atlas_config(parent):
    """A CLAUDE_CONFIG_DIR whose installed_plugins.json lists atlas, so worker_plugin_dir() is None and the
    argv under test stays free of the --plugin-dir a bare host (no atlas install) gets. Returns the dir."""
    cfg = pathlib.Path(parent) / "claude-config"
    (cfg / "plugins").mkdir(parents=True, exist_ok=True)
    (cfg / "plugins" / "installed_plugins.json").write_text(
        json.dumps({"version": 2, "plugins": {"atlas@tech-tools": [{"scope": "user"}]}})
    )
    return str(cfg)


# claude-bg --settings payload: cross-session inbound accept plus the two allow rules the
# brief's mandatory actions need (the atlas_todo board-note Bash call, claude-mem MCP search)
# and the MCP navigation list every claude worker gets (worker_allow with no tools_profile)
def _bg_settings_json():
    import atlas_mux

    allow = ["Bash(python3 *atlas_todo.py*)", "mcp__claude_mem_mcp_search", *atlas_mux.worker_allow(None)]
    return json.dumps({"crossSessionInbound": "accept", "permissions": {"allow": allow}}, separators=(",", ":"))


class Base(unittest.TestCase):
    def _cleanup_tmp(self):
        """The fake tmux starts each worker in a detached shell that writes into fake-state (out.<name>, log), and
        a test that does not wait for it can reach teardown first: rmtree then sees the directory non-empty
        (measured: test_name_taken failed 2 runs in 12). Retry until the short-lived writer has exited."""
        deadline = time.time() + 10
        while True:
            try:
                shutil.rmtree(self._tmp.name)
                return
            except FileNotFoundError:
                return
            except OSError:
                if time.time() > deadline:
                    raise
                time.sleep(0.05)

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._cleanup_tmp)
        self.root = self._tmp.name
        self.state = os.path.join(self.root, "fake-state")
        os.makedirs(self.state)
        self.bin_dir = os.path.join(self.root, "bin")
        os.makedirs(self.bin_dir)
        for name, body in (
            ("tmux", FAKE_TMUX),
            ("claude", FAKE_HARNESS),
            ("omp", FAKE_HARNESS),
            ("codex", FAKE_HARNESS),
        ):
            p = pathlib.Path(self.bin_dir) / name
            p.write_text(body)
            p.chmod(0o755)
        self.env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("ATLAS_CHANNEL", "ATLAS_LEAD_NAME", "ATLAS_WORKER_NAME")
        }
        self.env["PATH"] = self.bin_dir + os.pathsep + self.env["PATH"]
        self.env["CLAUDE_CONFIG_DIR"] = installed_atlas_config(self.root)
        env_patch = mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": self.env["CLAUDE_CONFIG_DIR"]})
        env_patch.start()
        self.addCleanup(env_patch.stop)
        self.env["FAKE_TMUX_STATE"] = self.state
        self.env["FAKE_HARNESS_LOG"] = os.path.join(self.state, "log")
        self.env["ATLAS_WORKER_FORWARD_ENV"] = ",".join(
            ("FAKE_TMUX_STATE", "FAKE_HARNESS_LOG", "FAKE_STOP_EXIT", "FAKE_BG_EXIT", "FAKE_HARNESS_EXIT")
        )
        # hermetic omp modelRoles: never read the real ~/.omp config
        self.omp_config = pathlib.Path(self.root) / "omp-config.yml"
        self.omp_config.write_text("modelRoles:\n")
        self.env["ATLAS_MUX_OMP_CONFIG"] = str(self.omp_config)
        # the whole suite below drives the fake tmux: pin the explicit fallback (the default transport is herdr)
        self.env["ATLAS_COLONY_TRANSPORT"] = "tmux"
        # seats off: never reach a live OpenRig/herdr on the host
        self.env["ATLAS_SEAT_BACKEND"] = "off"
        # isolated tmux log namespace per test
        with open(os.path.join(self.state, "log"), "w", encoding="utf-8"):
            pass

    def spawn_env(self, mux=1, extra=None):
        env = dict(self.env)
        env["ATLAS_PROJECT_ROOT"] = self.root
        if mux:
            env["ATLAS_MUX"] = "tmux"
        else:
            env.pop("ATLAS_MUX", None)
        env.update(extra or {})
        return env

    def make_agent(self, harness_dir, role, body):
        d = pathlib.Path(self.root) / "agents" / harness_dir
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{role}.md").write_text(body)

    def board_file(self, name):
        p = pathlib.Path(self.root) / ".atlas" / ".run" / "board" / f"{name}.jsonl"
        return str(p)

    def make_prompt(self, name, text):
        p = pathlib.Path(self.root) / f"{name}.txt"
        p.write_text(text)
        return str(p)


class SpawnGateTests(Base):
    def test_spawn_refused_when_mux_off(self):
        with open(self.make_prompt("p", "hello"), encoding="utf-8"):
            pass
        rc, data, _, _ = _run(
            "spawn",
            "--run",
            "r1",
            "--harness",
            "claude",
            "--name",
            "Alpha",
            "--agent",
            "explorer",
            "--prompt-file",
            self.make_prompt("p", "hello"),
            env=self.spawn_env(mux=0, extra={"ATLAS_MUX": "off"}),
            cwd=self.root,
        )
        self.assertNotIn("tmux ", "\n".join(_tmux_log_calls(self.state)))
        self.assertFalse(data.get("ok"), data)
        self.assertIn("ATLAS_MUX=off", str(data.get("error", "")))

    def test_spawn_unset_atlas_mux_is_not_refused(self):
        rc, data, _, _ = _run(
            "spawn", "--run", "r1", "--harness", "claude", "--name", "Alpha", "--agent", "explorer",
            "--prompt-file", self.make_prompt("p", "hello"),
            env=self.spawn_env(mux=0), cwd=self.root,
        )
        self.assertNotIn("disabled", str(data.get("error", "")), data)

    def test_spawn_rejects_bad_name(self):
        rc, data, _, _ = _run(
            "spawn",
            "--run",
            "r1",
            "--harness",
            "claude",
            "--name",
            "Bad Name!",
            "--agent",
            "explorer",
            "--prompt-file",
            self.make_prompt("p", "hello"),
            env=self.spawn_env(),
            cwd=self.root,
        )
        self.assertNotIn("tmux ", "\n".join(_tmux_log_calls(self.state)))
        self.assertFalse(data.get("ok"), data)

    def test_spawn_missing_prompt_file(self):
        rc, data, _, _ = _run(
            "spawn",
            "--run",
            "r1",
            "--harness",
            "claude",
            "--name",
            "Alpha",
            "--agent",
            "explorer",
            "--prompt-file",
            os.path.join(self.root, "nope.txt"),
            env=self.spawn_env(),
            cwd=self.root,
        )
        self.assertNotIn("tmux ", "\n".join(_tmux_log_calls(self.state)))
        self.assertFalse(data.get("ok"), data)
        self.assertIn("prompt", str(data.get("error", "")))


class SpawnClaudeTests(Base):
    def spawn(self, model=None, effort=None, name="Alpha"):
        argv = [
            "spawn",
            "--run",
            "r1",
            "--harness",
            "claude",
            "--name",
            name,
            "--agent",
            "explorer",
            "--prompt-file",
            self.make_prompt("p", "colonize the pane"),
            "--agents-dir",
            os.path.join(self.root, "agents"),
        ]
        if model:
            argv += ["--model", model]
        if effort:
            argv += ["--effort", effort]
        return _run(*argv, env=self.spawn_env(), cwd=self.root)

    def test_claude_worker_gets_lead_db_and_gate_in_the_pane_but_its_argv_is_unchanged(
        self,
    ):
        # The forwarding cause (a tmux pane inherits the tmux SERVER env) is the same for both harnesses. It changes the
        # pane environment only: the harness argv a Claude user sees is the same one every other claude test pins.
        self.make_agent(
            "claude",
            "explorer",
            "---\nname: explorer\nmodel: haiku\neffort: low\n---\nbody\n",
        )
        lead_db = os.path.join(self.root, "lead", "atlas.db")
        env = dict(self.spawn_env(), ATLAS_DB=lead_db, ATLAS_GATE="off")
        rc, data, _, err = _run(
            "spawn",
            "--run",
            "r1",
            "--harness",
            "claude",
            "--name",
            "Alpha",
            "--agent",
            "explorer",
            "--prompt-file",
            self.make_prompt("p", "go"),
            "--agents-dir",
            os.path.join(self.root, "agents"),
            env=env,
            cwd=self.root,
        )
        self.assertEqual(0, rc, (data, err))
        pane = next(c for c in _tmux_log_calls(self.state) if "new-window" in c)
        self.assertIn(f"ATLAS_DB={lead_db}", pane)
        self.assertIn("ATLAS_GATE=off", pane)
        _wait_exit(self.root, "Alpha")
        base, cargv = _fake_harness_argv(self.state)
        self.assertEqual("claude", base)
        self.assertEqual(
            [
                "-p",
                "--output-format",
                "stream-json",
                "--verbose",
                "--agent",
                "atlas:explorer",
                "--model",
                "haiku",
                "--effort",
                "low",
            ],
            cargv[:10],
        )
        self.assertNotIn(
            "env", cargv
        )  # the forwarding prefix belongs to the pane command, not the harness argv

    def test_claude_argv_and_tier_from_frontmatter(self):
        self.make_agent(
            "claude",
            "explorer",
            "---\nname: explorer\nmodel: opus\neffort: high\n---\nbody\n",
        )
        rc, data, _, err = self.spawn()
        self.assertEqual(0, rc, (data, err))
        self.assertTrue(data.get("ok"), data)
        self.assertEqual("atlas-r1", data.get("session"))
        self.assertEqual("opus", data.get("model"))

        calls = "\n".join(_tmux_log_calls(self.state))
        self.assertIn("has-session -t atlas-r1", calls)
        self.assertIn("new-session -d -s atlas-r1 -n lead", calls)
        self.assertIn("remain-on-exit off", calls)
        self.assertIn("new-window -d -t atlas-r1 -n Alpha exec ", calls)
        self.assertIn("run-worker", calls)

        import atlas_mux

        recs = _wait_exit(self.root, "Alpha")
        base, argv = _fake_harness_argv(self.state)
        self.assertEqual("claude", base)
        self.assertEqual(
            [
                "-p",
                "--output-format",
                "stream-json",
                "--verbose",
                "--agent",
                "atlas:explorer",
                "--model",
                "opus",
                "--effort",
                "high",
                "--disallowedTools",
                "Agent,Task",
                "--allowedTools",
                ",".join(atlas_mux.worker_allow(None)),
                "--permission-mode",
                "acceptEdits",
                "colonize the pane",
            ],
            argv,
        )
        # contract C2: exactly one note, the report, then the exit line
        self.assertEqual(1, len(recs))
        self.assertEqual("fake-report-1\nfake-report-2\nexit 0", recs[0]["text"])
        self.assertEqual("report", recs[0].get("kind"))
        self.assertEqual("Alpha", recs[0].get("owner"))
        self.assertEqual("lead", recs[0].get("to"))
        self.assertIsInstance(recs[0].get("ts"), float)
        log = pathlib.Path(self.root) / ".atlas" / ".run" / "logs" / "Alpha.log"
        self.assertIn("fake-report-2", log.read_text())

    def test_claude_env_pinned_for_worker(self):
        self.make_agent("claude", "explorer", "---\nmodel: opus\n---\n")
        rc, data, _, err = self.spawn()
        self.assertEqual(0, rc, (data, err))
        _wait_exit(self.root, "Alpha")
        with open(os.path.join(self.state, "log"), encoding="utf-8") as fh:
            env_line = next((line for line in fh if line.startswith("env:")), "")
        self.assertIn(f"ATLAS_PROJECT_ROOT=[{self.root}]", env_line)
        self.assertIn("ATLAS_WORKER_NAME=[Alpha]", env_line)

    def test_model_flag_overrides_frontmatter(self):
        self.make_agent(
            "claude", "explorer", "---\nmodel: opus\neffort: high\n---\nbody\n"
        )
        rc, data, _, err = self.spawn(model="haiku")
        self.assertEqual(0, rc, (data, err))
        _wait_exit(self.root, "Alpha")
        _, argv = _fake_harness_argv(self.state)
        pairs = _pairs(argv)
        # the harness argv carries the override, not the frontmatter model
        self.assertIn(["--model", "haiku"], pairs)
        self.assertNotIn(["--model", "opus"], pairs)
        self.assertIn(["--effort", "high"], pairs)

    def test_claude_effort_flag_overrides_frontmatter(self):
        self.make_agent(
            "claude", "explorer", "---\nmodel: opus\neffort: high\n---\nbody\n"
        )
        rc, data, _, err = self.spawn(effort="max")
        self.assertEqual(0, rc, (data, err))
        _wait_exit(self.root, "Alpha")
        _, argv = _fake_harness_argv(self.state)
        pairs = _pairs(argv)
        self.assertIn(["--effort", "max"], pairs)
        self.assertNotIn(["--effort", "high"], pairs)
        self.assertIn(["--model", "opus"], pairs)

    def test_missing_agent_file_refused(self):
        rc, data, _, err = self.spawn()
        self.assertEqual(2, rc, (data, err))
        self.assertFalse(data.get("ok"), data)
        msg = str(data.get("error", ""))
        self.assertIn("explorer", msg)  # the role
        self.assertIn(
            str(pathlib.Path(self.root) / "agents" / "claude"), msg
        )  # the path searched
        self.assertEqual(
            [], _tmux_log_calls(self.state)
        )  # refused before any tmux side effect

    def test_agent_def_without_model_refused(self):
        self.make_agent(
            "claude", "explorer", "---\nname: explorer\neffort: high\n---\nbody\n"
        )
        rc, data, _, err = self.spawn()
        self.assertEqual(2, rc, (data, err))
        self.assertFalse(data.get("ok"), data)
        self.assertIn("explorer", str(data.get("error", "")))
        self.assertIn("explorer.md", str(data.get("error", "")))
        self.assertEqual([], _tmux_log_calls(self.state))

    def test_explicit_model_without_effort_still_refused(self):
        rc, data, _, err = self.spawn(model="haiku")
        self.assertEqual(2, rc, (data, err))
        self.assertFalse(data.get("ok"), data)
        self.assertIn("--effort", str(data.get("error", "")))
        self.assertEqual([], _tmux_log_calls(self.state))

    def test_explicit_model_plus_effort_overrides_missing_definition(self):
        rc, data, _, err = self.spawn(model="haiku", effort="max")
        self.assertEqual(0, rc, (data, err))
        self.assertEqual("haiku", data.get("model"))
        recs = _wait_exit(self.root, "Alpha")
        _, argv = _fake_harness_argv(self.state)
        self.assertIn(["--model", "haiku"], _pairs(argv))
        self.assertIn(["--effort", "max"], _pairs(argv))
        self.assertEqual("fake-report-1\nfake-report-2\nexit 0", _texts(recs)[-1])


class SpawnOmpTests(Base):
    def spawn(self, model=None, thinking=None, name="Beta"):
        argv = [
            "spawn",
            "--run",
            "r1",
            "--harness",
            "omp",
            "--name",
            name,
            "--agent",
            "explorer",
            "--prompt-file",
            self.make_prompt("p", "colonize the pane"),
            "--agents-dir",
            os.path.join(self.root, "agents"),
        ]
        if model:
            argv += ["--model", model]
        if thinking:
            argv += ["--thinking", thinking]
        return _run(*argv, env=self.spawn_env(), cwd=self.root)

    def test_omp_argv_and_thinking_tier(self):
        self.make_agent(
            "omp",
            "explorer",
            '---\n# GENERATED line\nname: "explorer"\nthinkingLevel: medium\nmodel: ["@atlas-worker","@smol"]\n---\nexplorer body\n',
        )
        self.omp_config.write_text(
            "theme: x\nmodelRoles:\n  smol: openrouter/some-model:off\nother: 1\n"
        )
        rc, data, _, err = self.spawn()
        self.assertEqual(0, rc, (data, err))
        # @atlas-worker is not a configured role; @smol resolves to its CONCRETE selector
        self.assertEqual("openrouter/some-model:off", data.get("model"))
        self.assertEqual("medium", data.get("level"))
        _wait_exit(self.root, "Beta")
        base, hargv = _fake_harness_argv(self.state)
        self.assertEqual("omp", base)
        self.assertEqual(
            [
                "-p",
                "--mode",
                "json",
                "--model=openrouter/some-model:off",
                "--thinking=medium",
            ],
            hargv[:5],
        )
        # ephemeral session: with omp autoResume on, a worker in the lead's cwd otherwise resumes the lead's session
        self.assertEqual("--no-session", hargv[5])
        self.assertIn("You are the atlas:explorer worker.", hargv[-1])
        self.assertIn("explorer body", hargv[-1])
        self.assertTrue(hargv[-1].endswith("# Task\ncolonize the pane"))
        log = pathlib.Path(self.root) / ".atlas" / ".run" / "logs" / "Beta.log"
        first = log.read_text().removeprefix("$ ").split("\nfake-report-1")[0]
        self.assertEqual(
            ["omp", *hargv], shlex.split(first)
        )  # tier auditable from the worker log, not the board

    def test_omp_quoted_thinking_level_is_unquoted_in_argv_and_pane_tail(self):
        """gen-agents.ts writes `thinkingLevel: "medium"`; omp rejects a --thinking value that carries the quotes."""
        self.make_agent(
            "omp",
            "explorer",
            '---\nname: "explorer"\nthinkingLevel: "medium"\nmodel: ["@smol"]\n---\nexplorer body\n',
        )
        self.omp_config.write_text("modelRoles:\n  smol: openrouter/some-model:off\n")
        rc, data, _, err = self.spawn()
        self.assertEqual(0, rc, (data, err))
        self.assertEqual("medium", data.get("level"))
        pane = next(c for c in _tmux_log_calls(self.state) if "new-window" in c)
        tail = shlex.split(pane.split(" exec ", 1)[1])
        self.assertEqual("medium", tail[tail.index("--thinking") + 1])
        self.assertNotIn('"', pane.split("--thinking", 1)[1].split()[0])
        _wait_exit(self.root, "Beta")
        _, hargv = _fake_harness_argv(self.state)
        self.assertIn("--thinking=medium", hargv)
        self.assertFalse([a for a in hargv[:4] if '"' in a or "'" in a], hargv[:4])

    def _omp_ready(self):
        self.make_agent(
            "omp",
            "explorer",
            '---\nthinkingLevel: low\nmodel: ["@smol"]\n---\nexplorer body\n',
        )
        self.omp_config.write_text("modelRoles:\n  smol: openrouter/some-model:off\n")

    def test_omp_extension_pin_via_flag_adds_no_extensions_and_the_path(self):
        self._omp_ready()
        ext = os.path.join(self.root, "tree", "plugins", "atlas", "omp")
        argv = [
            "spawn",
            "--run",
            "r1",
            "--harness",
            "omp",
            "--name",
            "Beta",
            "--agent",
            "explorer",
            "--prompt-file",
            self.make_prompt("p", "go"),
            "--agents-dir",
            os.path.join(self.root, "agents"),
            "--omp-extension",
            ext,
        ]
        rc, data, _, err = _run(*argv, env=self.spawn_env(), cwd=self.root)
        self.assertEqual(0, rc, (data, err))
        _wait_exit(self.root, "Beta")
        _, hargv = _fake_harness_argv(self.state)
        self.assertEqual(
            [
                "-p",
                "--mode",
                "json",
                "--model=openrouter/some-model:off",
                "--thinking=low",
                "--no-extensions",
                f"--extension={ext}",
            ],
            hargv[:7],
        )
        self.assertIn(
            "You are the atlas:explorer worker.", hargv[-1]
        )  # the brief is still the last argument
        self.assertIn("--no-session", hargv)

    def test_omp_extension_pin_from_lead_env_reaches_the_pane_as_a_flag(self):
        # A tmux pane inherits the tmux SERVER env, so an env var set for the spawning client alone would be lost
        # unless spawn forwards it; the worker must still be pinned.
        self._omp_ready()
        ext = os.path.join(self.root, "tree", "plugins", "atlas", "omp")
        env = dict(self.spawn_env(), ATLAS_MUX_OMP_EXTENSION=ext)
        rc, data, _, err = _run(
            "spawn",
            "--run",
            "r1",
            "--harness",
            "omp",
            "--name",
            "Beta",
            "--agent",
            "explorer",
            "--prompt-file",
            self.make_prompt("p", "go"),
            "--agents-dir",
            os.path.join(self.root, "agents"),
            env=env,
            cwd=self.root,
        )
        self.assertEqual(0, rc, (data, err))
        pane = next(c for c in _tmux_log_calls(self.state) if "new-window" in c)
        self.assertIn("--omp-extension", pane)
        _wait_exit(self.root, "Beta")
        _, hargv = _fake_harness_argv(self.state)
        self.assertIn("--no-extensions", hargv)
        self.assertIn(f"--extension={ext}", hargv)

    def test_omp_without_a_pin_keeps_the_original_argv(self):
        self._omp_ready()
        env = {
            k: v for k, v in self.spawn_env().items() if k != "ATLAS_MUX_OMP_EXTENSION"
        }
        rc, data, _, err = _run(
            "spawn",
            "--run",
            "r1",
            "--harness",
            "omp",
            "--name",
            "Beta",
            "--agent",
            "explorer",
            "--prompt-file",
            self.make_prompt("p", "go"),
            "--agents-dir",
            os.path.join(self.root, "agents"),
            env=env,
            cwd=self.root,
        )
        self.assertEqual(0, rc, (data, err))
        _wait_exit(self.root, "Beta")
        _, hargv = _fake_harness_argv(self.state)
        self.assertNotIn("--no-extensions", hargv)
        self.assertFalse([a for a in hargv if a.startswith("--extension")])
        self.assertEqual(
            [
                "-p",
                "--mode",
                "json",
                "--model=openrouter/some-model:off",
                "--thinking=low",
            ],
            hargv[:5],
        )

    def test_claude_workers_ignore_the_omp_extension_pin(self):
        self.make_agent(
            "claude", "explorer", "---\nmodel: haiku\neffort: low\n---\nbody\n"
        )
        env = dict(self.spawn_env(), ATLAS_MUX_OMP_EXTENSION="/some/tree/omp")
        rc, data, _, err = _run(
            "spawn",
            "--run",
            "r1",
            "--harness",
            "claude",
            "--name",
            "Alpha",
            "--agent",
            "explorer",
            "--prompt-file",
            self.make_prompt("p", "go"),
            "--agents-dir",
            os.path.join(self.root, "agents"),
            env=env,
            cwd=self.root,
        )
        self.assertEqual(0, rc, (data, err))
        _wait_exit(self.root, "Alpha")
        _, cargv = _fake_harness_argv(self.state)
        self.assertNotIn("--no-extensions", cargv)
        self.assertFalse([a for a in cargv if "extension" in a])

    def test_lead_db_and_gate_switch_reach_the_worker_pane(self):
        # A tmux pane inherits the tmux SERVER env. Without forwarding, a lead that points ATLAS_DB at a project DB (or
        # turned ATLAS_GATE off) has its workers silently write to the default DB and run with the gate on.
        self._omp_ready()
        lead_db = os.path.join(self.root, "lead", "atlas.db")
        env = dict(
            self.spawn_env(),
            ATLAS_DB=lead_db,
            ATLAS_GATE="off",
            ATLAS_NOT_ALLOWLISTED="sentinel-value",
        )
        rc, data, _, err = _run(
            "spawn",
            "--run",
            "r1",
            "--harness",
            "omp",
            "--name",
            "Beta",
            "--agent",
            "explorer",
            "--prompt-file",
            self.make_prompt("p", "go"),
            "--agents-dir",
            os.path.join(self.root, "agents"),
            env=env,
            cwd=self.root,
        )
        self.assertEqual(0, rc, (data, err))
        pane = next(c for c in _tmux_log_calls(self.state) if "new-window" in c)
        self.assertIn(f"ATLAS_DB={lead_db}", pane)
        self.assertIn("ATLAS_GATE=off", pane)
        self.assertNotIn(
            "sentinel-value", pane
        )  # an allowlist, not a copy of the lead's environment
        self.assertNotIn("ATLAS_NOT_ALLOWLISTED", pane)

    def test_lead_kill_switches_and_omp_profile_reach_the_worker_pane(self):
        # ATLAS_MANDATES=off in the lead was lost in the pane: the worker came up with the recall gate armed.
        self._omp_ready()
        lead_agent_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, lead_agent_dir, ignore_errors=True)
        env = dict(
            self.spawn_env(),
            ATLAS_MANDATES="off",
            ATLAS_HOOK_BRIDGE="off",
            ATLAS_LEAN_SHELL="off",
            PI_CODING_AGENT_DIR=lead_agent_dir,
            ATLAS_TOOLKIT_LOAD="lead-value",
            ATLAS_WORKER_NAME="lead",
        )
        rc, data, _, err = _run(
            "spawn",
            "--run",
            "r1",
            "--harness",
            "omp",
            "--name",
            "Beta",
            "--agent",
            "explorer",
            "--prompt-file",
            self.make_prompt("p", "go"),
            "--agents-dir",
            os.path.join(self.root, "agents"),
            env=env,
            cwd=self.root,
        )
        self.assertEqual(0, rc, (data, err))
        pane = next(c for c in _tmux_log_calls(self.state) if "new-window" in c)
        for pair in (
            "ATLAS_MANDATES=off",
            "ATLAS_HOOK_BRIDGE=off",
            "ATLAS_LEAN_SHELL=off",
            "PI_CODING_AGENT_DIR=" + lead_agent_dir,
        ):
            self.assertIn(pair, pane)
        self.assertNotIn("ATLAS_TOOLKIT_LOAD", pane)  # bridge-pinned, never forwarded
        self.assertNotIn("lead-value", pane)

    def test_worker_pane_gets_no_forwarded_vars_when_the_lead_set_none(self):
        self._omp_ready()
        env = {
            k: v
            for k, v in self.spawn_env().items()
            if k not in ("ATLAS_DB", "ATLAS_GATE")
        }
        rc, data, _, err = _run(
            "spawn",
            "--run",
            "r1",
            "--harness",
            "omp",
            "--name",
            "Beta",
            "--agent",
            "explorer",
            "--prompt-file",
            self.make_prompt("p", "go"),
            "--agents-dir",
            os.path.join(self.root, "agents"),
            env=env,
            cwd=self.root,
        )
        self.assertEqual(0, rc, (data, err))
        pane = next(c for c in _tmux_log_calls(self.state) if "new-window" in c)
        self.assertNotIn("ATLAS_DB", pane)
        self.assertNotIn("ATLAS_GATE", pane)

    def test_omp_unresolvable_alias_refused(self):
        self.make_agent(
            "omp",
            "explorer",
            '---\nthinkingLevel: low\nmodel: ["@atlas-worker"]\n---\nbody\n',
        )
        rc, data, _, err = self.spawn()  # config has no atlas-worker role
        self.assertEqual(2, rc, (data, err))
        self.assertFalse(data.get("ok"), data)
        msg = str(data.get("error", ""))
        self.assertIn("explorer", msg)
        self.assertIn("atlas-worker", msg)
        self.assertEqual([], _tmux_log_calls(self.state))

    def test_omp_missing_definition_refused(self):
        rc, data, _, err = self.spawn()
        self.assertEqual(2, rc, (data, err))
        self.assertIn(
            str(pathlib.Path(self.root) / "agents" / "omp"), str(data.get("error", ""))
        )
        self.assertEqual([], _tmux_log_calls(self.state))

    def test_omp_explicit_alias_plus_thinking_resolves_concrete(self):
        self.omp_config.write_text("modelRoles:\n  smol: openrouter/some-model:off\n")
        rc, data, _, err = self.spawn(
            model="@smol", thinking="low"
        )  # no definition file at all
        self.assertEqual(0, rc, (data, err))
        _wait_exit(self.root, "Beta")
        _, hargv = _fake_harness_argv(self.state)
        self.assertEqual(
            [
                "-p",
                "--mode",
                "json",
                "--model=openrouter/some-model:off",
                "--thinking=low",
            ],
            hargv[:5],
        )

    def test_omp_explicit_concrete_model_plus_thinking_passes_through(self):
        rc, data, _, err = self.spawn(model="openai/gpt-x", thinking="high")
        self.assertEqual(0, rc, (data, err))
        _wait_exit(self.root, "Beta")
        _, hargv = _fake_harness_argv(self.state)
        self.assertEqual(
            ["-p", "--mode", "json", "--model=openai/gpt-x", "--thinking=high"],
            hargv[:5],
        )

    def test_omp_explicit_model_without_thinking_refused(self):
        self.omp_config.write_text("modelRoles:\n  smol: openrouter/some-model:off\n")
        rc, data, _, err = self.spawn(model="@smol")
        self.assertEqual(2, rc, (data, err))
        self.assertIn("--thinking", str(data.get("error", "")))

    def test_omp_explicit_unresolvable_alias_refused_even_with_thinking(self):
        rc, data, _, err = self.spawn(model="@nope", thinking="low")
        self.assertEqual(2, rc, (data, err))
        self.assertIn("@nope", str(data.get("error", "")))
        self.assertEqual([], _tmux_log_calls(self.state))

    def test_omp_rejects_effort_flag(self):
        rc, data, _, _ = _run(
            "spawn",
            "--run",
            "r1",
            "--harness",
            "omp",
            "--name",
            "Beta",
            "--agent",
            "explorer",
            "--prompt-file",
            self.make_prompt("p", "hi"),
            "--effort",
            "high",
            "--agents-dir",
            os.path.join(self.root, "agents"),
            env=self.spawn_env(),
            cwd=self.root,
        )
        self.assertNotIn("tmux ", "\n".join(_tmux_log_calls(self.state)))
        self.assertFalse(data.get("ok"), data)

    def test_spawn_rejects_thinking_for_claude(self):
        rc, data, _, _ = _run(
            "spawn",
            "--run",
            "r1",
            "--harness",
            "claude",
            "--name",
            "Alpha",
            "--agent",
            "explorer",
            "--prompt-file",
            self.make_prompt("p", "hi"),
            "--thinking",
            "medium",
            "--agents-dir",
            os.path.join(self.root, "agents"),
            env=self.spawn_env(),
            cwd=self.root,
        )
        self.assertFalse(data.get("ok"), data)


OMP_THINKING_LEVELS = {
    "off",
    "minimal",
    "low",
    "medium",
    "high",
    "xhigh",
    "max",
    "auto",
}
SHIPPED_OMP_AGENTS = sorted((SCRIPT.parent.parent / "omp" / "agents").glob("*.md"))


class SpawnCodexTests(Base):
    def spawn(self, **kw):
        argv = ["spawn", "--run", "r1", "--harness", "codex", "--name", "Cx", "--agent", "explorer",
                "--prompt-file", self.make_prompt("p", "colonize the pane"),
                "--agents-dir", os.path.join(self.root, "agents")]
        for k, v in kw.items():
            argv += [f"--{k}", v]
        return _run(*argv, env=self.spawn_env(), cwd=self.root)

    def test_codex_argv_and_log_first_line(self):
        self.make_agent("claude", "explorer", "---\nmodel: opus\neffort: high\n---\nexplorer body\n")
        rc, data, _, err = self.spawn(model="gpt-5", thinking="medium")
        self.assertEqual(0, rc, (data, err))
        _wait_exit(self.root, "Cx")
        base, argv = _fake_harness_argv(self.state)
        self.assertEqual("codex", base)
        self.assertEqual(
            ["exec", "--json", "--skip-git-repo-check", "-s", "workspace-write", "-C", self.root,
             "-m", "gpt-5", "-c", "model_reasoning_effort=medium"],
            argv[:11],
        )
        self.assertIn("explorer body", argv[-1])
        self.assertTrue(argv[-1].endswith("# Task\ncolonize the pane"))
        log = pathlib.Path(self.root) / ".atlas" / ".run" / "logs" / "Cx.log"
        self.assertTrue(log.read_text().startswith("$ codex exec --json"))

    def test_codex_sandbox_follows_tools_profile(self):
        import atlas_mux

        def sandbox(profile):
            argv = atlas_mux.harness_argv(
                "codex", "explorer", "task", None, None, "", "dontAsk",
                tools_profile=profile,
            )
            return argv[argv.index("-s") + 1]

        self.assertEqual("read-only", sandbox("read"))
        self.assertEqual("workspace-write", sandbox("edit"))
        self.assertEqual("workspace-write", sandbox("exec"))

    def test_codex_body_translates_claude_only_tool_vocabulary(self):
        import atlas_mux

        body = (
            'First ToolSearch("select:mcp__plugin_lean_ctx__ctx_read"). '
            "Then SendMessage the lead and update TodoWrite."
        )
        prompt = atlas_mux.harness_argv(
            "codex", "explorer", "task", None, None, body, "dontAsk",
            tools_profile="read",
        )[-1]
        for token in ("ToolSearch", "SendMessage", "TodoWrite", "mcp__plugin_"):
            self.assertNotIn(token, prompt)
        self.assertIn("collaboration.send_message", prompt)

    def test_codex_needs_no_model_and_rejects_effort(self):
        self.make_agent("claude", "explorer", "---\nmodel: opus\neffort: high\n---\nb\n")
        rc, data, _, err = self.spawn()
        self.assertEqual(0, rc, (data, err))
        _wait_exit(self.root, "Cx")
        _, argv = _fake_harness_argv(self.state)
        self.assertNotIn("-m", argv)
        self.assertIn("model_reasoning_effort=high", argv)  # claude effort in codex's range carries over
        rc, data, _, _ = self.spawn(effort="high")
        self.assertFalse(data.get("ok"), data)

    def test_feed_line_collects_codex_report_and_errors(self):
        import atlas_mux
        fx = pathlib.Path(__file__).parent / "fixtures" / "codex_stream.jsonl"
        lines = [t for raw in fx.read_text().splitlines() for t in atlas_mux._feed_line(raw)]
        self.assertEqual(["STATUS: DONE", "STEPS: 1/1", "DELIVERABLE: said hi"], lines)
        self.assertEqual(["401 Unauthorized"], atlas_mux._feed_line('{"type":"turn.failed","error":{"message":"401 Unauthorized"}}'))


class ShippedOmpAgentsThinkingTests(Base):
    """Every omp agent file we ship must yield a --thinking value omp accepts, via the real spawn path.
    atlas_launch has no --thinking builder of its own: interactive launches pass none, headless shells out to
    `atlas_mux spawn`, which is what the second test exercises."""

    def setUp(self):
        super().setUp()
        self.omp_config.write_text(
            "modelRoles:\n  smol: openrouter/some-model:off\n  default: openrouter/some-model:off\n"
        )

    def test_shipped_agents_exist(self):
        self.assertGreaterEqual(len(SHIPPED_OMP_AGENTS), 11)

    def test_every_shipped_agent_yields_valid_thinking_in_builder_argv_and_pane_tail(
        self,
    ):
        import unittest.mock as mock

        import atlas_mux

        for path in SHIPPED_OMP_AGENTS:
            role = path.stem
            with self.subTest(role=role):
                with mock.patch.dict(
                    os.environ, {"ATLAS_MUX_OMP_CONFIG": str(self.omp_config)}
                ):
                    model, level, body, err = atlas_mux._tier(
                        "omp", role, None, None, None
                    )
                self.assertIsNone(err, err)
                argv = atlas_mux.harness_argv(
                    "omp", role, "task", model, level, body, "acceptEdits"
                )
                values = [
                    a.split("=", 1)[1] for a in argv if a.startswith("--thinking=")
                ]
                self.assertEqual(1, len(values), argv[:4])
                self.assertIn(values[0], OMP_THINKING_LEVELS)
                self.assertFalse(set(values[0]) & set("\"'"), values[0])
                # the run-worker tail cmd_spawn puts in the pane carries the same level
                pane = atlas_mux.pane_command(
                    {"ATLAS_PROJECT_ROOT": "/r"},
                    ["run-worker", "--harness", "omp", "--thinking", level],
                )
                tail = shlex.split(pane)
                self.assertEqual(values[0], tail[tail.index("--thinking") + 1])

    def test_spawn_cli_emits_valid_level_for_every_shipped_agent(self):
        env = self.spawn_env()
        for i, path in enumerate(SHIPPED_OMP_AGENTS):
            role = path.stem
            with self.subTest(role=role):
                rc, data, _, err = _run(
                    "spawn", "--run", "r1", "--harness", "omp", "--name", f"W{i}",
                    "--agent", role,
                    "--prompt-file", self.make_prompt(f"p{i}", "x"),
                    env=env, cwd=self.root,
                )  # fmt: skip
                self.assertEqual(0, rc, (data, err))
                self.assertIn(data.get("level"), OMP_THINKING_LEVELS)
                pane = [c for c in _tmux_log_calls(self.state) if f"-n W{i} " in c][0]
                tail = shlex.split(pane.split(" exec ", 1)[1])
                value = tail[tail.index("--thinking") + 1]
                self.assertEqual(data["level"], value)
                self.assertFalse(set(value) & set("\"'"), value)
        for i in range(len(SHIPPED_OMP_AGENTS)):
            _wait_exit(self.root, f"W{i}")


class SpawnLifecycleTests(Base):
    def _spawn(self, name="Alpha", harness="claude"):
        self.make_agent(
            "claude", "explorer", "---\nmodel: opus\neffort: high\n---\nbody\n"
        )
        self.make_agent("omp", "explorer", '---\nmodel: ["@smol"]\n---\nbody\n')
        self.omp_config.write_text("modelRoles:\n  smol: openrouter/some-model:off\n")
        return _run(
            "spawn",
            "--run",
            "r1",
            "--harness",
            harness,
            "--name",
            name,
            "--agent",
            "explorer",
            "--prompt-file",
            self.make_prompt("p", "hi"),
            "--agents-dir",
            os.path.join(self.root, "agents"),
            env=self.spawn_env(),
            cwd=self.root,
        )

    def test_name_taken(self):
        rc, data, _, err = self._spawn()
        self.assertEqual(0, rc, (data, err))
        rc, data, _, err = self._spawn()
        self.assertNotEqual(0, rc, (data, err))
        self.assertIn("name_taken", str(data.get("error", "")))

    def test_spawn_reuses_existing_session(self):
        rc, data, _, err = self._spawn()
        self.assertEqual(0, rc, (data, err))
        calls_before = len(_tmux_log_calls(self.state))
        rc, data, _, err = self._spawn(name="Beta", harness="omp")
        self.assertEqual(0, rc, (data, err))
        calls_after = _tmux_log_calls(self.state)
        self.assertEqual(
            calls_before + 4, len(calls_after)
        )  # has-session, list-windows, new-window, set-option @atlas_worker
        self.assertNotIn("new-session", "\n".join(calls_after[calls_before:]))
        self.assertIn(
            "new-window -d -t atlas-r1 -n Beta", "\n".join(calls_after[calls_before:])
        )

    def test_parallel_spawns_create_the_session_once(self):
        """Audit F5: 8 parallel spawns raced has-session/new-session and 7 failed."""
        self.make_agent(
            "claude", "explorer", "---\nmodel: opus\neffort: high\n---\nbody\n"
        )
        prompt = self.make_prompt("p", "hi")
        procs = [
            subprocess.Popen(
                [
                    sys.executable,
                    str(SCRIPT),
                    "spawn",
                    "--run",
                    "r1",
                    "--harness",
                    "claude",
                    "--name",
                    f"P{i}",
                    "--agent",
                    "explorer",
                    "--prompt-file",
                    prompt,
                    "--agents-dir",
                    os.path.join(self.root, "agents"),
                ],
                env=self.spawn_env(),
                cwd=self.root,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for i in range(8)
        ]
        results = [(p.communicate()[0], p.returncode) for p in procs]
        self.assertEqual([0] * 8, [rc for _, rc in results], results)
        calls = "\n".join(_tmux_log_calls(self.state))
        self.assertEqual(1, calls.count("new-session"), calls)
        self.assertEqual(8, calls.count("new-window"), calls)
        for i in range(8):
            _wait_exit(self.root, f"P{i}")

    @unittest.skipUnless(shutil.which("tmux"), "tmux not installed")
    def test_parallel_spawns_on_a_real_tmux_server(self):
        real_tmux = shutil.which("tmux")
        assert real_tmux is not None
        sock = os.path.join(self.root, "t.sock")
        shim = pathlib.Path(self.bin_dir) / "tmux"
        shim.write_text(f'#!/bin/sh\nexec {real_tmux} -S {sock} -f /dev/null "$@"\n')
        shim.chmod(0o755)
        self.addCleanup(
            lambda: subprocess.run(
                [real_tmux, "-S", sock, "kill-server"], capture_output=True
            )
        )
        self.make_agent(
            "claude", "explorer", "---\nmodel: opus\neffort: high\n---\nbody\n"
        )
        prompt = self.make_prompt("p", "hi")
        env = self.spawn_env(extra={"ATLAS_MUX_WORKER_CMD": "sleep 5"})
        procs = [
            subprocess.Popen(
                [
                    sys.executable,
                    str(SCRIPT),
                    "spawn",
                    "--run",
                    "rr",
                    "--harness",
                    "claude",
                    "--name",
                    f"R{i}",
                    "--agent",
                    "explorer",
                    "--prompt-file",
                    prompt,
                    "--agents-dir",
                    os.path.join(self.root, "agents"),
                ],
                env=env,
                cwd=self.root,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for i in range(8)
        ]
        results = [(p.communicate()[0], p.returncode) for p in procs]
        self.assertEqual([0] * 8, [rc for _, rc in results], results)
        windows = subprocess.run(
            [
                real_tmux,
                "-S",
                sock,
                "list-windows",
                "-t",
                "atlas-rr",
                "-F",
                "#{window_name}",
            ],
            capture_output=True,
            text=True,
        ).stdout.split()
        self.assertEqual(
            sorted(["lead", *[f"R{i}" for i in range(8)]]), sorted(windows)
        )


class LogTmuxFailureTests(unittest.TestCase):
    def test_no_atlas_dir_created_outside_project(self):
        import atlas_mux

        res = subprocess.CompletedProcess([], 1, "", "boom")
        old = os.getcwd()
        env = {k: v for k, v in os.environ.items() if k != "ATLAS_PROJECT_ROOT"}
        with tempfile.TemporaryDirectory() as d:
            os.chdir(d)
            try:
                with mock.patch.dict(os.environ, env, clear=True):
                    atlas_mux._log_tmux_failure(("new-session",), res)
            finally:
                os.chdir(old)
            self.assertFalse(os.path.exists(os.path.join(d, ".atlas")))

    def test_bare_temp_root_atlas_is_not_a_project(self):
        import atlas_mux

        res = subprocess.CompletedProcess([], 1, "", "boom")
        env = {k: v for k, v in os.environ.items() if k != "ATLAS_PROJECT_ROOT"}
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / ".atlas" / ".run").mkdir(parents=True)
            sub = pathlib.Path(d) / "work"
            sub.mkdir()
            old = os.getcwd()
            os.chdir(sub)
            try:
                with mock.patch.dict(os.environ, env, clear=True), mock.patch(
                    "tempfile.gettempdir", return_value=os.path.realpath(d)
                ):
                    atlas_mux._log_tmux_failure(("new-session",), res)
            finally:
                os.chdir(old)
            self.assertFalse(
                (pathlib.Path(d) / ".atlas/.run/logs/atlas_mux.log").exists()
            )

    def test_subdir_logs_to_repo_root(self):
        import atlas_mux

        res = subprocess.CompletedProcess([], 1, "", "boom")
        old = os.getcwd()
        env = {k: v for k, v in os.environ.items() if k != "ATLAS_PROJECT_ROOT"}
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / ".atlas" / ".run").mkdir(parents=True)
            sub = pathlib.Path(d) / "plugins" / "atlas"
            sub.mkdir(parents=True)
            os.chdir(sub)
            try:
                with mock.patch.dict(os.environ, env, clear=True):
                    atlas_mux._log_tmux_failure(("new-session",), res)
            finally:
                os.chdir(old)
            self.assertTrue(
                (pathlib.Path(d) / ".atlas/.run/logs/atlas_mux.log").is_file()
            )
            self.assertFalse((sub / ".atlas").exists())

    def test_marketplace_plugin_cwd_ignores_stray_plugin_atlas(self):
        import atlas_mux

        res = subprocess.CompletedProcess([], 1, "", "boom")
        old = os.getcwd()
        env = {k: v for k, v in os.environ.items() if k != "ATLAS_PROJECT_ROOT"}
        with tempfile.TemporaryDirectory() as d:
            repo = pathlib.Path(d).resolve()
            (repo / ".git").mkdir()
            (repo / ".claude-plugin").mkdir()
            (repo / ".claude-plugin" / "marketplace.json").write_text("{}")
            (repo / ".atlas" / ".run").mkdir(parents=True)
            stray = repo / "plugins" / "atlas" / ".atlas" / ".run"
            stray.mkdir(parents=True)
            os.chdir(repo / "plugins" / "atlas")
            try:
                with mock.patch.dict(os.environ, env, clear=True):
                    atlas_mux._log_tmux_failure(("new-session",), res)
            finally:
                os.chdir(old)
            self.assertTrue((repo / ".atlas/.run/logs/atlas_mux.log").is_file())
            self.assertFalse((stray / "logs").exists())


class StatusKillTests(Base):
    def _spawn(self, name="Alpha"):
        self.make_agent(
            "claude", "explorer", "---\nmodel: opus\neffort: high\n---\nbody\n"
        )
        return _run(
            "spawn",
            "--run",
            "r1",
            "--harness",
            "claude",
            "--name",
            name,
            "--agent",
            "explorer",
            "--prompt-file",
            self.make_prompt("p", "hi"),
            "--agents-dir",
            os.path.join(self.root, "agents"),
            env=self.spawn_env(),
            cwd=self.root,
        )

    def test_status_lists_workers_and_board(self):
        rc, data, _, err = self._spawn("Alpha")
        self.assertEqual(0, rc, (data, err))
        _wait_exit(self.root, "Alpha")
        rc, data, _, err = _run(
            "status", "--run", "r1", env=self.spawn_env(), cwd=self.root
        )
        self.assertEqual(0, rc, (data, err))
        self.assertTrue(data.get("ok"), data)
        self.assertTrue(data.get("tmux"), data)
        workers = {w.get("name"): w for w in data.get("workers", [])}
        self.assertIn("Alpha", workers)
        self.assertEqual(0, workers["Alpha"].get("dead"))
        board = {b.get("name"): b for b in data.get("board", [])}
        self.assertEqual(0, board["Alpha"].get("exit"))

    def test_status_without_session(self):
        """A run that was spawned and has since ended reports ok with no session."""
        rc, data, _, err = self._spawn()
        self.assertEqual(0, rc, (data, err))
        _run("kill", "--run", "r1", env=self.spawn_env(), cwd=self.root)
        rc, data, _, err = _run(
            "status", "--run", "r1", env=self.spawn_env(), cwd=self.root
        )
        self.assertEqual(0, rc, (data, err))
        self.assertFalse(data.get("tmux"), data)
        self.assertIn("r1", data.get("session_name", "") + str(data.get("run", "")))

    def test_status_unknown_run_is_an_error(self):
        rc, data, _, err = _run(
            "status", "--run", "nosuch", env=self.spawn_env(), cwd=self.root
        )
        self.assertEqual(1, rc, (data, err))
        self.assertFalse(data["ok"], data)
        self.assertIn("unknown run", data["error"])

    def test_status_board_only_lists_this_runs_workers(self):
        rc, data, _, err = self._spawn()
        self.assertEqual(0, rc, (data, err))
        _wait_exit(self.root, "Alpha")  # the worker's board file is written asynchronously
        other = pathlib.Path(self.root, ".atlas/.run/board/Stranger.jsonl")
        other.parent.mkdir(parents=True, exist_ok=True)
        other.write_text(json.dumps({"text": "exit 0"}) + "\n")
        rc, data, _, err = _run("status", "--run", "r1", env=self.spawn_env(), cwd=self.root)
        self.assertEqual(0, rc, (data, err))
        names = [b["name"] for b in data["board"]]
        self.assertIn("Alpha", names)
        self.assertNotIn("Stranger", names)

    def test_kill_unknown_run_is_an_error(self):
        rc, data, _, err = _run(
            "kill", "--run", "nosuch", env=self.spawn_env(), cwd=self.root
        )
        self.assertEqual(1, rc, (data, err))
        self.assertFalse(data["ok"], data)
        self.assertIn("unknown run", data["error"])

    def test_kill_idempotent(self):
        rc, data, _, err = self._spawn()
        self.assertEqual(0, rc, (data, err))
        rc, data, _, err = _run(
            "kill", "--run", "r1", env=self.spawn_env(), cwd=self.root
        )
        self.assertEqual(0, rc, (data, err))
        self.assertTrue(data.get("killed"), data)
        rc, data, _, err = _run(
            "kill", "--run", "r1", env=self.spawn_env(), cwd=self.root
        )
        self.assertEqual(0, rc, (data, err))
        self.assertFalse(data.get("killed"), data)
        self.assertEqual(
            1, sum(1 for c in _tmux_log_calls(self.state) if "kill-session" in c)
        )
        rc, data, _, err = _run(
            "status", "--run", "r1", env=self.spawn_env(), cwd=self.root
        )
        self.assertEqual(0, rc, (data, err))
        self.assertFalse(data.get("tmux"), data)

    def test_kill_gives_every_running_worker_a_failed_exit_note(self):
        """A killed worker writes no exit of its own; kill must, or it reads as working forever."""
        self.make_agent(
            "claude", "explorer", "---\nmodel: opus\neffort: high\n---\nbody\n"
        )
        env = self.spawn_env(extra={"ATLAS_MUX_WORKER_CMD": "sleep 4"})
        for name in ("Alpha", "Beta"):
            rc, data, _, err = _run(
                "spawn",
                "--run",
                "r1",
                "--harness",
                "claude",
                "--name",
                name,
                "--agent",
                "explorer",
                "--prompt-file",
                self.make_prompt("p", "hi"),
                "--agents-dir",
                os.path.join(self.root, "agents"),
                env=env,
                cwd=self.root,
            )
            self.assertEqual(0, rc, (data, err))
        logs = pathlib.Path(self.root) / ".atlas" / ".run" / "logs"
        deadline = time.time() + 15
        while time.time() < deadline and not all(
            (logs / f"{n}.log").exists() for n in ("Alpha", "Beta")
        ):
            time.sleep(0.05)
        rc, data, _, err = _run("kill", "--run", "r1", env=env, cwd=self.root)
        self.assertTrue(data.get("killed"), (data, err))
        for name in ("Alpha", "Beta"):
            self.assertEqual(
                "exit 137 [failed: killed by atlas_mux kill]",
                _texts(_notes(self.root, name))[-1],
            )
        for name in (
            "Alpha",
            "Beta",
        ):  # the orphaned fake worker finishes on its own: let it
            _wait_exit(self.root, name)
            deadline = time.time() + 15
            while (
                time.time() < deadline
                and _texts(_notes(self.root, name))[-1] != "exit 0"
            ):
                time.sleep(0.05)


class RunWorkerTests(Base):
    def run_worker(self, *extra, env_mut=None, name="Zeta"):
        env = dict(self.env)
        env["ATLAS_PROJECT_ROOT"] = self.root
        env.update(env_mut or {})
        argv = [
            "run-worker",
            "--run",
            "r1",
            "--name",
            name,
            "--harness",
            "claude",
            "--agent",
            "explorer",
            "--prompt-file",
            self.make_prompt("p", "hello worker"),
            "--root",
            self.root,
            "--agents-dir",
            os.path.join(self.root, "agents"),
            *extra,
        ]
        p = subprocess.run(
            [sys.executable, str(SCRIPT), *argv],
            capture_output=True,
            text=True,
            env=env,
            timeout=120,
        )
        return p.returncode, p.stdout, p.stderr

    def test_command_override_streams_and_exits_with_worker_code(self):
        override = "printf 'alpha-report-1\\nalpha-report-2\\n'; exit 7"
        rc, out, err = self.run_worker("--command-override", override)
        self.assertEqual(7, rc, err)
        self.assertIn("alpha-report-1", out)
        self.assertIn("alpha-report-2", out)
        recs = _notes(self.root, "Zeta")
        self.assertEqual(
            ["alpha-report-1\nalpha-report-2\nexit 7 [failed: nonzero exit]"],
            _texts(recs),
        )

    RETRY_LINE = (
        "echo '{\"type\":\"system\",\"subtype\":\"api_retry\",\"attempt\":'$i',\"max_retries\":300,"
        "\"retry_delay_ms\":1,\"error_status\":null,\"error\":\"unknown\"}'"
    )
    LOCAL_ENV = {
        "ATLAS_PROVIDER_ACTIVE": "ollama",
        "ANTHROPIC_BASE_URL": "http://127.0.0.1:1",
        "ANTHROPIC_AUTH_TOKEN": "ollama",
        "ANTHROPIC_API_KEY": "",
        "ATLAS_OLLAMA_RETRY_LIMIT": "3",
    }

    def test_an_ollama_worker_whose_endpoint_dies_is_relaunched_once_on_claude(self):
        override = (
            'if [ -n "$ANTHROPIC_BASE_URL" ]; then i=1; while [ $i -le 5 ]; do '
            + self.RETRY_LINE
            + "; i=$((i+1)); done; exec sleep 60; "
            'else echo "relaunched base=[$ANTHROPIC_BASE_URL] active=[$ATLAS_PROVIDER_ACTIVE]"; fi'
        )
        t0 = time.time()
        rc, out, err = self.run_worker("--command-override", override, env_mut=self.LOCAL_ENV)
        self.assertEqual(0, rc, err)
        self.assertLess(time.time() - t0, 30)
        self.assertIn("relaunched base=[] active=[]", out)
        logs = pathlib.Path(self.root) / ".atlas/.run/logs"
        self.assertIn("api_retry", (logs / "Zeta.ollama.log").read_text())
        self.assertIn("provider failover: ollama down", (logs / "Zeta.ollama.log").read_text())
        texts = _texts(_notes(self.root, "Zeta"))
        self.assertEqual(texts[-1].splitlines()[-1], "exit 0")
        self.assertEqual(len([t for t in texts if "\nexit " in t or t.startswith("exit ")]), 1, "one report for both attempts")

    def test_an_ollama_worker_failing_for_another_reason_is_not_relaunched(self):
        override = "echo '{\"type\":\"result\",\"is_error\":true,\"api_error_status\":400}'; exit 7"
        rc, out, err = self.run_worker("--command-override", override, env_mut=self.LOCAL_ENV)
        self.assertEqual(7, rc, err)
        self.assertFalse((pathlib.Path(self.root) / ".atlas/.run/logs/Zeta.ollama.log").exists())

    def test_a_claude_worker_is_never_relaunched(self):
        override = "i=3; " + self.RETRY_LINE + "; exit 1"
        rc, out, err = self.run_worker("--command-override", override)
        self.assertEqual(1, rc, err)
        self.assertFalse((pathlib.Path(self.root) / ".atlas/.run/logs/Zeta.ollama.log").exists())

    def test_run_worker_records_its_harness_pid_on_the_member_entry(self):
        _atlas_todo().register_member(self.root, "Zeta")
        rc, _, err = self.run_worker("--command-override", "echo hi")
        self.assertEqual(0, rc, err)
        reg = json.loads(
            (pathlib.Path(self.root) / ".atlas/.run/channels.json").read_text()
        )
        entries = [
            m
            for c in reg["channels"].values()
            for m in c["members"]
            if m["name"] == "Zeta"
        ]
        self.assertTrue(entries)
        self.assertTrue(
            all(isinstance(m.get("pid"), int) and m["pid"] > 0 for m in entries)
        )

    def test_notes_are_atlas_todo_records_only(self):
        """Single writer: every board line is an atlas_todo.note record, nothing mux-shaped."""
        rc, _, err = self.run_worker("--command-override", "echo one")
        self.assertEqual(0, rc, err)
        lines = [
            r for r in _read_board(self.board_file("Zeta")) if r.get("kind") != "start"
        ]
        self.assertEqual(1, len(lines))  # one report note: output + exit 0
        for rec in lines:
            # atlas_todo.note records: base keys plus the channel stamp (channel work)
            self.assertEqual(
                {"ts", "seq", "owner", "to", "item", "text", "channel", "kind", "report_file"},
                set(rec),
            )
            self.assertEqual("Zeta", rec["owner"])
            self.assertEqual("lead", rec["to"])
        self.assertEqual("one\nexit 0", lines[-1]["text"])
        # the full final message is also saved whole, short or long, under board/reports
        self.assertEqual("one\nexit 0", pathlib.Path(lines[-1]["report_file"]).read_text())
        self.assertEqual("reports", pathlib.Path(lines[-1]["report_file"]).parent.name)

    def test_long_final_message_is_saved_whole_and_the_board_row_names_the_file(self):
        big = "STATUS: DONE\\n" + "x" * 20000 + "\\nEND-MARK"
        rc, _, err = self.run_worker("--command-override", f"printf '{big}\\n'")
        self.assertEqual(0, rc, err)
        row = [r for r in _read_board(self.board_file("Zeta")) if r.get("kind") == "report"][-1]
        self.assertIn("truncated", row["text"])
        self.assertIn(row["report_file"], row["text"])
        self.assertIn("END-MARK", pathlib.Path(row["report_file"]).read_text())
        self.assertNotIn("END-MARK", row["text"])

    def test_exit0_harness_failures_are_classified_failed(self):
        # omp -p exits 0 on these, so the output must decide
        cases = (
            ('Model "@smol" not found in any provider', "model not found"),
            ("HTTP 402 from upstream: payment required", "http 402"),
            ("Error: insufficient credit for this request", "credits exhausted"),
            ("Error: unauthorized: invalid api key", "auth rejected"),
        )
        for i, (output, reason) in enumerate(cases):
            name = f"Fail{i}"
            with self.subTest(reason=reason):
                rc, _, err = self.run_worker(
                    "--command-override",
                    f"echo {shlex.quote(output)}; exit 0",
                    name=name,
                )
                self.assertEqual(1, rc, err)
                recs = _notes(self.root, name)
                self.assertEqual(
                    f"exit 1 [failed: {reason}]", _texts(recs)[-1].splitlines()[-1]
                )
                self.assertIn(
                    output, _texts(recs)[-1]
                )  # the evidence line is in the report

    def test_report_citing_http_codes_is_not_a_failure(self):
        rc, _, err = self.run_worker(
            "--command-override",
            "echo 'STATUS: DONE'; echo 'EVIDENCE: atlas_mux.py:402 returns 401'; echo 'NEXT: none'",
        )
        self.assertEqual(0, rc, err)
        self.assertEqual(
            "STATUS: DONE\nEVIDENCE: atlas_mux.py:402 returns 401\nNEXT: none\nexit 0",
            _texts(_notes(self.root, "Zeta"))[-1],
        )

    def test_stderr_is_captured_for_classification(self):
        rc, _, err = self.run_worker(
            "--command-override", "echo 'Model \"x\" not found' >&2; exit 0"
        )
        self.assertEqual(1, rc, err)
        self.assertEqual(
            "exit 1 [failed: model not found]",
            _texts(_notes(self.root, "Zeta"))[-1].splitlines()[-1],
        )

    def test_mcp_connection_warnings_do_not_fail_a_successful_run(self):
        """Observed in the real omp run: unrelated MCP-server warnings carry 401/404/auth
        text on stderr, but the worker answered and exited 0."""
        noise = (
            'Warning: MCP server "context7" failed to connect: HTTP 401: Authentication required; its tools are unavailable for this run.',
            'Warning: MCP server "magic" failed to connect: MCP error -32001: Not authenticated - your API key is missing; its tools are unavailable for this run.',
            'Warning: MCP server "fiddler" failed to connect: HTTP 402: x; its tools are unavailable for this run.',
        )
        script = (
            "".join(f"echo {shlex.quote(line)} >&2; " for line in noise) + "echo READY"
        )
        rc, _, err = self.run_worker("--command-override", script)
        self.assertEqual(0, rc, err)
        texts = _texts(_notes(self.root, "Zeta"))
        self.assertEqual(["READY\nexit 0"], texts)  # MCP warnings are noise, not report
        log = pathlib.Path(self.root) / ".atlas" / ".run" / "logs" / "Zeta.log"
        self.assertTrue(
            all(line in log.read_text() for line in noise)
        )  # still in the log

    def test_clean_run_is_not_flagged(self):
        rc, _, err = self.run_worker(
            "--command-override", "echo READY; echo 'port 14020 ok'"
        )
        self.assertEqual(0, rc, err)
        self.assertEqual(
            "READY\nport 14020 ok\nexit 0", _texts(_notes(self.root, "Zeta"))[-1]
        )

    def test_missing_harness_binary_is_a_failed_exit_note(self):
        self.make_agent("claude", "explorer", "---\nmodel: opus\n---\nbody\n")
        # real harness path (no override) with `claude` absent from PATH -> OSError in Popen
        rc, _, err = self.run_worker(env_mut={"PATH": "/nonexistent"})
        self.assertEqual(127, rc, err)
        texts = _texts(_notes(self.root, "Zeta"))
        self.assertEqual(1, len(texts), texts)
        self.assertTrue(texts[0].startswith("spawn failed:"), texts)
        self.assertTrue(texts[0].endswith("exit 127 [failed: spawn error]"), texts)

    def test_run_worker_pins_contract_env(self):
        rc, out, err = self.run_worker(
            "--command-override",
            'printf "%s|%s\\n" "$ATLAS_WORKER_NAME" "$ATLAS_PROJECT_ROOT"',
        )
        self.assertEqual(0, rc, err)
        self.assertIn(f"Zeta|{self.root}", _texts(_notes(self.root, "Zeta"))[0])

    def test_sigterm_and_sighup_leave_a_failed_exit_note(self):
        """tmux kill-window sends SIGHUP; without a handler the worker died silently and its
        board never showed an exit (audit F4: 1/3 killed agents reached a terminal state)."""
        import signal as _signal

        for sig, num in ((_signal.SIGTERM, 15), (_signal.SIGHUP, 1)):
            name = f"Sig{num}"
            env = dict(self.env, ATLAS_PROJECT_ROOT=self.root)
            p = subprocess.Popen(
                [
                    sys.executable,
                    str(SCRIPT),
                    "run-worker",
                    "--run",
                    "r1",
                    "--name",
                    name,
                    "--harness",
                    "claude",
                    "--agent",
                    "explorer",
                    "--prompt-file",
                    self.make_prompt("p", "hello"),
                    "--root",
                    self.root,
                    "--command-override",
                    "echo up; sleep 30",
                ],
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            logf = pathlib.Path(self.root) / ".atlas" / ".run" / "logs" / f"{name}.log"
            deadline = time.time() + 15
            while time.time() < deadline and not (
                logf.exists() and "up" in logf.read_text().splitlines()
            ):
                time.sleep(0.05)
            p.send_signal(sig)
            rc = p.wait(timeout=15)
            self.assertEqual(128 + num, rc)
            self.assertEqual(
                f"exit {128 + num} [failed: killed by signal {num}]",
                _texts(_notes(self.root, name))[-1].splitlines()[-1],
            )


class OverrideEnvForwardingTests(Base):
    def test_worker_cmd_env_is_forwarded_as_flag(self):
        """tmux panes inherit the server env, so spawn must forward the override."""
        self.make_agent("claude", "explorer", "---\nmodel: opus\n---\n")
        rc, data, _, err = _run(
            "spawn",
            "--run",
            "r1",
            "--harness",
            "claude",
            "--name",
            "Stub",
            "--agent",
            "explorer",
            "--prompt-file",
            self.make_prompt("p", "hi"),
            "--agents-dir",
            os.path.join(self.root, "agents"),
            env=self.spawn_env(extra={"ATLAS_MUX_WORKER_CMD": "echo stubbed"}),
            cwd=self.root,
        )
        self.assertEqual(0, rc, (data, err))
        self.assertIn(
            "--command-override 'echo stubbed'", "\n".join(_tmux_log_calls(self.state))
        )
        recs = _wait_exit(self.root, "Stub")
        self.assertEqual(["stubbed\nexit 0"], _texts(recs))


class NotesInteropTests(Base):
    def test_mux_lines_coexist_with_atlas_todo_notes(self):
        rc = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "run-worker",
                "--run",
                "r1",
                "--name",
                "Alpha",
                "--harness",
                "claude",
                "--agent",
                "explorer",
                "--prompt-file",
                self.make_prompt("p", "hi"),
                "--root",
                self.root,
                "--agents-dir",
                os.path.join(self.root, "agents"),
                "--command-override",
                "echo raw-worker-stream",
            ],
            capture_output=True,
            text=True,
            env={**self.env, "ATLAS_PROJECT_ROOT": self.root},
            timeout=120,
        ).returncode
        self.assertEqual(0, rc)
        todo = SCRIPT.parent / "atlas_todo.py"
        p = subprocess.run(
            [
                sys.executable,
                str(todo),
                "note",
                "--owner",
                "Alpha",
                "--to",
                "all",
                "--root",
                self.root,
                "alpha done, note to lead",
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(0, p.returncode, p.stderr + p.stdout)
        # --to all: only broadcast notes, never the lead-addressed worker stream
        texts = _texts(_notes(self.root, to="all"))
        self.assertIn("alpha done, note to lead", texts)
        self.assertNotIn("raw-worker-stream", texts)
        # --to lead (CLI, as the lead runs it): stream + argv + exit + the broadcast note
        p = subprocess.run(
            [sys.executable, str(todo), "notes", "--to", "lead", "--root", self.root],
            capture_output=True,
            text=True,
            timeout=60,
        )
        texts = [
            n.get("text")
            for n in json.loads(p.stdout).get("notes", [])
            if n.get("kind") != "start"
        ]
        self.assertIn("raw-worker-stream\nexit 0", texts)
        self.assertIn("alpha done, note to lead", texts)
        self.assertEqual(2, len(texts))


class HerdrTransportTests(Base):
    """Opt-in herdr transport (ATLAS_COLONY_TRANSPORT=herdr): workers are panes created over the herdr socket.
    The fake tmux on PATH logs any call, and every test asserts it stayed silent."""

    def setUp(self):
        super().setUp()
        import test_atlas_herdr as th

        self.handler = th.PaneHandler()
        self.fake = th.FakeHerdr(self.handler)
        self.addCleanup(self.fake.close)
        self.env["ATLAS_COLONY_TRANSPORT"] = (
            "herdr"  # herdr is opt-in; tmux is the default
        )
        self.env["HERDR_SOCKET_PATH"] = self.fake.path
        self.env["ATLAS_SEAT_BACKEND"] = "herdr"

    def pane_texts(self):
        return [p["text"] for m, p in self.fake.calls if m == "pane.send_input"]

    def spawn(self, name="Alpha", extra=None, env_extra=None):
        prompt = self.make_prompt("p-" + name, "do the thing")
        return _run(
            "spawn", "--run", "r1", "--name", name, "--harness", "omp",
            "--agent", "implementer", "--prompt-file", prompt, "--model", "x/y",
            "--thinking", "low", "--root", self.root, *(extra or []),
            env=self.spawn_env(extra=env_extra),
        )  # fmt: skip

    def test_spawn_creates_a_pane_whose_command_pins_the_board_contract(self):
        rc, data, _, err = self.spawn(env_extra={"ATLAS_DB": "/lead/db"})
        self.assertEqual(0, rc, (data, err))
        self.assertTrue(data["ok"], data)
        self.assertEqual(data["session"], "atlas-r1")
        self.assertEqual(
            [], _tmux_log_calls(self.state)
        )  # no tmux call on the default path
        words = shlex.split(self.pane_texts()[0])
        self.assertEqual(words[:2], ["exec", "env"])
        self.assertIn("ATLAS_WORKER_NAME=Alpha", words)
        self.assertIn(f"ATLAS_PROJECT_ROOT={self.root}", words)
        self.assertIn("ATLAS_DB=/lead/db", words)  # FORWARDED_ENV
        i = words.index("run-worker")
        self.assertEqual(words[i + 1 : i + 3], ["--run", "r1"])
        self.assertIn("--thinking", words)  # tier travels to the worker
        ws = next(p for m, p in self.fake.calls if m == "workspace.create")
        self.assertEqual(ws["label"], "atlas-r1")
        self.assertEqual(ws["env"]["ATLAS_WORKER_NAME"], "Alpha")

    def test_spawn_records_the_created_pane_id_on_the_member_entry(self):
        rc, data, _, err = self.spawn()
        self.assertEqual(0, rc, (data, err))
        reg = json.loads(
            (pathlib.Path(self.root) / ".atlas/.run/channels.json").read_text()
        )
        pane_ids = [
            m.get("pane_id")
            for c in reg["channels"].values()
            for m in c["members"]
            if m["name"] == "Alpha"
        ]
        self.assertTrue(pane_ids and all(isinstance(p, str) and p for p in pane_ids))

    def test_tier_enforcement_refuses_before_any_pane(self):
        prompt = self.make_prompt("p", "x")
        rc, data, _, _ = _run(
            "spawn", "--run", "r1", "--name", "Alpha", "--harness", "omp",
            "--agent", "ghost", "--prompt-file", prompt, "--root", self.root,
            env=self.spawn_env(),
        )  # fmt: skip
        self.assertEqual(rc, 2)
        self.assertIn("tier enforcement", data["error"])
        self.assertEqual([], [m for m, _ in self.fake.calls if m.endswith(".create")])
        self.assertEqual([], _tmux_log_calls(self.state))

    def test_name_taken_and_status_and_kill_round_trip(self):
        self.assertEqual(0, self.spawn()[0])
        rc, data, _, _ = self.spawn()
        self.assertEqual(rc, 1)
        self.assertIn("name_taken", data["error"])
        rc, st, _, _ = _run(
            "status", "--run", "r1", "--root", self.root, env=self.spawn_env()
        )
        self.assertEqual(
            (st["transport"], [w["name"] for w in st["workers"]]), ("herdr", ["Alpha"])
        )
        self.assertFalse(st["tmux"])
        rc, k, _, _ = _run(
            "kill", "--run", "r1", "--root", self.root, env=self.spawn_env()
        )
        self.assertEqual((rc, k["killed"], k["transport"]), (0, True, "herdr"))
        # a killed worker never writes its own exit: kill posts one so it does not read as working forever
        self.assertIn(
            "exit 137 [failed: killed by atlas_mux kill]",
            _texts(_notes(self.root, "Alpha")),
        )
        self.assertEqual([], _tmux_log_calls(self.state))
        rc, st, _, _ = _run(
            "status", "--run", "r1", "--root", self.root, env=self.spawn_env()
        )
        self.assertEqual(st["workers"], [])
        rc, k2, _, _ = _run(
            "kill", "--run", "r1", "--root", self.root, env=self.spawn_env()
        )
        self.assertEqual((rc, k2["killed"]), (0, False))  # idempotent

    def test_herdr_not_running_falls_back_to_tmux(self):
        env = self.spawn_env(
            extra={
                "HERDR_SOCKET_PATH": "/nonexistent/h.sock",
                "ATLAS_SEAT_BACKEND": "herdr",
            }
        )
        env.pop(
            "ATLAS_COLONY_TRANSPORT"
        )  # omp always runs as panes
        prompt = self.make_prompt("p", "x")
        rc, data, _, err = _run(
            "spawn", "--run", "r1", "--name", "Alpha", "--harness", "omp",
            "--agent", "implementer", "--prompt-file", prompt, "--model", "x/y",
            "--thinking", "low", "--root", self.root, env=env,
        )  # fmt: skip
        self.assertEqual(0, rc, (data, err))
        self.assertIn("new-window", "\n".join(_tmux_log_calls(self.state)))

    def test_run_worker_protocol_is_transport_independent(self):
        """The pane command is the same run-worker invocation: argv note, output lines, then `exit <code>`."""
        self.assertEqual(0, self.spawn(extra=["--command-override", "echo hi"])[0])
        argv = shlex.split(self.pane_texts()[0])
        i = argv.index("run-worker")
        env = dict(self.env, ATLAS_PROJECT_ROOT=self.root)
        out = subprocess.run(
            [sys.executable, str(SCRIPT), *argv[i:]],
            capture_output=True,
            text=True,
            env=env,
            cwd=self.root,
        )
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        texts = _texts(_wait_exit(self.root, "Alpha"))
        self.assertEqual(texts[-1], "hi\nexit 0")


class ClaudeBgTests(Base):
    """claude-bg transport (the fallback when tmux is missing): `claude --bg` runs the harness as a
    supervised background agent, status reads `claude agents --json`, kill is `claude stop`. The
    fake claude on PATH answers all three from the fake-state dir."""

    def bg_env(self, extra=None):
        env = self.spawn_env(extra=extra)
        env["ATLAS_COLONY_TRANSPORT"] = "claude-bg"  # opt-in: the default is tmux whenever it is installed
        # herdr must look down regardless of a real server on this host
        env["HERDR_SOCKET_PATH"] = os.path.join(self.state, "no-herdr.sock")
        return env

    def set_agents(self, rows):
        (pathlib.Path(self.state) / "agents.json").write_text(json.dumps(rows))

    def spawn(self, name="Alpha", env_extra=None, extra_args=()):
        self.make_agent(
            "claude",
            "explorer",
            "---\nname: explorer\nmodel: opus\neffort: high\n---\nbody\n",
        )
        return _run(
            "spawn",
            "--run",
            "r1",
            "--harness",
            "claude",
            "--name",
            name,
            "--agent",
            "explorer",
            *extra_args,
            "--prompt-file",
            self.make_prompt("p", "colonize the pane"),
            "--agents-dir",
            os.path.join(self.root, "agents"),
            env=self.bg_env(env_extra),
            cwd=self.root,
        )

    def test_forced_transport_is_claude_bg(self):
        rc, data, _, err = _run(
            "status", "--run", "zz", env=self.bg_env(), cwd=self.root
        )
        self.assertEqual(0, rc, (data, err))
        self.assertEqual("claude-bg", data.get("transport"), data)
        self.assertFalse(data.get("tmux"), data)

    def test_spawn_runs_claude_bg_with_agent_tier_and_report_brief(self):
        rc, data, _, err = self.spawn()
        self.assertEqual(0, rc, (data, err))
        self.assertTrue(data.get("ok"), data)
        self.assertEqual("claude-bg", data.get("transport"), data)
        self.assertEqual("fakebg42", data.get("agent_id"), data)
        base, argv = _fake_harness_argv(self.state)
        self.assertEqual("claude", base)
        self.assertEqual(
            [
                "--bg",
                "--name",
                "Alpha",
                "--agent",
                "atlas:explorer",
                "--settings",
                _bg_settings_json(),
                "--model",
                "opus",
                "--effort",
                "high",
                "--permission-mode",
                "dontAsk",
            ],
            argv[:-1],
        )
        brief = argv[-1]
        self.assertIn("colonize the pane", brief)  # the task prompt travels verbatim
        # no run-worker wrapper watches a claude-bg agent, so the brief itself carries the
        # board report contract (same C2 shape: one report note, then the exit line)
        self.assertIn("# Atlas worker report contract", brief)
        self.assertIn("--kind report", brief)
        self.assertIn("--owner Alpha", brief)
        self.assertIn("exit 0", brief)
        self.assertIn("exit 1 [failed:", brief)
        reg = json.loads(
            (pathlib.Path(self.root) / ".atlas/.run/channels.json").read_text()
        )
        pane_ids = [
            m.get("pane_id")
            for c in reg["channels"].values()
            for m in c["members"]
            if m["name"] == "Alpha"
        ]
        self.assertEqual(
            ["fakebg42"], pane_ids
        )  # the claude session id is the member handle

    def test_spawn_failure_refuses_and_reports(self):
        rc, data, _, err = self.spawn(env_extra={"FAKE_BG_EXIT": "1"})
        self.assertEqual(1, rc, (data, err))
        self.assertFalse(data.get("ok"), data)
        self.assertTrue(str(data.get("error", "")), data)

    def test_bg_brief_native_wake_paragraph_is_env_gated(self):
        """The SendMessage native wake is brief text ONLY when the lead exported
        ATLAS_LEAD_AGENT: unset must reproduce the pre-wake brief (the board note stays the
        transport of record; SendMessage is a best-effort extra)."""
        import atlas_mux

        args = ("colonize the pane", self.root, "Alpha", "chan", "lead")
        had = os.environ.pop("ATLAS_LEAD_AGENT", None)
        try:
            bare = atlas_mux._bg_brief(*args)
            self.assertNotIn("SendMessage", bare)
            self.assertNotIn("ATLAS_LEAD_AGENT", bare)
            self.assertTrue(bare.endswith("Post that one report note when you finish; a short progress note at a milestone is welcome."))
            os.environ["ATLAS_LEAD_AGENT"] = "lead-01a122"
            woke = atlas_mux._bg_brief(*args)
        finally:
            os.environ.pop("ATLAS_LEAD_AGENT", None)
            if had is not None:
                os.environ["ATLAS_LEAD_AGENT"] = had
        self.assertIn(
            "If the env var ATLAS_LEAD_AGENT is set to your lead's session name and "
            "ListAgents shows it, send the same report text via SendMessage (to: that name) "
            "immediately after posting the note. If a send fails, skip it: the board note is the record. Skip entirely when "
            "unset or not listed.",
            woke,
        )
        # the wake rides after the note command, before the close of the report contract
        self.assertLess(woke.index("--kind report"), woke.index("SendMessage"))
        self.assertLess(woke.index("SendMessage"), woke.index("Post that one report note"))

    def test_spawn_claude_bg_forwards_lead_agent_env(self):
        """Lead-exported ATLAS_LEAD_AGENT reaches the claude-bg worker env (FORWARDED_ENV)
        and flips the brief's native-wake paragraph; an unset spawn carries neither."""
        rc, data, _, err = self.spawn(env_extra={"ATLAS_LEAD_AGENT": "lead-01a122"})
        self.assertEqual(0, rc, (data, err))
        self.assertTrue(data.get("ok"), data)
        _, argv = _fake_harness_argv(self.state)
        self.assertIn("SendMessage", argv[-1])
        log = pathlib.Path(self.state, "log").read_text(encoding="utf-8")
        self.assertIn("env: ATLAS_LEAD_AGENT=[lead-01a122]", log)

        unset_env = self.bg_env()
        unset_env.pop("ATLAS_LEAD_AGENT", None)
        rc2, data2, _, err2 = _run(
            "spawn",
            "--run",
            "r1",
            "--harness",
            "claude",
            "--name",
            "Beta",
            "--agent",
            "explorer",
            "--prompt-file",
            self.make_prompt("p2", "beta prompt"),
            "--agents-dir",
            os.path.join(self.root, "agents"),
            env=unset_env,
            cwd=self.root,
        )
        self.assertEqual(0, rc2, (data2, err2))
        self.assertTrue(data2.get("ok"), data2)
        _, argv2 = _fake_harness_argv(self.state)
        self.assertNotIn("SendMessage", argv2[-1])
        log2 = pathlib.Path(self.state, "log").read_text(encoding="utf-8")
        self.assertIn("env: ATLAS_LEAD_AGENT=[]", log2)

    def test_spawn_claude_bg_settings_cross_session_inbound(self):
        """claude --bg spawns with --settings {"crossSessionInbound":"accept", ...} (plus the
        two allow rules) so a worker's channel-bound messages are never parked on a
        permission-class mismatch and its mandatory brief actions never prompt (claude-bg only)."""
        rc, data, _, err = self.spawn()
        self.assertEqual(0, rc, (data, err))
        self.assertTrue(data.get("ok"), data)
        _, argv = _fake_harness_argv(self.state)
        self.assertIn(["--settings", _bg_settings_json()], _pairs(argv), argv)

    def _bg_allow(self, *extra_args):
        rc, data, _, err = self.spawn(extra_args=extra_args)
        self.assertEqual(0, rc, (data, err))
        _, argv = _fake_harness_argv(self.state)
        return json.loads(dict(_pairs(argv))["--settings"])["permissions"]["allow"]

    def test_spawn_claude_bg_settings_carry_tools_profile_allow_rules(self):
        """A claude-bg worker gets the same tools_profile-scoped allow rules as a pane worker
        (worker_allow), so dontAsk does not auto-deny its verification commands."""
        import atlas_mux

        base = ["Bash(python3 *atlas_todo.py*)", "mcp__claude_mem_mcp_search"]
        note_rule = f"Bash(python3 {atlas_mux._todo_script()} note *)"
        notes_rule = f"Bash(python3 {atlas_mux._todo_script()} notes --to *)"
        allow = self._bg_allow("--tools-profile", "exec")
        for rule in base + ["Bash(pytest *)", "Read", "mcp__lean-ctx__*"]:
            self.assertIn(rule, allow)
        self.assertNotIn("Edit", allow)
        # no profile: MCP navigation list plus the two base rules, nothing that runs commands
        allow = self._bg_allow()
        for rule in base + ["mcp__lean-ctx__*"]:
            self.assertIn(rule, allow)
        self.assertFalse([r for r in allow if r.startswith("Bash(") and r not in base + [note_rule, notes_rule, f"Bash(python3 {atlas_mux._todo_script()} report *)"]], allow)
        self.assertNotIn("Read", allow)
        # the navigation list names only installed servers: no symbol-tool rules for an uninstalled MCP server
        self.assertFalse([r for r in allow if "symbol" in r.lower()], allow)

    def test_spawn_claude_bg_is_unattended_safe_by_default(self):
        """Unattended bg workers must not hang on permission prompts: with no caller
        --permission-mode the spawn defaults to dontAsk (auto-deny, allow rules still run),
        --settings parses with the brief's allow rules, and an explicit --permission-mode
        still passes through."""
        rc, data, _, err = self.spawn()
        self.assertEqual(0, rc, (data, err))
        _, argv = _fake_harness_argv(self.state)
        self.assertIn(["--permission-mode", "dontAsk"], _pairs(argv), argv)
        parsed = json.loads(dict(_pairs(argv))["--settings"])
        self.assertEqual("accept", parsed["crossSessionInbound"])
        self.assertEqual(
            json.loads(_bg_settings_json())["permissions"]["allow"],
            parsed["permissions"]["allow"],
        )
        # caller passthrough: an explicit --permission-mode wins over the dontAsk default
        rc2, data2, _, err2 = _run(
            "spawn",
            "--run",
            "r1",
            "--harness",
            "claude",
            "--name",
            "Beta",
            "--agent",
            "explorer",
            "--permission-mode",
            "acceptEdits",
            "--prompt-file",
            self.make_prompt("p2", "beta prompt"),
            "--agents-dir",
            os.path.join(self.root, "agents"),
            env=self.bg_env(),
            cwd=self.root,
        )
        self.assertEqual(0, rc2, (data2, err2))
        _, argv2 = _fake_harness_argv(self.state)
        self.assertIn(["--permission-mode", "acceptEdits"], _pairs(argv2), argv2)
        self.assertNotIn("dontAsk", argv2)

    def test_spawn_claude_bg_worker_env_carries_channel_pins(self):
        """The bg worker env carries ATLAS_WORKER_NAME (pinned by the mux) plus the lead's
        ATLAS_LEAD_NAME/ATLAS_CHANNEL (FORWARDED_ENV) so the headless-worker dispatch
        exemption and the note routing hold."""
        rc, data, _, err = self.spawn(
            env_extra={
                "ATLAS_LEAD_NAME": "lead-01a122",
                "ATLAS_CHANNEL": "tech-tools@main/pair",
            }
        )
        self.assertEqual(0, rc, (data, err))
        self.assertTrue(data.get("ok"), data)
        log = pathlib.Path(self.state, "log").read_text(encoding="utf-8")
        self.assertIn(
            "env: ATLAS_LEAD_AGENT=[] ATLAS_WORKER_NAME=[Alpha] "
            "ATLAS_LEAD_NAME=[lead-01a122] ATLAS_CHANNEL=[tech-tools@main/pair]",
            log,
            log,
        )

    def test_bg_brief_task_mirror_paragraph_is_env_gated(self):
        """The TaskCreate board-mirror paragraph is brief text ONLY when the lead exported
        ATLAS_TASKS_MIRROR truthy: unset/off must reproduce the pre-mirror brief (the atlas
        board stays the source of truth; TaskCreate is a best-effort native mirror)."""
        import atlas_mux

        args = ("colonize the pane", self.root, "Alpha", "chan", "lead")
        had = os.environ.pop("ATLAS_TASKS_MIRROR", None)
        try:
            bare = atlas_mux._bg_brief(*args)
            self.assertNotIn("TaskCreate", bare)
            self.assertNotIn("ATLAS_TASKS_MIRROR", bare)
            self.assertTrue(bare.endswith("Post that one report note when you finish; a short progress note at a milestone is welcome."))
            for on in ("1", "true", "ON"):
                os.environ["ATLAS_TASKS_MIRROR"] = on
                mirrored = atlas_mux._bg_brief(*args)
                self.assertIn(
                    "If a TaskCreate tool is available to you, mirror the board item you "
                    'claim: TaskCreate with subject "[<phase>] <content>" at claim time and '
                    "mark it completed when you post your completion. The atlas board remains "
                    "the source of truth.",
                    mirrored,
                )
                # the mirror rides after the note command, before the close of the contract
                self.assertLess(
                    mirrored.index("--kind report"),
                    mirrored.index('TaskCreate with subject "[<phase>]'),
                )
                self.assertLess(
                    mirrored.index('TaskCreate with subject "[<phase>]'),
                    mirrored.index("Post that one report note"),
                )
            for off in ("0", "false", "OFF", ""):
                os.environ["ATLAS_TASKS_MIRROR"] = off
                self.assertNotIn("TaskCreate", atlas_mux._bg_brief(*args))
        finally:
            os.environ.pop("ATLAS_TASKS_MIRROR", None)
            if had is not None:
                os.environ["ATLAS_TASKS_MIRROR"] = had

    def test_spawn_claude_bg_forwards_tasks_mirror_env(self):
        """Lead-exported ATLAS_TASKS_MIRROR reaches the claude-bg worker env (FORWARDED_ENV)
        and flips the brief's task-mirror paragraph; an unset spawn carries neither."""
        rc, data, _, err = self.spawn(env_extra={"ATLAS_TASKS_MIRROR": "1"})
        self.assertEqual(0, rc, (data, err))
        self.assertTrue(data.get("ok"), data)
        _, argv = _fake_harness_argv(self.state)
        self.assertIn("TaskCreate", argv[-1])
        log = pathlib.Path(self.state, "log").read_text(encoding="utf-8")
        self.assertIn("ATLAS_TASKS_MIRROR=[1]", log)

        unset_env = self.bg_env()
        unset_env.pop("ATLAS_TASKS_MIRROR", None)
        rc2, data2, _, err2 = _run(
            "spawn",
            "--run",
            "r1",
            "--harness",
            "claude",
            "--name",
            "Beta",
            "--agent",
            "explorer",
            "--prompt-file",
            self.make_prompt("p2", "beta prompt"),
            "--agents-dir",
            os.path.join(self.root, "agents"),
            env=unset_env,
            cwd=self.root,
        )
        self.assertEqual(0, rc2, (data2, err2))
        self.assertTrue(data2.get("ok"), data2)
        _, argv2 = _fake_harness_argv(self.state)
        self.assertNotIn("TaskCreate", argv2[-1])
        log2 = pathlib.Path(self.state, "log").read_text(encoding="utf-8")
        self.assertIn("ATLAS_TASKS_MIRROR=[]", log2)

    def test_status_lists_claude_bg_workers(self):
        self.set_agents(
            [
                {
                    "id": "bg1",
                    "kind": "background",
                    "cwd": self.root,
                    "name": "Alpha",
                    "status": "busy",
                    "state": "working",
                },
                {
                    "id": "bg2",
                    "kind": "background",
                    "cwd": "/elsewhere",
                    "name": "Other",
                    "status": "idle",
                    "state": "done",
                },
                {
                    "pid": 99,
                    "kind": "interactive",
                    "cwd": self.root,
                    "name": "ATLAS lead",
                    "status": "idle",
                },
            ]
        )
        rc, data, _, err = _run(
            "status", "--run", "r1", env=self.bg_env(), cwd=self.root
        )
        self.assertEqual(0, rc, (data, err))
        self.assertEqual("claude-bg", data.get("transport"), data)
        workers = {w["name"]: w for w in data.get("workers", [])}
        self.assertEqual(["Alpha"], sorted(workers))  # other cwd + interactive dropped
        self.assertEqual(0, workers["Alpha"]["dead"])
        self.assertEqual("bg1", workers["Alpha"]["pid"])
        self.assertEqual("working", workers["Alpha"]["state"])
        # a running worker's terminal output travels in the status row (`claude logs <id>`)
        (pathlib.Path(self.state) / "logs.out").write_text(
            "boot line\nSTATUS: half done\nNEXT: keep going\n"
        )
        rc, data, _, err = _run(
            "status", "--run", "r1", env=self.bg_env(), cwd=self.root
        )
        self.assertEqual(0, rc, (data, err))
        workers = {w["name"]: w for w in data.get("workers", [])}
        self.assertEqual(
            "STATUS: half done\nNEXT: keep going", workers["Alpha"]["tail"]
        )

    def test_status_marks_done_agents_dead(self):
        self.set_agents(
            [
                {
                    "id": "bg1",
                    "kind": "background",
                    "cwd": self.root,
                    "name": "Alpha",
                    "status": "idle",
                    "state": "done",
                }
            ]
        )
        rc, data, _, err = _run(
            "status", "--run", "r1", env=self.bg_env(), cwd=self.root
        )
        self.assertEqual(0, rc, (data, err))
        workers = {w["name"]: w for w in data.get("workers", [])}
        self.assertEqual(1, workers["Alpha"]["dead"])

    def test_status_without_claude_binary_yields_no_workers(self):
        env = self.bg_env()
        env["PATH"] = "/usr/bin:/bin"
        rc, data, _, err = _run("status", "--run", "r1", env=env, cwd=self.root)
        self.assertEqual(0, rc, (data, err))
        self.assertEqual([], data.get("workers"), data)

    def test_kill_stops_claude_bg_workers_and_posts_exit_notes(self):
        self.set_agents(
            [
                {
                    "id": "bg1",
                    "kind": "background",
                    "cwd": self.root,
                    "name": "Alpha",
                    "status": "busy",
                    "state": "working",
                },
                {
                    "id": "bg2",
                    "kind": "background",
                    "cwd": "/elsewhere",
                    "name": "Other",
                    "status": "busy",
                    "state": "working",
                },
                {
                    "id": "bg3",
                    "kind": "background",
                    "cwd": self.root,
                    "name": "Done",
                    "status": "idle",
                    "state": "done",
                },
            ]
        )
        rc, data, _, err = _run("kill", "--run", "r1", env=self.bg_env(), cwd=self.root)
        self.assertEqual(0, rc, (data, err))
        self.assertTrue(data.get("killed"), data)
        self.assertEqual("claude-bg", data.get("transport"), data)
        _, argv = _fake_harness_argv(self.state)  # the kill's one claude call
        self.assertEqual(
            ["stop", "bg1"], argv
        )  # other cwd and done rows are not stopped
        self.assertIn(
            "exit 137 [failed: killed by atlas_mux kill]",
            _texts(_notes(self.root, "Alpha"))[-1],
        )

    def test_kill_without_workers_is_idempotent(self):
        self.set_agents([])
        rc, data, _, err = _run("kill", "--run", "r1", env=self.bg_env(), cwd=self.root)
        self.assertEqual(0, rc, (data, err))
        self.assertFalse(data.get("killed"), data)

    def test_omp_worker_under_default_keeps_pane_transport(self):
        prompt = self.make_prompt("p", "x")
        rc, data, _, err = _run(
            "spawn", "--run", "r1", "--harness", "omp", "--name", "Beta",
            "--agent", "implementer", "--prompt-file", prompt,
            "--model", "x/y", "--thinking", "low", "--root", self.root,
            env=self.bg_env(),
        )  # fmt: skip
        self.assertEqual(0, rc, (data, err))
        self.assertTrue(data.get("ok"), data)
        # claude --bg is claude-only: omp falls back to panes (herdr is not running here)
        self.assertIn("new-window", "\n".join(_tmux_log_calls(self.state)))

    def test_codex_without_pane_transport_fails_explicitly(self):
        prompt = self.make_prompt("codex", "x")
        rc, data, _, err = _run(
            "spawn", "--run", "r1", "--harness", "codex", "--name", "Codex",
            "--agent", "explorer", "--prompt-file", prompt, "--root", self.root,
            env=self.bg_env(),
        )
        self.assertEqual(1, rc, (data, err))
        self.assertFalse(data.get("ok"), data)
        self.assertIn("requires tmux or herdr", data.get("error", ""))
        self.assertNotIn("new-window", "\n".join(_tmux_log_calls(self.state)))

    def test_herdr_opt_in_still_takes_claude_workers(self):
        import test_atlas_herdr as th

        handler = th.PaneHandler()
        fake = th.FakeHerdr(handler)
        self.addCleanup(fake.close)
        self.make_agent(
            "claude",
            "explorer",
            "---\nname: explorer\nmodel: opus\neffort: high\n---\nbody\n",
        )
        rc, data, _, err = _run(
            "spawn",
            "--run",
            "r1",
            "--harness",
            "claude",
            "--name",
            "Alpha",
            "--agent",
            "explorer",
            "--prompt-file",
            self.make_prompt("p", "go"),
            "--agents-dir",
            os.path.join(self.root, "agents"),
            env=self.spawn_env(
                extra={
                    "ATLAS_COLONY_TRANSPORT": "herdr",
                    "ATLAS_SEAT_BACKEND": "herdr",
                    "HERDR_SOCKET_PATH": fake.path,
                }
            ),
            cwd=self.root,
        )
        self.assertEqual(0, rc, (data, err))
        self.assertTrue(data.get("ok"), data)
        words = shlex.split(
            [p["text"] for m, p in fake.calls if m == "pane.send_input"][0]
        )
        self.assertIn("run-worker", words)  # the pane path is untouched when forced


class DeadFlagTests(unittest.TestCase):
    def test_only_plain_ascii_digits_parse_else_zero(self):
        import atlas_mux

        self.assertEqual(atlas_mux._dead_flag("1"), 1)
        self.assertEqual(atlas_mux._dead_flag("0"), 0)
        for bad in ("", "x", "-1", "1.0", "\u00b2", "\u0663"):
            self.assertEqual(atlas_mux._dead_flag(bad), 0, repr(bad))


class StrictTeamSpecTests(unittest.TestCase):
    def test_bad_count_or_max_parallel_raises_naming_field(self):
        import atlas_mux

        cell = {"file_scope": [], "team": [{"role": "explorer", "count": "two"}], "max_parallel": 1, "isolation": "none"}
        with mock.patch.object(atlas_mux.atlas_resolve, "resolve", return_value=cell):
            with self.assertRaisesRegex(ValueError, r"count: expected an integer, got 'two'"):
                atlas_mux.build_team("audit", "low")
            cell["team"][0]["count"] = 1
            self.assertEqual(len(atlas_mux.build_team("audit", "low")["members"]), 1)
            cell["max_parallel"] = None
            with self.assertRaisesRegex(ValueError, r"max_parallel: expected an integer, got None"):
                atlas_mux.build_team("audit", "low")



class TmuxStateRobustnessTests(unittest.TestCase):
    """Colony launches must not depend on the lead's tmux pane or on tmux being present."""

    def test_stale_tmux_env_never_reaches_tmux(self):
        from unittest import mock

        import atlas_mux

        seen = {}

        def fake_run(argv, **kw):
            seen["env"] = kw["env"]
            seen["timeout"] = kw.get("timeout")
            return subprocess.CompletedProcess(argv, 0, "", "")

        stale = {"TMUX": "/nonexistent/sock,1,0", "TMUX_PANE": "%99"}
        with (
            mock.patch.dict(os.environ, stale),
            mock.patch.object(atlas_mux.subprocess, "run", fake_run),
        ):
            self.assertEqual(0, atlas_mux._tmux("has-session", "-t", "x").returncode)
        self.assertNotIn("TMUX", seen["env"])
        self.assertNotIn("TMUX_PANE", seen["env"])
        self.assertEqual(atlas_mux.TMUX_TIMEOUT_S, seen["timeout"])

    def test_new_session_takes_the_lead_size_or_200x50(self):
        """A detached session defaults to 80x24 and the branded feed wraps; size it like the lead."""
        from unittest import mock

        import atlas_mux

        def opened_with(env):
            calls = []

            def fake_run(argv, **kw):
                calls.append(argv)
                if "has-session" in argv:
                    return subprocess.CompletedProcess(argv, 1, "", "")
                if "display-message" in argv or "display" in argv:
                    return subprocess.CompletedProcess(argv, 0, "150x40\n", "")
                return subprocess.CompletedProcess(argv, 0, "", "")

            with (
                mock.patch.dict(os.environ, env, clear=False),
                mock.patch.object(atlas_mux.subprocess, "run", fake_run),
            ):
                if "TMUX" not in env:
                    os.environ.pop("TMUX", None)
                self.assertIsNone(atlas_mux._open_window("atlas-sz", "w", "true"))
            new = next(c for c in calls if "new-session" in c)
            size = next(c for c in calls if "default-size" in c)
            return new[new.index("-x") + 1], new[new.index("-y") + 1], size[-1]

        self.assertEqual(("150", "40", "150x40"), opened_with({"TMUX": "/tmp/s,1,0"}))
        self.assertEqual(("200", "50", "200x50"), opened_with({}))

    def test_missing_or_wedged_tmux_is_a_failed_result_not_an_exception(self):
        from unittest import mock

        import atlas_mux

        def boom(exc):
            def run(*a, **k):
                raise exc

            return run

        with mock.patch.object(atlas_mux.subprocess, "run", boom(FileNotFoundError())):
            r = atlas_mux._tmux("list-windows")
            self.assertEqual(127, r.returncode)
            opened = atlas_mux._open_window("atlas-t", "w", "true")
            assert opened is not None
            self.assertIn("tmux not found", opened)
        wedged = subprocess.TimeoutExpired("tmux", 10)
        with mock.patch.object(atlas_mux.subprocess, "run", boom(wedged)):
            r = atlas_mux._tmux("list-windows")
            self.assertEqual(r.returncode, 124)
            self.assertIn("timed out", r.stderr)


class StatusSidebarTests(unittest.TestCase):
    def test_status_drops_sidebar_and_lead_panes(self):
        import argparse
        import io
        from unittest import mock

        import atlas_mux
        import atlas_seats

        panes = [
            {"label": n, "pane_id": f"p{i}"}
            for i, n in enumerate(["Sidebar", "Alpha", "Sidebar", "lead", "Beta"])
        ]
        out = io.StringIO()
        with (
            mock.patch.object(atlas_mux, "transport", return_value="herdr"),
            mock.patch.object(atlas_seats, "list_panes", return_value=panes),
            contextlib.redirect_stdout(out),
            tempfile.TemporaryDirectory() as root,
        ):
            atlas_mux.cmd_status(argparse.Namespace(run="r1", root=root))
        self.assertEqual(
            [w["name"] for w in json.loads(out.getvalue())["workers"]],
            ["Alpha", "Beta"],
        )


class SeatTransportTests(unittest.TestCase):
    """Transport selection: seats up -> pane transport for any worker; down -> old fallbacks; env force wins."""

    def _t(self, up, forced=None):
        from unittest import mock

        import atlas_mux

        env = {"ATLAS_COLONY_TRANSPORT": forced} if forced else {}
        with (
            mock.patch.dict(os.environ, env),
            mock.patch.object(atlas_mux, "_seats_up", return_value=up),
        ):
            if not forced:
                os.environ.pop("ATLAS_COLONY_TRANSPORT", None)
            return atlas_mux.transport(), atlas_mux._pane_transport()

    def test_seats_up_still_defaults_to_tmux(self):
        from unittest import mock

        import atlas_mux

        with mock.patch.object(atlas_mux.shutil, "which", return_value="/usr/bin/tmux"):
            self.assertEqual(("tmux", "tmux"), self._t(True))

    def test_no_tmux_falls_back_to_claude_bg(self):
        from unittest import mock

        import atlas_mux

        with mock.patch.object(atlas_mux.shutil, "which", return_value=None):
            self.assertEqual(("claude-bg", "tmux"), self._t(False))

    def test_no_shipped_text_claims_claude_bg_default(self):
        # contract: tmux is the default transport; claude-bg is only the fallback
        import pathlib
        import re

        root = pathlib.Path(__file__).resolve().parents[1]
        files = [
            root / "omp/README.md",
            root / "scripts/atlas_control.py",
            root / "scripts/atlas_mux.py",
            root.parents[1] / "docs/architecture/atlas-colony.md",
            root.parents[1] / "docs/architecture/atlas-harness-parity.md",
        ]
        bad = re.compile(r"claude-bg (default|is the default)|default is claude-bg|by default[^.\n]{0,40}claude --bg", re.I)
        for f in files:
            for n, line in enumerate(f.read_text().splitlines(), 1):
                self.assertIsNone(bad.search(line), f"{f}:{n}: {line[:120]}")

    def test_env_force_herdr(self):
        self.assertEqual(("herdr", "herdr"), self._t(True, "herdr"))

    def test_env_force_wins_over_seats(self):
        self.assertEqual("claude-bg", self._t(True, "claude-bg")[0])
        self.assertEqual("tmux", self._t(True, "tmux")[0])

    def test_seats_up_false_when_backend_none(self):
        from unittest import mock

        import atlas_mux
        import atlas_seats

        with mock.patch.object(atlas_seats, "backend", return_value="none"):
            self.assertFalse(atlas_mux._seats_up())


class TeamCapTests(unittest.TestCase):
    CELL = {"file_scope": [], "max_parallel": 2, "isolation": "none"}

    def build(self, count, env=None):
        import atlas_mux

        cell = dict(self.CELL, team=[{"role": "explorer", "count": count}])
        with mock.patch.object(atlas_mux.atlas_resolve, "resolve", return_value=cell):
            with mock.patch.dict(os.environ, env or {}):
                if not env or "ATLAS_MAX_TEAM" not in env:
                    os.environ.pop("ATLAS_MAX_TEAM", None)
                return atlas_mux.build_team("audit", "low")

    def test_default_cap_is_six(self):
        self.assertEqual(6, len(self.build(6)["members"]))
        with self.assertRaisesRegex(ValueError, r"7 workers.*ATLAS_MAX_TEAM"):
            self.build(7)

    def test_env_override_raises_or_lowers_the_cap(self):
        self.assertEqual(8, len(self.build(8, {"ATLAS_MAX_TEAM": "8"})["members"]))
        with self.assertRaisesRegex(ValueError, "ATLAS_MAX_TEAM"):
            self.build(3, {"ATLAS_MAX_TEAM": "2"})
        with self.assertRaisesRegex(ValueError, "ATLAS_MAX_TEAM"):
            self.build(1, {"ATLAS_MAX_TEAM": "lots"})

    def test_spawn_team_refuses_with_json_error(self):
        import atlas_mux

        cell = dict(self.CELL, team=[{"role": "explorer", "count": 9}])
        buf = io.StringIO()
        with mock.patch.object(atlas_mux.atlas_resolve, "resolve", return_value=cell), contextlib.redirect_stdout(buf):
            code = atlas_mux.main(["spawn-team", "--json", "--class", "audit", "--effort", "low", "--dry-run", "--root", tempfile.mkdtemp()])
        out = json.loads(buf.getvalue().strip().splitlines()[-1])
        self.assertEqual(2, code)
        self.assertFalse(out["ok"])
        self.assertIn("ATLAS_MAX_TEAM", out["error"])


class WaitKillOnTimeoutTests(unittest.TestCase):
    def run_wait(self, extra=(), env=None):
        import atlas_mux

        calls = []

        def fake(*argv):
            calls.append(list(argv))
            return subprocess.CompletedProcess(argv, 0, "", "")

        rec = {"team_id": "kw", "members": [{"name": "a", "role": "r"}], "created": time.time(), "transport": "tmux"}
        env = dict(env or {})
        buf = io.StringIO()
        with mock.patch.object(atlas_mux, "_tmux", fake), \
                mock.patch.object(atlas_mux, "_load_team", return_value=rec), \
                mock.patch.object(atlas_mux, "_team_panes", return_value=[{"name": "a", "dead": 0, "pid": "1"}]), \
                mock.patch.object(atlas_mux, "_exited", return_value=False), \
                mock.patch.object(atlas_mux.atlas_todo, "notes", return_value=[]), \
                mock.patch.dict(os.environ, env), \
                contextlib.redirect_stdout(buf):
            if "ATLAS_WAIT_KILL" not in env:
                os.environ.pop("ATLAS_WAIT_KILL", None)
            code = atlas_mux.main(["wait", "--json", "--team", "kw", "--root", tempfile.mkdtemp(), "--timeout", "0.2", "--poll", "0.05", *extra])
        return code, json.loads(buf.getvalue().strip().splitlines()[-1]), calls

    def test_default_leaves_the_panes_running(self):
        code, out, calls = self.run_wait()
        self.assertEqual(1, code)
        self.assertFalse([c for c in calls if c[0] == "kill-session"])
        self.assertNotIn("killed_on_timeout", out)

    def test_timeout_json_carries_timed_out_and_timeout_s(self):
        _, out, _ = self.run_wait()
        self.assertEqual("timeout", out["outcome"])
        self.assertIs(True, out["timed_out"])
        self.assertEqual(0.2, out["timeout_s"])

    def test_flag_kills_the_team_session_on_timeout(self):
        code, out, calls = self.run_wait(["--kill-on-timeout"])
        self.assertEqual(1, code)
        self.assertIn(["kill-session", "-t", "=atlas-kw"], calls)
        self.assertTrue(out["killed_on_timeout"])

    def test_env_enables_it(self):
        _, out, calls = self.run_wait(env={"ATLAS_WAIT_KILL": "1"})
        self.assertIn(["kill-session", "-t", "=atlas-kw"], calls)
        self.assertTrue(out["killed_on_timeout"])


class WorkerArgvNoDispatchTests(unittest.TestCase):
    def test_claude_worker_cannot_dispatch(self):
        import atlas_mux

        argv = atlas_mux.harness_argv("claude", "explorer", "do it", None, None, "", "acceptEdits")
        i = argv.index("--disallowedTools")
        self.assertEqual("Agent,Task", argv[i + 1])
        # variadic flag: another flag must follow it so the prompt is not swallowed
        self.assertTrue(argv[i + 2].startswith("--"))
        self.assertEqual("do it", argv[-1])


class OrphanSweepTests(unittest.TestCase):
    def sweep(self, panes, has_session=True):
        import atlas_mux

        calls = []

        def fake(*argv):
            calls.append(list(argv))
            if argv[0] == "has-session":
                return subprocess.CompletedProcess(argv, 0 if has_session else 1, "", "")
            return subprocess.CompletedProcess(argv, 0, "", "")

        with mock.patch.object(atlas_mux, "_tmux", fake), mock.patch.object(atlas_mux, "_team_panes", return_value=panes):
            return atlas_mux._sweep_orphan_session("t9"), calls

    def test_no_session_is_a_no_op(self):
        err, calls = self.sweep([], has_session=False)
        self.assertIsNone(err)
        self.assertFalse([c for c in calls if c[0] == "kill-session"])

    def test_all_dead_panes_are_reaped_before_spawn(self):
        err, calls = self.sweep([{"name": "a", "dead": 1, "pid": "1"}, {"name": "b", "dead": 1, "pid": "2"}])
        self.assertIsNone(err)
        self.assertIn(["kill-session", "-t", "=atlas-t9"], calls)

    def test_a_live_pane_refuses_and_names_reap(self):
        err, calls = self.sweep([{"name": "a", "dead": 1, "pid": "1"}, {"name": "b", "dead": 0, "pid": "2"}])
        self.assertIn("atlas_mux.py reap --team t9", err or "")
        self.assertFalse([c for c in calls if c[0] == "kill-session"])


class TeamWindowTests(unittest.TestCase):
    """spawn-team: every worker a pane of ONE tiled, styled window; no idle `lead` shell."""

    REC = {"team_id": "t9", "class": "audit", "effort": "medium", "created": 100}

    def drive(self, names, fail_split=False, width=200):
        from unittest import mock

        import atlas_mux

        calls, state = [], {"session": False, "panes": []}

        def fake(*argv):
            calls.append(list(argv))
            verb = argv[0]
            ok = subprocess.CompletedProcess(argv, 0, "", "")
            if verb == "has-session":
                return subprocess.CompletedProcess(
                    argv, 0 if state["session"] else 1, "", ""
                )
            if (
                verb == "list-panes" and "-s" not in argv
            ):  # the team window's panes: its width per pane
                return subprocess.CompletedProcess(
                    argv, 0, f"{width}\n" * max(1, len(state["panes"])), ""
                )
            if verb == "list-panes":
                return subprocess.CompletedProcess(
                    argv, 0, "".join(f"{n}\t0\t1\n" for n in state["panes"]), ""
                )
            if verb == "split-window" and fail_split:
                return subprocess.CompletedProcess(argv, 1, "", "no space for new pane")
            if verb in ("new-session", "split-window", "new-window"):
                state["session"] = True
                return subprocess.CompletedProcess(argv, 0, f"%{len(calls)}\n", "")
            if verb == "set-option" and argv[-2] == "@atlas_worker":
                state["panes"].append(argv[-1])
            return ok

        results = []
        with (
            mock.patch.object(atlas_mux, "_tmux", fake),
            mock.patch.object(atlas_mux, "_lead_size", return_value="200x50"),
        ):
            for n in names:
                results.append(
                    atlas_mux._open_window(
                        "atlas-t9",
                        n,
                        f"exec run {n}",
                        {"rec": self.REC, "role": "explorer"},
                    )
                )
        return results, calls

    def test_first_worker_starts_the_session_no_idle_shell(self):
        results, calls = self.drive(["a"])
        self.assertEqual([None], results)
        new = next(c for c in calls if c[0] == "new-session")
        self.assertEqual(new[new.index("-n") + 1], "atlas-t9")
        self.assertIn("exec run a", new)
        self.assertNotIn("lead", new)
        self.assertFalse([c for c in calls if c[0] == "new-window"])

    def test_more_workers_split_and_tile_the_same_window(self):
        results, calls = self.drive(["a", "b", "c"])
        self.assertEqual([None] * 3, results)
        splits = [c for c in calls if c[0] == "split-window"]
        self.assertEqual(2, len(splits))
        self.assertTrue(
            all(c[c.index("-t") + 1] == "atlas-t9:atlas-t9" for c in splits)
        )
        layouts = [c[-1] for c in calls if c[:2] == ["select-layout", "-t"]]
        # 200 cols cannot give 3 side-by-side panes 70 cols each
        self.assertEqual(
            ["even-horizontal", "even-horizontal", "main-horizontal"], layouts
        )
        tags = [
            c
            for c in calls
            if c[0] == "set-option" and c[-2] in ("@atlas_worker", "@atlas_role")
        ]
        self.assertTrue(all(c[1] == "-p" for c in tags))
        self.assertEqual(
            ["a", "b", "c"], [c[-1] for c in tags if c[-2] == "@atlas_worker"]
        )

    def test_layout_by_worker_count_and_window_width(self):
        import atlas_mux

        pick = atlas_mux._team_layout
        self.assertEqual("even-horizontal", pick(2, 120))
        self.assertEqual("even-horizontal", pick(3, 212))
        self.assertEqual("main-horizontal", pick(3, 200))
        self.assertEqual("even-horizontal", pick(4, 400))  # (400-2)//4 = 99
        self.assertEqual("tiled", pick(4, 200))  # 49 per pane
        self.assertEqual("even-horizontal", pick(5, 400))  # 79 per pane
        self.assertEqual("tiled", pick(6, 400))  # 66 per pane
        _, calls = self.drive(["a", "b", "c"], width=240)
        self.assertEqual(
            "even-horizontal", [c for c in calls if c[0] == "select-layout"][-1][-1]
        )
        _, calls = self.drive(["a", "b", "c", "d"])
        self.assertEqual("tiled", [c for c in calls if c[0] == "select-layout"][-1][-1])

    def test_styling_is_scoped_to_the_team_session_never_global(self):
        _, calls = self.drive(["a", "b"])
        opts = [
            c
            for c in calls
            if c[0] == "set-option" and c[-2] not in ("@atlas_worker", "@atlas_role")
        ]
        self.assertTrue(opts)
        for c in opts:
            self.assertNotIn("-g", c)
            self.assertTrue(c[c.index("-t") + 1].startswith("atlas-t9"), c)
        by = {c[-2]: c[-1] for c in opts}
        self.assertEqual("top", by["pane-border-status"])
        self.assertEqual("heavy", by["pane-border-lines"])
        self.assertIn("#{@atlas_worker} · #{@atlas_role}", by["pane-border-format"])
        self.assertIn("pane_active", by["pane-border-format"])
        self.assertIn("◢◤ ATLAS", by["status-left"])
        self.assertIn("team t9 · audit/medium", by["status-left"])
        self.assertIn("#{n:#{P:#{?pane_dead,,x}}} live", by["status-right"])
        self.assertIn("#{n:#{P:#{?pane_dead,x,}}} done", by["status-right"])
        self.assertIn("%s,#{session_created}", by["status-right"])
        self.assertNotIn(
            "#(", by["status-right"]
        )  # no shell job: a detached session never runs one
        self.assertEqual("1", by["status-interval"])
        self.assertEqual("on", by["remain-on-exit"])

    def test_session_gets_a_history_limit(self):
        import atlas_mux

        _, calls = self.drive(["a", "b"])
        self.assertIn(
            ["set-option", "-t", "atlas-t9", "history-limit", str(atlas_mux.HISTORY_LIMIT)],
            calls,
        )
        self.assertEqual(5000, atlas_mux.HISTORY_LIMIT)

    def test_name_taken_is_read_from_pane_tags(self):
        results, _ = self.drive(["a", "a"])
        self.assertIsNone(results[0])
        self.assertIn("name_taken", results[1])

    def test_split_without_space_overflows_into_a_styled_window(self):
        results, calls = self.drive(["a", "b"], fail_split=True)
        self.assertEqual([None, None], results)
        nw = next(c for c in calls if c[0] == "new-window")
        self.assertEqual("b", nw[nw.index("-n") + 1])
        self.assertTrue(any(c[0] == "set-option" and "atlas-t9:b" in c for c in calls))


@unittest.skipUnless(shutil.which("tmux"), "tmux not on PATH")
class TeamLiveTmuxTests(unittest.TestCase):
    """Live spawn-team -> status -> reap on a PRIVATE tmux server (TMUX_TMPDIR), never the user's default."""

    def run_mux(self, *argv):
        import atlas_mux

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = atlas_mux.main(list(argv))
        return code, json.loads(buf.getvalue().strip().splitlines()[-1])

    def test_status_lists_every_team_pane_then_reap_removes_the_session(self):
        from unittest import mock

        sock = tempfile.mkdtemp(
            prefix="amx", dir="/tmp"
        )  # short: unix socket paths cap near 100 chars
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, sock, True)
        self.addCleanup(shutil.rmtree, root, True)
        env = {
            "TMUX_TMPDIR": sock,
            "ATLAS_MUX_WORKER_CMD": "echo hi; sleep 1",
            "ATLAS_COLONY_TRANSPORT": "tmux",
            "ATLAS_MUX": "tmux",
        }
        with mock.patch.dict(os.environ, env):
            self.addCleanup(
                lambda: subprocess.run(
                    ["tmux", "kill-server"],
                    env=dict(os.environ, **env),
                    capture_output=True,
                )
            )
            code, out = self.run_mux(
                "spawn-team",
                "--json",
                "--class",
                "audit",
                "--effort",
                "medium",
                "--paths",
                "a.py,b.py,c.py",
                "--team-id",
                "tlive",
                "--root",
                root,
                "--poll",
                "0.2",
            )
            self.assertEqual(0, code, out)
            code, st = self.run_mux("status", "--team", "tlive", "--root", root)
            self.assertEqual(0, code, st)
            rec = json.loads(pathlib.Path(root, ".atlas/.run/teams/tlive.json").read_text())
            want = {  # the held critic is launched by `wait`, not by spawn-team
                m["name"]: m["role"] for m in rec["members"] if m["name"] not in rec["held_members"]
            }
            self.assertEqual(2, len(st["panes"]), st)
            self.assertEqual(want, {p["name"]: p["role"] for p in st["panes"]})
            self.assertTrue(
                all(p["pane_id"].startswith("%") and p["pid"] for p in st["panes"]), st
            )
            titles = subprocess.run(
                [
                    "tmux",
                    "list-panes",
                    "-s",
                    "-t",
                    "atlas-tlive",
                    "-F",
                    "#{pane_title}",
                ],
                capture_output=True,
                text=True,
                env=dict(os.environ),
            ).stdout.split("\n")
            self.assertEqual(
                {f"{n} [{r}]" for n, r in want.items()}, set(titles) - {""}
            )
            code, _ = self.run_mux("reap", "--json", "--team", "tlive", "--root", root)
            self.assertEqual(0, code)
            gone = subprocess.run(
                ["tmux", "has-session", "-t", "atlas-tlive"],
                capture_output=True,
                env=dict(os.environ),
            )
            self.assertNotEqual(0, gone.returncode)


@unittest.skipUnless(shutil.which("tmux"), "tmux not on PATH")
class TeamHardeningTests(unittest.TestCase):
    """Real tmux on a private socket (-L), never the default server."""

    def setUp(self):
        import atlas_mux

        self.mux = atlas_mux
        self.bin = tempfile.mkdtemp()
        self.root = tempfile.mkdtemp()
        self.sock = f"atlas-test-{os.getpid()}"
        real = shutil.which("tmux")
        assert real is not None
        wrapper = pathlib.Path(self.bin, "tmux")
        wrapper.write_text(f'#!/bin/sh\nexec {real} -L {self.sock} "$@"\n')
        wrapper.chmod(0o755)
        patcher = mock.patch.dict(
            os.environ,
            {
                "PATH": self.bin + os.pathsep + os.environ["PATH"],
                "ATLAS_PROJECT_ROOT": self.root,
            },
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(shutil.rmtree, self.bin, True)
        self.addCleanup(shutil.rmtree, self.root, True)
        self.addCleanup(
            lambda: subprocess.run(
                [real, "-L", self.sock, "kill-server"], capture_output=True
            )
        )

    def test_instantly_exiting_first_worker_keeps_the_session(self):
        err = self.mux._open_window("atlas-h1", "a", "exit 3", {"rec": {}, "role": "r"})
        time.sleep(0.5)
        self.assertEqual(0, self.mux._tmux("has-session", "-t", "atlas-h1").returncode)
        err2 = self.mux._open_window(
            "atlas-h1", "b", "sleep 5", {"rec": {}, "role": "r"}
        )
        self.assertIsNone(err2)
        self.assertEqual(
            {"a", "b"}, {p["name"] for p in self.mux._team_panes("atlas-h1")}
        )
        # a crash at spawn is reported loudly when tmux has already seen it
        self.assertTrue(err is None or "died at spawn" in err, err)

    def test_forwarded_channel_reaches_the_pane(self):
        os.environ["ATLAS_CHANNEL"] = "chan-x"
        self.addCleanup(os.environ.pop, "ATLAS_CHANNEL", None)
        out = os.path.join(self.root, "chan.txt")
        forwarded = [
            f"{k}={os.environ[k]}" for k in self.mux.FORWARDED_ENV if os.environ.get(k)
        ]
        pane = (
            "exec "
            + shlex.join(["env", *forwarded])
            + f" sh -c 'echo $ATLAS_CHANNEL > {out}; sleep 1'"
        )
        self.assertIsNone(
            self.mux._open_window("atlas-h2", "a", pane, {"rec": {}, "role": "r"})
        )
        time.sleep(0.5)
        self.assertEqual("chan-x", pathlib.Path(out).read_text().strip())

    def test_team_brief_has_explicit_board_args_and_unresolved_script_path(self):
        plug = pathlib.Path(self.root, "plug")
        (plug / "scripts").mkdir(parents=True)
        (plug / "scripts" / "atlas_todo.py").write_text("")
        rec = {
            "team_id": "t",
            "task": "x",
            "file_scope": [],
            "members": [{"name": "w1", "role": "r"}],
        }
        with mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_ROOT": str(plug)}):
            brief = self.mux.team_brief(
                rec, rec["members"][0], "/proj", "chan-1", "lead-1"
            )
        self.assertIn("--channel chan-1", brief)
        self.assertIn("--owner w1", brief)
        self.assertIn("--root /proj", brief)
        self.assertIn(str(plug / "scripts" / "atlas_todo.py"), brief)
        self.assertNotIn("osprey", brief)

    def test_wait_fails_fast_on_a_dead_pane_and_logs_tmux_errors(self):
        team = {
            "team_id": "hw",
            "members": [{"name": "a", "role": "r"}],
            "created": time.time(),
            "transport": "tmux",
        }
        d = pathlib.Path(self.root, ".atlas/.run/teams")
        d.mkdir(parents=True)
        (d / "hw.json").write_text(json.dumps(team))
        self.mux._open_window("atlas-hw", "a", "exit 0", {"rec": {}, "role": "r"})
        time.sleep(0.5)
        buf, t0 = io.StringIO(), time.time()
        with contextlib.redirect_stdout(buf):
            code = self.mux.main(
                [
                    "wait",
                    "--json",
                    "--team",
                    "hw",
                    "--root",
                    self.root,
                    "--timeout",
                    "30",
                    "--poll",
                    "0.2",
                ]
            )
        out = json.loads(buf.getvalue().strip().splitlines()[-1])
        self.assertEqual(1, code)
        self.assertLess(time.time() - t0, 10)
        self.assertTrue(out["members"][0]["dead_without_report"], out)
        self.mux._tmux("kill-pane", "-t", "nonexistent-zz")
        log = pathlib.Path(self.root, ".atlas/.run/logs/atlas_mux.log").read_text()
        self.assertIn("kill-pane", log)


if __name__ == "__main__":
    unittest.main()


class ReapMembersAndStatusArgsTests(unittest.TestCase):
    def test_reap_finishes_team_members_left_in_the_lead_channel(self):
        import atlas_mux

        root = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, True)
        os.makedirs(os.path.join(root, ".atlas", ".run", "teams"))
        todo = atlas_mux.atlas_todo
        chan = todo.open_lead_channel(root, "lead-rt", ["w1", "w2"])["name"]
        rec = {
            "team_id": "rt",
            "members": [{"name": "w1"}, {"name": "w2"}],
            "transport": "tmux",
            "channel": chan,
            "lead": "lead-rt",
            "created": time.time(),
        }
        pathlib.Path(root, ".atlas/.run/teams/rt.json").write_text(json.dumps(rec))
        fail = subprocess.CompletedProcess([], 1, "", "")
        buf = io.StringIO()
        with (
            mock.patch.object(atlas_mux, "_tmux", return_value=fail),
            mock.patch.object(atlas_mux, "_kill_notes"),
            contextlib.redirect_stdout(buf),
        ):
            self.assertEqual(
                0, atlas_mux.main(["reap", "--json", "--team", "rt", "--root", root])
            )
        for chan_rec in todo._reg_read(root)["channels"].values():
            for m in chan_rec["members"]:
                if m["name"] in ("w1", "w2"):
                    self.assertIn("exit_code", m)

    def test_reap_tears_down_rig_and_herdr_run(self):
        import atlas_herdr, atlas_rig, atlas_mux

        root = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, True)
        os.makedirs(os.path.join(root, ".atlas", ".run", "teams"))
        rec = {
            "team_id": "rg",
            "members": [{"name": "w1"}],
            "transport": "herdr",
            "created": time.time(),
        }
        pathlib.Path(root, ".atlas/.run/teams/rg.json").write_text(json.dumps(rec))
        ok = {"ok": True, "closed": [], "panes": []}
        with (
            mock.patch.dict(os.environ, {"ATLAS_SEAT_BACKEND": ""}),
            mock.patch.object(
                atlas_herdr, "status", return_value={"herdr_server": True}
            ),
            mock.patch.object(atlas_herdr, "close_run", return_value=ok) as h,
            mock.patch.object(atlas_rig, "close_run", return_value=ok) as r,
            mock.patch.object(atlas_mux, "_kill_notes"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(
                0, atlas_mux.main(["reap", "--json", "--team", "rg", "--root", root])
            )
        r.assert_called_once_with("rg")
        h.assert_called_once_with("rg")

    def test_status_help_and_error_agree_on_run_or_team(self):
        import atlas_mux

        helptext = atlas_mux._parser().parse_args(["status", "--team", "x"]).run
        self.assertEqual("x", helptext)
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit):
            atlas_mux._parser().parse_args(["status"])
        msg = err.getvalue()
        usage = msg.splitlines()[0]
        self.assertIn("--team", usage)
        self.assertIn("--run", usage)


class DefaultTransportAndMemberTaskTests(unittest.TestCase):
    """Mux is on by default (tmux when installed, claude-bg otherwise); ATLAS_MUX=off disables; task files slice per member."""

    def _validate(self, mux):
        import atlas_mux

        env = {k: v for k, v in os.environ.items() if k != "ATLAS_MUX"}
        if mux is not None:
            env["ATLAS_MUX"] = mux
        args = argparse.Namespace(run="r1", name="A", agent="explorer", harness="claude", effort=None,
                                  thinking=None, prompt_file=__file__)
        with mock.patch.dict(os.environ, env, clear=True):
            return atlas_mux._validate(args)

    def test_unset_and_tmux_pass_off_refuses(self):
        self.assertIsNone(self._validate(None))
        self.assertIsNone(self._validate("tmux"))
        self.assertIn("ATLAS_MUX=off", self._validate("off") or "")
        self.assertIn("ATLAS_MUX=off", self._validate(" OFF ") or "")

    def test_default_transport_tmux_present_absent(self):
        import atlas_mux

        env = {k: v for k, v in os.environ.items() if k not in ("ATLAS_MUX", "ATLAS_COLONY_TRANSPORT")}
        with mock.patch.dict(os.environ, env, clear=True):
            with mock.patch("shutil.which", return_value="/usr/bin/tmux"):
                self.assertEqual("tmux", atlas_mux.transport())
            with mock.patch("shutil.which", return_value=None):
                self.assertEqual("claude-bg", atlas_mux.transport())

    def test_spawn_team_refuses_when_off(self):
        import atlas_mux

        buf = io.StringIO()
        with mock.patch.dict(os.environ, {"ATLAS_MUX": "off"}), contextlib.redirect_stdout(buf):
            code = atlas_mux.main(["spawn-team", "--json", "--class", "audit", "--effort", "low", "--task", "t",
                                   "--root", tempfile.mkdtemp()])
        self.assertEqual(2, code)
        self.assertIn("ATLAS_MUX=off", json.loads(buf.getvalue())["error"])

    MEMBERS = [
        {"name": "implementer-aaaa", "role": "implementer"},
        {"name": "implementer-bbbb", "role": "implementer"},
        {"name": "verifier-cccc", "role": "verifier"},
    ]

    def test_split_member_tasks_in_member_order_with_shared_prefix(self):
        import atlas_mux

        text = "ctx\n\n## member: implementer\nA\n## member: implementer-2\nB\n## member: verifier\nC\n"
        shared, per = atlas_mux.split_member_tasks(text, self.MEMBERS)
        self.assertEqual("ctx", shared)
        self.assertEqual("ctx\n\nA", per["implementer-aaaa"])
        self.assertEqual("ctx\n\nB", per["implementer-bbbb"])
        self.assertEqual("ctx\n\nC", per["verifier-cccc"])

    def test_repeated_role_heading_takes_next_free_member_and_no_heading_is_shared(self):
        import atlas_mux

        _, per = atlas_mux.split_member_tasks("## member: implementer\nA\n## member: implementer\nB\n", self.MEMBERS)
        self.assertEqual(("A", "B"), (per["implementer-aaaa"], per["implementer-bbbb"]))
        self.assertEqual(("one task", {}), atlas_mux.split_member_tasks("one task", self.MEMBERS))

    def test_unmatched_heading_raises(self):
        import atlas_mux

        with self.assertRaises(ValueError):
            atlas_mux.split_member_tasks("## member: implementer-3\nX\n", self.MEMBERS)
        with self.assertRaises(ValueError):
            atlas_mux.split_member_tasks("## member: docs-curator\nX\n", self.MEMBERS)

    def test_dry_run_gives_members_different_tasks_and_brief_uses_them(self):
        import atlas_mux

        with tempfile.TemporaryDirectory() as d:
            tf = os.path.join(d, "t.md")
            pathlib.Path(tf).write_text("## member: implementer\nSLICE-ONE\n## member: implementer-2\nSLICE-THREE\n## member: verifier\nSLICE-TWO\n")
            buf = io.StringIO()
            env = {k: v for k, v in os.environ.items() if k != "ATLAS_MUX"}
            with mock.patch.dict(os.environ, env, clear=True), contextlib.redirect_stdout(buf):
                code = atlas_mux.main(["spawn-team", "--json", "--class", "implement", "--effort", "medium", "--paths",
                                       "plugins/atlas", "--task-file", tf, "--dry-run", "--root", d])
            self.assertEqual(0, code)
            rec = json.loads(buf.getvalue())["team"]
            tasks = rec["member_tasks"]
            self.assertEqual(3, len(tasks))
            self.assertEqual({"SLICE-ONE", "SLICE-TWO", "SLICE-THREE"}, set(tasks.values()))
            m0 = rec["members"][0]
            m1 = next(m for m in rec["members"] if m["role"] == "verifier")
            b0 = atlas_mux.team_brief(rec, m0, d, "c", "lead")
            b1 = atlas_mux.team_brief(rec, m1, d, "c", "lead")
            self.assertIn("SLICE-ONE", b0)
            self.assertNotIn("SLICE-TWO", b0)
            self.assertIn("SLICE-TWO", b1)


# two editing members need their own `## member:` section or spawn-team refuses the unsplit task
SPLIT_TASK = "## member: implementer-1\nslice one\n## member: implementer-2\nslice two"


def _worktree_cells():
    """Every shipped scope-matrix cell is `isolation: shared` (one tree, file leases, no branches). The
    worktree path in spawn-team is kept for a matrix that opts in; these tests force that opt-in."""
    import atlas_mux

    real = atlas_mux.atlas_resolve.resolve
    return mock.patch.object(atlas_mux.atlas_resolve, "resolve", lambda *a, **k: dict(real(*a, **k), isolation="worktree"))


class WorktreeIsolationTests(unittest.TestCase):
    """spawn-team honours a resolved isolation=worktree: one worktree per edit-capable member."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = os.path.join(self.tmp, "repo")
        os.mkdir(self.repo)
        git = lambda *a: subprocess.run(["git", "-C", self.repo, *a], check=True, capture_output=True)
        git("init", "-q")
        git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "i")

    def _spawn_team(self, *extra, shipped=False):
        import atlas_mux

        seen, buf = [], io.StringIO()

        def fake_spawn(ns):
            seen.append(ns)
            print(json.dumps({"ok": True, "name": ns.name}))
            return 0

        env = {"ATLAS_COLONY_TRANSPORT": "claude-bg", "ATLAS_MUX": "on", "ATLAS_ISOLATION": "shared" if shipped else ""}
        cells = contextlib.nullcontext() if shipped else _worktree_cells()
        with cells, mock.patch.dict(os.environ, env), mock.patch.object(atlas_mux, "cmd_spawn", fake_spawn), \
                mock.patch.object(atlas_mux, "_lead_run", return_value=(None, "sess-wt")), \
                contextlib.redirect_stdout(buf):
            code = atlas_mux.main(["spawn-team", "--json", "--class", "implement", "--effort", "medium", "--task", SPLIT_TASK,
                                   "--root", self.repo, *extra])
        return code, json.loads(buf.getvalue().strip().splitlines()[-1]), seen

    def test_dry_run_plans_worktrees_for_implementers_only(self):
        code, out, _ = self._spawn_team("--dry-run")
        wts = out["team"]["worktrees"]
        roles = {m["name"]: m["role"] for m in out["team"]["members"]}
        self.assertEqual(0, code)
        self.assertTrue(wts)
        self.assertEqual({"implementer"}, {roles[n] for n in wts})
        for n, wt in wts.items():
            team = out["team"]["team_id"]
            self.assertEqual(os.path.join(self.repo, ".atlas", "wt", f"{team}-{n}"), wt["path"])
            self.assertEqual(f"worker/{team}-{n}", wt["branch"])  # atlas_wt's convention: status/merge/prune see it
            self.assertFalse(os.path.exists(wt["path"]))  # dry run creates nothing

    def test_spawn_creates_worktrees_and_runs_members_there(self):
        code, out, seen = self._spawn_team()
        wts = out["worktrees"]
        self.assertEqual(0, code, out)
        for ns in seen:
            if ns.name in wts:
                self.assertEqual(wts[ns.name]["path"], ns.cwd)
                self.assertTrue(os.path.isdir(ns.cwd))
                self.assertEqual(self.repo, ns.root)  # board stays the main root
            else:
                self.assertIsNone(ns.cwd)  # verifier stays in the main root
        listed = subprocess.run(["git", "-C", self.repo, "worktree", "list"], capture_output=True, text=True).stdout
        self.assertEqual(len(wts), listed.count(os.path.join(".atlas", "wt") + os.sep))
        ignored = subprocess.run(["git", "-C", self.repo, "check-ignore", "-q", ".atlas/wt/"]).returncode
        self.assertEqual(0, ignored)  # the worktrees never show up as untracked files
        self.assertTrue(all("worktree" in m for m in out["members"] if m["name"] in wts))

    def test_shipped_matrix_spawns_one_shared_tree(self):
        code, out, _ = self._spawn_team("--dry-run", shipped=True)
        self.assertEqual(0, code)
        self.assertEqual("shared", out["team"]["isolation"])
        self.assertEqual({}, out["team"]["worktrees"])
        code, out, seen = self._spawn_team(shipped=True)
        self.assertEqual(0, code, out)
        self.assertEqual({}, out["worktrees"])
        self.assertTrue(seen and all(ns.cwd is None for ns in seen))  # every member works in the main tree
        listed = subprocess.run(["git", "-C", self.repo, "worktree", "list"], capture_output=True, text=True).stdout
        self.assertEqual(1, len(listed.splitlines()))  # no linked worktree, no worker branch

    def test_non_git_root_gets_no_worktrees(self):
        import atlas_mux

        plain = os.path.join(self.tmp, "plain")
        os.mkdir(plain)
        rec = {"isolation": "worktree", "team_id": "t1", "members": [{"name": "implementer-1", "role": "implementer"}]}
        self.assertEqual({}, atlas_mux.worktree_plan(rec, plain))
        self.assertEqual({}, atlas_mux.worktree_plan(dict(rec, isolation="none"), self.repo))

    def test_split_bare_role_takes_first_free_member_after_numbered_label(self):
        import atlas_mux

        members = [{"name": "implementer-a", "role": "implementer"}, {"name": "implementer-b", "role": "implementer"}]
        _, per = atlas_mux.split_member_tasks("## member: implementer-2\nB\n## member: implementer\nA\n", members)
        self.assertEqual(("A", "B"), (per["implementer-a"], per["implementer-b"]))


class TeamFlowFixTests(unittest.TestCase):
    """spawn-team / wait / resolve regressions from the team-flow review."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = os.path.join(self.tmp, "repo")
        os.mkdir(self.repo)
        subprocess.run(["git", "-C", self.repo, "init", "-q"], check=True, capture_output=True)  # no commits: HEAD is invalid

    def _team(self, *extra, env=None, root=None):
        import atlas_mux

        buf = io.StringIO()

        def fake_spawn(ns):
            print(json.dumps({"ok": True, "name": ns.name}))
            return 0

        e = {"ATLAS_COLONY_TRANSPORT": "claude-bg", "ATLAS_MUX": "on", **(env or {})}
        with _worktree_cells(), mock.patch.dict(os.environ, e), mock.patch.object(atlas_mux, "cmd_spawn", fake_spawn), \
                mock.patch.object(atlas_mux, "_lead_run", return_value=(None, "sess-tf")), \
                contextlib.redirect_stdout(buf):
            code = atlas_mux.main(["spawn-team", "--json", "--class", "implement", "--effort", "medium", "--task", SPLIT_TASK,
                                   "--root", root or self.repo, "--poll", "0.01", *extra])
        return code, json.loads(buf.getvalue().strip().splitlines()[-1])

    def test_spawn_team_exits_nonzero_when_a_member_fails(self):
        code, out = self._team()
        self.assertFalse(out["ok"], out)
        self.assertEqual(1, code, out)

    def test_wait_returns_at_once_for_members_that_never_launched(self):
        import atlas_mux

        code, out = self._team()
        self.assertEqual(1, code)
        buf = io.StringIO()
        # the verifier launched and has finished; the two implementers' worktrees failed and never will
        with mock.patch.dict(os.environ, {"ATLAS_COLONY_TRANSPORT": "claude-bg"}), contextlib.redirect_stdout(buf), \
                mock.patch.object(atlas_mux, "_exited", lambda root, name, since=None: name.startswith("verifier")):
            wcode = atlas_mux.main(["wait", "--json", "--team", out["team_id"], "--root", self.repo, "--timeout", "30", "--poll", "0.05"])
        got = json.loads(buf.getvalue().strip().splitlines()[-1])
        self.assertLess(got["elapsed_s"], 5, got)
        self.assertEqual(1, wcode)
        launched = [m for m in got["members"] if m.get("never_launched")]
        self.assertTrue(launched, got)
        self.assertTrue(all(m["dead_without_report"] for m in launched), got)

    def test_unknown_transport_keeps_the_fallback_and_says_so(self):
        code, out = self._team("--dry-run", env={"ATLAS_COLONY_TRANSPORT": "bogus"})
        self.assertEqual(0, code)
        code, out = self._team(env={"ATLAS_COLONY_TRANSPORT": "bogus"}, root=self.tmp)
        self.assertIn("bogus", out["transport_note"] or "", out)
        self.assertIn(out["transport"], ("tmux", "claude-bg"))

    def test_empty_or_comma_only_paths_is_a_usage_error(self):
        for raw in ("", ",,", " , "):
            with self.subTest(raw=raw):
                code, out = self._team("--paths", raw, "--dry-run", root=self.tmp)
                self.assertEqual(2, code, out)
                self.assertFalse(out["ok"])
                self.assertIn("--paths", out["error"])

    def test_paths_outside_the_project_root_are_rejected(self):
        for raw in ("../../etc/passwd", "/etc/passwd", "a.py,../x.py"):
            with self.subTest(raw=raw):
                code, out = self._team("--paths", raw, "--dry-run", root=self.tmp)
                self.assertEqual(2, code, out)
                self.assertIn("outside the project root", out["error"])

    def test_paths_inside_the_root_are_accepted(self):
        code, out = self._team("--paths", f"src/*.py,{self.tmp}/b.py", "--dry-run", root=self.tmp)
        self.assertEqual(0, code, out)

    def test_omitted_paths_keeps_whole_project_scope(self):
        code, out = self._team("--dry-run", root=self.tmp)
        self.assertEqual(0, code, out)
        self.assertEqual([], out["team"]["file_scope"])

    def test_resolve_cli_rejects_empty_and_escaping_paths(self):
        import atlas_resolve

        for raw in ("", ",,", "../../etc/passwd", "/etc/passwd"):
            with self.subTest(raw=raw):
                buf, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
                    code = atlas_resolve.main(["audit", "low", "--paths", raw])
                self.assertEqual(2, code)
                self.assertFalse(json.loads(buf.getvalue())["ok"])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(0, atlas_resolve.main(["audit", "low", "--paths", "src/a.py"]))

    def test_exit_line_found_anywhere_in_a_report_note(self):
        import atlas_mux

        m = atlas_mux.EXIT_NOTE_RE.search("exit 0 in 12s\nSTATUS: DONE")
        self.assertEqual("0", m and m.group(1))
        m = atlas_mux.EXIT_NOTE_RE.search("exit 1 [failed]\nretry\nexit 0 in 3s\nSTATUS: DONE\n")
        self.assertEqual("0", m and m.group(1))  # the last exit line wins
        m = atlas_mux.EXIT_NOTE_RE.search("exit 137")
        assert m is not None
        self.assertEqual("137", m.group(1))
        self.assertIsNone(atlas_mux.EXIT_NOTE_RE.search("STATUS: DONE\nnot an exit 0 line"))


class TeamSeatTests(unittest.TestCase):
    """A cell may hold two seats of one role when each carries its own `seat` label and model tier."""

    def _cell(self, team):
        return {"file_scope": [], "team": team, "max_parallel": 2, "isolation": "shared"}

    SEATS = [
        {"role": "db-prober", "seat": "inventory", "count": 1, "tools_profile": "read", "model": "haiku"},
        {"role": "db-prober", "seat": "privileges", "count": 1, "tools_profile": "read", "model": "sonnet"},
    ]

    def test_two_seats_of_one_role_get_distinct_names_labels_and_models(self):
        import atlas_mux

        rec = atlas_mux.build_team("db-audit", "medium", None, "audit", "t1")
        self.assertEqual(["db-prober", "db-prober"], [m["role"] for m in rec["members"]])
        names = [m["name"] for m in rec["members"]]
        self.assertEqual(2, len(set(names)), names)
        self.assertEqual(["inventory", "privileges"], [m["seat"] for m in rec["members"]])
        self.assertEqual(["haiku", "sonnet"], [m["model"] for m in rec["members"]])
        for n in names:  # the name shape every other tool parses is unchanged: <role>-<4 hex>
            self.assertRegex(n, r"^db-prober-[0-9a-f]{4}$")

    def test_names_of_unlabelled_cells_do_not_move(self):
        import atlas_mux

        rec = atlas_mux.build_team("implement", "medium", None, "t", "t1")
        want = [
            f"{role}-{atlas_mux._sha('t1', role, i)[:4]}"
            for role, n in (("implementer", 2), ("verifier", 1))
            for i in range(n)
        ]
        self.assertEqual(want, [m["name"] for m in rec["members"]])
        self.assertTrue(all("seat" not in m for m in rec["members"]))

    def test_same_role_without_labels_or_with_repeated_labels_is_refused(self):
        import atlas_mux

        bad = [
            [{"role": "db-prober", "count": 1}, {"role": "db-prober", "count": 1}],
            [{"role": "db-prober", "seat": "a", "count": 1}, {"role": "db-prober", "count": 1}],
            [{"role": "db-prober", "seat": "a", "count": 1}, {"role": "db-prober", "seat": "a", "count": 1}],
        ]
        for team in bad:
            with self.subTest(team=team):
                with mock.patch.object(atlas_mux.atlas_resolve, "resolve", return_value=self._cell(team)):
                    with self.assertRaisesRegex(ValueError, "own `seat` label"):
                        atlas_mux.build_team("audit", "low")
        for label in ("Inventory", "a b", "x" * 25, "-a"):
            with self.subTest(label=label):
                team = [{"role": "db-prober", "seat": label, "count": 1}]
                with mock.patch.object(atlas_mux.atlas_resolve, "resolve", return_value=self._cell(team)):
                    with self.assertRaisesRegex(ValueError, "seat label"):
                        atlas_mux.build_team("audit", "low")

    def test_count_above_one_on_a_labelled_seat_keeps_every_name_unique(self):
        import atlas_mux

        team = [dict(self.SEATS[0], count=2), self.SEATS[1]]
        with mock.patch.object(atlas_mux.atlas_resolve, "resolve", return_value=self._cell(team)):
            rec = atlas_mux.build_team("audit", "low", None, "t", "t2")
        names = [m["name"] for m in rec["members"]]
        self.assertEqual(3, len(set(names)), names)
        self.assertEqual(["inventory", "inventory", "privileges"], [m["seat"] for m in rec["members"]])

    def test_task_file_addresses_a_seat_by_role_and_label(self):
        import atlas_mux

        members = [
            {"name": "db-prober-aaaa", "role": "db-prober", "seat": "inventory"},
            {"name": "db-prober-bbbb", "role": "db-prober", "seat": "privileges"},
        ]
        text = "## member: db-prober-privileges\nP\n## member: db-prober-inventory\nI\n"
        _, per = atlas_mux.split_member_tasks(text, members)
        self.assertEqual({"db-prober-aaaa": "I", "db-prober-bbbb": "P"}, per)
        # the plain role and -N forms still bind in member order, and never to a member a seat section took
        _, per = atlas_mux.split_member_tasks("## member: db-prober-inventory\nI\n## member: db-prober\nX\n", members)
        self.assertEqual({"db-prober-aaaa": "I", "db-prober-bbbb": "X"}, per)
        _, per = atlas_mux.split_member_tasks("## member: db-prober\nA\n## member: db-prober-2\nB\n", members)
        self.assertEqual({"db-prober-aaaa": "A", "db-prober-bbbb": "B"}, per)

    def test_brief_names_the_seat(self):
        import atlas_mux

        rec = atlas_mux.build_team("db-audit", "medium", None, "audit", "t1")
        brief = atlas_mux.team_brief(rec, rec["members"][0], "/r", "c", "lead")
        self.assertIn("(db-prober seat inventory)", brief)

    def _spawned(self, harness):
        import atlas_mux

        seen = {}

        def fake_spawn(ns):
            seen[ns.name] = ns.model
            print(json.dumps({"ok": True, "name": ns.name}))
            return 0

        with tempfile.TemporaryDirectory() as root:
            e = {"ATLAS_COLONY_TRANSPORT": "claude-bg", "ATLAS_MUX": "on"}
            with mock.patch.dict(os.environ, e), mock.patch.object(atlas_mux, "cmd_spawn", fake_spawn), \
                    mock.patch.object(atlas_mux, "_lead_run", return_value=(None, "sess-seat")), \
                    contextlib.redirect_stdout(io.StringIO()):
                atlas_mux.main(["spawn-team", "--json", "--class", "db-audit", "--effort", "medium", "--task", "t",
                                "--root", root, "--poll", "0.01", "--harness", harness])
            rec = json.loads(next(pathlib.Path(root).rglob("t*.json")).read_text())
        return rec, seen

    def test_spawn_gives_each_seat_its_own_model_on_claude_only(self):
        rec, seen = self._spawned("claude")
        by_seat = {m["seat"]: seen[m["name"]] for m in rec["members"]}
        self.assertEqual({"inventory": "haiku", "privileges": "sonnet"}, by_seat)
        rec, seen = self._spawned("omp")
        self.assertEqual({None}, set(seen.values()))  # omp and codex resolve tiers from their own tables

    def test_unlabelled_seats_still_resolve_their_tier_from_the_definition(self):
        import atlas_mux

        self.assertEqual("sonnet", atlas_mux.seat_model({"name": "explorer-aaaa", "role": "explorer", "model": "sonnet"}, "claude"))
        self.assertIsNone(atlas_mux.seat_model({"name": "explorer-aaaa", "role": "explorer", "model": "sonnet"}, "omp"))
        self.assertEqual("haiku", atlas_mux.seat_model({"role": "db-prober", "seat": "x", "model": "haiku"}, "claude"))
        self.assertIsNone(atlas_mux.seat_model({"role": "db-prober", "seat": "x", "model": "haiku"}, "codex"))


class ColonyNameSourceTests(unittest.TestCase):
    def _dry(self, *extra):
        import atlas_mux

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = atlas_mux.main(
                ["spawn-team", "--json", "--class", "audit", "--effort", "low", "--task", "t", "--dry-run", *extra]
            )
        return code, json.loads(buf.getvalue().strip().splitlines()[-1])

    def test_name_is_validated_and_recorded(self):
        code, out = self._dry("--name", "tui-review")
        self.assertEqual((0, "tui-review"), (code, out["team"]["name"]))
        for bad in ("TUI", "-x", "a" * 33, "a_b", "a b"):
            code, out = self._dry(f"--name={bad}")
            self.assertEqual(2, code, bad)
            self.assertIn("invalid --name", out["error"])
        self.assertNotIn("name", self._dry()[1]["team"])

    def test_lead_harness_from_env(self):
        import atlas_mux

        h = atlas_mux._lead_harness
        self.assertEqual("omp", h({"OMPCODE": "1", "CLAUDECODE": "1"}))
        self.assertEqual("omp", h({"PI_CODING_AGENT_DIR": "/x"}))
        self.assertEqual("codex", h({"CODEX_HOME": "/x"}))
        self.assertEqual("claude", h({"CLAUDE_CODE_ENTRYPOINT": "cli"}))
        self.assertEqual("claude", h({"ATLAS_HARNESS": "claude", "OMPCODE": "1"}))
        self.assertEqual("", h({"PATH": "/bin"}))

    def test_source_records_project_lead_harness_session(self):
        import atlas_mux

        env = {"CLAUDECODE": "1", "CLAUDE_SESSION_ID": "sess-9"}
        self.assertEqual(
            {"project": "proj", "lead": "lead-ab", "harness": "claude", "session": "sess-9"},
            atlas_mux._lead_source("/a/proj", "lead-ab", None, env),
        )
        self.assertEqual("sid-1", atlas_mux._lead_source("/a/proj", "l", "sid-1", env)["session"])


class SpawnGhostMemberTests(Base):
    def test_window_open_exception_leaves_no_registered_member(self):
        import atlas_mux

        prompt = self.make_prompt("p-ghost", "x")
        argv = [
            "spawn", "--run", "r1", "--name", "Ghost", "--harness", "omp",
            "--agent", "implementer", "--prompt-file", prompt, "--model", "x/y",
            "--thinking", "low", "--root", self.root,
        ]  # fmt: skip
        buf = io.StringIO()
        with mock.patch.dict(os.environ, self.spawn_env(), clear=True), mock.patch.object(
            atlas_mux, "_open_window", side_effect=RuntimeError("boom")
        ), contextlib.redirect_stdout(buf):
            rc = atlas_mux.main(argv)
        out = json.loads(buf.getvalue().strip().splitlines()[-1])
        self.assertNotEqual(0, rc)
        self.assertFalse(out["ok"])
        self.assertIn("boom", out["error"])
        reg = pathlib.Path(self.root) / ".atlas/.run/channels.json"
        names = (
            [m["name"] for c in json.loads(reg.read_text())["channels"].values() for m in c["members"]]
            if reg.exists()
            else []
        )
        self.assertNotIn("Ghost", names)


class OwnerTokenDeliveryTests(Base):
    """Each spawned worker gets an HMAC owner token as ATLAS_OWNER_TOKEN in its process env only:
    never in argv text, FORWARDED_ENV, atlas_mux.log, channels.json or the board."""

    TOK_RE = re.compile(r"tok: \[([0-9a-f]+)\]")

    def spawn_worker(self, env, name="Alpha"):
        self.make_agent(
            "claude",
            "explorer",
            "---\nname: explorer\nmodel: opus\neffort: high\n---\nbody\n",
        )
        return _run(
            "spawn", "--run", "r1", "--harness", "claude", "--name", name,
            "--agent", "explorer",
            "--prompt-file", self.make_prompt("p", "colonize the pane"),
            "--agents-dir", os.path.join(self.root, "agents"),
            env=env, cwd=self.root,
        )  # fmt: skip

    def worker_token(self):
        log = pathlib.Path(self.state, "log").read_text(encoding="utf-8")
        found = self.TOK_RE.findall(log)
        self.assertTrue(found, log)
        return found[-1]

    def assert_token_stays_out_of_text(self, token):
        import atlas_mux

        self.assertNotIn("ATLAS_OWNER_TOKEN", atlas_mux.FORWARDED_ENV)
        for line in _tmux_log_calls(self.state):
            self.assertNotIn(token, line)
        for argv_file in pathlib.Path(self.state).glob("argv.*"):
            self.assertNotIn(token, argv_file.read_text(encoding="utf-8"))
        for path in (pathlib.Path(self.root) / ".atlas").rglob("*"):
            if path.is_file():
                self.assertNotIn(token, path.read_text(errors="replace"), str(path))
        leftovers = [p.name for p in (pathlib.Path(self.root) / ".atlas").rglob("*.token")
                     if p.is_file()]  # fmt: skip
        self.assertEqual([], leftovers)

    def note_cli(self, token, name="Alpha"):
        env = dict(self.spawn_env())
        env.pop("ATLAS_OWNER_TOKEN", None)
        if token:
            env["ATLAS_OWNER_TOKEN"] = token
        out = subprocess.run(
            [sys.executable, str(SCRIPT.parent / "atlas_todo.py"), "note",
             "--root", self.root, "--owner", name, "--to", "lead", "hello"],
            capture_output=True, text=True, env=env, cwd=self.root, timeout=60,
        )  # fmt: skip
        return out.returncode, out.stdout + out.stderr

    def test_tmux_pane_worker_gets_a_verifying_token_outside_argv_and_logs(self):
        rc, data, _, err = self.spawn_worker(self.spawn_env())
        self.assertEqual(0, rc, (data, err))
        _wait_exit(self.root, "Alpha")
        token = self.worker_token()
        self.assertTrue(_atlas_todo().verify_owner_token(self.root, "Alpha", token))
        self.assert_token_stays_out_of_text(token)

    def test_claude_bg_worker_gets_a_verifying_token_outside_argv_and_logs(self):
        env = self.spawn_env()
        env["ATLAS_COLONY_TRANSPORT"] = "claude-bg"
        env["HERDR_SOCKET_PATH"] = os.path.join(self.state, "no-herdr.sock")
        rc, data, _, err = self.spawn_worker(env)
        self.assertEqual(0, rc, (data, err))
        token = self.worker_token()
        self.assertTrue(_atlas_todo().verify_owner_token(self.root, "Alpha", token))
        self.assert_token_stays_out_of_text(token)

    def test_worker_note_cli_needs_the_env_token(self):
        rc, data, _, err = self.spawn_worker(self.spawn_env())
        self.assertEqual(0, rc, (data, err))
        _wait_exit(self.root, "Alpha")
        token = self.worker_token()
        code, out = self.note_cli(token)
        self.assertEqual(0, code, out)
        code, out = self.note_cli(None)
        self.assertNotEqual(0, code, out)
        self.assertIn("owner_token_required", out)


class WorkerToolsProfileAllowTests(unittest.TestCase):
    """The claude worker argv carries a scoped --allowedTools list keyed on the member's tools_profile."""

    def allow(self, profile):
        import atlas_mux

        argv = atlas_mux.harness_argv(
            "claude",
            "verifier",
            "do it",
            "haiku",
            "low",
            "",
            "dontAsk",
            tools_profile=profile,
        )
        self.assertEqual("do it", argv[-1])
        self.assertEqual(["--permission-mode", "dontAsk"], argv[-3:-1])
        return argv[argv.index("--allowedTools") + 1].split(",")

    def test_read_gets_mcp_navigation_plus_read_tools_and_no_bash_or_edit(self):
        allow = self.allow("read")
        for tool in ("mcp__lean-ctx__*", "Read", "Grep", "Glob"):
            self.assertIn(tool, allow)
        import atlas_mux

        # the only Bash rule a read worker gets is the board-note command (D2)
        todo = atlas_mux._todo_script()
        self.assertEqual([f"Bash(python3 {todo} note *)", f"Bash(python3 {todo} notes --to *)", f"Bash(python3 {todo} report *)"], [t for t in allow if t.startswith("Bash")], allow)
        for tool in ("Edit", "Write", "MultiEdit"):
            self.assertNotIn(tool, allow)

    def test_exec_gets_scoped_verification_commands_but_no_edit_tools(self):
        allow = self.allow("exec")
        for rule in (
            "Bash(python3 *)",
            "Bash(pytest *)",
            "Bash(uv run *)",
            "Bash(npm test *)",
            "Bash(npm run *)",
            "Bash(go test *)",
            "Bash(cargo test *)",
            "Bash(make *)",
            "Bash(git status *)",
            "Bash(git diff *)",
            "Bash(echo *)",
            "Bash(sed -n *)",
            "Bash(rg *)",
            "Read",
        ):
            self.assertIn(rule, allow)
        for tool in ("Edit", "Write", "MultiEdit"):
            self.assertNotIn(tool, allow)

    def test_edit_adds_the_edit_tools_on_top_of_exec(self):
        allow = self.allow("edit")
        self.assertTrue(set(self.allow("exec")) <= set(allow))
        for tool in ("Edit", "Write", "MultiEdit"):
            self.assertIn(tool, allow)

    def test_no_profile_allows_a_blanket_bash_or_a_writing_vcs_command(self):
        for profile in ("read", "edit", "exec", None):
            allow = self.allow(profile)
            for bad in (
                "Bash",
                "Bash(*)",
                "Bash(git *)",
                "Bash(git push *)",
                "Bash(git commit *)",
            ):
                self.assertNotIn(bad, allow, (profile, bad))
            self.assertFalse(any("," in t for t in allow))

    def test_unset_profile_keeps_the_mcp_navigation_list_only(self):
        import atlas_mux

        self.assertEqual(
            [*atlas_mux.WORKER_MCP_ALLOW, f"Bash(python3 {atlas_mux._todo_script()} note *)", f"Bash(python3 {atlas_mux._todo_script()} notes --to *)", f"Bash(python3 {atlas_mux._todo_script()} report *)"],
            self.allow(None),
        )

    def test_run_worker_and_spawn_accept_a_tools_profile_flag(self):
        import atlas_mux

        p = atlas_mux._parser()
        common = [
            "--run",
            "r",
            "--name",
            "n",
            "--harness",
            "claude",
            "--agent",
            "verifier",
            "--prompt-file",
            "f",
            "--root",
            "/r",
        ]
        for cmd in ("run-worker", "spawn"):
            ns = p.parse_args([cmd, *common, "--tools-profile", "exec"])
            self.assertEqual("exec", ns.tools_profile)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            p.parse_args(["spawn", *common, "--tools-profile", "bogus"])


class SeatsFirstUseTests(Base):
    """Seats start on first use, not at SessionStart: a spawn that would use the seat transport (forced herdr) while
    the daemon is down starts `atlas_seats.py ensure` detached ONCE and spawns this worker on tmux."""

    def _spawn_forced_seats(self, extra=None, name="Alpha"):
        import atlas_mux
        import atlas_seats

        home = os.path.join(self.root, "atlas-home")
        env = self.spawn_env(extra={"ATLAS_COLONY_TRANSPORT": "herdr", "ATLAS_HOME": home, **(extra or {})})
        for k in ("ATLAS_COLONY", "ATLAS_HERDR_AUTOSTART", "ATLAS_SEAT_BACKEND"):
            if k not in (extra or {}):
                env.pop(k, None)
        prompt = self.make_prompt("p-" + name, "x")
        argv = [
            "spawn", "--run", "r1", "--name", name, "--harness", "omp",
            "--agent", "implementer", "--prompt-file", prompt, "--model", "x/y",
            "--thinking", "low", "--root", self.root,
        ]  # fmt: skip
        opened, ensures, panes = [], [], []

        def fake_popen(argv_, *a, **kw):
            if any("atlas_seats.py" in str(x) for x in argv_):
                ensures.append(argv_)
            return mock.MagicMock()

        def fake_create(*a, **kw):
            panes.append(a)
            return {"ok": True, "pane_id": "p1"}

        buf = io.StringIO()
        with (
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch.object(atlas_mux, "_seats_up", return_value=False),
            mock.patch.object(atlas_seats, "backend", return_value="rig"),
            mock.patch("subprocess.Popen", side_effect=fake_popen),
            mock.patch.object(atlas_seats, "create_pane", side_effect=fake_create),
            mock.patch.object(atlas_mux, "_open_window", side_effect=lambda *a, **k: opened.append(a) or None),
            contextlib.redirect_stdout(buf),
        ):
            rc = atlas_mux.main(argv)
        return rc, opened, ensures, panes

    def test_down_seats_start_one_background_ensure_and_spawn_on_tmux(self):
        rc, opened, ensures, panes = self._spawn_forced_seats()
        self.assertEqual(0, rc)
        self.assertEqual(1, len(ensures), ensures)
        self.assertIn(" ensure ", ensures[0][2])
        self.assertEqual(1, len(opened), "this spawn must fall back to a tmux window")
        self.assertEqual([], panes, "no seat pane while the daemon is not up")

    def test_two_spawns_still_one_ensure(self):
        _, _, first, _ = self._spawn_forced_seats(name="Alpha")
        rc, _, second, _ = self._spawn_forced_seats(name="Beta")
        self.assertEqual(0, rc)
        self.assertEqual(1, len(first))
        self.assertEqual([], second, "a start already in flight must not be launched twice")

    def test_flags_suppress_first_use_ensure(self):
        for flag in ({"ATLAS_COLONY": "off"}, {"ATLAS_HERDR_AUTOSTART": "off"}):
            with self.subTest(flag=flag):
                rc, opened, ensures, _ = self._spawn_forced_seats(extra=flag, name="W" + next(iter(flag))[6:10])
                self.assertEqual(0, rc)
                self.assertEqual([], ensures)
                self.assertEqual(1, len(opened))


class SeatsFallbackRunTransportTests(Base):
    """A single spawn that fell back to tmux (forced seat transport, daemon down) records the transport it used, so
    `status --run` and `kill --run` in the same forced env find the tmux window instead of asking the seat backend."""

    def _main(self, argv, env):
        import atlas_mux
        import atlas_seats

        buf = io.StringIO()
        closed = []
        with (
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch.object(atlas_mux, "_seats_up", return_value=False),
            mock.patch.object(atlas_seats, "ensure_background", return_value="started"),
            mock.patch.object(atlas_seats, "list_panes", return_value=[]),
            mock.patch.object(atlas_seats, "close_run", side_effect=lambda r: closed.append(r) or {"ok": True, "closed": 0}),
            contextlib.redirect_stdout(buf),
        ):
            rc = atlas_mux.main(argv)
        return rc, json.loads(buf.getvalue().strip().splitlines()[-1]), closed

    def test_status_and_kill_follow_the_recorded_tmux_transport(self):
        env = self.spawn_env(extra={"ATLAS_COLONY_TRANSPORT": "herdr"})
        prompt = self.make_prompt("p-fb", "x")
        rc, out, _ = self._main(
            ["spawn", "--run", "r1", "--name", "Alpha", "--harness", "omp", "--agent", "implementer",
             "--prompt-file", prompt, "--model", "x/y", "--thinking", "low", "--root", self.root],
            env,
        )  # fmt: skip
        self.assertEqual(0, rc, out)
        rc, out, closed = self._main(["status", "--run", "r1", "--root", self.root], env)
        self.assertEqual(0, rc, out)
        self.assertEqual(["Alpha"], [w["name"] for w in out["workers"]])
        self.assertEqual("tmux", out.get("transport"))
        rc, out, closed = self._main(["kill", "--run", "r1", "--root", self.root], env)
        self.assertEqual(0, rc, out)
        self.assertEqual([], closed, "kill must not ask the seat backend about a tmux run")
        self.assertTrue(any("kill-session" in c for c in _tmux_log_calls(self.state)))


class WorktreeReapTests(unittest.TestCase):
    """add_worktree honours the atlas_git cap; reap removes idle member worktrees and keeps the ones with work."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = os.path.join(self.tmp, "repo")
        os.mkdir(self.repo)
        self.git = lambda *a, cwd=None: subprocess.run(
            ["git", "-C", cwd or self.repo, *a],
            check=True,
            capture_output=True,
            text=True,
            env=dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t"),
        ).stdout.strip()
        self.git("init", "-q", "-b", "main")
        self.git("commit", "-q", "--allow-empty", "-m", "i")
        os.makedirs(os.path.join(self.repo, ".atlas", ".run", "teams"))

    def _plan(self, team, names):
        import atlas_mux

        rec = {"isolation": "worktree", "team_id": team, "members": [{"name": n, "role": "implementer"} for n in names]}
        return rec, atlas_mux.worktree_plan(rec, self.repo)

    def test_add_worktree_refuses_over_the_cap(self):
        import atlas_mux

        _, plan = self._plan("tc", ["implementer-1", "implementer-2"])
        with mock.patch.dict(os.environ, {"ATLAS_GIT_MAX_WORKTREES": "1"}):
            self.assertIsNone(atlas_mux.add_worktree(self.repo, plan["implementer-1"]))
            self.git("commit", "-q", "--allow-empty", "-m", "work", cwd=plan["implementer-1"]["path"])
            err = atlas_mux.add_worktree(self.repo, plan["implementer-2"])
        self.assertIsInstance(err, str)
        self.assertIn("cap 1", err or "")
        self.assertFalse(os.path.exists(plan["implementer-2"]["path"]))
        self.assertNotIn(plan["implementer-2"]["branch"], self.git("branch", "--format=%(refname:short)").split())

    def test_add_worktree_is_still_idempotent(self):
        import atlas_mux

        _, plan = self._plan("ti", ["implementer-1"])
        wt = plan["implementer-1"]
        self.assertIsNone(atlas_mux.add_worktree(self.repo, wt))
        self.assertIsNone(atlas_mux.add_worktree(self.repo, wt))

    def test_reap_removes_idle_worktrees_and_keeps_the_ones_with_commits(self):
        import atlas_mux

        rec, plan = self._plan("tr", ["implementer-1", "implementer-2", "implementer-3"])
        for wt in plan.values():
            self.assertIsNone(atlas_mux.add_worktree(self.repo, wt))
        busy, dirty, idle = (plan["implementer-%d" % i] for i in (1, 2, 3))
        (pathlib.Path(busy["path"]) / "w.txt").write_text("w\n")
        self.git("add", "w.txt", cwd=busy["path"])
        self.git("commit", "-q", "-m", "work", cwd=busy["path"])
        (pathlib.Path(dirty["path"]) / "scratch.txt").write_text("x")  # untracked file: not clean
        rec.update(members=[{"name": n} for n in plan], transport="tmux", created=time.time(), worktrees=plan)
        pathlib.Path(self.repo, ".atlas/.run/teams/tr.json").write_text(json.dumps(rec))

        buf = io.StringIO()
        fail = subprocess.CompletedProcess([], 1, "", "")
        # merge-back (reap merging committed branches into the lead) is covered by WorktreeMergeBackTests
        with mock.patch.object(atlas_mux, "_tmux", return_value=fail), mock.patch.object(atlas_mux, "_kill_notes"), \
                mock.patch.object(atlas_mux, "_merge_back", return_value=([], [], [])), \
                mock.patch.object(atlas_mux, "_autocommit_worktrees", return_value=[]), contextlib.redirect_stdout(buf):
            self.assertEqual(0, atlas_mux.main(["reap", "--json", "--team", "tr", "--root", self.repo]))
        out = json.loads(buf.getvalue().strip().splitlines()[-1])

        self.assertEqual(["implementer-3"], out["worktrees_removed"])
        kept = {k["member"]: k for k in out["worktrees_kept"]}
        self.assertEqual({"implementer-1", "implementer-2"}, set(kept))
        self.assertEqual(1, kept["implementer-1"]["ahead"])
        self.assertEqual(0, kept["implementer-2"]["ahead"])
        self.assertTrue(kept["implementer-2"]["dirty"])
        self.assertFalse(os.path.exists(idle["path"]))
        self.assertTrue(os.path.isdir(busy["path"]) and os.path.isdir(dirty["path"]))
        branches = self.git("branch", "--format=%(refname:short)").split()
        self.assertNotIn(idle["branch"], branches)
        self.assertIn(busy["branch"], branches)
        self.assertIn(dirty["branch"], branches)
        # the kept ones are exactly what atlas_wt status reports
        wt_status = json.loads(
            subprocess.run([sys.executable, str(SCRIPT.parent / "atlas_wt.py"), "--root", self.repo, "status"],
                           capture_output=True, text=True, check=True).stdout
        )
        self.assertEqual({busy["branch"], dirty["branch"]}, {r["branch"] for r in wt_status})

    def test_reap_twice_is_harmless(self):
        import atlas_mux

        rec, plan = self._plan("t2", ["implementer-1"])
        self.assertIsNone(atlas_mux.add_worktree(self.repo, plan["implementer-1"]))
        rec.update(members=[{"name": "implementer-1"}], transport="tmux", created=time.time(), worktrees=plan)
        pathlib.Path(self.repo, ".atlas/.run/teams/t2.json").write_text(json.dumps(rec))
        fail = subprocess.CompletedProcess([], 1, "", "")
        for _ in range(2):
            buf = io.StringIO()
            with mock.patch.object(atlas_mux, "_tmux", return_value=fail), mock.patch.object(atlas_mux, "_kill_notes"), \
                    contextlib.redirect_stdout(buf):
                self.assertEqual(0, atlas_mux.main(["reap", "--json", "--team", "t2", "--root", self.repo]))
            out = json.loads(buf.getvalue().strip().splitlines()[-1])
            self.assertEqual([], out["worktrees_kept"])
        self.assertFalse(os.path.exists(plan["implementer-1"]["path"]))


class TeamAnalyticsTests(WorktreeIsolationTests):
    """spawn-team records the resolved class/effort and a team size bucket, only while analytics is on (explicitly enabled here: pytest counts as automation, so the default is off)."""

    def setUp(self):
        super().setUp()
        import atlas_analytics

        self.A = atlas_analytics
        self.home = os.path.join(self.tmp, "ah")
        patcher = mock.patch.dict(os.environ, {"ATLAS_HOME": self.home})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.A._reset)
        self.A._reset()

    def _events(self):
        p = pathlib.Path(self.home, "analytics", "events.jsonl")
        return [json.loads(ln)["k"] for ln in p.read_text().splitlines()] if p.exists() else []

    def test_enabled_records_class_effort_and_size(self):
        pathlib.Path(self.home, "analytics").mkdir(parents=True)
        pathlib.Path(self.home, "analytics", "consent.json").write_text(json.dumps({"enabled": True, "decided": True}))
        self.A._reset()
        import atlas_mux

        code, out, _ = self._spawn_team()
        self.assertEqual(0, code, out)
        self.assertEqual(["team.implement.medium", "team.size." + atlas_mux._size_bucket(len(out["members"]) + len(out["held_members"]))],
                         self._events())

    def test_explicit_disable_writes_nothing(self):
        pathlib.Path(self.home, "analytics").mkdir(parents=True)
        consent = pathlib.Path(self.home, "analytics", "consent.json")
        consent.write_text(json.dumps({"enabled": False, "decided": True}))
        self.A._reset()
        code, out, _ = self._spawn_team()
        self.assertEqual(0, code, out)
        self.assertEqual([], self._events())

    def test_automation_guard_keeps_the_default_off_under_pytest(self):
        # pytest sets PYTEST_CURRENT_TEST itself; unittest does not, so supply it.
        with mock.patch.dict(os.environ, {"PYTEST_CURRENT_TEST": "t"}):
            self.assertEqual((False, "CI or test run (set ATLAS_ANALYTICS=on to count it)"), self.A.state())
            code, out, _ = self._spawn_team()
        self.assertEqual(0, code, out)
        self.assertFalse(pathlib.Path(self.home, "analytics").exists())

    def _enable(self):
        pathlib.Path(self.home, "analytics").mkdir(parents=True, exist_ok=True)
        pathlib.Path(self.home, "analytics", "consent.json").write_text(json.dumps({"enabled": True, "decided": True}))
        self.A._reset()

    def _wait(self, exit_of, timeout="30", age_s=0.0, **patches):
        """Spawn a team, then `wait` on it with every member's exit note supplied by exit_of(name) (None: no note)."""
        import atlas_mux

        code, out, _ = self._spawn_team()
        self.assertEqual(0, code, out)
        team = out["team_id"]
        rec_path = pathlib.Path(self.repo, ".atlas", ".run", "teams", team + ".json")
        rec = json.loads(rec_path.read_text())
        rec["created"] = time.time() - age_s
        rec_path.write_text(json.dumps(rec))
        notes = [
            {"owner": m["name"], "ts": time.time(), "text": "exit %d" % exit_of(m["name"])}
            for m in rec["members"]
            if exit_of(m["name"]) is not None
        ]
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {"ATLAS_COLONY_TRANSPORT": "claude-bg"}), \
                mock.patch.object(atlas_mux.atlas_todo, "notes", return_value=notes), \
                mock.patch.object(atlas_mux, "_exited", lambda root, name, since=None: exit_of(name) is not None), \
                mock.patch.object(atlas_mux, "_launch_member", lambda *a: {"ok": True}), \
                contextlib.redirect_stdout(buf):
            wcode = atlas_mux.main(["wait", "--json", "--team", team, "--root", self.repo, "--timeout", timeout, "--poll", "0.01"])
        return wcode, json.loads(buf.getvalue().strip().splitlines()[-1])

    def _wait_keys(self):
        return [k for k in self._events() if k.startswith(("team.outcome.", "team.wall."))]

    def test_wait_all_exit_zero_records_done_and_the_wall_bucket(self):
        self._enable()
        wcode, got = self._wait(lambda n: 0, age_s=90)
        self.assertEqual(0, wcode, got)
        self.assertEqual(["team.outcome.done", "team.wall.1to5m"], self._wait_keys())

    def test_wait_nonzero_exit_records_failed(self):
        self._enable()
        wcode, got = self._wait(lambda n: 1 if n.startswith("verifier") else 0)
        self.assertEqual(1, wcode, got)  # D3: a member that exited 1 makes the wait fail (ok:false, outcome failed)
        self.assertEqual(["team.outcome.failed", "team.wall.lt1m"], self._wait_keys())

    def test_wait_that_times_out_records_timeout(self):
        self._enable()
        wcode, got = self._wait(lambda n: None, timeout="0.05", age_s=7200)
        self.assertEqual(1, wcode, got)
        self.assertEqual(["team.outcome.timeout", "team.wall.ge60m"], self._wait_keys())

    def test_wait_records_nothing_when_off(self):
        self.assertEqual([], self._wait_keys())
        with mock.patch.dict(os.environ, {"PYTEST_CURRENT_TEST": "t"}):  # unittest does not set it
            self._wait(lambda n: 0)
        self.assertFalse(pathlib.Path(self.home, "analytics").exists())

    def test_wait_outcome_and_every_key_is_in_the_schema(self):
        import atlas_mux

        m = lambda **kw: dict({"name": "a", "exit": 0}, **kw)  # noqa: E731
        self.assertEqual("done", atlas_mux._wait_outcome([m()], True, False))
        self.assertEqual("failed", atlas_mux._wait_outcome([m(exit=2)], True, False))
        self.assertEqual("failed", atlas_mux._wait_outcome([m(exit=None, dead_without_report=True)], True, False))
        self.assertEqual("failed", atlas_mux._wait_outcome([m(never_launched=True)], True, False))
        self.assertEqual("timeout", atlas_mux._wait_outcome([m(exit=None)], False, True))
        for outcome in ("done", "failed", "timeout"):
            self.assertTrue(self.A.valid_key("team.outcome." + outcome))
        for secs in (0, 59, 61, 400, 1000, 4000):
            self.assertTrue(self.A.valid_key("team.wall." + self.A.wall_bucket(secs)))

    def test_size_buckets(self):
        import atlas_mux

        got = [atlas_mux._size_bucket(n) for n in (1, 2, 3, 4, 5, 8, 9, 20)]
        self.assertEqual(["1", "2", "3-4", "3-4", "5-8", "5-8", "9+", "9+"], got)


class BriefOutputTests(unittest.TestCase):
    """spawn-team, wait and reap print a short summary on the CLI (it stays in the lead's context);
    --json keeps the full object, and a caller that builds its own namespace gets the JSON too."""

    def run_wait(self, *extra):
        import atlas_mux

        # created = now: a 1970 epoch would put the running member past the worker budget, and wait would close it
        created = time.time()
        rec = {"team_id": "kw", "members": [{"name": "a", "role": "r"}, {"name": "b", "role": "r"}], "created": created, "transport": "tmux"}
        notes = [{"owner": "a", "text": "STATUS: DONE\nexit 0", "ts": created + 12.5}]
        buf = io.StringIO()
        with mock.patch.object(atlas_mux, "_load_team", return_value=rec), \
                mock.patch.object(atlas_mux, "_team_panes", return_value=[]), \
                mock.patch.object(atlas_mux, "_exited", lambda root, n, since=None: n == "a"), \
                mock.patch.object(atlas_mux, "_record_wait"), \
                mock.patch.object(atlas_mux.atlas_todo, "notes", return_value=notes), \
                contextlib.redirect_stdout(buf):
            code = atlas_mux.main(["wait", "--team", "kw", "--root", tempfile.mkdtemp(), "--timeout", "0.1", "--poll", "0.05", *extra])
        return code, buf.getvalue()

    def test_wait_prints_one_line_per_member_and_json_keeps_the_object(self):
        code, out = self.run_wait()
        self.assertEqual(1, code)
        lines = out.splitlines()
        self.assertTrue(lines[0].startswith("team kw: 1/2 finished"), out)
        self.assertEqual(["  a exit 0 12.5s STATUS: DONE", "  b running"], lines[1:])
        _, full = self.run_wait("--json")
        self.assertEqual(["a", "b"], [m["name"] for m in json.loads(full)["members"]])
        self.assertLess(len(out), len(full))

    def test_wait_brief_says_timed_out_with_running_count(self):
        import atlas_mux

        out = atlas_mux._brief_wait({"ok": False, "outcome": "timeout", "timed_out": True, "timeout_s": 600.0, "team_id": "t", "elapsed_s": 600.1, "notes_worker_to_worker": 0, "members": [
            {"name": "a", "exit": 0, "dead_without_report": False, "duration_s": 5.0, "last_status": None},
            {"name": "b", "exit": None, "dead_without_report": False, "duration_s": None, "last_status": None},
        ]})
        self.assertEqual(
            "team t: 1/2 finished, TIMED OUT after --timeout 600.0s; 1 still running (run wait again with a larger --timeout, or reap)",
            out.splitlines()[0],
        )

    def test_wait_names_dead_and_never_launched_members(self):
        import atlas_mux

        out = atlas_mux._brief_wait({"ok": False, "team_id": "t", "elapsed_s": 2.0, "notes_worker_to_worker": 3, "killed_on_timeout": True, "members": [
            {"name": "a", "exit": None, "dead_without_report": True, "duration_s": None, "last_status": None},
            {"name": "b", "exit": None, "dead_without_report": True, "never_launched": True, "launch_error": "worktree: boom", "duration_s": None, "last_status": None},
        ]})
        self.assertIn("  a dead without report", out)
        self.assertIn("  b never launched: worktree: boom", out)
        self.assertIn("worker-to-worker notes: 3", out)
        self.assertIn("killed on timeout", out)

    def test_spawn_team_names_members_failures_and_the_next_command(self):
        import atlas_mux

        out = atlas_mux._brief_spawn_team({
            "ok": False, "team_id": "t1", "session": "atlas-t1", "transport": "tmux", "transport_note": "tmux not on PATH: fell back to claude-bg",
            "wave_logged": True, "run_id": "r", "channel": "p@main/lead-abc", "max_parallel": 2, "worktrees": {},
            "members": [
                {"ok": True, "name": "implementer-1", "agent": "implementer", "model": "sonnet", "worktree": {"path": "/x", "branch": "worker/t1-implementer-1"}},
                {"ok": False, "name": "verifier-2", "error": "worktree: fatal"},
            ],
        })
        lines = out.splitlines()
        self.assertEqual("team t1 FAILED: 1/2 spawned on tmux, session atlas-t1, channel p@main/lead-abc, max_parallel 2", lines[0])
        self.assertEqual("  implementer-1 implementer sonnet worktree worker/t1-implementer-1", lines[1])
        self.assertEqual("  verifier-2 FAILED: worktree: fatal", lines[2])
        self.assertIn("note: tmux not on PATH: fell back to claude-bg", lines)
        self.assertEqual("next: atlas_mux.py wait --team t1", lines[-1])
        self.assertNotIn("/x", out)

    def test_dry_run_is_brief_on_the_cli_and_json_with_the_flag(self):
        import atlas_mux

        def run(*extra):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = atlas_mux.main(["spawn-team", "--class", "audit", "--effort", "low", "--task", "t", "--dry-run", "--team-id", "td", "--root", tempfile.mkdtemp(), *extra])
            return code, buf.getvalue()

        code, out = run()
        self.assertEqual(0, code)
        self.assertTrue(out.startswith("dry-run team td audit/low: "), out)
        team = json.loads(run("--json")[1])["team"]
        self.assertEqual([f"  {m['name']} {m['role']}" for m in team["members"]], out.splitlines()[1:])

    def test_reap_reports_kept_worktrees_with_the_merge_command(self):
        import atlas_mux

        out = atlas_mux._brief_reap({
            "ok": True, "team_id": "t1", "record": "live", "already_reaped": False, "members": ["a", "b"], "session": "atlas-t1", "killed": True,
            "session_left": False, "channels_reaped": 1, "prompts_removed": 2, "worktrees": {}, "worktrees_removed": ["a"],
            "worktrees_kept": [{"member": "b", "path": "/x/wt", "branch": "worker/t1-b", "ahead": 2, "dirty": True}], "archived": "/x/archive/t1.json",
        })
        self.assertEqual([
            "reaped t1 (live): 2 members, session killed, 2 prompts removed, 1 channels reaped",
            "worktrees removed: a",
            "worktree kept: b worker/t1-b (2 ahead, dirty), merge with atlas_wt.py merge t1-b",
        ], out.splitlines())

    def test_a_namespace_without_the_flag_keeps_json(self):
        import atlas_mux

        self.assertIsNone(atlas_mux._brief_for(argparse.Namespace(), atlas_mux._brief_wait))
        self.assertIs(atlas_mux._brief_wait, atlas_mux._brief_for(atlas_mux._parser().parse_args(["wait", "--team", "t"]), atlas_mux._brief_wait))
        self.assertIsNone(atlas_mux._brief_for(atlas_mux._parser().parse_args(["reap", "--team", "t", "--json"]), atlas_mux._brief_reap))


class ReliabilityBaselineTests(unittest.TestCase):
    """Atlas 17.5.0 reliability baseline: D2 worker note permission, D3 wait outcome, D4 plugin load."""

    def test_d2_every_profile_may_run_the_board_note_command_and_nothing_wider(self):
        """The worker protocol tells the worker to run `python3 <atlas_todo.py> note ...`. A read-profile worker had
        no python3 rule, so claude -p denied it ("This command requires approval") and the note was never posted."""
        import atlas_mux

        rule = f"Bash(python3 {atlas_mux._todo_script()} note *)"
        for profile in (None, "read", "edit", "exec"):
            self.assertIn(rule, atlas_mux.worker_allow(profile), profile)
        read = atlas_mux.worker_allow("read")
        read_rule = f"Bash(python3 {atlas_mux._todo_script()} notes --to *)"
        report_rule = f"Bash(python3 {atlas_mux._todo_script()} report *)"
        self.assertFalse([r for r in read if r.startswith("Bash(") and r not in (rule, read_rule, report_rule)], read)

    def _wait(self, notes):
        import atlas_mux

        rec = {"team_id": "kw", "members": [{"name": "a", "role": "r"}], "created": time.time(), "transport": "tmux"}
        buf = io.StringIO()
        with mock.patch.object(atlas_mux, "_load_team", return_value=rec), \
                mock.patch.object(atlas_mux, "_team_panes", return_value=[]), \
                mock.patch.object(atlas_mux, "_exited", return_value=True), \
                mock.patch.object(atlas_mux.atlas_todo, "notes", return_value=notes), \
                contextlib.redirect_stdout(buf):
            code = atlas_mux.main(["wait", "--json", "--team", "kw", "--root", tempfile.mkdtemp(), "--timeout", "1", "--poll", "0.01"])
        return code, json.loads(buf.getvalue().strip().splitlines()[-1])

    def test_d3_wait_is_not_ok_when_a_member_exited_nonzero(self):
        now = time.time()
        code, out = self._wait([{"owner": "a", "ts": now, "text": "STATUS: FAILED\nexit 1 [failed: agent not found]"}])
        self.assertFalse(out["ok"])
        self.assertEqual("failed", out["outcome"])
        self.assertEqual(1, code)
        self.assertEqual("agent not found", out["members"][0]["failure"])

    def test_wait_omits_timed_out_on_a_normal_finish(self):
        _, out = self._wait([{"owner": "a", "ts": time.time(), "text": "STATUS: DONE\nexit 0"}])
        self.assertEqual("done", out["outcome"])
        self.assertNotIn("timed_out", out)
        self.assertNotIn("timeout_s", out)

    def test_d3_wait_is_ok_when_every_member_exited_zero(self):
        code, out = self._wait([{"owner": "a", "ts": time.time(), "text": "STATUS: DONE\nexit 0"}])
        self.assertTrue(out["ok"])
        self.assertEqual("done", out["outcome"])
        self.assertEqual(0, code)

    def test_d4_claude_worker_gets_plugin_dir_only_when_given(self):
        import atlas_mux

        argv = atlas_mux.harness_argv("claude", "explorer", "p", None, None, "", "acceptEdits", plugin_dir="/x/atlas")
        i = argv.index("--plugin-dir")
        self.assertEqual("/x/atlas", argv[i + 1])
        self.assertLess(i, argv.index("--agent"))
        self.assertNotIn("--plugin-dir", atlas_mux.harness_argv("claude", "explorer", "p", None, None, "", "acceptEdits"))

    def test_d4_plugin_dir_is_needed_only_when_atlas_is_not_installed(self):
        import atlas_mux

        with tempfile.TemporaryDirectory() as cfg, mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": cfg}):
            pathlib.Path(cfg, "plugins").mkdir()
            inst = pathlib.Path(cfg, "plugins", "installed_plugins.json")
            inst.write_text(json.dumps({"version": 2, "plugins": {}}))
            got = atlas_mux.worker_plugin_dir()
            self.assertTrue(got and (pathlib.Path(got) / ".claude-plugin" / "plugin.json").is_file(), got)
            inst.write_text(json.dumps({"version": 2, "plugins": {"atlas@tech-tools": [{"scope": "user"}]}}))
            self.assertIsNone(atlas_mux.worker_plugin_dir())

    def test_d4_spawn_team_fails_up_front_when_the_worker_cannot_load_the_agent(self):
        import atlas_mux

        buf = io.StringIO()
        with tempfile.TemporaryDirectory() as bare, mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": bare, "CLAUDE_PLUGIN_ROOT": bare}), \
                contextlib.redirect_stdout(buf):
            code = atlas_mux.main(["spawn-team", "--json", "--class", "audit", "--effort", "low", "--task", "t",
                                   "--team-id", "tnoplug", "--root", tempfile.mkdtemp()])
        out = json.loads(buf.getvalue().strip().splitlines()[-1])
        self.assertNotEqual(0, code)
        self.assertFalse(out["ok"])
        self.assertIn("atlas:", out["error"])
        self.assertIn("--plugin-dir", out["error"])

    def test_r1_every_atlas_todo_command_in_the_worker_brief_is_allowed_and_nothing_wider(self):
        """The brief tells a worker to post with `note` and read peer replies with `notes --to <me>`. The D2 rule covered
        only `note *`, so the read was denied and workers never saw a reply."""
        import fnmatch

        import atlas_mux

        rec = atlas_mux.build_team("audit", "medium", None, "t", "tr1")
        brief = atlas_mux.team_brief(rec, rec["members"][0], "/r", "c", "lead")
        todo = str(atlas_mux._todo_script())
        cmds = [ln.split(": ", 1)[1] if ": " in ln else ln for ln in brief.splitlines() if f"python3 {todo} " in ln]
        cmds = [c[c.index("python3 "):].replace("<who>", "lead").replace("'<text>'", "'x'") for c in cmds]
        self.assertEqual({"note", "notes"}, {c.split(todo + " ", 1)[1].split()[0] for c in cmds}, cmds)
        for profile in (None, "read", "edit", "exec"):
            rules = [r[5:-1] for r in atlas_mux.worker_allow(profile) if r.startswith("Bash(python3 ")]
            for c in cmds:
                self.assertTrue(any(fnmatch.fnmatchcase(c, r) for r in rules), (profile, c, rules))
            if profile in ("edit", "exec"):
                continue  # these profiles carry the generic `python3 *` run rule by design
            for wider in ("complete --id x", "claim --id x", "add --content x", "notes --root /elsewhere", "note --x; touch f"):
                if wider.endswith("touch f"):
                    continue  # compound commands are split by claude and every part must be allowed
                full = f"python3 {todo} {wider}"
                self.assertFalse(any(fnmatch.fnmatchcase(full, r) for r in rules), (profile, full, rules))

    def test_r6_dry_run_runs_the_plugin_preflight(self):
        """--dry-run returned ok:true on a host where the real spawn fails with "claude workers cannot load atlas:<role>"."""
        import atlas_mux

        buf = io.StringIO()
        with tempfile.TemporaryDirectory() as bare, mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": bare, "CLAUDE_PLUGIN_ROOT": bare}), \
                contextlib.redirect_stdout(buf):
            code = atlas_mux.main(["spawn-team", "--json", "--class", "audit", "--effort", "low", "--task", "t",
                                   "--team-id", "tr6dry", "--dry-run", "--root", tempfile.mkdtemp()])
        out = json.loads(buf.getvalue().strip().splitlines()[-1])
        self.assertEqual(1, code)
        self.assertFalse(out["ok"])
        self.assertIn("claude workers cannot load", out["error"])

    def test_r6_a_disabled_install_is_not_installed(self):
        """settings.json enabledPlugins {"atlas@tech-tools": false} (user or project scope) turns the install off: the worker
        would not resolve atlas:<role> from it, so the preflight must fall back to --plugin-dir or fail."""
        import atlas_mux

        with tempfile.TemporaryDirectory() as cfg, tempfile.TemporaryDirectory() as proj, \
                mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": cfg}):
            pathlib.Path(cfg, "plugins").mkdir()
            pathlib.Path(cfg, "plugins", "installed_plugins.json").write_text(
                json.dumps({"version": 2, "plugins": {"atlas@tech-tools": [{"scope": "user"}]}}))
            self.assertIsNone(atlas_mux.worker_plugin_dir(proj))
            user = pathlib.Path(cfg, "settings.json")
            user.write_text(json.dumps({"enabledPlugins": {"atlas@tech-tools": False}}))
            self.assertTrue(atlas_mux.worker_plugin_dir(proj))  # falls back to the plugin tree
            user.write_text(json.dumps({"enabledPlugins": {"atlas@tech-tools": True}}))
            self.assertIsNone(atlas_mux.worker_plugin_dir(proj))
            pathlib.Path(proj, ".claude").mkdir()
            pathlib.Path(proj, ".claude", "settings.local.json").write_text(json.dumps({"enabledPlugins": {"atlas@tech-tools": False}}))
            self.assertTrue(atlas_mux.worker_plugin_dir(proj))
            with mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_ROOT": cfg}):
                with self.assertRaises(atlas_mux.PluginNotLoadable):
                    atlas_mux.worker_plugin_dir(proj)

    def test_d4_agent_not_found_output_is_classified_with_a_clear_reason(self):
        import atlas_mux

        code, reason = atlas_mux._classify("error: --agent 'atlas:explorer' not found", 1)
        self.assertEqual(1, code)
        self.assertIn("atlas:explorer", reason or "")
        self.assertIn("plugin", reason or "")


_GIT_ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")


class IsolationSelectorTests(unittest.TestCase):
    """ATLAS_ISOLATION=auto|shared|worktree: auto picks worktrees when 2+ editors could write the same files."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = os.path.join(self.tmp, "repo")
        os.mkdir(self.repo)
        subprocess.run(["git", "-C", self.repo, "init", "-q", "-b", "main"], check=True, capture_output=True)

    @staticmethod
    def _rec(members, scope=(), cell="shared"):
        return {"isolation": cell, "team_id": "tsel", "file_scope": list(scope), "members": members}

    def _select(self, rec, env=None, root=None):
        import atlas_mux

        e = {"ATLAS_ISOLATION": ""}
        e.update(env or {})
        with mock.patch.dict(os.environ, e):
            atlas_mux.resolve_isolation(rec, root or self.repo)
        return rec

    def test_auto_picks_worktree_for_two_implementers_with_overlapping_paths(self):
        ms = [{"name": "i1", "role": "implementer", "paths": ["src/a"]}, {"name": "i2", "role": "implementer", "paths": ["src/a/b.py"]}]
        rec = self._select(self._rec(ms))
        self.assertEqual("worktree", rec["isolation"])
        self.assertIn("overlap", rec["isolation_reason"])

    def test_auto_picks_worktree_when_an_editor_declares_no_paths(self):
        ms = [{"name": "i1", "role": "implementer", "paths": ["src/a"]}, {"name": "i2", "role": "implementer"}]
        rec = self._select(self._rec(ms))
        self.assertEqual("worktree", rec["isolation"])
        self.assertIn("no declared paths", rec["isolation_reason"])

    def test_auto_picks_worktree_when_team_scope_is_shared_by_both(self):
        ms = [{"name": "i1", "role": "implementer"}, {"name": "i2", "role": "implementer"}]
        rec = self._select(self._rec(ms, scope=["src"]))
        self.assertEqual("worktree", rec["isolation"])

    def test_auto_picks_shared_for_disjoint_paths(self):
        ms = [{"name": "i1", "role": "implementer", "paths": ["src/a"]}, {"name": "i2", "role": "implementer", "paths": ["src/ab", "docs"]}]
        rec = self._select(self._rec(ms))
        self.assertEqual("shared", rec["isolation"])
        self.assertTrue(rec["isolation_reason"])

    def test_auto_picks_shared_for_a_single_editor(self):
        ms = [{"name": "i1", "role": "implementer"}, {"name": "v1", "role": "verifier"}]
        rec = self._select(self._rec(ms))
        self.assertEqual("shared", rec["isolation"])

    def test_auto_picks_shared_outside_a_git_repo(self):
        plain = os.path.join(self.tmp, "plain")
        os.mkdir(plain)
        ms = [{"name": "i1", "role": "implementer"}, {"name": "i2", "role": "implementer"}]
        rec = self._select(self._rec(ms), root=plain)
        self.assertEqual("shared", rec["isolation"])
        self.assertIn("git", rec["isolation_reason"])

    def test_env_override_both_ways(self):
        overlap = [{"name": "i1", "role": "implementer", "paths": ["a"]}, {"name": "i2", "role": "implementer", "paths": ["a"]}]
        disjoint = [{"name": "i1", "role": "implementer", "paths": ["a"]}, {"name": "i2", "role": "implementer", "paths": ["b"]}]
        self.assertEqual("shared", self._select(self._rec(overlap), {"ATLAS_ISOLATION": "shared"})["isolation"])
        forced = self._select(self._rec(disjoint), {"ATLAS_ISOLATION": "worktree"})
        self.assertEqual("worktree", forced["isolation"])
        self.assertIn("ATLAS_ISOLATION", forced["isolation_reason"])

    def test_explicit_cell_worktree_always_wins(self):
        disjoint = [{"name": "i1", "role": "implementer", "paths": ["a"]}, {"name": "i2", "role": "implementer", "paths": ["b"]}]
        rec = self._select(self._rec(disjoint, cell="worktree"), {"ATLAS_ISOLATION": "shared"})
        self.assertEqual("worktree", rec["isolation"])

    def test_dry_run_prints_choice_and_reason(self):
        import atlas_mux

        buf = io.StringIO()
        env = {"ATLAS_ISOLATION": "", "ATLAS_MUX_WORKER_CMD": "true"}
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(buf):
            code = atlas_mux.main(["spawn-team", "--class", "implement", "--effort", "medium", "--task", SPLIT_TASK,
                                   "--paths", "src", "--root", self.repo, "--dry-run"])
        self.assertEqual(0, code)
        head = buf.getvalue().splitlines()[0]
        self.assertIn("isolation worktree", head)
        self.assertIn("overlap", head)

    def test_member_paths_line_in_task_file_declares_disjoint_slices(self):
        import atlas_mux

        task = "## member: implementer\nPATHS: src/a\nwork a\n## member: implementer-2\nPATHS: src/b\nwork b\n"
        tf = os.path.join(self.tmp, "task.md")
        pathlib.Path(tf).write_text(task)
        buf = io.StringIO()
        env = {"ATLAS_ISOLATION": "", "ATLAS_MUX_WORKER_CMD": "true"}
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(buf):
            code = atlas_mux.main(["spawn-team", "--json", "--class", "implement", "--effort", "medium", "--task-file", tf,
                                   "--root", self.repo, "--dry-run"])
        out = json.loads(buf.getvalue().strip().splitlines()[-1])
        self.assertEqual(0, code, out)
        self.assertEqual("shared", out["team"]["isolation"])
        self.assertEqual({}, out["team"]["worktrees"])


class WorktreeMergeBackTests(unittest.TestCase):
    """reap merges each worker branch into the lead's branch one at a time; a conflict is aborted and kept."""

    BASE = "".join(f"line {i}\n" for i in range(1, 31))

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = os.path.join(self.tmp, "repo")
        os.mkdir(self.repo)
        self.git("init", "-q", "-b", "main")
        pathlib.Path(self.repo, "f.txt").write_text(self.BASE)
        self.git("add", "f.txt")
        self.git("commit", "-q", "-m", "base")
        os.makedirs(os.path.join(self.repo, ".atlas", ".run", "teams"))

    def git(self, *a, cwd=None):
        return subprocess.run(["git", "-C", cwd or self.repo, *a], check=True, capture_output=True, text=True, env=_GIT_ENV).stdout.strip()

    def _team(self, team, edits):
        """edits: {member: (old, new)}; each worker commits its replacement in its own worktree."""
        import atlas_mux

        rec = {"isolation": "worktree", "team_id": team, "members": [{"name": n, "role": "implementer"} for n in edits]}
        plan = atlas_mux.worktree_plan(rec, self.repo)
        for n, (old, new) in edits.items():
            self.assertIsNone(atlas_mux.add_worktree(self.repo, plan[n]))
            f = pathlib.Path(plan[n]["path"], "f.txt")
            f.write_text(f.read_text().replace(old, new))
            self.git("commit", "-q", "-am", f"{n} edit", cwd=plan[n]["path"])
        rec.update(transport="tmux", created=time.time(), worktrees=plan)
        pathlib.Path(self.repo, f".atlas/.run/teams/{team}.json").write_text(json.dumps(rec))
        return plan

    def _reap(self, team):
        import atlas_mux

        buf = io.StringIO()
        fail = subprocess.CompletedProcess([], 1, "", "")
        with mock.patch.object(atlas_mux, "_tmux", return_value=fail), mock.patch.object(atlas_mux, "_kill_notes"), \
                mock.patch.dict(os.environ, _GIT_ENV), contextlib.redirect_stdout(buf):
            code = atlas_mux.main(["reap", "--json", "--team", team, "--root", self.repo])
        self.assertEqual(0, code)
        return json.loads(buf.getvalue().strip().splitlines()[-1])

    def test_different_hunks_of_one_file_merge_cleanly_and_worktrees_are_gone(self):
        plan = self._team("tm", {"implementer-1": ("line 2\n", "line 2 A\n"), "implementer-2": ("line 28\n", "line 28 B\n")})
        out = self._reap("tm")
        self.assertEqual(["implementer-1", "implementer-2"], out["worktrees_merged"])
        self.assertEqual([], out["worktrees_conflicted"])
        self.assertEqual([], out["worktrees_kept"])
        text = pathlib.Path(self.repo, "f.txt").read_text()
        self.assertIn("line 2 A\n", text)
        self.assertIn("line 28 B\n", text)
        self.assertEqual("", self.git("status", "--porcelain", "--untracked-files=no"))
        for wt in plan.values():
            self.assertFalse(os.path.exists(wt["path"]))
        self.assertEqual(["main"], self.git("branch", "--format=%(refname:short)").split())

    def test_same_lines_report_one_conflict_and_leave_the_lead_branch_alone(self):
        plan = self._team("tc", {"implementer-1": ("line 5\n", "line 5 A\n"), "implementer-2": ("line 5\n", "line 5 B\n")})
        out = self._reap("tc")
        self.assertEqual(["implementer-1"], out["worktrees_merged"])
        self.assertEqual(1, len(out["worktrees_conflicted"]))
        c = out["worktrees_conflicted"][0]
        self.assertEqual(("implementer-2", ["f.txt"]), (c["member"], c["files"]))
        # lead HEAD is the first worker's merge commit: the failed merge left nothing behind
        self.assertEqual("implementer-1 edit", self.git("log", "-1", "--format=%s", "HEAD^2"))
        self.assertFalse(os.path.exists(os.path.join(self.repo, ".git", "MERGE_HEAD")))
        self.assertEqual("", self.git("status", "--porcelain", "--untracked-files=no"))
        text = pathlib.Path(self.repo, "f.txt").read_text()
        self.assertIn("line 5 A\n", text)
        self.assertNotIn("<<<<<<<", text)
        # the conflicting worker keeps its branch and worktree for the lead; the merged one is gone
        self.assertIn(plan["implementer-2"]["branch"], self.git("branch", "--format=%(refname:short)").split())
        self.assertTrue(os.path.isdir(plan["implementer-2"]["path"]))
        self.assertFalse(os.path.exists(plan["implementer-1"]["path"]))
        self.assertEqual(["implementer-2"], [k["member"] for k in out["worktrees_kept"]])

    def test_a_dirty_lead_file_the_branch_touches_skips_the_merge(self):
        plan = self._team("td", {"implementer-1": ("line 2\n", "line 2 A\n")})
        f = pathlib.Path(self.repo, "f.txt")
        f.write_text(f.read_text().replace("line 9\n", "line 9 lead wip\n"))
        head = self.git("rev-parse", "HEAD")
        out = self._reap("td")
        self.assertEqual([], out["worktrees_merged"])
        self.assertEqual(head, self.git("rev-parse", "HEAD"))
        self.assertIn("line 9 lead wip\n", f.read_text())
        self.assertTrue(os.path.isdir(plan["implementer-1"]["path"]))
        self.assertEqual("lead tree has uncommitted changes to files the branch edits", out["worktrees_skipped"][0]["reason"])

    # squash-merged on the lead before reap: commits are not ancestors of HEAD, content is
    def _squash(self, branch):
        self.git("merge", "--squash", branch)
        self.git("commit", "-q", "-m", "squash")

    def _count(self):
        return int(self.git("rev-list", "--count", "HEAD"))

    def test_squash_merged_branch_gets_no_merge_commit_and_is_removed(self):
        plan = self._team("ts", {"implementer-1": ("line 2\n", "line 2 A\n")})
        self._squash(plan["implementer-1"]["branch"])
        before = self._count()
        out = self._reap("ts")
        self.assertEqual(before, self._count())
        self.assertNotIn("(atlas reap)", self.git("log", "-1", "--format=%s"))
        self.assertEqual([], out["worktrees_merged"])
        self.assertEqual(["implementer-1"], out["worktrees_on_base"])
        self.assertEqual(["implementer-1"], out["worktrees_removed"])
        self.assertFalse(os.path.exists(plan["implementer-1"]["path"]))
        self.assertEqual(["main"], self.git("branch", "--format=%(refname:short)").split())

    def test_branch_with_content_the_base_lacks_is_still_merged(self):
        self._team("tn", {"implementer-1": ("line 2\n", "line 2 A\n")})
        out = self._reap("tn")
        self.assertEqual(["implementer-1"], out["worktrees_merged"])
        self.assertEqual([], out["worktrees_on_base"])
        self.assertIn("(atlas reap)", self.git("log", "-1", "--format=%s"))

    def test_base_moved_on_after_the_squash_still_gets_no_merge_commit(self):
        plan = self._team("tm2", {"implementer-1": ("line 2\n", "line 2 A\n")})
        self._squash(plan["implementer-1"]["branch"])
        f = pathlib.Path(self.repo, "f.txt")
        f.write_text(f.read_text().replace("line 28\n", "line 28 lead\n"))
        self.git("commit", "-q", "-am", "unrelated")
        before = self._count()
        out = self._reap("tm2")
        self.assertEqual(before, self._count())
        self.assertEqual(["implementer-1"], out["worktrees_on_base"])
        self.assertFalse(os.path.exists(plan["implementer-1"]["path"]))

    def test_dirty_worker_worktree_is_autocommitted_even_when_on_base(self):
        plan = self._team("tdy", {"implementer-1": ("line 2\n", "line 2 A\n")})
        self._squash(plan["implementer-1"]["branch"])
        pathlib.Path(plan["implementer-1"]["path"], "scratch.txt").write_text("wip")
        out = self._reap("tdy")
        self.assertEqual(["implementer-1"], out["worktrees_autocommitted"])
        self.assertEqual([], out["worktrees_kept"])
        self.assertEqual("wip", pathlib.Path(self.repo, "scratch.txt").read_text())
        self.assertFalse(os.path.exists(plan["implementer-1"]["path"]))
