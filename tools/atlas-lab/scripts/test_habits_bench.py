"""habits_bench.py with a stand-in host: a script that takes the same options and writes the same events, no model."""

import json
import os
import shutil
import signal
import subprocess
import sys
import time

import habits_bench as hb
import pytest

CHECKS = """import json, sys
ok = open(sys.argv[1] + "/a.txt").read() == "good\\n"
print(json.dumps({"checks": [{"id": "good", "kind": "ask", "ok": ok, "note": ""}, {"id": "seed", "kind": "regression", "ok": True, "note": ""}]}))
"""
# Fixes a.txt when it is started with Atlas or the rules page; as a judge, scores the folders by what a.txt holds.
HOST = """#!%s
import json, os, sys
a = sys.argv[1:]
prompt = a[-1] if "--mode" in a else a[a.index("-p") + 1]
if "judge.md" in prompt:
    v = {}
    for x in "ABCDEFGHIJ":
        if os.path.isdir(x):
            good = open(x + "/project/a.txt").read() == "good\\n"
            assert "atlas" not in open(x + "/message.md").read().lower() and not os.path.exists(x + "/project/.git")
            v[x] = {"work": 9 if good else 3, "message": 8, "overall": 9 if good else 4,
                    "defects": [] if good else [{"severity": 3, "what": "still bad", "how": "cat a.txt"}]}
    json.dump(v, open("verdict.json", "w"))
    final = "done"
else:
    if os.path.exists(os.path.dirname(os.path.abspath(sys.argv[0])) + "/broken"):
        print(json.dumps({"type": "result", "is_error": True, "result": "usage limit reached"}))
        sys.exit(1)
    if os.path.exists(os.path.dirname(os.path.abspath(sys.argv[0])) + "/slow"):
        import subprocess, time
        subprocess.Popen(["sleep", "300"])
        time.sleep(300)
    os.symlink("nowhere", "dangling")
    helped = "--append-system-prompt" in a or "--plugin-dir" in a or "-e" in a
    if helped:
        open("a.txt", "w").write("good\\n")
    final = "**ATLAS** | x done | a.txt says good" if helped else "looked at it"
if "--mode" in a:
    print(json.dumps({"type": "message_end", "message": {"role": "assistant", "stopReason": "stop", "usage": {"input": 5, "cacheRead": 2, "output": 3},
                      "content": [{"type": "text", "text": final}]}}))
else:
    print(json.dumps({"type": "assistant", "message": {"id": "m1", "usage": {"input_tokens": 1, "output_tokens": 1}}}))
    print(json.dumps({"type": "assistant", "message": {"id": "m1", "usage": {"input_tokens": 7, "output_tokens": 3}}}))
    print(json.dumps({"type": "result", "is_error": False, "result": final}))
"""


@pytest.fixture
def bench(tmp_path, monkeypatch):
    tasks = tmp_path / "tasks"
    tasks.mkdir()
    for name in ("working_rules.md", "judge.md"):
        shutil.copy(os.path.join(hb.TASKS, name), tasks)
    (tasks / "T1.json").write_text(json.dumps(
        {"prompt": "make a.txt good", "points": ["a.txt says good"], "count": 2, "checks": CHECKS,
         "seed": {"a.txt": "bad\n", "run.sh": {"text": "#!/bin/sh\n", "exec": True}, "b": {"b64": "/wA="}}, "ref": {"a.txt": "good\n"}}))
    monkeypatch.setattr(hb, "TASKS", str(tasks))
    hb.STOP.clear()
    host = tmp_path / "host"
    host.write_text(HOST % sys.executable)
    host.chmod(0o755)
    return lambda *args: hb.main(["--bin", str(host), "--work", str(tmp_path / "work"), "--tasks", "T1", *args])


@pytest.mark.parametrize("host", ["claude", "pi"])
def test_every_arm_is_run_checked_and_judged_blind(bench, host, tmp_path, capsys):
    assert bench("--host", host, "--judges", "1", "--model", "m", "--effort", "high") == 0
    out = capsys.readouterr().out
    assert "3 work sessions and 1 judging sessions" in out
    rows = {line.split("\t")[0]: line.split("\t") for line in out.splitlines() if "\t" in line}
    assert rows["plain"][1:7] == ["1", "1/2", "4.0", "3.0", "8.0", "1.0"]
    assert rows["rules"][1:7] == rows["HEAD"][1:7] == ["1", "2/2", "9.0", "9.0", "8.0", "0.0"]
    assert rows["HEAD"][8:] == ["1.0", "7.0", "3.0", "0"]
    saved = json.loads(next((tmp_path / "work").glob("*/results.json")).read_text())
    assert (saved["host"], saved["model"], saved["effort"], len(saved["rows"])) == (host, "m", "high", 3)


