"""Main loop: a second task in a session meets the same phase gates as the first (replayed on the real hook commands)."""

import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import atlas_phase_rig as rig

FIRST = rig.SCENARIOS["small fix"]["prompts"][0]
DONE = rig.reply("**ATLAS** | \u2713 done | total() adds; its test passes", "say done again")
SUB = "from calc import add\n\n\ndef total(xs):\n    return sum(xs) + %d\n"
TEST = "from total import total\n\n\ndef test_total():\n    assert total([1, 2]) == 3\n"
CHECK = "python3 -m pytest -q test_total.py"
PLAN = ("record-plan --claim 'total is off by one' --evidence total.py:5 --check '%s' --reason-regex 'assert 4 == 3'" % CHECK)


def flow(*prompts, mode=""):
    """Rows of the prompts that follow a finished first task."""
    first = (FIRST[0], [s for s in FIRST[1] if s["tool"] != "wait"])
    with tempfile.TemporaryDirectory(prefix="loop-second-") as tmp:
        side = rig.Side(Path(tmp) / "p", {"test_seconds": 0, "armed": True})
        if mode:
            side.env["ATLAS_MODE"] = mode
        # what SessionStart leaves behind, which the rig does not run: the Stop gate finds shell edits against it
        snap = f"import sys; sys.path.insert(0, {str(rig.PLUGIN / 'hooks')!r}); import session_boot_core as b; b.write_dirty_snapshot({str(side.root)!r}, {side.sid!r})"
        subprocess.run([sys.executable, "-c", snap], env=side.env, cwd=side.root, check=True)
        rows = rig.run_claude(side, {"prompts": [first, *prompts]})
    assert rows[len(first[1]) - 1]["phase"] == "done"
    return rows[len(first[1]):]


def test_thanks_after_done_costs_nothing():
    rows = flow(("thanks, looks good", [rig.READ, rig.reply("**ATLAS** | \u2713 done | glad it works", "answer")]))
    assert [(r["denied"], r["phase"]) for r in rows] == [(False, "done")] * 2


def test_a_second_task_cannot_ship_untested_code():
    rows = flow(("add a total helper in total.py", [rig.write("total.py", "1/0\n", "new file"), DONE]))
    assert rows[0]["denied"] and "started again" in rows[0]["why"] and "record-plan" in rows[0]["why"]
    assert rows[0]["phase"] == "research" and rows[1]["denied"]


def test_a_second_task_written_through_the_shell_is_held_at_stop():
    rows = flow(("add a total helper in total.py", [rig.bash("printf '1/0\\n' > total.py", "shell edit"), DONE]))
    assert not rows[0]["denied"] and rows[1]["denied"] and "record-plan" in rows[1]["why"]


def test_a_second_task_done_properly_meets_no_refusal():
    check = [rig.bash(CHECK, "seat runs the check"),
             rig.bash('python3 "{PLUGIN}/scripts/atlas_finding.py" --id S2 --status verified --title "total adds" '
                      "--evidence total.py:5 --reproduction 'pytest' --by atlas:verifier", "seat records the finding")]
    rows = flow(("total() in total.py is off by one, fix it", [
        rig.bash("printf '%s' '" + SUB % 1 + "' > total.py; printf '%s' '" + TEST + "' > test_total.py", "the broken file"),
        rig.READ, rig.bash(CHECK, "it fails"), rig.cli(PLAN, "record-plan"),
        rig.write("total.py", SUB % 0, "fix it"), rig.bash(CHECK, "it passes"),
        rig.task("verifier", "verify/low", "verifier", check),
        rig.write("docs/CHANGELOG.md", rig.CHANGELOG + "- total.py: total() adds.\n", "changelog"), DONE,
    ]))
    assert not [r for r in rows if r["denied"]], [(r["label"], r["why"][:600]) for r in rows if r["denied"]]
    assert rows[-1]["phase"] == "done"


def test_the_first_tasks_verdict_does_not_close_the_second():
    rows = flow(("total() in total.py is off by one, fix it", [
        rig.bash("printf '%s' '" + SUB % 1 + "' > total.py; printf '%s' '" + TEST + "' > test_total.py", "the broken file"),
        rig.READ, rig.bash(CHECK, "it fails"), rig.cli(PLAN, "record-plan"),
        rig.write("total.py", SUB % 0, "fix it"), rig.bash(CHECK, "it passes"), DONE,
    ]))
    assert rows[-1]["denied"] and "verified finding" in rows[-1]["why"]


def test_team_mode_keeps_the_18_x_ledger():
    rows = flow(("add a total helper in total.py", [rig.write("total.py", "1/0\n", "new file")]), mode="team")
    assert rows[0]["phase"] == "done"  # 18.x: a finished ledger stays finished
