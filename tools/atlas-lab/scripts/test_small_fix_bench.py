"""small_fix_bench.py: the counting and the fixture, without a model."""

import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import small_fix_bench as sfb  # noqa: E402


def _msg(mid, parent=None, **usage):
    return json.dumps({"type": "assistant", "parent_tool_use_id": parent, "message": {"id": mid, "usage": usage}})


def test_tally_counts_each_message_once_with_its_last_usage():
    lines = [
        "not json",
        _msg("m1", input_tokens=2, cache_read_input_tokens=100, output_tokens=1),
        _msg("m1", input_tokens=2, cache_read_input_tokens=100, output_tokens=40),  # same message, next content block
        _msg("m2", parent="toolu_1", input_tokens=3, cache_creation_input_tokens=50, output_tokens=5),
        json.dumps({"type": "user", "message": {"id": "u1"}}),
        json.dumps({"type": "result", "is_error": False, "result": "Fixed\nmore"}),
    ]
    got = sfb.tally(lines)
    assert (got["requests"], got["sub"], got["input"], got["output"]) == (2, 1, 155, 45)
    assert got["error"] is False and got["reply"] == "Fixed"


def test_a_stream_without_a_result_is_an_error():
    assert sfb.tally([_msg("m1")])["error"] is True


def test_the_project_starts_red_and_the_fix_turns_it_green(tmp_path):
    sfb.project(str(tmp_path))
    assert subprocess.run(sfb.CHECK, cwd=tmp_path, capture_output=True).returncode == 1
    (tmp_path / "calc.py").write_text("def add(a, b):\n    return a + b\n")
    sfb.shutil.rmtree(tmp_path / "__pycache__", ignore_errors=True)
    assert subprocess.run(sfb.CHECK, cwd=tmp_path, capture_output=True).returncode == 0
