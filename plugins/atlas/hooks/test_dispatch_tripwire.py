import os as _iso_os
import sys as _iso_sys

_iso_sys.path.insert(
    0,
    _iso_os.path.join(
        _iso_os.path.dirname(_iso_os.path.abspath(__file__)), "..", "scripts"
    ),
)
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import os as _o

_o.environ.setdefault(
    "ATLAS_CHANNELS", "off"
)  # channel dispatch is tested in test_atlas_channels
import contextlib
import io
import json
import os
import re
from types import ModuleType
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dispatch_tripwire.py")
_LEAVE_REAL_CWD = None


_ENV_PIN = {
    # Fixtures use throwaway temp dirs as cwd, where the scope check leaves gates unarmed.
    "ATLAS_GATES": "always",
    # Fixtures fire dispatches back to back in one session; only ScopeGateTest wants the burst advisory.
    "ATLAS_BURST_SECS": "0",
}
_ENV_SAVED: dict = {}
_PANE_ENV = ("ATLAS_WORKER_NAME", "ATLAS_LEAD_NAME", "ATLAS_OWNER_TOKEN", "ATLAS_TASKS_MIRROR", "ATLAS_CHANNEL", "ATLAS_PROJECT_ROOT")


def setUpModule():
    # Relative paths like src/app.py resolve against cwd, and the product treats anything under the system temp
    # dir as scratch, so run from a non-temp project dir regardless of where the checkout lives.
    global _LEAVE_REAL_CWD
    _LEAVE_REAL_CWD = _test_isolation.enter_real_project_cwd()
    # Scoped to this module's tests: never leaked into the xdist worker's other modules.
    # A worker pane exports its seat identity and mirrors: drop them so the fixtures do not read the pane's own.
    for k in _PANE_ENV:
        if k in os.environ:
            _ENV_SAVED[k] = os.environ.pop(k)
    for k, v in _ENV_PIN.items():
        _ENV_SAVED[k] = os.environ.get(k)
        os.environ.setdefault(k, v)


def tearDownModule():
    if _LEAVE_REAL_CWD:
        _LEAVE_REAL_CWD()
    for k, prior in _ENV_SAVED.items():
        if prior is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = prior
    _ENV_SAVED.clear()


def run_hook(payload, env):
    p = subprocess.run(
        [sys.executable, HOOK],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=env if env is None or "ATLAS_TEAM_GATE" in env else dict(env, ATLAS_TEAM_GATE="off"),
    )
    return p


TOOLS_BLOCK = (
    'TOOLS: ToolSearch("select:mcp__lean-ctx__ctx_compose,mcp__lean-ctx__ctx_search")\n'
)
# The five blocks subagent-kit.md's dispatch spec requires. Without them
# _unbounded_dispatch denies the dispatch as having no finish line.
SPEC_BLOCK = (
    "GOAL: map the auth path.\n"
    "DELIVERABLE: a report written to .atlas/evidence/auth-map.md\n"
    "SUCCESS CRITERIA: every auth entrypoint listed with file:line\n"
    "OUT OF SCOPE: no edits, no migrations, no dependency changes\n"
    "STOP CONDITIONS: halt and report if the router cannot be located\n"
    "REPORT: return the structured result\n"
    # fix/medium resolves to explorer + implementer + verifier, the roles most fixtures dispatch.
    "SCOPE: fix/medium\n"
)
# Every atlas:* dispatch fixture carries a sibling name: the colony contract
# (dispatch_tripwire.py) denies unnamed atlas:* dispatches, so tests exercise
# that deny explicitly instead of tripping it through unrelated fixtures.
COLONY_NAME = "auth-slice"


def _scope_for(role):
    """First `<class>/<effort>` in contracts/scope-matrix.json whose team holds `role` (implement/low if none)."""
    matrix = Path(__file__).resolve().parents[1] / "contracts" / "scope-matrix.json"
    for cls, cells in json.loads(matrix.read_text())["classes"].items():
        for effort, cell in cells.items():
            if role in [t["role"] for t in cell["team"]]:
                return f"{cls}/{effort}"
    return "implement/low"


def _named(tinput):
    """Inject the fixture name into an atlas:* dispatch payload unless the test
    set one deliberately (an empty/whitespace name exercises the deny). A prompt
    with no SCOPE: line gets the role's matching one, so fixtures satisfy the
    SCOPE gate instead of tripping it (ScopeGateTest exercises that deny)."""
    tinput = dict(tinput or {})
    agent = str(tinput.get("subagent_type") or "")
    if "name" not in tinput and agent.startswith("atlas:"):
        tinput["name"] = COLONY_NAME
    prompt = tinput.get("prompt")
    if (
        agent.startswith("atlas:")
        and isinstance(prompt, str)
        and not re.search(r"(?m)^SCOPE:", prompt)
    ):
        tinput["prompt"] = f"{prompt}\nSCOPE: {_scope_for(agent.split(':', 1)[1])}\n"
    return tinput



def _fake_lean_ctx(env, cwd):
    """Make lean-ctx plausibly reachable for a hook subprocess: a `lean-ctx` binary on PATH and an MCP
    server for it in <cwd>/.mcp.json (the detection the tripwire shares with the native-tool policy)."""
    bindir = tempfile.mkdtemp()
    exe = os.path.join(bindir, "lean-ctx")
    with open(exe, "w") as fh:
        fh.write("#!/bin/sh\nexit 0\n")
    os.chmod(exe, 0o700)
    env["PATH"] = bindir + os.pathsep + env.get("PATH", "")
    with open(os.path.join(cwd, ".mcp.json"), "w") as fh:
        json.dump({"mcpServers": {"lean-ctx": {"command": "lean-ctx"}}}, fh)
    return env


class TripwireTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        # Pin every knob the STOP nag reads instead of inheriting this worker's ambient os.environ: a leaked
        # ATLAS_WORKER_NAME / ATLAS_TRIPWIRE_THRESHOLD / ATLAS_GATES from an earlier test module in the same
        # xdist worker silently turns the nag off (or moves its threshold), which is what these tests assert on.
        self.env = dict(
            os.environ,
            ATLAS_DB=os.path.join(self.tmp, "atlas.db"),
            ATLAS_GATES="always",
            ATLAS_TRIPWIRE="on",
        )
        for _k in ("ATLAS_TRIPWIRE_THRESHOLD", "ATLAS_WORKER_NAME"):
            self.env.pop(_k, None)
        # seed a run so current_run_id resolves
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.init(conn)
        pid = atlas_db.register_project(conn, "/repo/x")
        atlas_db.start_run(conn, pid, "sess-1")
        atlas_db.mark_orchestrating(
            conn, "sess-1"
        )  # WS1: tripwire only nags in orchestration runs
        conn.close()

    def _payload(self, tool, tinput=None):
        return {
            "session_id": "sess-1",
            "tool_name": tool,
            "tool_input": _named(tinput),
        }

    def _post_payload(self, tool, tinput=None, session="sess-1"):
        return {
            "session_id": session,
            "hook_event_name": "PostToolUse",
            "tool_name": tool,
            "tool_input": _named(tinput),
        }

    def _pre_payload(self, tool, tinput=None, session="sess-1"):
        return {
            "session_id": session,
            "cwd": self.tmp,
            "hook_event_name": "PreToolUse",
            "tool_name": tool,
            "tool_input": _named(tinput),
        }

    def test_under_threshold_is_silent(self):
        r = None
        for _ in range(3):
            r = run_hook(self._payload("Read", {"file_path": "a.py"}), self.env)
            self.assertEqual(r.returncode, 0)
        assert r is not None  # range(3) always runs at least once
        self.assertEqual(r.stdout.strip(), "")

    def test_trips_at_threshold(self):
        r = None
        for _ in range(4):
            r = run_hook(self._payload("Bash", {"command": "touch a.txt"}), self.env)
        assert r is not None  # range(4) always runs at least once
        self.assertEqual(r.returncode, 0)
        self.assertIn("additionalContext", r.stdout)
        self.assertIn("Routing note", r.stdout)

    def test_dispatch_resets(self):
        for _ in range(3):
            run_hook(self._payload("Read"), self.env)
        run_hook(self._payload("Task", {"subagent_type": "atlas:explorer"}), self.env)
        r = run_hook(self._payload("Read"), self.env)  # 1 since reset
        self.assertEqual(r.stdout.strip(), "")

    def test_no_trip_when_not_orchestrating(self):
        # A fresh non-orchestration session: boot-created run, never marked.
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        pid = atlas_db.register_project(conn, "/repo/x")
        atlas_db.start_run(conn, pid, "sess-chat")
        conn.close()
        last = None
        for _ in range(6):
            last = run_hook(
                {
                    "session_id": "sess-chat",
                    "tool_name": "Read",
                    "tool_input": {"file_path": "a.py"},
                },
                self.env,
            )
        assert last is not None  # range(6) always runs at least once
        self.assertEqual(last.returncode, 0)
        self.assertEqual(
            last.stdout.strip(), ""
        )  # no nag for a non-orchestration session

    def test_off_switch(self):
        env = dict(self.env, ATLAS_TRIPWIRE="off")
        r = None
        for _ in range(6):
            r = run_hook(self._payload("Read"), env)
        assert r is not None  # range(6) always runs at least once
        self.assertEqual(r.stdout.strip(), "")

    def test_fail_open_on_garbage_stdin(self):
        p = subprocess.run(
            [sys.executable, HOOK],
            input="not json",
            capture_output=True,
            text=True,
            env=self.env,
        )
        self.assertEqual(p.returncode, 0)

    def test_threshold_override(self):
        env = dict(self.env, ATLAS_TRIPWIRE_THRESHOLD="2")
        r = run_hook(self._payload("Bash", {"command": "touch a.txt"}), env)
        self.assertEqual(r.stdout.strip(), "")  # 1 op: silent
        r = run_hook(self._payload("Bash", {"command": "touch a.txt"}), env)
        self.assertIn("Routing note", r.stdout)  # 2nd op: trips at override

    def test_dispatch_logged_after_run_finalized(self):
        """A dispatch arriving after the run is finalized must still be logged."""
        import atlas_db

        # Finalize the run so current_run_id returns None.
        conn = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.init(conn)
        run_id = atlas_db.current_run_id(conn, "sess-1")
        atlas_db.finalize_run(conn, run_id)
        conn.close()

        # Fire a dispatch -- should not silently drop even though run is closed.
        r = run_hook(
            self._payload("Agent", {"subagent_type": "atlas:implementer"}), self.env
        )
        self.assertEqual(r.returncode, 0)

        # Confirm the dispatch was persisted via the fallback resolver.
        conn2 = atlas_db.connect(self.env["ATLAS_DB"])
        fallback_id = atlas_db.current_or_last_run_id(conn2, "sess-1")
        self.assertIsNotNone(fallback_id)
        rows = conn2.execute(
            "SELECT COUNT(*) FROM dispatches WHERE run_id=?", (fallback_id,)
        ).fetchone()
        conn2.close()
        self.assertGreater(rows[0], 0, "dispatch not logged after run finalized")

    def test_codex_spawn_agent_logs_dispatch_and_marks_orchestration(self):
        import atlas_db

        self._fresh_unmarked_session("sess-codex")
        payload = {
            "session_id": "sess-codex",
            "hook_event_name": "PostToolUse",
            "tool_name": "collaboration.spawn_agent",
            "tool_input": {
                "agent_type": "implementer",
                "task_name": "codex-fix",
                "message": TOOLS_BLOCK + SPEC_BLOCK,
            },
        }
        r = run_hook(payload, self.env)
        self.assertEqual(r.returncode, 0)
        self.assertTrue(self._is_orchestrating("sess-codex"))

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        run_id = atlas_db.current_or_last_run_id(conn, "sess-codex")
        rows = conn.execute(
            "SELECT agent_type FROM dispatches WHERE run_id=?", (run_id,)
        ).fetchall()
        conn.close()
        self.assertEqual([row[0] for row in rows], ["implementer"])

    def test_codex_non_spawn_collaboration_tools_do_not_count_as_dispatches(self):
        import atlas_db

        self._fresh_unmarked_session("sess-followup")
        for tool in (
            "collaboration.followup_task",
            "collaboration.send_message",
            "collaboration.wait_agent",
        ):
            run_hook(
                {
                    "session_id": "sess-followup",
                    "hook_event_name": "PostToolUse",
                    "tool_name": tool,
                    "tool_input": {"target": "worker", "message": "continue"},
                },
                self.env,
            )

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        run_id = atlas_db.current_or_last_run_id(conn, "sess-followup")
        count = conn.execute(
            "SELECT COUNT(*) FROM dispatches WHERE run_id=?", (run_id,)
        ).fetchone()[0]
        conn.close()
        self.assertEqual(count, 0)
        self.assertFalse(self._is_orchestrating("sess-followup"))

    def test_hooks_json_matcher_includes_dispatch_tools(self):
        import json
        import os

        hj = os.path.join(os.path.dirname(__file__), "hooks.json")
        with open(hj) as f:
            data = json.load(f)
        entries = json.dumps(data)
        self.assertIn("dispatch_tripwire.py", entries)
        # find the matcher string that co-occurs with dispatch_tripwire
        blob = json.dumps(data)
        self.assertIn("Agent", blob)
        self.assertIn("Task", blob)
        # stronger: the tripwire binding's matcher must include Agent, Task and Skill. It is run by
        # event_dispatch.py (one process per event); hooks.json carries that dispatcher.
        import event_dispatch

        ok = False
        for name, matcher, _ in event_dispatch.BINDINGS["PostToolUse"]:
            if name == "dispatch_tripwire":
                self.assertIn("Agent", matcher)
                self.assertIn("Task", matcher)
                self.assertIn("Skill", matcher)
                ok = True
        self.assertTrue(ok, "dispatch_tripwire binding not found in PostToolUse")
        for event in ("PreToolUse", "PostToolUse"):
            self.assertIn(f'event_dispatch.py\\" {event}', entries)

    def _fresh_unmarked_session(self, session_id):
        import atlas_db

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        pid = atlas_db.register_project(conn, "/repo/x")
        atlas_db.start_run(conn, pid, session_id)
        conn.close()

    def _is_orchestrating(self, session_id):
        import atlas_db

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        flag = atlas_db.is_orchestrating(conn, session_id)
        conn.close()
        return flag

    def test_orchestration_skill_marks_session(self):
        self._fresh_unmarked_session("sess-skill")
        r = run_hook(
            {
                "session_id": "sess-skill",
                "tool_name": "Skill",
                "tool_input": {"skill": "atlas:atlas-orchestrate"},
            },
            self.env,
        )
        self.assertEqual(r.returncode, 0)
        self.assertTrue(self._is_orchestrating("sess-skill"))

    def test_config_skill_does_not_mark_session(self):
        self._fresh_unmarked_session("sess-arch")
        run_hook(
            {
                "session_id": "sess-arch",
                "tool_name": "Skill",
                "tool_input": {"skill": "atlas:atlas-setup"},
            },
            self.env,
        )
        self.assertFalse(self._is_orchestrating("sess-arch"))

    def test_atlas_agent_dispatch_marks_session(self):
        self._fresh_unmarked_session("sess-disp")
        run_hook(
            {
                "session_id": "sess-disp",
                "tool_name": "Agent",
                "tool_input": _named({"subagent_type": "atlas:explorer"}),
            },
            self.env,
        )
        self.assertTrue(self._is_orchestrating("sess-disp"))

    def test_generic_agent_dispatch_does_not_mark_session(self):
        self._fresh_unmarked_session("sess-gen")
        run_hook(
            {
                "session_id": "sess-gen",
                "tool_name": "Agent",
                "tool_input": {"subagent_type": "Explore"},
            },
            self.env,
        )
        self.assertFalse(self._is_orchestrating("sess-gen"))

    # ---- PreToolUse deny tier ----

    def test_pre_deny_at_ninth_inline_op(self):
        # Seed 8 logged inline ops on the orchestrating session (setUp marks it).
        # Mutating Bash counts; Read does not (see ReadOnlyInvestigationTest).
        for _ in range(8):
            run_hook(self._post_payload("Bash", {"command": "touch a.txt"}), self.env)
        r = run_hook(self._pre_payload("Bash", {"command": "touch b.txt"}), self.env)
        self.assertEqual(r.returncode, 0)
        self.assertIn('"permissionDecision": "deny"', r.stdout)
        self.assertIn("atlas:explorer", r.stdout)
        self.assertIn("atlas:implementer", r.stdout)

    def test_pre_no_deny_when_not_orchestrating(self):
        self._fresh_unmarked_session("sess-pre-noorch")
        for _ in range(8):
            run_hook(
                self._post_payload(
                    "Read", {"file_path": "a.py"}, session="sess-pre-noorch"
                ),
                self.env,
            )
        r = run_hook(
            self._pre_payload("Read", {"file_path": "b.py"}, session="sess-pre-noorch"),
            self.env,
        )
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "")

    def test_pre_deny_atlas_dispatch_with_no_toolsearch(self):
        """A dispatch that names no tools produces a subagent that greps.

        Recorded: 3 of 12 subagent runs arrived with no TOOLS block and made zero
        MCP calls, reading the repo through Bash grep/cat instead.
        """
        _fake_lean_ctx(self.env, self.tmp)
        r = run_hook(
            self._pre_payload(
                "Agent",
                {
                    "subagent_type": "atlas:explorer",
                    "prompt": "ROLE: explorer. GOAL: map the auth path.",
                },
            ),
            self.env,
        )
        self.assertEqual(r.returncode, 0)
        self.assertIn('"permissionDecision": "deny"', r.stdout)
        self.assertIn("ToolSearch", r.stdout)

    def test_pre_allows_atlas_dispatch_that_orders_the_toolset(self):
        r = run_hook(
            self._pre_payload(
                "Agent",
                {
                    "subagent_type": "atlas:explorer",
                    "prompt": TOOLS_BLOCK + SPEC_BLOCK,
                },
            ),
            self.env,
        )
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "")

    def test_pre_allows_atlas_dispatch_using_plural_spec_labels(self):
        """DELIVERABLES:/SUCCESS CRITERIA:/STOP CONDITIONS: plural forms must
        satisfy the same check as the singular forms in SPEC_BLOCK."""
        plural_spec = (
            "GOAL: map the auth path.\n"
            "DELIVERABLES: a report written to .atlas/evidence/auth-map.md\n"
            "SUCCESS CRITERIA: every auth entrypoint listed with file:line\n"
            "OUT OF SCOPE: no edits, no migrations, no dependency changes\n"
            "STOP CONDITIONS: halt and report if the router cannot be located\n"
            "REPORT: return the structured result\n"
        )
        r = run_hook(
            self._pre_payload(
                "Agent",
                {
                    "subagent_type": "atlas:explorer",
                    "prompt": TOOLS_BLOCK + plural_spec,
                },
            ),
            self.env,
        )
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "")

    def test_pre_allows_deliverable_s_label_and_deny_names_accepted_forms(self):
        """CLAUDE.md documents the label as DELIVERABLE(S):. The gate used to
        reject it ("missing DELIVERABLE:") and the next-label scan did not see it
        as a block boundary. All three spellings must satisfy the check."""
        for label in ("DELIVERABLE", "DELIVERABLES", "DELIVERABLE(S)"):
            spec = (
                "GOAL: map the auth path.\n"
                + label
                + ": a report written to .atlas/evidence/auth-map.md\n"
                "SUCCESS CRITERIA: every auth entrypoint listed with file:line\n"
                "OUT OF SCOPE: no edits, no migrations\n"
                "STOP CONDITIONS: halt and report if the router cannot be located\n"
                "REPORT: return the structured result\n"
            )
            r = run_hook(
                self._pre_payload(
                    "Agent",
                    {"subagent_type": "atlas:explorer", "prompt": TOOLS_BLOCK + spec},
                ),
                self.env,
            )
            self.assertEqual(r.returncode, 0, label)
            self.assertNotIn("deny", r.stdout, label)
            self.assertNotIn("unbounded", r.stdout, label)
        # The deny for a missing deliverable names every accepted spelling.
        r = run_hook(
            self._pre_payload(
                "Agent",
                {
                    "subagent_type": "atlas:implementer",
                    "prompt": TOOLS_BLOCK + "GOAL: fix the auth bug.\n",
                },
            ),
            self.env,
        )
        self.assertIn("DELIVERABLE:", r.stdout)

    def test_pre_deny_atlas_dispatch_missing_the_bounding_spec(self):
        """A dispatch that names the toolset but gives the agent no finish line
        -- the exact shape that produced 30-60 minute subagent sessions. The
        deny must name the blocks that are actually absent."""
        r = run_hook(
            self._pre_payload(
                "Agent",
                {
                    "subagent_type": "atlas:implementer",
                    "prompt": TOOLS_BLOCK + "GOAL: fix the auth bug.\n",
                },
            ),
            self.env,
        )
        self.assertEqual(r.returncode, 0)
        self.assertIn('"permissionDecision": "deny"', r.stdout)
        self.assertIn("unbounded", r.stdout)
        for block in (
            "DELIVERABLE:",
            "SUCCESS CRITERIA:",
            "OUT OF SCOPE:",
            "STOP CONDITIONS:",
        ):
            self.assertIn(block, r.stdout)
        self.assertNotIn("GOAL:,", r.stdout)
        # GOAL was supplied, so it must not be reported among the missing.

    def _denied_reason(self, prompt, agent="atlas:implementer"):
        r = run_hook(
            self._pre_payload("Agent", {"subagent_type": agent, "prompt": prompt}),
            self.env,
        )
        self.assertEqual(r.returncode, 0)
        return r.stdout

    def test_pre_deny_decoy_dispatch_with_every_keyword_but_no_blocks(self):
        """The audit's decoy: all six labels mentioned in prose, none a block."""
        decoy = (
            TOOLS_BLOCK
            + "fix it. (goal: deliverable: success criteria: out of scope: stop conditions: report:)"
        )
        out = self._denied_reason(decoy)
        self.assertIn('"permissionDecision": "deny"', out)
        self.assertIn("unbounded", out)

    def test_pre_deny_dispatch_whose_blocks_are_all_empty(self):
        empty = (
            TOOLS_BLOCK + "SUBGOAL: a\nDELIVERABLE:\nSUCCESS CRITERIA:\nOUT OF SCOPE:\n"
            "STOP CONDITIONS:\nREPORT:\n"
        )
        out = self._denied_reason(empty)
        self.assertIn('"permissionDecision": "deny"', out)
        self.assertIn("DELIVERABLE: (empty)", out)
        self.assertIn("GOAL:", out)  # SUBGOAL: is not a GOAL block

    def test_pre_deny_single_empty_block_names_only_that_block(self):
        prompt = SPEC_BLOCK.replace(
            "OUT OF SCOPE: no edits, no migrations, no dependency changes",
            "OUT OF SCOPE:",
        )
        out = self._denied_reason(TOOLS_BLOCK + prompt)
        self.assertIn("OUT OF SCOPE: (empty)", out)
        self.assertNotIn("DELIVERABLE: (empty)", out)

    def test_pre_allows_markdown_decorated_labels_and_multiline_bodies(self):
        spec = (
            "- **GOAL:** map the auth path.\n"
            "**DELIVERABLE:**\n  a report at .atlas/evidence/auth-map.md\n"
            "> SUCCESS CRITERIA: every entrypoint listed\n"
            "OUT OF SCOPE:\n- no edits\n"
            "STOP CONDITIONS: halt if the router is missing\n"
            "REPORT:\n  the structured container\n"
        )
        self.assertEqual(self._denied_reason(TOOLS_BLOCK + spec).strip(), "")

    def test_pre_allows_a_whole_spec_written_on_one_line(self):
        """Real leads write the six blocks as one paragraph; a label after a sentence break is a block."""
        spec = (
            "GOAL: map the auth path. DELIVERABLE: a map in the report. "
            "SUCCESS CRITERIA: every entrypoint has file:line. OUT OF SCOPE: no edits; "
            "STOP CONDITIONS: halt if the router is missing. REPORT: the container. "
            "TOOLS: ToolSearch select lean-ctx ctx_read."
        )
        self.assertEqual(self._denied_reason(spec).strip(), "")

    def test_pre_deny_leaves_an_attributable_friction_row(self):
        r = run_hook(
            self._pre_payload(
                "Agent",
                {
                    "subagent_type": "atlas:implementer",
                    "name": "auth-impl",
                    "prompt": TOOLS_BLOCK + "GOAL: fix it.\n",
                },
            ),
            self.env,
        )
        self.assertIn("unbounded", r.stdout)
        import atlas_db

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        row = conn.execute(
            "SELECT category, snippet FROM friction_events WHERE category LIKE 'dispatch_denied:%'"
        ).fetchone()
        conn.close()
        self.assertEqual(row[0], "dispatch_denied:spec")
        who = json.loads(row[1])
        self.assertEqual(
            (who["agent"], who["name"], who["model"], who["tool"]),
            ("atlas:implementer", "auth-impl", "sonnet", "Agent"),
        )

    def test_pre_deny_row_carries_tool_name_and_role(self):
        run_hook(
            self._pre_payload(
                "Agent",
                {
                    "subagent_type": "atlas:implementer",
                    "name": "auth-impl",
                    "prompt": TOOLS_BLOCK + "GOAL: fix it.\n",
                },
            ),
            self.env,
        )
        import atlas_db

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        row = conn.execute(
            "SELECT tool_name, role, gate_letter FROM friction_events "
            "WHERE category LIKE 'dispatch_denied:%'"
        ).fetchone()
        conn.close()
        self.assertEqual(row, ("Agent", "atlas:implementer", None))

    def test_post_logs_the_dispatch_model(self):
        run_hook(
            self._post_payload(
                "Agent",
                {"subagent_type": "atlas:explorer", "prompt": "x", "model": "haiku"},
            ),
            self.env,
        )
        run_hook(
            self._post_payload(
                "Agent", {"subagent_type": "atlas:verifier", "prompt": "x"}
            ),
            self.env,
        )
        import atlas_db

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        rows = conn.execute(
            "SELECT agent_type, model FROM dispatches ORDER BY id"
        ).fetchall()
        conn.close()
        self.assertEqual(
            [tuple(r) for r in rows],
            [("explorer", "haiku"), ("verifier", "sonnet")],
        )

    def test_post_unnamed_dispatch_never_records_an_empty_agent_type(self):
        """dispatch_unclassified: a Task with no/blank agent name must land as a
        defined value (the tool name), never ''."""
        for tinput in ({"prompt": "x"}, {"subagent_type": "  ", "prompt": "x"}):
            run_hook(self._post_payload("Task", tinput), self.env)
        import atlas_db

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        rows = [r[0] for r in conn.execute("SELECT agent_type FROM dispatches")]
        conn.close()
        self.assertEqual(rows, ["Task", "Task"])

    def test_pre_spec_deny_names_missing_labels_and_pastes_a_working_skeleton(self):
        """The retry must succeed first time: the deny lists exactly the missing
        labels with a skeleton, and pasting that skeleton satisfies the gate."""
        prompt = TOOLS_BLOCK + "GOAL: fix it.\nDELIVERABLE: a patch\n"
        out = self._denied_reason(prompt)
        reason = json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn(
            "missing SUCCESS CRITERIA:, OUT OF SCOPE:, STOP CONDITIONS:, REPORT:",
            reason,
        )
        self.assertEqual(reason.count("\n-> "), 1)
        skeleton = reason.split("labels added:\n", 1)[1]
        self.assertIn(
            "REPORT: STATUS, STEPS, FILES_CHANGED, EVIDENCE, DELIVERABLE, NEXT",
            skeleton,
        )
        self.assertNotIn("GOAL:", skeleton)  # supplied labels are not repeated
        self.assertEqual(self._denied_reason(prompt + skeleton).strip(), "")

    def test_pre_batch_context_labels_count_for_the_merged_prompt(self):
        """omp merges the batch `context` before each `task` into the prompt the
        gate reads, so labels carried only by the shared context are not missing."""
        context, task = SPEC_BLOCK.split("OUT OF SCOPE:", 1)
        merged = TOOLS_BLOCK + context.strip() + "\n\n" + "OUT OF SCOPE:" + task
        self.assertEqual(self._denied_reason(merged).strip(), "")

    def test_pre_write_to_claude_mem_device_uri_is_never_an_inline_edit(self):
        for key in ("path", "file_path"):
            r = run_hook(
                self._pre_payload(
                    "Write",
                    {key: "xd://mcp__claude_mem_mcp_search_search", "content": "{}"},
                ),
                self.env,
            )
            self.assertNotIn("target code is edited by a dispatched agent", r.stdout, key)
            self.assertEqual(r.stdout.strip(), "", key)

    def test_pre_deny_atlas_dispatch_without_report_block(self):
        no_report = SPEC_BLOCK.replace("REPORT: return the structured result\n", "")
        self.assertNotIn("REPORT:", no_report)
        r = run_hook(
            self._pre_payload(
                "Agent",
                {"subagent_type": "atlas:explorer", "prompt": TOOLS_BLOCK + no_report},
            ),
            dict(self.env, ATLAS_AUTONAME="off"),  # on: REPORT is injected instead
        )
        self.assertEqual(r.returncode, 0)
        self.assertIn('"permissionDecision": "deny"', r.stdout)
        self.assertIn("REPORT:", r.stdout)
        self.assertIn("NEXT", r.stdout)

    def _runner(self, body, env=None):
        return run_hook(
            self._pre_payload(
                "Agent",
                {
                    "subagent_type": "atlas:runner",
                    "prompt": TOOLS_BLOCK + SPEC_BLOCK + body,
                },
            ),
            env or self.env,
        )

    @staticmethod
    def _steps(n):
        return "STEPS:\n" + "".join(
            "%d. do step %d\n" % (i, i) for i in range(1, n + 1)
        )

    def test_pre_deny_runner_without_steps(self):
        r = self._runner("")
        self.assertIn('"permissionDecision": "deny"', r.stdout)
        self.assertIn("STEPS", r.stdout)

    def test_pre_deny_runner_with_eight_steps(self):
        r = self._runner(self._steps(8))
        self.assertIn('"permissionDecision": "deny"', r.stdout)
        self.assertIn("8", r.stdout)
        self.assertIn("7", r.stdout)

    def test_pre_allows_runner_with_seven_steps(self):
        r = self._runner(self._steps(7))
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "")

    def test_pre_allows_non_runner_without_steps(self):
        r = run_hook(
            self._pre_payload(
                "Agent",
                {
                    "subagent_type": "atlas:implementer",
                    "prompt": TOOLS_BLOCK + SPEC_BLOCK,
                },
            ),
            self.env,
        )
        self.assertEqual(r.stdout.strip(), "")

    def test_pre_runner_steps_ignore_numbered_lines_in_other_blocks(self):
        body = (
            self._steps(3)
            + "SUCCESS CRITERIA:\n"
            + "".join("%d. check %d\n" % (i, i) for i in range(1, 11))
        )
        r = self._runner(body)
        self.assertEqual(r.stdout.strip(), "")

    def test_pre_runner_checks_off_when_hard_tripwire_off(self):
        env = dict(self.env, ATLAS_TRIPWIRE_HARD="off")
        self.assertEqual(self._runner("", env).stdout.strip(), "")
        self.assertEqual(self._runner(self._steps(9), env).stdout.strip(), "")

    def test_pre_allows_edit_to_the_session_scratchpad(self):
        """The scratchpad lives under the system temp dir, outside the project
        root: it is ephemeral session workspace, not production target code,
        so the inline-edit deny must not fire for it."""
        scratch = os.path.join(
            tempfile.gettempdir(), "claude-501", "proj-slug", "sess-uuid", "scratchpad"
        )
        os.makedirs(scratch, exist_ok=True)
        try:
            r = run_hook(
                self._pre_payload(
                    "Write", {"file_path": os.path.join(scratch, "tpp_nudge.py")}
                ),
                self.env,
            )
            self.assertEqual(r.returncode, 0)
            self.assertEqual(r.stdout.strip(), "")
        finally:
            shutil.rmtree(scratch, ignore_errors=True)

    def test_pre_denies_edit_to_in_root_source(self):
        """A path that is not docs/.atlas and not under the system temp dir is
        still treated as production target code and denied."""
        r = run_hook(
            self._pre_payload("Edit", {"file_path": "src/app.py"}),
            self.env,
        )
        self.assertEqual(r.returncode, 0)
        self.assertIn('"permissionDecision": "deny"', r.stdout)
        self.assertIn("target code is edited by a dispatched agent", r.stdout)

    def test_pre_edit_deny_scopes_to_payload_cwd_not_process_cwd(self):
        """The project scope for the inline-edit deny is the payload's cwd. Run the hook
        from a different project dir than the payload cwd: target code in the payload
        project is still denied, a docs/ path there is not."""
        proj = _test_isolation.make_real_project_dir(self)
        other = _test_isolation.make_real_project_dir(self)
        for sub in ("src", "docs"):
            os.makedirs(os.path.join(proj, sub))

        def fire(tool, rel):
            payload = self._pre_payload(tool, {"file_path": os.path.join(proj, rel)})
            payload["cwd"] = proj
            return subprocess.run(
                [sys.executable, HOOK],
                input=json.dumps(payload),
                capture_output=True,
                text=True,
                env=self.env,
                cwd=other,
            )

        for tool in ("Edit", "Write"):
            r = fire(tool, "src/app.py")
            self.assertEqual(r.returncode, 0)
            self.assertIn("target code is edited by a dispatched agent", r.stdout, tool)
            r = fire(tool, "docs/notes.md")
            self.assertNotIn("target code is edited by a dispatched agent", r.stdout, tool)

    def test_pre_allows_write_to_uri_scheme_path(self):
        """IRC messages and xd:// device calls reach the hook as a Write whose
        path is a URI (agent://Foo). A URI is not a file, so it is never target
        code and the inline-edit deny must not fire for it."""
        for uri in ("agent://ParityHarness", "xd://report_issue", "proc://job1/kill"):
            r = run_hook(self._pre_payload("Write", {"file_path": uri}), self.env)
            self.assertEqual(r.returncode, 0)
            self.assertNotIn("deny", r.stdout, uri)
            self.assertEqual(r.stdout.strip(), "", uri)

    def test_uri_writes_never_reach_the_inline_op_deny_threshold(self):
        """Eight logged agent:// writes must not count toward DENY_THRESHOLD:
        a following real Read is still allowed."""
        for _ in range(8):
            run_hook(
                self._post_payload("Write", {"file_path": "agent://Foo"}), self.env
            )
        r = run_hook(self._pre_payload("Read", {"file_path": "a.py"}), self.env)
        self.assertEqual(r.returncode, 0)
        self.assertNotIn("inline ops since your last dispatch", r.stdout)
        self.assertNotIn('"permissionDecision": "deny"', r.stdout)

    def test_post_uri_write_does_not_nag_as_target_edit(self):
        r = run_hook(
            self._post_payload("Write", {"file_path": "agent://Foo"}), self.env
        )
        self.assertEqual(r.returncode, 0)
        self.assertNotIn("atlas:implementer", r.stdout)

    def test_pre_deny_dispatch_bundling_several_goals(self):
        """Two GOAL blocks is a whole wave compressed into one context, which
        is the orchestrator's sprawl moved one level down rather than delegated."""
        r = run_hook(
            self._pre_payload(
                "Agent",
                {
                    "subagent_type": "atlas:implementer",
                    "prompt": TOOLS_BLOCK
                    + SPEC_BLOCK
                    + "GOAL: also rewrite the billing module.\n",
                },
            ),
            self.env,
        )
        self.assertEqual(r.returncode, 0)
        self.assertIn('"permissionDecision": "deny"', r.stdout)
        self.assertIn("2 GOAL: blocks", r.stdout)

    def test_pre_toolkit_guard_ignores_forks_and_foreign_agents(self):
        """A fork inherits the parent's already-loaded tools; non-atlas agents carry
        their own contract. Denying either would block work this guard is not about."""
        env = dict(self.env, ATLAS_BUILTIN_AGENT_NUDGE="off")
        for agent in ("fork", "general-purpose", "Explore"):
            r = run_hook(
                self._pre_payload(
                    "Agent", {"subagent_type": agent, "prompt": "do the thing"}
                ),
                env,
            )
            self.assertEqual(r.stdout.strip(), "", "denied a %s dispatch" % agent)

    def test_pre_hard_off_disables_deny_only(self):
        for _ in range(8):
            run_hook(self._post_payload("Read", {"file_path": "a.py"}), self.env)
        env = dict(self.env, ATLAS_TRIPWIRE_HARD="off")
        r = run_hook(self._pre_payload("Read", {"file_path": "b.py"}), env)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "")  # deny tier suppressed

    # ---- availability-aware native Grep/Glob, end to end ----

    def _docs_project(self):
        (Path(self.tmp) / "docs").mkdir()

    def _fake_lean_ctx_bin(self, env):
        """A deterministic shutil.which('lean-ctx') hit regardless of host PATH."""
        bin_dir = Path(self.tmp) / "bin"
        bin_dir.mkdir(exist_ok=True)
        fake = bin_dir / "lean-ctx"
        fake.write_text("#!/bin/sh\nexit 0\n")
        fake.chmod(0o700)
        env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
        return env

    def test_pre_nudges_native_grep_when_mcp_unconfigured(self):
        self._docs_project()
        env = self._fake_lean_ctx_bin(dict(self.env, HOME=self.tmp))
        r = run_hook(self._pre_payload("Grep"), env)
        self.assertEqual(r.returncode, 0)
        out = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertNotIn("permissionDecision", out)  # allowed with a nudge
        self.assertIn("ctx_search", out["additionalContext"])
        self.assertIn("not configured", out["additionalContext"])
        # one-time: a second Grep in the same session is silently allowed
        r2 = run_hook(self._pre_payload("Grep"), env)
        self.assertEqual(r2.stdout.strip(), "")

    def test_pre_denies_native_grep_when_mcp_configured(self):
        self._docs_project()
        (Path(self.tmp) / ".mcp.json").write_text(
            json.dumps({"mcpServers": {"lean-ctx": {"command": "lean-ctx"}}})
        )
        env = self._fake_lean_ctx_bin(dict(self.env, HOME=self.tmp))
        r = run_hook(self._pre_payload("Grep"), env)
        self.assertEqual(r.returncode, 0)
        out = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("ToolSearch", out["permissionDecisionReason"])
        self.assertIn("ctx_search", out["permissionDecisionReason"])
        # Glob gets the same treatment with the ctx_glob selector
        r2 = run_hook(self._pre_payload("Glob"), env)
        out2 = json.loads(r2.stdout)["hookSpecificOutput"]
        self.assertEqual(out2["permissionDecision"], "deny")
        self.assertIn("ctx_glob", out2["permissionDecisionReason"])

    def test_pre_deny_prod_edit_allows_docs_edit(self):
        r = run_hook(self._pre_payload("Edit", {"file_path": "src/foo.py"}), self.env)
        self.assertEqual(r.returncode, 0)
        self.assertIn('"permissionDecision": "deny"', r.stdout)
        self.assertIn("atlas:implementer", r.stdout)
        # docs/ is the project-documentation orchestration-artifact tree.
        r2 = run_hook(self._pre_payload("Edit", {"file_path": "docs/x.md"}), self.env)
        self.assertEqual(r2.returncode, 0)
        self.assertEqual(r2.stdout.strip(), "")
        # .atlas/ (evidence, audits, .run) is also orchestration-owned.
        r3 = run_hook(
            self._pre_payload("Edit", {"file_path": ".atlas/evidence/x.md"}), self.env
        )
        self.assertEqual(r3.returncode, 0)
        self.assertEqual(r3.stdout.strip(), "")

    def test_notebook_multiedit_on_prod_path_is_denied(self):
        # M3: a MultiEdit on a production .ipynb carries the path under
        # notebook_path, which the path extractor ignored; the inline-edit
        # deny tier must still fire on production target code.
        r = run_hook(
            self._pre_payload("MultiEdit", {"notebook_path": "src/foo.ipynb"}),
            self.env,
        )
        self.assertEqual(r.returncode, 0)
        self.assertIn('"permissionDecision": "deny"', r.stdout)
        self.assertIn("atlas:implementer", r.stdout)

    def test_inline_ops_db_error_fails_open(self):
        # A-079: if the inline-op count query raises mid-orchestration, the
        # tripwire allows the op (infrastructure error, not policy) and records a fault.
        # Seed 8 counted inline ops so the count is over the deny threshold.
        for _ in range(8):
            run_hook(self._post_payload("Bash", {"command": "touch a.txt"}), self.env)
        # Corrupt the events table so inline_ops_since_last_dispatch raises:
        # rename the real table and leave a stub missing the is_inline_op
        # column. init()'s CREATE TABLE IF NOT EXISTS sees the stub and skips,
        # so the SELECT on is_inline_op raises OperationalError at query time.
        import atlas_db

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        conn.execute("ALTER TABLE events RENAME TO events_bak_m4")
        conn.execute(
            "CREATE TABLE events (id INTEGER PRIMARY KEY, run_id INTEGER, "
            "ts REAL, tool TEXT, context TEXT, path TEXT)"
        )
        conn.commit()
        conn.close()
        r = run_hook(self._pre_payload("Bash", {"command": "touch b.txt"}), self.env)
        self.assertEqual(r.returncode, 0)
        self.assertNotIn("permissionDecision", r.stdout)

    def test_pre_fail_open_on_garbage_stdin(self):
        p = subprocess.run(
            [sys.executable, HOOK],
            input='{"hook_event_name": "PreToolUse", not json',
            capture_output=True,
            text=True,
            env=self.env,
        )
        self.assertEqual(p.returncode, 0)

    def test_fail_open_writes_stderr_on_exception(self):
        # The outer __main__ guard must surface the caught exception on stderr
        # (matching auto_skill/memory_capture) instead of silently swallowing
        # it. Garbage stdin forces main() to raise json.loads, hitting the
        # guard; the process must still exit 0 (fail-open) AND write a
        # diagnosable fail-open line to stderr.
        p = subprocess.run(
            [sys.executable, HOOK],
            input="not json",
            capture_output=True,
            text=True,
            env=self.env,
        )
        self.assertEqual(p.returncode, 0)
        self.assertIn("[atlas] dispatch_tripwire fail-open:", p.stderr)

    def test_invalid_json_stdin_exits_zero_without_deny(self):
        for raw in ("", "{", '{"tool_name": "Grep",', "\x00not json"):
            p = subprocess.run(
                [sys.executable, HOOK],
                input=raw,
                capture_output=True,
                text=True,
                env=self.env,
            )
            self.assertEqual(p.returncode, 0, raw)
            self.assertNotIn("deny", p.stdout, raw)

    def test_hooks_json_pretooluse_registers_tripwire_and_keeps_bash_advisor(self):
        import json
        import os

        hj = os.path.join(os.path.dirname(__file__), "hooks.json")
        with open(hj) as f:
            data = json.load(f)  # asserts hooks.json parses as JSON
        import event_dispatch

        pre = data["hooks"]["PreToolUse"]
        self.assertTrue(
            any("event_dispatch.py" in json.dumps(g) for g in pre),
            "PreToolUse must run the event dispatcher",
        )
        bindings = {n: m for n, m, _ in event_dispatch.BINDINGS["PreToolUse"]}
        # bash_advisor's Bash registration must be untouched.
        self.assertEqual(bindings.get("bash_advisor"), "Bash")
        # dispatch_tripwire must be registered on PreToolUse with the full matcher.
        self.assertIn("dispatch_tripwire", bindings)
        matcher = bindings["dispatch_tripwire"]
        for t in ("Edit", "Write", "MultiEdit", "Read", "Grep", "Glob", "Bash"):
            self.assertIn(t, matcher)


