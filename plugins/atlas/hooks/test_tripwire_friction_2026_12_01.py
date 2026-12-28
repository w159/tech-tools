"""2026-12-01 trip-b: tripwire and route-nudge friction seen in the Nov 2026 session audit.

1. A read-only class (explorer/db-prober seats) is routed in-process, never to a tmux team.
2. Read-only shell commands (jq, wc, gh pr view, make -n, redirects to /tmp ...) are not inline ops.
3. The inline-edit deny names only the reasons that apply and the real way scope gets resolved.
4. No hook or script module reads a global name it never binds (`name '_runs_atlas_or_tests' is not defined`).
"""

import builtins
import json
import os
import sys
import symtable
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", "scripts"))
sys.path.insert(0, _HERE)
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)

os.environ.setdefault("ATLAS_CHANNELS", "off")

import dispatch_tripwire as dt  # noqa: E402
import prompt_optimizer_core as po  # noqa: E402
import test_dispatch_tripwire as T  # noqa: E402

import pytest  # noqa: E402
from _test_isolation import team_mode  # noqa: E402,F401

pytestmark = pytest.mark.usefixtures("team_mode")


def setUpModule():
    T.setUpModule()


def tearDownModule():
    T.tearDownModule()


# ---------------------------------------------------------------- 1. read-only routing
class ReadOnlyRouteTest(unittest.TestCase):
    ENV = {"ATLAS_TEAM_GATE": "on", "ATLAS_HARNESS": "", "ATLAS_TOOLKIT_LOAD": ""}

    def _nudge(self, cls, team, effort="high", tmux="/usr/bin/tmux"):
        with mock.patch.dict(os.environ, self.ENV), mock.patch("shutil.which", return_value=tmux):
            return po._route_nudge(cls, effort, team)

    def test_read_only_multi_seat_is_parallel_in_process(self):
        cases = (
            ("audit", [{"role": "explorer", "count": 3, "model": "sonnet"},
                       {"role": "completeness-critic", "count": 1, "model": "sonnet"}]),
            ("db", [{"role": "db-prober", "count": 2, "model": "sonnet"}]),
            ("verify", [{"role": "verifier", "count": 2, "model": "sonnet"},
                        {"role": "completeness-critic", "count": 1, "model": "sonnet"}]),
        )
        for cls, team in cases:
            routed = self._nudge(cls, team)
            self.assertIn("spawn-team", routed, cls)
            self.assertNotIn("one in-process", routed, cls)
            msg = self._nudge(cls, team, tmux=None)
            self.assertNotIn("spawn-team", msg, cls)
            self.assertNotIn("tmux team", msg.replace("no tmux team", ""), cls)
            self.assertIn("in-process", msg, cls)
            if cls != "verify":  # a verify team is all closing roles: one seat per call
                self.assertIn("parallel", msg, cls)
                self.assertIn("SCOPE: %s/high" % cls, msg, cls)

    def test_working_class_still_routed_to_team(self):
        team = [{"role": "implementer", "count": 2, "model": "sonnet"}]
        self.assertIn("spawn-team", self._nudge("implement", team, "medium"))

    def test_tripwire_team_rule_skips_read_only_scopes(self):
        # Read-only and closing roles run in-process (17.46.0; restored 2026-12-21 after 17.54.0 routed them):
        # never blocked, whatever the gate does. A working role is blocked exactly when the gate routes.
        in_process = ("explorer", "db-prober", "verifier", "completeness-critic", "planner")
        for routes in (False, True):
            with mock.patch("atlas_hook_guard.team_gate_routes", return_value=routes):
                for role in in_process:
                    self.assertFalse(dt._team_blocks({"subagent_type": "atlas:" + role}), role)
                self.assertEqual(dt._team_blocks({"subagent_type": "atlas:implementer"}), routes)


