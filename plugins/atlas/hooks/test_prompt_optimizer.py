"""In-process coverage tests for prompt_optimizer.py.

Coverage strategy: import the hook module in-process and drive its real code
paths with mocked stdin (sys.stdin), mocked env (os.environ), and mocked
external calls (subprocess.run, urllib, shutil.which, atlas_db). A few
subprocess end-to-end exit-code tests round it out, but the line coverage
comes from the in-process calls.
"""

import os as _iso_os
import sys as _iso_sys

_iso_sys.path.insert(0, _iso_os.path.join(_iso_os.path.dirname(_iso_os.path.abspath(__file__)), "..", "scripts"))
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import io
import json
import os
import subprocess
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))

import prompt_decision  # noqa: E402
import prompt_optimizer_core as po  # noqa: E402
from _decision_stub import StubDecisionServer, choice, free_port  # noqa: E402

HOOK = os.path.join(os.path.dirname(__file__), "prompt_optimizer.py")


def _stdin(payload: dict) -> io.StringIO:
    return io.StringIO(json.dumps(payload))


def _run_hook_subprocess(payload, env):
    return subprocess.run(
        [sys.executable, HOOK],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=env,
    )


class CleanTest(unittest.TestCase):
    def test_plain_text_passthrough(self):
        self.assertEqual(po.clean("hello world"), "hello world")

    def test_osc_sequence_stripped(self):
        self.assertEqual(po.clean("\x1b]0;title\x07hello"), "hello")

    def test_csi_cursor_back_and_erase(self):
        # "data c" + cursor-back-1 + erase-to-end -> "data "
        text = "data c\x1b[1D\x1b[K"
        self.assertEqual(po.clean(text), "data")

    def test_csi_cursor_forward(self):
        # cursor forward then write overwrites at new position
        text = "ab\x1b[1Cx"
        result = po.clean(text)
        self.assertIn("ab", result)

    def test_unknown_csi_ignored(self):
        # color codes (m) are ignored, text remains
        self.assertEqual(po.clean("\x1b[31mred\x1b[0m"), "red")

    def test_lone_escape_no_csi(self):
        # bare escape with no following CSI -> skipped
        self.assertEqual(po.clean("a\x1bb"), "ab")

    def test_carriage_return_and_newline(self):
        self.assertEqual(po.clean("abc\rdef\nghi"), "def\nghi")

    def test_backspace(self):
        self.assertEqual(po.clean("abcd\x08x"), "abcx")

    def test_blank_lines_trimmed(self):
        self.assertEqual(po.clean("\n\n  real  \n\n"), "real")

    def test_empty_returns_empty(self):
        self.assertEqual(po.clean(""), "")


class MatchTriggerTest(unittest.TestCase):
    def test_match_prefix(self):
        matched, body = po.match_trigger("opt: do thing", ("opt:", "++"))
        self.assertTrue(matched)
        self.assertEqual(body, "do thing")

    def test_match_case_insensitive(self):
        matched, _ = po.match_trigger("OPT: x", ("opt:",))
        self.assertTrue(matched)

    def test_no_match(self):
        matched, body = po.match_trigger("hello", ("opt:",))
        self.assertFalse(matched)
        self.assertEqual(body, "hello")

    def test_empty_trigger_skipped(self):
        matched, _ = po.match_trigger("x", ("", "x"))
        # "" entries are skipped; "x" prefix matches
        self.assertTrue(matched)


