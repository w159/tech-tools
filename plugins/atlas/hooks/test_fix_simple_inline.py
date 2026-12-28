"""17.28.0 (A): a simple task (resolved scope with one working seat or effort low, no team this run) is the
lead's own inline work: no inline-edit deny, no op-count deny, no STOP nudge. Larger scopes, no resolved
scope and ATLAS_INLINE_SIMPLE=off keep the old gates."""

import json
import os
import sys
import types

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", "scripts"))
sys.path.insert(0, _HERE)
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)

os.environ.setdefault("ATLAS_CHANNELS", "off")

import tempfile  # noqa: E402
import unittest  # noqa: E402

import test_dispatch_tripwire as T  # noqa: E402

import pytest  # noqa: E402
from _test_isolation import team_mode  # noqa: E402,F401

pytestmark = pytest.mark.usefixtures("team_mode")


def setUpModule():
    T.setUpModule()


def tearDownModule():
    T.tearDownModule()


class SimpleInlineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        # docs/ makes find_root() resolve the temp project, so the session's resolved scope is read there.
        os.makedirs(os.path.join(self.tmp, "docs"))
        self.env = dict(
            os.environ,
            ATLAS_DB=os.path.join(self.tmp, "atlas.db"),
            ATLAS_GATES="always",
            ATLAS_TRIPWIRE="on",
        )
        for k in ("ATLAS_TRIPWIRE_THRESHOLD", "ATLAS_WORKER_NAME", "ATLAS_INLINE_SIMPLE"):
            self.env.pop(k, None)
        import atlas_db

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.init(conn)
        pid = atlas_db.register_project(conn, "/repo/x")
        atlas_db.start_run(conn, pid, "sess-1")
        atlas_db.mark_orchestrating(conn, "sess-1")
        conn.close()

    def _scope(self, cls, effort, seats):
        d = os.path.join(self.tmp, ".atlas", ".run", "atlas-scope")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "sess-1.json"), "w") as fh:
            json.dump({"task_class": cls, "effort": effort, "working_seats": seats}, fh)

    def _p(self, event, tool, tinput):
        return {
            "session_id": "sess-1",
            "cwd": self.tmp,
            "hook_event_name": event,
            "tool_name": tool,
            "tool_input": tinput,
        }

    def _edit(self, env=None):
        return T.run_hook(self._p("PreToolUse", "Edit", {"file_path": "src/app.py"}), env or self.env)

    def _shell_burst(self, n, env=None):
        """n inline shell calls (Pre then Post each); returns the last Pre and every Post's stdout joined
        (the routing note fires once, at the threshold crossing, not on the last call)."""
        pre = None
        posts = []
        for _ in range(n):
            pre = T.run_hook(self._p("PreToolUse", "Bash", {"command": "touch a.txt"}), env or self.env)
            posts.append(T.run_hook(self._p("PostToolUse", "Bash", {"command": "touch a.txt"}), env or self.env))
        assert pre is not None
        return pre, types.SimpleNamespace(stdout="".join(p.stdout for p in posts))

    def test_simple_scope_allows_inline_edit_and_shell_burst(self):
        self._scope("fix", "low", 1)
        r = self._edit()
        self.assertNotIn('"permissionDecision": "deny"', r.stdout)
        self.assertNotIn("target code is edited by a dispatched agent", r.stdout)
        pre, post = self._shell_burst(10)
        self.assertNotIn('"permissionDecision": "deny"', pre.stdout)
        self.assertNotIn("Routing note", post.stdout)
        # Post of an Edit to target code: no STOP nudge either.
        r = T.run_hook(self._p("PostToolUse", "Edit", {"file_path": "src/app.py"}), self.env)
        self.assertNotIn("Routing note", r.stdout)

    def test_one_seat_medium_scope_is_simple(self):
        self._scope("audit", "medium", 1)
        self.assertNotIn('"permissionDecision": "deny"', self._edit().stdout)

    def test_medium_two_seat_scope_still_denies(self):
        self._scope("fix", "medium", 2)
        r = self._edit()
        self.assertIn('"permissionDecision": "deny"', r.stdout)
        self.assertIn("target code is edited by a dispatched agent", r.stdout)
        pre, post = self._shell_burst(10)
        self.assertIn('"permissionDecision": "deny"', pre.stdout)
        self.assertIn("inline ops since your last dispatch", pre.stdout)
        self.assertIn("Routing note", post.stdout)

    def test_no_resolved_scope_behaves_as_before(self):
        r = self._edit()
        self.assertIn("target code is edited by a dispatched agent", r.stdout)
        pre, post = self._shell_burst(10)
        self.assertIn("inline ops since your last dispatch", pre.stdout)
        self.assertIn("Routing note", post.stdout)

    def test_env_switch_restores_the_deny(self):
        self._scope("fix", "low", 1)
        env = dict(self.env, ATLAS_INLINE_SIMPLE="off")
        self.assertIn("target code is edited by a dispatched agent", self._edit(env).stdout)
        pre, post = self._shell_burst(10, env)
        self.assertIn("inline ops since your last dispatch", pre.stdout)
        self.assertIn("Routing note", post.stdout)

    def test_team_launch_this_run_ends_simple(self):
        self._scope("fix", "low", 1)
        cmd = 'python3 "/opt/plug/atlas/scripts/atlas_mux.py" spawn-team --class fix --effort low --paths a'
        T.run_hook(self._p("PostToolUse", "Bash", {"command": cmd}), self.env)
        self.assertIn("target code is edited by a dispatched agent", self._edit().stdout)

    # lean-ctx MCP tools are the same work as Edit and Bash, under either server prefix.
    PATCH = ("mcp__lean-ctx__ctx_patch", "mcp__plugin_lc_lean-ctx__ctx_patch")
    SHELL = ("mcp__lean-ctx__ctx_shell", "mcp__lean-ctx__shell")

    def _call(self, event, tool, tinput, env=None):
        return T.run_hook(self._p(event, tool, tinput), env or self.env).stdout

    def test_ctx_patch_on_target_code_is_denied_like_edit(self):
        self._scope("fix", "medium", 2)
        for tool in self.PATCH:
            for tinput in ({"path": "src/app.py"}, {"ops": [{"path": "docs/a.md"}, {"path": "src/app.py"}]}):
                self.assertIn(
                    "target code is edited by a dispatched agent", self._call("PreToolUse", tool, tinput), tinput
                )

    def test_ctx_patch_on_docs_or_without_a_path_is_allowed(self):
        self._scope("fix", "medium", 2)
        for tinput in ({"path": "docs/a.md"}, {"op": "create"}):
            self.assertNotIn('"permissionDecision": "deny"', self._call("PreToolUse", self.PATCH[0], tinput))

    def test_ctx_shell_writes_count_and_test_runs_do_not(self):
        self._scope("fix", "medium", 2)
        for tool in self.SHELL:
            for _ in range(10):
                self._call("PostToolUse", tool, {"command": "pytest -q"})
            self.assertNotIn("inline ops", self._call("PreToolUse", tool, {"command": "touch a.txt"}))
        for tool in self.SHELL * 5:
            self._call("PostToolUse", tool, {"command": "touch a.txt"})
        for tool in self.SHELL:
            self.assertIn("inline ops since your last dispatch",
                          self._call("PreToolUse", tool, {"command": "touch a.txt"}))

    def test_simple_scope_ends_at_the_second_target_file(self):
        self._scope("fix", "low", 1)
        first = {"file_path": "src/app.py"}
        self.assertNotIn('"permissionDecision": "deny"', self._call("PreToolUse", "Edit", first))
        self._call("PostToolUse", "Edit", first)
        # The same file by another spelling, and sanctioned paths, are not a second file.
        for path in (os.path.join(self.tmp, "src/app.py"), "docs/a.md", ".atlas/x.json"):
            self.assertNotIn('"permissionDecision": "deny"', self._call("PreToolUse", self.PATCH[0], {"path": path}))
            self._call("PostToolUse", self.PATCH[0], {"path": path})
        # The spawn-team ROUTE needs tmux routing on: a stand-in tmux on PATH keeps this deterministic.
        tmux = os.path.join(self.tmp, "tmux")
        with open(tmux, "w") as fh:
            fh.write("#!/bin/sh\n")
        os.chmod(tmux, 0o755)
        env = dict(self.env, ATLAS_TEAM_GATE="on", PATH=self.tmp + os.pathsep + os.environ["PATH"])
        out = self._call("PreToolUse", "Edit", {"file_path": "src/other.py"}, env)
        self.assertIn("second target file", out)
        self.assertIn("spawn-team", out)
        # Ended for the rest of the run, the first file included.
        self.assertIn("target code is edited by a dispatched agent", self._call("PreToolUse", "Edit", first))

    def test_simple_scope_denies_one_patch_over_two_target_files(self):
        self._scope("fix", "low", 1)
        out = self._call("PreToolUse", self.PATCH[0], {"ops": [{"path": "src/a.py"}, {"path": "src/b.py"}]})
        self.assertIn("second target file", out)

    def test_worker_is_never_denied(self):
        self._scope("fix", "medium", 2)
        env = dict(self.env, ATLAS_WORKER_NAME="implementer-1")
        for path in ("src/a.py", "src/b.py"):
            self.assertNotIn('"permissionDecision": "deny"',
                             self._call("PreToolUse", self.PATCH[0], {"path": path}, env))


if __name__ == "__main__":
    unittest.main()
