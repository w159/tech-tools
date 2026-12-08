"""Audit batch 2 (A-012, A-013, A-075, A-077, A-076): gate_rerun cwd, shell tools, ineligible proofs,
one findings row per session, gate.sh; done_claim's eval code stays out of the Stop path."""

import os as _iso_os
import sys as _iso_sys

_iso_sys.path.insert(
    0, _iso_os.path.join(_iso_os.path.dirname(_iso_os.path.abspath(__file__)), "..", "scripts")
)
import _test_isolation  # noqa: F401,E402
import json  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
import tempfile  # noqa: E402
import unittest  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(0, _iso_os.path.dirname(__file__))
import gate_rerun  # noqa: E402

CTX = "mcp__plugin_context-mode_context-mode__ctx_execute"
BATCH = "mcp__plugin_context-mode_context-mode__ctx_batch_execute"


def _transcript(path, calls):
    """calls: [(tool_name, input, cwd)]; each gets a successful tool_result."""
    lines = []
    for i, (name, inp, cwd) in enumerate(calls):
        lines.append(json.dumps({"type": "assistant", "cwd": cwd, "message": {"content": [
            {"type": "tool_use", "id": f"t{i}", "name": name, "input": inp}]}}))
        lines.append(json.dumps({"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": f"t{i}", "is_error": False, "content": "1 passed"}]}}))
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


class BatchTwoTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        (self.root / "pkg").mkdir()
        self.tp = str(self.root / "t.jsonl")

    def last(self, calls):
        _transcript(self.tp, calls)
        return gate_rerun.last_test_command(self.tp, None, self.root)

    # A-012
    def test_recorded_cwd_inside_root_is_kept(self):
        got = self.last([("Bash", {"command": "pytest -q"}, str(self.root / "pkg"))])
        self.assertEqual(gate_rerun.normalize(got, self.root), (["pytest", "-q"], self.root / "pkg"))

    def test_cwd_at_root_leaves_command_alone(self):
        self.assertEqual(self.last([("Bash", {"command": "pytest -q"}, str(self.root))]), "pytest -q")

    def test_cwd_outside_root_is_not_rerun(self):
        self.assertIsNone(self.last([("Bash", {"command": "pytest -q"}, tempfile.mkdtemp())]))

    # A-013
    def test_context_mode_tools_count_as_test_runs(self):
        self.assertEqual(self.last([(CTX, {"language": "shell", "code": "pytest -q"}, str(self.root))]), "pytest -q")
        self.assertEqual(
            self.last([(BATCH, {"commands": [{"label": "a", "command": "go test"}], "queries": []}, str(self.root))]),
            "go test",
        )
        self.assertIsNone(self.last([(CTX, {"language": "python", "code": "pytest -q"}, str(self.root))]))

    # A-075
    def test_collect_only_and_help_are_not_proof(self):
        for cmd in ("pytest --collect-only", "pytest --co -q", "pytest -h", "pytest --help", "npm test --passWithNoTests"):
            self.assertIsNone(gate_rerun.normalize(cmd, self.root), cmd)

    def test_write_proof_reuses_one_row_per_session(self):
        result = {"cwd": str(self.root), "command": "pytest -q", "exit": 0, "seconds": 1.0, "tail": "ok"}
        for _ in range(3):
            gate_rerun.write_proof(self.root, "sess-1", result)
        gate_rerun.write_proof(self.root, "sess-2", result)
        rows = json.loads((self.root / gate_rerun.FINDINGS_REL).read_text())
        self.assertEqual(sorted(r["session"] for r in rows), ["sess-1", "sess-2"])

    # A-077
    def test_gate_sh_is_allowed(self):
        for cmd in ("bash scripts/gate.sh", "scripts/gate.sh", "bash scripts/gate.sh full"):
            self.assertIsNotNone(gate_rerun.normalize(cmd, self.root), cmd)

    # A-076
    def test_stop_path_import_does_not_load_eval_module(self):
        code = "import sys, done_claim; assert 'done_claim_eval' not in sys.modules; done_claim.metrics; " \
               "assert 'done_claim_eval' in sys.modules"
        proc = subprocess.run([sys.executable, "-c", code], cwd=_iso_os.path.dirname(__file__),
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main()