class ShouldOptimizeTest(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        # clean slate for the atlas env knobs
        for k in (
            "ATLAS_OPTIMIZE",
            "ATLAS_OPTIMIZE_TRIGGER",
            "ATLAS_OPTIMIZE_MINLEN",
        ):
            os.environ.pop(k, None)

    def tearDown(self):
        self.env.stop()

    def test_off_mode(self):
        os.environ["ATLAS_OPTIMIZE"] = "off"
        self.assertEqual(
            po.should_optimize("opt: real work here"), (False, "opt: real work here")
        )

    def test_slash_command_never(self):
        os.environ["ATLAS_OPTIMIZE"] = "always"
        self.assertEqual(po.should_optimize("/help me"), (False, "/help me"))

    def test_always_mode_is_no_longer_auto_run(self):
        # "always" used to optimize every prompt; the optimizer is opt-in only now.
        os.environ["ATLAS_OPTIMIZE"] = "always"
        do, _ = po.should_optimize("this is a long enough prompt with no trigger")
        self.assertFalse(do)

    def test_always_mode_trigger_still_runs(self):
        os.environ["ATLAS_OPTIMIZE"] = "always"
        do, body = po.should_optimize("opt: do the thing with enough text")
        self.assertTrue(do)
        self.assertEqual(body, "do the thing with enough text")

    def test_trigger_mode_no_match(self):
        os.environ["ATLAS_OPTIMIZE"] = "trigger"
        do, _ = po.should_optimize("just chatting with no prefix")
        self.assertFalse(do)

    def test_trigger_mode_match_too_short(self):
        os.environ["ATLAS_OPTIMIZE"] = "trigger"
        os.environ["ATLAS_OPTIMIZE_MINLEN"] = "50"
        do, _ = po.should_optimize("opt: tiny")
        self.assertFalse(do)

    def test_trigger_mode_match_long_enough(self):
        os.environ["ATLAS_OPTIMIZE"] = "trigger"
        do, body = po.should_optimize("opt: build the feature end to end")
        self.assertTrue(do)
        self.assertEqual(body, "build the feature end to end")


class OverrideCommandTest(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def test_no_override(self):
        os.environ.pop("ATLAS_OPTIMIZE_CMD", None)
        self.assertIsNone(po.override_command("x"))

    def test_override_with_prompt_token(self):
        os.environ["ATLAS_OPTIMIZE_CMD"] = "echo {prompt} done"
        self.assertEqual(
            po.override_command("hello world"), ["echo", "hello world", "done"]
        )

    def test_override_without_token_appends(self):
        os.environ["ATLAS_OPTIMIZE_CMD"] = "optimizer --stdin"
        self.assertEqual(po.override_command("p"), ["optimizer", "--stdin", "p"])


class RunArgvTest(unittest.TestCase):
    def test_success(self):
        with mock.patch("prompt_optimizer.subprocess.run") as run:
            run.return_value = subprocess.CompletedProcess(
                args=[], returncode=0, stdout="out\n", stderr=""
            )
            self.assertEqual(po._run_argv(["x"], 10.0), "out")

    def test_timeout_returns_none(self):
        with mock.patch(
            "prompt_optimizer.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd="x", timeout=1),
        ):
            self.assertIsNone(po._run_argv(["x"], 1.0))

    def test_filenotfound_returns_none(self):
        with mock.patch(
            "prompt_optimizer.subprocess.run", side_effect=FileNotFoundError()
        ):
            self.assertIsNone(po._run_argv(["x"], 1.0))

    def test_oserror_returns_none(self):
        with mock.patch("prompt_optimizer.subprocess.run", side_effect=OSError()):
            self.assertIsNone(po._run_argv(["x"], 1.0))

    def test_nonzero_returncode_returns_none(self):
        with mock.patch("prompt_optimizer.subprocess.run") as run:
            run.return_value = subprocess.CompletedProcess(
                args=[], returncode=1, stdout="x", stderr=""
            )
            self.assertIsNone(po._run_argv(["x"], 1.0))

    def test_empty_output_returns_none(self):
        with mock.patch("prompt_optimizer.subprocess.run") as run:
            run.return_value = subprocess.CompletedProcess(
                args=[], returncode=0, stdout="", stderr=""
            )
            self.assertIsNone(po._run_argv(["x"], 1.0))


class OllamaBaseUrlTest(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def test_default(self):
        for k in ("ATLAS_OLLAMA_URL", "OLLAMA_HOST"):
            os.environ.pop(k, None)
        self.assertEqual(po.ollama_base_url(), "http://127.0.0.1:11434")

    def test_atlas_url_wins(self):
        os.environ["ATLAS_OLLAMA_URL"] = "http://host:1234/"
        os.environ.pop("OLLAMA_HOST", None)
        self.assertEqual(po.ollama_base_url(), "http://host:1234")

    def test_ollama_host_fallback(self):
        os.environ.pop("ATLAS_OLLAMA_URL", None)
        os.environ["OLLAMA_HOST"] = "127.0.0.1:5555"
        self.assertEqual(po.ollama_base_url(), "http://127.0.0.1:5555")

    def test_bare_host_gets_scheme(self):
        os.environ["ATLAS_OLLAMA_URL"] = "host:1234"
        self.assertEqual(po.ollama_base_url(), "http://host:1234")


class RunViaApiTest(unittest.TestCase):
    def test_success(self):
        resp = {"response": "optimized spec\n"}
        with mock.patch("urllib.request.OpenerDirector.open") as urlopen:
            cm = mock.MagicMock()
            cm.__enter__.return_value.read.return_value = json.dumps(resp).encode()
            cm.__exit__.return_value = False
            urlopen.return_value = cm
            self.assertEqual(po.run_via_api("p", "m", 10.0), "optimized spec")

    def test_ollama_call_bypasses_proxy_env(self):
        import urllib.request

        seen = {}
        real = urllib.request.build_opener

        def spy(*handlers):
            seen["handlers"] = handlers
            return real(*handlers)

        with (
            mock.patch.dict(os.environ, {"HTTP_PROXY": "http://proxy.invalid:3128"}),
            mock.patch("urllib.request.build_opener", side_effect=spy),
            mock.patch("urllib.request.OpenerDirector.open", side_effect=OSError()),
        ):
            po.run_via_api("p", "m", 10.0)
        (handler,) = seen["handlers"]
        self.assertIsInstance(handler, urllib.request.ProxyHandler)
        self.assertEqual(handler.proxies, {})

    def test_urlerror_returns_none(self):
        import urllib.error

        with mock.patch(
            "urllib.request.OpenerDirector.open",
            side_effect=urllib.error.URLError("x"),
        ):
            self.assertIsNone(po.run_via_api("p", "m", 10.0))

    def test_oserror_returns_none(self):
        with mock.patch(
            "urllib.request.OpenerDirector.open", side_effect=OSError()
        ):
            self.assertIsNone(po.run_via_api("p", "m", 10.0))

    def test_valueerror_returns_none(self):
        with mock.patch("urllib.request.OpenerDirector.open") as urlopen:
            cm = mock.MagicMock()
            cm.__enter__.return_value.read.return_value = b"not json"
            cm.__exit__.return_value = False
            urlopen.return_value = cm
            self.assertIsNone(po.run_via_api("p", "m", 10.0))

    def test_empty_response_returns_none(self):
        with mock.patch("urllib.request.OpenerDirector.open") as urlopen:
            cm = mock.MagicMock()
            cm.__enter__.return_value.read.return_value = json.dumps(
                {"response": ""}
            ).encode()
            cm.__exit__.return_value = False
            urlopen.return_value = cm
            self.assertIsNone(po.run_via_api("p", "m", 10.0))

    def test_timeout_returns_none(self):
        with mock.patch(
            "urllib.request.OpenerDirector.open", side_effect=TimeoutError()
        ):
            self.assertIsNone(po.run_via_api("p", "m", 10.0))


class LoopPromptTest(unittest.TestCase):
    def test_a_round_gets_its_brief_and_is_neither_rewritten_nor_routed(self):
        import atlas_rounds

        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"ATLAS_PROMPT_OPTIMIZER": "always"}):
            loop = atlas_rounds.start(tmp, "s1", {"task": "fix the failing tests in cart.py", "until": "test -f done"})
            atlas_rounds.step(tmp, "s1", "r")
            line = f"Atlas loop, round 1 of {loop['max']}: {loop['task']}"
            for harness, session, sees in (("", "s1", True), ("", "other", False), ("omp", "s1", False)):
                out = io.StringIO()
                with mock.patch.dict(os.environ, {"ATLAS_HARNESS": harness}), mock.patch("sys.stdin", _stdin({"prompt": line, "session_id": session, "cwd": tmp})), \
                        mock.patch("sys.stdout", out), mock.patch.object(po, "run_optimizer") as rewritten, mock.patch.object(po, "arm_orchestration") as routed:
                    self.assertEqual(po.main(), 0)
                rewritten.assert_not_called()
                routed.assert_not_called()
                self.assertEqual("The loop ends when this command exits 0" in out.getvalue(), sees, (harness, session))


class RunOptimizerTest(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        os.environ.pop("ATLAS_OPTIMIZE_CMD", None)
        os.environ.pop("ATLAS_OPTIMIZER_MODEL", None)
        os.environ.pop("ATLAS_OPTIMIZE_TIMEOUT", None)

    def tearDown(self):
        self.env.stop()

    def test_override_used(self):
        os.environ["ATLAS_OPTIMIZE_CMD"] = "echo {prompt}"
        with mock.patch("prompt_optimizer._run_argv", return_value="X") as ra:
            self.assertEqual(po.run_optimizer("p"), "X")
            self.assertEqual(ra.call_args[0][0], ["echo", "p"])

    def test_api_path_success(self):
        with (
            mock.patch("prompt_optimizer.run_via_api", return_value="api out") as api,
            mock.patch("prompt_optimizer.shutil.which", return_value="/usr/bin/ollama"),
        ):
            self.assertEqual(po.run_optimizer("p"), "api out")
            api.assert_called_once()

    def test_api_fails_cli_fallback_present(self):
        with (
            mock.patch("prompt_optimizer.run_via_api", return_value=None),
            mock.patch("prompt_optimizer.shutil.which", return_value="/usr/bin/ollama"),
            mock.patch("prompt_optimizer._run_argv", return_value="cli out") as ra,
        ):
            self.assertEqual(po.run_optimizer("p"), "cli out")
            self.assertEqual(ra.call_args[0][0][0], "ollama")

    def test_default_budget_is_shared_and_under_the_hook_cap(self):
        seen = {}

        def api(prompt, model, timeout):
            seen["api"] = timeout
            return None

        with (
            mock.patch("prompt_optimizer.run_via_api", side_effect=api),
            mock.patch("prompt_optimizer.shutil.which", return_value="/usr/bin/ollama"),
            mock.patch("prompt_optimizer._run_argv", return_value=None) as ra,
            mock.patch("prompt_optimizer.time.monotonic", side_effect=[0.0, 20.0]),
        ):
            po.run_optimizer("p")
        self.assertEqual(seen["api"], 25.0)
        self.assertEqual(ra.call_args[0][1], 5.0)  # the API's 20 s came off the budget

    def test_api_timeout_skips_cli_fallback(self):
        with (
            mock.patch(
                "urllib.request.OpenerDirector.open", side_effect=TimeoutError()
            ),
            mock.patch("prompt_optimizer.shutil.which", return_value="/usr/bin/ollama"),
            mock.patch("prompt_optimizer._run_argv", return_value="cli out") as ra,
        ):
            self.assertIsNone(po.run_optimizer("p"))
        ra.assert_not_called()

    def test_api_fails_no_cli(self):
        with (
            mock.patch("prompt_optimizer.run_via_api", return_value=None),
            mock.patch("prompt_optimizer.shutil.which", return_value=None),
        ):
            self.assertIsNone(po.run_optimizer("p"))

    def test_api_returns_empty_then_cli(self):
        with (
            mock.patch("prompt_optimizer.run_via_api", return_value=None),
            mock.patch("prompt_optimizer.shutil.which", return_value="/usr/bin/ollama"),
            mock.patch("prompt_optimizer._run_argv", return_value=None),
        ):
            self.assertIsNone(po.run_optimizer("p"))


class LooksSubstantiveTest(unittest.TestCase):
    def test_short_prompt_trivial(self):
        self.assertFalse(po.looks_substantive("hi there"))

    def test_trivial_ack(self):
        self.assertFalse(po.looks_substantive("thank you very much indeed"))

    def test_error_signal(self):
        self.assertTrue(po.looks_substantive("Traceback (most recent call last): boom"))

    def test_strong_engineering_verb(self):
        self.assertTrue(
            po.looks_substantive("please refactor the authentication module thoroughly")
        )

    def test_common_verb_with_code_anchor(self):
        self.assertTrue(
            po.looks_substantive("fix the bug in src/app/main.py and add a test")
        )

    def test_common_verb_without_code_anchor(self):
        self.assertFalse(
            po.looks_substantive("fix the sandwich and add some basil to it please")
        )

    def test_neither_verb_nor_code(self):
        self.assertFalse(
            po.looks_substantive("the weather is nice today and the dog is happy")
        )


class ResolveSubstantiveTest(unittest.TestCase):
    def test_strong_verb_does_not_call_model(self):
        called = []

        def decide(prompt):
            called.append(prompt)
            return ("conversation", 0.99)

        self.assertTrue(
            po.resolve_substantive(
                "please refactor the authentication module thoroughly", decide=decide
            )
        )
        self.assertEqual(called, [])

    def test_generic_noun_veto(self):
        text = "add a bow to the table centerpiece before the guests arrive"
        self.assertTrue(po.looks_substantive(text))
        self.assertFalse(
            po.resolve_substantive(text, decide=lambda _p: ("conversation", 0.837))
        )

    def test_low_confidence_keeps_regex_arm(self):
        text = "add a bow to the table centerpiece before the guests arrive"
        self.assertTrue(
            po.resolve_substantive(text, decide=lambda _p: ("conversation", 0.4))
        )

    def test_model_error_keeps_regex_arm(self):
        text = "add a bow to the table centerpiece before the guests arrive"

        def boom(_prompt):
            raise OSError("down")

        self.assertTrue(po.resolve_substantive(text, decide=boom))

    def test_explain_promoted(self):
        text = "explain how the completion gate decides to block a turn"
        self.assertFalse(po.looks_substantive(text))
        self.assertTrue(
            po.resolve_substantive(text, decide=lambda _p: ("investigation", 0.978))
        )

    def test_bare_question_is_not_promoted(self):
        text = "what does this acronym mean"
        self.assertFalse(po.looks_substantive(text))
        self.assertFalse(
            po.resolve_substantive(text, decide=lambda _p: ("investigation", 0.99))
        )

    def test_bare_defect_does_not_promote(self):
        text = "the service is down right now"
        self.assertFalse(po.looks_substantive(text))
        self.assertFalse(
            po.resolve_substantive(text, decide=lambda _p: ("defect", 0.863))
        )

    def test_decision_off_keeps_regex(self):
        text = "explain how the completion gate decides to block a turn"
        with mock.patch.dict(os.environ, {"ATLAS_DECISION": "off"}):
            self.assertFalse(po.resolve_substantive(text))


class IsHarnessEventTest(unittest.TestCase):
    def test_tag_prefixed_event(self):
        self.assertTrue(
            po._is_harness_event(
                "<task-notification>build finished</task-notification>"
            )
        )

    def test_system_reminder(self):
        self.assertTrue(
            po._is_harness_event("<system-reminder>context</system-reminder>")
        )

    def test_handback_report(self):
        self.assertTrue(
            po._is_harness_event(
                "Another Claude session sent a message: "
                '<agent-message from="implementer">[Subagent hand-back] done</agent-message>'
            )
        )

    def test_agent_message_anywhere_in_head(self):
        self.assertTrue(po._is_harness_event('preamble <agent-message from="x">body'))

    def test_genuine_user_prompt_not_harness(self):
        self.assertFalse(
            po._is_harness_event(
                "refactor the auth module and add tests in src/auth.py"
            )
        )

    def test_leading_whitespace_stripped(self):
        self.assertTrue(po._is_harness_event("   <task-notification>x"))

    def test_user_prompt_starting_with_jsx_tag_not_harness(self):
        for text in (
            "<Button> in src/App.tsx throws TypeError when clicked",
            "<div> is not centered in index.html, fix it",
            "<T> generic in utils.ts fails to infer",
        ):
            self.assertFalse(po._is_harness_event(text), text)

    def test_known_harness_tags_match(self):
        for tag in (
            "command-name",
            "local-command-stdout",
            "local-command-caveat",
            "wake",
            "user-prompt-submit-hook",
            "agent-message from=\"x\"",
        ):
            self.assertTrue(po._is_harness_event(f"<{tag}>body"), tag)


class ArmOrchestrationTest(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        self.tmp = tempfile.mkdtemp()
        os.environ["ATLAS_DB"] = os.path.join(self.tmp, "atlas.db")
        os.environ["ATLAS_DECISION"] = "off"

    def tearDown(self):
        self.env.stop()

    def test_disabled(self):
        os.environ["ATLAS_ENGINE_ARM"] = "off"
        self.assertIsNone(
            po.arm_orchestration({"session_id": "s"}, "refactor the db module now")
        )

    def test_slash_command(self):
        self.assertIsNone(
            po.arm_orchestration({"session_id": "s"}, "/refactor everything here")
        )

    def test_trivial_prompt(self):
        self.assertIsNone(po.arm_orchestration({"session_id": "s"}, "ok"))

    def test_no_session(self):
        self.assertIsNone(po.arm_orchestration({}, "refactor the db module now please"))
        # also empty session
        self.assertIsNone(
            po.arm_orchestration(
                {"session_id": ""}, "refactor the db module now please"
            )
        )

    def test_substantive_arms_and_nudges(self):
        nudge = po.arm_orchestration(
            {"session_id": "s1", "cwd": self.tmp}, "refactor the db module now please"
        )
        assert nudge is not None
        self.assertTrue(nudge.startswith("[atlas-orchestrate]"))
        self.assertIn("atlas:atlas-orchestrate", nudge)
        self.assertIn("Route implement/", nudge)

    def test_nudge_names_the_skill_and_stays_short(self):
        # Pins the action (skill name, dispatch), not the prose; was 333 chars.
        self.assertIn("atlas:atlas-orchestrate", po.ENGINE_NUDGE)
        self.assertIn("dispatch", po.ENGINE_NUDGE)
        self.assertLess(len(po.ENGINE_NUDGE), 200)

    def test_db_failure_fail_open(self):
        with mock.patch("prompt_optimizer.atlas_db", create=True, side_effect=None):
            # Force import inside arm_orchestration to fail by making the path insert fail.
            with mock.patch("builtins.__import__", side_effect=ImportError("nope")):
                # __import__ patching is too broad; instead force atlas_db.connect to raise
                pass
        # Simpler: make connect raise after import via sys.modules replacement.
        fake = mock.MagicMock()
        fake.connect.side_effect = Exception("db down")
        with mock.patch.dict(sys.modules, {"atlas_db": fake}):
            self.assertIsNone(
                po.arm_orchestration(
                    {"session_id": "s1"}, "refactor the db module now please"
                )
            )

    def test_mark_orchestrating_failure_records_friction(self):
        fake_conn = mock.MagicMock()
        fake = mock.MagicMock()
        fake.connect.return_value = fake_conn
        fake.mark_orchestrating.side_effect = Exception("db down")
        calls = []
        kws = []
        fake.record_friction.side_effect = lambda conn, s, cat, **kw: (
            calls.append((conn, s, cat)) or kws.append(kw) or 1
        )
        with (
            mock.patch.dict(sys.modules, {"atlas_db": fake}),
        ):
            self.assertIsNone(
                po.arm_orchestration(
                    {"session_id": "s1", "cwd": self.tmp},
                    "refactor the db module now please",
                )
            )
        self.assertEqual(calls, [(fake_conn, "s1", "orchestration_flag_arm_failed")])
        # arm_orchestration returns early for workers, so this caller is a lead.
        self.assertEqual(kws[0].get("role"), "lead")

    def test_friction_write_failure_still_fail_open(self):
        fake_conn = mock.MagicMock()
        fake = mock.MagicMock()
        fake.connect.return_value = fake_conn
        fake.mark_orchestrating.side_effect = Exception("db down")
        fake.record_friction.side_effect = Exception("db still down")
        with (
            mock.patch.dict(sys.modules, {"atlas_db": fake}),
        ):
            self.assertIsNone(
                po.arm_orchestration(
                    {"session_id": "s1", "cwd": self.tmp},
                    "refactor the db module now please",
                )
            )


class PlainDirNoAtlasTest(unittest.TestCase):
    """A substantive prompt in a directory that is not a project must not create .atlas/."""

    def setUp(self):
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        self.tmp = tempfile.mkdtemp()
        os.environ["ATLAS_DB"] = os.path.join(self.tmp, "atlas.db")
        os.environ["ATLAS_DECISION"] = "off"
        self.plain = os.path.join(self.tmp, "plain")
        os.makedirs(self.plain)

    def tearDown(self):
        self.env.stop()

    def test_substantive_prompt_creates_no_atlas_dir(self):
        nudge = po.arm_orchestration(
            {"session_id": "plain1", "cwd": self.plain},
            "refactor the db module now please",
        )
        self.assertIsNotNone(nudge)
        self.assertFalse(os.path.exists(os.path.join(self.plain, ".atlas")))

    def test_git_repo_still_gets_scope_and_sentinel(self):
        os.makedirs(os.path.join(self.plain, ".git"))
        po.arm_orchestration(
            {"session_id": "plain2", "cwd": self.plain},
            "refactor the db module now please",
        )
        self.assertTrue(
            os.path.exists(
                os.path.join(self.plain, ".atlas", ".run", "atlas-orchestrate.active")
            )
        )
        self.assertIsNotNone(po.resolved_scope("plain2", self.plain))


class RouteScopeTest(unittest.TestCase):
    """The route line under ATLAS_MODE=team; the one-loop line is in test_loop_mode.py."""

    def setUp(self):
        self.env = mock.patch.dict(os.environ, {"ATLAS_MODE": "team"}, clear=False)
        self.env.start()
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, ".git"))  # scope is only stored in a real project
        os.environ["ATLAS_DB"] = os.path.join(self.tmp, "atlas.db")
        os.environ["ATLAS_DECISION"] = "off"
        os.environ["ATLAS_TEAM_GATE"] = "off"  # these tests pin the in-process/crew text, not the gate route

    def tearDown(self):
        self.env.stop()

    def _arm(self, sid, prompt):
        return po.arm_orchestration({"session_id": sid, "cwd": self.tmp}, prompt)

    def test_multi_file_build_routes_to_crew(self):
        nudge = self._arm(
            "m1",
            "build the export flow across plugins/atlas/hooks/a.py, "
            "plugins/atlas/scripts/b.py and plugins/atlas/mod/c.ts",
        )
        assert nudge is not None
        self.assertNotIn("<", nudge)  # no placeholder command: this repo has no spec/dir/check to fill one
        self.assertIn("working seats", nudge)
        self.assertNotIn("${CLAUDE_PLUGIN_ROOT}", nudge)
        self.assertIn("implement/", nudge)
        self.assertLess(len(nudge.encode()), 700)
        scope = po.resolved_scope("m1", self.tmp)
        assert scope is not None
        self.assertEqual(scope["task_class"], "implement")
        self.assertGreaterEqual(scope["working_seats"], 2)
        self.assertEqual(set(scope), {"task_class", "effort", "working_seats"})

    def test_one_symbol_lookup_is_single_in_process(self):
        nudge = self._arm("l1", "investigate how resolve_substantive works")
        assert nudge is not None
        self.assertIn("one in-process atlas:explorer call with SCOPE: audit/low", nudge)
        self.assertNotIn("atlas_crew.py", nudge)
        self.assertNotIn("spawn-team", nudge)
        self.assertEqual(
            po.resolved_scope("l1", self.tmp),
            {"task_class": "audit", "effort": "low", "working_seats": 1},
        )

    def test_single_named_file_routes_to_one_worker_not_a_crew(self):
        nudge = self._arm(
            "f1", "refactor src/a.py to add type hints and run the tests"
        )
        assert nudge is not None
        self.assertIn("one in-process atlas:", nudge)
        self.assertNotIn("atlas_crew.py", nudge)
        self.assertNotIn("<", nudge)
        scope = po.resolved_scope("f1", self.tmp)
        assert scope is not None
        self.assertEqual(scope["working_seats"], 1)

    def test_several_named_files_still_route_to_a_crew(self):
        nudge = self._arm("f2", "refactor src/a.py and src/b.py to add type hints")
        assert nudge is not None
        self.assertNotIn("one in-process atlas:", nudge)
        scope = po.resolved_scope("f2", self.tmp)
        assert scope is not None
        self.assertGreaterEqual(scope["working_seats"], 2)

    def test_identical_routing_text_is_injected_once_per_session(self):
        prompt = "refactor src/a.py to add type hints and run the tests"
        first = self._arm("rep1", prompt)
        self.assertTrue(first)
        for _ in range(3):
            self.assertIsNone(self._arm("rep1", prompt))
        # the stored scope survives the suppressed repeats (gates still read it)
        self.assertIsNotNone(po.resolved_scope("rep1", self.tmp))
        # another session, and a different route, still get theirs
        self.assertEqual(self._arm("rep2", prompt), first)
        self.assertTrue(self._arm("rep1", "audit every hook across the whole repo for leaks"))

    def test_read_only_team_routes_to_tmux(self):
        os.environ["ATLAS_TEAM_GATE"] = "on"
        os.environ["ATLAS_HARNESS"] = os.environ["ATLAS_TOOLKIT_LOAD"] = ""
        with mock.patch("shutil.which", return_value="/usr/bin/tmux"):
            nudge = self._arm("r2", "audit every hook across the whole repo for leaks")
        self.assertIn("spawn-team --class audit --effort high", nudge)
        self.assertNotIn("parallel in-process", nudge)
        self.assertNotIn("roles run in-process", nudge)
        self.assertIn("only for a single-slice lookup or a closing role", nudge)

    def test_read_only_team_runs_in_process_in_parallel(self):
        # 17.35.0 sent read-only classes to spawn-team; explorers are read-only roles the team gate skips.
        nudge = self._arm("r1", "audit every hook across the whole repo for leaks")
        self.assertNotIn("spawn-team", nudge)
        self.assertIn("parallel in-process atlas:* Agent calls", nudge)
        self.assertIn("SCOPE: audit/high", nudge)
        self.assertNotIn("${CLAUDE_PLUGIN_ROOT}", nudge)
        self.assertLess(len(nudge.encode()), 700)

    def test_resolver_exception_keeps_old_nudge(self):
        prompt = "build the export flow across a.py, b.py and c.ts"
        self._arm("e1", prompt)
        self.assertIsNotNone(po.resolved_scope("e1", self.tmp))
        import atlas_resolve

        with mock.patch.object(atlas_resolve, "resolve", side_effect=RuntimeError("x")):
            nudge = self._arm("e1", prompt)
        self.assertEqual(nudge, po.ENGINE_NUDGE)
        self.assertIsNone(po.resolved_scope("e1", self.tmp))

    def test_unarmed_s1_keeps_the_scope(self):
        self._arm("s1", "build the export flow across a.py, b.py and c.ts")
        self.assertIsNotNone(po.resolved_scope("s1", self.tmp))
        self.assertIsNone(self._arm("s1", "ok thanks"))
        self.assertIsNotNone(po.resolved_scope("s1", self.tmp))

    def test_unarmed_s2_keeps_the_scope(self):
        self._arm("s2", "build the export flow across a.py, b.py and c.ts")
        self.assertIsNotNone(po.resolved_scope("s2", self.tmp))
        self.assertIsNone(self._arm("s2", "/atlas:status"))
        self.assertIsNotNone(po.resolved_scope("s2", self.tmp))

    def _spec_repo(self):
        root = Path(self.tmp)
        (root / "kit").mkdir()
        (root / "tests").mkdir()
        (root / "docs").mkdir()
        (root / "SPEC.md").write_text("# Kit\n## kit/a.py\nA\n## kit/b.py\nB\n")
        for stem in ("a", "b"):
            (root / "kit" / f"{stem}.py").write_text("def f():\n    raise NotImplementedError\n")
            (root / "tests" / f"test_{stem}.py").write_text("def test_x():\n    pass\n")
        (root / "kit" / "__init__.py").write_text("")
        (root / "docs" / "CHANGELOG.md").write_text("# Changelog\n")
        return root

    PROMPT = (
        "Implement every module in kit/ per SPEC.md so that `python3 -m pytest -q` passes. "
        "Update docs/CHANGELOG.md for the change."
    )

    def test_crew_command_is_exact_and_repo_aware(self):
        self._spec_repo()
        cmd = po.crew_command(self.tmp, self.PROMPT, "sess-9")
        assert cmd is not None
        self.assertIn("atlas_crew.py\" run --spec SPEC.md --files 'kit/*.py'", cmd)
        self.assertIn("--tests 'tests/test_{stem}.py'", cmd)
        self.assertIn("--check 'python3 -m pytest -q'", cmd)
        self.assertIn("--session sess-9 --wait 110 --changelog", cmd)
        self.assertTrue(os.path.isfile(cmd.split('"')[1]), cmd)  # the script path is real and absolute
        nudge = self._arm("c1", self.PROMPT)
        assert nudge is not None
        self.assertIn("--files 'kit/*.py'", nudge)
        self.assertIn("Don't write those files or read them", nudge)
        self.assertIn("--wait 110 --changelog '<one line: what changed>'`", nudge)
        self.assertIn("don't re-run tests", nudge)
        # the final reply after a green crew run: short, standalone, pass count + files + next
        self.assertIn("two or three short sentences", nudge)
        self.assertIn("pass count", nudge)
        self.assertIn("files changed", nudge)
        self.assertLess(len(nudge.encode()), po._CREW_NUDGE_MAX_BYTES)

    def test_crew_nudge_text_without_path_stays_under_cap(self):
        self._spec_repo()
        nudge = self._arm("c1", self.PROMPT)
        assert nudge is not None
        cmd = po.crew_command(self.tmp, self.PROMPT, "x")
        assert cmd is not None
        script = cmd.split('"')[1]
        self.assertIn(script, nudge)
        # The cap is on the nudge text without the absolute atlas_crew.py path.
        size = len(nudge.encode()) - len(script.encode()) * nudge.count(script)
        self.assertLess(size, 650)

    def test_crew_command_none_without_spec_dir_or_check(self):
        root = self._spec_repo()
        self.assertIsNone(po.crew_command(self.tmp, "Implement every module in docs/ per SPEC.md", ""))
        (root / "SPEC.md").unlink()
        self.assertIsNone(po.crew_command(self.tmp, self.PROMPT, ""))
        nudge = self._arm("c2", self.PROMPT)
        assert nudge is not None
        self.assertNotIn("<", nudge)  # never a command with placeholders the repo could not fill
        self.assertNotIn("atlas_crew.py\" run", nudge)
        self.assertIn("working seats", nudge)

    def test_crew_command_none_for_non_spec_doc_and_many_files(self):
        # the observed misfire: a one-file bug report naming a reference doc, a busy dir and a pytest command
        root = Path(self.tmp)
        (root / "scripts").mkdir()
        (root / "refs").mkdir()
        for stem in ("alpha", "beta", "gamma", "delta"):
            (root / "scripts" / f"{stem}.py").write_text("x = 1\n")
        (root / "scripts" / "test_alpha.py").write_text("def test_x():\n    pass\n")
        (root / "refs" / "crew.md").write_text("# Crew\n## Overview\nhow crews run\n## Exit codes\n")
        prompt = (
            "Fix the bug in scripts/alpha.py, see refs/crew.md, then run "
            "`python3 -m pytest -q scripts/test_alpha.py scripts/test_beta.py`."
        )
        self.assertIsNone(po.crew_command(self.tmp, prompt, ""))

    def test_crew_command_keeps_spec_with_heading_per_file(self):
        root = Path(self.tmp)
        (root / "scripts").mkdir()
        (root / "refs").mkdir()
        for stem in ("alpha", "beta", "gamma"):
            (root / "scripts" / f"{stem}.py").write_text("x = 1\n")
        (root / "refs" / "other.md").write_text("# Other\n## nothing here\n")
        (root / "refs" / "plan.md").write_text("# Plan\n## scripts/alpha.py\nA\n## beta.py\nB\n## gamma\nC\n")
        prompt = "Build scripts/ per refs/other.md and refs/plan.md; run `python3 -m pytest -q scripts`."
        cmd = po.crew_command(self.tmp, prompt, "")
        assert cmd is not None
        self.assertIn("--spec refs/plan.md --files 'scripts/*.py'", cmd)  # first spec that passes wins

    def test_crew_command_none_when_spec_covers_under_half(self):
        root = Path(self.tmp)
        (root / "scripts").mkdir()
        for stem in ("alpha", "beta", "gamma", "delta", "eps"):
            (root / "scripts" / f"{stem}.py").write_text("x = 1\n")
        (root / "plan.md").write_text("# Plan\n## scripts/alpha.py\nA\n## beta.py\nB\n")
        prompt = "Build scripts/ per plan.md; run `python3 -m pytest -q scripts`."
        self.assertIsNone(po.crew_command(self.tmp, prompt, ""))
        (root / "plan.md").write_text("# Plan\n## alpha.py\nA\n")  # one heading: under the 2-file floor
        self.assertIsNone(po.crew_command(self.tmp, prompt, ""))

    def test_every_module_is_high_effort(self):
        self.assertEqual(po.classify_scope("implement every module in kit/")[1], "high")
        self.assertEqual(po.classify_scope("fix all the file headers")[1], "high")

    def test_resolved_scope_missing_or_empty(self):
        self.assertIsNone(po.resolved_scope("nope", self.tmp))
        self.assertIsNone(po.resolved_scope("", self.tmp))

    def test_classify_scope(self):
        self.assertEqual(po.classify_scope("please make it nicer"), ("implement", "medium"))
        self.assertEqual(po.classify_scope("fix the bug in parse_args"), ("fix", "low"))
        self.assertEqual(po.classify_scope("fix the bug in foo.py"), ("fix", "low"))
        multi = po.classify_scope(
            "Refactor backend/services/auth.py to use JWT, fix the failing login "
            "test, and add rate limiting to the API."
        )
        self.assertIn(multi[1], ("medium", "high"))
        self.assertEqual(po.classify_scope("review the whole codebase"), ("audit", "high"))
        self.assertEqual(
            po.classify_scope("update tests in plugins/x/test_a.py and b.py")[0], "test"
        )
        self.assertEqual(
            po.classify_scope("rename foo in plugins/x/test_a.py")[0], "implement"
        )



class ScopeNegationTest(unittest.TestCase):
    def test_negated_class_word_is_ignored(self):
        cases = {
            "do not audit, just implement x": "implement",
            "do not audit just implement the parser": "implement",
            "don't refactor, just fix the crash in a.py": "fix",
            "dont review anything, fix the crash in a.py": "fix",
            "skip the audit and implement the cache": "implement",
            "instead of review, fix the crash in a.py": "fix",
            "without a review, fix the crash in a.py": "fix",
            "audit the auth module": "audit",
            "review the whole codebase": "audit",
            "do not touch the tests, fix the crash in a.py": "fix",
        }
        for prompt, want in cases.items():
            self.assertEqual(po.classify_scope(prompt)[0], want, prompt)


class ScopeNegationRegressionTest(unittest.TestCase):
    """D3: negation removes only the negated class verb, never a state word, and never turns a write
    ask into a read-only class."""

    def test_regressions_from_review(self):
        cases = {
            "login does not work fix it": "fix",
            "this is not working please fix": "fix",
            "Don't audit the db schema, add a column": "db",
            "don't just review it, fix it": "fix",
            "we shouldn't review this, just fix it": "fix",
        }
        for prompt, want in cases.items():
            self.assertEqual(po.classify_scope(prompt)[0], want, prompt)

    def test_must_keep_working(self):
        cases = {
            "do not audit, just implement x": "implement",
            "don't refactor, just fix the crash in a.py": "fix",
            "no need to test, just ship it": "implement",
            "don't break the build": "implement",
            "fix the audit script": "fix",
            "without review, fix the crash in a.py": "fix",
            "you should not audit this, only fix the bug": "fix",
            "never review it, build the exporter": "implement",
            "stop auditing and fix the crash in a.py": "fix",
        }
        for prompt, want in cases.items():
            self.assertEqual(po.classify_scope(prompt)[0], want, prompt)

    def test_think_we_need_and_need_phrases_negate_the_class_noun(self):
        cases = {
            "I don't think we need an audit, please just patch the null check in api.py": "fix",
            "I do not think we need a review, just fix the crash in a.py": "fix",
            "no need for an audit, just patch the null check in api.py": "fix",
            "we don't need an audit, fix the crash in a.py": "fix",
            "we do not need to audit this, fix the crash in a.py": "fix",
        }
        for prompt, want in cases.items():
            self.assertEqual(po.classify_scope(prompt)[0], want, prompt)

    def test_negation_never_makes_a_write_ask_read_only(self):
        for prompt in (
            "don't just audit the schema, add a column",
            "we shouldn't only review the hooks, change them",
            "no need for an audit, fix the db migration",
            "do not review it, implement the change",
        ):
            self.assertNotIn(po.classify_scope(prompt)[0], ("audit", "db-audit"), prompt)


CORPUS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "routing_corpus.jsonl")
# Keyword-router class accuracy of the router at commit d8a7adce (before the negation and cue rework) on
# routing_corpus.jsonl: 45 of 86. Measured by loading `git show d8a7adce:plugins/atlas/hooks/prompt_optimizer_core.py`.
HEAD_ROUTER_ACCURACY = 45 / 86
MIN_ACCURACY = 0.85
MEASURED_CORRECT = 85  # eval_routing on 87 rows, 2026-11-23
MEASURED_ROWS = 87