class ScriptCallCountTest(unittest.TestCase):
    """Pi sends each call a codemode script makes through the hooks with `script_call_id`; the limits count
    the script once."""

    setUp = TripwireTest.setUp
    _payload = TripwireTest._payload
    _pre_payload = TripwireTest._pre_payload
    _post_payload = TripwireTest._post_payload

    def _call(self, tool, tinput, script=None):
        """One gated call; the deny text, or "" when it ran."""
        extra = {"script_call_id": script} if script else {}
        pre = run_hook(dict(self._pre_payload(tool, tinput), **extra), self.env)
        if "DENY" in pre.stdout:
            return pre.stdout
        run_hook(dict(self._post_payload(tool, tinput), cwd=self.tmp, **extra), self.env)
        return ""

    def test_a_script_is_one_inline_op(self):
        op = ("Bash", {"command": "touch a.txt"})
        for i in range(12):
            self.assertEqual(self._call(*op, script="s1"), "", i)
        for i in range(5):  # the script was op 1; the deny lands once 6 are logged
            self.assertEqual(self._call(*op), "", i)
        self.assertIn("inline ops since your last dispatch", self._call(*op))
        self.assertIn("inline ops since your last dispatch", self._call(*op, script="s2"))

    def test_a_script_is_one_read(self):
        op = ("Read", {"file_path": "a.py"})
        for i in range(20):
            self.assertEqual(self._call(*op, script="s1"), "", i)
        for i in range(11):  # 12 reads allowed by default
            self.assertEqual(self._call(*op), "", i)
        self.assertIn("read-only ops since your last dispatch", self._call(*op))


