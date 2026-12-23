#!/usr/bin/env python3
"""Pi seats in atlas_mux: command builder, argparse and lead detection. No tmux, no pi needed."""

import json
import os
import shlex
import tempfile
import unittest
from unittest import mock

import _test_isolation  # noqa: F401  (redirects ~/.atlas to a tempdir)
import atlas_mux as mux
import atlas_pi_seat as seat

HOSTILE = "fix it'; rm -rf / $(id) `id`\n--tools edit @/etc/passwd"


def argv_for(profile, role="explorer", model="haiku", level="low", prompt=HOSTILE):
    return mux.harness_argv("pi", role, prompt, model, level, "BODY", "acceptEdits", tools_profile=profile)


def tools(argv):
    return argv[argv.index("--tools") + 1].split(",")


class PiParserTests(unittest.TestCase):
    def test_harness_pi_is_accepted_everywhere(self):
        p = mux._parser()
        worker = ["--run", "r", "--name", "n", "--harness", "pi", "--agent", "explorer", "--prompt-file", "f"]
        self.assertEqual("pi", p.parse_args(["spawn", *worker]).harness)
        self.assertEqual("pi", p.parse_args(["run-worker", *worker, "--root", "."]).harness)
        self.assertEqual("pi", p.parse_args(["spawn-team", "--harness", "pi"]).harness)

    def test_effort_flag_is_refused(self):
        args = mux._parser().parse_args(
            ["spawn", "--run", "r", "--name", "n", "--harness", "pi", "--agent", "explorer",
             "--prompt-file", __file__, "--effort", "low"]
        )
        self.assertIn("--thinking", mux._validate(args))


class PiCommandTests(unittest.TestCase):
    def test_pane_command_carries_print_model_thinking_tools(self):
        argv = argv_for("read")
        self.assertEqual(["pi", "-p"], argv[:2])
        self.assertEqual("haiku", argv[argv.index("--model") + 1])
        self.assertEqual("low", argv[argv.index("--thinking") + 1])
        self.assertNotIn("--no-session", argv)  # the run is saved so that a cut-off seat can continue
        pane = mux.pane_command({"ATLAS_HARNESS": "pi"}, argv)
        self.assertEqual(argv, shlex.split(pane)[3:])

    def test_read_profile_cannot_edit(self):
        self.assertEqual(["+read", "+bash", "+grep", "+find", "+ls", "-edit", "-write"], tools(argv_for("read")))
        for profile in ("edit", "exec"):
            self.assertEqual(["+read", "+bash", "+grep", "+find", "+ls", "+edit", "+write"], tools(argv_for(profile)))

    def test_no_profile_follows_the_role_definition(self):
        self.assertIn("-edit", tools(argv_for(None, role="explorer")))
        self.assertIn("+edit", tools(argv_for(None, role="implementer")))

    def test_the_roles_blocked_mcp_tools_stay_blocked(self):
        argv = argv_for("read")
        blocked = argv[argv.index("--exclude-tools") + 1].split(",")
        self.assertIn("atlas_agent", blocked)
        self.assertIn("mcp__lean_ctx__ctx_patch", blocked)
        self.assertIn("mcp__ninjaone__*", blocked)

    def test_hostile_task_stays_one_argument(self):
        argv = argv_for("read")
        self.assertEqual("--", argv[-2])
        self.assertTrue(argv[-1].startswith("You are the atlas:explorer worker."))
        self.assertTrue(argv[-1].endswith(HOSTILE))
        self.assertEqual(argv, shlex.split(shlex.join(argv)))

    def test_claude_vocabulary_is_translated(self):
        body = 'ToolSearch("select:mcp__plugin_armada_ninjaone__x") then TodoWrite'
        brief = mux.harness_argv("pi", "explorer", "t", None, None, body, "acceptEdits")[-1]
        self.assertNotIn("ToolSearch", brief)
        self.assertIn("mcp__ninjaone__x", brief)