class RoutingCorpusTest(unittest.TestCase):
    def _rows(self):
        with open(CORPUS, encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]

    def test_corpus_shape(self):
        rows = self._rows()
        self.assertGreaterEqual(len(rows), 60)
        classes = set(json.load(open(os.path.join(os.path.dirname(CORPUS), "..", "contracts", "scope-matrix.json")))["classes"])
        self.assertEqual({r["class"] for r in rows}, classes, "every scope-matrix class is covered")
        for r in rows:
            self.assertEqual(set(r), {"prompt", "class", "effort"})
            self.assertIn(r["effort"], ("low", "medium", "high"))
        per_class = {c: sum(1 for r in rows if r["class"] == c) for c in classes}
        self.assertGreaterEqual(min(per_class.values()), 3, per_class)

    def test_keyword_router_accuracy(self):
        rows = self._rows()
        misses = [(r["class"], po.classify_scope(r["prompt"])[0], r["prompt"]) for r in rows]
        misses = [m for m in misses if m[0] != m[1]]
        acc = 1 - len(misses) / len(rows)
        print("\nrouting corpus: %d/%d = %.3f (HEAD router %.3f)" % (len(rows) - len(misses), len(rows), acc, HEAD_ROUTER_ACCURACY))
        for want, got, prompt in misses:
            print("  MISS want=%s got=%s | %s" % (want, got, prompt))
        self.assertGreaterEqual(acc, HEAD_ROUTER_ACCURACY)
        self.assertGreaterEqual(acc, MIN_ACCURACY)
        # Ratchet: pin the measured score so a regression below it fails. To update when the
        # corpus grows: run `python3 hooks/prompt_optimizer_core.py --eval-routing`, take the
        # new "heuristic: N/M" and set MEASURED_CORRECT to N (and the row count to M); raise it
        # only after a router improvement, never lower it to get green.
        self.assertEqual(len(rows), MEASURED_ROWS, "corpus size changed: re-measure and update the pin")
        self.assertGreaterEqual(len(rows) - len(misses), MEASURED_CORRECT)

    def test_eval_routing_cli_reports_model_unavailable_without_inventing_numbers(self):
        env = dict(os.environ, ATLAS_DECISION_URL="http://127.0.0.1:%d" % free_port(), ATLAS_DECISION="on")
        out = subprocess.run(
            [sys.executable, os.path.join(os.path.dirname(CORPUS), "prompt_optimizer_core.py"), "--eval-routing", "--model"],
            capture_output=True, text=True, env=env, timeout=60,
        )
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertRegex(out.stdout, r"heuristic: \d+/\d+ = \d\.\d{3}")
        self.assertIn("model: unavailable", out.stdout)
        self.assertNotRegex(out.stdout, r"model: \d")

    def test_eval_routing_scores_the_model_when_an_endpoint_answers(self):
        rows = self._rows()
        by_prompt = {r["prompt"]: r["class"] for r in rows}

        def respond(body):
            return {"task_class": choice(by_prompt.get(body["state"], "implement"), 0.95)}

        with StubDecisionServer(respond) as srv:
            result = po.eval_routing(CORPUS, use_model=True, url=srv.url)
        self.assertTrue(result["model"]["available"])
        self.assertEqual(result["model"]["answered"], len(rows))
        self.assertEqual(result["model"]["correct"], len(rows))
        self.assertEqual(result["model"]["combined_correct"], len(rows))
        self.assertIsNotNone(result["heuristic"]["accuracy"])


