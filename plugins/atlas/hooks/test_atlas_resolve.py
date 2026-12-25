"""Scope resolver: table rows, matrix invariants, omp parity, determinism."""

import json
import os
import random
import re
import subprocess
import sys
import unittest
import unittest.mock
from pathlib import Path

ATLAS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ATLAS / "scripts"))
sys.path.insert(0, str(ATLAS / "hooks"))
import _test_isolation  # noqa: F401,E402
import atlas_resolve as ar  # noqa: E402

MATRIX = json.loads((ATLAS / "contracts" / "scope-matrix.json").read_text())


def _fm_effort(role):
    m = re.search(
        r"^effort:\s*(\S+)", (ATLAS / "agents" / f"{role}.md").read_text(), re.M
    )
    assert m is not None, role
    return m.group(1)


ROWS = [
    # (class, effort) -> [(role, count, effort, tools_profile)], isolation
    ("implement", "low", [("implementer", 1, "medium", "edit")], "shared"),
    (
        "implement",
        "medium",
        [("implementer", 2, "medium", "edit"), ("verifier", 1, "medium", "exec")],
        "shared",
    ),
    (
        "fix",
        "high",
        [
            ("explorer", 2, "low", "read"),
            ("implementer", 1, "medium", "edit"),
            ("verifier", 1, "medium", "exec"),
        ],
        "shared",
    ),
    (
        "verify",
        "high",
        [
            ("verifier", 2, "medium", "exec"),
            ("completeness-critic", 1, "medium", "read"),
        ],
        "shared",
    ),
    ("docs", "low", [("docs-curator", 1, "low", "edit")], "shared"),
    ("ui-test", "medium", [("ui-runtime-tester", 2, "low", "exec")], "shared"),
]


