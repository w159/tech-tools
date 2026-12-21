"""S5 (docs/plans/2026-12-21-phase-gates.md section 7): atlas_gates.py has a `phases` group read from the ledger.

The group is built from the ledger alone: every test here runs with zero todos and no atlas DB. The ledger is
created through the spec's library names (atlas_phase.hook_init, update, ledger_path); a tamper is a hand edit of the
file after signing, which verify_sig must catch.
"""

import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _test_isolation  # noqa: F401,E402
import pytest  # noqa: E402

import atlas_gates  # noqa: E402
import atlas_phase  # noqa: E402

SID = "sess-phases-5"


@pytest.fixture
def env(tmp_path, monkeypatch):
    """A tmp root (ledger dir) and a tmp ATLAS_HOME (the HMAC key): never the real ~/.atlas or .atlas/.run."""
    home = tmp_path / "home"
    home.mkdir()
    root = tmp_path / "root"
    (root / ".atlas" / ".run").mkdir(parents=True)
    monkeypatch.setenv("ATLAS_HOME", str(home))
    monkeypatch.setenv("ATLAS_DB", str(tmp_path / "none.db"))
    return root, home


def _make_ledger(root, phase="test"):
    # ASSUMED signature: hook_init(root, sid, cls, effort); the spec lists the name but not the arguments.
    atlas_phase.hook_init(str(root), SID, "implement", "high")

    def to_phase(doc):
        doc["phase"] = phase
        doc["display"] = phase
        doc["phases"]["research"] = {"met": True, "at": 1797843800, "artifact": {"recall": True, "reads": 3}}
        doc["check"] = {"cmd": "python3 -m pytest -q x/test_a.py", "key": "k", "red": None, "green": None}

    atlas_phase.update(str(root), SID, to_phase)


def _phases(root):
    out = atlas_gates.build(SID, str(root))
    (grp,) = [g for g in out["groups"] if g["id"] == "phases"]
    return grp


def test_json_has_phases_group_with_no_todos(env):
    root, _ = env
    _make_ledger(root)
    assert not (root / ".atlas" / ".run" / "todos.json").exists()
    grp = _phases(root)
    assert grp["title"] == "Phase ledger"
    assert grp["class"] == "implement" and grp["effort"] == "high"
    assert grp["current"] == "test" and grp["display"] == "test"
    assert grp["tamper"] is False
    assert not grp.get("error")
    ids = [ln["id"] for ln in grp["lines"]]
    assert ids[: ids.index("test") + 1] == ["research", "theory", "test"]  # one line per phase on the path, in order


def test_every_phase_on_the_path_has_a_line_met_current_or_pending(env):
    root, _ = env
    _make_ledger(root)
    grp = _phases(root)
    path = ["research", "theory", "test", "validate", "implement", "verify", "docs", "done"]  # the `full` path
    assert [ln["id"] for ln in grp["lines"]] == path
    states = [ln["state"] for ln in grp["lines"]]
    assert states == ["met", "met", "pending"] + ["pending"] * 5
    ahead = grp["lines"][-1]
    assert ahead["ok"] is False and ahead["pending"] is True  # a phase not reached is pending, never a denial
    assert ahead["detail"]


def test_met_line_has_state_and_artifact_text(env):
    root, _ = env
    _make_ledger(root)
    line = {ln["id"]: ln for ln in _phases(root)["lines"]}["research"]
    assert line["ok"] is True and line["state"] == "met"
    assert isinstance(line["artifact"], str) and line["artifact"]
    assert line["at"] == 1797843800


def test_pending_line_names_the_missing_artifact_and_a_fix_command(env):
    root, _ = env
    _make_ledger(root)
    line = {ln["id"]: ln for ln in _phases(root)["lines"]}["test"]
    assert line["ok"] is False and line["state"] == "pending" and line["pending"] is True
    assert "python3 -m pytest -q x/test_a.py" in line["detail"]  # "red run of <check.cmd>"
    assert line["fix"]


def test_tamper_true_on_a_bad_signature(env):
    root, _ = env
    _make_ledger(root, phase="theory")
    path = atlas_phase.ledger_path(str(root), SID)
    doc = json.loads(open(path, encoding="utf-8").read())
    doc["phase"] = "implement"  # the lead's forged advance; sig left as signed
    doc["display"] = "implement"
    open(path, "w", encoding="utf-8").write(json.dumps(doc))
    grp = _phases(root)
    assert grp["tamper"] is True
    assert not any(ln["state"] == "met" and ln["id"] == "implement" for ln in grp["lines"])


def test_no_ledger_gives_empty_lines_and_no_ledger_detail(env):
    root, _ = env
    grp = _phases(root)
    assert grp["lines"] == []
    assert grp["detail"] == "no ledger"
    assert not grp.get("error")


def test_cli_json_prints_the_phases_group(env):
    root, home = env
    _make_ledger(root)
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "atlas_gates.py")
    run = subprocess.run(
        [sys.executable, script, "--session", SID, "--root", str(root), "--json"],
        capture_output=True, text=True, timeout=60,
        env={**os.environ, "ATLAS_HOME": str(home), "ATLAS_DB": str(root / "none.db")},
    )
    assert run.returncode == 0, run.stderr
    ids = [g["id"] for g in json.loads(run.stdout)["groups"]]
    assert "phases" in ids