class RouteAgreeCountersTest(unittest.TestCase):
    PROMPT = "fix the bug in foo.py"

    def setUp(self):
        prompt_decision.reset_cache()

    def _run(self, answers):
        recorded = []
        import atlas_analytics

        with StubDecisionServer(lambda b: answers) as srv, mock.patch.dict(
            os.environ, {"ATLAS_DECISION": "on", "ATLAS_DECISION_URL": srv.url}, clear=False
        ), mock.patch.object(atlas_analytics, "record", lambda key, *a, **k: recorded.append(key)):
            po.route_scope(self.PROMPT)
        return recorded

    def test_agree_when_model_class_matches_heuristic(self):
        keys = self._run({"task_class": choice("fix", 0.95), "effort": choice("low", 0.9)})
        self.assertIn("decision.route.agree", keys)
        self.assertNotIn("decision.route.disagree", keys)

    def test_disagree_when_model_class_differs(self):
        keys = self._run({"task_class": choice("audit", 0.95), "effort": choice("low", 0.9)})
        self.assertIn("decision.route.disagree", keys)
        self.assertNotIn("decision.route.agree", keys)

    def test_neither_when_model_did_not_answer_a_class(self):
        keys = self._run({"task_class": choice("audit", 0.5)})
        self.assertNotIn("decision.route.agree", keys)
        self.assertNotIn("decision.route.disagree", keys)