class Resolve(unittest.TestCase):
    def test_rows(self):
        for cls, eff, team, iso in ROWS:
            r = ar.resolve(cls, eff)
            got = [
                (t["role"], t["count"], t["effort"], t["tools_profile"])
                for t in r["team"]
            ]
            self.assertEqual(got, team, (cls, eff))
            self.assertEqual(r["isolation"], iso)

    def test_invariants(self):
        for cls, levels in MATRIX["classes"].items():
            self.assertEqual(sorted(levels), ["high", "low", "medium"], cls)
            for eff, cell in levels.items():
                total = sum(t["count"] for t in cell["team"])
                self.assertLessEqual(cell["max_parallel"], 5)
                self.assertLessEqual(
                    max(t["count"] for t in cell["team"]), cell["max_parallel"]
                )
                # One workspace for every team: workers share the tree and coordinate (crew leases,
                # IRC), never isolated worktree/branch copies.
                self.assertEqual(cell["isolation"], "shared", (cls, eff))
                for t in cell["team"]:
                    self.assertTrue(
                        (ATLAS / "agents" / f"{t['role']}.md").exists(), t["role"]
                    )
                    self.assertEqual(
                        t["effort"], _fm_effort(t["role"]), (cls, eff, t["role"])
                    )
                self.assertGreater(total, 0)
                self._seat_rule(cls, eff, cell["team"])

    def _seat_rule(self, cls, eff, team):
        """Rule: a role may fill several specs of one cell only when every such spec has its own `seat`
        label ([a-z0-9-]); that label, not the model, is what tells the seats apart. Seat effort still
        equals the role's frontmatter effort, so one effort rule covers every seat."""
        by_role = {}
        for t in team:
            by_role.setdefault(t["role"], []).append(t.get("seat", ""))
            if "seat" in t:
                self.assertRegex(t["seat"], r"^[a-z0-9]+(-[a-z0-9]+)*$", (cls, eff))
        for role, seats in by_role.items():
            if len(seats) > 1:
                self.assertNotIn("", seats, (cls, eff, role))
                self.assertEqual(len(seats), len(set(seats)), (cls, eff, role))

    def test_seat_rule_rejects_unlabelled_or_repeated_seats(self):
        with self.assertRaises(AssertionError):
            self._seat_rule("c", "e", [{"role": "r"}, {"role": "r"}])
        with self.assertRaises(AssertionError):
            self._seat_rule("c", "e", [{"role": "r", "seat": "a"}, {"role": "r", "seat": "a"}])
        self._seat_rule("c", "e", [{"role": "r", "seat": "a"}, {"role": "r", "seat": "b"}, {"role": "q"}])

    def test_resolver_passes_the_seat_label_and_each_seat_model_through(self):
        team = ar.resolve("db-audit", "medium")["team"]
        got = [(t["role"], t["seat"], t["model"]) for t in team]
        self.assertEqual(
            [("db-prober", "inventory", "haiku"), ("db-prober", "privileges", "sonnet")], got
        )

    def test_unknown_raises(self):
        with self.assertRaises(ValueError):
            ar.resolve("nope", "low")
        with self.assertRaises(ValueError):
            ar.resolve("fix", "extreme")

    def test_deterministic(self):
        paths = ["b/x.py", "a/y.py", "./a/y.py", "c//z.py"]
        outs = set()
        for _ in range(100):
            random.shuffle(paths)
            outs.add(json.dumps(ar.resolve("fix", "high", paths), sort_keys=True))
        self.assertEqual(len(outs), 1)
        self.assertEqual(
            json.loads(outs.pop())["file_scope"], ["a/y.py", "b/x.py", "c/z.py"]
        )

    def test_omp_thinking_parity(self):
        """Every matrix role's omp thinking level follows the tiering mapping (none/low -> off, medium/high -> low)."""
        src = (ATLAS / "omp" / "atlas-agents.ts").read_text()
        block = re.search(r"ATLAS_THINKING_LEVELS[^{]*\{(.*?)\n\};", src, re.S)
        assert block is not None
        omp = dict(re.findall(r'"?([\w-]+)"?:\s*"(\w+)"', block.group(1)))
        for cls, levels in MATRIX["classes"].items():
            for cell in levels.values():
                for t in cell["team"]:
                    lvl = omp[t["role"]]
                    # design mapping: none/low -> off, medium/high -> low
                    self.assertEqual(
                        lvl, "low" if t["effort"] in ("medium", "high") else "off", t["role"]
                    )

    def test_tripwire_advisory(self):
        sys.path.insert(0, str(ATLAS / "hooks"))
        import dispatch_tripwire_core as dt

        with unittest.mock.patch.dict(os.environ, {"ATLAS_MODE": "team"}):
            note = dt._scope_problem(
                {"prompt": "SCOPE: fix/low", "subagent_type": "atlas:verifier"}
            )
        self.assertIn("DENY", note)
        self.assertEqual(
            dt._scope_problem(
                {"prompt": "SCOPE: fix/low", "subagent_type": "atlas:implementer"}
            ),
            "",
        )
        self.assertEqual(
            dt._scope_problem({"prompt": "no scope line", "subagent_type": "x"}), ""
        )
        self.assertIn(
            "atlas_resolve.py",
            dt._scope_problem({"prompt": "no scope line", "subagent_type": "atlas:x"}),
        )

    def test_cli(self):
        out = subprocess.run(
            [
                sys.executable,
                str(ATLAS / "scripts" / "atlas_resolve.py"),
                "fix",
                "low",
                "--paths",
                "b,a",
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        self.assertEqual(json.loads(out), ar.resolve("fix", "low", ["b", "a"]))

    def test_audit_explorers_run_on_sonnet_and_plain_fix_stays_haiku(self):
        # Reading-heavy audit seats need full reads; haiku returned grep surveys.
        for eff in ("low", "medium", "high"):
            explorers = [t for t in ar.resolve("audit", eff)["team"] if t["role"] == "explorer"]
            self.assertTrue(explorers, eff)
            for t in explorers:
                self.assertEqual(t["model"], "sonnet", eff)
        fix = [t for t in ar.resolve("fix", "medium")["team"] if t["role"] == "explorer"]
        self.assertEqual([t["model"] for t in fix], ["haiku"])

    def test_aliases(self):
        self.assertEqual(ar.resolve("explore", "med"), ar.resolve("audit", "medium"))
        self.assertEqual(ar.resolve("feature", "hi"), ar.resolve("implement", "high"))
        self.assertEqual(ar.resolve("research", "lo")["task_class"], "audit")
        with self.assertRaises(ValueError):
            ar.resolve("nope", "med")


class CliAlwaysJsonTest(unittest.TestCase):
    """Every CLI outcome is one JSON object on stdout, so `| json.load(sys.stdin)` never hits char 0."""

    def _cli(self, *argv):
        p = subprocess.run(
            [sys.executable, str(ATLAS / "scripts" / "atlas_resolve.py"), *argv],
            capture_output=True,
            text=True,
            timeout=60,
        )
        return p.returncode, json.loads(p.stdout), p.stderr

    def test_valid_calls_print_the_cell(self):
        for cls, eff in (("fix", "low"), ("implement", "low"), ("fix", "medium")):
            rc, doc, _ = self._cli(cls, eff)
            self.assertEqual((0, cls), (rc, doc["task_class"]))
        rc, doc, _ = self._cli("--paths", "b,a", "implement", "medium")
        self.assertEqual((0, ["a", "b"]), (rc, doc["file_scope"]))

    def test_error_paths_print_json_error_and_exit_2(self):
        for argv in ((), ("fix",), ("fix", "low", "extra"), ("nope", "low"), ("fix", "nope"), ("fix", "low", "--paths")):
            rc, doc, err = self._cli(*argv)
            self.assertEqual((2, False), (rc, doc["ok"]), argv)
            self.assertTrue(doc["error"] and err.strip(), argv)


if __name__ == "__main__":
    unittest.main()