# ---------------------------------------------------------------- 2. read-only shell commands
class ReadOnlyShellTest(unittest.TestCase):
    READ_ONLY = (
        "jq .a data.json",
        "jq -r '.items[].name' /tmp/out.json",
        "diff a.txt b.txt",
        "cmp a b",
        "sort x | uniq -c",
        "wc -l src/app.py",
        "file src/app.py",
        "stat src/app.py",
        "du -sh .",
        "df -h",
        "which python3",
        "date +%s",
        "env",
        "printenv HOME",
        "echo hello",
        "printf '%s\\n' hi",
        "true",
        "test -f src/app.py",
        "basename /a/b.py",
        "dirname /a/b.py",
        "realpath src",
        "column -t x.txt",
        "gh pr view 12",
        "gh pr list --state open",
        "gh pr diff 12",
        "gh pr checks 12",
        "gh pr status",
        "gh issue view 3",
        "gh issue list",
        "gh run view 99",
        "gh run list",
        "gh repo view",
        "gh api repos/o/r/pulls",
        "gh api -X GET repos/o/r/pulls",
        "gh api --method GET repos/o/r",
        "make -n build",
        "make --dry-run test",
        "jq . x.json > /dev/null",
        "jq . x.json > /tmp/out.json",
        "wc -l x 2> /tmp/err.txt",
        "jq . x.json > .atlas/.run/notes.txt",
        "diff a b > /tmp/d.txt && wc -l /tmp/d.txt",
        "cd /repo && jq . x.json",
    )
    COUNTED = (
        "python3 -c 'print(1)'",
        "python3 script.py",
        "sed -i s/a/b/ src/app.py",
        "jq . x.json > out.json",
        "echo hi > src/app.py",
        "echo hi >> notes.md",
        "sort x > sorted.txt",
        "gh pr create --title t",
        "gh pr merge 12",
        "gh pr view 12 && gh pr close 12",
        "gh issue create",
        "gh issue view 3 | tee out.txt",
        "gh run rerun 9",
        "gh repo delete",
        "gh api -X POST repos/o/r/issues",
        "gh api --method PATCH repos/o/r",
        "gh api repos/o/r/issues -f title=x",
        "gh api repos/o/r/issues -F title=x",
        "gh api repos/o/r/issues --field title=x",
        "gh api repos/o/r/issues --input body.json",
        "make build",
        "make",
        "make install",
        "npm install",
        "rm -rf build",
        "env FOO=1 python3 x.py",
        "echo $(rm x)",
        "diff a b > ../elsewhere.txt",
        "wc -l x > /tmpfoo/out",
        "sort -o out.txt in.txt",
        "date -s '2020-01-01'",
        "du x ; touch y",
    )

    def test_read_only_list(self):
        for command in self.READ_ONLY:
            self.assertTrue(dt._is_read_only_bash(command), command)

    def test_counted_list(self):
        for command in self.COUNTED:
            self.assertFalse(dt._is_read_only_bash(command), command)