class RouteScopeDecisionTest(unittest.TestCase):
    PROMPT = "do not audit, just implement the retry logic in client.py"

    def setUp(self):
        prompt_decision.reset_cache()

    def _answers(self, task_class, tc_conf, effort="low", ef_conf=0.9):
        return lambda body: {
            "prompt_class": choice("code_change", 0.95),
            "task_class": choice(task_class, tc_conf),
            "effort": choice(effort, ef_conf),
        }

    def _route(self, srv, prompt=None, **env):
        with mock.patch.dict(
            os.environ, dict({"ATLAS_DECISION": "on", "ATLAS_DECISION_URL": srv.url}, **env), clear=False
        ):
            return po.route_scope(prompt or self.PROMPT)

    def test_confident_model_answer_wins_over_keywords(self):
        # Keywords say implement/low; the model says audit/high with confidence >= 0.8.
        with StubDecisionServer(self._answers("audit", 0.9, "high", 0.85)) as srv:
            self.assertEqual(self._route(srv, "fix the bug in foo.py"), ("audit", "high"))

    def test_low_confidence_falls_back_to_keywords(self):
        with StubDecisionServer(self._answers("audit", 0.79, "high", 0.5)) as srv:
            self.assertEqual(self._route(srv, "fix the bug in foo.py"), ("fix", "low"))

    def test_invalid_class_falls_back(self):
        with StubDecisionServer(self._answers("bogus", 0.99)) as srv:
            self.assertEqual(self._route(srv, "fix the bug in foo.py")[0], "fix")

    def test_unreachable_endpoint_falls_back(self):
        with mock.patch.dict(
            os.environ, {"ATLAS_DECISION": "on", "ATLAS_DECISION_URL": "http://127.0.0.1:%d" % free_port()}
        ):
            self.assertEqual(po.route_scope("fix the bug in foo.py"), ("fix", "low"))

    def test_decision_off_never_calls_the_model(self):
        with StubDecisionServer(self._answers("audit", 0.99, "high", 0.99)) as srv:
            got = self._route(srv, "fix the bug in foo.py", ATLAS_DECISION="off")
        self.assertEqual(got, ("fix", "low"))
        self.assertEqual(srv.requests, [])

    def test_one_request_serves_arming_and_routing(self):
        prompt = "explain how the completion gate decides what to block today"
        with StubDecisionServer(self._answers("audit", 0.9, "low", 0.9)) as srv:
            with mock.patch.dict(
                os.environ, {"ATLAS_DECISION": "on", "ATLAS_DECISION_URL": srv.url}, clear=False
            ):
                po.resolve_substantive(prompt)
                po.route_scope(prompt)
        self.assertEqual(len(srv.requests), 1)

    def test_routed_nudge_uses_the_model_class(self):
        with StubDecisionServer(self._answers("audit", 0.95, "high", 0.9)) as srv:
            with mock.patch.dict(
                os.environ, {"ATLAS_DECISION": "on", "ATLAS_DECISION_URL": srv.url}, clear=False
            ):
                nudge = po._routed_nudge({"session_id": "", "cwd": os.getcwd()}, "fix the bug in foo.py")
        self.assertIn("audit/high", nudge)


