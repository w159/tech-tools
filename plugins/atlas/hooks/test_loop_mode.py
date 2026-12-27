"""The default since Atlas 19: one main loop. The main agent edits, runs and reads as much as the task needs; a
subagent needs a stated reason; the checks at Stop stay. ATLAS_MODE=team restores the old rules, which
test_dispatch_tripwire.py and the other `team_mode` modules cover."""

import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, "..", "scripts"))
sys.path.insert(0, _HERE)
import _test_isolation  # noqa: F401,E402

import atlas_db  # noqa: E402
import atlas_loop  # noqa: E402
import atlas_procedures  # noqa: E402
import atlas_resolve  # noqa: E402
import prompt_optimizer_core as po  # noqa: E402
import test_dispatch_tripwire as T  # noqa: E402

PLUGIN = Path(_HERE).parent
FOLDED = ("explorer", "implementer", "planner", "runner", "test-engineer", "db-prober", "docs-auditor", "docs-curator",
          "completeness-critic")
SPEC = (
    "TOOLS: ToolSearch lean-ctx (ctx_compose, ctx_search, ctx_read).\n"
    "GOAL: do the one thing.\nDELIVERABLE: the change.\nSUCCESS CRITERIA: the test passes.\n"
    "OUT OF SCOPE: the rest.\nSTOP CONDITIONS: withheld access.\nREPORT: STATUS, EVIDENCE.\n"
)


def setUpModule():
    T.setUpModule()


def tearDownModule():
    T.tearDownModule()


class ModeTest(unittest.TestCase):
    def test_only_team_switches_the_loop_off(self):
        for value, team in ((None, False), ("", False), ("loop", False), ("solo", False), ("team", True), (" TEAM ", True)):
            with self.subTest(value=value):
                self.assertEqual(atlas_loop.team_mode({} if value is None else {"ATLAS_MODE": value}), team)