class InProcessTest(unittest.TestCase):
    """In-process tests: import dispatch_tripwire and call main() with mocked
    stdin/env so coverage traces the real branching logic. The subprocess
    TripwireTest above gives end-to-end exit-code coverage but contributes 0%
    to line coverage because the hook runs in a separate process.
    """

    @classmethod
    def setUpClass(cls):
        cls.hooks_dir = os.path.dirname(__file__)
        sys.path.insert(0, cls.hooks_dir)
        sys.path.insert(0, os.path.join(cls.hooks_dir, "..", "scripts"))
        import atlas_db
        import dispatch_tripwire_core as dispatch_tripwire

        cls.atlas_db = atlas_db
        cls.dt = dispatch_tripwire

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmp, "atlas.db")
        # Seed an orchestrating run for sess-1 so the inline-op advisory and
        # deny tiers have an active, orchestrating run to gate against.
        conn = self.atlas_db.connect(self.db_path)
        self.atlas_db.init(conn)
        pid = self.atlas_db.register_project(conn, "/repo/x")
        self.atlas_db.start_run(conn, pid, "sess-1")
        self.atlas_db.mark_orchestrating(conn, "sess-1")
        conn.close()

    # ---- harness ----

    def _run_main(self, payload, env=None):
        """Call dispatch_tripwire.main() in-process with mocked stdin/env."""
        e = {
            "ATLAS_DB": self.db_path,
            "ATLAS_TRIPWIRE": "on",
            "ATLAS_TRIPWIRE_HARD": "on",
            "ATLAS_TRIPWIRE_THRESHOLD": "4",
            "ATLAS_TEAM_GATE": "off",
        }
        if env:
            e.update(env)
        out = io.StringIO()
        with (
            patch.dict(os.environ, e),
            patch("sys.stdin", new=io.StringIO(json.dumps(payload))),
            contextlib.redirect_stdout(out),
        ):
            self.dt.main()
        return out.getvalue()

    def _post(self, tool, tinput=None, session="sess-1"):
        return {
            "hook_event_name": "PostToolUse",
            "session_id": session,
            "tool_name": tool,
            "tool_input": _named(tinput),
        }

    def _pre(self, tool, tinput=None, session="sess-1"):
        return {
            "hook_event_name": "PreToolUse",
            "cwd": self.tmp,
            "session_id": session,
            "tool_name": tool,
            "tool_input": _named(tinput),
        }

    def test_post_agent_records_agent_id_on_member(self):
        # tool_response shape copied from this repo's session transcript: the async
        # launch result text carries "agentId: <hex> (internal ID ...)".
        import atlas_todo as todo

        root = os.path.realpath(tempfile.mkdtemp(dir=self.tmp))
        subprocess.run(["git", "-C", root, "init", "-q"], check=True)
        todo.open_lead_channel(root, "lead-x", ["impl-1"])
        text = (
            "Async agent launched successfully.\n"
            "agentId: a41e91e5560395790 (internal ID - do not mention to user.)\n"
        )
        p = self._post("Agent", {"name": "impl-1"})
        p.update(
            cwd=root,
            tool_response={"content": [{"type": "text", "text": text}]},
        )
        self._run_main(p)
        self.assertEqual(todo.member_for_agent_id(root, "a41e91e5560395790"), "impl-1")

    def test_real_claude_payloads_join_member_to_agent_id_by_tool_use_id(self):
        # Real Claude Code shapes (captured live): PostToolUse:Agent tool_input is the
        # ORIGINAL input (no `name`; the autonamer's name lives only in PreToolUse
        # updatedInput) and tool_response is a dict {isAsync, status, agentId, ...}.
        # Only tool_use_id is common to Pre and Post.
        import atlas_todo as todo

        root = os.path.realpath(tempfile.mkdtemp(dir=self.tmp))
        subprocess.run(["git", "-C", root, "init", "-q"], check=True)
        tuid = "toolu_012ado6mEt6TyaaXaNqDGEEM"
        orig = {
            "description": "Background sleep probe",
            "prompt": "GOAL: sleep\nSTOP: after",
            "subagent_type": "atlas:explorer",
        }
        pre = {
            "hook_event_name": "PreToolUse",
            "cwd": root,
            "session_id": "sess-real",
            "tool_name": "Agent",
            "tool_use_id": tuid,
            "tool_input": {**orig, "name": "explorer-ab12"},  # after _inject_name
        }
        with patch.dict(os.environ, {"ATLAS_CHANNELS": "on"}):
            self.assertIsNotNone(self.dt._channel_dispatch(pre))
        post = {
            "hook_event_name": "PostToolUse",
            "cwd": root,
            "session_id": "sess-real",
            "tool_name": "Agent",
            "tool_use_id": tuid,
            "tool_input": orig,
            "tool_response": {
                "isAsync": True,
                "status": "async_launched",
                "agentId": "aae39746167210093",
                "description": "Background sleep probe",
            },
        }
        self._run_main(post)
        self.assertEqual(
            todo.member_for_agent_id(root, "aae39746167210093"), "explorer-ab12"
        )

    def _fresh_run(self, session_id, mark_orch=False):
        conn = self.atlas_db.connect(self.db_path)
        pid = self.atlas_db.register_project(conn, "/repo/x")
        self.atlas_db.start_run(conn, pid, session_id)
        if mark_orch:
            self.atlas_db.mark_orchestrating(conn, session_id)
        conn.close()

    def _is_orch(self, session_id):
        conn = self.atlas_db.connect(self.db_path)
        flag = self.atlas_db.is_orchestrating(conn, session_id)
        conn.close()
        return flag

    def _dispatch_count(self, session_id):
        conn = self.atlas_db.connect(self.db_path)
        rid = self.atlas_db.current_or_last_run_id(conn, session_id)
        row = conn.execute(
            "SELECT COUNT(*) FROM dispatches WHERE run_id=?", (rid,)
        ).fetchone()
        conn.close()
        return row[0]

    def test_ip_alt_shaped_dispatch_records_real_agent_name(self):
        self._fresh_run("sess-alt")
        self._run_main(
            self._post(
                "Task", {"tasks": [{"agent": "explorer", "task": "x"}]}, "sess-alt"
            )
        )
        conn = self.atlas_db.connect(self.db_path)
        rid = self.atlas_db.current_or_last_run_id(conn, "sess-alt")
        types = [
            r[0]
            for r in conn.execute(
                "SELECT agent_type FROM dispatches WHERE run_id=?", (rid,)
            )
        ]
        conn.close()
        self.assertEqual(types, ["explorer"])

    # ---- main() off switch ----

    def test_ip_off_switch_returns_before_db(self):
        out = self._run_main(
            self._post("Read", {"file_path": "a.py"}), env={"ATLAS_TRIPWIRE": "off"}
        )
        self.assertEqual(out, "")

    # ---- PostToolUse advisory tier ----

    def test_ip_post_under_threshold_is_silent(self):
        for _ in range(3):
            out = self._run_main(self._post("Read", {"file_path": "a.py"}))
            self.assertEqual(out, "")

    def test_ip_post_trips_at_threshold(self):
        out = ""
        for _ in range(4):
            out = self._run_main(self._post("Bash", {"command": "touch a.txt"}))
        self.assertIn("additionalContext", out)
        self.assertIn("Routing note", out)

    @unittest.skipIf(_test_isolation.HOME_UNDER_SCRATCH, _test_isolation.HOME_UNDER_SCRATCH_REASON)
    def test_ip_post_edit_to_target_nags(self):
        out = self._run_main(self._post("Edit", {"file_path": "src/foo.py"}))
        self.assertIn("Routing note", out)
        self.assertIn("atlas:implementer", out)

    def test_ip_pre_deny_notebook_edit(self):
        # M3: notebook_path is the path key for MultiEdit on .ipynb; the inline
        # edit deny tier must still fire on production target code.
        out = self._run_main(self._pre("MultiEdit", {"notebook_path": "src/foo.ipynb"}))
        self.assertIn('"permissionDecision": "deny"', out)
        self.assertIn("atlas:implementer", out)

    def test_ip_post_path_key_resolves(self):
        # The path extractor falls back to tool_input["path"] when file_path is
        # absent; the op must still log and stay silent under threshold.
        out = self._run_main(self._post("Read", {"path": "a.py"}))
        self.assertEqual(out, "")

    def test_ip_post_non_orchestrating_skips_nag(self):
        # WS1: a non-orchestration session logs inline ops but is never nagged,
        # even past the threshold.
        self._fresh_run("sess-chat", mark_orch=False)
        out = ""
        for _ in range(6):
            out = self._run_main(
                self._post("Read", {"file_path": "a.py"}, session="sess-chat")
            )
        self.assertEqual(out, "")

    def test_ip_post_no_active_run_is_silent(self):
        # A finalized session has no current run -> inline-op branch returns
        # before logging.
        conn = self.atlas_db.connect(self.db_path)
        rid = self.atlas_db.current_run_id(conn, "sess-1")
        self.atlas_db.finalize_run(conn, rid)
        conn.close()
        out = self._run_main(self._post("Read", {"file_path": "a.py"}))
        self.assertEqual(out, "")

    def test_ip_post_non_inline_tool_is_silent(self):
        # A tool outside INLINE_TOOLS on an active orchestrating run returns
        # before the inline-op counter is touched.
        out = self._run_main(self._post("WebFetch", {"file_path": "a.py"}))
        self.assertEqual(out, "")

    def test_ip_post_threshold_value_error_falls_back(self):
        # A non-integer ATLAS_TRIPWIRE_THRESHOLD must fall back to 4, not crash.
        out = self._run_main(
            self._post("Read", {"file_path": "a.py"}),
            env={"ATLAS_TRIPWIRE_THRESHOLD": "not-an-int"},
        )
        self.assertEqual(out, "")  # 1 op < default 4 -> silent, no crash

    # ---- Skill branch ----

    def test_ip_skill_orch_marks_session(self):
        self._fresh_run("sess-skill", mark_orch=False)
        self._run_main(
            {
                "hook_event_name": "PostToolUse",
                "session_id": "sess-skill",
                "tool_name": "Skill",
                "tool_input": {"skill": "atlas:atlas-orchestrate"},
            }
        )
        self.assertTrue(self._is_orch("sess-skill"))

    def test_ip_skill_config_does_not_mark(self):
        self._fresh_run("sess-arch", mark_orch=False)
        self._run_main(
            {
                "hook_event_name": "PostToolUse",
                "session_id": "sess-arch",
                "tool_name": "Skill",
                "tool_input": {"skill": "atlas:atlas-setup"},
            }
        )
        self.assertFalse(self._is_orch("sess-arch"))

    # ---- Dispatch branch ----

    def test_ip_skill_arm_failure_records_friction(self):
        self._fresh_run("sess-skill-fail", mark_orch=False)
        with (
            patch.object(
                self.atlas_db,
                "mark_orchestrating",
                side_effect=Exception("db down"),
            ),
        ):
            self._run_main(
                {
                    "hook_event_name": "PostToolUse",
                    "session_id": "sess-skill-fail",
                    "tool_name": "Skill",
                    "tool_input": {"skill": "atlas:atlas-orchestrate"},
                }
            )
        conn = self.atlas_db.connect(self.db_path)
        row = conn.execute(
            "SELECT session_id, category FROM friction_events"
        ).fetchone()
        conn.close()
        self.assertEqual(row, ("sess-skill-fail", "orchestration_flag_arm_failed"))

    def test_ip_dispatch_arm_failure_records_friction(self):
        with (
            patch.object(
                self.atlas_db,
                "mark_orchestrating",
                side_effect=Exception("db down"),
            ),
        ):
            self._run_main(
                {
                    "hook_event_name": "PostToolUse",
                    "session_id": "sess-atlas-fail",
                    "tool_name": "Agent",
                    "tool_input": _named({"subagent_type": "atlas:explorer"}),
                }
            )
        conn = self.atlas_db.connect(self.db_path)
        row = conn.execute(
            "SELECT session_id, category, role FROM friction_events"
        ).fetchone()
        conn.close()
        # _arm_orchestrating returns early for workers, so a row means a lead.
        self.assertEqual(
            row, ("sess-atlas-fail", "orchestration_flag_arm_failed", "lead")
        )

    def test_ip_friction_write_failure_still_fail_open(self):
        # Doubly failing DB: the friction write itself must not raise out of
        # the hook, and mark_used_worktrees / later work must still proceed.
        with (
            patch.object(
                self.atlas_db,
                "mark_orchestrating",
                side_effect=Exception("db down"),
            ),
            patch.object(
                self.atlas_db,
                "record_friction",
                side_effect=Exception("db still down"),
            ),
        ):
            self._run_main(
                {
                    "hook_event_name": "PostToolUse",
                    "session_id": "sess-atlas-fail2",
                    "tool_name": "Agent",
                    "tool_input": _named({"subagent_type": "atlas:explorer"}),
                }
            )

    def test_ip_dispatch_atlas_agent_marks_session(self):
        # A session with no run yet: current_or_last_run_id is None so the
        # dispatch is not logged, but dispatching an atlas: agent still marks
        # the session orchestrating (mark_orchestrating creates the run).
        out = self._run_main(
            {
                "hook_event_name": "PostToolUse",
                "session_id": "sess-atlas",
                "tool_name": "Agent",
                "tool_input": _named({"subagent_type": "atlas:explorer"}),
            }
        )
        self.assertEqual(out, "")
        self.assertTrue(self._is_orch("sess-atlas"))

    def test_ip_dispatch_generic_agent_logs_without_marking(self):
        # A session with an active run: the dispatch is logged via the
        # fallback resolver, but a generic agent_type does not mark the
        # session orchestrating.
        self._fresh_run("sess-gen", mark_orch=False)
        out = self._run_main(
            {
                "hook_event_name": "PostToolUse",
                "session_id": "sess-gen",
                "tool_name": "Agent",
                "tool_input": {"subagent_type": "Explore"},
            }
        )
        self.assertEqual(out, "")
        self.assertFalse(self._is_orch("sess-gen"))
        self.assertGreaterEqual(self._dispatch_count("sess-gen"), 1)

    # ---- PreToolUse deny tier ----

    def test_ip_pre_deny_at_threshold(self):
        for _ in range(8):
            self._run_main(self._post("Bash", {"command": "touch a.txt"}))
        out = self._run_main(self._pre("Bash", {"command": "touch b.txt"}))
        self.assertIn('"permissionDecision": "deny"', out)
        self.assertIn("atlas:explorer", out)
        self.assertIn("atlas:implementer", out)

    def test_ip_pre_deny_prod_edit(self):
        out = self._run_main(self._pre("Edit", {"file_path": "src/foo.py"}))
        self.assertIn('"permissionDecision": "deny"', out)
        self.assertIn("atlas:implementer", out)

    def test_ip_pre_docs_edit_allowed(self):
        # An edit inside the docs/ orchestration tree is permitted.
        out = self._run_main(self._pre("Edit", {"file_path": "docs/x.md"}))
        self.assertEqual(out, "")

    def test_ip_pre_docs_edit_allowed_via_contains(self):
        # The path-orchestration check also matches "/docs/" mid-path.
        out = self._run_main(self._pre("Edit", {"file_path": "/repo/docs/x.md"}))
        self.assertEqual(out, "")

    def test_ip_pre_atlas_evidence_edit_allowed(self):
        # .atlas/ (evidence, audits, .run) is also orchestration-owned.
        out = self._run_main(self._pre("Edit", {"file_path": ".atlas/evidence/x.md"}))
        self.assertEqual(out, "")

    def test_ip_pre_uri_write_allowed(self):
        # agent:// (IRC), xd:// (devices) etc. are not files -> never inline edits.
        for uri in ("agent://ParityHarness", "xd://report_issue", "local://n.md"):
            for tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
                self.assertEqual(
                    self._run_main(self._pre(tool, {"file_path": uri})), "", (tool, uri)
                )

    def test_ip_pre_uri_writes_do_not_reach_deny_threshold(self):
        # 8+ logged agent:// writes (>= DENY_THRESHOLD) must not trip the
        # unsanctioned-inline-op deny for the next op.
        for _ in range(10):
            self._run_main(self._post("Write", {"file_path": "agent://Foo"}))
        out = self._run_main(self._pre("Write", {"file_path": "agent://Foo"}))
        self.assertEqual(out, "")
        out = self._run_main(self._pre("Read", {"file_path": "b.py"}))
        self.assertNotIn("inline ops since your last dispatch", out)
        self.assertNotIn('"permissionDecision": "deny"', out)

    def test_ip_pre_real_source_write_still_denied_after_uri_writes(self):
        for _ in range(3):
            self._run_main(self._post("Write", {"file_path": "agent://Foo"}))
        out = self._run_main(self._pre("Write", {"file_path": "src/foo.py"}))
        self.assertIn('"permissionDecision": "deny"', out)
        self.assertIn("target code is edited by a dispatched agent", out)

    def test_ip_pre_no_active_run_is_silent(self):
        # No run -> nothing to gate.
        out = self._run_main(
            self._pre("Read", {"file_path": "b.py"}, session="sess-norun")
        )
        self.assertEqual(out, "")

    def test_ip_pre_not_orchestrating_is_silent(self):
        # Non-orchestration sessions are never denied, even past threshold.
        self._fresh_run("sess-pre-noorch", mark_orch=False)
        for _ in range(8):
            self._run_main(
                self._post("Read", {"file_path": "a.py"}, session="sess-pre-noorch")
            )
        out = self._run_main(
            self._pre("Read", {"file_path": "b.py"}, session="sess-pre-noorch")
        )
        self.assertEqual(out, "")

    def test_ip_pre_hard_off_disables_deny_only(self):
        for _ in range(8):
            self._run_main(self._post("Read", {"file_path": "a.py"}))
        out = self._run_main(
            self._pre("Read", {"file_path": "b.py"}),
            env={"ATLAS_TRIPWIRE_HARD": "off"},
        )
        self.assertEqual(out, "")  # deny tier suppressed

    def test_ip_pre_db_error_fails_open_and_records_fault(self):
        # A-079: an unverifiable inline-op count is infrastructure, not policy: the op
        # is allowed and one fault is recorded (it used to be denied).
        for _ in range(8):
            self._run_main(self._post("Bash", {"command": "touch a.txt"}))
        with (
            patch.object(
                self.atlas_db,
                "unsanctioned_inline_ops_since_last_dispatch",
                side_effect=Exception("boom"),
            ),
            patch.object(self.dt, "_record_fault") as fault,
        ):
            out = self._run_main(self._pre("Bash", {"command": "touch b.txt"}))
        self.assertEqual(out.strip(), "")
        self.assertEqual(fault.call_count, 1)
        self.assertEqual(str(fault.call_args[0][0]), "boom")

    def test_deny_threshold_follows_tripwire_threshold_knob(self):
        # A-015: the hard deny is the nudge threshold + 2, so the documented knob moves it.
        for _ in range(7):
            self._run_main(self._post("Bash", {"command": "touch a.txt"}))
        raised = self._run_main(
            self._pre("Bash", {"command": "touch b.txt"}),
            env={"ATLAS_TRIPWIRE_THRESHOLD": "6"},  # deny at 8: 7 ops still pass
        )
        self.assertEqual(raised.strip(), "")
        lowered = self._run_main(
            self._pre("Bash", {"command": "touch b.txt"}),
            env={"ATLAS_TRIPWIRE_THRESHOLD": "2"},  # deny at 4: 7 ops deny
        )
        self.assertIn('"permissionDecision": "deny"', lowered)

    def test_exempt_explorer_opens_no_burst_slot(self):
        # A-018: a closing role dispatched right after an exempt explorer is not "concurrent".
        root = Path(tempfile.mkdtemp(dir=self.tmp))
        with (
            patch.dict(os.environ, {"ATLAS_BURST_SECS": "10"}),
            patch.object(self.dt, "_omp_harness", return_value=False),
        ):
            self.assertEqual(
                self.dt._burst_note(root, "s-burst", True, "toolu_explorer"), (False, "")
            )
            blocked, _text = self.dt._burst_note(root, "s-burst", False, "toolu_critic")
        self.assertFalse(blocked)
        with self.dt._name_state(root, "s-burst") as st:
            self.assertNotIn("toolu_explorer", st.get("owners", {}))
            self.assertEqual(len(st["open"]), 1)  # only the critic holds a slot

    def test_long_running_worker_still_holds_its_burst_slot(self):
        # R073(2): a worker running past the 10 s window is still concurrent until its PostToolUse.
        root = Path(tempfile.mkdtemp(dir=self.tmp))
        with (
            patch.dict(os.environ, {"ATLAS_BURST_SECS": "10"}),
            patch.object(self.dt, "_omp_harness", return_value=False),
            patch.dict(os.environ, {"ATLAS_MUX": "on"}),
        ):
            self.dt._burst_note(root, "s-long", False, "toolu_a")
            with self.dt._name_state(root, "s-long") as st:
                st["open"] = [t - 120 for t in st["open"]]  # opened two minutes ago
            blocked, _text = self.dt._burst_note(root, "s-long", False, "toolu_b")
        self.assertTrue(blocked)

    def test_name_state_write_is_atomic(self):
        # A-079: a failed replace leaves the previous state intact and no temp file behind.
        root = Path(tempfile.mkdtemp(dir=self.tmp))
        with self.dt._name_state(root, "s-atomic") as st:
            st["marker"] = "before"
        with patch.object(self.dt.os, "replace", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                with self.dt._name_state(root, "s-atomic") as st:
                    st["marker"] = "after"
        with self.dt._name_state(root, "s-atomic") as st:
            self.assertEqual(st["marker"], "before")
        leftovers = [p.name for p in root.rglob("*.tmp")]
        self.assertEqual(leftovers, [])

    def test_dispatch_deny_telemetry_records_armed(self):
        # A-079: dispatch_denied rows say whether the session was armed (orchestrating).
        conn = self.atlas_db.connect(self.db_path)
        with patch.object(self.atlas_db, "record_friction") as rec:
            self.dt._record_dispatch_deny(
                conn, self.atlas_db, "sess-1", "Agent", {}, "mux", "", True
            )
            self.dt._record_dispatch_deny(
                conn, self.atlas_db, "sess-1", "Agent", {}, "mux", "", False
            )
        conn.close()
        armed = [json.loads(c.kwargs["snippet"])["armed"] for c in rec.call_args_list]
        self.assertEqual(armed, [True, False])

    def test_db_error_retries_once_and_allows_on_success(self):
        # F10: a transient DB error must not read as policy. The query retries
        # once; a retry that succeeds lets the op proceed with no output.
        for _ in range(8):
            self._run_main(self._post("Bash", {"command": "touch a.txt"}))
        with patch.object(
            self.atlas_db,
            "unsanctioned_inline_ops_since_last_dispatch",
            side_effect=[Exception("database is locked"), 2],
        ):
            out = self._run_main(self._pre("Bash", {"command": "touch b.txt"}))
        self.assertEqual(out.strip(), "")

    # ---- helper unit coverage ----

    def test_ip_is_orchestration_path_branches(self):
        f = self.dt._is_orchestration_path
        self.assertTrue(f(None))  # unknown path -> do not punish
        self.assertTrue(f(""))  # empty -> do not punish
        self.assertTrue(f("docs/x.md"))  # startswith docs/
        self.assertTrue(f("/repo/docs/x.md"))  # contains /docs/
        self.assertTrue(f(".atlas/evidence/x.md"))  # startswith .atlas/
        self.assertTrue(f("/repo/.atlas/audits/x.md"))  # contains /.atlas/
        self.assertTrue(f("docs\\x.md"))  # backslash normalization
        self.assertFalse(f("src/foo.py"))  # production target
        # URI-scheme paths (IRC agent://, xd:// devices, ...) are not files.
        self.assertTrue(f("agent://ParityHarness"))
        self.assertTrue(f("xd://report_issue"))
        self.assertTrue(f("proc://job1/kill"))
        self.assertTrue(f("local://plan.md"))
        self.assertTrue(f("artifact://3"))
        self.assertTrue(f("mcp://srv/res"))
        self.assertTrue(f("git+ssh://host/x"))  # scheme may carry + . -
        # Not URIs: a Windows drive path and a bare colon stay target code.
        self.assertFalse(f("C:\\repo\\src\\app.py"))
        self.assertFalse(f("src/a:b.py"))
        self.assertFalse(f("1bad://x"))  # scheme must start with a letter

    def test_ip_orchestration_path_expands_home(self):
        # `~/x` is under HOME, not a cwd-relative dir: with HOME in system temp
        # it is scratch (exempt); before the fix realpath("~/x") hit cwd -> target code.
        import tempfile

        with tempfile.TemporaryDirectory() as home:
            with patch.dict(os.environ, {"HOME": home}):
                f = self.dt._is_orchestration_path
                self.assertTrue(f("~/.omp/agent/mcp.json"))
                self.assertTrue(f("$HOME/.omp/agent/mcp.json"))
                self.assertTrue(f("${HOME}/x.json"))
        self.assertFalse(self.dt._is_orchestration_path("~user_not_home/src/a.py"))

    def test_ip_threshold_value_error_branch(self):
        with patch.dict(os.environ, {"ATLAS_TRIPWIRE_THRESHOLD": "garbage"}):
            self.assertEqual(self.dt._threshold(), 4)
        with patch.dict(os.environ, {"ATLAS_TRIPWIRE_THRESHOLD": "2"}):
            self.assertEqual(self.dt._threshold(), 2)

    def test_ip_deny_output_shape(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.dt._deny("a reason")
        parsed = json.loads(out.getvalue())
        self.assertEqual(parsed["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(
            parsed["hookSpecificOutput"]["permissionDecisionReason"], "a reason"
        )
        self.assertEqual(parsed["hookSpecificOutput"]["hookEventName"], "PreToolUse")

    # ---- availability-aware native Grep meets the deny threshold ----

    def _docs_project(self):
        (Path(self.tmp) / "docs").mkdir()

    def test_nudged_grep_is_allowed_but_not_counted(self):
        """An allowed (one-time-nudged) native Grep still RUNS, but it is read-only
        investigation, so it never adds to the inline-op count or trips the
        advisory threshold. Only edits, writes and mutating Bash count."""
        self._docs_project()
        home = tempfile.mkdtemp()  # no lean-ctx MCP config anywhere
        with patch.object(self.dt.shutil, "which", return_value="/usr/bin/lean-ctx"):
            out = self._run_main(self._pre("Grep"), env={"HOME": home})
            # nudge -> allowed: no deny decision, the nudge names ctx_search
            self.assertNotIn("DENY", out)
            self.assertIn("ctx_search", out)
            for _ in range(8):  # well past the env threshold of 4
                out = self._run_main(self._post("Grep"), env={"HOME": home})
        self.assertNotIn("Routing note", out)
        conn = self.atlas_db.connect(self.db_path)
        rid = self.atlas_db.current_run_id(conn, "sess-1")
        self.assertEqual(
            self.atlas_db.unsanctioned_inline_ops_since_last_dispatch(conn, rid), 0
        )
        conn.close()

    def test_denied_grep_does_not_count_toward_threshold(self):
        """A DENIED native Grep never ran, so it must not add to the inline-op
        count. With threshold-level counted ops already seeded, the
        availability-aware policy deny wins over the threshold deny (lean-ctx
        reason, not the threshold reason) and the count is unchanged."""
        self._docs_project()
        (Path(self.tmp) / ".mcp.json").write_text(
            json.dumps({"mcpServers": {"lean-ctx": {"command": "lean-ctx"}}})
        )
        for _ in range(6):  # DENY_THRESHOLD inline ops, all counted
            self._run_main(self._post("Bash", {"command": "touch a.txt"}))
        with patch.object(self.dt.shutil, "which", return_value="/usr/bin/lean-ctx"):
            out = self._run_main(self._pre("Grep"), env={"HOME": tempfile.mkdtemp()})
        self.assertIn("DENY", out)
        self.assertIn("ToolSearch", out)
        # policy deny reason, NOT the threshold deny reason
        self.assertNotIn("inline ops since your last dispatch", out)
        conn = self.atlas_db.connect(self.db_path)
        rid = self.atlas_db.current_run_id(conn, "sess-1")
        self.assertEqual(
            self.atlas_db.unsanctioned_inline_ops_since_last_dispatch(conn, rid), 6
        )
        conn.close()

    def test_threshold_deny_still_applies_to_allowed_native_bash_in_docs_projects(
        self,
    ):
        """Regression (8.3.0): the native policy returned early for every
        docs-project Read/Bash/Grep/Glob, so an armed orchestrator past the
        inline-op limit was never denied for them. An allowed native call that
        counts (mutating Bash) must still reach the threshold deny tier, and the
        deny replaces the nudge."""
        self._docs_project()
        for _ in range(8):
            self._run_main(self._post("Bash", {"command": "touch a.txt"}))
        out = self._run_main(self._pre("Bash", {"command": "touch b.txt"}))
        self.assertIn('"permissionDecision": "deny"', out)
        self.assertNotIn("additionalContext", out)
        self.assertEqual(out.count("hookSpecificOutput"), 1)

    def test_docs_and_atlas_writes_pass_the_threshold(self):
        """The count excludes docs/ and .atlas/ writes, so the deny must not hit them
        either (the completion gate orders the lead to write them)."""
        self._docs_project()
        for _ in range(8):
            self._run_main(self._post("Bash", {"command": "touch a.txt"}))
        for p in (
            os.path.join(self.tmp, ".atlas", "evidence", "proof.md"),
            os.path.join(self.tmp, "docs", "CHANGELOG.md"),
            ".atlas/findings/x.md",
        ):
            out = self._run_main(self._pre("Write", {"file_path": p}))
            self.assertNotIn('"permissionDecision": "deny"', out, p)
        out = self._run_main(self._pre("Bash", {"command": "touch b.txt"}))
        self.assertIn('"permissionDecision": "deny"', out)
        out = self._run_main(
            self._pre("Write", {"file_path": os.path.join(self.tmp, "src", "app.py")})
        )
        self.assertIn('"permissionDecision": "deny"', out)

    def test_brief_and_scratchpad_writes_pass_the_threshold_and_do_not_count(self):
        """Past the inline-op limit, a Write to <root>/.atlas/.run/briefs/ or the
        session scratchpad is not denied for the count, and scratch writes are not logged."""
        self._docs_project()
        for _ in range(8):
            self._run_main(self._post("Bash", {"command": "touch a.txt"}))
        scratch = os.path.join(tempfile.gettempdir(), "claude-scratch", "brief.md")
        brief = os.path.join(self.tmp, ".atlas", ".run", "briefs", "t1.md")
        for p in (brief, scratch):
            out = self._run_main(self._pre("Write", {"file_path": p}))
            self.assertNotIn("inline ops since your last dispatch", out, p)
            self.assertNotIn('"permissionDecision": "deny"', out, p)
        self._run_main(self._post("Write", {"file_path": scratch}))
        conn = self.atlas_db.connect(self.db_path)
        rid = self.atlas_db.current_run_id(conn, "sess-1")
        self.assertEqual(self.atlas_db.inline_ops_since_last_dispatch(conn, rid), 8)
        conn.close()
        # the threshold itself still bites a counted op
        out = self._run_main(self._pre("Bash", {"command": "touch b.txt"}))
        self.assertIn('"permissionDecision": "deny"', out)

    def test_read_nudge_survives_a_threshold_deny_on_another_tool(self):
        """The once-per-session Read nudge is claimed only when it is actually
        printed: a threshold deny on a counted Bash op does not burn it, and a
        Read past the threshold is nudged (never denied) because reads are not
        counted."""
        self._docs_project()
        (Path(self.tmp) / ".mcp.json").write_text(
            json.dumps({"mcpServers": {"lean-ctx": {"command": "lean-ctx"}}})
        )
        for _ in range(8):
            self._run_main(self._post("Bash", {"command": "touch a.txt"}))
        denied = self._run_main(self._pre("Bash", {"command": "touch b.txt"}))
        self.assertIn('"permissionDecision": "deny"', denied)
        with patch.object(self.dt.shutil, "which", return_value="/usr/bin/lean-ctx"):
            first_read = self._run_main(self._pre("Read", {"file_path": "b.py"}))
            self.assertNotIn("deny", first_read)
            self.assertIn("ctx_read", first_read)
            self.assertEqual(
                self._run_main(self._pre("Read", {"file_path": "c.py"})), ""
            )


class OneInProcessDispatchTest(unittest.TestCase):
    """18.3.1: with tmux the Agent tool carries one in-process atlas dispatch, a read-only one for one slice."""

    def setUp(self):
        import atlas_hook_guard
        import dispatch_tripwire_core  # noqa: F401  (import order for the split modules)
        import tripwire_dispatch_spec as spec

        self.spec = spec
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / ".git").mkdir()
        for p in (
            patch.object(atlas_hook_guard, "team_gate_routes", return_value=True),
            patch.object(spec, "find_root", return_value=self.root),
            patch.dict(os.environ, {"ATLAS_TEAM_GATE": "on", "ATLAS_MUX": "on"}),
        ):
            p.start()
            self.addCleanup(p.stop)

    def _note(self, role, tuid, scope="audit/low"):
        tin = {"subagent_type": f"atlas:{role}", "prompt": f"GOAL: look.\nSCOPE: {scope}\n"}
        with patch.object(self.spec, "_PAYLOAD_TUID", [tuid]):
            return self.spec._team_note(self.root, "s-one", tin, "run-1")

    def test_second_open_read_only_or_closing_dispatch_is_denied(self):
        self.assertFalse(self._note("explorer", "t1")[0])
        for role, tuid in (("explorer", "t2"), ("completeness-critic", "t3")):
            denied, text = self._note(role, tuid)
            self.assertTrue(denied, role)
            self.assertIn(f"spawn-team --role {role} --count 2 --task-file ", text)
        self.spec._close_dispatch({"cwd": str(self.root), "session_id": "s-one", "tool_use_id": "t1", "tool_input": {}})
        self.assertFalse(self._note("verifier", "t4")[0])

    def test_a_failed_dispatch_gives_its_slot_back(self):
        import dispatch_tripwire_core as core

        self.assertFalse(self._note("explorer", "t1")[0])
        failed = {"hook_event_name": "PostToolUseFailure", "tool_name": "Agent", "tool_input": {}, "tool_use_id": "t1", "error": "killed", "cwd": str(self.root), "session_id": "s-one"}
        with patch("sys.stdin", io.StringIO(json.dumps(failed))):
            core.main()
        self.assertFalse(self._note("explorer", "t2")[0])

    def test_multi_slice_lookup_is_denied_with_the_count(self):
        denied, text = self._note("explorer", "t1", "audit/medium")
        self.assertTrue(denied)
        self.assertIn("spawn-team --role explorer --count 2 --task-file ", text)
        self.assertFalse(self._note("completeness-critic", "t2", "audit/medium")[0])

    def test_board_research_items_are_slices(self):
        import atlas_todo

        board = {"items": [{"content": f"[research] {i}", "status": "pending", "session_id": "s-one"} for i in range(4)]}
        with patch.object(atlas_todo, "load", return_value=board):
            denied, text = self._note("explorer", "t1")
        self.assertTrue(denied)
        self.assertIn("--count 4", text)

    def test_unarmed_path_checks_read_only_and_closing_roles(self):
        denied = []
        for tuid, role in (("t1", "explorer"), ("t2", "completeness-critic")):
            with patch.object(self.spec, "_PAYLOAD_TUID", [tuid]):
                self.spec._team_route(lambda *a: denied.append(role), {"subagent_type": f"atlas:{role}"},
                                      self.root, "s-one", "run-1")
        self.assertEqual(denied, ["completeness-critic"])


class AtlasScriptExemptionTest(unittest.TestCase):
    def _runs(self, command):
        import dispatch_tripwire_core as dt

        return dt._runs_atlas_or_tests("Bash", {"command": command})

    def test_atlas_phase_is_exempt_like_atlas_todo(self):
        import dispatch_tripwire_core as dt

        cmd = "python3 plugins/atlas/scripts/atlas_phase.py advance --session abc"
        self.assertTrue(self._runs(cmd))
        self.assertTrue(dt._is_bookkeeping_call("Bash", {"command": cmd}))

    def test_exemption_needs_the_script_to_be_the_command(self):
        for cmd in ("grep -rn x atlas_todo.py", "echo atlas_phase.py", 'python3 build.py --note "atlas_git.py"'):
            self.assertFalse(self._runs(cmd), cmd)
        for cmd in (
            'cd /r && timeout 60 python3 "$S/atlas_mux.py" wait --team t',
            "M=/p/atlas_mux.py; python3 $M spawn-team",
            "T=$(python3 /p/atlas_mux.py spawn-team)",
        ):
            self.assertTrue(self._runs(cmd), cmd)


class RoutingTextTest(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[1]
    ROUTING = (
        "Routing: 2 or more slices of any role go to `spawn-team`; one in-process atlas dispatch at a time is "
        "for a single-slice read-only lookup or a closing role (planner, verifier, completeness-critic, "
        "docs-curator, docs-auditor)."
    )
    TOOLS = "Use lean-ctx (ctx_read, ctx_search, ctx_shell, ctx_patch) and context-mode (ctx_execute) over native"

    def _read(self, rel):
        return (self.ROOT / rel).read_text().replace('"\n        "', "")

    def test_one_routing_sentence_on_every_surface(self):
        for rel in (
            "hooks/session_boot_core.py",
            "output-styles/atlas-orchestrator.md",
            "skills/atlas-orchestrate/SKILL.md",
            "skills/atlas-orchestrate/references/the-loop.md",
            "skills/atlas-orchestrate/references/laws-and-gates.md",
            "skills/atlas-orchestrate/references/subagent-kit.md",
            "README.md",
            "../../CLAUDE.md",
        ):
            self.assertIn(self.ROUTING, self._read(rel), rel)

    def test_prose_names_read_only_and_closing_roles_as_the_code_does(self):
        import completion_gate_core as core

        text = self._read("skills/atlas-orchestrate/references/laws-and-gates.md")
        self.assertIn("Read-only roles are explorer and db-prober; closing roles are planner, verifier,", text)
        self.assertEqual(core.READ_ONLY_ROLES, {"explorer", "db-prober"})

    def test_boot_text_names_the_board_step_and_the_tools(self):
        import session_boot_core as boot

        self.assertIn('atlas_todo.py" set \'<json>\' --session <id> before the first dispatch', boot.team_flow_line())
        self.assertIn("Use lean-ctx (ctx_read/search/shell/patch) and context-mode (ctx_execute) over native", boot.TOOL_PREFERENCE)
        self.assertIn(self.TOOLS, self._read("output-styles/atlas-orchestrator.md"))

    def test_injected_boot_text_has_no_em_dash(self):
        lines = self._read("hooks/session_boot_core.py").splitlines()
        bad = [l for l in lines if "\u2014" in l and ("atlas install is stale" in l or "lead_pid" in l or "open_lead_channel" in l)]
        self.assertEqual(bad, [])


class StringToolInputTest(unittest.TestCase):
    """L3: a non-dict tool_input is "no input", not an AttributeError fail-open fault."""

    def test_string_tool_input_behaves_like_empty_input(self):
        hooks_dir = os.path.dirname(__file__)
        base = {
            "hook_event_name": "PreToolUse",
            "tool_name": "Agent",
            "session_id": "s-str",
            "cwd": tempfile.mkdtemp(),
        }
        outs = []
        for tin in ("oops", [], None, {}):
            home = tempfile.mkdtemp()
            p = subprocess.run(
                [sys.executable, os.path.join(hooks_dir, "dispatch_tripwire.py")],
                input=json.dumps({**base, "tool_input": tin}),
                capture_output=True,
                text=True,
                env={**os.environ, "HOME": home, "CLAUDE_PROJECT_DIR": base["cwd"]},
            )
            self.assertEqual(p.returncode, 0)
            self.assertNotIn("fail-open", p.stderr, repr(tin))
            outs.append(p.stdout)
        self.assertEqual(len(set(outs)), 1, outs)


class WorktreeFlagTest(unittest.TestCase):
    """A dispatch with isolation="worktree" is recorded, so the completion gate
    can demand close-out without firing on worktrees the user created."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.env = dict(os.environ, ATLAS_DB=os.path.join(self.tmp, "atlas.db"))
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.init(conn)
        pid = atlas_db.register_project(conn, self.tmp)
        atlas_db.start_run(conn, pid, "sess-wt")
        atlas_db.mark_orchestrating(conn, "sess-wt")
        conn.close()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _flag(self):
        import atlas_db

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        try:
            return atlas_db.run_used_worktrees(conn, "sess-wt")
        finally:
            conn.close()

    def _dispatch(self, tinput):
        return run_hook(
            {
                "session_id": "sess-wt",
                "hook_event_name": "PostToolUse",
                "tool_name": "Agent",
                "tool_input": _named(tinput),
                "cwd": self.tmp,
            },
            self.env,
        )

    def test_flag_starts_off(self):
        self.assertFalse(self._flag())

    def test_isolated_dispatch_sets_the_flag(self):
        r = self._dispatch(
            {"subagent_type": "atlas:implementer", "isolation": "worktree"}
        )
        self.assertEqual(r.returncode, 0)
        self.assertTrue(self._flag())

    def test_plain_dispatch_leaves_the_flag_off(self):
        """No isolation -> no tree to clean up -> the gate must stay quiet."""
        r = self._dispatch({"subagent_type": "atlas:implementer"})
        self.assertEqual(r.returncode, 0)
        self.assertFalse(self._flag())

    def test_other_isolation_value_leaves_the_flag_off(self):
        r = self._dispatch({"subagent_type": "atlas:explorer", "isolation": "remote"})
        self.assertEqual(r.returncode, 0)
        self.assertFalse(self._flag())

    def test_non_atlas_agent_with_worktree_still_counts(self):
        """The tree exists regardless of which agent type asked for it."""
        r = self._dispatch(
            {"subagent_type": "general-purpose", "isolation": "worktree"}
        )
        self.assertEqual(r.returncode, 0)
        self.assertTrue(self._flag())


class SubagentDenyTierSkipTest(unittest.TestCase):
    """The PreToolUse deny tier must never fire inside a dispatched subagent:
    it polices the ORCHESTRATOR's own inline drift, and a subagent's payload
    can carry the PARENT session_id (which IS flagged orchestrating), so the
    tier is skipped by transcript_path (_in_subagent), not by session flag."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.env = dict(os.environ, ATLAS_DB=os.path.join(self.tmp, "atlas.db"))
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.init(conn)
        pid = atlas_db.register_project(conn, "/repo/x")
        atlas_db.start_run(conn, pid, "sess-1")
        atlas_db.mark_orchestrating(conn, "sess-1")
        conn.close()
        self.sub_transcript = os.path.join(
            self.tmp, "proj", "sess-1", "subagents", "agent-abc123.jsonl"
        )
        self.main_transcript = os.path.join(self.tmp, "proj", "sess-1.jsonl")

    def _payload(self, tool, tinput, transcript):
        return {
            "session_id": "sess-1",
            "hook_event_name": "PreToolUse",
            "tool_name": tool,
            "transcript_path": transcript,
            "tool_input": tinput,
        }

    def _decision(self, stdout):
        if not stdout.strip():
            return None
        return json.loads(stdout)["hookSpecificOutput"].get("permissionDecision")

    def test_edit_from_subagent_with_parent_session_id_is_not_denied(self):
        r = run_hook(
            self._payload("Edit", {"file_path": "src/app.ts"}, self.sub_transcript),
            self.env,
        )
        self.assertEqual(r.returncode, 0)
        self.assertIsNone(self._decision(r.stdout))

    def test_edit_from_subagent_carrying_agent_id_and_parent_transcript_is_not_denied(
        self,
    ):
        # Claude Code 2.1.296 fires subagent hooks with agent_id and the parent's
        # transcript_path; the path alone made atlas:implementer read as the lead.
        payload = self._payload(
            "Write", {"file_path": "src/app.ts"}, self.main_transcript
        )
        payload["agent_id"] = "a7bb2a9dc1db9efad"
        payload["agent_type"] = "atlas:implementer"
        r = run_hook(payload, self.env)
        self.assertEqual(r.returncode, 0)
        self.assertIsNone(self._decision(r.stdout))

    def test_same_edit_from_the_main_transcript_is_still_denied(self):
        r = run_hook(
            self._payload("Edit", {"file_path": "src/app.ts"}, self.main_transcript),
            self.env,
        )
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self._decision(r.stdout), "deny")
        self.assertIn("target code is edited by a dispatched agent", r.stdout)

    def test_inline_op_threshold_is_also_skipped_inside_a_subagent(self):
        last = None
        for _ in range(5):
            last = run_hook(
                self._payload("Read", {"file_path": "a.py"}, self.sub_transcript),
                self.env,
            )
        assert last is not None  # range(5) always runs at least once
        self.assertEqual(last.returncode, 0)
        self.assertIsNone(self._decision(last.stdout))


class VerifierVerdictBracketTest(unittest.TestCase):
    """A verifier that returns prose and writes no findings.json row is the
    documented cause of the re-dispatch loop: the completion gate reads the
    file, not the chat. The tripwire brackets each verifier dispatch (count
    before on PreToolUse, count after on PostToolUse) and names the one-command
    fix instead of letting Stop discover the gap."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = os.path.join(self.tmp, "repo")
        os.makedirs(os.path.join(self.root, "docs"))
        os.makedirs(os.path.join(self.root, ".atlas", ".run"))
        self.env = dict(os.environ, ATLAS_DB=os.path.join(self.tmp, "atlas.db"))
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.init(conn)
        pid = atlas_db.register_project(conn, self.root)
        atlas_db.start_run(conn, pid, "sess-v")
        atlas_db.mark_orchestrating(conn, "sess-v")
        conn.close()

    def _findings_path(self):
        return os.path.join(self.root, ".atlas", ".run", "findings.json")

    def _write_findings(self, entries):
        with open(self._findings_path(), "w") as fh:
            json.dump(entries, fh)

    def _payload(self, event, session="sess-v", agent="atlas:verifier"):
        return {
            "session_id": session,
            "hook_event_name": event,
            "tool_name": "Agent",
            "cwd": self.root,
            "tool_input": _named(
                {
                    "subagent_type": agent,
                    "prompt": 'ToolSearch("select:mcp__lean-ctx__ctx_read")',
                }
            ),
        }

    def test_verifier_without_a_findings_write_is_flagged(self):
        self._write_findings([{"id": "S1", "status": "open"}])
        run_hook(self._payload("PreToolUse"), self.env)
        post = run_hook(self._payload("PostToolUse"), self.env)
        self.assertIn("verifier verdict not in findings.json", post.stdout)
        self.assertIn("atlas_finding.py", post.stdout)
        self.assertIn("do not re-dispatch", post.stdout)
        text = json.loads(post.stdout)["hookSpecificOutput"]["additionalContext"]
        import shlex

        cmd = shlex.split(next(l for l in text.splitlines() if "atlas_finding.py" in l))
        self.assertIn("--title", cmd)  # required: rc 2 without it
        self.assertEqual(cmd[cmd.index("--status") + 1], "verified")  # one literal status, no a|b|c pipe

    def test_hint_names_an_existing_absolute_script_path(self):
        """$CLAUDE_PLUGIN_ROOT is expanded only by the hook runner, never in a
        model-run shell, so the hint must carry the resolved absolute path."""
        self.env["CLAUDE_PLUGIN_ROOT"] = ""
        self._write_findings([{"id": "S1", "status": "open"}])
        run_hook(self._payload("PreToolUse"), self.env)
        post = run_hook(self._payload("PostToolUse"), self.env)
        text = json.loads(post.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertNotIn("CLAUDE_PLUGIN_ROOT", text)
        script = os.path.realpath(
            os.path.join(os.path.dirname(__file__), "..", "scripts", "atlas_finding.py")
        )
        self.assertTrue(os.path.isabs(script) and os.path.exists(script), script)
        self.assertIn(f'python3 "{script}"', text)

    def test_an_omp_seat_that_has_only_started_is_not_flagged(self):
        """omp's task result is the start of the seat, so no verdict can be there; an ended seat still is judged."""
        env = {**self.env, "ATLAS_HARNESS": "omp"}
        for text, flagged in (("Spawned agent `V` (job `V`).", False), ("STATUS: DONE", True)):
            self._write_findings([{"id": "S1", "status": "open"}])
            run_hook(self._payload("PreToolUse"), env)
            post = run_hook({**self._payload("PostToolUse"), "tool_response": text}, env)
            self.assertEqual("verifier verdict not in findings.json" in post.stdout, flagged, text)

    def test_verifier_that_wrote_its_verdict_is_silent(self):
        self._write_findings([{"id": "S1", "status": "open"}])
        run_hook(self._payload("PreToolUse"), self.env)
        self._write_findings(
            [{"id": "S1", "status": "open"}, {"id": "S2", "status": "verified"}]
        )
        post = run_hook(self._payload("PostToolUse"), self.env)
        self.assertNotIn("verifier verdict not in findings.json", post.stdout)

    def test_non_verifier_dispatch_is_not_bracketed(self):
        self._write_findings([])
        run_hook(self._payload("PreToolUse", agent="atlas:implementer"), self.env)
        post = run_hook(
            self._payload("PostToolUse", agent="atlas:implementer"), self.env
        )
        self.assertNotIn("verifier verdict not in findings.json", post.stdout)

    def test_no_baseline_stays_silent(self):
        """A PostToolUse with no matching PreToolUse baseline cannot judge, so
        it says nothing rather than warning on a guess."""
        self._write_findings([])
        post = run_hook(self._payload("PostToolUse"), self.env)
        self.assertNotIn("verifier verdict not in findings.json", post.stdout)

    def test_baseline_from_another_session_is_ignored(self):
        self._write_findings([])
        run_hook(self._payload("PreToolUse", session="other"), self.env)
        post = run_hook(self._payload("PostToolUse"), self.env)
        self.assertNotIn("verifier verdict not in findings.json", post.stdout)

    def test_dispatch_still_reaches_the_observability_db(self):
        """The flag must not swallow dispatch logging -- condition (g) depends on it."""
        import atlas_db

        self._write_findings([])
        run_hook(self._payload("PreToolUse"), self.env)
        run_hook(self._payload("PostToolUse"), self.env)
        conn = atlas_db.connect(self.env["ATLAS_DB"])
        rid = atlas_db.current_run_id(conn, "sess-v")
        rows = conn.execute(
            "SELECT COUNT(*) FROM dispatches WHERE run_id=?", (rid,)
        ).fetchone()[0]
        conn.close()
        self.assertGreaterEqual(rows, 1)


class NestedSubagentDenyTest(unittest.TestCase):
    """A subagent must never dispatch another subagent. Nesting hides the work
    from the orchestrator that owns the task: the nested dispatch is uncounted,
    its verdict never reaches findings.json, its context is unreachable."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.env = dict(os.environ, ATLAS_DB=os.path.join(self.tmp, "atlas.db"))
        self.sub_transcript = os.path.join(
            self.tmp, "proj", "sess-1", "subagents", "agent-abc123.jsonl"
        )
        self.main_transcript = os.path.join(self.tmp, "proj", "sess-1.jsonl")

    def _payload(self, transcript, tool="Agent", event="PreToolUse"):
        return {
            # A subagent's session_id is its own agent id and has no run row --
            # which is exactly why the deny cannot depend on the DB.
            "session_id": "agent-abc123",
            "hook_event_name": event,
            "tool_name": tool,
            "transcript_path": transcript,
            "tool_input": _named(
                {
                    "subagent_type": "atlas:explorer",
                    "prompt": 'ToolSearch("select:mcp__lean-ctx__ctx_read")',
                }
            ),
        }

    def _decision(self, stdout):
        if not stdout.strip():
            return None
        return json.loads(stdout)["hookSpecificOutput"].get("permissionDecision")

    def test_agent_dispatch_from_a_subagent_is_denied(self):
        r = run_hook(self._payload(self.sub_transcript), self.env)
        self.assertEqual(self._decision(r.stdout), "deny")
        self.assertIn("never dispatch another subagent", r.stdout)

    def test_task_dispatch_from_a_subagent_is_denied(self):
        r = run_hook(self._payload(self.sub_transcript, tool="Task"), self.env)
        self.assertEqual(self._decision(r.stdout), "deny")

    def test_the_orchestrator_is_never_denied_for_nesting(self):
        r = run_hook(self._payload(self.main_transcript), self.env)
        self.assertNotIn("never dispatch another subagent", r.stdout)

    def test_deny_survives_the_drift_kill_switch(self):
        """ATLAS_TRIPWIRE=off silences inline-drift coaching, a matter of taste.
        Nesting is a structural invariant and is not opt-out."""
        env = dict(self.env, ATLAS_TRIPWIRE="off")
        r = run_hook(self._payload(self.sub_transcript), env)
        self.assertEqual(self._decision(r.stdout), "deny")

    def test_non_dispatch_tools_in_a_subagent_are_untouched(self):
        r = run_hook(
            self._payload(self.sub_transcript, tool="Read"),
            self.env,
        )
        self.assertNotIn("never dispatch another subagent", r.stdout)

    def test_no_db_is_required_for_the_deny(self):
        """The whole point of placing this before the DB import: a subagent has
        no run row, so any DB-gated path would return early and never deny."""
        env = dict(self.env, ATLAS_DB="/nonexistent/dir/atlas.db")
        r = run_hook(self._payload(self.sub_transcript), env)
        self.assertEqual(self._decision(r.stdout), "deny")

    def test_windows_style_transcript_path_is_recognized(self):
        win = r"C:\Users\x\.claude\projects\p\sess\subagents\agent-abc.jsonl"
        r = run_hook(self._payload(win), self.env)
        self.assertEqual(self._decision(r.stdout), "deny")


class NativeToolPolicyTest(unittest.TestCase):
    """docs/ projects: native Grep/Glob are denied ONLY when lean-ctx is
    plausibly reachable -- binary on PATH AND a lean-ctx MCP server configured
    for the project (.mcp.json / Claude settings). Otherwise the deny downgrades
    to the one-time allow-nudge, so no session is stranded without search.
    HOME is faked per test so the host's real ~/.claude.json can never flip an
    expectation; deny does not consume a nudge marker, nudge does."""

    def setUp(self):
        import dispatch_tripwire_core as dispatch_tripwire

        self.dt = dispatch_tripwire
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "docs").mkdir()
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)

    def call(self, tool, *, available=True, **extra):
        payload = dict(
            hook_event_name="PreToolUse",
            tool_name=tool,
            session_id="native-policy",
            cwd=str(self.root),
            **extra,
        )
        output = io.StringIO()
        with (
            patch.object(
                self.dt.shutil,
                "which",
                return_value="/bin/lean-ctx" if available else None,
            ),
            patch.dict(os.environ, {"HOME": str(self.home)}),
            contextlib.redirect_stdout(output),
        ):
            handled, nudge = self.dt._native_tool_policy(payload)
            # main() prints the nudge only when no later deny tier fires.
            self.dt._emit_nudge(nudge)
        return handled, output.getvalue()

    def _mcp_json(self, key="lean-ctx", command="lean-ctx"):
        (self.root / ".mcp.json").write_text(
            json.dumps({"mcpServers": {key: {"command": command}}}), encoding="utf-8"
        )

    def _deny_output(self, tool, **extra):
        _, output = self.call(tool, **extra)
        return json.loads(output)["hookSpecificOutput"]

    def _contract(self, mutate):
        spec = json.loads(Path(self.dt.NATIVE_TOOLS_PATH).read_text())
        mutate(spec)
        path = self.root / "native-tools.json"
        path.write_text(json.dumps(spec))
        return patch.object(sys.modules["tripwire_shell_policy"], "NATIVE_TOOLS_PATH", str(path))

    def test_contract_drives_replacement_and_mode(self):
        """contracts/native-tools.json is the single source: renaming the
        replacement or downgrading the mode changes the hook's behavior."""
        self._mcp_json()

        def rename(spec):
            spec["kinds"]["search"]["replacements"][0]["tool"] = "ctx_find"

        with self._contract(rename):
            reason = self._deny_output("Grep")["permissionDecisionReason"]
        self.assertIn('ToolSearch("select:mcp__lean-ctx__ctx_find")', reason)

        def soften(spec):
            spec["kinds"]["search"]["mode"] = "nudge"

        with self._contract(soften):
            handled, output = self.call("Grep")
        self.assertFalse(handled)
        self.assertNotIn('"deny"', output)

    def test_grep_glob_deny_names_the_escape_hatch(self):
        self._mcp_json()
        for tool in ("Grep", "Glob"):
            reason = self._deny_output(tool)["permissionDecisionReason"]
            self.assertIn("ATLAS_TRIPWIRE_HARD=off", reason, tool)

    def test_unreadable_contract_allows_silently(self):
        self._mcp_json()
        with patch.object(sys.modules["tripwire_shell_policy"], "NATIVE_TOOLS_PATH", str(self.root / "absent.json")):
            self.assertEqual(self.call("Grep"), (False, ""))

    def test_native_search_outside_project_root_is_allowed(self):
        """lean-ctx rejects out-of-root paths ('path escapes project root',
        finding 9651): native Grep/Glob must pass for e.g. a worktree."""
        self._mcp_json()
        outside = str(self.root.parent / "worktrees" / "ws" / "src")
        for tool in ("Grep", "Glob"):
            self.assertEqual(self.call(tool, tool_input={"path": outside}), (False, ""))
            inside = self.call(tool, tool_input={"path": str(self.root / "src")})
            self.assertTrue(inside[0])  # in-root still denied

    def test_native_policy_env_unset_or_on_still_denies_native_grep(self):
        # Claude Code never sets ATLAS_NATIVE_POLICY: the deny must be unchanged.
        self._mcp_json()
        with patch.dict(os.environ):
            os.environ.pop("ATLAS_NATIVE_POLICY", None)
            self.assertEqual(self._deny_output("Grep")["permissionDecision"], "deny")
        with patch.dict(os.environ, {"ATLAS_NATIVE_POLICY": "on"}):
            self.assertEqual(self._deny_output("Grep")["permissionDecision"], "deny")

    def test_native_policy_off_skips_only_the_native_text(self):
        # The omp bridge sets ATLAS_NATIVE_POLICY=off because omp/index.ts already
        # produces the native-tool text: no deny, no nudge, and the caller falls
        # through to the inline-op tiers (handled=False).
        self._mcp_json()
        for value in ("off", "OFF"):
            with patch.dict(os.environ, {"ATLAS_NATIVE_POLICY": value}):
                self.assertEqual(self.call("Grep"), (False, ""))
                self.assertEqual(self.call("Read"), (False, ""))

    def test_native_search_denied_when_mcp_configured_even_for_subagents(self):
        self._mcp_json()
        for tool, replacement in (("Grep", "ctx_search"), ("Glob", "ctx_glob")):
            result = self._deny_output(
                tool, transcript_path="/session/subagents/agent-x.jsonl"
            )
            self.assertEqual(result["permissionDecision"], "deny")
            reason = result["permissionDecisionReason"]
            self.assertIn(replacement, reason)
            # the deny names the subagent load step, not just the tool
            self.assertIn(f'ToolSearch("select:mcp__lean-ctx__{replacement}")', reason)

    def test_deny_fires_from_each_config_source(self):
        # (1) project .mcp.json
        self._mcp_json()
        self.assertEqual(self._deny_output("Grep")["permissionDecision"], "deny")
        (self.root / ".mcp.json").unlink()
        claude_dir = self.root / ".claude"
        claude_dir.mkdir()
        # (2a) project .claude/settings.json mcpServers
        (claude_dir / "settings.json").write_text(
            json.dumps({"mcpServers": {"lean-ctx": {"command": "lean-ctx"}}})
        )
        self.assertEqual(self._deny_output("Grep")["permissionDecision"], "deny")
        (claude_dir / "settings.json").unlink()
        # (2b) project .claude/settings.local.json enabledMcpjsonServers approving a server .mcp.json
        # defines (an enabled name with no definition cannot load, so it no longer denies on its own:
        # test_native_policy_and_toolkit_gate_share_the_loadable_check)
        self._mcp_json()
        (claude_dir / "settings.local.json").write_text(
            json.dumps({"enabledMcpjsonServers": ["lean-ctx"]})
        )
        self.assertEqual(self._deny_output("Grep")["permissionDecision"], "deny")
        (claude_dir / "settings.local.json").unlink()
        (self.root / ".mcp.json").unlink()
        # (3a) ~/.claude.json top-level mcpServers (underscore key variant)
        (self.home / ".claude.json").write_text(
            json.dumps({"mcpServers": {"lean_ctx": {"command": "lean-ctx"}}})
        )
        result = self._deny_output("Grep")
        self.assertEqual(result["permissionDecision"], "deny")
        self.assertIn("mcp__lean_ctx__ctx_search", result["permissionDecisionReason"])
        # (3b) ~/.claude.json projects[<root>].mcpServers
        (self.home / ".claude.json").write_text(
            json.dumps(
                {
                    "projects": {
                        str(self.root): {
                            "mcpServers": {"lean-ctx": {"command": "lean-ctx"}}
                        }
                    }
                }
            )
        )
        self.assertEqual(self._deny_output("Grep")["permissionDecision"], "deny")
        (self.home / ".claude.json").unlink()
        # (4) ~/.claude/settings.json mcpServers
        home_claude = self.home / ".claude"
        home_claude.mkdir()
        (home_claude / "settings.json").write_text(
            json.dumps({"mcpServers": {"lean-ctx": {"command": "lean-ctx"}}})
        )
        self.assertEqual(self._deny_output("Grep")["permissionDecision"], "deny")

    def test_search_nudged_when_mcp_unconfigured_then_silent(self):
        for tool, replacement in (("Grep", "ctx_search"), ("Glob", "ctx_glob")):
            handled, output = self.call(tool)  # binary present, nothing configured
            self.assertEqual(handled, False)  # allowed: legacy tiers still run
            result = json.loads(output)["hookSpecificOutput"]
            self.assertNotIn("permissionDecision", result)
            self.assertIn(replacement, result["additionalContext"])
            self.assertIn("not configured", result["additionalContext"])
            self.assertEqual(self.call(tool), (False, ""))  # one-time marker

    def test_search_nudged_when_binary_missing(self):
        self._mcp_json()
        for tool, replacement in (("Grep", "ctx_search"), ("Glob", "ctx_glob")):
            handled, output = self.call(tool, available=False)
            self.assertEqual(handled, False)
            result = json.loads(output)["hookSpecificOutput"]
            self.assertNotIn("permissionDecision", result)
            self.assertIn(replacement, result["additionalContext"])

    def test_hard_off_stays_silent_even_when_configured(self):
        self._mcp_json()
        for tool in ("Grep", "Glob"):
            with patch.dict(os.environ, {"ATLAS_TRIPWIRE_HARD": "off"}):
                self.assertEqual(self.call(tool), (False, ""))

    def test_unreadable_config_fails_open_to_nudge(self):
        (self.root / ".mcp.json").write_text("{not json", encoding="utf-8")
        handled, output = self.call("Grep")
        self.assertEqual(handled, False)
        result = json.loads(output)["hookSpecificOutput"]
        self.assertNotIn("permissionDecision", result)
        self.assertIn("ctx_search", result["additionalContext"])

    def test_outside_docs_projects_is_silent(self):
        (self.root / "docs").rmdir()
        for tool in ("Grep", "Glob", "Read", "Bash"):
            self.assertEqual(self.call(tool), (False, ""))

    def test_read_and_bash_nudge_once_independently_with_hard_off(self):
        self._mcp_json()
        with patch.dict(os.environ, {"ATLAS_TRIPWIRE_HARD": "off"}):
            for tool, replacement in (("Read", "ctx_read"), ("Bash", "ctx_shell")):
                _, output = self.call(tool)
                result = json.loads(output)["hookSpecificOutput"]
                self.assertNotIn("permissionDecision", result)
                self.assertIn(replacement, result["additionalContext"])
                self.assertEqual(self.call(tool), (False, ""))

    def test_internal_policy_error_is_silent_and_allowed(self):
        with patch.object(
            self.dt, "find_root", side_effect=RuntimeError("bad filesystem")
        ):
            self.assertEqual(self.call("Grep"), (False, ""))


class ExplorationShellDenyTest(unittest.TestCase):
    """Bash that only reads/inspects is DENIED toward ctx_* when lean-ctx is
    plausibly reachable (binary on PATH AND an MCP server configured; a Claude
    PreToolUse hook cannot see the callable tool set). Everything else keeps the
    one-time nudge. The verdict cases are shared with omp/contracts.test.ts via
    contracts/native-tools.json explorationShell.cases."""

    def setUp(self):
        import dispatch_tripwire_core as dispatch_tripwire

        self.dt = dispatch_tripwire
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "docs").mkdir()
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.cases = json.loads(Path(self.dt.NATIVE_TOOLS_PATH).read_text())[
            "explorationShell"
        ]["cases"]

    def call(self, command, *, available=True, configured=True, session="explore"):
        if configured:
            (self.root / ".mcp.json").write_text(
                json.dumps({"mcpServers": {"lean-ctx": {"command": "lean-ctx"}}}),
                encoding="utf-8",
            )
        payload = {
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "session_id": session,
            "cwd": str(self.root),
            "tool_input": {"command": command},
        }
        output = io.StringIO()
        with (
            patch.object(
                self.dt.shutil,
                "which",
                return_value="/bin/lean-ctx" if available else None,
            ),
            patch.dict(os.environ, {"HOME": str(self.home)}),
            contextlib.redirect_stdout(output),
        ):
            handled, nudge = self.dt._native_tool_policy(payload)
            self.dt._emit_nudge(nudge)
        return handled, output.getvalue()

    def test_shared_cases_classify_identically_to_omp(self):
        self.assertGreaterEqual(len(self.cases["deny"]), 12)
        self.assertGreaterEqual(len(self.cases["allow"]), 12)
        for command in self.cases["deny"]:
            self.assertTrue(self.dt._is_exploration_shell(command), command)
        for command in self.cases["allow"]:
            self.assertFalse(self.dt._is_exploration_shell(command), command)

    def test_exploration_denied_naming_ctx_tool_and_toolsearch_load_step(self):
        expected = {
            "cat README.md": "ctx_read",
            "head -5 a": "ctx_read",
            "tail -3 a": "ctx_read",
            "grep -rn x .": "ctx_search",
            "rg x": "ctx_search",
            "ag x": "ctx_search",
            "ls -la": "ctx_tree",
            "tree -L 2": "ctx_tree",
            "find . -name '*.py'": "ctx_glob",
            "fd x": "ctx_glob",
            "wc -l a": "ctx_shell",
            "stat a": "ctx_shell",
            "sed -n 1p a": "ctx_shell",
            "cat a | grep b | wc -l": "ctx_shell",
            "cd src && cat a": "ctx_read",
        }
        for command, tool in expected.items():
            handled, output = self.call(command, session=command)
            self.assertTrue(handled, command)
            result = json.loads(output)["hookSpecificOutput"]
            self.assertEqual(result["permissionDecision"], "deny", command)
            reason = result["permissionDecisionReason"]
            self.assertIn(tool, reason, command)
            self.assertIn(
                f'ToolSearch("select:mcp__lean-ctx__{tool}")', reason, command
            )

    def test_every_shared_deny_case_is_denied_end_to_end(self):
        for command in self.cases["deny"]:
            handled, output = self.call(command, session=command)
            self.assertTrue(handled, command)
            self.assertEqual(
                json.loads(output)["hookSpecificOutput"]["permissionDecision"],
                "deny",
                command,
            )

    def test_every_shared_allow_case_is_allowed_with_at_most_a_nudge(self):
        for command in self.cases["allow"]:
            handled, output = self.call(command, session=command)
            self.assertFalse(handled, command)
            if output:
                self.assertNotIn(
                    "permissionDecision",
                    json.loads(output)["hookSpecificOutput"],
                    command,
                )

    def test_not_plausibly_reachable_keeps_the_nudge(self):
        for available, configured in ((False, True), (True, False)):
            handled, output = self.call(
                "cat README.md", available=available, configured=configured
            )
            self.assertFalse(handled)
            self.assertNotIn("permissionDecision", output)
            (self.root / ".mcp.json").unlink(missing_ok=True)
            shutil.rmtree(self.root / ".atlas", ignore_errors=True)

    def test_hard_off_and_outside_docs_projects_allow_silently(self):
        with patch.dict(os.environ, {"ATLAS_TRIPWIRE_HARD": "off"}):
            handled, output = self.call("cat README.md")
        self.assertFalse(handled)
        self.assertNotIn("permissionDecision", output)
        (self.root / "docs").rmdir()
        self.assertEqual(self.call("cat README.md", session="other"), (False, ""))

    def test_contract_without_exploration_section_fails_open(self):
        spec = json.loads(Path(self.dt.NATIVE_TOOLS_PATH).read_text())
        del spec["explorationShell"]
        path = self.root / "native-tools.json"
        path.write_text(json.dumps(spec))
        with patch.object(sys.modules["tripwire_shell_policy"], "NATIVE_TOOLS_PATH", str(path)):
            self.assertFalse(self.dt._is_exploration_shell("cat README.md"))
            handled, output = self.call("cat README.md")
        self.assertFalse(handled)
        self.assertNotIn("permissionDecision", output)
        path.write_text(
            json.dumps({**spec, "explorationShell": {"commands": "cat", "cases": {}}})
        )
        with patch.object(sys.modules["tripwire_shell_policy"], "NATIVE_TOOLS_PATH", str(path)):
            self.assertFalse(self.dt._is_exploration_shell("cat README.md"))

    def test_missing_command_or_non_string_command_is_not_exploration(self):
        for command in ("", "   ", None, 7, "cd /tmp"):
            self.assertFalse(self.dt._is_exploration_shell(command), command)


class ColonyDenyTest(unittest.TestCase):
    """Colony dispatch guards: named dispatches and frontmatter model tiers.

    An atlas:* dispatch the tripwire accepts carries a sibling `name` and no
    per-call `model` that drifts the agent definition's frontmatter tier. Both
    guards share the toolkit/spec gating (armed orchestration, atlas:* only)
    and the ATLAS_TRIPWIRE_HARD kill switch; a definition file that cannot be
    read fails open."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.env = dict(os.environ, ATLAS_DB=os.path.join(self.tmp, "atlas.db"))
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.init(conn)
        pid = atlas_db.register_project(conn, "/repo/x")
        atlas_db.start_run(conn, pid, "sess-1")
        atlas_db.mark_orchestrating(conn, "sess-1")
        conn.close()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # Clears every pre-existing guard, so a deny here can only come from the
    # colony guards under test.
    SPEC = TOOLS_BLOCK + SPEC_BLOCK

    def _pre(self, tinput):
        _fake_lean_ctx(self.env, self.tmp)
        return run_hook(
            {
                "session_id": "sess-1",
                "cwd": self.tmp,
                "hook_event_name": "PreToolUse",
                "tool_name": "Agent",
                "tool_input": tinput,
            },
            self.env,
        )

    def _dispatch(self, name="auth-slice", model=None, agent="atlas:implementer"):
        # implementer.md pins model: sonnet, so opus is a real mismatch.
        tinput = {"subagent_type": agent, "prompt": self.SPEC}
        if name is not None:
            tinput["name"] = name
        if model is not None:
            tinput["model"] = model
        return self._pre(tinput)

    def test_model_override_differs_from_definition_is_denied(self):
        r = self._dispatch(model="opus")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(
            json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"], "deny"
        )
        self.assertIn("model: sonnet", r.stdout)
        self.assertIn("Drop the `model` param", r.stdout)

    def test_matching_model_is_allowed(self):
        r = self._dispatch(model="sonnet")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "")

    def test_omp_expanded_alias_is_allowed_but_other_family_denied(self):
        self.assertEqual(
            self._dispatch(model="anthropic/claude-sonnet-5:high").stdout.strip(), ""
        )
        self.assertIn("deny", self._dispatch(model="anthropic/claude-opus-5-5").stdout)

    def test_case_insensitive_model_match_is_allowed(self):
        r = self._dispatch(model="Sonnet")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "")

    def test_absent_model_is_allowed(self):
        r = self._dispatch(model=None)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "")

    # C3: a model/effort arg passes only when it is in the role's tier_allow/effort_allow AND equals
    # what the resolver emits for the prompt's SCOPE line. Matrix (C2): audit/medium explorer=haiku,
    # audit/high explorer=sonnet, implement/high planner=sonnet (NOT opus), implement/medium implementer=sonnet.
    def _tier(self, agent, scope, **extra):
        tinput = {
            "subagent_type": agent,
            "name": "tier-slice",
            "prompt": (self.SPEC if scope is None else self.SPEC.replace("SCOPE: fix/medium\n", ""))
            + (f"\nSCOPE: {scope}\n" if scope else ""),
            **extra,
        }
        return self._pre(tinput)

    def _denied(self, r):
        out = r.stdout.strip()
        return bool(out) and json.loads(out).get("hookSpecificOutput", {}).get("permissionDecision") == "deny"

    def test_tier_model_matching_resolver_is_accepted(self):
        self.assertFalse(self._denied(self._tier("atlas:explorer", "audit/medium", model="haiku")))
        self.assertFalse(self._denied(self._tier("atlas:explorer", "audit/high", model="sonnet")))

    def test_two_seats_of_one_role_accept_each_seats_model(self):
        # db-audit/medium: a haiku inventory seat and a sonnet privilege seat, both atlas:db-prober.
        self.assertFalse(self._denied(self._tier("atlas:db-prober", "db-audit/medium", model="haiku")))
        self.assertFalse(self._denied(self._tier("atlas:db-prober", "db-audit/medium", model="sonnet")))
        # opus is in tier_allow but is no seat's model in this cell
        self.assertTrue(self._denied(self._tier("atlas:db-prober", "db-audit/medium", model="opus")))

    def test_tier_model_must_equal_resolver_not_just_tier_allow(self):
        # opus is in implementer's tier_allow but the resolver says sonnet for implement/medium.
        # (explorer+haiku is the definition's own pin, a legacy accept, so it cannot be the deny case.)
        r = self._tier("atlas:implementer", "implement/medium", model="opus")
        self.assertTrue(self._denied(r))
        self.assertIn("tier_allow", r.stdout)
        self.assertIn("resolver", r.stdout)

    def test_tier_model_outside_tier_allow_keeps_existing_deny(self):
        r = self._tier("atlas:explorer", "audit/medium", model="opus")
        self.assertTrue(self._denied(r))
        self.assertIn("Drop the `model` param", r.stdout)

    def test_tier_opus_planner_denied_because_matrix_says_sonnet(self):
        self.assertTrue(self._denied(self._tier("atlas:planner", "implement/high", model="opus")))

    def test_tier_effort_matches_resolver(self):
        self.assertFalse(self._denied(self._tier("atlas:implementer", "implement/medium", effort="medium")))
        self.assertTrue(self._denied(self._tier("atlas:runner", "implement/medium", effort="high")))

    def _unnamed(self, env=None, **extra):
        os.makedirs(os.path.join(self.tmp, "docs"), exist_ok=True)  # project root
        env = dict(self.env if env is None else env)
        env.pop("CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS", None)
        _fake_lean_ctx(env, self.tmp)
        tinput = {"subagent_type": "atlas:explorer", "prompt": self.SPEC, **extra}
        return run_hook(
            {
                "session_id": "sess-1",
                "cwd": self.tmp,
                "hook_event_name": "PreToolUse",
                "tool_name": "Agent",
                "tool_input": tinput,
            },
            env,
        )

    def _updated(self, r):
        return json.loads(r.stdout)["hookSpecificOutput"]["updatedInput"]

    def test_missing_name_is_injected_not_denied(self):
        r = self._unnamed(description="Map band rows", name="")
        self.assertEqual(r.returncode, 0)
        spec = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(spec["hookEventName"], "PreToolUse")
        self.assertEqual(spec["permissionDecision"], "allow")
        self.assertEqual(spec["updatedInput"]["name"], "explorer-map-band-rows")
        self.assertEqual(spec["updatedInput"]["subagent_type"], "atlas:explorer")

    def test_injected_name_is_unique_per_session(self):
        names = [
            self._updated(self._unnamed(description="Map band rows"))["name"]
            for _ in range(3)
        ]
        self.assertEqual(
            names,
            [
                "explorer-map-band-rows",
                "explorer-map-band-rows-2",
                "explorer-map-band-rows-3",
            ],
        )

    def test_injected_name_is_capped_and_slugged(self):
        name = self._updated(
            self._unnamed(
                description="A very LONG description!! with $ymbols everywhere"
            )
        )["name"]
        self.assertLessEqual(len(name), 24)
        self.assertRegex(name, r"^explorer-[a-z0-9-]+$")

    def test_named_dispatch_passes_through_untouched(self):
        r = self._unnamed(name="auth-explorer", description="Map band rows")
        self.assertEqual(r.stdout.strip(), "")

    def test_autoname_off_denies_with_paste_block(self):
        r = self._unnamed(env=dict(self.env, ATLAS_AUTONAME="off"))
        self.assertEqual(self._dec(r), "deny")
        self.assertIn("SendMessage", r.stdout)
        self.assertIn("<role>-<slice>", r.stdout)
        self.assertNotIn("updatedInput", r.stdout)
        # pin the actionable truth: the hook will not name it (off), the `name` field is
        # tool_input.name, and unsetting ATLAS_AUTONAME restores the hook-side naming
        out = json.loads(r.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("ATLAS_AUTONAME=off is set, so this hook will not name it for you", out)
        self.assertIn("`name` field of the Agent tool input set (tool_input.name", out)
        self.assertIn("or unset ATLAS_AUTONAME (default on) and the hook names an unnamed dispatch itself", out)

    def test_teams_env_does_not_inject_name(self):
        r = run_hook(
            {
                "session_id": "sess-1",
                "cwd": self.tmp,
                "hook_event_name": "PreToolUse",
                "tool_name": "Agent",
                "tool_input": {"subagent_type": "atlas:explorer", "prompt": self.SPEC},
            },
            dict(self.env, CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS="1"),
        )
        self.assertNotIn("updatedInput", r.stdout)
        store = os.path.join(self.tmp, ".atlas", ".run", "autonames")
        self.assertFalse(
            os.path.isdir(store) and os.listdir(store)
        )  # demands/holds nothing

    def _age_inflight(self, secs):
        import glob

        for f in glob.glob(
            os.path.join(self.tmp, ".atlas", ".run", "autonames", "*[!k]")
        ):
            st = json.loads(open(f).read())
            for e in st["inflight"]:
                e[2] -= secs
            with open(f, "w") as fh:
                fh.write(json.dumps(st))

    def test_denied_call_does_not_burn_the_name(self):
        d = "Map band rows"
        self.assertEqual(
            self._updated(self._unnamed(description=d))["name"],
            "explorer-map-band-rows",
        )
        # a later PreToolUse hook (recall gate) denied it: no spawn, no reserve; hold lapses
        self._age_inflight(60)
        self.assertEqual(
            self._updated(self._unnamed(description=d))["name"],
            "explorer-map-band-rows",
        )

    def test_parallel_same_description_calls_get_distinct_names(self):
        d = "Map band rows"
        a = self._updated(self._unnamed(description=d))["name"]
        b = self._updated(self._unnamed(description=d))["name"]
        self.assertEqual([a, b], ["explorer-map-band-rows", "explorer-map-band-rows-2"])

    def test_spawn_reserves_name_via_subagent_start_and_post(self):
        d = "Map band rows"
        self._unnamed(description=d)
        run_hook(
            {
                "session_id": "sess-1",
                "cwd": self.tmp,
                "hook_event_name": "SubagentStart",
                "agent_id": "a1",
                "agent_type": "atlas:explorer",
            },
            self.env,
        )
        self._age_inflight(60)
        self.assertEqual(
            self._updated(self._unnamed(description=d))["name"],
            "explorer-map-band-rows-2",
        )
        run_hook(  # PostToolUse backstop reserves by the executed name
            {
                "session_id": "sess-1",
                "cwd": self.tmp,
                "hook_event_name": "PostToolUse",
                "tool_name": "Agent",
                "tool_input": {"name": "explorer-map-band-rows-2"},
            },
            self.env,
        )
        self._age_inflight(60)
        self.assertEqual(
            self._updated(self._unnamed(description=d))["name"],
            "explorer-map-band-rows-3",
        )

    def test_invalid_unnamed_dispatch_still_denies_without_injecting(self):
        r = self._unnamed(prompt=SPEC_BLOCK, description="Map band rows")  # no TOOLS
        self.assertEqual(self._dec(r), "deny")
        self.assertNotIn("updatedInput", r.stdout)

    def test_slug_drops_role_echo_and_label_and_cuts_at_word_boundary(self):
        a = self._updated(
            self._unnamed(description="explore-boardgroups: board todo grouping")
        )["name"]
        b = self._updated(self._unnamed(description="explore-bandcap: row cap"))["name"]
        self.assertEqual(a, "explorer-board-todo")
        self.assertEqual(b, "explorer-row-cap")
        self.assertNotIn("explore-", a)
        self.assertNotEqual(a[:12], b[:12])
        echo = self._updated(
            self._unnamed(description="explorer explore map band rows")
        )["name"]
        self.assertEqual(echo, "explorer-map-band-rows")

    def test_label_prefix_becomes_the_name(self):
        a = self._updated(self._unnamed(description="alpha-explorer: read alpha.py"))
        b = self._updated(
            self._unnamed(description="board-check: list open Atlas board items")
        )
        self.assertEqual(a["name"], "alpha-explorer")
        self.assertEqual(b["name"], "board-check")

    def test_label_name_repeat_gets_suffix(self):
        d = "alpha-explorer: read alpha.py"
        self._updated(self._unnamed(description=d))
        self.assertEqual(
            self._updated(self._unnamed(description=d))["name"], "alpha-explorer-2"
        )

    def test_unusable_label_keeps_role_plus_words(self):
        none = self._updated(self._unnamed(description="Map band rows"))["name"]
        spaced = self._updated(
            self._unnamed(description="two words: scan cache dirs")
        )["name"]
        long = self._updated(
            self._unnamed(description="a-label-that-is-way-too-long-here: map rows")
        )["name"]
        self.assertEqual(none, "explorer-map-band-rows")
        self.assertEqual(spaced, "explorer-scan-cache-dirs")
        self.assertEqual(long, "explorer-map-rows")

    def _no_report(self, **extra):
        return self._unnamed(
            prompt="\n".join(
                ln for ln in self.SPEC.splitlines() if not ln.startswith("REPORT:")
            ),
            **extra,
        )

    def test_missing_report_is_injected_for_every_call_of_a_batch(self):
        for expected in ("explorer-map-band-rows", "explorer-map-band-rows-2"):
            upd = self._updated(self._no_report(description="Map band rows"))
            self.assertEqual(upd["name"], expected)
            self.assertIn("\nREPORT: STATUS: DONE|PARTIAL|FAILED|BLOCKED as the first line", upd["prompt"])
            self.assertNotIn("end with STATUS", upd["prompt"])

    def test_missing_report_is_not_injected_when_autoname_off(self):
        r = self._no_report(env=dict(self.env, ATLAS_AUTONAME="off"), name="x-explorer")
        self.assertNotIn("as the first line", r.stdout)

    def test_injected_report_line_matches_gate_contract(self):
        import dispatch_tripwire_core as core
        import worker_report_gate_core as gate

        line = core.DEFAULT_REPORT_LINE
        self.assertIn("STATUS", line)
        self.assertLess(line.index("STATUS"), line.index("findings"))
        with open(os.path.join(
            os.path.dirname(os.path.abspath(gate.__file__)), "..", "contracts", "worker-protocol.json"
        )) as f:
            report = json.load(f)["report"]
        msg = (
            "STATUS: DONE\nSTEPS: 1/1\nFILES_CHANGED: a.py:3\n"
            "EVIDENCE:\n1. pytest -q -> 5 passed\n"
            "DELIVERABLE: a.py:3 fixed\nNEXT: none"
        )
        self.assertEqual(gate.check_report(msg, "atlas:explorer", None, report), [])

    def test_missing_name_is_denied_when_autoname_off(self):
        r = self._unnamed(env=dict(self.env, ATLAS_AUTONAME="off"), name="")
        self.assertEqual(self._dec(r), "deny")
        self.assertIn("SendMessage", r.stdout)
        self.assertIn("<role>-<slice>", r.stdout)

    def test_named_dispatch_is_allowed(self):
        r = self._dispatch(name="auth-implementer")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "")

    def test_non_atlas_agent_is_never_gated(self):
        # No name, a drifting model, no spec: a non-atlas agent opts out of
        # every colony guard.
        r = self._pre(
            {
                "subagent_type": "fork",
                "model": "opus",
                "prompt": "do the thing",
            }
        )
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "")

    def test_unreadable_definition_fails_open(self):
        # No such agent file -> the tier cannot be proven -> allow.
        r = self._dispatch(agent="atlas:not-an-atlas-agent", model="opus")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "")

    def test_hard_off_lifts_both_colony_denies(self):
        env = dict(self.env, ATLAS_TRIPWIRE_HARD="off")
        unnamed_override = {
            "subagent_type": "atlas:implementer",
            "prompt": self.SPEC,
            "name": "",
            "model": "opus",
        }
        unnamed = {
            "subagent_type": "atlas:implementer",
            "prompt": self.SPEC,
            "name": "",
        }
        for tinput in (unnamed_override, unnamed):
            p = run_hook(
                {
                    "session_id": "sess-1",
                    "hook_event_name": "PreToolUse",
                    "tool_name": "Agent",
                    "tool_input": tinput,
                },
                env,
            )
            self.assertEqual(p.returncode, 0)
            self.assertEqual(p.stdout.strip(), "")

    def test_agent_teams_env_lifts_name_requirement(self):
        # With agent teams enabled, naming a main-conversation dispatch makes
        # it a teammate (inherits the lead's effort, runs in the main cwd)
        # instead of a scoped subagent; the guard stands down so atlas workers
        # stay unnamed subagents and their definition tier applies.
        env = dict(self.env, CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS="1")
        p = run_hook(
            {
                "session_id": "sess-1",
                "hook_event_name": "PreToolUse",
                "tool_name": "Agent",
                "tool_input": {
                    "subagent_type": "atlas:implementer",
                    "prompt": self.SPEC,
                },
            },
            env,
        )
        self.assertEqual(p.returncode, 0)
        self.assertEqual(p.stdout.strip(), "")

    def test_teams_env_unset_or_not_1_still_names_unnamed(self):
        # Only the exact value "1" stands the injection down. The env is stripped
        # explicitly so a leaked host value cannot mask the behaviour.
        env = {
            k: v
            for k, v in self.env.items()
            if k != "CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS"
        }
        payload = {
            "session_id": "sess-1",
            "cwd": self.tmp,
            "hook_event_name": "PreToolUse",
            "tool_name": "Agent",
            "tool_input": {"subagent_type": "atlas:implementer", "prompt": self.SPEC},
        }
        for teams_env in (env, dict(env, CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS="0")):
            r = run_hook(payload, teams_env)
            self.assertEqual(r.returncode, 0)
            self.assertEqual(self._dec(r), "allow")
            self.assertTrue(self._updated(r)["name"].startswith("implementer"))

    def _dec(self, r):
        return json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"]

    def test_unnamed_atlas_deny_is_paste_ready_without_restart_advice(self):
        env = {
            k: v
            for k, v in self.env.items()
            if k != "CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS"
        }
        env["ATLAS_AUTONAME"] = "off"
        _fake_lean_ctx(env, self.tmp)
        r = run_hook(
            {
                "session_id": "sess-1",
                "cwd": self.tmp,
                "hook_event_name": "PreToolUse",
                "tool_name": "Agent",
                "tool_input": {"subagent_type": "atlas:explorer", "prompt": self.SPEC},
            },
            env,
        )
        self.assertEqual(self._dec(r), "deny")
        reason = json.loads(r.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("name: <role>-<slice>", reason)
        self.assertIn('Agent(subagent_type="atlas:explorer"', reason)
        self.assertIn("REPORT:", reason)
        self.assertIn("TOOLS:", reason)
        self.assertNotIn("restart", reason.lower())

    def test_teams_env_lets_unnamed_atlas_dispatch_through(self):
        # Naming under agent teams launches a teammate (docs), so the gate must not ask for it.
        env = dict(self.env, CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS="1")
        r = run_hook(
            {
                "session_id": "sess-1",
                "hook_event_name": "PreToolUse",
                "tool_name": "Agent",
                "tool_input": {"subagent_type": "atlas:explorer", "prompt": self.SPEC},
            },
            env,
        )
        self.assertEqual(r.stdout.strip(), "")

    def test_builtin_agents_are_denied_every_time_with_role_mapping(self):
        cases = (
            ("Explore", "atlas:explorer"),
            ("Plan", "atlas:planner"),
            ("general-purpose", "atlas:implementer"),
            ("", "atlas:implementer"),
        )
        for builtin, role in cases:
            for _ in range(2):  # no one-shot leniency: same answer every time
                r = self._pre({"subagent_type": builtin, "prompt": "look around"})
                self.assertEqual(self._dec(r), "deny", builtin)
                reason = json.loads(r.stdout)["hookSpecificOutput"][
                    "permissionDecisionReason"
                ]
                self.assertIn(f'Agent(subagent_type="{role}"', reason)
                self.assertEqual(reason.count("\n-> "), 1)

    def test_builtin_agent_opt_out_allows(self):
        env = dict(self.env, ATLAS_BUILTIN_AGENT_NUDGE="off")
        r = run_hook(
            {
                "session_id": "sess-1",
                "hook_event_name": "PreToolUse",
                "tool_name": "Agent",
                "tool_input": {"subagent_type": "Explore", "prompt": "look around"},
            },
            env,
        )
        self.assertEqual(r.stdout.strip(), "")

    def test_toolkit_deny_carries_paste_block(self):
        r = self._pre(
            {
                "subagent_type": "atlas:explorer",
                "name": "x-explorer",
                "prompt": "GOAL: x",
            }
        )
        reason = json.loads(r.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("TOOLS block", reason)
        self.assertIn('Agent(subagent_type="atlas:explorer"', reason)


class ColonyGuardUnitTest(unittest.TestCase):
    """Helper-level coverage for definition branches no shipped agent uses:
    `model: inherit` accepts any model, and an unreadable definition file
    fails open. Pure functions, no DB."""

    def setUp(self):
        self.hooks_dir = os.path.dirname(__file__)
        sys.path.insert(0, self.hooks_dir)
        sys.path.insert(0, os.path.join(self.hooks_dir, "..", "scripts"))
        import dispatch_tripwire_core as dispatch_tripwire

        self.dt = dispatch_tripwire

    def test_inherit_definition_accepts_any_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            agents = Path(tmp)
            (agents / "probe.md").write_text(
                "---\nname: probe\nmodel: inherit\n---\n\nbody\n", encoding="utf-8"
            )
            with patch.object(sys.modules["tripwire_agent_naming"], "AGENTS_DIR", agents):
                self.assertEqual(self.dt._frontmatter_model("probe"), "inherit")
                self.assertIsNone(
                    self.dt._model_override(
                        {"subagent_type": "atlas:probe", "model": "opus"}
                    )
                )

    def test_unreadable_definition_fails_open_in_the_helper(self):
        with patch.object(sys.modules["tripwire_agent_naming"], "AGENTS_DIR", Path("/nonexistent/atlas/agents")):
            self.assertIsNone(self.dt._frontmatter_model("probe"))
            self.assertIsNone(
                self.dt._model_override(
                    {"subagent_type": "atlas:probe", "model": "opus"}
                )
            )

    def test_tier_no_scope_line_denies_model_arg(self):
        # sonnet is in explorer's tier_allow but there is no SCOPE line to bind it to.
        self.assertIsNotNone(
            self.dt._model_override(
                {"subagent_type": "atlas:explorer", "model": "sonnet", "prompt": "no scope"}
            )
        )

    def test_tier_resolver_failure_leaves_only_legacy_accepts(self):
        tin = {"subagent_type": "atlas:explorer", "model": "sonnet",
               "prompt": "SCOPE: audit/high\n"}
        self.assertIsNone(self.dt._model_override(tin))  # resolver healthy: accepted
        with patch.object(sys.modules["tripwire_agent_naming"], "_scope_matrix", side_effect=ImportError("boom")):
            self.assertIsNotNone(self.dt._model_override(tin))
            # legacy accepts survive: exact pin (haiku)
            self.assertIsNone(self.dt._model_override({**tin, "model": "haiku"}))

    def test_guards_ignore_non_atlas_agents(self):
        self.assertIsNone(self.dt._name_missing({"subagent_type": "Explore"}))
        self.assertIsNone(
            self.dt._model_override({"subagent_type": "fork", "model": "opus"})
        )

    def test_name_missing_accepts_only_a_real_name(self):
        self.assertEqual(
            self.dt._name_missing({"subagent_type": "atlas:verifier"}),
            "atlas:verifier",
        )
        self.assertEqual(
            self.dt._name_missing({"subagent_type": "atlas:verifier", "name": "   "}),
            "atlas:verifier",
        )
        self.assertIsNone(
            self.dt._name_missing({"subagent_type": "atlas:verifier", "name": "auth-v"})
        )


class ToolkitGapOmpTest(unittest.TestCase):
    """ATLAS_TOOLKIT_LOAD=omp is set only by the omp hook bridge. omp has no ToolSearch (its tools are bash tool
    commands), so the load-step half of the requirement cannot be met there; the named-navigation-tool half stays.
    Unset, as in Claude Code, nothing changes."""

    def setUp(self):
        sys.path.insert(0, os.path.dirname(__file__))
        import dispatch_tripwire_core as dispatch_tripwire

        self.dt = dispatch_tripwire
        reach = patch.object(self.dt, "_lean_ctx_reachable", return_value=True)
        reach.start()
        self.addCleanup(reach.stop)
        env = {k: v for k, v in os.environ.items() if k != "ATLAS_TOOLKIT_LOAD"}
        patcher = patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    OMP_TOOLS = (
        "TOOLS: use lean-ctx via its bash tool commands (mcp__lean_ctx_ctx_search)"
    )

    def gap(self, prompt, agent="atlas:implementer"):
        return self.dt._toolkit_gap({"subagent_type": agent, "prompt": prompt})

    def test_claude_unset_still_requires_the_toolsearch_load_step(self):
        self.assertEqual(self.gap(self.OMP_TOOLS), "atlas:implementer")
        with patch.dict(os.environ, {"ATLAS_TOOLKIT_LOAD": "claude"}):
            self.assertEqual(self.gap(self.OMP_TOOLS), "atlas:implementer")
        self.assertIsNone(
            self.gap('TOOLS: ToolSearch("select:mcp__lean-ctx__ctx_read") and lean-ctx')
        )

    def test_tools_named_only_in_prose_or_a_decoy_sentence_do_not_count(self):
        decoy = (
            "fix it, ToolSearch for ctx_search and lean-ctx if you feel like it\nGOAL: x"
        )
        self.assertEqual(self.gap(decoy), "atlas:implementer")
        with patch.dict(os.environ, {"ATLAS_TOOLKIT_LOAD": "omp"}):
            self.assertEqual(
                self.gap("use lean-ctx via bash tool commands"), "atlas:implementer"
            )
            self.assertEqual(
                self.gap("TOOLS:\nGOAL: use lean-ctx"), "atlas:implementer"
            )
            self.assertIsNone(self.gap("TOOLS:\n  use lean-ctx\nGOAL: x"))

    def test_omp_mode_accepts_a_navigation_tool_without_toolsearch(self):
        with patch.dict(os.environ, {"ATLAS_TOOLKIT_LOAD": "omp"}):
            self.assertIsNone(self.gap(self.OMP_TOOLS))

    def test_omp_mode_still_denies_a_prompt_that_names_no_navigation_tool(self):
        with patch.dict(os.environ, {"ATLAS_TOOLKIT_LOAD": "omp"}):
            self.assertEqual(
                self.gap("implement the money module, read the files you need"),
                "atlas:implementer",
            )
            self.assertEqual(self.gap("", "atlas:verifier"), "atlas:verifier")

    def test_non_atlas_agents_are_exempt_in_both_modes(self):
        self.assertIsNone(self.gap("anything", "Explore"))
        with patch.dict(os.environ, {"ATLAS_TOOLKIT_LOAD": "omp"}):
            self.assertIsNone(self.gap("anything", "Explore"))

    def test_deny_text_is_claude_wording_unless_the_omp_bridge_asked_for_omp(self):
        claude = self.dt._toolkit_gap_reason("Task", "atlas:implementer")
        self.assertIn("ToolSearch", claude)
        self.assertIn("Without it atlas:implementer greps the tree.", claude)
        with patch.dict(os.environ, {"ATLAS_TOOLKIT_LOAD": "claude"}):
            self.assertEqual(
                self.dt._toolkit_gap_reason("Task", "atlas:implementer"), claude
            )

    # Captured by running the released 8.7.0 hook (a7ba0e8) end to end on a no-TOOLS atlas dispatch. The substring checks
    # above would still pass if the Claude wording drifted; this one pins every byte of what Claude Code users see.
    CLAUDE_870_DENY = (
        "DENY - this Task dispatch is missing the code-nav TOOLS block. Paste subagent-kit.md / tool-routing.md: one "
        "batched ToolSearch that includes lean-ctx (ctx_compose/ctx_search/ctx_read), plus context-mode for noisy "
        "output. The subagent must run that before Read/Grep/Bash, never Bash grep. Write exactly this line in the "
        "task: `TOOLS: ToolSearch lean-ctx (ctx_compose, ctx_search, ctx_read); context-mode for noisy output.` "
        "(Where lean-ctx is not loadable the gate does not ask for it; a `TOOLS: Grep, Glob, Read` line is enough.) "
        "Without it atlas:implementer greps the tree."
    )

    def test_claude_deny_text_is_byte_identical_to_the_pinned_wording(self):
        self.assertEqual(
            self.dt._toolkit_gap_reason("Task", "atlas:implementer"),
            self.CLAUDE_870_DENY,
        )
        with patch.dict(os.environ, {"ATLAS_TOOLKIT_LOAD": "claude"}):
            self.assertEqual(
                self.dt._toolkit_gap_reason("Task", "atlas:implementer"),
                self.CLAUDE_870_DENY,
            )

    def test_omp_deny_text_names_what_an_omp_lead_can_actually_do(self):
        with patch.dict(os.environ, {"ATLAS_TOOLKIT_LOAD": "omp"}):
            text = self.dt._toolkit_gap_reason("Task", "atlas:implementer")
        self.assertNotIn(
            "ToolSearch", text
        )  # omp has no such tool; asking for it is an instruction nobody can follow
        self.assertIn("mcp__lean_ctx_ctx_search", text)
        self.assertNotIn("xd://", text)
        self.assertIn("TOOLS:", text)  # a one-line block the lead can paste as is
        self.assertIn("atlas:implementer", text)
        self.assertTrue(
            text.startswith(
                "DENY - this Task dispatch is missing the code-nav TOOLS block."
            )
        )


@unittest.skipIf(_test_isolation.HOME_UNDER_SCRATCH, _test_isolation.HOME_UNDER_SCRATCH_REASON)
class FootprintArmingTest(unittest.TestCase):
    """An UNFLAGGED run whose main thread edits FOOTPRINT_FILES distinct target-code
    files is multi-file code work that prompt arming missed: the PostToolUse hook
    arms the run through the existing arming function and says so exactly once."""

    SESSION = "sess-fp"

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.env = dict(os.environ, ATLAS_DB=os.path.join(self.tmp, "atlas.db"))
        self.env.pop("ATLAS_FOOTPRINT_FILES", None)
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        self.atlas_db = atlas_db
        conn = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.init(conn)
        pid = atlas_db.register_project(conn, "/repo/x")
        atlas_db.start_run(conn, pid, self.SESSION)  # boot-created run, NOT flagged
        conn.close()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _orchestrating(self):
        conn = self.atlas_db.connect(self.env["ATLAS_DB"])
        try:
            return self.atlas_db.is_orchestrating(conn, self.SESSION)
        finally:
            conn.close()

    def _edit(self, path, tool="Write", transcript=None, env=None):
        key = "notebook_path" if tool == "NotebookEdit" else "file_path"
        payload = {
            "session_id": self.SESSION,
            "hook_event_name": "PostToolUse",
            "tool_name": tool,
            "tool_input": {key: path},
            "cwd": self.tmp,
        }
        if transcript:
            payload["transcript_path"] = transcript
        r = run_hook(payload, env or self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def _advisories(self, stdout):
        return [
            json.loads(line)["hookSpecificOutput"]["additionalContext"]
            for line in stdout.splitlines()
            if line.strip().startswith("{")
        ]

    def test_arms_at_third_distinct_code_file_and_advises_once(self):
        self.assertEqual(self._edit("x/a.py").stdout.strip(), "")
        self.assertEqual(self._edit("x/b.py", tool="Edit").stdout.strip(), "")
        self.assertFalse(self._orchestrating())
        third = self._edit("x/c.py", tool="MultiEdit")
        self.assertTrue(self._orchestrating())
        notes = self._advisories(third.stdout)
        self.assertEqual(len(notes), 1, third.stdout)
        self.assertIn("multi-file", notes[0])
        self.assertIn("tripwires are now armed", notes[0])
        self.assertIn("atlas:implementer", notes[0])
        self.assertIn("name", notes[0])
        self.assertIn("PostToolUse", third.stdout)

    def test_notebook_edit_counts_toward_the_footprint(self):
        self._edit("x/a.py")
        self._edit("x/b.py")
        self._edit("x/n.ipynb", tool="NotebookEdit")
        self.assertTrue(self._orchestrating())

    def test_does_not_arm_at_two_distinct_files(self):
        self._edit("x/a.py")
        r = self._edit("x/b.py")
        self.assertEqual(r.stdout.strip(), "")
        self.assertFalse(self._orchestrating())

    def test_repeated_edits_to_one_file_do_not_arm(self):
        for _ in range(6):
            r = self._edit("x/a.py", tool="Edit")
            self.assertEqual(r.stdout.strip(), "")
        self.assertFalse(self._orchestrating())

    def test_docs_and_atlas_paths_do_not_count(self):
        for p in (
            "docs/a.md",
            "x/docs/b.md",
            ".atlas/findings.json",
            "x/.atlas/.run/todos.json",
            "docs/c.md",
        ):
            r = self._edit(p)
            self.assertEqual(r.stdout.strip(), "")
        self.assertFalse(self._orchestrating())

    def test_docs_do_not_pad_the_count_of_real_code_files(self):
        self._edit("x/a.py")
        self._edit("docs/a.md")
        self._edit("x/b.py")
        self._edit(".atlas/notes.md")
        self.assertFalse(self._orchestrating())
        self._edit("x/c.py")
        self.assertTrue(self._orchestrating())

    def test_uri_writes_do_not_count(self):
        for p in ("agent://Peer", "xd://mcp__x", "local://plan.md", "proc://job/kill"):
            r = self._edit(p)
            self.assertEqual(r.stdout.strip(), "")
        self.assertFalse(self._orchestrating())

    def test_system_temp_scratch_does_not_count(self):
        scratch = os.path.join(tempfile.gettempdir(), "atlas-fp-scratch")
        for name in ("a.py", "b.py", "c.py"):
            r = self._edit(os.path.join(scratch, name))
            self.assertEqual(r.stdout.strip(), "")
        self.assertFalse(self._orchestrating())

    def test_sidechain_edits_never_arm(self):
        sub = os.path.join(self.tmp, "proj", self.SESSION, "subagents", "agent-1.jsonl")
        for name in ("a.py", "b.py", "c.py", "d.py"):
            r = self._edit("x/" + name, transcript=sub)
            self.assertEqual(r.stdout.strip(), "")
        self.assertFalse(self._orchestrating())

    def test_env_zero_disables(self):
        env = dict(self.env, ATLAS_FOOTPRINT_FILES="0")
        for name in ("a.py", "b.py", "c.py", "d.py"):
            r = self._edit("x/" + name, env=env)
            self.assertEqual(r.stdout.strip(), "")
        self.assertFalse(self._orchestrating())

    def test_env_overrides_the_threshold(self):
        env = dict(self.env, ATLAS_FOOTPRINT_FILES="2")
        self._edit("x/a.py", env=env)
        self.assertFalse(self._orchestrating())
        r = self._edit("x/b.py", env=env)
        self.assertTrue(self._orchestrating())
        self.assertEqual(len(self._advisories(r.stdout)), 1)

    def test_invalid_env_falls_back_to_default_three(self):
        env = dict(self.env, ATLAS_FOOTPRINT_FILES="lots")
        self._edit("x/a.py", env=env)
        self._edit("x/b.py", env=env)
        self.assertFalse(self._orchestrating())
        self._edit("x/c.py", env=env)
        self.assertTrue(self._orchestrating())

    def test_already_flagged_run_gets_no_footprint_advisory(self):
        conn = self.atlas_db.connect(self.env["ATLAS_DB"])
        self.atlas_db.mark_orchestrating(conn, self.SESSION)
        conn.close()
        for name in ("a.py", "b.py", "c.py"):
            r = self._edit("x/" + name)
            self.assertNotIn("multi-file", r.stdout)

    def test_advisory_is_not_repeated_after_arming(self):
        for name in ("a.py", "b.py"):
            self._edit("x/" + name)
        arming = self._edit("x/c.py")
        self.assertEqual(len(self._advisories(arming.stdout)), 1)
        later = self._edit("x/d.py")
        self.assertNotIn("multi-file", later.stdout)
        self.assertNotIn("tripwires are now armed", later.stdout)

    def test_arming_failure_emits_no_advisory(self):
        """The advisory claims tripwires are armed: if the arm write fails it must not be said."""
        sys.path.insert(0, os.path.dirname(__file__))
        import dispatch_tripwire_core as dt

        conn = self.atlas_db.connect(self.env["ATLAS_DB"])
        try:
            for name in ("a.py", "b.py", "c.py"):
                self.atlas_db.log_event(
                    conn,
                    self.atlas_db.current_run_id(conn, self.SESSION),
                    "Write",
                    "main",
                    1,
                    "x/" + name,
                )
            with patch.object(
                self.atlas_db, "mark_orchestrating", side_effect=RuntimeError("db")
            ):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    dt._footprint_arm(conn, self.atlas_db, self.SESSION, self.tmp)
            self.assertEqual(buf.getvalue(), "")
            self.assertFalse(self.atlas_db.is_orchestrating(conn, self.SESSION))
        finally:
            conn.close()


    def test_below_threshold_returns_false_and_stays_unarmed(self):
        sys.path.insert(0, os.path.dirname(__file__))
        import dispatch_tripwire_core as dt

        conn = self.atlas_db.connect(self.env["ATLAS_DB"])
        try:
            self.atlas_db.log_event(
                conn, self.atlas_db.current_run_id(conn, self.SESSION), "Write", "main", 1, "x/a.py"
            )
            self.assertIs(dt._footprint_arm(conn, self.atlas_db, self.SESSION, self.tmp), False)
            self.assertFalse(self.atlas_db.is_orchestrating(conn, self.SESSION))
        finally:
            conn.close()


class ModelPinRepresentationTest(unittest.TestCase):
    """The omp gate pins `@atlas-worker`; agents/implementer.md pins `sonnet`.
    Both are the SAME pin, so a dispatch naming either must pass; an omitted
    model is never an override; a selector equal to the parent's live model
    (what omp injects for a model-less dispatch) is inherited; anything else is
    a real override and is denied."""

    PARENT = "anthropic/claude-opus-5-5"

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.env = dict(os.environ, ATLAS_DB=os.path.join(self.tmp, "atlas.db"))
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.init(conn)
        pid = atlas_db.register_project(conn, "/repo/x")
        atlas_db.start_run(conn, pid, "sess-1")
        atlas_db.mark_orchestrating(conn, "sess-1")
        conn.close()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _dispatch(self, model=None, agent="atlas:implementer", session_model=None):
        tinput = {
            "subagent_type": agent,
            "name": COLONY_NAME,
            "prompt": TOOLS_BLOCK + SPEC_BLOCK,
        }
        if model is not None:
            tinput["model"] = model
        payload = {
            "session_id": "sess-1",
            "hook_event_name": "PreToolUse",
            "tool_name": "Task",
            "tool_input": tinput,
        }
        if session_model is not None:
            payload["session_model"] = session_model
        return run_hook(payload, self.env)

    def _denied(self, r):
        self.assertEqual(r.returncode, 0)
        self.assertEqual(
            json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"], "deny"
        )
        self.assertIn("overrides model with", r.stdout)

    def _allowed(self, r):
        self.assertEqual(r.returncode, 0)
        out = r.stdout.strip()
        # ATLAS_TEAM_GATE=off may print the team advisory; an allowed dispatch carries no deny.
        if out:
            self.assertNotEqual(
                json.loads(out).get("hookSpecificOutput", {}).get("permissionDecision"), "deny"
            )

    def test_omitted_model_passes(self):
        self._allowed(self._dispatch())
        self._allowed(self._dispatch(session_model=self.PARENT))

    def test_omp_role_pin_passes(self):
        self._allowed(self._dispatch(model="@atlas-worker"))
        self._allowed(self._dispatch(model="@smol"))
        self._allowed(self._dispatch(model="@ATLAS-WORKER"))  # case-insensitive

    def test_claude_format_pin_passes(self):
        self._allowed(self._dispatch(model="sonnet"))

    def test_resolved_pin_expansion_passes_doc_deny_case(self):
        """DOCSCUR-DENY: the harness autofills `model` with the pin's RESOLVED
        provider/id; the caller passed nothing. It must not read as an override."""
        self._allowed(self._dispatch(model="anthropic/claude-sonnet-5"))

    def test_parent_model_injection_passes_for_any_provider(self):
        # Injection is detected by equality with the forwarded parent model, not
        # by a hardcoded provider/model, so a non-Anthropic parent works too.
        for parent in (self.PARENT, "ollama/glm-5.3-flash:cloud", "openai/gpt-5"):
            self._allowed(self._dispatch(model=parent, session_model=parent))
            self._allowed(
                self._dispatch(model=parent + ":medium", session_model=parent)
            )
            self._allowed(
                self._dispatch(model=parent, session_model=parent + ":medium")
            )

    def test_genuine_overrides_are_denied(self):
        self._denied(self._dispatch(model="opus"))
        self._denied(self._dispatch(model="opus", session_model=self.PARENT))
        # Another provider/model that is not the parent.
        self._denied(self._dispatch(model="openai/gpt-5", session_model=self.PARENT))
        # Parent model unknown: an explicit provider selector is still an override.
        self._denied(self._dispatch(model=self.PARENT + ":medium"))
        # Same provider, different model; and a second suffix is not a level.
        self._denied(
            self._dispatch(
                model="anthropic/claude-haiku-4-5", session_model=self.PARENT
            )
        )
        self._denied(
            self._dispatch(model=self.PARENT + ":a:b", session_model=self.PARENT)
        )

    def test_other_tier_role_is_not_accepted_for_a_worker_agent(self):
        # implementer is the @atlas-worker tier; the verifier role is a different pin.
        self._denied(self._dispatch(model="@atlas-verifier"))

    def test_verifier_accepts_its_own_role_pin(self):
        self._allowed(self._dispatch(model="@atlas-verifier", agent="atlas:verifier"))
        self._denied(self._dispatch(model="opus", agent="atlas:verifier"))

    def test_omp_pin_helper_reads_the_generated_frontmatter(self):
        sys.path.insert(0, os.path.dirname(__file__))
        import dispatch_tripwire_core as dt

        self.assertEqual(
            dt._omp_pinned_models("implementer"),
            ["@atlas-worker", "sonnet", "@smol"],
        )
        self.assertEqual(dt._omp_pinned_models("not-an-agent"), [])
        self.assertEqual(dt._omp_pinned_models("../etc/passwd"), [])


class ReadOnlyInvestigationTest(unittest.TestCase):
    """Read-only investigation is neither counted toward nor blocked by the
    inline-op threshold. Edits, writes and mutating Bash still count."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.env = dict(os.environ, ATLAS_DB=os.path.join(self.tmp, "atlas.db"))
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        self.atlas_db = atlas_db
        conn = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.init(conn)
        pid = atlas_db.register_project(conn, "/repo/x")
        atlas_db.start_run(conn, pid, "sess-1")
        atlas_db.mark_orchestrating(conn, "sess-1")
        conn.close()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _call(self, event, tool, tinput):
        return run_hook(
            {
                "session_id": "sess-1",
                "cwd": self.tmp,
                "hook_event_name": event,
                "tool_name": tool,
                "tool_input": tinput,
            },
            self.env,
        )

    def _count(self):
        conn = self.atlas_db.connect(self.env["ATLAS_DB"])
        try:
            rid = self.atlas_db.current_run_id(conn, "sess-1")
            return self.atlas_db.unsanctioned_inline_ops_since_last_dispatch(conn, rid)
        finally:
            conn.close()

    READ_ONLY = (
        ("Read", {"file_path": "a.py"}),
        ("Grep", {"pattern": "x"}),
        ("Glob", {"pattern": "*.py"}),
        ("Bash", {"command": "git status"}),
        ("Bash", {"command": "git status --short"}),
        ("Bash", {"command": "git log --oneline -5"}),
        ("Bash", {"command": "git diff HEAD~1"}),
        ("Bash", {"command": "cd sub && git status"}),
        ("Bash", {"command": "git status && git log --oneline"}),
        ("Bash", {"command": "ls -la src"}),
        ("Bash", {"command": "rg 'def main' ."}),
        ("Bash", {"command": "cat a.txt | grep err | wc -l"}),
        ("Bash", {"command": "pytest -q"}),
        ("Bash", {"command": "find . -name '*.py' 2>/dev/null"}),
    )
    COUNTED = (
        ("Bash", {"command": "touch a.txt"}),
        ("Bash", {"command": "git apply x.patch"}),
        ("Bash", {"command": "git stash drop"}),
        ("Bash", {"command": "git status > out.txt"}),
        ("Bash", {"command": "git status && touch a.txt"}),
        ("Bash", {"command": "git log | tee out.txt"}),
        ("Bash", {"command": "rm -rf build"}),
        ("Bash", {"command": "npm install"}),
        ("Write", {"file_path": "docs/x.md"}),
        ("Edit", {"file_path": "docs/x.md"}),
    )

    def test_read_only_calls_are_never_logged(self):
        for tool, tinput in self.READ_ONLY:
            r = self._call("PostToolUse", tool, tinput)
            self.assertEqual(r.returncode, 0)
            self.assertEqual(r.stdout.strip(), "", (tool, tinput))
        self.assertEqual(self._count(), 0)

    def test_read_only_calls_are_never_blocked_past_the_threshold(self):
        for _ in range(8):  # well past DENY_THRESHOLD, all counted
            self._call("PostToolUse", "Bash", {"command": "touch a.txt"})
        self.assertEqual(self._count(), 8)
        for tool, tinput in self.READ_ONLY:
            r = self._call("PreToolUse", tool, tinput)
            self.assertEqual(r.returncode, 0)
            self.assertEqual(r.stdout.strip(), "", (tool, tinput))
        # ...while a counted op at the same point IS blocked.
        r = self._call("PreToolUse", "Bash", {"command": "touch b.txt"})
        self.assertIn('"permissionDecision": "deny"', r.stdout)

    def test_read_only_calls_do_not_reset_the_count(self):
        for _ in range(3):
            self._call("PostToolUse", "Bash", {"command": "touch a.txt"})
        for tool, tinput in self.READ_ONLY:
            self._call("PostToolUse", tool, tinput)
        self.assertEqual(self._count(), 3)

    def test_many_reads_never_trip_the_advisory_or_the_deny(self):
        # reads never touch the edit count; they have their own limit (InlineReadLimitTest), so stay under it
        for i in range(11):
            r = self._call("PostToolUse", "Read", {"file_path": f"f{i}.py"})
            self.assertEqual(r.stdout.strip(), "")
            r = self._call("PreToolUse", "Grep", {"pattern": "x"})
            self.assertEqual(r.stdout.strip(), "")
        self.assertEqual(self._count(), 0)

    def _raw_count(self):
        conn = self.atlas_db.connect(self.env["ATLAS_DB"])
        try:
            rid = self.atlas_db.current_run_id(conn, "sess-1")
            return self.atlas_db.inline_ops_since_last_dispatch(conn, rid)
        finally:
            conn.close()

    @unittest.skipIf(_test_isolation.HOME_UNDER_SCRATCH, _test_isolation.HOME_UNDER_SCRATCH_REASON)
    def test_counted_calls_still_count(self):
        # Every counted call is logged as an inline op. The orchestrator's own
        # docs/ writes are logged too but sanctioned, so only the raw count moves
        # for them (DENY_THRESHOLD polices the unsanctioned count).
        for tool, tinput in self.COUNTED:
            raw_before, unsanctioned_before = self._raw_count(), self._count()
            self._call("PostToolUse", tool, tinput)
            self.assertEqual(self._raw_count(), raw_before + 1, (tool, tinput))
            sanctioned = tool in ("Edit", "Write")
            self.assertEqual(
                self._count(),
                unsanctioned_before + (0 if sanctioned else 1),
                (tool, tinput),
            )

    def _post_bash(self, **extra):
        return run_hook(
            {
                "session_id": "sess-1",
                "cwd": self.tmp,
                "hook_event_name": "PostToolUse",
                "tool_name": "Bash",
                "tool_input": {"command": "touch a.txt"},
                **extra,
            },
            self.env,
        )

    def test_subagent_inline_ops_are_not_logged_against_the_lead(self):
        # Subagents share the lead's session_id; agent_id marks them.
        for _ in range(8):
            self._post_bash(agent_id="a7bb2a9dc1db9efad")
        self.assertEqual(self._raw_count(), 0)
        self._post_bash()  # same payload on the main thread still counts
        self.assertEqual(self._raw_count(), 1)

    def test_subagent_dispatch_marker_still_resets_the_count(self):
        self._post_bash()
        self.assertEqual(self._raw_count(), 1)
        self._call(
            "PostToolUse",
            "Agent",
            {"subagent_type": "atlas:implementer", "prompt": "x", "name": "n"},
        )
        self.assertEqual(self._raw_count(), 0)

    @unittest.skipIf(_test_isolation.HOME_UNDER_SCRATCH, _test_isolation.HOME_UNDER_SCRATCH_REASON)
    def test_edit_and_write_still_trip_the_deny(self):
        # Sanctioned (docs/, .atlas/) writes are exempt from the count and the deny by
        # design, so use mutating Bash to reach the threshold, then confirm an Edit/Write
        # of a counted non-target path (notes.md) is denied.
        for _ in range(8):
            self._call("PostToolUse", "Bash", {"command": "touch a.txt"})
        for tool in ("Edit", "Write"):
            r = self._call("PreToolUse", tool, {"file_path": "notes.md"})
            self.assertIn('"permissionDecision": "deny"', r.stdout, tool)
        # Production target code is denied outright, independent of the count.
        for tool in ("Edit", "Write"):
            r = self._call("PreToolUse", tool, {"file_path": "src/app.py"})
            self.assertIn("target code is edited by a dispatched agent", r.stdout, tool)

    def test_classifier_unit_cases(self):
        sys.path.insert(0, os.path.dirname(__file__))
        import dispatch_tripwire_core as dt

        for tool, tinput in self.READ_ONLY:
            self.assertTrue(dt._is_read_only_call(tool, tinput), (tool, tinput))
        for tool, tinput in self.COUNTED:
            self.assertFalse(dt._is_read_only_call(tool, tinput), (tool, tinput))
        for bad in (None, 7, "", "   ", "cd /tmp", "git", "git ", "env git status"):
            self.assertFalse(dt._is_read_only_bash(bad), repr(bad))
        self.assertFalse(dt._is_read_only_call("MultiEdit", {}))
        self.assertFalse(dt._is_read_only_call("Bash", None))

    # (command, read_only, exploration). `read_only` is the inline-op-threshold
    # verdict (_is_read_only_bash); `exploration` is the native-tool nudge verdict
    # (_is_exploration_shell). Every NOT-read-only row must also be non-exploration:
    # a mutation hidden in an exploration command may never earn the nudge either.
    HARDENING_CASES = (
        # --- read-only positives that must stay read-only
        ("ls", True, True),
        ("cat a", True, True),
        ("rg x", True, True),
        ("grep -rn x .", True, True),
        ("find . -name x", True, True),
        ("ls 2>/dev/null", True, True),
        ("cat a|head -5", True, True),
        ("grep -o x f", True, True),  # tool-scoped: only `tree -o` writes
        ("ls -o", True, True),
        ("find . -O3 -name x", True, True),  # tool-scoped: only git `-O` spawns
        ("tree -L 2", True, True),
        ("sed -n 1p a", True, True),
        ("sed -n '1,50p' NOTES.md", True, True),
        ("sed -n '/error/p' f", True, True),
        ("awk '{print $1}' f", True, True),
        ("awk '{print}' a", True, True),
        ("git status", True, False),
        ("git status --short", True, False),
        ("git log --oneline", True, False),
        ("git diff HEAD~1", True, False),
        ("git show HEAD", True, False),
        ("git blame f", True, False),
        ("git rev-parse HEAD", True, False),
        ("git ls-files", True, False),
        ("cd x && git status", True, False),
        ("git status && git diff", True, False),
        ("git status & git log", True, False),  # `&` splits like `;`
        # --- git flags that write a file or spawn a program
        ("git log --output=f", False, False),
        ("git diff --output=p", False, False),
        ("git show --output=f HEAD", False, False),
        ("git log --output f", False, False),
        ("git grep -Ocmd x", False, False),
        ("git grep --open-files-in-pager=less x", False, False),
        ("git grep --open-files-in-pager x", False, False),
        ("git diff --ext-diff", False, False),
        ("git log --textconv", False, False),
        # --- command / process substitution anywhere
        ("git status $(rm x)", False, False),
        ("ls $(rm x)", False, False),
        ("cat `rm x`", False, False),
        ("cat <(rm x)", False, False),
        ("cat a >(tee out)", False, False),
        # --- output redirection (only /dev/null and fd dups are harmless) and tee
        ("ls > f", False, False),
        ("ls >> f", False, False),
        ("ls 2>err.log", False, False),
        ("ls > /dev/nullx", False, False),
        ("git status > out.txt", False, False),
        ("git status | tee f", False, False),
        ("ls | tee f", False, False),
        # --- background separator splits like `;`
        ("git status & rm z", False, False),
        ("ls & rm z", False, False),
        # --- find write / exec predicates
        ("find . -delete", False, False),
        ("find . -exec rm {} ;", False, False),
        ("find . -execdir rm {} ;", False, False),
        ("find . -fprint f", False, False),
        ("find . -fprint0 f", False, False),
        ("find . -fprintf f %p", False, False),
        ("find . -fls f", False, False),
        ("find . -ok rm {} ;", False, False),
        ("find . -okdir rm {} ;", False, False),
        # --- per-tool escape flags
        ("rg --pre cmd x", False, False),
        ("rg --pre=cmd x", False, False),
        ("tree -o f", False, False),
        # --- awk programs that run commands, write, or pipe
        ("awk 'BEGIN{system(\"rm x\")}' f", False, False),
        ("awk '{print > \"o\"}' f", False, False),
        ("awk '{print | \"sh\"}' f", False, False),
        ("awk '{\"date\" | getline d}' f", False, False),
        ("awk -f prog.awk f", False, False),
        ("awk -i inplace '{print}' f", False, False),
        # --- sed: in-place or a w/W/e command
        ("sed -i s/a/b/ f", False, False),
        ("sed -n '2w f' a", False, False),
        ("sed -n 'w f' a", False, False),
        ("sed -n 'W f' a", False, False),
        ("sed -n '4e id' a", False, False),
        ("sed -n 's/a/b/w f' a", False, False),
        ("sed 's/a/b/' f", False, False),  # no -n: not a pure print
    )

    def test_read_only_classifier_fails_closed_on_hidden_mutations(self):
        sys.path.insert(0, os.path.dirname(__file__))
        import dispatch_tripwire_core as dt

        for command, read_only, exploration in self.HARDENING_CASES:
            self.assertIs(dt._is_read_only_bash(command), read_only, command)
            self.assertIs(
                dt._is_read_only_call("Bash", {"command": command}), read_only, command
            )
            self.assertIs(dt._is_exploration_shell(command), exploration, command)

    def test_hidden_mutations_count_and_trip_the_inline_op_threshold(self):
        # End to end: each hidden-mutation command is logged as an inline op, so
        # a run of them reaches DENY_THRESHOLD and the next one is blocked.
        hidden = [c for c, ro, _ in self.HARDENING_CASES if not ro]
        sample = hidden[:: max(1, len(hidden) // 8)][:8]
        self.assertGreaterEqual(len(sample), 8)
        for command in sample:
            self._call("PostToolUse", "Bash", {"command": command})
        self.assertEqual(self._count(), len(sample))
        r = self._call("PreToolUse", "Bash", {"command": sample[0]})
        self.assertIn('"permissionDecision": "deny"', r.stdout)


class TeamMuxDispatchTest(ReadOnlyInvestigationTest):
    """live-230: the inline-op gate denied `atlas_mux.py spawn-team`, the sanctioned team launcher.
    spawn-team IS a dispatch (never denied, resets the count); wait/reap never count."""

    MUX = '"/opt/plug/atlas/scripts/atlas_mux.py"'
    SPAWN = (
        f"python3 {MUX} spawn-team --class audit --effort medium --paths /etc "
        '--task "read 3 files; sleep 4 && post a note"'
    )

    def _saturate(self):
        for _ in range(8):
            self._call("PostToolUse", "Bash", {"command": "touch a.txt"})
        self.assertEqual(self._count(), 8)

    def test_spawn_team_past_threshold_is_not_denied_and_resets_the_count(self):
        self._saturate()
        r = self._call("PreToolUse", "Bash", {"command": self.SPAWN})
        self.assertNotIn('"permissionDecision": "deny"', r.stdout)
        self._call("PostToolUse", "Bash", {"command": self.SPAWN})
        self.assertEqual(self._count(), 0)

    def test_wait_and_reap_are_never_denied_or_counted(self):
        self._saturate()
        for cmd in (
            'python3 "/opt/plug/atlas/scripts/atlas_resolve.py" audit medium --paths /etc',
            f"python3 {self.MUX} wait --team t1 2>&1",
            f"cd /repo && LEAN_CTX_DISABLED=1 python3 {self.MUX} reap --team t1 | tail -5",
        ):
            r = self._call("PreToolUse", "Bash", {"command": cmd})
            self.assertNotIn('"permissionDecision": "deny"', r.stdout, cmd)
            self._call("PostToolUse", "Bash", {"command": cmd})
        self.assertEqual(self._count(), 8)

    def test_lean_ctx_wrapped_spawn_team_post_still_resets(self):
        """live-231: lean-ctx's PreToolUse rewrites Bash to `lean-ctx -c '<cmd>'`, so PostToolUse
        saw the wrapped command and logged spawn-team/wait/reap as inline ops."""
        self._saturate()
        wrapped = "/opt/homebrew/bin/lean-ctx -c " + __import__("shlex").quote(
            self.SPAWN
        )
        self._call("PostToolUse", "Bash", {"command": wrapped})
        self.assertEqual(self._count(), 0)
        wait = "/opt/homebrew/bin/lean-ctx -c " + __import__("shlex").quote(
            f"python3 {self.MUX} wait --team t1"
        )
        self._call("PostToolUse", "Bash", {"command": wait})
        self.assertEqual(self._count(), 0)

    def test_mux_call_chained_with_a_mutation_still_counts(self):
        self._saturate()
        for cmd in (
            f"touch x && python3 {self.MUX} wait --team t1",
            f"python3 {self.MUX} spawn-team --class a --effort b > out.json",
        ):
            r = self._call("PreToolUse", "Bash", {"command": cmd})
            self.assertIn('"permissionDecision": "deny"', r.stdout, cmd)
        # Every atlas_mux.py verb is the lead's own team command: never denied as inline work.
        r = self._call("PreToolUse", "Bash", {"command": f"python3 {self.MUX} spawn --run r --name n"})
        self.assertNotIn('"permissionDecision": "deny"', r.stdout)

    def test_guidance_commands_carry_this_plugins_absolute_scripts(self):
        """CLAUDE_PLUGIN_ROOT is unset in the lead's Bash: leads ran the repo's scripts, not the install."""
        # The command strings are import-time constants: import in a child with the variable unset.
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PLUGIN_ROOT"}
        hooks = os.path.dirname(os.path.abspath(__file__))
        out = subprocess.run(
            [sys.executable, "-c", "import dispatch_tripwire as d;print(d.RESOLVE_CMD);print(d.SPAWN_TEAM_CMD)"],
            cwd=hooks, env=env, capture_output=True, text=True, check=True,
        ).stdout.splitlines()
        scripts = Path(hooks).resolve().parent / "scripts"
        for cmd, script in zip(out, ("atlas_resolve.py", "atlas_mux.py")):
            self.assertNotIn("CLAUDE_PLUGIN_ROOT", cmd)
            self.assertIn(f'python3 "{scripts / script}"', cmd)
            self.assertTrue((scripts / script).is_file())


class ScopeTest(unittest.TestCase):
    """Scope skips only soft policy denies; bookkeeping and hard denies still run."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.db = os.path.join(self.tmp, "atlas.db")
        self.env = dict(os.environ, ATLAS_GATES="", ATLAS_DB=self.db)
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        conn = atlas_db.connect(self.db)
        atlas_db.init(conn)
        pid = atlas_db.register_project(conn, "/repo/x")
        atlas_db.start_run(conn, pid, "s")
        conn.close()

    def test_scratch_cwd_does_not_deny_native_grep(self):
        p = run_hook(
            {
                "hook_event_name": "PreToolUse",
                "tool_name": "Grep",
                "session_id": "s",
                "cwd": "/tmp/x",
            },
            self.env,
        )
        self.assertEqual((p.returncode, p.stdout), (0, ""))

    def test_scratch_cwd_still_denies_nested_dispatch(self):
        p = run_hook(
            {
                "hook_event_name": "PreToolUse",
                "tool_name": "Task",
                "session_id": "s",
                "cwd": "/tmp/x",
                "transcript_path": "/p/subagents/agent-1.jsonl",
            },
            self.env,
        )
        self.assertEqual(p.returncode, 0)
        self.assertIn('"permissionDecision": "deny"', p.stdout)

    def test_scratch_cwd_still_logs_dispatch(self):
        p = run_hook(
            {
                "hook_event_name": "PostToolUse",
                "tool_name": "Task",
                "session_id": "s",
                "cwd": "/tmp/x",
                "tool_input": {"subagent_type": "general-purpose"},
            },
            self.env,
        )
        self.assertEqual(p.returncode, 0)
        import sqlite3

        conn = sqlite3.connect(self.db)
        try:
            n = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        finally:
            conn.close()
        self.assertGreaterEqual(n, 1)

    def test_non_dict_payloads_exit_clean_without_fault(self):
        for raw in ("[]", "null", "5"):
            p = subprocess.run(
                [sys.executable, HOOK],
                input=raw,
                capture_output=True,
                text=True,
                env=self.env,
            )
            self.assertEqual((p.returncode, p.stdout), (0, ""))
            self.assertNotIn("fail-open", p.stderr)


class AtlasAgentDefinitionTest(unittest.TestCase):
    """Agent definitions and the gate must agree, or every disagreement is a wasted deny."""

    AGENTS = sorted((Path(__file__).resolve().parent.parent / "agents").glob("*.md"))

    @staticmethod
    def _disallowed(path):
        for line in path.read_text(encoding="utf-8").splitlines()[:14]:
            if line.startswith("disallowedTools:"):
                return {
                    t.strip() for t in line.split("[", 1)[1].rstrip("] ").split(",")
                }
        return set()

    def test_no_atlas_agent_is_offered_the_dispatch_tools(self):
        """Nested-dispatch denies (x105) start with a subagent that is handed Agent/Task."""
        self.assertTrue(self.AGENTS)
        for path in self.AGENTS:
            self.assertTrue({"Agent", "Task"} <= self._disallowed(path), path.name)

    def test_verifier_cannot_write_and_is_told_to_record_verdicts_via_atlas_finding(
        self,
    ):
        verifier = next(p for p in self.AGENTS if p.name == "verifier.md")
        self.assertTrue({"Write", "Edit"} <= self._disallowed(verifier))
        body = verifier.read_text(encoding="utf-8")
        self.assertIn("atlas_finding.py", body)
        self.assertIn("Do not `Write`", body)

    def test_exploration_deny_is_short_and_keeps_its_classifier_marker(self):
        sys.path.insert(0, os.path.dirname(__file__))
        import dispatch_tripwire_core as dt

        reason = dt._exploration_deny("cat src/a.py", "lean-ctx")
        assert reason is not None
        self.assertIn("ctx_read", reason)
        self.assertIn("only reads files", reason)
        self.assertIn("ctx_read path=src/a.py", reason)
        self.assertLess(len(reason.encode()), 220)  # was 343 bytes

    def test_exploration_deny_rewrites_common_commands(self):
        sys.path.insert(0, os.path.dirname(__file__))
        import dispatch_tripwire_core as dt

        deny = lambda c: dt._exploration_deny(c, "lean-ctx") or ""  # noqa: E731
        self.assertIn("ctx_read path=Y", deny("cd X && cat Y"))
        self.assertIn("ctx_search pattern=P path=D", deny("grep -rn P D"))
        self.assertIn("ctx_tree path=.", deny("ls -la"))
        self.assertIn("ctx_glob pattern=*.py", deny("find . -name *.py"))

    def test_exploration_deny_allows_listing_wholly_outside_project(self):
        sys.path.insert(0, os.path.dirname(__file__))
        import dispatch_tripwire_core as dt

        deny = lambda c: dt._exploration_deny(c, "lean-ctx", "/repo")  # noqa: E731
        self.assertIsNone(deny("ls -la /private/tmp/x | head -50"))
        self.assertIsNone(deny("ls /private/tmp/x /var/log"))
        self.assertIsNotNone(deny("ls -la /repo/src | head"))
        self.assertIsNotNone(deny("ls -la /repo-other/../repo/src"))
        self.assertIsNotNone(deny("ls /"))  # an ancestor of the project
        self.assertIsNotNone(deny("cat README.md"))
        self.assertIsNotNone(deny("ls /private/tmp/x; cat /repo/a.py"))
        self.assertIsNotNone(deny("ls /private/tmp/x; ls"))
        self.assertIsNotNone(deny("ls"))
        # without a root the old behavior holds
        self.assertIsNotNone(dt._exploration_deny("ls /private/tmp/x", "lean-ctx"))

    def test_main_parses_payload_with_raw_control_char(self):
        import io

        sys.path.insert(0, os.path.dirname(__file__))
        import dispatch_tripwire_core as dt

        raw = '{"hook_event_name": "Noop", "x": "a\tb"}'  # raw TAB inside a string
        with (
            patch("sys.stdin", io.StringIO(raw)),
            patch.object(dt, "_record_fault") as fault,
        ):
            dt.main()
        fault.assert_not_called()


class NameRequirementTmuxTest(unittest.TestCase):
    """A named dispatch under tmux becomes a teammate that needs the lead's pane."""

    def _gap(self, **env):
        sys.path.insert(0, os.path.dirname(__file__))
        import dispatch_tripwire_core as dt

        base = {"TMUX": "", "TMUX_PANE": "", "CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": ""}
        with patch.dict(os.environ, {**base, **env}):
            return dt._name_missing({"subagent_type": "atlas:explorer"})

    def test_name_required_normally_and_with_a_resolvable_pane(self):
        self.assertEqual(self._gap(), "atlas:explorer")
        self.assertEqual(self._gap(TMUX="/t,1,0", TMUX_PANE="%3"), "atlas:explorer")

    def test_name_lifted_when_tmux_is_set_but_the_pane_is_unresolvable(self):
        self.assertIsNone(self._gap(TMUX="/t,1,0"))


class DeviceArgsOverwriteTest(unittest.TestCase):
    """A search-args JSON written over an existing source file is a mis-addressed device call."""

    ARGS = json.dumps({"pattern": "foo", "path": "src", "max_results": 20})

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _hook(self, tool, path, content, key="file_path"):
        env = dict(os.environ, ATLAS_GATES="always", HOME=self.tmp)
        payload = {
            "hook_event_name": "PreToolUse",
            "session_id": "wg-1",
            "cwd": self.tmp,
            "tool_name": tool,
            "tool_input": {key: path, "content": content},
        }
        return run_hook(payload, env).stdout

    def _existing(self, name):
        p = os.path.join(self.tmp, name)
        Path(p).write_text("print(1)\n")
        return p

    def test_search_json_over_existing_py_and_js_is_denied(self):
        for name in ("a.py", "b.js"):
            out = self._hook("Write", self._existing(name), self.ARGS)
            self.assertIn("device arguments", out, name)
            self.assertIn("bash command", out)

    def test_omp_write_path_key_is_denied_too(self):
        out = self._hook("write", self._existing("c.py"), self.ARGS, key="path")
        self.assertIn("device arguments", out)

    def test_search_json_over_existing_json_is_denied_but_real_edit_passes(self):
        p = self._existing("plugin.json")
        self.assertIn("device arguments", self._hook("Write", p, self.ARGS))
        real = json.dumps({"name": "atlas", "version": "1.0", "path": "x"})
        self.assertNotIn("device arguments", self._hook("Write", p, real))

    def test_xd_path_json_and_new_file_pass(self):
        self.assertNotIn(
            "device arguments",
            self._hook("write", "xd://mcp__lean_ctx_ctx_search", self.ARGS, key="path"),
        )
        self.assertNotIn(
            "device arguments",
            self._hook("Write", os.path.join(self.tmp, "new.json"), self.ARGS),
        )
        self.assertNotIn(
            "device arguments",
            self._hook("Write", os.path.join(self.tmp, "new.py"), self.ARGS),
        )

    def test_unknown_keys_or_non_json_pass(self):
        over = self._existing("e.py")
        self.assertNotIn(
            "device arguments",
            self._hook("Write", over, json.dumps({"pattern": "x", "other": 1})),
        )
        self.assertNotIn("device arguments", self._hook("Write", over, "{not json"))


class ModelAutofillPinTest(unittest.TestCase):
    """F1 / DOCSCUR-DENY: the omp harness autofills `model` with the pin's
    RESOLVED provider/id. A pinned agent dispatched that way must pass; a
    genuine caller override still denies."""

    def setUp(self):
        sys.path.insert(0, os.path.dirname(__file__))
        import dispatch_tripwire_core as dt

        self.dt = dt

    def _pinned_role(self):
        return (
            patch.object(sys.modules["tripwire_agent_naming"], "_frontmatter_model", return_value="@atlas-worker"),
            patch.object(sys.modules["tripwire_agent_naming"], "_omp_pinned_models", return_value=["@atlas-worker"]),
        )

    def test_resolved_role_pin_is_not_an_override(self):
        # The exact DOCSCUR shape: frontmatter pins the ROLE alias, the payload
        # carries its resolution.
        with contextlib.ExitStack() as stack:
            for p in self._pinned_role():
                stack.enter_context(p)
            self.assertIsNone(
                self.dt._model_override(
                    {
                        "subagent_type": "atlas:docs-curator",
                        "model": "anthropic/claude-sonnet-5",
                    }
                )
            )

    def test_genuine_override_still_denies_on_role_pin(self):
        with contextlib.ExitStack() as stack:
            for p in self._pinned_role():
                stack.enter_context(p)
            result = self.dt._model_override(
                {"subagent_type": "atlas:docs-curator", "model": "opus"}
            )
        assert result is not None
        self.assertEqual(result[0], "atlas:docs-curator")
        self.assertEqual(result[2], "opus")

    def test_shipped_docs_curator_pin_licenses_sonnet_expansion(self):
        # The shipped generated pin carries both representations.
        selectors = self.dt._pin_selectors("docs-curator")
        self.assertIn("sonnet", selectors)
        self.assertIn("@atlas-worker", selectors)
        self.assertIsNone(
            self.dt._model_override(
                {
                    "subagent_type": "atlas:docs-curator",
                    "model": "anthropic/claude-sonnet-5",
                }
            )
        )


class PinTierDefaultsTwinTest(unittest.TestCase):
    """Contract guard: the `_PIN_TIER_DEFAULTS` twin in dispatch_tripwire.py
    must stay equal to the authoritative `ATLAS_TIER_DEFAULTS` literal in
    omp/atlas-agents.ts, and every expected pin expansion (worker/verifier/
    mechanic tier resolution plus the docs-curator DOCSCUR case) must resolve
    on the shipped generated agents. A drift between the twin and the omp
    source fails here loudly (DOCSCUR-DENY class of bug)."""

    def setUp(self):
        sys.path.insert(0, os.path.dirname(__file__))
        import dispatch_tripwire_core as dt

        self.dt = dt
        ts = (
            Path(dt.__file__).resolve().parent.parent / "omp" / "atlas-agents.ts"
        ).read_text(encoding="utf-8")
        blocks = re.findall(r"ATLAS_TIER_DEFAULTS\s*=\s*\{([^}]*)\}", ts)
        self.assertEqual(
            len(blocks),
            1,
            "ATLAS_TIER_DEFAULTS literal not found in omp/atlas-agents.ts",
        )
        self.source = dict(re.findall(r'(\w+)\s*:\s*"([^"]+)"', blocks[0]))

    def test_twin_matches_omp_source(self):
        by_alias = {
            f"@atlas-{tier}": tier_default for tier, tier_default in self.source.items()
        }
        self.assertEqual(self.dt._PIN_TIER_DEFAULTS, by_alias)

    def test_expected_pin_expansions_match_source(self):
        alias_to_tier = {
            "@atlas-worker": "worker",
            "@atlas-verifier": "verifier",
            "@atlas-mechanic": "mechanic",
        }
        expected = (
            ("explorer", "@atlas-mechanic"),  # haiku in the tiering table
            ("verifier", "@atlas-verifier"),
            ("runner", "@atlas-mechanic"),  # haiku -> omp mechanic alias (roleFor)
            ("docs-curator", "@atlas-worker"),  # the DOCSCUR case
        )
        for agent, alias in expected:
            selectors = self.dt._pin_selectors(agent)
            self.assertIn(alias, selectors, agent)
            self.assertIn(self.source[alias_to_tier[alias]], selectors, agent)


class ToolsBlockParserTest(unittest.TestCase):
    """F1 TOOLS parser: the block body runs to the next LINE-START label only,
    so ALL-CAPS tokens inside the TOOLS text do not truncate it. F12: any
    ctx_*/xd:// mention counts as a nav token; an empty TOOLS block still denies."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.env = dict(os.environ, ATLAS_DB=os.path.join(self.tmp, "atlas.db"))
        os.environ.setdefault("ATLAS_CHANNELS", "off")
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.init(conn)
        pid = atlas_db.register_project(conn, "/repo/x")
        atlas_db.start_run(conn, pid, "sess-1")
        atlas_db.mark_orchestrating(conn, "sess-1")
        conn.close()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _dispatch(self, prompt):
        _fake_lean_ctx(self.env, self.tmp)
        return run_hook(
            {
                "session_id": "sess-1",
                "cwd": self.tmp,
                "hook_event_name": "PreToolUse",
                "tool_name": "Agent",
                "tool_input": _named(
                    {"subagent_type": "atlas:explorer", "prompt": prompt}
                ),
            },
            self.env,
        )

    def test_all_caps_token_inside_tools_text_does_not_truncate(self):
        # "ALSO:" sits mid-line after a sentence break: the old parser ended the
        # TOOLS block there and lost the nav token that follows it.
        prompt = (
            "TOOLS: ToolSearch for devices. ALSO: ctx_read for code reads\n"
            + SPEC_BLOCK
        )
        r = self._dispatch(prompt)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "", r.stdout)

    def test_xd_device_mention_counts_as_nav_token(self):
        prompt = (
            "TOOLS: ToolSearch loads the devices; write args to "
            "xd://mcp__lean_ctx_ctx_read\n" + SPEC_BLOCK
        )
        r = self._dispatch(prompt)
        self.assertEqual(r.stdout.strip(), "", r.stdout)

    def test_ctx_prefix_token_counts_as_nav_token(self):
        prompt = "TOOLS: ToolSearch then run ctx_glob over the tree\n" + SPEC_BLOCK
        r = self._dispatch(prompt)
        self.assertEqual(r.stdout.strip(), "", r.stdout)

    def test_empty_tools_block_is_still_denied(self):
        r = self._dispatch("TOOLS:\n" + SPEC_BLOCK)
        self.assertEqual(r.returncode, 0)
        self.assertIn('"permissionDecision": "deny"', r.stdout)


class SpecAdvisoryFirstOffenseTest(unittest.TestCase):
    """F11: the FIRST spec-requirement offense per session is advisory (200 +
    additionalContext, the dispatch proceeds); the second offense denies."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = os.path.join(self.tmp, "repo")
        os.makedirs(os.path.join(self.root, "docs"))
        self.env = dict(os.environ, ATLAS_DB=os.path.join(self.tmp, "atlas.db"))
        os.environ.setdefault("ATLAS_CHANNELS", "off")
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_db

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.init(conn)
        pid = atlas_db.register_project(conn, self.root)
        atlas_db.start_run(conn, pid, "sess-1")
        atlas_db.mark_orchestrating(conn, "sess-1")
        conn.close()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _dispatch(self):
        return run_hook(
            {
                "session_id": "sess-1",
                "hook_event_name": "PreToolUse",
                "tool_name": "Agent",
                "cwd": self.root,
                "tool_input": _named(
                    {
                        "subagent_type": "atlas:implementer",
                        "prompt": TOOLS_BLOCK + "GOAL: fix the auth bug.\n",
                    }
                ),
            },
            self.env,
        )

    def test_first_offense_is_advisory_and_proceeds(self):
        r = self._dispatch()
        self.assertEqual(r.returncode, 0)
        hso = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertNotIn("permissionDecision", hso)
        self.assertIn("ADVISORY", hso["additionalContext"])
        self.assertIn("DELIVERABLE:", hso["additionalContext"])
        # The offense was recorded: the marker directory is populated.
        markers = os.listdir(os.path.join(self.root, ".atlas", ".run", "spec_denies"))
        self.assertEqual(len(markers), 1)

    def test_second_offense_denies(self):
        self._dispatch()
        r = self._dispatch()
        hso = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(hso["permissionDecision"], "deny")
        self.assertIn("unbounded", hso["permissionDecisionReason"])

    def test_no_project_root_keeps_the_deny(self):
        # Without a docs/ root there is nowhere to record the offense, so the
        # dispatch keeps the old deny (fail closed to previous behavior).
        payload = {
            "session_id": "sess-1",
            "hook_event_name": "PreToolUse",
            "tool_name": "Agent",
            "cwd": self.tmp,  # no docs/ anywhere above
            "tool_input": _named(
                {
                    "subagent_type": "atlas:implementer",
                    "prompt": TOOLS_BLOCK + "GOAL: fix the auth bug.\n",
                }
            ),
        }
        r = run_hook(payload, self.env)
        hso = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(hso["permissionDecision"], "deny")


class HookPathMatchesSpecCheckTest(unittest.TestCase):
    """Whatever _unbounded_dispatch flags, the full PreToolUse path must deny from the second offense:
    a prose 'the goal:' label and a GOAL: label with no body are not finish lines."""
    root: str
    env: dict[str, str]

    FULL = (
        "SCOPE: implement/low\nGOAL: do x\nDELIVERABLE: y\nSUCCESS CRITERIA: z\n"
        "OUT OF SCOPE: w\nSTOP CONDITIONS: v\nREPORT: STATUS, STEPS, EVIDENCE\n"
        + TOOLS_BLOCK
    )
    setUp = SpecAdvisoryFirstOffenseTest.setUp
    tearDown = SpecAdvisoryFirstOffenseTest.tearDown
    CASES = {
        "prose-goal-label": FULL.replace("GOAL: do x", "the goal: do x"),
        "empty-goal": FULL.replace("GOAL: do x", "GOAL:"),
        "empty-deliverable": FULL.replace("DELIVERABLE: y", "DELIVERABLE:"),
    }

    def _send(self, prompt):
        return run_hook(
            {
                "session_id": "sess-1",
                "hook_event_name": "PreToolUse",
                "tool_name": "Agent",
                "cwd": self.root,
                "tool_input": _named(
                    {"subagent_type": "atlas:implementer", "prompt": prompt}
                ),
            },
            self.env,
        )

    def test_function_and_hook_agree_on_every_flagged_spec(self):
        sys.path.insert(0, os.path.dirname(__file__))
        import dispatch_tripwire_core as core

        self.assertIsNone(
            core._unbounded_dispatch(
                {"subagent_type": "atlas:implementer", "prompt": self.FULL}
            )
        )
        for label, prompt in self.CASES.items():
            with self.subTest(label):
                flagged = core._unbounded_dispatch(
                    {"subagent_type": "atlas:implementer", "prompt": prompt}
                )
                self.assertIsNotNone(flagged)
                self._send(self.FULL.replace("DELIVERABLE: y\n", ""))  # spend the advisory
                hso = json.loads(self._send(prompt).stdout)["hookSpecificOutput"]
                self.assertEqual(hso["permissionDecision"], "deny")
                self.assertIn("unbounded", hso["permissionDecisionReason"])


class VerifierWatchSlotTest(unittest.TestCase):
    """F5: the verifier-verdict baseline is keyed per subagent, so parallel
    verifiers in one session do not share (and mutually mask) one slot."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = Path(self.tmp)
        (self.root / ".atlas" / ".run").mkdir(parents=True)
        sys.path.insert(0, os.path.dirname(__file__))
        import dispatch_tripwire_core as dt

        self.dt = dt

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write_findings(self, n):
        (self.root / ".atlas" / ".run" / "findings.json").write_text(
            json.dumps([{"id": f"S{i}"} for i in range(n)])
        )

    def test_parallel_verifiers_get_separate_slots(self):
        self._write_findings(1)
        self.dt._stash_findings_count(self.root, "sess-v", "atlas:verifier|A")
        # Verifier A writes its verdict; verifier B is stashed afterwards and
        # must keep its own baseline, not clobber A's slot.
        self._write_findings(2)
        self.dt._stash_findings_count(self.root, "sess-v", "atlas:verifier|B")
        state = json.loads(
            (self.root / ".atlas" / ".run" / "verifier_watch.json").read_text()
        )
        self.assertEqual(state["session_id"], "sess-v")
        self.assertEqual(
            state["counts"], {"atlas:verifier|A": 1, "atlas:verifier|B": 2}
        )
        # A grew the file past its own baseline; B did not grow it past B's.
        self.assertFalse(
            self.dt._verdict_missing(self.root, "sess-v", "atlas:verifier|A")
        )
        self.assertTrue(
            self.dt._verdict_missing(self.root, "sess-v", "atlas:verifier|B")
        )

    def test_other_session_state_is_ignored(self):
        self._write_findings(1)
        self.dt._stash_findings_count(self.root, "sess-a", "atlas:verifier|A")
        self.assertFalse(
            self.dt._verdict_missing(self.root, "sess-b", "atlas:verifier|A")
        )


class ScopeGateTest(unittest.TestCase):
    """SCOPE: <class>/<effort> is required on atlas:* dispatches; the resolver owns the team.
    Payloads are built raw (not through _named's SCOPE fixture injection) so the gate sees exactly them."""
    tmp: str
    env: dict[str, str]

    setUp = TripwireTest.setUp

    def _dispatch(self, agent, scope=None, env=None, session="sess-1"):
        spec = SPEC_BLOCK.replace("SCOPE: fix/medium\n", "")
        prompt = TOOLS_BLOCK + spec + (f"SCOPE: {scope}\n" if scope else "")
        payload = {
            "session_id": session,
            "cwd": self.tmp,
            "hook_event_name": "PreToolUse",
            "tool_name": "Agent",
            "tool_input": {
                "subagent_type": agent,
                "name": COLONY_NAME,
                "prompt": prompt,
            },
        }
        return run_hook(payload, env or self.env)

    def _decision(self, r):
        if not r.stdout.strip():
            return None, ""
        out = json.loads(r.stdout)["hookSpecificOutput"]
        return out.get("permissionDecision"), out.get(
            "permissionDecisionReason"
        ) or out.get("additionalContext") or ""

    def test_a_missing_scope_denied_with_resolver_command(self):
        decision, reason = self._decision(self._dispatch("atlas:planner"))
        self.assertEqual(decision, "deny")
        self.assertIn("SCOPE: <class>/<effort>", reason)
        self.assertIn("atlas_resolve.py", reason)

    def test_b_role_outside_resolved_team_denied_with_roles(self):
        decision, reason = self._decision(self._dispatch("atlas:verifier", "fix/low"))
        self.assertEqual(decision, "deny")
        self.assertIn("['implementer']", reason)
        decision, reason = self._decision(self._dispatch("atlas:explorer", "nope/low"))
        self.assertEqual(decision, "deny")
        self.assertIn("unknown task_class", reason)

    def test_b_role_inside_team_passes_and_unmatrixed_role_passes(self):
        self.assertIsNone(
            self._decision(self._dispatch("atlas:implementer", "fix/low"))[0]
        )

    def _burst_session(self, tag=""):
        # The burst clock is per session and may live in the shared temp dir: use a session no other test touches.
        sess = f"burst-{os.getpid()}-{id(self)}-{self._testMethodName}{tag}"
        self.env = dict(self.env, ATLAS_BURST_SECS="10")
        import atlas_db

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.start_run(conn, atlas_db.register_project(conn, "/repo/x"), sess)
        atlas_db.mark_orchestrating(conn, sess)
        conn.close()
        return sess

    def _returned(self, sess):
        """PostToolUse:Agent for a foreground dispatch that finished."""
        run_hook(
            {
                "session_id": sess,
                "cwd": self.tmp,
                "hook_event_name": "PostToolUse",
                "tool_name": "Agent",
                "tool_input": {"subagent_type": "atlas:implementer", "name": COLONY_NAME},
                "tool_response": "done",
            },
            self.env,
        )

    def test_c_second_concurrent_in_process_dispatch_is_denied_with_spawn_team(self):
        sess = self._burst_session()
        self.assertEqual(
            self._decision(self._dispatch("atlas:implementer", "fix/low", session=sess)),
            (None, ""),
        )
        decision, reason = self._decision(
            self._dispatch("atlas:implementer", "fix/medium", session=sess)
        )
        self.assertEqual(decision, "deny")
        self.assertIn("spawn-team", reason)
        self.assertIn("--task-file", reason)
        self.assertIn("bounded worker may stay in-process", reason)

    def _cheap_dispatch(self, agent, model, session, scope="audit/low"):
        spec = SPEC_BLOCK.replace("SCOPE: fix/medium\n", "")
        return self._decision(
            run_hook(
                {
                    "session_id": session,
                    "cwd": self.tmp,
                    "hook_event_name": "PreToolUse",
                    "tool_name": "Agent",
                    "tool_input": {
                        "subagent_type": agent,
                        "name": COLONY_NAME,
                        "model": model,
                        "prompt": TOOLS_BLOCK + spec + f"SCOPE: {scope}\n",
                    },
                },
                self.env,
            )
        )

    def test_c_parallel_cheap_read_only_exploration_is_never_denied(self):
        # each read-only role pins its own cheap model; naming the pin is not an override
        for agent, model, scope in (
            ("atlas:explorer", "haiku", "audit/low"),
            ("atlas:db-prober", "sonnet", "db/medium"),
        ):
            sess = self._burst_session(model)
            self._dispatch("atlas:implementer", "fix/low", session=sess)  # a live slot
            for _ in range(3):  # concurrent: no PostToolUse in between
                got = self._cheap_dispatch(agent, model, sess, scope)
                self.assertNotEqual(got[0], "deny", (model, got[1][:300]))
        # With tmux on PATH a read-only atlas role still passes the Agent tool in-process.
        bin_dir = tempfile.mkdtemp(dir=self.tmp)
        fake = os.path.join(bin_dir, "tmux")
        with open(fake, "w") as fh:
            fh.write("#!/bin/sh\nexit 0\n")
        os.chmod(fake, 0o700)
        env = dict(self.env, PATH=bin_dir, ATLAS_TEAM_GATE="on", ATLAS_BURST_SECS="0", ATLAS_HARNESS="", ATLAS_TOOLKIT_LOAD="")
        with patch.object(self, "env", env):
            got = self._cheap_dispatch("atlas:explorer", "haiku", self._burst_session("tmux"), "audit/low")
        self.assertNotEqual(got[0], "deny", got[1][:300])

    def test_c_parallel_exemption_follows_the_role_pin_not_the_model_param(self):
        for model in ("", "haiku"):  # the explorer's own pin is haiku: with or without the param (G1)
            sess = self._burst_session(f"explorer{model}")
            self._dispatch("atlas:implementer", "fix/low", session=sess)
            got = self._cheap_dispatch("atlas:explorer", model, sess)
            self.assertNotEqual(got[0], "deny", model)

    def test_c_parallel_stays_denied_for_an_editor(self):
        for agent, model in (("atlas:implementer", "haiku"),):
            sess = self._burst_session(f"{agent}{model}")
            self._dispatch("atlas:implementer", "fix/low", session=sess)
            self.assertEqual(
                self._cheap_dispatch(agent, model, sess)[0], "deny", (agent, model)
            )

    def test_default_burst_window_is_30s(self):
        import dispatch_tripwire_core

        self.assertEqual(dispatch_tripwire_core.BURST_SECS, 30)

    def test_c_sequential_dispatch_after_return_is_only_an_advisory(self):
        sess = self._burst_session()
        self._dispatch("atlas:implementer", "fix/low", session=sess)
        self._returned(sess)
        decision, note = self._decision(
            self._dispatch("atlas:implementer", "fix/medium", session=sess)
        )
        self.assertIsNone(decision)
        self.assertIn("spawn-team", note)
        # Budget: the advisory names the command, it does not repeat the absolute path (was 366 chars).
        self.assertIn("tmux panes", note)
        burst = note.split("\n[atlas] ADVISORY (ATLAS_TEAM_GATE=off)")[0]
        self.assertLess(len(burst), 260)

    def test_c_background_agent_post_does_not_free_the_slot(self):
        sess = self._burst_session()
        self._dispatch("atlas:implementer", "fix/low", session=sess)
        run_hook(
            {
                "session_id": sess,
                "cwd": self.tmp,
                "hook_event_name": "PostToolUse",
                "tool_name": "Agent",
                "tool_input": {"subagent_type": "atlas:implementer", "run_in_background": True},
                "tool_response": "launched",
            },
            self.env,
        )
        decision, _ = self._decision(self._dispatch("atlas:implementer", "fix/medium", session=sess))
        self.assertEqual(decision, "deny")

    def test_c_burst_secs_nan_and_inf_fall_back_to_the_default_window(self):
        for bad in ("nan", "inf"):
            sess = self._burst_session()
            self.env = dict(self.env, ATLAS_BURST_SECS=bad)
            self._dispatch("atlas:implementer", "fix/low", session=sess)
            decision, _ = self._decision(
                self._dispatch("atlas:implementer", "fix/medium", session=sess)
            )
            self.assertEqual(decision, "deny", bad)

    def test_c_mux_off_and_omp_turn_the_concurrent_deny_into_advice_or_nothing(self):
        sess = self._burst_session()
        off = dict(self.env, ATLAS_MUX="off")
        self._dispatch("atlas:implementer", "fix/low", session=sess, env=off)
        decision, note = self._decision(
            self._dispatch("atlas:implementer", "fix/medium", session=sess, env=off)
        )
        self.assertIsNone(decision)
        self.assertIn("ADVISORY (ATLAS_MUX=off)", note)
        sess = self._burst_session() + "-omp"
        omp = dict(self.env, ATLAS_TOOLKIT_LOAD="omp")
        self._dispatch("atlas:implementer", "fix/low", session=sess, env=omp)
        self.assertIsNone(
            self._decision(
                self._dispatch("atlas:implementer", "fix/medium", session=sess, env=omp)
            )[0]
        )

    def test_d_kill_switch_restores_advisory(self):
        env = dict(self.env, ATLAS_SCOPE_GATE="off")
        decision, note = self._decision(self._dispatch("atlas:planner", env=env))
        self.assertIsNone(decision)
        self.assertIn("ADVISORY", note)
        self.assertIn("atlas_resolve.py", note)

    def test_e_workers_and_non_atlas_agents_unaffected(self):
        worker = dict(self.env, ATLAS_WORKER_NAME="W")
        self.assertIsNone(
            self._decision(self._dispatch("atlas:explorer", env=worker))[0]
        )
        self.assertIsNone(self._decision(self._dispatch("general-purpose-x"))[0])

    def test_f_deny_tier_survives_the_first_stop(self):
        # Live 12.2.0: the first Stop finalizes the run and no new run opens, so a
        # deny tier keyed on an OPEN run went inert for every later turn.
        import atlas_db

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.finalize_run(conn, atlas_db.current_run_id(conn, "sess-1"))
        self.assertIsNone(atlas_db.current_run_id(conn, "sess-1"))
        conn.close()
        decision, reason = self._decision(self._dispatch("atlas:planner"))
        self.assertEqual(decision, "deny")
        self.assertIn("SCOPE: <class>/<effort>", reason)

    def test_g_missing_scope_denies_even_on_first_spec_offense(self):
        # The one-time spec advisory must not wave through a dispatch with no SCOPE,
        # and must stay unspent so the corrected retry still gets it.
        os.makedirs(os.path.join(self.tmp, "docs"), exist_ok=True)
        payload = {
            "session_id": "sess-1",
            "cwd": self.tmp,
            "hook_event_name": "PreToolUse",
            "tool_name": "Agent",
            "tool_input": {
                "subagent_type": "atlas:planner",
                "name": COLONY_NAME,
                "prompt": TOOLS_BLOCK + "GOAL: map the auth path.\n",
            },
        }
        decision, reason = self._decision(run_hook(payload, self.env))
        self.assertEqual(decision, "deny")
        self.assertIn("SCOPE: <class>/<effort>", reason)
        payload["tool_input"]["prompt"] += "SCOPE: implement/high\n"
        decision, note = self._decision(run_hook(payload, self.env))
        self.assertIsNone(decision)
        self.assertIn("ADVISORY", note)

    def _raw(self, agent, prompt):
        _fake_lean_ctx(self.env, self.tmp)
        payload = {
            "session_id": "sess-1",
            "cwd": self.tmp,
            "hook_event_name": "PreToolUse",
            "tool_name": "Agent",
            "tool_input": {
                "subagent_type": agent,
                "name": COLONY_NAME,
                "prompt": prompt,
            },
        }
        return self._decision(run_hook(payload, self.env))

    def test_h_effort_and_class_aliases_resolve(self):
        # Live denials: `SCOPE explore/med`, `research/med`, `feature/medium`.
        for scope in ("audit/med", "explore/med", "research/hi", "audit/lo"):
            self.assertIsNone(
                self._decision(self._dispatch("atlas:explorer", scope))[0], scope
            )
        self.assertIsNone(
            self._decision(self._dispatch("atlas:implementer", "feature/medium"))[0]
        )

    def test_i_deny_suggests_a_scope_line_for_the_role(self):
        _, reason = self._decision(self._dispatch("atlas:docs-curator"))
        self.assertIn("SCOPE: docs/medium", reason)
        _, reason = self._decision(self._dispatch("atlas:implementer", "verify/low"))
        self.assertIn("SCOPE: implement/medium", reason)

    def test_j_two_distinct_scope_lines_are_denied(self):
        # One dispatch carries one SCOPE line: a prompt must not pass on whichever of several fits.
        spec = SPEC_BLOCK.replace("SCOPE: fix/medium\n", "")
        prompt = f"SCOPE: docs/low\n{TOOLS_BLOCK}{spec}SCOPE: verify/medium\n"
        self.assertEqual(self._raw("atlas:verifier", prompt)[0], "deny")

    def test_k_toolkit_scope_spec_problems_arrive_in_one_deny(self):
        decision, reason = self._raw("atlas:planner", "GOAL: map it.\n")
        self.assertEqual(decision, "deny")
        for needle in ("TOOLS block", "SCOPE: <class>/<effort>", "unbounded: missing"):
            self.assertIn(needle, reason)


class BurstNoteUnitTest(unittest.TestCase):
    """_burst_note: the first dispatch of a session is never inside the window, even when the clock
    equals the window exactly (time.time is pinned, so no wall-clock dependence)."""

    def setUp(self):
        sys.path.insert(0, os.path.dirname(__file__))
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import dispatch_tripwire_core as dispatch_tripwire

        self.dt = dispatch_tripwire
        reach = patch.object(self.dt, "_lean_ctx_reachable", return_value=True)
        reach.start()
        self.addCleanup(reach.stop)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        env = {"ATLAS_BURST_SECS": "10", "ATLAS_HARNESS": "", "ATLAS_TOOLKIT_LOAD": ""}
        p = patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)

    def note(self, now, session="burst-unit"):
        with patch("time.time", return_value=now):
            return self.dt._burst_note(self.root, session)

    def test_first_dispatch_at_exactly_the_window_is_silent(self):
        self.assertEqual(self.note(10.0), (False, ""))

    def test_second_dispatch_inside_window_is_advisory_and_outside_is_silent(self):
        self.assertEqual(self.note(1000.0), (False, ""))
        concurrent, text = self.note(1004.0)  # first never returned: slot still open
        self.assertTrue(concurrent)
        self.assertTrue(text.startswith("DENY"))
        # R073(2): a worker still running long after the burst window keeps its slot (held up to the hold cap)
        self.assertTrue(self.note(1100.0)[0])
        self.assertEqual(self.note(1100.0 + 400.0, "burst-unit-2")[0], False)
        self.assertEqual(self.note(5000.0), (False, ""))  # a lost slot (no PostToolUse) expires past the hold cap


class RoleBlockAndIsDenyUnitTest(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, os.path.dirname(__file__))
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import dispatch_tripwire_core as dispatch_tripwire

        self.dt = dispatch_tripwire
        reach = patch.object(self.dt, "_lean_ctx_reachable", return_value=True)
        reach.start()
        self.addCleanup(reach.stop)

    def test_role_block_lists_every_required_spec_label(self):
        with patch.dict(os.environ, {"ATLAS_TOOLKIT_LOAD": ""}):
            block = self.dt._role_block("atlas:implementer")
        self.assertTrue(block.startswith('Agent(subagent_type="atlas:implementer"'))
        self.assertTrue(block.endswith(")"))
        for label in ("TOOLS:", "GOAL:", "DELIVERABLE:", "SUCCESS CRITERIA:", "OUT OF SCOPE:", "STOP CONDITIONS:", "REPORT:"):
            self.assertIn(label, block)
        with patch.dict(os.environ, {"ATLAS_TOOLKIT_LOAD": "omp"}):
            self.assertTrue(self.dt._role_block("atlas:implementer").startswith('task(agent="implementer"'))

    def test_role_block_of_the_mechanical_tier_carries_a_capped_steps_line(self):
        agent, cap = self.dt._mechanical_tier()
        with patch.dict(os.environ, {"ATLAS_TOOLKIT_LOAD": ""}):
            self.assertIn(f"STEPS: 1. <exact step> 2. <exact step> (numbered, at most {cap})", self.dt._role_block("atlas:" + agent))
            self.assertNotIn("STEPS:", self.dt._role_block("atlas:implementer"))

    def test_mechanical_tier_defaults_when_protocol_file_is_unreadable(self):
        with patch.dict(self.dt._PROTOCOL_CACHE, {}, clear=True), patch.object(
            self.dt, "_PROTOCOL_FILE", Path("/nonexistent/worker-protocol.json")
        ):
            self.assertEqual(self.dt._mechanical_tier(), ("runner", 7))

    def test_tier_accepted_rejects_a_value_outside_the_allow_list_with_false(self):
        tinput = {"prompt": "SCOPE: fix/medium\n"}
        self.assertIs(self.dt._tier_accepted(tinput, "implementer", "no-such-model", "model"), False)
        self.assertIs(self.dt._tier_accepted(tinput, "implementer", "no-such-effort", "effort"), False)

    def test_is_deny_parses_the_decision(self):
        def out(decision):
            return json.dumps({"hookSpecificOutput": {"permissionDecision": decision}})

        self.assertIs(self.dt._is_deny(out("deny")), True)
        self.assertIs(self.dt._is_deny(out("allow")), False)
        self.assertIs(self.dt._is_deny("not json"), False)
        self.assertIs(self.dt._is_deny("{}"), False)
        self.assertIs(self.dt._is_deny(""), False)


class TeamGateTest(unittest.TestCase):
    """dispatch_denied:team: with tmux on PATH every in-process working-role dispatch is denied, the first one
    and a one-seat scope too. Closing roles are exempt; no tmux, omp or ATLAS_TEAM_GATE=off keeps the
    advisory path."""
    tmp: str
    env: dict[str, str]

    setUp = TripwireTest.setUp
    _decision = ScopeGateTest._decision

    def _bin(self, with_tmux):
        d = tempfile.mkdtemp(dir=self.tmp)
        if with_tmux:
            fake = os.path.join(d, "tmux")
            with open(fake, "w") as fh:
                fh.write("#!/bin/sh\nexit 0\n")
            os.chmod(fake, 0o700)
        return d

    def _env(self, with_tmux=True, **extra):
        env = dict(self.env, PATH=self._bin(with_tmux), ATLAS_BURST_SECS="0", **extra)
        env["ATLAS_TEAM_GATE"] = "on"
        env.update(extra)
        return env

    def _dispatch(self, agent, scope, env):
        spec = SPEC_BLOCK.replace("SCOPE: fix/medium\n", "")
        payload = {
            "session_id": "sess-1",
            "cwd": self.tmp,
            "hook_event_name": "PreToolUse",
            "tool_name": "Agent",
            "tool_input": {
                "subagent_type": agent,
                "name": COLONY_NAME,
                "prompt": TOOLS_BLOCK + spec + f"SCOPE: {scope}\n",
            },
        }
        return self._decision(run_hook(payload, env))

    def _friction(self):
        import atlas_db

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        try:
            return [r[0] for r in conn.execute("SELECT category FROM friction_events")]
        finally:
            conn.close()

    def test_first_working_dispatch_is_denied_with_the_team_command(self):
        env = self._env()
        decision, reason = self._dispatch("atlas:implementer", "fix/medium", env)
        self.assertEqual(decision, "deny")
        # 17.28.0 ROUTE wording: the command carries the class, effort and a real --task-file brief.
        self.assertTrue(reason.startswith("ROUTE - this work goes to a tmux team: run the command below"), reason)
        m = re.search(r"atlas_mux\.py\" spawn-team --class fix --effort medium --task-file (\S+)", reason)
        assert m is not None, reason
        self.assertNotIn("--role", reason)  # a code-change class routes to the full matrix team
        self.assertTrue(os.path.isfile(m.group(1)), m.group(1))
        with open(m.group(1), encoding="utf-8") as fh:
            self.assertIn("SCOPE: fix/medium", fh.read())
        self.assertIn('atlas_crew.py run --spec S --files G --goal "..."', reason)
        self.assertIn("dispatch_denied:team", self._friction())
        self.assertNotIn("SCOPE: audit/low", reason)
        self.assertIn("run the command below", reason)
        # The absolute scripts dir and brief path depend on the machine and TMPDIR: cap only the prose.
        sm = re.search(r'python3 "(/[^"]+)/atlas_mux\.py"', reason)
        assert sm is not None, reason
        prose = reason.replace(sm.group(1), "/S").replace(m.group(1), "/B")
        self.assertLess(len(prose.encode("utf-8")), 600, prose)
        reason.encode("ascii")

    def test_deny_length_does_not_depend_on_the_plugin_root(self):
        env = self._env(CLAUDE_PLUGIN_ROOT="/" + "r" * 199)
        decision, reason = self._dispatch("atlas:implementer", "fix/medium", env)
        self.assertEqual(decision, "deny")
        # The command must run as pasted: the real scripts path, never the unset ${CLAUDE_PLUGIN_ROOT}
        # placeholder (so the length follows the root and is no longer bounded).
        self.assertNotIn("${CLAUDE_PLUGIN_ROOT}", reason)
        self.assertIn("/" + "r" * 199 + '/scripts/atlas_mux.py"', reason)
        self.assertIn("atlas_crew.py run --spec", reason)

    def _launch(self, env):
        cmd = 'python3 "/opt/plug/atlas/scripts/atlas_mux.py" spawn-team --class fix --effort medium --paths a'
        payload = {
            "session_id": "sess-1",
            "cwd": self.tmp,
            "hook_event_name": "PostToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": cmd},
        }
        run_hook(payload, env)

    def test_every_working_dispatch_is_denied(self):
        env = self._env()
        self.assertEqual(self._dispatch("atlas:implementer", "fix/medium", env)[0], "deny")
        self.assertEqual(self._dispatch("atlas:implementer", "fix/medium", env)[0], "deny")

    def test_team_launched_this_run_still_denies_in_process_workers(self):
        env = self._env()
        self._launch(env)
        self.assertEqual(self._dispatch("atlas:implementer", "fix/medium", env)[0], "deny")

    def test_closing_roles_run_in_process_without_tmux(self):
        env = self._env(with_tmux=False)
        for role, scope in (("planner", "implement/high"), ("verifier", "implement/medium"), ("docs-curator", "docs/low")):
            self.assertIsNone(self._dispatch("atlas:" + role, scope, env)[0], role)

    def test_closing_and_read_only_roles_run_in_process_with_tmux(self):
        env = self._env()
        for role, cls, effort in (
            ("explorer", "fix", "medium"),
            ("db-prober", "db", "low"),
            ("planner", "implement", "high"),
            ("verifier", "implement", "medium"),
            ("completeness-critic", "verify", "high"),
            ("docs-curator", "docs", "low"),
            ("docs-auditor", "docs", "medium"),
        ):
            self.assertIsNone(self._dispatch("atlas:" + role, f"{cls}/{effort}", env)[0], role)

    def test_omp_keeps_the_advisory(self):
        env = self._env(ATLAS_HARNESS="omp")
        self.assertIsNone(self._dispatch("atlas:implementer", "fix/medium", env)[0])

    def test_no_tmux_keeps_the_advisory(self):
        env = self._env(with_tmux=False)
        self._dispatch("atlas:implementer", "fix/medium", env)
        decision, note = self._dispatch("atlas:implementer", "fix/medium", env)
        self.assertIsNone(decision)
        self.assertIn("ADVISORY (no tmux)", note)

    def test_team_gate_off_allows(self):
        env = self._env(ATLAS_TEAM_GATE="off")
        self._dispatch("atlas:implementer", "fix/medium", env)
        decision, note = self._dispatch("atlas:implementer", "fix/medium", env)
        self.assertIsNone(decision)
        self.assertIn("[atlas] ADVISORY (ATLAS_TEAM_GATE=off)", note)
        self.assertIn("spawn-team --class fix --effort medium", note)

    def test_single_seat_scope_is_denied(self):
        env = self._env()
        decision, reason = self._dispatch("atlas:implementer", "fix/low", env)
        self.assertEqual(decision, "deny")
        self.assertIn("spawn-team --class fix --effort low", reason)
        self.assertNotIn("--role", reason)


class ForeignAgentTeamRouteTest(unittest.TestCase):
    """With tmux on PATH a user-level or built-in agent type is routed to a team, armed or not."""
    tmp: str
    env: dict[str, str]

    _decision = ScopeGateTest._decision
    _bin = TeamGateTest._bin
    _env = TeamGateTest._env

    def setUp(self):
        TripwireTest.setUp(self)  # seeds the armed session sess-1
        import atlas_db

        conn = atlas_db.connect(self.env["ATLAS_DB"])
        atlas_db.start_run(conn, atlas_db.register_project(conn, "/repo/x"), "sess-u")  # never armed
        conn.close()

    def _dispatch(self, agent, session="sess-u", env=None, prompt="review the codebase", **payload_extra):
        tinput = {"prompt": prompt}
        if agent is not None:
            tinput["subagent_type"] = agent
        payload = {
            "session_id": session,
            "cwd": self.tmp,
            "hook_event_name": "PreToolUse",
            "tool_name": "Agent",
            "tool_input": tinput,
            **payload_extra,
        }
        return self._decision(run_hook(payload, env or self._env()))

    def _assert_routed(self, got, cls, prompt="review the codebase"):
        decision, reason = got
        self.assertEqual(decision, "deny", reason)
        self.assertTrue(reason.startswith("ROUTE - this work goes to a tmux team"), reason)
        m = re.search(r"spawn-team --class (\S+) --effort \S+ --task-file (\S+)", reason)
        assert m is not None, reason
        self.assertEqual(m.group(1), cls, reason)
        with open(m.group(2), encoding="utf-8") as fh:
            self.assertEqual(fh.read(), prompt)

    def test_user_agent_is_routed_from_the_first_dispatch_armed_or_not(self):
        for session in ("sess-u", "sess-1"):
            for _ in range(2):
                self._assert_routed(self._dispatch("Code Reviewer", session), "audit")

    def test_unarmed_builtins_are_routed(self):
        for agent, cls in (("general-purpose", "implement"), ("Explore", "audit"), ("PLAN", "audit"),
                           ("", "implement"), (None, "implement")):
            with self.subTest(agent=agent):
                self._assert_routed(self._dispatch(agent), cls)

    def test_foreign_dispatch_without_scope_starts_one_worker(self):
        reason = self._dispatch("Code Reviewer")[1]
        self.assertIn("--effort low ", reason)
        sys.path.insert(0, os.path.dirname(__file__))
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_resolve
        import tripwire_dispatch_spec as spec

        for cls in {c for c, _ in spec._NAME_CLASS} | {"implement"}:
            with self.subTest(cls=cls):
                self.assertEqual(len(atlas_resolve.resolve(cls, "low")["team"]), 1)

    def test_class_comes_from_scope_line_then_type_name(self):
        for agent, cls in (("qa-runner", "test"), ("Debugger", "fix"), ("test-planner", "test")):
            with self.subTest(agent=agent):
                self._assert_routed(self._dispatch(agent), cls)
        prompt = "SCOPE: docs/low\nwrite it up"
        self._assert_routed(self._dispatch("Code Reviewer", prompt=prompt), "docs", prompt)

    def test_never_routed(self):
        for agent in ("fork", "Claude-Code-Guide", "statusline-setup", "web-fetch", "armada:it-ops",
                      "understand-anything:graph-reviewer"):
            for session in ("sess-u", "sess-1"):
                with self.subTest(agent=agent, session=session):
                    self.assertIsNone(self._dispatch(agent, session)[0])
        for label, env in (
            ("worker", self._env(ATLAS_WORKER_NAME="W")),
            ("omp", self._env(ATLAS_HARNESS="omp")),
            ("no tmux", self._env(with_tmux=False)),
            ("gate off", self._env(ATLAS_TEAM_GATE="off")),
        ):
            for session in ("sess-u", "sess-1"):
                with self.subTest(label=label, session=session):
                    self.assertIsNone(self._dispatch("Code Reviewer", session, env)[0])
        off = self._env(ATLAS_BUILTIN_AGENT_NUDGE="off")
        for agent in ("general-purpose", "Explore", ""):
            with self.subTest(agent=agent):
                self.assertIsNone(self._dispatch(agent, env=off)[0])
        # a nested dispatch keeps the nesting deny, not a team route
        self.assertNotIn("ROUTE -", self._dispatch("Code Reviewer", agent_id="a1")[1] or "")


class TeamGateUnitTest(unittest.TestCase):
    """_scope_gate in-process with a pinned clock: with tmux on PATH every working dispatch is denied with code
    `team`, even outside the burst window."""

    def setUp(self):
        sys.path.insert(0, os.path.dirname(__file__))
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import dispatch_tripwire_core as dispatch_tripwire

        self.dt = dispatch_tripwire
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        env = {"ATLAS_BURST_SECS": "10", "ATLAS_HARNESS": "", "ATLAS_TOOLKIT_LOAD": "", "ATLAS_TEAM_GATE": "on"}
        p = patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)
        self.denied = []

    def _gate(self, now, agent="atlas:implementer", scope="fix/medium", tmux: str | None = "/usr/bin/tmux"):
        tinput = {"subagent_type": agent, "prompt": f"SCOPE: {scope}\n"}
        self.denied = []
        with patch("time.time", return_value=now), patch("shutil.which", return_value=tmux), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.dt._scope_gate(lambda code, text: self.denied.append(code), tinput, self.root, "team-unit", "run-1")
        return self.denied, out.getvalue()

    def _first_returned(self):
        """The first in-process dispatch finished (its PostToolUse): since R073 an open slot outlives the burst
        window, so a sequential 2nd dispatch has to follow a return to count as sequential."""
        with self.dt._name_state(self.root, "team-unit") as st:
            st["open"] = []

    def test_read_only_audit_dispatch_is_not_denied(self):
        """Without tmux a read-only dispatch runs in-process and does not eat the advisory counter."""
        denied, out = self._gate(1000.0, agent="atlas:explorer", scope="audit/medium", tmux=None)
        self.assertEqual(denied, [])
        self.assertNotIn("in-process working dispatch", out)

    def test_read_only_audit_dispatch_is_allowed_with_tmux(self):
        self.assertEqual(self._gate(1000.0, agent="atlas:explorer", scope="audit/low")[0], [])
        self.assertEqual(self._gate(1100.0, agent="atlas:explorer", scope="audit/medium")[0], ["team"])
        self.assertTrue(self.dt._is_read_only_role("atlas:db-prober"))
        self.assertFalse(self.dt._is_read_only_role("atlas:implementer"))

    def test_first_implementer_is_denied(self):
        self.assertEqual(self._gate(1000.0)[0], ["team"])
        self.assertEqual(self._gate(1030.0)[0], ["team"])

    def test_first_low_scope_dispatch_is_denied(self):
        self.assertEqual(self._gate(1000.0, agent="atlas:implementer", scope="fix/low")[0], ["team"])

    def test_team_launch_does_not_allow_in_process_workers(self):
        self.dt._mark_team_launched(self.root, "team-unit", "run-1")
        self.assertEqual(self._gate(1030.0)[0], ["team"])

    def test_closing_role_is_not_denied(self):
        self.assertEqual(self._gate(1000.0, agent="atlas:verifier", scope="implement/medium", tmux=None)[0], [])

    def test_closing_role_is_allowed_with_tmux(self):
        self.assertEqual(self._gate(1000.0, agent="atlas:verifier", scope="implement/medium")[0], [])

    def _route(self, agent, scope):
        tinput = {"subagent_type": agent, "prompt": f"SCOPE: {scope}\n"}
        with patch("shutil.which", return_value="/usr/bin/tmux"):
            return self.dt._team_note(self.root, "team-unit", tinput, "run-1")

    def test_one_seat_runner_route_keeps_the_role_flag(self):
        blocked, text = self._route("atlas:runner", "verify/low")
        self.assertTrue(blocked)
        self.assertIn("spawn-team --role runner --class verify --effort low", text)

    def test_code_change_route_is_a_full_team_without_role_flag(self):
        for cls in ("implement", "fix", "db", "test", "ui-test"):
            blocked, text = self._route("atlas:implementer", f"{cls}/medium")
            self.assertTrue(blocked, cls)
            self.assertNotIn("--role", text, cls)
            self.assertIn("a full team with a `## member:` heading per slice", text)
            self.assertNotIn("--count", text)

    def test_omp_is_advisory(self):
        with patch.dict(os.environ, {"ATLAS_HARNESS": "omp"}):
            self._gate(1000.0)
            denied, out = self._gate(1030.0)
        self.assertEqual(denied, [])
        self.assertIn("[atlas] ADVISORY (omp)", out)

    def test_new_run_key_restarts_the_advisory_count(self):
        self._gate(1000.0, tmux=None)
        tinput = {"subagent_type": "atlas:explorer", "prompt": "SCOPE: audit/medium\n"}
        with patch("time.time", return_value=1030.0), patch("shutil.which", return_value=None), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.dt._scope_gate(lambda c, t: self.denied.append(c), tinput, self.root, "team-unit", "run-2")
        self.assertEqual(self.denied, [])
        self.assertNotIn("in-process working dispatch", out.getvalue())

    def test_gate_off_is_advisory_with_the_spawn_command(self):
        with patch.dict(os.environ, {"ATLAS_TEAM_GATE": "off"}):
            self._gate(1000.0)
            self._first_returned()
            denied, out = self._gate(1030.0)
        self.assertEqual(denied, [])
        self.assertIn("[atlas] ADVISORY (ATLAS_TEAM_GATE=off)", out)
        self.assertIn("spawn-team --class fix --effort medium", out)

    def test_no_tmux_is_advisory(self):
        self._gate(1000.0, tmux=None)
        self._first_returned()
        denied, out = self._gate(1030.0, tmux=None)
        self.assertEqual(denied, [])
        self.assertIn("ADVISORY (no tmux)", out)

    def test_working_role_helper(self):
        for role in ("planner", "verifier", "completeness-critic", "docs-curator", "docs-auditor"):
            self.assertFalse(self.dt._is_working_role("atlas:" + role), role)
        self.assertTrue(self.dt._is_working_role("atlas:explorer"))
        self.assertTrue(self.dt._is_working_role("atlas-implementer"))
        self.assertFalse(self.dt._is_working_role("general-purpose"))

    def test_resolved_scope_fallback_and_fail_open(self):
        tinput = {"subagent_type": "atlas:implementer", "prompt": "no scope line"}
        fake = type(sys)("prompt_optimizer_core")
        fake.resolved_scope = lambda session, root=None: {"task_class": "audit", "effort": "high", "working_seats": 3}
        with patch.dict(sys.modules, {"prompt_optimizer_core": fake}):
            self.assertEqual(self.dt._working_seats(tinput, self.root, "s"), ("audit", "high", 3))
        broken = type(sys)("prompt_optimizer_core")
        with patch.dict(sys.modules, {"prompt_optimizer_core": broken}):
            self.assertIsNone(self.dt._working_seats(tinput, self.root, "s"))


class MutationSurvivorKillTest(unittest.TestCase):
    """Round-2 mutation survivors in dispatch_tripwire_core: each test pins one exact value."""

    def setUp(self):
        sys.path.insert(0, os.path.dirname(__file__))
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import dispatch_tripwire_core as dispatch_tripwire

        self.dt = dispatch_tripwire
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def _findings(self, payload):
        path = self.root.joinpath(*self.dt.FINDINGS_RELPATH)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload), encoding="utf-8")

    def test_findings_count_non_list_findings_value_is_zero(self):
        """A findings.json whose `findings` key is not a list counts 0, not 1."""
        self._findings({"findings": "not-a-list"})
        self.assertEqual(self.dt._findings_count(self.root), 0)
        self._findings({"findings": [{"id": "a"}, {"id": "b"}]})
        self.assertEqual(self.dt._findings_count(self.root), 2)

    def test_scope_suggestion_splits_only_on_first_colon(self):
        """`atlas:extra:implementer` is not the implementer role: no suggestion. A 2-split would trim it to one."""
        self.assertEqual(
            self.dt._scope_suggestion("atlas:implementer"),
            "\nFor atlas:implementer use: SCOPE: implement/medium",
        )
        self.assertEqual(self.dt._scope_suggestion("atlas:extra:implementer"), "")

    def test_working_seats_falls_back_to_first_resolvable_scope_when_role_absent(self):
        """The SCOPE resolves but its team lacks the role: return that first scope, not None."""
        tinput = {
            "subagent_type": "atlas:implementer",
            "prompt": "SCOPE: audit/medium\n",
        }
        broken = type(sys)(
            "prompt_optimizer_core"
        )  # no resolved_scope: the later fallback would give None
        with patch.dict(sys.modules, {"prompt_optimizer_core": broken}):
            got = self.dt._working_seats(tinput, self.root, "s")
        self.assertIsNotNone(got)
        self.assertEqual(got[:2], ("audit", "medium"))
        self.assertIsInstance(got[2], int)

    def test_merge_context_returns_one_merged_document(self):
        def doc(ctx):
            return json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "additionalContext": ctx,
                    }
                }
            )

        merged = self.dt._merge_context(doc("tripwire"), doc("extra"))
        self.assertIsNotNone(merged)
        self.assertTrue(merged.endswith("\n"))
        spec = json.loads(merged)["hookSpecificOutput"]
        self.assertEqual(spec["additionalContext"], "extra\n\ntripwire")


