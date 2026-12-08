"""atlas_git.py: git() timeout fail-soft, inventory() subprocess count, and a Python 3.9 parse guard."""

import ast
import io
import subprocess
import sys
import tokenize
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import _test_isolation  # noqa: F401,E402
import atlas_git as g  # noqa: E402
from test_atlas_git import Base, make_repo, sh  # noqa: E402


def _timeout(*args, **kwargs):
    raise subprocess.TimeoutExpired(args[0], 1)


class GitTimeoutTests(unittest.TestCase):
    def test_check_false_returns_rc_124(self):
        with mock.patch.object(g.subprocess, "run", _timeout):
            p = g.git(".", "status", check=False)
        self.assertEqual(p.returncode, 124)
        self.assertEqual(p.stdout, "")

    def test_check_true_still_raises(self):
        with mock.patch.object(g.subprocess, "run", _timeout):
            with self.assertRaises(g.GitError):
                g.git(".", "status")


class InventoryCostTests(Base):
    def test_subprocess_calls_do_not_scale_with_protected_lookups(self):
        repo, _ = make_repo(origin=True)
        for name in ("b1", "b2", "b3", "b4"):
            sh(repo, "git", "branch", name)
        calls = []
        real = subprocess.run

        def counting(*a, **k):
            calls.append(a[0])
            return real(*a, **k)

        with mock.patch.object(g.subprocess, "run", counting):
            inv = g.inventory(repo)
        self.assertEqual(len(inv["branches"]), 5)
        self.assertTrue(all(isinstance(b["age_days"], float) for b in inv["branches"]))
        # protected set is computed once: its default-branch probes run a fixed number of times
        self.assertLessEqual(len(calls), 25, calls)


def _reused_fstring_quotes(src: str) -> list:
    """Line numbers where a string inside an f-string replacement field reuses a delimiter of an
    enclosing f-string. Python 3.12 accepts that (PEP 701) and ast feature_version does not reject it,
    so on 3.12+ this token scan catches what 3.9 to 3.11 refuse. Older interpreters fail at parse."""
    if not hasattr(tokenize, "FSTRING_START"):
        return []
    hits, stack = [], []
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type == tokenize.FSTRING_END:
            stack.pop()
        elif tok.type in (tokenize.STRING, tokenize.FSTRING_START):
            body = tok.string.lstrip("fFrRbBuU")
            d = body[:3] if body[:3] in ('"""', "'''") else body[:1]
            if any(d.startswith(o) if len(o) == 1 else d == o for o in stack):
                hits.append(tok.start[0])
            if tok.type == tokenize.FSTRING_START:
                stack.append(d)
    return hits


class PythonSyntaxFloorTests(unittest.TestCase):
    def test_scripts_and_hooks_parse_on_python_39(self):
        bad = []
        for d in (HERE, HERE.parent / "hooks"):
            for f in sorted(d.glob("*.py")):
                text = f.read_text(encoding="utf-8")
                try:
                    ast.parse(text, str(f), feature_version=(3, 9))
                except SyntaxError as e:
                    bad.append("%s:%s %s" % (f.name, e.lineno, e.msg))
                    continue
                bad += ["%s:%s f-string reuses its own quote" % (f.name, n) for n in _reused_fstring_quotes(text)]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
