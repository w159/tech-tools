"""Regressions from the 2026-12-09 audit of gate block loops (41 loops in 22 sessions over 14 days).

- In 34 of 79 gaps between two Stop-hook blocks of one chain the model made no tool call at all: a text-only
  reply changes nothing the gate checks, so the identical re-block is pure waste. The gate now allows the Stop
  on the first idle repeat instead of the third (letters whose fix IS the reply text, (n) and (r), excepted).
- The re-run shortcut the block text offers missed test commands whose output went to a file
  (`npx vitest run ... > out.txt 2>&1`), the form context-mode routing pushes the model toward, so (m) and
  the paperwork letters stayed open after a green run (live c02b2446).
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", "scripts"))
sys.path.insert(0, _HERE)
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)

import atlas_hook_guard  # noqa: E402
import completion_gate_core as gate  # noqa: E402
import gate_rerun  # noqa: E402


def _line(kind, content):
    role = "assistant" if kind == "assistant" else "user"
    return json.dumps({"type": kind, "message": {"role": role, "content": content}})


_BLOCK = _line("user", "Stop hook feedback:\n[atlas] Definition-of-done gate: (b) still open")
_TEXT = _line("assistant", [{"type": "text", "text": "**ATLAS** | ⛔ blocked | still open"}])
_TOOL = _line("assistant", [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "ls"}}])


class IdleSinceLastBlockTest(unittest.TestCase):
    def _transcript(self, *lines):
        fd, path = tempfile.mkstemp(suffix=".jsonl")
        with os.fdopen(fd, "w") as fh:
            fh.write("\n".join(lines) + "\n")
        self.addCleanup(os.remove, path)
        return path

    def test_text_only_reply_after_a_block_is_idle(self):
        self.assertTrue(gate._idle_since_last_block(self._transcript(_TOOL, _BLOCK, _TEXT)))

    def test_a_tool_call_after_the_block_is_not_idle(self):
        self.assertFalse(gate._idle_since_last_block(self._transcript(_BLOCK, _TOOL, _TEXT)))

    def test_no_block_in_the_transcript_is_not_idle(self):
        self.assertFalse(gate._idle_since_last_block(self._transcript(_TOOL, _TEXT)))

    def test_missing_transcript_is_not_idle(self):
        self.assertFalse(gate._idle_since_last_block(""))
        self.assertFalse(gate._idle_since_last_block("/nonexistent/x.jsonl"))


class IdleRepeatEndsTheChainTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        p = mock.patch.object(atlas_hook_guard, "_state_dir", return_value=self.tmp.name)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_first_block_still_blocks(self):
        self.assertFalse(gate._block_loop_state("s1", ["b"], continuation=False, idle=True)[1])

    def test_idle_identical_repeat_is_allowed(self):
        gate._block_loop_state("s2", ["b", "i"], continuation=False)
        self.assertTrue(gate._block_loop_state("s2", ["b", "i"], continuation=True, idle=True)[1])

    def test_working_repeat_keeps_the_normal_cap(self):
        gate._block_loop_state("s3", ["b"], continuation=False)
        self.assertFalse(gate._block_loop_state("s3", ["b"], continuation=True, idle=False)[1])

    def test_reply_text_letters_keep_the_normal_cap(self):
        for letters in (["n"], ["r"], ["l", "n"]):
            sid = "s4" + "".join(letters)
            gate._block_loop_state(sid, letters, continuation=False)
            self.assertFalse(gate._block_loop_state(sid, letters, continuation=True, idle=True)[1], letters)

    def test_idle_after_a_fresh_stop_is_not_a_repeat(self):
        gate._block_loop_state("s5", ["b"], continuation=False)
        self.assertFalse(gate._block_loop_state("s5", ["b"], continuation=False, idle=True)[1])


class RedirectedTestRunIsRerunnableTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "web").mkdir()

    def test_output_redirected_to_a_file_is_accepted(self):
        for cmd in (
            "npx vitest run a.test.tsx > /tmp/vt.txt 2>&1",
            "npx vitest run a.test.tsx >/tmp/vt.txt",
            "python3 -m pytest -q >> out.log 2>&1",
            "python3 -m pytest -q &> out.log",
            "python3 -m pytest -q 2>&1 > out.log",
        ):
            got = gate_rerun.normalize(cmd, self.root)
            self.assertIsNotNone(got, cmd)
            self.assertNotIn(">", " ".join(got[0]), cmd)

    def test_live_c02b2446_shape_yields_the_test_segment(self):
        cmd = (
            f"cd {self.root}/web && npx vitest run a.test.tsx b.test.tsx > /private/tmp/s/vt.txt 2>&1; "
            "echo VITEST_EXIT=$?; tail -5 /private/tmp/s/vt.txt"
        )
        part = gate_rerun.runnable_part(cmd, self.root, ran=True)
        self.assertIsNotNone(part)
        self.assertIn("npx vitest run a.test.tsx b.test.tsx", part)

    def test_redirect_to_a_substitution_is_still_rejected(self):
        for cmd in (
            "python3 -m pytest -q > $(rm -rf x)",
            "python3 -m pytest -q > `id`",
            "python3 -m pytest -q < input.txt",
        ):
            self.assertIsNone(gate_rerun.normalize(cmd, self.root), cmd)


if __name__ == "__main__":
    unittest.main()


class NoPhaseCopiesOfThePromptTest(unittest.TestCase):
    """PLAN rows: atlas no longer writes one copy of the prompt per phase, and (o) asks for re-tags, not copies."""

    def test_prompt_hook_writes_no_plan_rows(self):
        import prompt_optimizer_core as po

        self.assertFalse(hasattr(po, "plan_upfront"))

    def test_phase_reason_names_no_scaffold(self):
        text = gate._phases_reason_part(["implement", "verify"], {"itemPhasePrefix": "[<phase>] "}, "s1")
        self.assertNotIn("scaffold", text)
        self.assertIn("[implement] <step>", text)