class ShellTeamLaunchResetTest(unittest.TestCase):
    """2026-11-10: the lead ran one team and one crew and still got `[atlas] Routing note: 4 inline ops, no dispatch`.
    A Bash or ctx_shell call that runs atlas_mux.py spawn-team or atlas_crew.py run is a dispatch."""

    setUp = ReadOnlyInvestigationTest.setUp
    tearDown = ReadOnlyInvestigationTest.tearDown
    _call = ReadOnlyInvestigationTest._call
    _count = ReadOnlyInvestigationTest._count

    CREW = 'python3 "/opt/plug/atlas/scripts/atlas_crew.py" run --spec s.md --files "a/*.py" --goal "g"'
    SPAWN = 'python3 "/opt/plug/atlas/scripts/atlas_mux.py" spawn-team --class audit --effort medium --paths a'

    def _saturate(self):
        for _ in range(4):
            self._call("PostToolUse", "Bash", {"command": "touch a.txt"})
        self.assertEqual(self._count(), 4)

    def test_launchers_reset_the_count_and_next_op_is_op_one(self):
        for tool, cmd in (
            ("Bash", self.CREW),
            ("mcp__lean-ctx__ctx_shell", self.SPAWN),
            ("mcp__lean-ctx__ctx_shell", self.CREW),
        ):
            self._saturate()
            r = self._call("PreToolUse", tool, {"command": cmd})
            self.assertNotIn('"permissionDecision": "deny"', r.stdout, cmd)
            self._call("PostToolUse", tool, {"command": cmd})
            self.assertEqual(self._count(), 0, (tool, cmd))
            self._call("PostToolUse", "Bash", {"command": "touch b.txt"})
            self.assertEqual(self._count(), 1, (tool, cmd))
            for _ in range(3):
                self._call("PostToolUse", "Bash", {"command": "touch c.txt"})
            self._call("PostToolUse", tool, {"command": cmd})

    def test_other_crew_verbs_are_not_a_dispatch(self):
        self._saturate()
        self._call("PostToolUse", "Bash", {"command": 'python3 "/x/atlas_crew.py" plan --spec s'})
        self.assertGreaterEqual(self._count(), 4)



