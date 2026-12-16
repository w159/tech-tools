"""atlas_tuning: recommend-then-confirm context/cost settings (opt-in, never silent)."""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _test_isolation  # noqa: F401,E402
import atlas_tuning as t  # noqa: E402


def test_recommend_lists_missing_keys_only():
    recs = t.recommend({"env": {"CLAUDE_AUTOCOMPACT_PCT_OVERRIDE": "70"}})
    keys = {r["key"] for r in recs}
    assert "CLAUDE_AUTOCOMPACT_PCT_OVERRIDE" not in keys
    assert {"MAX_THINKING_TOKENS", "CLAUDE_CODE_SUBAGENT_MODEL"} <= keys


def test_apply_without_yes_writes_nothing(tmp_path):
    p = tmp_path / "settings.json"
    assert t.main(["apply", "--settings", str(p)]) == 0
    assert not p.exists()


def test_apply_yes_merges_env_and_keeps_existing(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text(json.dumps({"model": "opus", "env": {"X": "1"}}))
    assert t.main(["apply", "--settings", str(p), "--yes"]) == 0
    d = json.loads(p.read_text())
    assert d["model"] == "opus" and d["env"]["X"] == "1"
    assert d["env"]["CLAUDE_AUTOCOMPACT_PCT_OVERRIDE"] == "70"


def test_tuning_reference_documents_the_helper():
    ref = os.path.join(HERE, "..", "skills", "atlas-orchestrate", "references", "claude-code-tuning.md")
    text = open(ref, encoding="utf-8").read()
    assert "atlas_tuning.py" in text and "atlas_stage_loop.py" in text and "context_limit_exceeded" in text