class RouteNudgeTeamGateTest(unittest.TestCase):
    """The armed nudge names the route the team gate accepts (guard.team_gate_routes is the shared predicate)."""

    TEAM = [{"role": "implementer", "count": 2, "model": "sonnet"}]
    ONE = [{"role": "implementer", "count": 1, "model": "sonnet"}]

    def _nudge(self, team, tmux=True, env=None, cls="implement"):
        base = {"ATLAS_TEAM_GATE": "on", "ATLAS_HARNESS": "", "ATLAS_TOOLKIT_LOAD": ""}
        base.update(env or {})
        with mock.patch.dict(os.environ, base), mock.patch(
            "shutil.which", return_value="/usr/bin/tmux" if tmux else None
        ):
            return po._route_nudge(cls, "medium", team)

    def test_gate_routes_names_spawn_team(self):
        for team in (self.TEAM, self.ONE):
            msg = self._nudge(team)
            self.assertIn("spawn-team", msg)
            self.assertNotIn("as atlas:* calls", msg)
            self.assertNotIn("in-process atlas:implementer", msg)
            self.assertLess(len(msg.encode()), po._NUDGE_MAX_BYTES)

    def test_no_tmux_keeps_old_text(self):
        self.assertIn("as atlas:* calls", self._nudge(self.TEAM, tmux=False))
        self.assertIn("one in-process atlas:implementer call", self._nudge(self.ONE, tmux=False))

    def test_gate_off_and_omp_keep_old_text(self):
        for env in ({"ATLAS_TEAM_GATE": "off"}, {"ATLAS_HARNESS": "omp"}, {"ATLAS_TOOLKIT_LOAD": "omp"}):
            msg = self._nudge(self.TEAM, env=env)
            self.assertIn("as atlas:* calls", msg)
            self.assertNotIn("spawn-team", msg)

    def test_read_only_single_seat_stays_in_process(self):
        team = [{"role": "explorer", "count": 1, "model": "haiku"}]
        self.assertIn("in-process atlas:explorer", self._nudge(team, cls="audit", tmux=False))

    def test_single_seat_routes_with_tmux(self):
        for cls, role in (("audit", "explorer"), ("verify", "verifier"), ("docs", "docs-curator")):
            msg = self._nudge([{"role": role, "count": 1, "model": "haiku"}], cls=cls)
            self.assertIn("spawn-team --role %s --class %s" % (role, cls), msg)
            self.assertNotIn("one in-process", msg)
            self.assertLess(len(msg.encode()), po._NUDGE_MAX_BYTES)


class FinishLineTest(unittest.TestCase):
    def _nudge(self, effort):
        team = [{"role": "implementer", "count": 1, "model": "sonnet"}]
        with mock.patch.dict(os.environ, {"ATLAS_TEAM_GATE": "off"}):
            return po._route_nudge("fix", effort, team)

    def test_low_and_medium_carry_finish_line(self):
        for effort in ("low", "medium"):
            self.assertIn("Finish the whole task", self._nudge(effort))

    def test_high_omits_finish_line(self):
        self.assertNotIn("Finish the whole task", self._nudge("high"))


class FramingEmitSkipTest(unittest.TestCase):
    def test_framing_contains_spec(self):
        out = po.optimizer_framing("MY SPEC")
        self.assertIn("MY SPEC", out)
        self.assertIn("OPTIMIZED SPEC", out)

    def test_emit_context_prints_json(self):
        with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            po.emit_context("block1", "block2")
            data = json.loads(out.getvalue())
            self.assertEqual(
                data["hookSpecificOutput"]["additionalContext"], "block1\n\nblock2"
            )

    def test_emit_context_skips_empty(self):
        with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            po.emit_context("", "", "")
            self.assertEqual(out.getvalue(), "")

    def test_is_skip_empty(self):
        self.assertTrue(po.is_skip(""))
        self.assertTrue(po.is_skip("   \n  "))

    def test_is_skip_token(self):
        self.assertTrue(po.is_skip("SKIP"))
        self.assertTrue(po.is_skip("skip."))
        self.assertTrue(po.is_skip("\nSKIP\n"))

    def test_not_skip(self):
        self.assertFalse(po.is_skip("## Intent\ndo work"))