class ToolReachabilityTest(unittest.TestCase):
    """Never demand or recommend a tool that is not installed: the toolkit-gap deny, the pasted TOOLS
    line and the once-per-session Read/Bash nudges all follow the detection the Grep/Glob policy uses
    (binary on PATH AND an MCP server configured for the project)."""

    BARE = {"subagent_type": "atlas:implementer", "prompt": "GOAL: do it\n"}

    def setUp(self):
        import dispatch_tripwire_core as dispatch_tripwire

        self.dt = dispatch_tripwire
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "docs").mkdir()
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        env = {k: v for k, v in os.environ.items() if k != "ATLAS_TOOLKIT_LOAD"}
        env["HOME"] = str(self.home)
        p = patch.dict(os.environ, env, clear=True)
        p.start()
        self.addCleanup(p.stop)

    def _configure_lean(self):
        (self.root / ".mcp.json").write_text(
            json.dumps({"mcpServers": {"lean-ctx": {"command": "lean-ctx"}}})
        )

    def _which(self, available):
        return patch.object(
            self.dt.shutil, "which", return_value="/bin/lean-ctx" if available else None
        )

    def test_gap_is_not_denied_when_lean_ctx_is_absent(self):
        with self._which(False):
            self.assertIsNone(self.dt._toolkit_gap(self.BARE, self.root))
        self._configure_lean()
        with self._which(False):  # configured but the binary is off PATH
            self.assertIsNone(self.dt._toolkit_gap(self.BARE, self.root))

    def test_gap_is_not_denied_when_the_server_is_only_named_in_an_enabled_list(self):
        # enabledMcpjsonServers approves servers that .mcp.json defines; with no definition anywhere
        # nothing can load, so a TOOLS line naming lean-ctx cannot be obeyed.
        (self.root / ".claude").mkdir()
        (self.root / ".claude" / "settings.json").write_text(
            json.dumps({"enabledMcpjsonServers": ["lean-ctx"]})
        )
        with self._which(True):
            self.assertIsNone(self.dt._toolkit_gap(self.BARE, self.root))

    def test_gap_is_not_denied_when_the_server_is_disabled(self):
        self._configure_lean()
        (self.root / ".claude").mkdir()
        (self.root / ".claude" / "settings.local.json").write_text(
            json.dumps({"disabledMcpjsonServers": ["lean-ctx"]})
        )
        with self._which(True):
            self.assertIsNone(self.dt._toolkit_gap(self.BARE, self.root))
        (self.root / ".claude" / "settings.local.json").unlink()
        (self.home / ".claude.json").write_text(
            json.dumps({"projects": {str(self.root): {"disabledMcpServers": ["lean-ctx"]}}})
        )
        with self._which(True):
            self.assertIsNone(self.dt._toolkit_gap(self.BARE, self.root))

    def test_native_policy_and_toolkit_gate_share_the_loadable_check(self):
        # A session must never be denied native Grep/Glob while lean-ctx cannot load: the policy's server
        # key and the toolkit gate's loadable check are one decision.
        root, home = self.root, self.home
        (root / ".claude").mkdir()
        settings = root / ".claude" / "settings.json"
        local = root / ".claude" / "settings.local.json"
        defined = {"mcpServers": {"lean-ctx": {"command": "lean-ctx"}}}
        scenarios = {
            "enabled-name-only": (lambda: settings.write_text(json.dumps({"enabledMcpjsonServers": ["lean-ctx"]})), False),
            "defined-but-disabled": (
                lambda: (
                    self._configure_lean(),
                    local.write_text(json.dumps({"disabledMcpjsonServers": ["lean-ctx"]})),
                ),
                False,
            ),
            "defined-and-enabled": (
                lambda: (
                    self._configure_lean(),
                    settings.write_text(json.dumps({"enabledMcpjsonServers": ["lean-ctx"]})),
                ),
                True,
            ),
            "defined-in-home-claude-json": (
                lambda: (home / ".claude.json").write_text(json.dumps(defined)),
                True,
            ),
        }
        for name, (setup, expected) in scenarios.items():
            for f in (settings, local, root / ".mcp.json", home / ".claude.json"):
                f.unlink(missing_ok=True)
            setup()
            self.assertEqual(bool(self.dt._lean_ctx_server_key(root)), expected, name)
            self.assertEqual(self.dt._lean_ctx_loadable(root), expected, name)

    def test_server_defined_only_by_a_plugin_or_mcp_config_flag_is_not_observable(self):
        # The hook reads settings files only: a plugin's bundled server or an `--mcp-config <file>` server
        # is in none of them, so both decisions say "not loadable" (native tools stay allowed).
        (self.home / ".claude").mkdir()
        (self.home / ".claude" / "settings.json").write_text(
            json.dumps({"enabledPlugins": {"lean-ctx@market": True}})
        )
        (self.root / "extra-mcp.json").write_text(
            json.dumps({"mcpServers": {"lean-ctx": {"command": "lean-ctx"}}})
        )
        self.assertIsNone(self.dt._lean_ctx_server_key(self.root))
        self.assertFalse(self.dt._lean_ctx_loadable(self.root))

    def test_gap_is_denied_when_lean_ctx_is_reachable(self):
        self._configure_lean()
        with self._which(True):
            self.assertEqual(
                self.dt._toolkit_gap(self.BARE, self.root), "atlas:implementer"
            )

    def test_role_block_pastes_a_tools_line_only_when_reachable(self):
        with self._which(False):
            self.assertNotIn("TOOLS:", self.dt._role_block("atlas:implementer", self.root))
        self._configure_lean()
        with self._which(True):
            self.assertIn("TOOLS:", self.dt._role_block("atlas:implementer", self.root))

    def _nudge(self, tool):
        out = io.StringIO()
        payload = dict(
            hook_event_name="PreToolUse",
            tool_name=tool,
            session_id="reach-" + tool,
            cwd=str(self.root),
        )
        with patch.dict(os.environ, {"ATLAS_TRIPWIRE_HARD": "off"}), contextlib.redirect_stdout(out):
            handled, nudge = self.dt._native_tool_policy(payload)
            self.dt._emit_nudge(nudge)
        return out.getvalue()

    def test_read_and_bash_nudges_are_silent_when_no_tool_is_available(self):
        with self._which(False):
            self.assertEqual(self._nudge("Read"), "")
            self.assertEqual(self._nudge("Bash"), "")

    def test_nudges_name_only_the_available_tools(self):
        self._configure_lean()
        with self._which(True):
            self.assertIn("ctx_read", self._nudge("Read"))
            bash = self._nudge("Bash")
        self.assertIn("ctx_shell", bash)
        self.assertNotIn("context-mode", bash)

    def test_bash_nudge_names_context_mode_alone_when_only_it_is_enabled(self):
        (self.home / ".claude").mkdir()
        (self.home / ".claude" / "settings.json").write_text(
            json.dumps({"enabledPlugins": {"context-mode@context-mode": True}})
        )
        with self._which(False):
            self.assertEqual(self._nudge("Read"), "")
            bash = self._nudge("Bash")
        self.assertIn("ctx_execute", bash)
        self.assertNotIn("lean-ctx", bash)


