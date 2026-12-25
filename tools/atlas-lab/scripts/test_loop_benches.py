"""loop_fold_bench.py and loop_replay_bench.py: folders and briefs build, hidden checks tell good work from none, and the
replay shows the loop finishing a change that team mode stops."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import loop_fold_bench as fold
import loop_replay_bench as replay

RESULTS = fold.HERE.parents[2] / "docs/audits/2026-12-25_atlas-19.0.0-single-loop"


def test_build_writes_folders_and_briefs_that_never_name_the_checks(tmp_path):
    assert fold.main(["build", "--work", str(tmp_path), "--runs", "1", "--only", "steps"]) == 0
    briefs = list((tmp_path / "briefs").glob("steps-*.md"))
    assert {b.name.split("-")[1] for b in briefs} >= {"folded", "kept"}
    for b in briefs:
        assert "loop_fold_cases" not in b.read_text() and "hidden" not in b.read_text().lower()


def test_untouched_folders_do_not_score_full_marks(tmp_path):
    out = tmp_path / "s.json"
    fold.main(["build", "--work", str(tmp_path), "--runs", "1", "--only", "steps"])
    fold.main(["score", "--work", str(tmp_path), "--json", str(out)])
    rows = json.loads(out.read_text())
    assert rows and all(r["passed"] < r["total"] for r in rows)


@pytest.mark.parametrize("mode,refused", [("team", True), ("", False)])
def test_replay_loop_mode_lets_the_lead_finish_a_change_across_files(mode, refused):
    row = replay.replay(replay.rig.PLUGIN, mode, "change across 5 files")
    assert bool(row["refused"]) is refused, row
    assert row["files_done"] == ("0/5" if refused else "5/5")


def test_saved_numbers_match_what_the_docs_quote():
    rows = {(r["version"], r["task"]): r for r in json.loads((RESULTS / "hook-replay.json").read_text())}
    assert rows["dad0a61", "change across 5 files"]["refused"] == 15
    assert rows["this tree", "change across 5 files"]["refused"] == 0