# ---------------------------------------------------------------- 3. inline edit deny text
class EditDenyReasonTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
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

    def _edit(self, env=None):
        payload = {
            "session_id": "sess-1",
            "cwd": self.tmp,
            "hook_event_name": "PreToolUse",
            "tool_name": "Edit",
            "tool_input": {"file_path": "src/app.py"},
        }
        out = T.run_hook(payload, env or self.env).stdout
        return json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"]

    def test_no_scope_names_only_that_reason_and_the_real_fix(self):
        msg = self._edit()
        self.assertIn("no scope is resolved", msg)
        self.assertNotIn("a team or crew was launched", msg)
        self.assertNotIn("ATLAS_INLINE_SIMPLE is off", msg)
        # atlas_resolve.py only looks a scope up; the session scope is set when the prompt is routed.
        self.assertIn("atlas_resolve.py", msg)
        self.assertIn("does not classify", msg)
        self.assertIn("name the file", msg)

    def test_big_scope_names_the_scope_not_the_other_reasons(self):
        self._scope("fix", "medium", 2)
        msg = self._edit()
        self.assertIn("fix/medium", msg)
        self.assertNotIn("no scope is resolved", msg)
        self.assertNotIn("ATLAS_INLINE_SIMPLE is off", msg)

    def test_env_off_names_only_the_switch(self):
        self._scope("fix", "low", 1)
        msg = self._edit(dict(self.env, ATLAS_INLINE_SIMPLE="off"))
        self.assertIn("ATLAS_INLINE_SIMPLE is off", msg)
        self.assertNotIn("no scope is resolved", msg)
        self.assertNotIn("a team or crew was launched", msg)

    def test_atlas_resolve_cli_alone_does_not_make_the_task_simple(self):
        """Pinned: the resolver CLI is a lookup; running it leaves no session scope behind."""
        import subprocess

        r = subprocess.run(
            [sys.executable, os.path.join(_HERE, "..", "scripts", "atlas_resolve.py"), "fix", "low", "--paths", "src/app.py"],
            capture_output=True, text=True, cwd=self.tmp,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("target code is edited by a dispatched agent", self._edit())


# ---------------------------------------------------------------- 4. undefined global names
_BUILTIN_NAMES = set(dir(builtins)) | {
    "__file__", "__name__", "__doc__", "__spec__", "__builtins__", "__path__", "__loader__",
    "__package__", "__annotations__", "__debug__", "__class__", "__module__", "__qualname__",
}


def undefined_globals(source, filename="<src>"):
    """Sorted [(name, scope)] of names read as globals that the module never binds and are not builtins.

    Bound = module-level assigned/imported/def/class/for/with/except-as names, plus names a function binds
    after `global`. A star import (or no way to tell) makes the module unanalysable: [] (conservative)."""
    top = symtable.symtable(source, filename, "exec")
    bound, reads, star = set(), [], False

    def walk(table, is_module):
        nonlocal star
        for sym in table.get_symbols():
            name = sym.get_name()
            if is_module:
                if sym.is_assigned() or sym.is_imported() or sym.is_namespace() or sym.is_parameter():
                    bound.add(name)
            elif sym.is_declared_global() and (sym.is_assigned() or sym.is_imported() or sym.is_namespace()):
                bound.add(name)
            if not is_module and sym.is_global() and sym.is_referenced():
                reads.append((name, table.get_name()))
            # Python 3.14 adds this synthetic name to modules that use annotations; it is not user code.
            if name == "__conditional_annotations__":
                continue
            if is_module and sym.is_referenced() and not (sym.is_assigned() or sym.is_imported() or sym.is_namespace()):
                reads.append((name, "<module>"))
        for child in table.get_children():
            walk(child, False)

    walk(top, True)
    if "import *" in source and any(
        line.lstrip().startswith("from ") and line.rstrip().endswith("import *") for line in source.splitlines()
    ):
        star = True
    if star:
        return []
    return sorted({(n, s) for n, s in reads if n not in bound and n not in _BUILTIN_NAMES})


class UndefinedNameTest(unittest.TestCase):
    def test_detector_flags_undefined_names(self):
        src = "import os\nX = 1\ndef f():\n    return X + _missing_helper(os)\n"
        self.assertEqual(undefined_globals(src), [("_missing_helper", "f")])
        self.assertEqual(undefined_globals("print(zzz)\n"), [("zzz", "<module>")])
        nested = "def f():\n    def g():\n        return [nope for _ in range(2)]\n    return g\n"
        self.assertEqual([n for n, _ in undefined_globals(nested)], ["nope"])

    def test_detector_accepts_every_binding_form(self):
        src = (
            "import a.b\nfrom c import d as e\nclass K: pass\ndef f(p):\n    global G\n    G = p\n    return G\n"
            "for i in []: pass\nwith open('x') as fh: pass\n"
            "try:\n    pass\nexcept Exception as exc:\n    pass\n"
            "print(a, e, K, f, i, fh, len, __file__)\n"
            "def late():\n    return G\n"
        )
        self.assertEqual(undefined_globals(src), [])

    def test_hook_and_script_modules_have_no_undefined_global_names(self):
        base = Path(_HERE).parent
        bad = {}
        files = sorted(list((base / "hooks").glob("*.py")) + list((base / "scripts").glob("*.py")))
        self.assertGreater(len(files), 20)
        for path in files:
            if path.name.startswith("test_"):
                continue
            found = undefined_globals(path.read_text(encoding="utf-8"), str(path))
            if found:
                bad[str(path.relative_to(base))] = found
        self.assertEqual(bad, {})


if __name__ == "__main__":
    unittest.main()