class CloseDispatchSlotTest(unittest.TestCase):
    SESSION = "slot-unit"

    def setUp(self):
        sys.path.insert(0, os.path.dirname(__file__))
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import dispatch_tripwire_core as dispatch_tripwire

        self.dt = dispatch_tripwire
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.SESSION = f"slot-unit-{self.id()}-{os.getpid()}"  # state is keyed by (root, session)
        self.cwd = Path(tmp.name)
        self.root = self.dt.find_root(self.cwd)  # the root PostToolUse derives from the payload cwd
        env = {"ATLAS_BURST_SECS": "10", "ATLAS_HARNESS": "", "ATLAS_TOOLKIT_LOAD": ""}
        p = patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)

    def open(self, now, tuid, exempt=False):
        with patch("time.time", return_value=now):
            return self.dt._burst_note(self.root, self.SESSION, exempt, tool_use_id=tuid)

    def close(self, tuid):
        self.dt._close_dispatch(
            {"cwd": str(self.cwd), "session_id": self.SESSION, "tool_use_id": tuid, "tool_input": {}}
        )

    def slots(self):
        with self.dt._name_state(self.root, self.SESSION) as st:
            return list(st.get("open", []))

    def test_out_of_order_close_pops_its_own_slot_without_a_false_deny(self):
        # A-018: exempt explorers (A, B) hold no slot, so a real dispatch right behind them
        # is not "concurrent" and their PostToolUse closes are no-ops.
        self.assertEqual(self.open(0.0, "A", exempt=True), (False, ""))
        self.assertEqual(self.open(5.0, "B", exempt=True), (False, ""))
        self.assertEqual(self.slots(), [])
        concurrent, text = self.open(6.0, "C")
        self.assertFalse(concurrent, text)
        self.assertEqual(self.slots(), [6.0])
        self.close("B")  # an exempt id nobody recorded must not free C's slot
        self.assertEqual(self.slots(), [6.0])
        self.close("C")
        self.assertEqual(self.slots(), [])

    def test_close_without_a_recorded_id_falls_back_to_the_oldest(self):
        self.open(0.0, "A")
        self.close("")  # a payload with no id (non-Claude harness): old behavior
        self.assertEqual(self.slots(), [])