class PiTierTests(unittest.TestCase):
    def test_tier_comes_from_the_claude_definition(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            model, level, body, err = mux._tier("pi", "explorer", None, None, None)
        self.assertEqual(("haiku", "low", None), (model, level, err))
        self.assertTrue(body.strip())

    def test_env_override_and_explicit_model(self):
        with mock.patch.dict(os.environ, {"ATLAS_PI_MODEL_HAIKU": "openai/mini"}, clear=True):
            self.assertEqual("openai/mini", mux._tier("pi", "explorer", None, None, None)[0])
            self.assertEqual("x/y", mux._tier("pi", "explorer", None, "x/y", "high")[0])


class PiSeatTests(unittest.TestCase):
    def test_detection(self):
        self.assertEqual("pi", mux._lead_harness({"PI_SESSION_ID": "s"}))
        self.assertEqual("pi", mux._lead_harness({"ATLAS_HARNESS": "pi"}))
        self.assertEqual("omp", mux._lead_harness({"OMPCODE": "1", "PI_SESSION_ID": "s"}))
        self.assertEqual("claude", mux._lead_harness({"CLAUDECODE": "1"}))

    def test_spawn_team_default_follows_the_lead(self):
        for env, want in (({"PI_SESSION_ID": "s"}, "pi"), ({}, "claude"), ({"OMPCODE": "1"}, "claude")):
            with mock.patch.dict(os.environ, env, clear=True):
                self.assertEqual(want, mux._parser().parse_args(["spawn-team"]).harness, env)

    def test_seat_env(self):
        with mock.patch.dict(os.environ, {"PI_SESSION_ID": "lead-sid"}, clear=True):
            lead = mux._lead_session(mux.argparse.Namespace(team=None))
        self.assertEqual("lead-sid", lead)
        team = {"source": {"session": "from-record"}}
        self.assertEqual("from-record", mux._lead_session(mux.argparse.Namespace(team=team)))
        env = mux.pi_seat_env("t1", "explorer")
        self.assertEqual(("atlas:explorer", "none"), (env["ATLAS_PI_AGENT"], env["ATLAS_PI_CONNECTORS"]))
        self.assertEqual(("pi", "t1", "1"), (env["ATLAS_HARNESS"], env["ATLAS_TEAM_ID"], env["ATLAS_PI_WORKER"]))
        self.assertIn("ATLAS_LEAD_SESSION", mux.FORWARDED_ENV)


class PiDurableSeatTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patcher = mock.patch.dict(os.environ, {"ATLAS_HOME": tmp.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.folder = seat.run_dir("/work/my app", "t1", "explorer")

    def test_the_folder_is_the_one_pi_runs_ts_computes(self):
        self.assertRegex(str(self.folder), r"/pi-runs/my_app-[0-9a-f]{8}/seat-t1-explorer$")

    def test_a_seat_runs_under_the_durable_worker(self):
        with mock.patch.object(seat, "_node", return_value="/bin/node"):
            argv = seat.durable_argv(argv_for("read"), self.folder)
        self.assertEqual(["/bin/node", str(seat.WORKER), "--dir", str(self.folder)], argv[:4])
        self.assertTrue(seat.WORKER.is_file())
        self.assertEqual(["pi", "-p", "--tools"], argv[argv.index("--") + 1 :][:3])
        self.assertTrue((self.folder / "prompt.md").read_text().endswith(HOSTILE))

    def test_a_new_seat_forgets_an_older_one_and_a_resumed_one_does_not(self):
        with mock.patch.object(seat, "_node", return_value="/bin/node"):
            seat.durable_argv(argv_for("read", prompt="first"), self.folder)
            (self.folder / "run.sqlite").write_text("x")
            seat.durable_argv(argv_for("read", prompt="again"), self.folder, resume=True)
            self.assertTrue((self.folder / "run.sqlite").exists())
            self.assertTrue((self.folder / "prompt.md").read_text().endswith("first"))
            seat.durable_argv(argv_for("read", prompt="second"), self.folder)
            self.assertFalse((self.folder / "run.sqlite").exists())
            self.assertTrue((self.folder / "prompt.md").read_text().endswith("second"))

    def test_without_node_pi_saves_its_own_session(self):
        with mock.patch.object(seat, "_node", return_value=None):
            argv = seat.durable_argv(argv_for("read"), self.folder)
            again = seat.durable_argv(argv_for("read"), self.folder, resume=True)
        self.assertEqual("pi", argv[0])
        self.assertIn("--session-dir", argv)
        self.assertTrue(argv[-1].endswith(HOSTILE))
        self.assertTrue(again[-1].startswith("Continue"))


class PiFeedTests(unittest.TestCase):
    def event(self, **fields):
        return mux._feed_line(json.dumps(fields))

    def test_the_report_comes_once(self):
        message = {"role": "assistant", "content": [{"type": "text", "text": "STATUS: DONE"}]}
        self.assertEqual(["STATUS: DONE"], self.event(type="agent_end", messages=[message]))
        self.assertEqual([], self.event(type="atlas_run_end", report="STATUS: DONE", error=None, replayed=False))
        self.assertEqual(["STATUS: DONE"], self.event(type="atlas_run_end", report="STATUS: DONE", error=None, replayed=True))

    def test_why_a_run_ended_can_classify_it(self):
        line = json.dumps({"type": "atlas_run_end", "report": "prose says 401", "error": "pi ended with exit 1", "replayed": False})
        self.assertEqual(["pi ended with exit 1"], mux._evidence_line(line))


if __name__ == "__main__":
    unittest.main()
