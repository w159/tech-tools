"""atlas_rounds.py: rounds until a command proves the task done. Real files, real checks, a clock of its own."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _test_isolation  # noqa: F401,E402
import atlas_rounds as al  # noqa: E402

SID = "s-1"
T0 = 1_800_000_000.0


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "shop"
        (self.root / ".atlas" / ".run").mkdir(parents=True)
        for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "--allow-empty", "-m", "start"]):
            subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)
        self.now = T0

    def start(self, **spec):
        return al.start(self.root, SID, {"task": "fix the rounding", "until": "test -f done", **spec}, self.now)

    def step(self, ended=None, runner="r1", note=""):
        return al.step(self.root, SID, runner, ended, note, self.now)

    def write(self, name, text="x"):
        (self.root / name).write_text(text)

    def loop(self):
        return al.load(self.root, SID)

    def verdict(self, **v):
        (self.root / ".atlas/.run/stop-verdict.json").write_text(json.dumps({"sessions": {SID: v}}))


class GoalTest(Base):
    def test_rounds_go_on_until_the_check_passes(self):
        self.start()
        one = self.step()
        self.assertEqual((one["do"], one["loop"]["round"]), ("round", 1))
        for part in ("round 1 of 10", "Task: fix the rounding", "test -f done", "It exits 1 now"):
            self.assertIn(part, one["prompt"])
        self.assertEqual(self.step()["do"], "none")  # its turn still runs: asked twice, sent once
        self.write("a.py")
        self.assertEqual(self.step("ok")["loop"]["round"], 2)
        self.write("done")
        end = self.step("ok")
        self.assertEqual((end["do"], end["loop"]["status"], end["loop"]["why"]), ("none", "met", "The check passes after 2 rounds"))
        self.assertEqual(self.step()["do"], "none")
        row = json.loads((self.root / ".atlas/.run/loops.jsonl").read_text())
        self.assertEqual((row["status"], row["rounds"]), ("met", 2))

    def test_a_check_that_passes_already_costs_no_round(self):
        self.write("done")
        self.start()
        self.assertEqual((self.step()["loop"]["status"], self.loop()["round"]), ("met", 0))

    def test_the_cap(self):
        self.start(max=2)
        self.step()
        self.write("a")
        self.step("ok")
        self.write("b")
        end = self.step("ok")["loop"]
        self.assertEqual((end["status"], end["why"], end["round"]), ("capped", "All 2 rounds are used", 2))

    def test_the_time_given(self):
        self.start(**{"for": "10m"})
        self.step()
        self.write("a")
        self.now += 601
        self.assertEqual((self.step("ok")["loop"]["status"], self.loop()["why"]), ("capped", "The 10m given to it are over"))

    def test_rounds_that_change_nothing_end_it(self):
        self.start(until="echo 'Ran 3 tests in 0.0$RANDOM s'; exit 1")
        self.step()
        again = self.step("ok")
        self.assertIn("The last round changed nothing", again["prompt"])
        end = self.step("ok")["loop"]
        self.assertEqual((end["status"], end["why"]), ("stuck", "2 rounds in a row changed nothing"))

    def test_a_changed_untracked_or_committed_file_is_progress(self):
        self.start()
        self.step()
        self.write("new.py", "1")
        self.assertFalse(self.step("ok")["loop"]["rounds"][0]["same"])
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True)
        subprocess.run(["git", "commit", "-qm", "new"], cwd=self.root, check=True)
        self.assertFalse(self.step("ok")["loop"]["rounds"][1]["same"])
        (self.root / ".atlas/.run/noise").write_text("atlas writes its own files")
        self.assertTrue(self.step("ok")["loop"]["rounds"][2]["same"])

    def test_a_check_that_cannot_run_is_not_a_failing_one(self):
        self.start(until="no-such-command-here")
        end = self.step()["loop"]
        self.assertEqual((end["status"], end["round"]), ("stuck", 0))
        self.assertIn("The check cannot run", end["why"])

    def test_a_check_without_an_answer(self):
        self.start(until="sleep 30")
        os.environ["ATLAS_LOOP_CHECK_S"] = "0.2"
        self.addCleanup(os.environ.pop, "ATLAS_LOOP_CHECK_S")
        began = time.time()
        self.assertIn("no answer", self.step()["loop"]["why"])
        self.assertLess(time.time() - began, 5)

    def test_a_loop_that_ends_with_only_the_gate_open_says_so(self):
        self.start()
        self.step()
        self.write("done")
        for _ in range(3):
            self.verdict(blocked=False, open=["Docs updated for code changes"], at=self.now + 1)
            self.step("ok")
        self.assertEqual(self.loop()["status"], "stuck")
        self.assertIn("The check passes, but Atlas's own checks", self.loop()["why"])

    def test_a_passing_check_is_not_enough_while_the_stop_gate_is_open(self):
        self.start()
        self.step()
        self.write("done")
        self.verdict(blocked=False, open=["Docs updated for code changes"], at=self.now + 1)
        go = self.step("ok")
        self.assertEqual((go["do"], go["loop"]["round"]), ("round", 2))
        self.assertIn("still open: Docs updated for code changes", go["prompt"])
        self.verdict(blocked=False, letters=[], at=self.now + 2)
        self.assertEqual(self.step("ok")["loop"]["status"], "met")

    def test_an_old_verdict_holds_nothing(self):
        self.verdict(blocked=True, letters=["r"], at=self.now - 50)
        self.start()
        self.step()
        self.write("done")
        self.assertEqual(self.step("ok")["loop"]["status"], "met")

    def test_agent_rounds_name_the_worker(self):
        self.start(agent="atlas:implementer")
        self.assertIn("one atlas:implementer worker", self.step()["prompt"])


class PauseTest(Base):
    def test_a_turn_that_did_not_end_well_waits_for_the_person(self):
        for ended, note, why in (("aborted", "", "You stopped round 1"), ("asked", "", "It has a question for you"), ("error", "529 Overloaded", "Round 1 failed: 529 Overloaded")):
            al.state_path(self.root, SID).unlink(missing_ok=True)
            self.start()
            self.step()
            self.assertEqual((self.step(ended, note=note)["loop"]["status"], self.loop()["why"]), ("paused", why))
            self.assertEqual(self.step()["do"], "none")
            self.assertEqual(self.step("ok")["do"], "none")

    def test_resume_goes_on_with_the_next_round_and_says_what_was_cut(self):
        self.start()
        self.step()
        self.step("aborted")
        al.change(self.root, SID, "resume", self.now)
        two = self.step()
        self.assertEqual(two["loop"]["round"], 2)
        self.assertIn("Round 1 was cut off", two["prompt"])

    def test_resume_looks_first(self):
        self.start()
        self.step()
        al.change(self.root, SID, "pause", self.now)
        self.write("done")
        al.change(self.root, SID, "resume", self.now)
        self.assertEqual((self.step()["loop"]["status"], self.loop()["round"]), ("met", 1))

    def test_time_paused_is_not_time_used(self):
        self.start(**{"for": "10m"})
        self.step()
        self.step("aborted")
        self.now += 3600
        al.change(self.root, SID, "resume", self.now)
        self.assertEqual(self.step()["do"], "round")

    def test_stop_ends_it_for_good(self):
        self.start()
        self.step()
        self.assertEqual(al.change(self.root, SID, "stop", self.now)["status"], "stopped")
        self.assertEqual((self.step("ok")["do"], self.step()["do"]), ("none", "none"))
        with self.assertRaises(al.LoopError):
            al.change(self.root, SID, "resume", self.now)
        self.start()  # and makes room for the next

    def test_a_stop_pressed_while_the_check_runs_wins(self):
        self.start(until="sleep 0.6; test -f done")
        out = {}
        worker = threading.Thread(target=lambda: out.update(al.step(self.root, SID, "r1", now=self.now)))
        worker.start()
        limit = time.time() + 5
        while not (self.loop() or {}).get("checking") and time.time() < limit:
            time.sleep(0.01)
        al.change(self.root, SID, "stop")
        worker.join()
        self.assertEqual((out["do"], self.loop()["status"], self.loop()["round"]), ("none", "stopped", 0))


class CrashTest(Base):
    def test_a_loop_of_a_dead_process_comes_back_paused_and_runs_no_round_twice(self):
        self.start()
        self.step(runner="old")
        self.assertEqual(self.step(runner="new")["do"], "none")  # not its loop
        back = al.reopen(self.root, SID, "new", self.now)
        self.assertEqual((back["status"], back["why"]), ("paused", "The session ended in round 1"))
        self.assertEqual(self.step("ok", runner="old")["do"], "none")  # the old one, if it still breathes, stands down
        al.change(self.root, SID, "resume", self.now)
        go = self.step(runner="new")
        self.assertEqual([r["n"] for r in go["loop"]["rounds"]], [1, 2])
        self.assertTrue(go["loop"]["rounds"][0]["cut"])

    def test_two_steps_at_once_hand_out_one_round(self):
        self.start(until="sleep 0.2; false")
        got = []
        crowd = [threading.Thread(target=lambda: got.append(al.step(self.root, SID, "r1", now=self.now)["do"])) for _ in range(5)]
        [t.start() for t in crowd]
        [t.join() for t in crowd]
        self.assertEqual(sorted(got), ["none"] * 4 + ["round"])

    def test_a_broken_state_file_is_no_loop(self):
        self.start()
        al.state_path(self.root, SID).write_text("{half")
        self.assertEqual(self.step()["do"], "none")


class TimedTest(Base):
    def test_a_round_fires_on_its_time_and_looks_before_it(self):
        self.start(every="5m", until="test -f done")
        self.assertEqual(self.step()["loop"]["round"], 1)
        self.now += 20
        wait = self.step("ok")
        self.assertEqual((wait["do"], wait["at"], wait["loop"]["status"]), ("wait", T0 + 300, "waiting"))
        self.assertEqual(self.step()["do"], "wait")
        self.now = T0 + 300
        self.assertEqual((self.step()["do"], self.loop()["round"]), ("round", 2))
        self.now += 400  # it took longer than the interval: the next round follows at once, and only one
        self.assertEqual((self.step("ok")["do"], self.loop()["round"]), ("round", 3))
        self.step("ok")
        self.write("done")
        self.now += 300
        self.assertEqual((self.step()["loop"]["status"], self.loop()["round"]), ("met", 3))

    def test_a_poll_may_stay_quiet_longer_than_a_goal(self):
        self.assertEqual((self.start(every="5m")["stall"], self.loop()["max"]), (al.STALL_TIMED, al.MAX_TIMED))

    def test_a_watch_that_finds_nothing_new_goes_on(self):
        self.start(every="5m", until="", max=al.STALL_TIMED + 4)
        self.step()
        for _ in range(al.STALL_TIMED + 2):  # nothing changes, round after round
            self.assertEqual(self.step("ok")["do"], "wait")
            self.now += 300
            self.assertEqual(self.step()["do"], "round")

    def test_without_a_check_the_cap_ends_it(self):
        self.start(every="5m", until="", max=1)
        self.assertNotIn("exits 0", self.step()["prompt"])
        self.now += 10
        self.step("ok")
        self.assertEqual(self.loop()["status"], "capped")


class WordsTest(Base):
    def test_what_is_typed(self):
        self.assertEqual(al.parse("--until 'bun test' don't break the API"), {"until": "bun test", "task": "don't break the API"})
        self.assertEqual(al.parse("every 5m --max=3 check the deploy --until \"curl -f \\\"x\\\"\""), {"every": "5m", "max": "3", "until": 'curl -f "x"', "task": "check the deploy"})
        self.assertEqual(al.parse("30m look at CI"), {"every": "30m", "task": "look at CI"})
        self.assertEqual(al.parse("5 tests fail, fix them"), {"task": "5 tests fail, fix them"})
        with self.assertRaises(al.LoopError):
            al.parse("--untill 'x' fix it")

    def test_a_task_alone_is_handed_to_the_model_to_find_its_check(self):
        out = al.say(self.root, SID, "get the tests green --max 5")
        self.assertIsNone(self.loop())
        self.assertIn(f"--session {SID} --max 5 --until", out["ask"])

    def test_say_starts_pauses_resumes_stops_and_reports(self):
        self.assertIn("No loop", al.say(self.root, SID, "")["say"])
        self.assertIn("ends when `test -f done` passes", al.say(self.root, SID, "--until 'test -f done' fix it")["say"])
        with self.assertRaisesRegex(al.LoopError, "already has a loop"):
            al.say(self.root, SID, "--until true again")
        self.assertIn("paused", al.say(self.root, SID, "pause")["say"])
        self.assertIn("paused. You paused it", al.say(self.root, SID, "status")["say"])
        al.say(self.root, SID, "resume")
        self.assertIn("stopped", al.say(self.root, SID, "stop")["say"])
        with self.assertRaisesRegex(al.LoopError, "no loop to pause"):
            al.say(self.root, SID, "pause")

    def test_refusals(self):
        for spec, words in (({"until": ""}, "proves it is done"), ({"max": "0"}, "--max"), ({"every": "1s"}, "--every"), ({"every": "soon"}, "--every"), ({"task": " "}, "Say what to do"), ({"until": "git push --force origin main"}, "may only look")):
            with self.assertRaisesRegex(al.LoopError, words, msg=str(spec)):
                self.start(**spec)
        self.assertIsNone(self.loop())

    def test_the_command_line(self):
        run = lambda *a: subprocess.run([sys.executable, os.path.join(HERE, "atlas_rounds.py"), *a, "--root", str(self.root), "--session", SID], capture_output=True, text=True)  # noqa: E731
        self.assertEqual(run("start", "--until", "false", "--max", "1", "do", "it").returncode, 0)
        self.assertEqual(json.loads(run("step", "--runner", "r").stdout)["do"], "round")
        self.assertEqual(json.loads(run("step", "--runner", "r", "--ended", "ok").stdout)["loop"]["status"], "capped")
        bad = run("stop")
        self.assertEqual((bad.returncode, "error" in json.loads(bad.stdout)), (1, True))


class LessonTest(Base):
    def test_a_failure_that_was_fixed_becomes_a_lesson(self):
        self.write("test_cart.py", "def test_total():\n    from cart import total\n    assert total() == 3\n")
        self.write("cart.py", "def total():\n    return 2\n")
        self.start(until=f"{sys.executable} -m pytest -q -p no:cacheprovider test_cart.py")
        self.assertIn("1 failed", self.step()["loop"]["last"]["said"])
        self.write("cart.py", "def total():\n    return 1 + 2\n")
        self.assertEqual(self.step("ok")["loop"]["status"], "met")
        rows = json.loads((self.root / ".atlas/memory/lessons.json").read_text())
        rows = rows if isinstance(rows, list) else rows["lessons"]
        self.assertEqual([r["test"] for r in rows], ["test_cart.py::test_total"])


if __name__ == "__main__":
    unittest.main()