class ParallelReadOnlyExemptionTest(unittest.TestCase):
    """G1: the parallel read-only exemption follows the role's own pinned model (agents/<role>.md), so a
    lead that passes no `model` (as the docs tell it) still gets it for explorer and db-prober."""

    def setUp(self):
        import dispatch_tripwire_core as dispatch_tripwire

        self.dt = dispatch_tripwire

    def test_exemption_needs_no_model_param(self):
        for role in ("atlas:explorer", "atlas:db-prober"):
            self.assertTrue(self.dt._cheap_exploration({"subagent_type": role}), role)

    def test_exemption_ignores_the_dispatch_model_param(self):
        self.assertTrue(
            self.dt._cheap_exploration({"subagent_type": "atlas:explorer", "model": "opus"})
        )

    def _second_dispatch_is_concurrent(self, exempt: bool, tag: str) -> bool:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = {"ATLAS_BURST_SECS": "10", "ATLAS_HARNESS": "", "ATLAS_TOOLKIT_LOAD": ""}
        with patch.dict(os.environ, env):
            with patch("time.time", return_value=0.0):
                self.dt._burst_note(Path(tmp.name), tag, exempt, tool_use_id="A")
            with patch("time.time", return_value=1.0):
                concurrent, _ = self.dt._burst_note(Path(tmp.name), tag, exempt, tool_use_id="B")
        return concurrent

    def test_read_only_role_pinned_to_opus_is_not_exempt_and_is_denied_in_parallel(self):
        # The pin decides: only a haiku/sonnet pin is cheap exploration. An opus-pinned read-only role costs
        # like an editor, so it keeps the one-at-a-time rule.
        with patch.object(sys.modules["tripwire_dispatch_spec"], "_frontmatter_model", return_value="opus"):
            exempt = self.dt._cheap_exploration({"subagent_type": "atlas:explorer", "model": "haiku"})
        self.assertFalse(exempt)
        self.assertTrue(self._second_dispatch_is_concurrent(exempt, "opus-pin"))

    def test_read_only_role_with_no_pin_is_not_exempt_and_is_denied_in_parallel(self):
        with patch.object(sys.modules["tripwire_dispatch_spec"], "_frontmatter_model", return_value=""):
            exempt = self.dt._cheap_exploration({"subagent_type": "atlas:explorer", "model": "haiku"})
        self.assertFalse(exempt)
        self.assertTrue(self._second_dispatch_is_concurrent(exempt, "no-pin"))

    def test_cheap_pin_is_not_concurrent(self):
        self.assertFalse(self._second_dispatch_is_concurrent(True, "cheap-pin"))

    def test_exempt_roles_follow_the_real_agent_pins_today(self):
        # No patching: reads agents/*.md. A pin change in an agent file moves this set and must be a
        # deliberate decision (the exemption lifts the one-at-a-time rule for that role).
        agents = Path(self.dt.__file__).resolve().parents[1] / "agents"
        roles = sorted(f.stem for f in agents.glob("*.md"))
        self.assertIn("explorer", roles)
        exempt = [r for r in roles if self.dt._cheap_exploration({"subagent_type": f"atlas:{r}"})]
        self.assertEqual(exempt, ["db-prober", "explorer"])

    def test_working_and_closing_roles_are_not_exempt(self):
        for role in ("atlas:implementer", "atlas:verifier", "general-purpose"):
            self.assertFalse(
                self.dt._cheap_exploration({"subagent_type": role, "model": "haiku"}), role
            )

    def test_three_explorers_without_model_are_all_allowed(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        env = {"ATLAS_BURST_SECS": "10", "ATLAS_HARNESS": "", "ATLAS_TOOLKIT_LOAD": ""}
        with patch.dict(os.environ, env):
            for i, now in enumerate((0.0, 0.5, 1.0)):
                exempt = self.dt._cheap_exploration({"subagent_type": "atlas:explorer"})
                with patch("time.time", return_value=now):
                    got = self.dt._burst_note(root, "g1-three", exempt, tool_use_id=f"E{i}")
                self.assertEqual(got, (False, ""), i)


class DeniedDispatchSlotReplayTest(unittest.TestCase):
    """G2: replay allow / deny / (PostToolUse with an id nobody recorded) / third dispatch. A PostToolUse frees
    only the slot whose tool_use_id it matches, so the denied call cannot release the running worker's slot."""

    setUp = CloseDispatchSlotTest.setUp
    open = CloseDispatchSlotTest.open
    close = CloseDispatchSlotTest.close
    slots = CloseDispatchSlotTest.slots

    def test_unrecorded_id_post_does_not_free_the_running_workers_slot(self):
        self.assertEqual(self.open(1000.0, "A"), (False, ""))  # 1st: allowed, holds the slot
        concurrent, _ = self.open(1001.0, "B")  # 2nd: denied while A runs
        self.assertTrue(concurrent)
        self.close("B")  # the PostToolUse the denied call carries: B never recorded a slot
        self.assertEqual(self.slots(), [1000.0])
        concurrent, _ = self.open(1002.0, "C")  # 3rd: A still runs, so still denied
        self.assertTrue(concurrent)
        self.close("A")
        self.assertEqual(self.slots(), [])
        self.assertFalse(self.open(1003.0, "D")[0])


class ToolkitLineForSessionTest(unittest.TestCase):
    """G3: the deny text names the exact TOOLS line to write, and a session where lean-ctx is not loadable is
    never asked for it (a line naming the native tools passes)."""

    def setUp(self):
        import dispatch_tripwire_core as dispatch_tripwire

        self.dt = dispatch_tripwire
        p = patch.dict(os.environ, {"ATLAS_TOOLKIT_LOAD": ""})
        p.start()
        self.addCleanup(p.stop)

    def test_deny_text_carries_the_literal_line(self):
        text = self.dt._toolkit_gap_reason("Agent", "atlas:implementer")
        self.assertIn(
            "TOOLS: ToolSearch lean-ctx (ctx_compose, ctx_search, ctx_read); context-mode for noisy output.",
            text,
        )
        self.assertIn("Grep, Glob, Read", text)  # what to write when lean-ctx is not loadable

    def test_native_tools_line_passes_when_lean_ctx_is_not_reachable(self):
        tinput = {"subagent_type": "atlas:implementer", "prompt": "GOAL: x\nTOOLS: Grep, Glob, Read\n"}
        with patch.object(self.dt, "_lean_ctx_reachable", return_value=False):
            self.assertIsNone(self.dt._toolkit_gap(tinput))

    def test_native_tools_line_is_not_enough_when_lean_ctx_is_reachable(self):
        tinput = {"subagent_type": "atlas:implementer", "prompt": "GOAL: x\nTOOLS: Grep, Glob, Read\n"}
        with patch.object(self.dt, "_lean_ctx_reachable", return_value=True):
            self.assertEqual(self.dt._toolkit_gap(tinput), "atlas:implementer")


class RunOutputIsNotInlineWorkTest(unittest.TestCase):
    """G6: collecting worker output (.atlas/.run/board/, briefs/) and the lead's docs/ edits are not inline ops,
    for the PostToolUse nudge and the PreToolUse deny alike: both read the unsanctioned count."""
    atlas_db: ModuleType
    env: dict[str, str]

    setUp = ReadOnlyInvestigationTest.setUp
    tearDown = ReadOnlyInvestigationTest.tearDown
    _call = ReadOnlyInvestigationTest._call
    _count = ReadOnlyInvestigationTest._count

    COLLECT = (
        {"command": "jq -r .status .atlas/.run/board/crew-1/a.json"},
        {"command": "ls .atlas/.run/board/"},
        {"command": "cat .atlas/.run/briefs/b.md | head -40"},
        {"command": "tail -n 20 .atlas/.run/board/crew-1/a.log | grep -i done"},
    )
    NOT_COLLECT = (
        {"command": "rm .atlas/.run/board/a.json"},
        {"command": "jq . .atlas/.run/board/a.json > out.json"},
        {"command": "cat x > .atlas/.run/board/a.json"},
        {"command": "jq . .atlas/.run/board/a.json && touch x"},
        {"command": "jq . $(touch y) .atlas/.run/board/a.json"},
    )

    def test_collecting_worker_output_is_never_logged(self):
        for tinput in self.COLLECT:
            self.assertTrue(self.dt._is_read_only_call("Bash", tinput), tinput)
            r = self._call("PostToolUse", "Bash", tinput)
            self.assertEqual(r.stdout.strip(), "", tinput)
        conn = self.atlas_db.connect(self.env["ATLAS_DB"])
        try:
            rid = self.atlas_db.current_run_id(conn, "sess-1")
            self.assertEqual(self.atlas_db.inline_ops_since_last_dispatch(conn, rid), 0)
        finally:
            conn.close()

    def test_mutating_commands_that_mention_the_board_still_count(self):
        for tinput in self.NOT_COLLECT:
            self.assertFalse(self.dt._is_read_only_call("Bash", tinput), tinput)

    def test_docs_edits_never_reach_the_stop_nudge(self):
        for _ in range(2):
            self._call("PostToolUse", "Bash", {"command": "touch a.txt"})
        for i in range(8):  # the audit saw `STOP - 12 inline ops` (now `Routing note: ...`) while editing docs/audits/
            r = self._call("PostToolUse", "Edit", {"file_path": f"docs/audits/r{i}.md"})
            self.assertNotIn("Routing note", r.stdout, i)
        self.assertEqual(self._count(), 2)

    @property
    def dt(self):
        import dispatch_tripwire_core as dispatch_tripwire

        return dispatch_tripwire


class FailLoudProbeTest(unittest.TestCase):
    """S2: the lean-ctx probe and the verifier-baseline stash still fail open, but record the fault."""

    def setUp(self):
        import dispatch_tripwire_core as dispatch_tripwire

        self.dt = dispatch_tripwire
        p = patch.dict(os.environ, {"ATLAS_TOOLKIT_LOAD": ""})
        p.start()
        self.addCleanup(p.stop)

    def test_probe_failure_is_recorded_and_fails_open(self):
        with patch.object(self.dt.shutil, "which", side_effect=RuntimeError("boom")), patch.object(
            self.dt, "_record_fault"
        ) as fault:
            self.assertFalse(self.dt._lean_ctx_reachable(Path(tempfile.gettempdir())))
        self.assertEqual(fault.call_count, 1)

    def test_baseline_stash_failure_is_recorded(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with patch.object(self.dt, "_findings_count", side_effect=OSError("nope")), patch.object(
            self.dt, "_record_fault"
        ) as fault:
            self.dt._stash_findings_count(Path(tmp.name), "s2-sess", "atlas:verifier|x")
        self.assertEqual(fault.call_count, 1)


class LazyGateImportTest(unittest.TestCase):
    """P2: importing the tripwire core must not import completion_gate_core; the role checks load it on use."""

    def test_import_is_lazy(self):
        hooks = os.path.dirname(os.path.abspath(__file__))
        code = (
            "import sys; sys.path.insert(0, %r); sys.path.insert(0, %r); "
            "import dispatch_tripwire_core as d; "
            "a = 'completion_gate_core' in sys.modules; "
            "ok = d._is_read_only_role('atlas:explorer'); "
            "print(a, ok, 'completion_gate_core' in sys.modules)"
            % (hooks, os.path.join(hooks, "..", "scripts"))
        )
        out = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True, check=True
        ).stdout.split()
        self.assertEqual(out, ["False", "True", "True"])


class DispatchDenyCounterTest(unittest.TestCase):
    """S4: every dispatch deny code is one analytics counter `dispatch.deny.<code>`, counts only (no prompt,
    path or name), emitted where the deny is issued, like the completion gate's `gate.<letter>.block`."""

    CODES = (
        "builtin_agent", "name", "model_override", "effort_override", "toolkit", "scope",
        "spec", "multi_goal", "steps", "team", "mux",
    )

    def setUp(self):
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
        import atlas_analytics
        import atlas_db
        import dispatch_tripwire_core as dispatch_tripwire

        self.A, self.atlas_db, self.dt = atlas_analytics, atlas_db, dispatch_tripwire
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.conn = atlas_db.connect(os.path.join(self.tmp, "atlas.db"))
        atlas_db.init(self.conn)
        self.addCleanup(self.conn.close)

    def test_each_code_records_exactly_its_counter(self):
        secret = {"subagent_type": "atlas:implementer", "name": "secret-name", "prompt": "GOAL: /home/u/secret.py"}
        for code in self.CODES:
            with patch.object(self.A, "record") as rec:
                self.dt._record_dispatch_deny(self.conn, self.atlas_db, "s1", "Agent", secret, code)
            rec.assert_called_once_with(f"dispatch.deny.{code}")
            self.assertTrue(self.A.valid_key(f"dispatch.deny.{code}"), code)

    GOOD = TOOLS_BLOCK + SPEC_BLOCK

    def _drive(self, tinput, env=None, extra=None, session="sess-t", before=()):
        """Run the real gate (main) once per dispatch; returns (recorded counter keys, denied?)."""
        session = f"{session}-{os.path.basename(self.tmp)}"  # R073: an open slot is held 300 s in the shared temp store
        db = os.path.join(self.tmp, "gate.db")
        conn = self.atlas_db.connect(db)
        self.atlas_db.init(conn)
        self.atlas_db.start_run(conn, self.atlas_db.register_project(conn, "/repo/x"), session)
        self.atlas_db.mark_orchestrating(conn, session)
        conn.close()
        e = {
            "ATLAS_DB": db, "ATLAS_TRIPWIRE": "on", "ATLAS_TRIPWIRE_HARD": "on", "ATLAS_TEAM_GATE": "off",
            "ATLAS_TOOLKIT_LOAD": "", "ATLAS_HARNESS": "", "ATLAS_BURST_SECS": "10",
        }
        e.update(env or {})
        keys: list = []
        denied = False
        for i, ti in enumerate(list(before) + [tinput]):
            payload = {
                "hook_event_name": "PreToolUse", "session_id": session, "cwd": self.tmp,
                "tool_name": "Agent", "tool_use_id": f"tu-{i}", "tool_input": ti,
            }
            payload.update(extra or {})
            out = io.StringIO()
            with (
                patch.dict(os.environ, e),
                patch("sys.stdin", new=io.StringIO(json.dumps(payload))),
                patch.object(self.A, "record") as rec,
                patch.object(self.dt, "_lean_ctx_reachable", return_value=True),
                contextlib.redirect_stdout(out),
            ):
                self.dt.main()
            keys += [c.args[0] for c in rec.call_args_list]
            denied = '"permissionDecision": "deny"' in out.getvalue()
        return keys, denied

    def test_each_deny_site_counts_its_own_code_and_only_that(self):
        impl = {"subagent_type": "atlas:implementer", "name": "impl-x", "prompt": self.GOOD}
        runner_prompt = self.GOOD.replace("SCOPE: fix/medium", f"SCOPE: {_scope_for('runner')}")
        no_scope = self.GOOD.replace("SCOPE: fix/medium\n", "")
        spec_gap = TOOLS_BLOCK + "GOAL: map it.\nSCOPE: fix/medium\n"
        which = lambda cmd, *a, **k: "/usr/bin/tmux" if cmd == "tmux" else None
        cases = {
            "builtin_agent": (dict(impl, subagent_type="general-purpose"), {}, {}),
            "name": ({k: v for k, v in impl.items() if k != "name"}, {"ATLAS_AUTONAME": "off"}, {}),
            "model_override": (dict(impl, model="opus"), {}, {}),
            "effort_override": (dict(impl, effort="xhigh"), {}, {}),
            "toolkit": (dict(impl, prompt=SPEC_BLOCK), {}, {}),
            "scope": (dict(impl, subagent_type="atlas:planner", prompt=TOOLS_BLOCK + SPEC_BLOCK.replace("SCOPE: fix/medium\n", "")), {}, {}),
            "spec": (dict(impl, prompt=spec_gap), {}, {}),
            "multi_goal": (dict(impl, prompt=self.GOOD + "GOAL: and a second.\n"), {}, {}),
            "steps": (dict(impl, subagent_type="atlas:runner", prompt=runner_prompt), {}, {}),
            "team": (impl, {"ATLAS_TEAM_GATE": "on"}, {"which": which}),
            "mux": (impl, {}, {"before": [dict(impl, name="impl-first")]}),
            "nested": (impl, {}, {"extra": {"transcript_path": "/s/subagents/agent-1.jsonl"}}),
        }
        self.assertEqual(set(cases), set(self.CODES) | {"nested"})
        del no_scope
        for code, (tinput, env, opts) in cases.items():
            with self.subTest(code=code):
                ctx = patch.object(self.dt.shutil, "which", side_effect=opts["which"]) if "which" in opts else contextlib.nullcontext()
                with ctx:
                    keys, denied = self._drive(
                        tinput, env, opts.get("extra"), session=f"s-{code}", before=opts.get("before", ())
                    )
                self.assertTrue(denied, code)
                self.assertEqual(keys, [f"dispatch.deny.{code}"])

    def test_a_clean_dispatch_counts_nothing(self):
        impl = {"subagent_type": "atlas:implementer", "name": "impl-x", "prompt": self.GOOD}
        self.assertEqual(self._drive(impl, session="s-clean"), ([], False))

    def test_a_deny_with_several_problems_counts_every_distinct_code_once(self):
        # no TOOLS block (toolkit), no SCOPE line (scope), no OUT OF SCOPE etc. (spec): one deny, three codes
        bare = {"subagent_type": "atlas:planner", "name": "impl-x", "prompt": "GOAL: do it.\n"}
        keys, denied = self._drive(bare, session="s-multi")
        self.assertTrue(denied)
        self.assertEqual(
            sorted(keys), ["dispatch.deny.scope", "dispatch.deny.spec", "dispatch.deny.toolkit"]
        )

    def test_nested_dispatch_deny_is_counted(self):
        with patch.object(self.A, "record") as rec, contextlib.redirect_stdout(io.StringIO()):
            self.dt._deny_nested_dispatch("Agent")
        rec.assert_called_once_with("dispatch.deny.nested")

    def test_a_real_deny_through_main_counts_once_with_its_code(self):
        db = os.path.join(self.tmp, "run.db")
        conn = self.atlas_db.connect(db)
        self.atlas_db.init(conn)
        pid = self.atlas_db.register_project(conn, "/repo/x")
        self.atlas_db.start_run(conn, pid, "sess-1")
        self.atlas_db.mark_orchestrating(conn, "sess-1")
        conn.close()
        payload = {
            "hook_event_name": "PreToolUse",
            "session_id": "sess-1",
            "cwd": self.tmp,
            "tool_name": "Agent",
            # one problem only (a model override), so exactly one counter: a multi-problem deny counts one
            # per distinct code (test_a_deny_with_several_problems_counts_every_distinct_code_once)
            "tool_input": {
                "subagent_type": "atlas:implementer", "name": "secret-name", "model": "opus",
                "prompt": TOOLS_BLOCK + SPEC_BLOCK,
            },
        }
        env = {"ATLAS_DB": db, "ATLAS_TRIPWIRE": "on", "ATLAS_TRIPWIRE_HARD": "on"}
        out = io.StringIO()
        with (
            patch.dict(os.environ, env),
            patch("sys.stdin", new=io.StringIO(json.dumps(payload))),
            patch.object(self.A, "record") as rec,
            contextlib.redirect_stdout(out),
        ):
            self.dt.main()
        self.assertIn('"permissionDecision": "deny"', out.getvalue())
        keys = [c.args[0] for c in rec.call_args_list]
        self.assertEqual(len(keys), 1, keys)
        self.assertRegex(keys[0], r"^dispatch\.deny\.[a-z_]+$")
        self.assertTrue(self.A.valid_key(keys[0]))


class InlineOpRuleTest(unittest.TestCase):
    """G6: the one stated rule. The 7th unsanctioned inline op (6 prior) is denied; it is not denied for a
    simple task, read-only/collection calls, bookkeeping, team calls, docs/.atlas edits and scratch writes."""

    def test_deny_threshold_is_six_prior_ops(self):
        import dispatch_tripwire_core as d

        self.assertEqual(d.DENY_THRESHOLD, 6)

    setUp = ReadOnlyInvestigationTest.setUp
    tearDown = ReadOnlyInvestigationTest.tearDown
    _call = ReadOnlyInvestigationTest._call
    _count = ReadOnlyInvestigationTest._count

    OP = {"command": "touch a.txt"}

    def _is_deny(self, r):
        return '"permissionDecision": "deny"' in r.stdout

    def test_six_ops_nudge_then_the_seventh_is_denied(self):
        posts = [self._call("PostToolUse", "Bash", self.OP) for _ in range(6)]
        for r in posts:
            self.assertFalse(self._is_deny(r), r.stdout)  # PostToolUse only ever nudges
        self.assertEqual(self._count(), 6)
        # the nudge fires once, as the count crosses the threshold (4), not on every later call
        self.assertEqual(["Routing note" in r.stdout for r in posts], [False] * 3 + [True] + [False] * 2)
        pre = self._call("PreToolUse", "Bash", self.OP)
        self.assertTrue(self._is_deny(pre), pre.stdout)
        self.assertIn("6 inline ops since your last dispatch", pre.stdout)

    def test_six_prior_ops_are_needed_before_the_deny(self):
        for _ in range(5):
            self._call("PostToolUse", "Bash", self.OP)
        self.assertFalse(self._is_deny(self._call("PreToolUse", "Bash", self.OP)))

    def test_a_dispatch_in_between_resets_the_count(self):
        for _ in range(5):
            self._call("PostToolUse", "Bash", self.OP)
        self._call(
            "PostToolUse",
            "Agent",
            {"subagent_type": "atlas:explorer", "name": "x-explorer", "prompt": "GOAL: x\n"},
        )
        self.assertEqual(self._count(), 0)
        for _ in range(5):  # 5 more: still under the threshold, so the 6th op is allowed
            self._call("PostToolUse", "Bash", self.OP)
        self.assertEqual(self._count(), 5)
        self.assertFalse(self._is_deny(self._call("PreToolUse", "Bash", self.OP)))
        self._call("PostToolUse", "Bash", self.OP)
        self.assertTrue(self._is_deny(self._call("PreToolUse", "Bash", self.OP)))


class McpInlineOpsTest(unittest.TestCase):
    """The MCP shell, read and search tools are inline ops like native Bash and Read: the 7th is denied,
    whichever server prefix they carry. Atlas scripts, the test run, git, docs/ and .atlas/ stay uncounted."""

    setUp = ReadOnlyInvestigationTest.setUp
    tearDown = ReadOnlyInvestigationTest.tearDown
    _call = ReadOnlyInvestigationTest._call
    _count = ReadOnlyInvestigationTest._count
    _is_deny = InlineOpRuleTest._is_deny

    CM = "mcp__plugin_context-mode_context-mode__"
    LC = "mcp__lean-ctx__"
    COUNTED = (
        (CM + "ctx_execute", {"language": "shell", "code": "wc -l big.log"}),
        (CM + "ctx_batch_execute", {"commands": [{"label": "a", "command": "cat big.log"}]}),
        (CM + "ctx_execute_file", {"language": "python", "code": "print(1)", "file": "big.log"}),
        (LC + "ctx_shell", {"command": "python3 build.py"}),
        ("mcp__other__ctx_execute", {"language": "shell", "code": "make"}),  # any server prefix counts
    )
    EXEMPT = (
        (LC + "ctx_shell", {"command": "python3 plugins/atlas/scripts/atlas_todo.py list"}),
        (LC + "ctx_shell", {"command": "git status"}),
        (CM + "ctx_execute", {"language": "shell", "code": "git log --oneline -5\ngit diff --stat"}),
        (CM + "ctx_execute", {"language": "shell", "code": "python3 plugins/atlas/scripts/atlas_finding.py list"}),
        (CM + "ctx_batch_execute", {"commands": [{"label": "t", "command": ".venv/bin/python -m pytest -q"}]}),
        (LC + "ctx_shell", {"command": "pytest -q hooks/test_x.py"}),
        (LC + "ctx_read", {"path": "docs/CHANGELOG.md"}),
        (LC + "ctx_read", {"path": ".atlas/.run/findings.json"}),
    )

    def _fill(self, calls, n):
        for i in range(n):
            tool, tinput = calls[i % len(calls)]
            self._call("PostToolUse", tool, tinput)

    def test_each_mcp_tool_counts_as_one_inline_op(self):
        for tool, tinput in self.COUNTED:
            before = self._count()
            self._call("PostToolUse", tool, tinput)
            self.assertEqual(self._count(), before + 1, tool)

    def test_the_seventh_counted_mcp_op_is_denied_with_the_spawn_route(self):
        self._fill(self.COUNTED, 6)
        self.assertEqual(self._count(), 6)
        pre = self._call("PreToolUse", self.CM + "ctx_execute", {"language": "shell", "code": "wc -l a.py"})
        self.assertTrue(self._is_deny(pre), pre.stdout)
        self.assertIn("6 inline ops since your last dispatch", pre.stdout)
        # the fix is spawn-team under tmux, an atlas:* dispatch without it (_inline_route)
        self.assertRegex(pre.stdout, r"spawn-team|dispatch atlas:")

    def test_six_prior_mcp_ops_are_needed_before_the_deny(self):
        self._fill(self.COUNTED, 5)
        pre = self._call("PreToolUse", self.CM + "ctx_execute", {"language": "shell", "code": "ls"})
        self.assertFalse(self._is_deny(pre), pre.stdout)

    def test_exempt_calls_never_count_and_never_deny(self):
        self._fill(self.EXEMPT, 24)
        self.assertEqual(self._count(), 0)
        for tool, tinput in self.EXEMPT:
            pre = self._call("PreToolUse", tool, tinput)
            self.assertFalse(self._is_deny(pre), (tool, pre.stdout))

    def test_exempt_calls_do_not_hide_the_deny_once_the_count_is_reached(self):
        self._fill(self.COUNTED, 6)
        for tool, tinput in self.EXEMPT:
            self.assertFalse(self._is_deny(self._call("PreToolUse", tool, tinput)), tool)

    def test_a_spawn_team_call_resets_the_mcp_count(self):
        self._fill(self.COUNTED, 6)
        self._call(
            "PostToolUse",
            self.LC + "ctx_shell",
            {"command": 'python3 plugins/atlas/scripts/atlas_mux.py spawn-team --role implementer --task-file f.md'},
        )
        self.assertEqual(self._count(), 0)
        pre = self._call("PreToolUse", self.LC + "ctx_read", {"path": "a.py"})
        self.assertFalse(self._is_deny(pre), pre.stdout)


class IntegrationCommandsTest(unittest.TestCase):
    """The lead's merge/commit/push plumbing is neither counted nor a dispatch; anything that writes file
    content or discards work, and any mix with such a command, stays counted."""

    setUp = ReadOnlyInvestigationTest.setUp
    tearDown = ReadOnlyInvestigationTest.tearDown
    _call = ReadOnlyInvestigationTest._call
    _count = ReadOnlyInvestigationTest._count
    _is_deny = InlineOpRuleTest._is_deny

    ALLOWED = (
        "git add plugins/atlas/hooks/a.py",
        "git commit -m 'fix: a; b && c'",
        "cd /repo && git add -A && git commit -m x",
        "git merge worker/x",
        "git merge --abort",
        "git push origin main",
        "git switch main",
        "git branch -D worker/x",
        "git fetch origin",
        "git pull --ff-only",
        "git tag v1",
        "git worktree list",
        "git worktree prune",
        "git worktree remove .atlas/wt/x",
        "git -c user.name=W159 commit -m x",
        "python3 /p/plugins/atlas/scripts/atlas_git.py allow main",
        "gh run list --limit 3",
        "gh run view 123 --log | tail -20",
        "gh run watch 123",
        "gh release list",
        "gh release view v1",
        "git status && git commit -m x | tail -3",
        "lean-ctx -c 'git commit -m x'",
    )
    COUNTED = (
        "git apply x.patch",
        "git am x.mbox",
        "git checkout main",
        "git checkout -- a.py",
        "git restore a.py",
        "git reset --hard HEAD",
        "git rm a.py",
        "git mv a b",
        "git clean -fd",
        "git stash",
        "git rebase main",
        "git cherry-pick abc",
        "git revert abc",
        "git switch -f main",
        "git worktree add x",
        "gh pr merge 1",
        "gh release create v1",
        "git commit -m x > out.txt",
        "git commit -F - <<EOF\nmsg\nEOF",
        "git commit -m x && sed -i s/a/b/ f",
        "git commit -m $(touch y)",
        "git commit -m x && touch y",
    )

    @property
    def dt(self):
        import dispatch_tripwire_core as dispatch_tripwire

        return dispatch_tripwire

    def test_integration_shapes_are_recognised(self):
        for cmd in self.ALLOWED:
            self.assertTrue(self.dt._is_integration_call("Bash", {"command": cmd}), cmd)

    def test_file_writing_and_mixed_shapes_stay_counted(self):
        for cmd in self.COUNTED:
            self.assertFalse(self.dt._is_integration_call("Bash", {"command": cmd}), cmd)

    def test_integration_is_not_logged_and_does_not_reset(self):
        for _ in range(3):
            self._call("PostToolUse", "Bash", {"command": "touch a.txt"})
        for cmd in self.ALLOWED[:6]:
            self._call("PostToolUse", "Bash", {"command": cmd})
        self.assertEqual(self._count(), 3)  # neither counted (would be 9) nor reset (would be 0)
        self._call("PostToolUse", "Bash", {"command": "git apply x.patch"})
        self.assertEqual(self._count(), 4)

    def test_commit_is_allowed_after_six_ops_but_the_next_edit_is_denied(self):
        for _ in range(6):
            self._call("PostToolUse", "Bash", {"command": "touch a.txt"})
        self.assertFalse(self._is_deny(self._call("PreToolUse", "Bash", {"command": "git commit -m x"})))
        self.assertFalse(self._is_deny(self._call("PreToolUse", "Bash", {"command": "git push"})))
        self.assertTrue(self._is_deny(self._call("PreToolUse", "Bash", {"command": "sed -i s/a/b/ f"})))
        self.assertTrue(self._is_deny(self._call("PreToolUse", "Bash", {"command": "git commit -m x && sed -i s/a/b/ f"})))


class InlineReadLimitTest(unittest.TestCase):
    """The lead's read-only work has its own limit (ATLAS_INLINE_READ_LIMIT, 12 since the last dispatch), and
    the count deny holds for a single-seat run. Each case drives main() with real PreToolUse/PostToolUse
    payloads against a real DB."""

    @classmethod
    def setUpClass(cls):
        hooks_dir = os.path.dirname(__file__)
        sys.path.insert(0, hooks_dir)
        sys.path.insert(0, os.path.join(hooks_dir, "..", "scripts"))
        import atlas_db
        import dispatch_tripwire_core

        cls.atlas_db = atlas_db
        cls.dt = dispatch_tripwire_core

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.db_path = os.path.join(self.tmp, "atlas.db")
        conn = self.atlas_db.connect(self.db_path)
        self.atlas_db.init(conn)
        pid = self.atlas_db.register_project(conn, "/repo/x")
        self.atlas_db.start_run(conn, pid, "sess-1")
        self.atlas_db.mark_orchestrating(conn, "sess-1")
        conn.close()

    def _hook(self, event, tool, tinput, env=None):
        payload = {
            "hook_event_name": event,
            "cwd": self.tmp,
            "session_id": "sess-1",
            "tool_name": tool,
            "tool_input": tinput,
        }
        e = {
            "ATLAS_DB": self.db_path,
            "ATLAS_TRIPWIRE": "on",
            "ATLAS_TRIPWIRE_HARD": "on",
            "ATLAS_TRIPWIRE_THRESHOLD": "4",
            "ATLAS_TEAM_GATE": "off",
            **(env or {}),
        }
        out = io.StringIO()
        with (
            patch.dict(os.environ, e),
            patch("sys.stdin", new=io.StringIO(json.dumps(payload))),
            contextlib.redirect_stdout(out),
        ):
            self.dt.main()
        return out.getvalue()

    def _denied(self, tool, tinput, env=None):
        return '"permissionDecision": "deny"' in self._hook("PreToolUse", tool, tinput, env)

    def _post(self, tool, tinput, n=1):
        for _ in range(n):
            self._hook("PostToolUse", tool, tinput)

    READ = ("Read", {"file_path": "src/app.py"})
    WRITE = ("Bash", {"command": "touch a.txt"})
    SPAWN = (
        "Bash",
        {"command": "python3 plugins/atlas/scripts/atlas_mux.py spawn-team --role explorer --effort low --task-file f.md"},
    )

    def test_the_13th_read_only_op_after_a_dispatch_is_denied(self):
        for i in range(12):
            self.assertFalse(self._denied(*self.READ), f"read {i + 1} must be allowed")
            self._post(*self.READ)
        denied = self._hook("PreToolUse", *self.READ)
        self.assertIn('"permissionDecision": "deny"', denied)
        self.assertIn("explorer", denied)

    def test_native_search_and_read_only_shell_count_toward_the_read_limit(self):
        calls = (("Grep", {"pattern": "x"}), ("Glob", {"pattern": "*.py"}), ("Bash", {"command": "wc -l src/app.py"}))
        for i in range(12):
            self._post(*calls[i % 3])
        self.assertTrue(self._denied(*self.READ))

    def test_read_limit_env_zero_disables_it(self):
        self._post(*self.READ, n=12)
        self.assertTrue(self._denied(*self.READ))
        self.assertFalse(self._denied(*self.READ, env={"ATLAS_INLINE_READ_LIMIT": "0"}))

    def test_read_limit_env_overrides_the_default_and_bad_values_fall_back(self):
        self._post(*self.READ, n=3)
        self.assertTrue(self._denied(*self.READ, env={"ATLAS_INLINE_READ_LIMIT": "3"}))
        self.assertFalse(self._denied(*self.READ, env={"ATLAS_INLINE_READ_LIMIT": "junk"}))
        self._post(*self.READ, n=9)
        self.assertTrue(self._denied(*self.READ, env={"ATLAS_INLINE_READ_LIMIT": "junk"}))

    def test_exempt_calls_never_count_toward_the_read_limit(self):
        exempt = (
            ("Read", {"file_path": "docs/CHANGELOG.md"}),
            ("Grep", {"pattern": "x", "path": ".atlas/.run/findings.json"}),
            ("Bash", {"command": "git status"}),
            ("Bash", {"command": "git log --oneline -5"}),
            ("Bash", {"command": "python3 plugins/atlas/scripts/atlas_todo.py list"}),
            ("Bash", {"command": "python3 plugins/atlas/scripts/atlas_finding.py list"}),
            ("Bash", {"command": "pytest -q plugins/atlas/hooks/test_x.py"}),
            ("Bash", {"command": "cat .atlas/.run/board/report.md"}),
        )
        for i in range(40):
            self._post(*exempt[i % len(exempt)])
        for i in range(12):
            self.assertFalse(self._denied(*self.READ), f"exempt calls were counted: read {i + 1} denied")
            self._post(*self.READ)
        self.assertTrue(self._denied(*self.READ))

    def test_a_spawn_team_resets_both_counts(self):
        self._post(*self.READ, n=12)
        self._post(*self.WRITE, n=6)
        self.assertTrue(self._denied(*self.READ))
        self.assertTrue(self._denied(*self.WRITE))
        self._post(*self.SPAWN)
        self.assertFalse(self._denied(*self.READ))
        self.assertFalse(self._denied(*self.WRITE))

    def test_a_launched_seat_ends_the_simple_task_exemption_for_both_limits(self):
        """A simple resolved scope lets the lead work inline only until a team is launched in the run."""
        scope = {"task_class": "explore", "effort": "low", "working_seats": 1}
        with patch("prompt_optimizer_core.resolved_scope", return_value=scope):
            self._post(*self.READ, n=12)
            self._post(*self.WRITE, n=6)
            self.assertFalse(self._denied(*self.READ))  # simple, no team yet: the lead's own work
            self.assertFalse(self._denied(*self.WRITE))
            self._post(*self.SPAWN)
            self._post(*self.READ, n=12)
            self._post(*self.WRITE, n=6)
            self.assertTrue(self._denied(*self.READ))
            self.assertTrue(self._denied(*self.WRITE))


class TestRunnerPositionTest(unittest.TestCase):
    """The test-runner exemption from the inline count needs the runner in command position."""

    def exempt(self, command):
        import tripwire_shell_policy as policy

        return policy._runs_atlas_or_tests("Bash", {"command": command})

    def test_a_mention_is_counted(self):
        for cmd in ("cat notes.txt # pytest", "grep -rn pytest src/", "cat pytest.ini", "ls; # ; pytest",
                    "rg 'bun test' docs"):
            with self.subTest(cmd=cmd):
                self.assertFalse(self.exempt(cmd))

    def test_a_run_is_exempt(self):
        for cmd in ("pytest -q", "cd x && .venv/bin/python -m pytest -q a.py 2>&1 | tail -3", '"$PY" -m pytest',
                    "$PY -m pytest", "timeout 60 uv run pytest", "FOO=1 npx vitest run", "cd plugins && bun test a.ts",
                    "npm run test", "poetry run mypy .", "git ls-files | xargs ruff check", "(cd a; go test ./...)"):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.exempt(cmd))


if __name__ == "__main__":
    unittest.main()