class NotifyTest(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        os.environ.pop("ATLAS_OPTIMIZE_VERBOSE", None)

    def tearDown(self):
        self.env.stop()

    def test_default_is_silent(self):
        """Noise contract: the banner is opt-in, not opt-out."""
        with mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            po.notify("## Intent\nDo the thing")
            self.assertEqual(err.getvalue(), "")

    def test_verbose_banner_without_intent(self):
        os.environ["ATLAS_OPTIMIZE_VERBOSE"] = "1"
        with mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            po.notify("just a plain spec with no intent header")
            self.assertIn("[atlas] spec injected", err.getvalue())

    def test_verbose_banner_with_intent(self):
        os.environ["ATLAS_OPTIMIZE_VERBOSE"] = "1"
        spec = "## Intent\nDo the thing\n## Steps\n1. x"
        with mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            po.notify(spec)
            out = err.getvalue()
            self.assertIn("Do the thing", out)
            self.assertEqual(len(out.strip().splitlines()), 1)  # one line, always

    def test_intent_truncated(self):
        os.environ["ATLAS_OPTIMIZE_VERBOSE"] = "1"
        spec = "## Intent\n" + "a" * 200
        with mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            po.notify(spec)
            self.assertIn("...", err.getvalue())


class AuditTest(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        os.environ.pop("ATLAS_OPTIMIZE_LOG", None)

    def tearDown(self):
        self.env.stop()

    def test_no_path_noop(self):
        po.audit("orig", "opt")  # no exception

    def test_writes_log(self):
        fd, path = tempfile.mkstemp()
        os.close(fd)
        os.environ["ATLAS_OPTIMIZE_LOG"] = path
        po.audit("orig prompt", "opt spec")
        with open(path) as fh:
            content = fh.read()
        self.assertIn("ORIGINAL: orig prompt", content)
        self.assertIn("OPTIMIZED:", content)
        self.assertIn("[OK]", content)
        os.unlink(path)

    def test_writes_fail_status(self):
        fd, path = tempfile.mkstemp()
        os.close(fd)
        os.environ["ATLAS_OPTIMIZE_LOG"] = path
        po.audit("orig prompt", None)
        with open(path) as fh:
            content = fh.read()
        self.assertIn("[SKIP/FAIL]", content)
        os.unlink(path)

    def test_oserror_swallowed(self):
        os.environ["ATLAS_OPTIMIZE_LOG"] = "/nonexistent/dir/that/cannot/exist/log.txt"
        po.audit("orig", "opt")  # no exception


class MainTest(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        self.tmp = tempfile.mkdtemp()
        os.environ["ATLAS_DB"] = os.path.join(self.tmp, "atlas.db")
        for k in (
            "ATLAS_OPTIMIZE",
            "ATLAS_OPTIMIZE_TRIGGER",
            "ATLAS_OPTIMIZE_MINLEN",
            "ATLAS_OPTIMIZE_CMD",
            "ATLAS_OPTIMIZER_MODEL",
            "ATLAS_OPTIMIZE_QUIET",
            "ATLAS_OPTIMIZE_LOG",
            "ATLAS_ENGINE_ARM",
        ):
            os.environ.pop(k, None)
        os.environ["ATLAS_ENGINE_ARM"] = "off"  # keep main() off the DB path by default
        # Payloads here carry no "cwd", so phase_gate falls back to os.getcwd() (right for a
        # real session). Run from the tmp dir so no phase ledger lands in plugins/**/.atlas.
        prev_cwd = os.getcwd()
        os.chdir(self.tmp)
        self.addCleanup(os.chdir, prev_cwd)

    def tearDown(self):
        self.env.stop()

    def _run(self, payload):
        with mock.patch(
            "sys.stdin", new=_stdin(payload) if payload is not None else io.StringIO("")
        ):
            with mock.patch("sys.stdout", new_callable=io.StringIO):
                with mock.patch("sys.stderr", new_callable=io.StringIO):
                    return po.main()

    def test_malformed_json_passthrough(self):
        with mock.patch("sys.stdin", new=io.StringIO("not json")):
            self.assertEqual(po.main(), 0)

    def test_empty_input(self):
        with mock.patch("sys.stdin", new=io.StringIO("")):
            self.assertEqual(po.main(), 0)

    def test_empty_prompt(self):
        self.assertEqual(self._run({"prompt": ""}), 0)

    def test_handback_report_no_output_no_arming(self):
        os.environ["ATLAS_OPTIMIZE"] = "always"
        os.environ["ATLAS_ENGINE_ARM"] = "on"
        with mock.patch("prompt_optimizer.arm_orchestration") as arm:
            with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
                with mock.patch(
                    "sys.stdin",
                    new=_stdin(
                        {
                            "prompt": (
                                "Another Claude session sent a message: "
                                '<agent-message from="implementer">'
                                "[Subagent hand-back] refactor done, tests pass"
                                "</agent-message>"
                            ),
                            "session_id": "s",
                        }
                    ),
                ):
                    self.assertEqual(po.main(), 0)
            self.assertEqual(out.getvalue(), "")
            arm.assert_not_called()

    def test_task_notification_no_output(self):
        os.environ["ATLAS_OPTIMIZE"] = "always"
        os.environ["ATLAS_ENGINE_ARM"] = "on"
        with mock.patch("prompt_optimizer.arm_orchestration") as arm:
            with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
                with mock.patch(
                    "sys.stdin",
                    new=_stdin(
                        {
                            "prompt": "<task-notification>build finished successfully</task-notification>",
                            "session_id": "s",
                        }
                    ),
                ):
                    self.assertEqual(po.main(), 0)
            self.assertEqual(out.getvalue(), "")
            arm.assert_not_called()

    def test_genuine_engineering_prompt_still_arms(self):
        os.environ["ATLAS_OPTIMIZE"] = "trigger"
        os.environ["ATLAS_ENGINE_ARM"] = "on"
        with mock.patch(
            "prompt_optimizer.arm_orchestration", return_value=po.ENGINE_NUDGE
        ) as arm:
            with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
                with mock.patch(
                    "sys.stdin",
                    new=_stdin(
                        {
                            "prompt": "refactor the auth module in src/auth.py and add tests",
                            "session_id": "s",
                        }
                    ),
                ):
                    self.assertEqual(po.main(), 0)
            arm.assert_called_once()
            data = json.loads(out.getvalue())
            self.assertIn(
                "atlas-orchestrate", data["hookSpecificOutput"]["additionalContext"]
            )

    def test_no_optimize_passthrough(self):
        # no trigger, no optimize -> nothing emitted, exit 0
        os.environ["ATLAS_OPTIMIZE"] = "trigger"
        self.assertEqual(self._run({"prompt": "just chatting with no prefix"}), 0)

    def test_optimize_path_emits_context(self):
        os.environ["ATLAS_OPTIMIZE"] = "trigger"
        with mock.patch(
            "prompt_optimizer.run_optimizer", return_value="## Intent\nDo work\n"
        ):
            with mock.patch(
                "sys.stdin", new=_stdin({"prompt": "opt: build the feature end to end"})
            ):
                with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
                    with mock.patch("sys.stderr", new_callable=io.StringIO):
                        self.assertEqual(po.main(), 0)
                    data = json.loads(out.getvalue())
                    self.assertIn(
                        "OPTIMIZED SPEC",
                        data["hookSpecificOutput"]["additionalContext"],
                    )

    def test_skip_result_passthrough(self):
        os.environ["ATLAS_OPTIMIZE"] = "trigger"
        with mock.patch("prompt_optimizer.run_optimizer", return_value="SKIP"):
            with mock.patch(
                "sys.stdin", new=_stdin({"prompt": "opt: build the feature end to end"})
            ):
                with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
                    with mock.patch("sys.stderr", new_callable=io.StringIO):
                        po.main()
                    # nothing emitted (skip + no nudge)
                    self.assertEqual(out.getvalue(), "")

    def test_optimizer_returns_none_no_emit(self):
        os.environ["ATLAS_OPTIMIZE"] = "trigger"
        with mock.patch("prompt_optimizer.run_optimizer", return_value=None):
            with mock.patch(
                "sys.stdin", new=_stdin({"prompt": "opt: build the feature end to end"})
            ):
                with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
                    with mock.patch("sys.stderr", new_callable=io.StringIO):
                        po.main()
                    self.assertEqual(out.getvalue(), "")

    def test_optimize_with_engine_nudge_combines(self):
        os.environ["ATLAS_OPTIMIZE"] = "trigger"
        os.environ["ATLAS_ENGINE_ARM"] = "on"
        with (
            mock.patch(
                "prompt_optimizer.run_optimizer", return_value="## Intent\nDo work\n"
            ),
            mock.patch(
                "prompt_optimizer.arm_orchestration", return_value=po.ENGINE_NUDGE
            ),
        ):
            with mock.patch(
                "sys.stdin",
                new=_stdin(
                    {"prompt": "opt: build the feature end to end", "session_id": "s"}
                ),
            ):
                with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
                    with mock.patch("sys.stderr", new_callable=io.StringIO):
                        po.main()
                    data = json.loads(out.getvalue())
                    ctx = data["hookSpecificOutput"]["additionalContext"]
                    self.assertIn("OPTIMIZED SPEC", ctx)
                    self.assertIn("atlas-orchestrate", ctx)

    def test_engine_nudge_only_when_no_optimize(self):
        os.environ["ATLAS_OPTIMIZE"] = "trigger"
        os.environ["ATLAS_ENGINE_ARM"] = "on"
        with mock.patch(
            "prompt_optimizer.arm_orchestration", return_value=po.ENGINE_NUDGE
        ):
            with mock.patch(
                "sys.stdin",
                new=_stdin(
                    {"prompt": "refactor the db module now please", "session_id": "s"}
                ),
            ):
                with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
                    with mock.patch("sys.stderr", new_callable=io.StringIO):
                        po.main()
                    data = json.loads(out.getvalue())
                    self.assertIn(
                        "atlas-orchestrate",
                        data["hookSpecificOutput"]["additionalContext"],
                    )


class OptInGateAndDirectiveTest(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        for k in ("ATLAS_OPTIMIZE_TRIGGER", "ATLAS_OPTIMIZE_MINLEN"):
            os.environ.pop(k, None)
        os.environ["ATLAS_ENGINE_ARM"] = "off"
        os.environ["ATLAS_OPTIMIZE"] = "always"  # the old auto-run setting

    def tearDown(self):
        self.env.stop()

    def _main(self, prompt):
        with mock.patch("prompt_optimizer.run_optimizer", return_value="## Intent\nX") as ro:
            with mock.patch("sys.stdin", new=_stdin({"prompt": prompt})):
                with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
                    with mock.patch("sys.stderr", new_callable=io.StringIO):
                        po.main()
        return ro, out.getvalue()

    def test_no_trigger_no_model_run_no_spec(self):
        ro, out = self._main("please build the whole feature end to end")
        ro.assert_not_called()
        self.assertNotIn("OPTIMIZED SPEC", out)

    def test_trigger_runs_model(self):
        ro, out = self._main("opt: please build the whole feature end to end")
        ro.assert_called_once()
        self.assertIn("OPTIMIZED SPEC", out)

    def test_template_carries_no_prose_style_directive(self):
        sent = po.build_optimizer_prompt("build the feature")
        self.assertIn("build the feature", sent)
        for gone in ("ASD-STE100", "Simplified Technical English", "short sentences", "## Output style"):
            self.assertNotIn(gone, sent)

    def test_main_sends_template_to_model(self):
        ro, _ = self._main("opt: please build the whole feature end to end")
        self.assertEqual(ro.call_args[0][0], po.build_optimizer_prompt("please build the whole feature end to end"))


class EndToEndSubprocessTest(unittest.TestCase):
    """A few real subprocess invocations to confirm exit codes. These do NOT
    contribute to coverage (separate process) but verify the hook's contract."""

    def setUp(self):
        self.env = dict(os.environ, ATLAS_ENGINE_ARM="off", ATLAS_OPTIMIZE="off")

    def test_exit_zero_on_empty_prompt(self):
        r = _run_hook_subprocess({"prompt": ""}, self.env)
        self.assertEqual(r.returncode, 0)

    def test_exit_zero_off_mode(self):
        r = _run_hook_subprocess({"prompt": "opt: do something here"}, self.env)
        self.assertEqual(r.returncode, 0)

    def test_exit_zero_malformed(self):
        env = dict(self.env)
        r = subprocess.run(
            [sys.executable, HOOK],
            input="not json at all",
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(r.returncode, 0)

    def test_null_prompt_is_an_empty_prompt_not_a_fault(self):
        env = dict(self.env, HOME=tempfile.mkdtemp())
        r = _run_hook_subprocess({"hook_event_name": "UserPromptSubmit", "prompt": None}, env)
        self.assertEqual(r.returncode, 0)
        self.assertNotIn("fail-open", r.stderr)
        self.assertEqual(r.stdout, "")


class RemoteOllamaRefusedTest(unittest.TestCase):
    """X5: the user prompt must never be posted to a non-loopback ollama unless the same opt-in as
    prompt_decision (ATLAS_DECISION_ALLOW_REMOTE=1) is set."""

    def setUp(self):
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        for k in ("ATLAS_OLLAMA_URL", "OLLAMA_HOST", "ATLAS_DECISION_ALLOW_REMOTE", "ATLAS_OPTIMIZE_CMD"):
            os.environ.pop(k, None)

    def tearDown(self):
        self.env.stop()

    def _urlopen_ok(self):
        cm = mock.MagicMock()
        cm.__enter__.return_value.read.return_value = json.dumps({"response": "out"}).encode()
        cm.__exit__.return_value = False
        return cm

    def test_remote_atlas_ollama_url_is_not_posted_to(self):
        os.environ["ATLAS_OLLAMA_URL"] = "http://203.0.113.9:11434"
        with mock.patch("urllib.request.OpenerDirector.open") as urlopen:
            self.assertIsNone(po.run_via_api("secret prompt", "m", 10.0))
        urlopen.assert_not_called()

    def test_remote_ollama_host_is_not_posted_to(self):
        os.environ["OLLAMA_HOST"] = "ollama.example.com:11434"
        with mock.patch("urllib.request.OpenerDirector.open") as urlopen:
            self.assertIsNone(po.run_via_api("secret prompt", "m", 10.0))
        urlopen.assert_not_called()

    def test_loopback_forms_still_post(self):
        for url in ("http://127.0.0.1:1", "localhost:11434", "http://[::1]:11434"):
            os.environ["ATLAS_OLLAMA_URL"] = url
            with self.subTest(url=url), mock.patch(
                "urllib.request.OpenerDirector.open", return_value=self._urlopen_ok()
            ) as urlopen:
                self.assertEqual(po.run_via_api("p", "m", 10.0), "out")
                urlopen.assert_called_once()

    def test_opt_in_override_allows_remote(self):
        os.environ["ATLAS_OLLAMA_URL"] = "http://203.0.113.9:11434"
        os.environ["ATLAS_DECISION_ALLOW_REMOTE"] = "1"
        with mock.patch(
            "urllib.request.OpenerDirector.open", return_value=self._urlopen_ok()
        ) as urlopen:
            self.assertEqual(po.run_via_api("p", "m", 10.0), "out")
            urlopen.assert_called_once()

    def test_refusal_is_reported_on_stderr(self):
        os.environ["ATLAS_OLLAMA_URL"] = "http://203.0.113.9:11434"
        err = io.StringIO()
        with mock.patch("sys.stderr", err), mock.patch("urllib.request.OpenerDirector.open"):
            po.run_via_api("p", "m", 10.0)
        self.assertIn("non-loopback", err.getvalue())

    def test_is_loopback_is_the_prompt_decision_function(self):
        self.assertIs(po._is_loopback, prompt_decision._is_loopback)

    def test_cli_fallback_refused_when_ollama_host_is_remote(self):
        # `ollama run` reads OLLAMA_HOST itself, so the CLI would carry the prompt off the machine too.
        os.environ["OLLAMA_HOST"] = "203.0.113.9:11434"
        with mock.patch("prompt_optimizer.run_via_api", return_value=None), mock.patch(
            "prompt_optimizer.shutil.which", return_value="/usr/bin/ollama"
        ), mock.patch("prompt_optimizer._run_argv", return_value="cli") as ra:
            self.assertIsNone(po.run_optimizer("p"))
        ra.assert_not_called()

    def test_cli_fallback_runs_when_ollama_host_is_loopback(self):
        os.environ["OLLAMA_HOST"] = "127.0.0.1:11434"
        with mock.patch("prompt_optimizer.run_via_api", return_value=None), mock.patch(
            "prompt_optimizer.shutil.which", return_value="/usr/bin/ollama"
        ), mock.patch("prompt_optimizer._run_argv", return_value="cli") as ra:
            self.assertEqual(po.run_optimizer("p"), "cli")
        ra.assert_called_once()


class ScopeKeptAcrossFollowUpTest(unittest.TestCase):
    SID = "s-keep"

    def setUp(self):
        self.root = tempfile.mkdtemp()
        for p in (mock.patch.object(po, "_scope_root", lambda cwd: self.root),
                  mock.patch.object(po, "_root_is_project", lambda root: True)):
            p.start()
            self.addCleanup(p.stop)
        self.data = {"session_id": self.SID, "cwd": self.root}

    def _store(self, ts):
        po._store_scope(self.SID, self.root, {"task_class": "fix", "effort": "low",
                                              "working_seats": 1, "ts": ts})

    def test_non_arming_follow_up_keeps_the_resolved_scope(self):
        self._store(po.time.time())
        self.assertIsNone(po.arm_orchestration(self.data, "ok"))
        self.assertEqual(po.resolved_scope(self.SID, self.root)["task_class"], "fix")

    def test_scope_expires_by_its_own_timestamp(self):
        self._store(po.time.time() - po._SCOPE_TTL_S - 10)
        self.assertIsNone(po.resolved_scope(self.SID, self.root))


class OncePerRunTest(unittest.TestCase):
    def test_scope_matrix_is_read_once_per_process(self):
        po._load_vocab.cache_clear()
        with mock.patch.object(po.json, "load", wraps=po.json.load) as load:
            po._scope_vocab()
            po._scope_vocab()
        self.assertEqual(load.call_count, 1)

    def test_main_opens_one_db_connection_per_prompt(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
        import atlas_db

        conn = mock.MagicMock()
        data = {"session_id": "s-one", "cwd": tempfile.mkdtemp(), "prompt": "fix the bug in hooks/foo.py"}
        with (
            mock.patch.dict(os.environ, {"ATLAS_DECISION": "off", "ATLAS_ENGINE_ARM": "on"}),
            mock.patch.object(po.atlas_hook_guard, "load_payload", return_value=data),
            mock.patch.object(atlas_db, "connect", return_value=conn) as connect,
            mock.patch.object(atlas_db, "init"),
            mock.patch.object(atlas_db, "mark_orchestrating"),
            mock.patch.object(atlas_db, "mark_prompt_boundary"),
            mock.patch.object(po, "_routed_nudge", return_value="n"),
            mock.patch.object(po, "contract_lessons", return_value={}),
            mock.patch.object(po, "quality_feed", return_value={}),
            mock.patch.object(po, "emit_context"),
            mock.patch.object(po, "should_optimize", return_value=(False, "")),
        ):
            po.main()
        self.assertEqual(connect.call_count, 1)


if __name__ == "__main__":
    unittest.main()
