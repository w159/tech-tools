"""How the dispatch tripwire counts inline lookups, driven through the real hook entry."""

import os as _iso_os
import sys as _iso_sys

_iso_sys.path.insert(
    0,
    _iso_os.path.join(
        _iso_os.path.dirname(_iso_os.path.abspath(__file__)), "..", "scripts"
    ),
)
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)

import json
import os
import shutil
import tempfile
import unittest

import atlas_db
from test_dispatch_tripwire import SPEC_BLOCK, TOOLS_BLOCK, run_hook

import pytest  # noqa: E402
from _test_isolation import team_mode  # noqa: E402,F401

pytestmark = pytest.mark.usefixtures("team_mode")


LEAN = "mcp__lean-ctx__"
EXEC = "mcp__plugin_context-mode_context-mode__ctx_execute"

LOOKUPS = (
    (LEAN + "ctx_read", {"path": "src/a.py"}),
    (LEAN + "ctx_search", {"pattern": "x"}),
    (LEAN + "ctx_compose", {"task": "find x"}),
    ("mcp__plugin_x_lean-ctx__ctx_read", {"path": "src/a.py"}),
    (LEAN + "ctx_shell", {"command": "ls src; cat a.py"}),
    (LEAN + "ctx_shell", {"command": "ls src && grep -n x a.py | wc -l"}),
    ("Bash", {"command": "ls src; cat a.py"}),
    ("Bash", {"command": "ls src && grep -n x a.py | wc -l"}),
    ("Bash", {"command": "sed -n '1,40p' a.py 2>/dev/null"}),
)

# never counted today, and stays so
UNCOUNTED = (
    (LEAN + "ctx_tree", {"path": "src"}),
    (LEAN + "ctx_glob", {"pattern": "*.py"}),
)

TODO = "python3 /p/scripts/atlas_todo.py"
MUX = "python3 /p/scripts/atlas_mux.py"

# hidden writes, in the shapes the friction report's denied commands take; each must still count
HIDDEN_WRITES = (
    "cat a >> f",
    "ls src 2>err.log",
    "ls `rm f`",
    "find . -name x -delete",
    "find . -exec rm {} +",
    "sed -n '1w f' a.py",
    "ls | tee f",
    "git status && git checkout -- f",
    "git restore f",
    TODO + " list; git checkout .",
    TODO + " list && find . -delete",
    "python3 /p/scripts/atlas_phase.py status; echo x > f",
    MUX + " wait --team t; sed -i s/a/b/ f",
    TODO + " list; python3 -c \"open('f', 'w').write('x')\"",
    "pytest -q; git checkout .",
    "pytest -q && find . -delete",
)

EXEMPT = (
    TODO + " list; git status",
    "python3 /p/scripts/atlas_phase.py status && ls src",
    MUX + " wait --team t --max-s 120 && " + MUX + " reap --team t",
    "python3 /p/scripts/atlas_finding.py --id x --title 'a > b' && " + TODO + " list",
    MUX + " spawn-team --task-file f; cat a.py | head -5",
)

WRITES = (
    ("Bash", {"command": "echo x > f"}),
    ("Bash", {"command": "sed -i 's/a/b/' f"}),
    ("Bash", {"command": "tee f"}),
    ("Bash", {"command": "find . -delete"}),
    ("Bash", {"command": "git checkout ."}),
    ("Bash", {"command": "cat $(rm f)"}),
    ("Bash", {"command": "ls; rm f"}),
    (LEAN + "ctx_shell", {"command": "ls; rm f"}),
    (EXEC, {"language": "shell", "code": "echo x > f"}),
    (EXEC, {"language": "python", "code": "open('f', 'w').write('x')"}),
)

# every label but SCOPE
NO_SCOPE = TOOLS_BLOCK + SPEC_BLOCK.replace("SCOPE: fix/medium\n", "")


class InlineReadsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.n = 0

    def _fresh_session(self):
        """A new armed run in its own DB, so table rows never share a count."""
        self.n += 1
        env = dict(
            os.environ,
            ATLAS_DB=os.path.join(self.tmp, f"atlas{self.n}.db"),
            ATLAS_GATES="always",
            ATLAS_TRIPWIRE="on",
            ATLAS_CHANNELS="off",
            ATLAS_BURST_SECS="0",
        )
        # a worker pane or a tuned shell must not move the limits or unarm the gate
        for k in (
            "ATLAS_WORKER_NAME",
            "ATLAS_LEAD_NAME",
            "ATLAS_OWNER_TOKEN",
            "ATLAS_TASKS_MIRROR",
            "ATLAS_CHANNEL",
            "ATLAS_PROJECT_ROOT",
            "ATLAS_TRIPWIRE_THRESHOLD",
            "ATLAS_TRIPWIRE_HARD",
            "ATLAS_INLINE_READ_LIMIT",
            "ATLAS_TEAM_GATE",
        ):
            env.pop(k, None)
        conn = atlas_db.connect(env["ATLAS_DB"])
        atlas_db.init(conn)
        atlas_db.start_run(conn, atlas_db.register_project(conn, "/repo/x"), "sess-1")
        atlas_db.mark_orchestrating(conn, "sess-1")
        conn.close()
        return env

    def _hook(self, env, event, tool, tinput):
        r = run_hook(
            {
                "session_id": "sess-1",
                "cwd": self.tmp,
                "hook_event_name": event,
                "tool_name": tool,
                "tool_input": tinput,
            },
            env,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("fail-open", r.stderr)
        out = json.loads(r.stdout) if r.stdout.strip() else {}
        return out.get("hookSpecificOutput", {})

    def _first_denied(self, env, tool, tinput, calls=14):
        """(1-based number of the first denied call, its reason); (None, "") if none of `calls` is denied."""
        for i in range(1, calls + 1):
            out = self._hook(env, "PreToolUse", tool, tinput)
            if out.get("permissionDecision") == "deny":
                return i, out.get("permissionDecisionReason", "")
            self._hook(env, "PostToolUse", tool, tinput)
        return None, ""

    def test_lookups_count_toward_the_read_limit(self):
        for tool, tinput in LOOKUPS:
            with self.subTest(tool=tool, tinput=tinput):
                n, reason = self._first_denied(self._fresh_session(), tool, tinput)
                self.assertEqual(n, 13, f"first denied call: {n}; {reason}")

    def test_writes_count_toward_the_op_limit(self):
        for tool, tinput in WRITES:
            with self.subTest(tool=tool, tinput=tinput):
                n, reason = self._first_denied(self._fresh_session(), tool, tinput)
                self.assertEqual(n, 7, f"first denied call: {n}; {reason}")

    def test_hidden_writes_still_count(self):
        for command in HIDDEN_WRITES:
            for tool in ("Bash", LEAN + "ctx_shell"):
                with self.subTest(tool=tool, command=command):
                    n, reason = self._first_denied(
                        self._fresh_session(), tool, {"command": command}
                    )
                    self.assertEqual(n, 7, f"first denied call: {n}; {reason}")

    def test_exempt_calls_are_never_denied(self):
        rows = UNCOUNTED + tuple(("Bash", {"command": c}) for c in EXEMPT)
        for tool, tinput in rows:
            with self.subTest(tool=tool, tinput=tinput):
                n, reason = self._first_denied(self._fresh_session(), tool, tinput)
                self.assertIsNone(n, reason)

    def test_over_the_op_limit_without_an_edit_names_an_explorer(self):
        n, reason = self._first_denied(
            self._fresh_session(), EXEC, {"language": "shell", "code": "wc -l a"}
        )
        self.assertEqual(n, 7, reason)
        self.assertIn("--role explorer", reason)

    def test_denied_lookup_names_a_one_seat_explorer(self):
        # a fake tmux turns the team gate on whether or not this machine has one
        tmux = os.path.join(self.tmp, "tmux")
        with open(tmux, "w") as fh:
            fh.write("#!/bin/sh\nexit 0\n")
        os.chmod(tmux, 0o700)
        for tool, tinput in (
            (LEAN + "ctx_read", {"path": "src/a.py"}),
            (LEAN + "ctx_shell", {"command": "ls src; cat a.py"}),
            ("Read", {"file_path": "src/a.py"}),
        ):
            with self.subTest(tool=tool):
                env = self._fresh_session()
                env["PATH"] = self.tmp + os.pathsep + env.get("PATH", "")
                env["ATLAS_TEAM_GATE"] = "on"
                n, reason = self._first_denied(env, tool, tinput)
                self.assertIsNotNone(n, "lookup was never denied")
                self.assertIn("--role explorer", reason)
                self.assertNotIn("run edits as a tmux team", reason)

    def _dispatch(self, agent, prompt):
        return self._hook(
            self._fresh_session(),
            "PreToolUse",
            "Agent",
            {"subagent_type": agent, "name": "auth-slice", "prompt": prompt},
        )

    def test_dispatch_scope_line(self):
        rows = (
            # agent, prompt, allowed
            ("atlas:explorer", NO_SCOPE, True),
            ("atlas:explorer", NO_SCOPE + "SCOPE: bogus/medium\n", False),
            ("atlas:explorer", NO_SCOPE + "SCOPE: audit/enormous\n", False),
            ("atlas:planner", NO_SCOPE, False),
        )
        for agent, prompt, allowed in rows:
            with self.subTest(agent=agent, scope=prompt[len(NO_SCOPE) :].strip()):
                out = self._dispatch(agent, prompt)
                reason = out.get("permissionDecisionReason", "")
                if allowed:
                    self.assertNotEqual(out.get("permissionDecision"), "deny", reason)
                    self.assertIn("audit/medium", out.get("additionalContext", ""))
                else:
                    self.assertEqual(out.get("permissionDecision"), "deny", out)
                    self.assertIn("SCOPE", reason)


if __name__ == "__main__":
    unittest.main()