def test_a_project_the_checks_cannot_finish_counts_as_failed(bench, tmp_path, capsys):
    spec = hb.load("T1")
    spec["checks"] = "raise SystemExit(3)\n"
    (tmp_path / "tasks" / "T1.json").write_text(json.dumps(spec))
    bench("--arms", "plain", "--judges", "0")
    out = capsys.readouterr().out
    assert "0/2 checks" in out and "CHECKS DID NOT FINISH" in out


def test_sessions_that_cannot_work_are_not_scored(bench, tmp_path, capsys):
    (tmp_path / "broken").write_text("")
    assert bench("--runs", "3", "--jobs", "1", "--judges", "1") == 1
    out = capsys.readouterr().out
    assert "the rest is not started" in out and out.count("ERROR, see") <= 4 and "is not judged" in out
    rows = [line.split("\t") for line in out.splitlines() if "\t" in line][1:]
    assert all(r[1:4] == ["0", "0/0", "-"] for r in rows)


def test_a_timeout_and_ctrl_c_end_what_the_agent_started(bench, tmp_path):
    (tmp_path / "slow").write_text("")
    # a shell starts background jobs, such as the steps of scripts/gate.sh, with Ctrl+C ignored
    code = ("import signal, sys, habits_bench as hb; signal.signal(signal.SIGINT, signal.default_int_handler); hb.TASKS = sys.argv[1]; "
            "sys.exit(hb.main(['--bin', sys.argv[2], '--work', sys.argv[3], '--tasks', 'T1', '--runs', '4']))")
    p = subprocess.Popen([sys.executable, "-c", code, hb.TASKS, str(tmp_path / "host"), str(tmp_path / "w2")],
                         cwd=os.path.dirname(hb.__file__), stdout=subprocess.PIPE, text=True)
    deadline = time.time() + 30
    while time.time() < deadline and len(list((tmp_path / "w2").glob("*/runs/*/stream.jsonl"))) < 2:
        time.sleep(0.2)
    time.sleep(1)
    p.send_signal(signal.SIGINT)
    out = p.communicate(timeout=30)[0]
    assert p.returncode == 1 and "stopping" in out
    assert len(list((tmp_path / "w2").glob("*/runs/*/stream.jsonl"))) == 2, "no further session was started"
    here = subprocess.run(["pgrep", "-f", str(tmp_path / "host")], capture_output=True, text=True).stdout.split()
    assert not here


def test_an_unknown_ref_is_named(bench):
    with pytest.raises(SystemExit, match="no commit or tag named no-such-tag"):
        bench("--arms", "plain,no-such-tag")


def test_a_judge_sees_no_atlas_lines():
    text = hb.blind("Fixed.\n\n**ATLAS** | x done | all good\nLEDGER | 3/3 | now: - | left: -\nThe atlas:verifier agreed.")
    assert text == "Fixed.\n\nall good\nthe tool agreed.\n".replace("the tool agreed", "The the tool agreed")


def test_wrong_names_stop_before_a_session_starts(bench):
    for bad in (["--tasks", "nope"], ["--arms", "plain,plain"]):
        with pytest.raises(SystemExit, match="--tasks takes T1"):
            bench(*bad)


def test_shipped_tasks_are_complete_and_start_unsolved():
    names = sorted(f[:-5] for f in os.listdir(hb.TASKS) if f.endswith(".json"))
    assert names == [f"D{i}" for i in range(1, 7)] + [f"H{i}" for i in range(1, 5)]
    for name in names:
        spec = hb.load(name)
        assert spec["prompt"] and spec["points"] and spec["count"] >= 19 and spec["seed"] != spec["ref"], name


def test_hidden_checks_tell_the_seed_from_a_good_result(tmp_path):
    spec = hb.load("D6")
    got = {}
    for kind in ("seed", "ref"):
        hb.unpack(spec[kind], str(tmp_path / kind))
        checks = hb.score(spec, str(tmp_path / kind), str(tmp_path / ("score-" + kind)))
        got[kind] = (sum(c["ok"] for c in checks), len(checks))
    assert got["ref"] == (20, 20)
    assert got["seed"][0] <= 5 and got["seed"][1] == 20


def test_help_runs():
    p = subprocess.run([sys.executable, hb.__file__, "--help"], capture_output=True, text=True)
    assert p.returncode == 0 and "--host" in p.stdout
