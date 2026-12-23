"""Every part of a chained command is judged: a test or atlas call does not exempt a write beside it."""

import os as _iso_os
import sys as _iso_sys

_iso_sys.path.insert(
    0,
    _iso_os.path.join(
        _iso_os.path.dirname(_iso_os.path.abspath(__file__)), "..", "scripts"
    ),
)
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)

import unittest

import dispatch_tripwire_core as core

TODO = "python3 /p/scripts/atlas_todo.py"
MUX = "python3 /p/scripts/atlas_mux.py"
PY = "python3 -c "

BESIDE = (
    "dd if=/tmp/x of=src/a.py",
    "ln -sf /tmp/x src/a.py",
    "install -m 644 /tmp/x src/a.py",
    "git stash pop",
    "curl -o src/a.py https://example.com",
    PY + "\"import shutil; shutil.copy('a', 'src/a.py')\"",
    PY + "\"import os; os.rename('a', 'src/a.py')\"",
    PY + "\"from pathlib import Path; Path('a').replace('src/a.py')\"",
    "sort -ro src/a.py /tmp/x",
    "sort --outp=src/a.py /tmp/x",
    "git diff --outp=src/a.py",
    "ruff check --fix .",
    "echo $(dd if=/tmp/x of=src/a.py)",
    "echo \"`ln -sf a src/a.py`\"",
    "python3 build.py",
    "some-unknown-program src/a.py",
)

ALONE = (
    "sort -ro src/a.py /tmp/x",
    "sort --outp=src/a.py /tmp/x",
    "git diff --outp=src/a.py",
)

PLAIN = (
    "pytest -q",
    "cd plugins/atlas && timeout 300 python3 -m pytest -q hooks/test_no_ask.py 2>&1 | tail -20",
    "FOO=1 uv run pytest -q > /tmp/out.log 2>&1; tail -5 /tmp/out.log",
    "pytest -q > .atlas/.run/test.log 2>/dev/null",
    "pytest -q && bash scripts/gate.sh full </dev/null 2>&1 | tail -20",
    "pytest -q; bash scripts/gate.sh full > .atlas/evidence/gate.log 2>&1; echo rc=$?",
    "npm run build && npm test",
    "cargo build && cargo test",
    "source .venv/bin/activate && pytest -q",
    TODO + " list | tail -3",
    TODO + " list | " + PY + "\"import json,sys; print(json.load(sys.stdin))\"",
    TODO + " list; git status --short",
    TODO + " note --channel c 'dd and ln in a quoted note; `rm` too'",
    "M=/p/scripts/atlas_mux.py; python3 $M wait --team t --max-s 120",
    "T=$(" + MUX + " spawn-team --task-file f); echo \"$T\"",
    "for i in 1 2; do " + MUX + " wait --team t; sleep 1; done",
    "git ls-files | xargs ruff check",
    "git add a && git commit -m 'two\nlines; rm x'",
    "lean-ctx -c 'pytest -q'",
    "(cd a; go test ./...)",
    "pytest -q # then dd if=a of=b",
)


def uncounted(command, tool="Bash"):
    t = {"command": command}
    return bool(
        core._team_mux_verb(tool, t)
        or core._is_bookkeeping_call(tool, t)
        or core._runs_atlas_or_tests(tool, t)
        or core._is_read_only_call(tool, t)
        or core._is_integration_call(tool, t)
    )


class EveryPartTest(unittest.TestCase):
    def test_a_write_beside_a_test_or_atlas_call_counts(self):
        for base in ("pytest -q", TODO + " list", MUX + " wait --team t"):
            for part in BESIDE:
                for command in (f"{base}; {part}", f"{base} && {part}", f"{part} | tail -1; {base}", f"{base}\n{part}"):
                    with self.subTest(command=command):
                        self.assertFalse(uncounted(command))
                        self.assertFalse(core._mcp_exempt({"command": command}))

    def test_a_wrapped_call_does_not_fold_the_next_line_into_arguments(self):
        self.assertFalse(uncounted("lean-ctx -c 'pytest -q'\nln -sf a src/a.py"))

    def test_an_abbreviated_or_clustered_output_flag_writes(self):
        for command in ALONE:
            with self.subTest(command=command):
                self.assertFalse(uncounted(command))

    def test_sandboxed_code_is_judged_too(self):
        for code in ("import shutil\nshutil.copy('a','b')  # pytest", "import subprocess\nsubprocess.run(['dd'])  # atlas_todo.py"):
            with self.subTest(code=code):
                self.assertFalse(core._mcp_exempt({"code": code, "language": "python"}))
        self.assertFalse(core._mcp_exempt({"commands": [{"command": "pytest -q"}, {"command": "ln a src/b"}]}))
        self.assertTrue(core._mcp_exempt({"commands": [{"command": "pytest -q"}, {"command": "git status"}]}))

    def test_plain_runs_stay_exempt(self):
        for command in PLAIN:
            with self.subTest(command=command):
                self.assertTrue(uncounted(command))


GATES = tuple(
    run + tail
    for run in ("scripts/gate.sh commit", "bash scripts/gate.sh push", "scripts/gate.sh full", "npm run build",
                "npm run test", "yarn build", "yarn test", "make test", "make build", "swift build", "swift test")
    for tail in ("", " > .atlas/.run/gate.log 2>&1", " > /tmp/gate.log 2>&1", " </dev/null")
)

AWK_WRITES = (
    """pytest -q && awk 'BEGIN{print 1 > "a.py"}'""",
    """pytest -q && awk '{print | "sh"}' f""",
    """pytest -q; gawk 'BEGIN{system("rm a")}'""",
)


class GateAndAwkTests(unittest.TestCase):
    def test_plain_gates_and_builds_are_exempt(self):
        for command in GATES:
            with self.subTest(command=command):
                self.assertTrue(uncounted(command))

    def test_gates_that_write_elsewhere_still_count(self):
        for command in ("scripts/gate.sh full > src/a.py", "make build install", "npm run build -- --fix",
                        "scripts/gate.sh release", "npm run build:prod > src/a.py"):
            with self.subTest(command=command):
                self.assertFalse(uncounted(command))

    def test_awk_that_writes_is_counted(self):
        for command in AWK_WRITES:
            with self.subTest(command=command):
                self.assertFalse(uncounted(command))
        self.assertTrue(uncounted("pytest -q | awk '{print $1}'"))


if __name__ == "__main__":
    unittest.main()