class VerdictTest(unittest.TestCase):
    def test_every_agent_has_a_verdict_with_evidence(self):
        roles = atlas_loop.spec()["roles"]
        self.assertEqual(set(roles), {p.stem for p in (PLUGIN / "agents").glob("*.md")})
        self.assertEqual({r for r, v in roles.items() if v["run"] == "loop"}, set(FOLDED))
        self.assertEqual({r for r, v in roles.items() if v["run"] == "subagent"}, {"verifier", "ui-runtime-tester"})
        for role, verdict in roles.items():
            self.assertGreater(len(verdict["evidence"]), 20, role)

    def test_procedures_are_generated_from_the_agents(self):
        self.assertEqual(atlas_procedures.main(["check"]), 0)
        self.assertEqual(sorted(p.stem for p in atlas_procedures.OUT.glob("*.md")), sorted(FOLDED))

    def test_resolver_says_who_does_what(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("ATLAS_MODE", None)
            self.assertEqual(
                atlas_resolve.resolve("fix", "medium")["loop"], {"self": ["explorer", "implementer"], "after": ["verifier"]}
            )
            os.environ["ATLAS_MODE"] = "team"
            self.assertNotIn("loop", atlas_resolve.resolve("fix", "medium"))


class RefusalTest(unittest.TestCase):
    def test_a_reason_line_lets_a_folded_role_go(self):
        for why in ("parallel", "context", "asked"):
            self.assertEqual(atlas_loop.refusal("implementer", f"GOAL: x\nWHY: {why} - because\n"), "")
        for prompt in ("", "GOAL: x", "say WHY: context inline", "WHY: <parallel or context>", "WHY: convenience"):
            self.assertIn("LOOP", atlas_loop.refusal("implementer", prompt), prompt)

    def test_check_is_for_the_reviewing_roles_only(self):
        self.assertEqual(atlas_loop.refusal("completeness-critic", "WHY: check"), "")
        self.assertIn("LOOP", atlas_loop.refusal("implementer", "WHY: check"))
        self.assertNotIn("WHY: check", atlas_loop.refusal("implementer", ""))

    def test_kept_roles_need_no_reason(self):
        self.assertEqual(atlas_loop.refusal("verifier", ""), "")
        self.assertEqual(atlas_loop.refusal("ui-runtime-tester", ""), "")

    def test_the_refusal_names_a_method_that_exists(self):
        for role in FOLDED:
            path = atlas_loop.PLUGIN / atlas_loop.PROCEDURES / f"{role}.md"
            self.assertTrue(path.is_file(), role)
            self.assertIn(str(path), atlas_loop.refusal(role, ""))

    def test_an_unreadable_matrix_refuses_nothing(self):
        with mock.patch.object(atlas_loop, "MATRIX", Path("/nonexistent/matrix.json")):
            self.assertEqual(atlas_loop.refusal("implementer", ""), "")


class TripwireLoopTest(unittest.TestCase):
    """Through the real hook entry, as Claude Code calls it."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, "docs"))
        self.db = os.path.join(self.tmp, "atlas.db")
        self.env = {k: v for k, v in os.environ.items() if k != "ATLAS_MODE"}
        self.env.update(ATLAS_DB=self.db, ATLAS_GATES="always", ATLAS_CHANNELS="off")
        self.arm("s")

    def arm(self, session):
        with mock.patch.dict(os.environ, {"ATLAS_DB": self.db}):
            conn = atlas_db.connect()
            atlas_db.init(conn, backfill=False)
            atlas_db.mark_orchestrating(conn, session, self.tmp)
            conn.close()

    def call(self, tool, tinput, event="PreToolUse", session="s", env=None, **extra):
        out = T.run_hook(
            {"hook_event_name": event, "tool_name": tool, "tool_input": tinput, "session_id": session, "cwd": self.tmp, **extra},
            env or self.env,
        )
        text = getattr(out, "stdout", out)
        return text if isinstance(text, str) else str(text)

    def dispatch(self, role, prompt="", env=None, **extra):
        return self.call(
            "Agent", {"subagent_type": role, "name": "one-seat", "description": "do it", "prompt": prompt}, env=env, **extra
        )

    def test_the_main_agent_may_edit_run_and_read_without_a_limit(self):
        src = os.path.join(self.tmp, "src")
        for i in range(16):
            for tool, tinput in (
                ("Edit", {"file_path": f"{src}/m{i}.py", "old_string": "a", "new_string": "b"}),
                ("Bash", {"command": f"sed -i s/a/b/ src/m{i}.py"}),
                ("Read", {"file_path": f"{src}/m{i}.py"}),
            ):
                self.assertNotIn('"deny"', self.call(tool, tinput), (i, tool))
                self.assertNotIn("Routing note", self.call(tool, tinput, event="PostToolUse"), (i, tool))

    def test_team_mode_still_denies_the_first_inline_edit(self):
        edit = {"file_path": os.path.join(self.tmp, "src", "m.py"), "old_string": "a", "new_string": "b"}
        self.assertIn('"deny"', self.call("Edit", edit, env={**self.env, "ATLAS_MODE": "team"}))

    def test_folded_and_built_in_types_are_sent_back_to_the_loop(self):
        for role, method in (("atlas:implementer", "implementer.md"), ("atlas:explorer", "explorer.md"),
                             ("Explore", "explorer.md"), ("general-purpose", "implementer.md")):
            with self.subTest(role=role):
                out = self.dispatch(role, "SCOPE: fix/medium\n" + SPEC)
                self.assertIn('"deny"', out)
                self.assertIn("LOOP - do this work yourself", out)
                self.assertIn(method, out)

    def test_an_unarmed_session_gets_the_same_answer(self):
        with mock.patch.dict(os.environ, {"ATLAS_DB": self.db}):
            conn = atlas_db.connect()
            atlas_db.start_run(conn, atlas_db.register_project(conn, self.tmp), "plain")
            conn.commit()
            self.assertFalse(atlas_db.is_orchestrating(conn, "plain"))
            conn.close()
        self.assertIn("LOOP", self.dispatch("atlas:implementer", SPEC, session="plain"))

    def test_the_verifier_runs_as_a_plain_call(self):
        out = self.dispatch("atlas:verifier", "SCOPE: fix/medium\n" + SPEC)
        self.assertNotIn('"deny"', out)

    def test_an_empty_board_is_not_asked_for_before_work_that_stays_here(self):
        import phase_gate_pre

        for role, sent_back in (("atlas:explorer", True), ("atlas:verifier", False)):
            data = {"tool_name": "Agent", "tool_input": {"subagent_type": role, "prompt": "SCOPE: audit/low\n" + SPEC}}
            with mock.patch.dict(os.environ):
                os.environ.pop("ATLAS_MODE", None)
                self.assertEqual(phase_gate_pre._sent_back_to_the_loop(data), sent_back, role)

    def test_what_a_refusal_tells_the_lead_to_send_then_works(self):
        with tempfile.TemporaryDirectory() as bin_dir:
            tmux = os.path.join(bin_dir, "tmux")
            with open(tmux, "w", encoding="utf-8") as fh:
                fh.write("#!/bin/sh\n")
            os.chmod(tmux, 0o755)
            env = {**self.env, "PATH": bin_dir + os.pathsep + self.env.get("PATH", ""), "ATLAS_TEAM_GATE": "on"}
            own = self.dispatch("my-reviewer", SPEC, env=env)
            self.assertIn("WHY: asked", own)
            self.assertNotIn('"deny"', self.dispatch("my-reviewer", "WHY: asked\n" + SPEC, env=env))
            asked = self.dispatch("atlas:implementer", "SCOPE: fix/medium\nWHY: asked\n" + SPEC, env=env)
            self.assertIn("--role implementer", asked)
            self.assertNotIn("--count", asked.split("--class")[0])
            self.assertIn("without --role and --count", asked)
            unsplit = self.dispatch("atlas:implementer", "SCOPE: fix/medium\nWHY: parallel\n" + SPEC, env=env)
            self.assertIn("First split the task file", unsplit)
            self.assertNotIn("a full team", unsplit)

    def test_a_check_may_follow_any_scope(self):
        for role, why in (("atlas:verifier", ""), ("atlas:completeness-critic", "WHY: check\n")):
            with self.subTest(role=role):
                brief = "SCOPE: implement/low\n" + why + SPEC
                self.assertNotIn('"deny"', self.dispatch(role, brief))
                self.assertIn("is not on it", self.dispatch(role, brief, env={**self.env, "ATLAS_MODE": "team"}))

    def test_parallel_work_goes_to_a_tmux_team_of_that_one_role(self):
        brief = "SCOPE: implement/medium\nWHY: parallel\n" + SPEC + "## member: a\nx\n## member: b\ny\n## member: c\nz\n"
        with tempfile.TemporaryDirectory() as bin_dir:
            tmux = os.path.join(bin_dir, "tmux")
            Path(tmux).write_text("#!/bin/sh\nexit 0\n")
            os.chmod(tmux, 0o755)
            env = {**self.env, "PATH": bin_dir + os.pathsep + self.env.get("PATH", "")}
            env["ATLAS_TEAM_GATE"] = "on"  # run_hook switches it off otherwise
            out = self.dispatch("atlas:implementer", brief, env=env)
            self.assertIn("spawn-team --role implementer --count 3", out)
            lookup = self.dispatch("atlas:explorer", "SCOPE: audit/high\nWHY: context\n" + SPEC, env=env)
            self.assertNotIn('"deny"', lookup)
            ui = self.dispatch("atlas:ui-runtime-tester", "SCOPE: ui-test/medium\n" + SPEC, env=env, tool_use_id="t2")
            self.assertNotIn("spawn-team", ui)

    def test_a_loop_round_for_a_worker_names_the_reason_the_hook_asks_for(self):
        import atlas_rounds

        loop = {"max": 3, "task": "fix cart.py", "until": "true", "rounds": [], "agent": "implementer"}
        line = re.search(r"`(WHY: \w+)`", atlas_rounds._prompt(loop, 1, None, [])).group(1)
        self.assertIn("LOOP - ", self.dispatch("atlas:implementer", "SCOPE: implement/low\n" + SPEC, tool_use_id="r1"))
        self.assertNotIn("LOOP - ", self.dispatch("atlas:implementer", "SCOPE: implement/low\n" + line + "\n" + SPEC, tool_use_id="r2"))

    def test_a_round_after_done_meets_the_gates_again(self):
        import atlas_phase
        import phase_gate

        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, ".atlas").mkdir()
            atlas_phase.hook_init(tmp, "s")
            atlas_phase.update(tmp, "s", lambda d: d.update(phase="done"))
            phase_gate.on_user_prompt({"session_id": "s", "cwd": tmp}, "Atlas loop, round 2 of 3: go ahead and fix cart.py")
            doc = atlas_phase.load_checked(tmp, "s")[0]
            self.assertTrue(atlas_phase.waits_for_next_task(doc))
            self.assertEqual(doc.get("grants", []), [])

    def transcript(self, tokens):
        path = os.path.join(self.tmp, "t.jsonl")
        usage = {"input_tokens": 1000, "cache_read_input_tokens": tokens - 1000, "cache_creation_input_tokens": 0}
        Path(path).write_text(
            json.dumps({"type": "assistant", "message": {"usage": usage}}) + "\n" + json.dumps({"type": "user"}) + "\n"
        )
        return path

    def test_a_large_context_earns_one_note(self):
        read = {"file_path": os.path.join(self.tmp, "src", "a.py")}
        small = self.call("Read", read, event="PostToolUse", transcript_path=self.transcript(60_000))
        self.assertNotIn("tokens", small)
        first = self.call("Read", read, event="PostToolUse", transcript_path=self.transcript(150_000))
        self.assertIn("about 150k tokens", first)
        self.assertIn("WHY: context", first)
        again = self.call("Read", read, event="PostToolUse", transcript_path=self.transcript(190_000))
        self.assertNotIn("tokens", again)

    def test_the_note_reads_omps_own_figure_and_can_be_switched_off(self):
        read = {"file_path": os.path.join(self.tmp, "src", "a.py")}
        off = self.call("Read", read, event="PostToolUse", context_tokens=500_000, env={**self.env, "ATLAS_LOOP_CONTEXT_AT": "0"})
        self.assertNotIn("tokens", off)
        self.assertIn("about 500k tokens", self.call("Read", read, event="PostToolUse", context_tokens=500_000))


class NudgeTest(unittest.TestCase):
    def test_the_route_line_keeps_the_work_here_and_names_the_check(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("ATLAS_MODE", None)
            team = atlas_resolve.resolve("fix", "medium")["team"]
            text = po._loop_nudge("fix", "medium", team)
        self.assertIn("Do the work yourself", text)
        self.assertIn("{explorer,implementer}.md", text)
        self.assertIn("Then one atlas:verifier, SCOPE: fix/medium", text)
        self.assertLess(len(text.encode()), po._NUDGE_MAX_BYTES + 100)

    def test_a_spec_with_many_files_still_gets_the_crew(self):
        with mock.patch.dict(os.environ), mock.patch.object(po, "crew_command", return_value="python3 crew run"), \
                mock.patch.object(po, "_store_scope"), mock.patch.object(po, "_once_per_session", side_effect=lambda d, m: m):
            os.environ.pop("ATLAS_MODE", None)
            text = po._routed_nudge({"session_id": "x", "cwd": "/tmp"}, "implement every module in SPEC.md across the package")
        self.assertIn("python3 crew run", text)


if __name__ == "__main__":
    unittest.main()
