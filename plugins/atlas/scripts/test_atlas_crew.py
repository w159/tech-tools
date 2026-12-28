#!/usr/bin/env python3
"""atlas_crew + atlas_irc + hooks/crew_worker: the team bus, the IRC gateway, leases, the stop gate, plans."""

import contextlib
import importlib.util
import io
import json
import os
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import _test_isolation  # noqa: F401
import atlas_crew
import atlas_crew_seal
import atlas_irc

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
import crew_worker  # noqa: E402

HAVE_PYTEST = importlib.util.find_spec("pytest") is not None
NEEDS_PYTEST = unittest.skipUnless(HAVE_PYTEST, "pytest is not installed")


def _bus(tmp, nicks=("a", "b"), chan="#t"):
    return atlas_irc.init_bus(Path(tmp) / "irc", chan, list(nicks), lead="lead")


class BusTests(unittest.TestCase):
    def test_post_assigns_monotonic_seq_and_drain_delivers_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = _bus(tmp)
            r1 = atlas_irc.post(d, "a", "#t", "READY a: f(x)")
            r2 = atlas_irc.post(d, "b", "a", "what does f return?")
            self.assertEqual((r1["seq"], r2["seq"]), (1, 2))
            got = atlas_irc.drain(d, "a")
            # a does not get its own channel post back, only b's direct question
            self.assertEqual([r["seq"] for r in got], [2])
            self.assertEqual(atlas_irc.drain(d, "a"), [])
            self.assertEqual([r["seq"] for r in atlas_irc.drain(d, "b")], [1])

    def test_direct_message_is_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = _bus(tmp, nicks=("a", "b", "c"))
            atlas_irc.post(d, "a", "b", "only for b")
            self.assertEqual(atlas_irc.drain(d, "c"), [])
            self.assertEqual(len(atlas_irc.drain(d, "b")), 1)

    def test_concurrent_posts_never_reuse_a_seq(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = _bus(tmp)
            ts = [
                threading.Thread(
                    target=lambda i=i: atlas_irc.post(d, "a", "#t", f"m{i}")
                )
                for i in range(40)
            ]
            for t in ts:
                t.start()
            for t in ts:
                t.join()
            seqs = [r["seq"] for r in atlas_irc.history(d)]
            self.assertEqual(sorted(seqs), list(range(1, 41)))

    def _wait(self, d, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = atlas_irc.main(["--dir", str(d), "wait", "--as", "b", *argv])
        return code, buf.getvalue()

    def test_wait_matches_an_announcement_made_before_waiting_with_all(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = _bus(tmp)
            atlas_irc.post(d, "a", "#t", "READY a: parse(text) -> Tree")
            code, out = self._wait(
                d, "--all", "--from", "a", "--match", "READY", "--timeout", "2"
            )
            self.assertEqual(code, 0)
            self.assertIn("MATCH <a> #t: READY a", out)

    def test_wait_ignores_history_by_default_and_finds_it_with_all(self):
        # live: a stale false DONE already on the log satisfied `irc wait --from ranges --match done`
        with tempfile.TemporaryDirectory() as tmp:
            d = _bus(tmp)
            atlas_irc.post(d, "a", "#t", "DONE a: stale", kind="done")
            atlas_irc.set_cursor(d, "b", 1)  # the stale DONE was already delivered to b
            code, _ = self._wait(d, "--from", "a", "--match", "done", "--timeout", "0.3")
            self.assertEqual(code, 3)
            code, out = self._wait(d, "--all", "--from", "a", "--match", "done", "--timeout", "2")
            self.assertEqual(code, 0)
            self.assertIn("DONE a: stale", out)
            threading.Timer(0.2, lambda: atlas_irc.post(d, "a", "#t", "DONE a: fresh", kind="done")).start()
            code, out = self._wait(d, "--new-only", "--from", "a", "--match", "done", "--timeout", "5")
            self.assertEqual(code, 0)
            self.assertIn("DONE a: fresh", out)

    def test_wait_times_out_with_exit_3(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = _bus(tmp)
            atlas_irc.post(d, "a", "#t", "still working")
            code, out = self._wait(
                d, "--from", "a", "--match", "READY", "--timeout", "0.2"
            )
            self.assertEqual(code, 3)
            self.assertIn("timeout", out)

    def _need(self, d, *args, nick="b"):
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {"ATLAS_IRC_DIR": str(d), "ATLAS_IRC_NICK": nick}), \
                contextlib.redirect_stdout(buf):
            code = atlas_irc.main(["need", *args])
        return code, buf.getvalue()

    def test_need_waits_for_every_named_peer(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = _bus(tmp, nicks=("a", "b", "c"))
            atlas_irc.post(d, "a", "#t", "READY a: f()")
            code, out = self._need(d, "a", "c", "--timeout", "0.3")
            self.assertEqual(code, 3)
            self.assertIn("still waiting for: c", out)
            threading.Timer(0.2, lambda: atlas_irc.post(d, "c", "#t", "DONE c", kind="done")).start()
            code, out = self._need(d, "a", "c", "--timeout", "5")
            self.assertEqual(code, 0)
            self.assertIn("<c> DONE c", out)

    def test_need_done_ignores_ready_and_returns_after_done(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = _bus(tmp, nicks=("a", "b"))
            atlas_irc.post(d, "a", "#t", "READY a: f()")
            code, out = self._need(d, "--done", "a", "--timeout", "0.3")
            self.assertEqual(code, 3)
            self.assertIn("still waiting for: a", out)
            atlas_irc.post(d, "a", "#t", "DONE a", kind="done")
            code, out = self._need(d, "--done", "a", "--timeout", "2")
            self.assertEqual(code, 0)
            self.assertIn("<a> DONE a", out)

    def test_need_exits_4_naming_a_peer_that_gave_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = _bus(tmp, nicks=("a", "b"))
            atlas_irc.post(d, "a", "#t", "GAVE UP a: `pytest` still fails", kind="failed")
            for extra in ((), ("--done",)):
                code, out = self._need(d, *extra, "a", "--timeout", "5")
                self.assertEqual(code, 4)
                self.assertIn("gave up: a", out)

    def test_need_and_wait_refuse_a_name_that_is_not_a_peer(self):
        # live: a worker waited 100 s on `--from lead`, then slept 90 s
        with tempfile.TemporaryDirectory() as tmp:
            d = _bus(tmp, nicks=("a", "b"))
            code, out = self._need(d, "zed", "--timeout", "5")
            self.assertEqual(code, 2)
            self.assertIn("peers are a, b", out)
            code, _ = self._need(d, "lead", "--timeout", "5")
            self.assertEqual(code, 2)

    def test_wait_wakes_on_a_later_post(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = _bus(tmp)
            threading.Timer(0.3, lambda: atlas_irc.post(d, "a", "b", "DONE a")).start()
            code, out = self._wait(
                d, "--from", "a", "--match", "DONE|READY", "--timeout", "5"
            )
            self.assertEqual(code, 0)
            self.assertIn("DONE a", out)


class GatewayTests(unittest.TestCase):
    def test_port_file_is_never_observed_empty_while_rewritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = _bus(tmp)
            gw = atlas_irc.Gateway(d)
            gw.port = 6667
            gw.publish_port()
            stop = threading.Event()

            def rewrite():
                while not stop.is_set():
                    gw.publish_port()

            th = threading.Thread(target=rewrite)
            th.start()
            try:
                for _ in range(3000):
                    self.assertEqual((d / "port").read_text(), "6667")
            finally:
                stop.set()
                th.join()

    def test_read_port_waits_through_an_empty_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = _bus(tmp)
            (d / "port").write_text("", encoding="utf-8")
            threading.Timer(
                0.2, lambda: (d / "port").write_text("4242", encoding="utf-8")
            ).start()
            self.assertEqual(atlas_irc.read_port(d, timeout=3), 4242)
            self.assertIsNone(atlas_irc.read_port(d / "missing", timeout=0.2))

    def test_irc_client_joins_sees_replay_and_relays_both_ways(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = _bus(tmp, nicks=("geom", "report"))
            atlas_irc.post(d, "geom", "#t", "READY geom: area()")
            gw = atlas_irc.Gateway(d)
            th = threading.Thread(target=gw.serve_forever, daemon=True)
            th.start()
            port = atlas_irc.read_port(d, timeout=5)
            self.assertIsNotNone(port)
            s = socket.create_connection(("127.0.0.1", port))
            s.settimeout(3)
            s.sendall(b"PASS " + atlas_irc.gateway_token(d).encode() + b"\r\nNICK geom\r\nUSER h 0 * :h\r\n")
            time.sleep(0.2)
            s.sendall(b"NICK human\r\nJOIN #t\r\nPRIVMSG #t :hi workers\r\n")
            time.sleep(0.4)
            atlas_irc.post(d, "report", "#t", "READY report: render()")
            buf = b""
            end = time.time() + 3
            while time.time() < end and b"READY report" not in buf:
                try:
                    buf += s.recv(65536)
                except socket.timeout:
                    break
            gw.stop.set()
            s.close()
            text = buf.decode()
            self.assertIn(" 433 ", text)  # worker nick is reserved
            self.assertIn("001 human", text)
            self.assertIn("READY geom: area()", text)  # replay on join
            self.assertIn(
                ":report!worker@atlas PRIVMSG #t :READY report: render()", text
            )  # live relay
            sent = [r for r in atlas_irc.history(d) if r["from"] == "human"]
            self.assertEqual(
                sent[0]["text"], "hi workers"
            )  # a client message reaches the workers' log
            self.assertEqual(len(atlas_irc.drain(d, "geom")), 2)


class HookTests(unittest.TestCase):
    def test_global_hook_binding_is_inert_outside_a_crew_worker(self):
        with (
            mock.patch.dict(os.environ, {}, clear=True),
            mock.patch.object(sys, "argv", ["crew_worker.py", "PreToolUse"]),
            mock.patch.object(sys, "stdin", io.StringIO("not-json")),
            mock.patch.object(crew_worker, "pre_tool_use") as pre,
            mock.patch.object(crew_worker, "post_tool_use") as post,
            mock.patch.object(crew_worker, "stop") as stop,
        ):
            self.assertEqual(crew_worker.main(), 0)
        pre.assert_not_called()
        post.assert_not_called()
        stop.assert_not_called()

    def _env(self, tmp, **extra):
        d = _bus(tmp, nicks=("semver", "ranges"))
        env = {
            "ATLAS_IRC_DIR": str(d),
            "ATLAS_IRC_NICK": "ranges",
            "ATLAS_CREW_ROOT": tmp,
            "ATLAS_CREW_OWNS": json.dumps(["pkg/ranges.py"]),
            "ATLAS_CREW_OWNERS": json.dumps(
                {"pkg/ranges.py": "ranges", "pkg/semver.py": "semver"}
            ),
            "ATLAS_CREW_CHECK": "",
            "ATLAS_CREW_MAX_BLOCKS": "2",
        }
        env.update(extra)
        return d, env

    def _run(self, env, fn, payload) -> Any:
        buf = io.StringIO()
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(buf):
            fn(payload)
        return json.loads(buf.getvalue()) if buf.getvalue() else None

    def test_lease_denies_edit_of_a_peers_file_and_names_the_owner(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, env = self._env(tmp)
            out = self._run(
                env,
                crew_worker.pre_tool_use,
                {
                    "tool_name": "Edit",
                    "tool_input": {"file_path": f"{tmp}/pkg/semver.py"},
                },
            )
            hs = out["hookSpecificOutput"]
            self.assertEqual(hs["permissionDecision"], "deny")
            self.assertIn("leased to semver", hs["permissionDecisionReason"])
            self.assertIsNone(
                self._run(
                    env,
                    crew_worker.pre_tool_use,
                    {
                        "tool_name": "Write",
                        "tool_input": {"file_path": "pkg/ranges.py"},
                    },
                )
            )
            self.assertIsNone(
                self._run(
                    env,
                    crew_worker.pre_tool_use,
                    {"tool_name": "Read", "tool_input": {"file_path": "pkg/semver.py"}},
                )
            )

    def test_lease_denies_a_bash_write_to_a_peers_file_but_not_a_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, env = self._env(tmp)

            def bash(cmd):
                return self._run(
                    env, crew_worker.pre_tool_use, {"tool_name": "Bash", "tool_input": {"command": cmd}}
                )

            for cmd in (
                "cat > pkg/semver.py <<'EOF'\nx = 1\nEOF",
                "echo x >> ./pkg/semver.py",
                "sed -i 's/a/b/' pkg/semver.py",
                "cp /tmp/x.py pkg/semver.py",
                "python3 - <<'EOF'\nopen('pkg/semver.py', 'w').write('')\nEOF",
                "python3 -c \"from pathlib import Path; Path('pkg/semver.py').write_text('')\"",
            ):
                out = bash(cmd)
                self.assertIsNotNone(out, cmd)
                self.assertIn("leased to semver", out["hookSpecificOutput"]["permissionDecisionReason"])
            for cmd in (
                "cat pkg/semver.py > /tmp/copy.txt",
                "grep -n def pkg/semver.py; cat > pkg/ranges.py <<'EOF'\nx = 1\nEOF",
                "python3 -m pytest -q tests/test_semver.py",
            ):
                self.assertIsNone(bash(cmd), cmd)

    def test_post_tool_use_pushes_peer_messages_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._env(tmp)
            atlas_irc.post(d, "semver", "#t", "READY semver: Version.parse(s)")
            out = self._run(env, crew_worker.post_tool_use, {})
            self.assertIn(
                "[irc] <semver> #t: READY semver",
                out["hookSpecificOutput"]["additionalContext"],
            )
            self.assertIsNone(self._run(env, crew_worker.post_tool_use, {}))

    def test_post_tool_use_ends_session_when_bash_check_posted_done_and_rerun_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._env(tmp, ATLAS_CREW_CHECK="true")
            bash = {"tool_name": "Bash"}
            self.assertIsNone(self._run(env, crew_worker.post_tool_use, bash))  # no DONE yet
            atlas_irc.post(d, "ranges", "#t", "DONE ranges: check passes", kind="done")
            self.assertIsNone(self._run(env, crew_worker.post_tool_use, {"tool_name": "Edit"}))
            out = self._run(env, crew_worker.post_tool_use, bash)
            self.assertIs(out["continue"], False)
            self.assertIn("ranges", out["stopReason"])
            self.assertIs(json.loads((d / "stop" / "ranges.json").read_text())["passed"], True)

    def test_post_tool_use_does_not_trust_a_hand_posted_done(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._env(tmp, ATLAS_CREW_CHECK="exit 1")
            atlas_irc.post(d, "ranges", "#t", "DONE ranges: check passes", kind="done")
            self.assertIsNone(self._run(env, crew_worker.post_tool_use, {"tool_name": "Bash"}))

    def test_post_tool_use_early_exit_keeps_pushed_messages_but_yields_to_a_question(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._env(tmp, ATLAS_CREW_CHECK="true")
            atlas_irc.post(d, "ranges", "#t", "DONE ranges: check passes", kind="done")
            atlas_irc.post(d, "semver", "#t", "READY semver: Version.parse(s); ranges imports it")
            out = self._run(env, crew_worker.post_tool_use, {"tool_name": "Bash"})
            self.assertIs(out["continue"], False)
            self.assertIn("READY semver", out["hookSpecificOutput"]["additionalContext"])
            atlas_irc.post(d, "semver", "ranges", "need prerelease compare?")
            out = self._run(env, crew_worker.post_tool_use, {"tool_name": "Bash"})
            self.assertNotIn("continue", out)
            self.assertIn("need prerelease", out["hookSpecificOutput"]["additionalContext"])

    def test_stop_gate_refuses_while_check_fails_then_gives_up_at_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._env(tmp, ATLAS_CREW_CHECK="echo boom; exit 1")
            for i in (1, 2):
                out = self._run(env, crew_worker.stop, {})
                self.assertEqual(out["decision"], "block")
                self.assertIn(f"attempt {i}/2", out["reason"])
                self.assertIn("boom", out["reason"])
            self.assertIsNone(self._run(env, crew_worker.stop, {}))
            last = atlas_irc.history(d)[-1]
            self.assertTrue(last["text"].startswith("GAVE UP ranges"))

    def test_stop_gate_passes_and_announces_done(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._env(tmp, ATLAS_CREW_CHECK="true")
            self.assertIsNone(self._run(env, crew_worker.stop, {}))
            self.assertEqual(atlas_irc.history(d)[-1]["kind"], "done")

    def test_stop_gate_does_not_repeat_a_done_the_check_already_posted(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._env(tmp, ATLAS_CREW_CHECK="true")
            atlas_irc.post(d, "ranges", "#t", "DONE ranges: check passes", kind="done")
            before = len(atlas_irc.history(d))
            self.assertIsNone(self._run(env, crew_worker.stop, {}))
            self.assertEqual(len(atlas_irc.history(d)), before)

    def test_irc_done_posts_once_and_again_after_a_give_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = _bus(tmp, nicks=("ranges",))
            dones = lambda: [r for r in atlas_irc.history(d) if r.get("kind") == "done"]
            with mock.patch.dict(os.environ, {"ATLAS_IRC_NICK": "ranges"}), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(atlas_irc.main(["--dir", str(d), "done"]), 0)
                self.assertEqual(atlas_irc.main(["--dir", str(d), "done"]), 0)
                self.assertEqual(len(dones()), 1)
                self.assertEqual(dones()[0]["text"], "DONE ranges: check passes")
                atlas_irc.post(d, "ranges", "#t", "GAVE UP ranges: x", kind="failed")
                self.assertEqual(atlas_irc.main(["--dir", str(d), "done", "fixed"]), 0)
                self.assertEqual(len(dones()), 2)
                self.assertEqual(dones()[1]["text"], "DONE ranges: fixed")

    def test_stop_gate_holds_a_worker_with_an_unanswered_question(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._env(tmp, ATLAS_CREW_CHECK="true")
            atlas_irc.post(d, "semver", "ranges", "do you need prerelease compare?")
            out = self._run(env, crew_worker.stop, {})
            self.assertEqual(out["decision"], "block")
            self.assertIn("do you need prerelease compare?", out["reason"])
            self.assertIsNone(self._run(env, crew_worker.stop, {}))


class PlanTests(unittest.TestCase):
    def _plan(self, tmp, workers, **extra):
        p = Path(tmp) / "plan.json"
        p.write_text(json.dumps({"goal": "g", "workers": workers, **extra}))
        return p

    def test_overlapping_ownership_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self._plan(
                tmp,
                [
                    {"name": "a", "owns": ["x.py"], "task": "t"},
                    {"name": "b", "owns": ["x.py"], "task": "t"},
                ],
            )
            with self.assertRaisesRegex(ValueError, "owned by both"):
                atlas_crew.load_plan(p)

    def test_worker_without_files_or_bad_name_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "owns no files"):
                atlas_crew.load_plan(
                    self._plan(tmp, [{"name": "a", "owns": [], "task": "t"}])
                )
            with self.assertRaisesRegex(ValueError, "must match"):
                atlas_crew.load_plan(
                    self._plan(tmp, [{"name": "a b", "owns": ["x"], "task": "t"}])
                )
            with self.assertRaisesRegex(ValueError, "reserved"):
                atlas_crew.load_plan(
                    self._plan(tmp, [{"name": "lead", "owns": ["x"], "task": "t"}])
                )

    def test_context_hands_over_one_markdown_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "SPEC.md").write_text(
                "# Spec\nintro\n## 1. `semver.py`\nsemver body\n### Version\nv\n## 2. `ranges.py`\nranges body\n"
            )
            ctx = atlas_crew.resolve_context(["SPEC.md#semver", "literal note"], tmp)
            self.assertIn("semver body", ctx)
            self.assertIn("### Version", ctx)
            self.assertNotIn("ranges body", ctx)
            self.assertIn("literal note", ctx)

    def test_context_long_single_line_is_literal_text(self):
        # stat() raises OSError (ENAMETOOLONG) on an over-long name; it must stay literal text
        long_line = "x" * 400
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(atlas_crew.resolve_context([long_line], tmp), long_line)
            self.assertEqual(atlas_crew.resolve_context([long_line + "#head"], tmp), long_line + "#head")

    def test_title_heading_hands_over_only_its_preamble(self):
        text = "# Spec\nintro\n## 1. `a.py`\na body\n"
        self.assertEqual(atlas_crew.section(text, "Spec"), "# Spec\nintro")

    def test_auto_plan_gives_each_file_its_own_section_test_and_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pkg").mkdir()
            (root / "tests").mkdir()
            (root / "SPEC.md").write_text(
                "# Kit\nintro\n## Module dependency\na <- b\n## 1. `pkg/a.py`\nA\n"
                "### `class DependencyGraph`\nG\n## 2. `pkg/b.py`\nB\n"
            )
            for n in ("a", "b", "__init__"):
                (root / "pkg" / f"{n}.py").write_text("")
            for n in ("a", "b"):
                (root / "tests" / f"test_{n}.py").write_text("")
            plan = atlas_crew.auto_plan(
                tmp, "SPEC.md", "pkg/*.py", "tests/test_{stem}.py", "python3 -m pytest -q"
            )
        self.assertEqual(plan["context"], ["SPEC.md#Kit", "SPEC.md#Module dependency"])
        self.assertEqual([w["name"] for w in plan["workers"]], ["a", "b"])
        a = plan["workers"][0]
        self.assertEqual(a["owns"], ["pkg/a.py"])
        self.assertEqual(a["context"], ["SPEC.md#1. `pkg/a.py`", "pkg/a.py"])
        self.assertEqual(a["check"], "irc check")
        self.assertEqual(a["unit_check"], "python3 -m pytest -q tests/test_a.py")
        self.assertEqual(a["needs"], [])

    def _dep_tree(self, tmp, files):
        root = Path(tmp)
        (root / "pkg").mkdir()
        (root / "tests").mkdir()
        (root / "SPEC.md").write_text("# Kit\nintro\n")
        for n, body in files.items():
            (root / "pkg" / f"{n}.py").write_text(body)
            (root / "tests" / f"test_{n}.py").write_text("")
        return atlas_crew.auto_plan(
            tmp, "SPEC.md", "pkg/*.py", "tests/test_{stem}.py", "python3 -m pytest -q"
        )

    def test_auto_plan_wires_the_wait_for_imported_peers_into_the_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = self._dep_tree(
                tmp, {"leaf": "", "mid": "from .leaf import x\n", "top": "from . import leaf, mid\n"}
            )
        ws = {w["name"]: w for w in plan["workers"]}
        for w in ws.values():
            self.assertEqual(w["check"], "irc check")
            self.assertNotIn("irc", w["unit_check"])
        self.assertEqual(ws["leaf"]["needs"], [])
        self.assertEqual(ws["mid"]["needs"], ["leaf"])
        self.assertEqual(ws["top"]["needs"], ["leaf", "mid"])
        self.assertEqual(ws["top"]["unit_check"], "python3 -m pytest -q tests/test_top.py")
        self.assertEqual(ws["leaf"]["unit_check"], "python3 -m pytest -q tests/test_leaf.py")

    def test_worker_env_carries_the_needs_and_unit_check_of_an_auto_plan_worker(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = self._dep_tree(tmp, {"leaf": "", "mid": "from .leaf import x\n"})
            mid = [w for w in plan["workers"] if w["name"] == "mid"][0]
            env = atlas_crew.worker_env(Path(tmp) / "run", plan, mid, tmp)
        self.assertEqual(env["ATLAS_CREW_CHECK"], "irc check")
        self.assertEqual(env["ATLAS_CREW_NEEDS"], "leaf")
        self.assertEqual(env["ATLAS_CREW_UNIT_CHECK"], "python3 -m pytest -q tests/test_mid.py")

    def test_load_plan_wraps_a_hand_written_check_in_irc_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "plan.json"
            p.write_text(json.dumps({"workers": [
                {"name": "a", "owns": ["a.py"], "task": "t", "check": "pytest -q t_a.py"},
                {"name": "b", "owns": ["b.py"], "task": "t", "check": "pytest -q t_b.py", "needs": ["a"]},
                {"name": "c", "owns": ["c.py"], "task": "t"},
            ]}))
            ws = {w["name"]: w for w in atlas_crew.load_plan(p)["workers"]}
            p.write_text(json.dumps({"workers": list(ws.values())}))
            again = {w["name"]: w for w in atlas_crew.load_plan(p)["workers"]}
        self.assertEqual((ws["a"]["check"], ws["a"]["unit_check"], ws["a"]["needs"]), ("irc check", "pytest -q t_a.py", []))
        self.assertEqual(ws["b"]["needs"], ["a"])
        self.assertFalse(ws["c"].get("check"))
        self.assertEqual(again, ws)  # idempotent

    def test_import_cycle_yields_no_mutual_wait(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = self._dep_tree(
                tmp, {"a": "from .b import y\n", "b": "from .a import x\n", "c": "from .a import x\n"}
            )
        needs = {w["name"]: w["needs"] for w in plan["workers"]}
        self.assertEqual(needs, {"a": ["b"], "b": [], "c": ["a"]})

    def test_interface_keeps_public_signatures_and_drops_bodies(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "m.py"
            f.write_text(
                "from dataclasses import dataclass\n"
                "@dataclass\nclass Version:\n    \"\"\"A version.\"\"\"\n    major: int\n"
                "    def bump(self, n: int = 1) -> 'Version':\n        \"\"\"Bump it.\"\"\"\n        raise NotImplementedError\n"
                "    def _hidden(self): ...\n"
                "def _private(): ...\n"
            )
            out = atlas_crew._interface(f)
            self.assertEqual(atlas_crew._interface(Path(tmp) / "missing.py"), "")
        self.assertIn("class Version:", out)
        self.assertIn("    major: int", out)
        self.assertIn("def bump(self, n: int=1) -> 'Version': ...  # Bump it.", out)
        self.assertNotIn("NotImplementedError", out)
        self.assertNotIn("_hidden", out)
        self.assertNotIn("_private", out)

    def test_auto_plan_hands_a_worker_the_interfaces_of_the_peers_it_imports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pkg").mkdir()
            (root / "SPEC.md").write_text("# Kit\nintro\n## `pkg/a.py`\nA\n")
            (root / "pkg" / "a.py").write_text("from .b import B\n")
            (root / "pkg" / "b.py").write_text("class B:\n    def go(self) -> int:\n        raise NotImplementedError\n")
            (root / "pkg" / "c.py").write_text("import os\n")
            plan = atlas_crew.auto_plan(tmp, "SPEC.md", "pkg/*.py")
        ws = {w["name"]: w for w in plan["workers"]}
        ctx = ws["a"]["context"]
        iface = [e for e in ctx if e.startswith("Interfaces of the peer files you import")]
        self.assertEqual(len(iface), 1)
        self.assertIn("# b owns pkg/b.py", iface[0])
        self.assertIn("class B:", iface[0])
        self.assertEqual(ctx[-1], "pkg/a.py")
        self.assertLess(ctx.index(iface[0]), ctx.index("pkg/a.py"))
        for n in ("b", "c"):
            self.assertFalse([e for e in ws[n]["context"] if e.startswith("Interfaces")])

    def test_local_deps_resolves_import_forms_without_self_or_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pkg").mkdir()
            (root / "pkg" / "a.py").write_text(
                "from . import b as bm\nimport pkg.c\nfrom pkg.b import X\nfrom .a import Y\nimport json\n"
            )
            rels = ["pkg/a.py", "pkg/b.py", "pkg/c.py"]
            self.assertEqual(atlas_crew._local_deps("pkg/a.py", rels, root), ["pkg/b.py", "pkg/c.py"])

    def _kit(self, tmp, src, tests, layout="pkg"):
        """Write a tree: `src` {rel: body} and `tests` {rel: body} under tmp, plus a SPEC.md."""
        root = Path(tmp)
        (root / "SPEC.md").write_text("# Kit\nintro\n")
        for rel, body in {**src, **tests}.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(body)
        return root

    def test_auto_plan_context_does_not_hold_the_workers_test_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._kit(tmp, {"pkg/a.py": "from .b import B\n", "pkg/b.py": "class B:\n    pass\n"},
                      {"tests/test_a.py": "def test_a():\n    assert 1 == 1\n", "tests/test_b.py": "def test_b(): pass\n"})
            plan = atlas_crew.auto_plan(tmp, "SPEC.md", "pkg/*.py", "tests/test_{stem}.py", "python3 -m pytest -q")
        a = {w["name"]: w for w in plan["workers"]}["a"]
        self.assertEqual(a["tests"], ["tests/test_a.py"])
        self.assertFalse([e for e in a["context"] if "def test_" in e])

    def test_needs_include_a_peer_imported_inside_a_function(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._kit(tmp, {"pkg/a.py": "def f():\n    if True:\n        from .b import B\n        return B\n", "pkg/b.py": ""},
                      {"tests/test_a.py": "", "tests/test_b.py": ""})
            plan = atlas_crew.auto_plan(tmp, "SPEC.md", "pkg/*.py", "tests/test_{stem}.py", "python3 -m pytest -q")
        self.assertEqual({w["name"]: w for w in plan["workers"]}["a"]["needs"], ["b"])

    def test_needs_include_a_peer_imported_as_from_dot_import_x(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._kit(tmp, {"pkg/a.py": "from . import b\n", "pkg/b.py": ""},
                      {"tests/test_a.py": "", "tests/test_b.py": ""})
            plan = atlas_crew.auto_plan(tmp, "SPEC.md", "pkg/*.py", "tests/test_{stem}.py", "python3 -m pytest -q")
        self.assertEqual({w["name"]: w for w in plan["workers"]}["a"]["needs"], ["b"])

    def test_needs_include_a_peer_imported_by_absolute_package_name_in_a_src_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._kit(tmp, {"src/pkg/a.py": "import pkg.b\n", "src/pkg/b.py": ""},
                      {"tests/test_a.py": "", "tests/test_b.py": ""})
            plan = atlas_crew.auto_plan(tmp, "SPEC.md", "src/pkg/*.py", "tests/test_{stem}.py", "python3 -m pytest -q")
        self.assertEqual({w["name"]: w for w in plan["workers"]}["a"]["needs"], ["b"])

    def test_needs_include_a_peer_only_the_workers_test_file_imports(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._kit(tmp, {"pkg/a.py": "", "pkg/b.py": "def parse(s):\n    raise NotImplementedError\n"},
                      {"tests/test_a.py": "from pkg.a import f\nfrom pkg.b import parse\n", "tests/test_b.py": ""})
            plan = atlas_crew.auto_plan(tmp, "SPEC.md", "pkg/*.py", "tests/test_{stem}.py", "python3 -m pytest -q")
        ws = {w["name"]: w for w in plan["workers"]}
        self.assertEqual(ws["a"]["needs"], ["b"])
        self.assertEqual(ws["b"]["needs"], [])
        self.assertTrue([e for e in ws["a"]["context"] if e.startswith("Interfaces")])

    def test_cycles_through_test_imports_are_still_broken(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._kit(tmp, {"pkg/a.py": "from .b import x\n", "pkg/b.py": ""},
                      {"tests/test_a.py": "", "tests/test_b.py": "from pkg.a import y\n"})
            plan = atlas_crew.auto_plan(tmp, "SPEC.md", "pkg/*.py", "tests/test_{stem}.py", "python3 -m pytest -q")
        ws = {w["name"]: w for w in plan["workers"]}
        self.assertEqual(ws["a"]["needs"], ["b"])
        self.assertEqual(ws["b"]["needs"], [])

    def test_a_hash_line_inside_a_code_fence_does_not_end_the_section(self):
        text = (
            "# Spec\n## 6. `lock.py`\nformat:\n```\n# lockfile v1\npkg a\n```\n"
            "inline ``` `` a`b `` ``` stays text\nmore\n## 7. `graph.py`\ng\n"
        )
        sec = atlas_crew.section(text, "6. `lock.py`")
        self.assertIn("more", sec or "")
        self.assertNotIn("graph", sec or "")

    def test_auto_plan_scopes_package_sections_and_prefixes_twin_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spec = "# W\n## alpha overview\nA\n## 1. `alpha/cli.py`\na\n## beta overview\nB\n## 1. `beta/cli.py`\nb\n"
            (root / "SPEC.md").write_text(spec)
            for pkg in ("alpha", "beta"):
                (root / pkg).mkdir()
                (root / pkg / "cli.py").write_text("")
                (root / "tests" / pkg).mkdir(parents=True)
                (root / "tests" / pkg / "test_cli.py").write_text("")
            plan = atlas_crew.auto_plan(
                tmp, "SPEC.md", "*/cli.py", "tests/{parent}/test_{stem}.py", "python3 -m pytest -q"
            )
        self.assertEqual(plan["context"], ["SPEC.md#W"])
        beta = {w["name"]: w for w in plan["workers"]}["beta-cli"]
        self.assertEqual(
            beta["context"], ["SPEC.md#beta overview", "SPEC.md#1. `beta/cli.py`", "beta/cli.py"]
        )
        self.assertEqual(beta["unit_check"], "python3 -m pytest -q tests/beta/test_cli.py")

    def test_auto_plan_never_makes_a_worker_of_a_matched_test_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "SPEC.md").write_text("# Kit\nintro\n")
            for n in ("geom", "test_geom", "report", "test_report"):
                (root / f"{n}.py").write_text("")
            plan = atlas_crew.auto_plan(tmp, "SPEC.md", "*.py", "test_{stem}.py", "python3 -m pytest -q")
            (root / "extra_test.py").write_text("")
            (root / "test_solo.py").write_text("")
            plan2 = atlas_crew.auto_plan(tmp, "SPEC.md", "*.py", None, "python3 -m pytest -q")
        self.assertEqual([w["name"] for w in plan["workers"]], ["geom", "report"])
        self.assertEqual(plan["workers"][0]["tests"], ["test_geom.py"])
        self.assertEqual([w["name"] for w in plan2["workers"]], ["geom", "report"])

    def test_worker_prompt_names_peers_ownership_and_check(self):
        plan = {
            "goal": "g",
            "workers": [
                {
                    "name": "a",
                    "owns": ["a.py"],
                    "task": "do a",
                    "check": "pytest -q t_a.py",
                },
                {"name": "b", "owns": ["b.py"], "task": "do b"},
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            text = atlas_crew.worker_prompt(plan, plan["workers"][0], "crew-x", tmp)
        self.assertIn("- b owns b.py", text)
        self.assertIn("`pytest -q t_a.py` passes", text)
        self.assertIn("- a.py", text)

    def test_route_failures_maps_failing_tests_to_their_owner(self):
        plan = {
            "workers": [
                {
                    "name": "semver",
                    "owns": ["pkg/semver.py"],
                    "tests": ["tests/test_semver.py"],
                },
                {"name": "cli", "owns": ["pkg/cli.py"], "tests": ["tests/test_cli.py"]},
            ]
        }
        out = (
            "FAILED tests/test_cli.py::test_lock - AssertionError\n1 failed, 40 passed"
        )
        self.assertEqual(list(atlas_crew.route_failures(plan, out)), ["cli"])


class WorkerLaunchTests(unittest.TestCase):
    def test_worker_is_lean_and_gets_its_own_session(self):
        argv = atlas_crew.worker_argv("sonnet", "medium", "/s.json", "sid-1", "PROMPT")
        for flag in (
            "--strict-mcp-config",
            "--disable-slash-commands",
            "--no-chrome",
            "--session-id",
        ):
            self.assertIn(flag, argv)
        self.assertEqual(argv[argv.index("--tools") + 1], atlas_crew.WORKER_TOOLS)
        self.assertEqual(argv[argv.index("--session-id") + 1], "sid-1")
        self.assertEqual(argv[-1], "PROMPT")
        resumed = atlas_crew.worker_argv(
            "sonnet", None, "/s.json", "sid-1", "FIX", resume="sid-1"
        )
        self.assertIn("--resume", resumed)
        self.assertNotIn("--session-id", resumed)
        named = atlas_crew.worker_argv("sonnet", None, "/s.json", "sid-1", "P", name="crew-x-a")
        self.assertEqual(named[named.index("--name") + 1], "crew-x-a")

    def test_codex_worker_is_noninteractive_and_resumable(self):
        argv = atlas_crew.worker_argv(
            "gpt-6-sol", "high", "/unused.json", "unused", "PROMPT", harness="codex"
        )
        self.assertEqual(argv[:2], ["codex", "exec"])
        self.assertIn("--json", argv)
        self.assertEqual(argv[argv.index("--sandbox") + 1], "workspace-write")
        self.assertEqual(argv[argv.index("--model") + 1], "gpt-6-sol")
        self.assertIn('model_reasoning_effort="high"', argv)
        self.assertNotIn("--settings", argv)
        self.assertIn("coding-agent sessions", argv[-1])
        self.assertNotIn("Claude sessions", argv[-1])
        resumed = atlas_crew.worker_argv(
            None, None, "/unused.json", "unused", "FIX", resume="thread-1", harness="codex"
        )
        self.assertEqual(resumed[:4], ["codex", "exec", "resume", "thread-1"])

    def test_codex_result_thread_and_usage_are_understood(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "codex.log"
            log.write_text(
                json.dumps({"type": "thread.started", "thread_id": "thread-1"})
                + "\n"
                + json.dumps(
                    {
                        "type": "turn.completed",
                        "usage": {
                            "input_tokens": 30,
                            "cached_input_tokens": 20,
                            "output_tokens": 5,
                        },
                    }
                )
                + "\n"
            )
            self.assertTrue(atlas_crew._result_ok(log))
            self.assertEqual(atlas_crew._codex_thread_id(log), "thread-1")
            usage = atlas_crew.usage_of(log)
        self.assertEqual(usage["total"], 35)
        self.assertEqual(usage["turns"], 1)

    def test_codex_run_records_harness_and_claude_stays_default(self):
        claude = atlas_crew.worker_argv("sonnet", None, "/s.json", "sid-1", "P")
        self.assertEqual(claude[:2], ["claude", "-p"])
        self.assertIn("coding-agent sessions", claude[claude.index("--system-prompt") + 1])

    def test_run_parser_defaults_to_claude_and_accepts_codex(self):
        self.assertEqual(atlas_crew.parser().parse_args(["run", "--plan", "p"]).harness, "claude")
        self.assertEqual(
            atlas_crew.parser().parse_args(["run", "--plan", "p", "--harness", "codex"]).harness,
            "codex",
        )

    def test_worker_env_drops_the_leads_session_identity(self):
        plan = {
            "workers": [{"name": "a", "owns": ["a.py"], "task": "t", "check": "true"}]
        }
        lead_env = {
            "CLAUDE_CODE_SESSION_ID": "lead",
            "CLAUDE_CODE_REMOTE_SESSION_ID": "lead",
            "TMUX": "x",
            "KEEP": "1",
            "PATH": "/usr/bin",
            "HOME": "/home/worker",
            "LANG": "en_US.UTF-8",
            "LC_CTYPE": "UTF-8",
            "TMPDIR": "/tmp/crew",
            "CODEX_HOME": "/codex",
            "CLAUDE_CONFIG_DIR": "/claude",
            "ANTHROPIC_API_KEY": "provider-key",
            "CLAUDE_CODE_OAUTH_TOKEN": "oauth",
            "ATLAS_WORKER_STALE": "lead-only",
        }
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.dict(os.environ, lead_env, clear=True),
        ):
            env = atlas_crew.worker_env(Path(tmp), plan, plan["workers"][0], tmp)
        self.assertNotIn("CLAUDE_CODE_SESSION_ID", env)
        self.assertNotIn("CLAUDE_CODE_REMOTE_SESSION_ID", env)
        self.assertNotIn("TMUX", env)
        self.assertNotIn("ATLAS_WORKER_STALE", env)
        # Claude workers authenticate exactly as the lead does: provider credentials are inherited
        for required in (
            "KEEP",
            "ANTHROPIC_API_KEY",
            "CLAUDE_CODE_OAUTH_TOKEN",
            "HOME",
            "LANG",
            "LC_CTYPE",
            "TMPDIR",
            "CODEX_HOME",
            "CLAUDE_CONFIG_DIR",
        ):
            self.assertEqual(env[required], lead_env[required])
        self.assertEqual(env["ATLAS_IRC_NICK"], "a")
        self.assertEqual(env["ATLAS_WORKER_NAME"], "a")
        self.assertEqual(env["ATLAS_MANDATES"], "off")
        self.assertTrue(env["PATH"].startswith(str(Path(tmp) / "bin")))

    def test_worker_that_lingers_after_its_result_is_reaped_as_success(self):
        # live: a finished worker held open by a stray background shell for 9 minutes
        with tempfile.TemporaryDirectory() as tmp:
            rundir = Path(tmp) / "run"
            (rundir / "prompts").mkdir(parents=True)
            (rundir / "prompts" / "a.md").write_text("P")
            plan = {"workers": [{"name": "a", "owns": ["a.py"], "task": "t", "check": "true"}]}
            (rundir / "run.json").write_text(
                json.dumps({"plan": plan, "root": tmp, "run_id": "crew-t", "settings": "/s.json"})
            )
            fake = Path(tmp) / "bin" / "claude"
            fake.parent.mkdir()
            fake.write_text(
                "#!/bin/sh\necho '{\"type\":\"result\",\"is_error\":false}'\nexec sleep 60\n"
            )
            fake.chmod(0o755)
            args = types.SimpleNamespace(rundir=str(rundir), name="a", round=0, no_hold=True)
            env = {"PATH": f"{fake.parent}{os.pathsep}{os.environ['PATH']}"}
            t0 = time.time()
            with mock.patch.dict(os.environ, env), mock.patch.object(
                atlas_crew, "RESULT_GRACE_S", 0.5
            ), contextlib.redirect_stdout(io.StringIO()):
                atlas_crew.cmd_worker(args)
            self.assertLess(time.time() - t0, 20)
            rec = json.loads((rundir / "exit" / "a.r0.json").read_text())
            self.assertEqual(rec["exit"], 0)
            self.assertIn("terminated", (rundir / "logs" / "a.log").read_text())

    def test_worker_env_turns_off_background_shells(self):
        plan = {"workers": [{"name": "a", "owns": ["a.py"], "task": "t", "check": "true"}]}
        env = atlas_crew.worker_env(Path("/r"), plan, plan["workers"][0], "/root")
        self.assertEqual(env["CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"], "1")

    def test_worker_env_skips_nonessential_traffic(self):
        plan = {"workers": [{"name": "a", "owns": ["a.py"], "task": "t", "check": "true"}]}
        env = atlas_crew.worker_env(Path("/r"), plan, plan["workers"][0], "/root")
        self.assertEqual(env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"], "1")

    def test_usage_of_counts_cumulative_usage_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "w.log"
            ev = {
                "type": "result",
                "total_cost_usd": 0.5,
                "num_turns": 3,
                "modelUsage": {
                    "m": {
                        "inputTokens": 10,
                        "cacheCreationInputTokens": 100,
                        "cacheReadInputTokens": 1000,
                        "outputTokens": 5,
                    }
                },
            }
            log.write_text("noise\n" + json.dumps(ev) + "\n" + json.dumps(ev) + "\n")
            u = atlas_crew.usage_of(log)
        # a repeated result (same cumulative modelUsage) must not double the count
        self.assertEqual(u["total"], 1115)
        self.assertEqual(u["cost_usd"], 0.5)
        self.assertEqual(u["turns"], 6)


class _IrcCase:
    """Helpers to run `irc` subcommands in-process against a temp bus."""

    IRC = str(Path(__file__).resolve().parent / "atlas_irc.py")

    def _env(self, tmp, unit, needs="", nick="ranges"):
        d = _bus(tmp, nicks=("semver", "ranges"))
        env = {
            "ATLAS_IRC_DIR": str(d),
            "ATLAS_IRC_NICK": nick,
            "ATLAS_CREW_ROOT": tmp,
            "ATLAS_CREW_UNIT_CHECK": unit,
            "ATLAS_CREW_NEEDS": needs,
        }
        return d, env

    def _irc(self, env, *argv):
        buf = io.StringIO()
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(buf):
            code = atlas_irc.main(list(argv))
        return code, buf.getvalue()

    def _dones(self, d, nick="ranges"):
        return [r for r in atlas_irc.history(d) if r.get("kind") == "done" and r["from"] == nick]

class VerifiedDoneTests(_IrcCase, unittest.TestCase):
    """A DONE is posted by `irc check` after the unit check passed, never from the worker's word."""

    def test_check_with_failing_unit_check_posts_no_done_even_when_piped(self):
        import subprocess

        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._env(tmp, "echo boom-output; exit 1")
            full = {**os.environ, **env}
            res = subprocess.run(
                f"{sys.executable} {self.IRC} check | tail -15 && echo piped-ok",
                shell=True, env=full, capture_output=True, text=True, cwd=tmp,
            )
            self.assertIn("boom-output", res.stdout)
            self.assertEqual(self._dones(d), [])
            code, out = self._irc(env, "check")
            self.assertEqual(code, 1)
            self.assertIn("boom-output", out)
            self.assertEqual(self._dones(d), [])

    def test_check_with_passing_unit_check_posts_done_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._env(tmp, "echo all-green")
            for _ in range(2):
                code, out = self._irc(env, "check")
                self.assertEqual(code, 0)
                self.assertIn("all-green", out)
            self.assertEqual(len(self._dones(d)), 1)

    def test_check_waits_for_needs_with_need_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._env(tmp, "true", needs="semver")
            code, out = self._irc(env, "check", "--timeout", "0.3")
            self.assertEqual(code, 3)
            self.assertEqual(self._dones(d), [])
            atlas_irc.post(d, "semver", "#t", "GAVE UP semver: x", kind="failed")
            self.assertEqual(self._irc(env, "check", "--timeout", "2")[0], 4)
            _, env2 = self._env(tmp, "true", needs="nobody")
            self.assertEqual(self._irc({**env, "ATLAS_CREW_NEEDS": "nobody"}, "check")[0], 2)

    def test_check_runs_unit_check_only_after_needs_are_done(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._env(tmp, "echo ran > ran.txt", needs="semver")
            atlas_irc.post(d, "semver", "#t", "DONE semver", kind="done")
            self.assertEqual(self._irc(env, "check", "--timeout", "2")[0], 0)
            self.assertTrue((Path(tmp) / "ran.txt").exists())  # the shell ran in ATLAS_CREW_ROOT

    def test_manual_done_refuses_while_the_unit_check_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._env(tmp, "echo red-tests; exit 1")
            code, out = self._irc(env, "done")
            self.assertEqual(code, 1)
            self.assertIn("red-tests", out)
            self.assertEqual(self._dones(d), [])
            _, env_ok = self._env(tmp, "true")
            self.assertEqual(self._irc(env_ok, "done")[0], 0)
            self.assertEqual(len(self._dones(d)), 1)

    def test_a_passing_check_after_a_failed_one_posts_a_fresh_done(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._env(tmp, "test -f ok.flag")
            atlas_irc.post(d, "ranges", "#t", "DONE ranges: check passes", kind="done")  # the stale, false DONE
            self.assertEqual(self._irc(env, "check")[0], 1)
            self.assertFalse(atlas_irc.has_done(d, "ranges"))
            peer_env = {**env, "ATLAS_IRC_NICK": "semver"}
            self.assertEqual(self._irc(peer_env, "need", "--done", "ranges", "--timeout", "0.3")[0], 3)
            (Path(tmp) / "ok.flag").write_text("")
            self.assertEqual(self._irc(env, "check")[0], 0)
            self.assertEqual(len(self._dones(d)), 2)
            self.assertTrue(atlas_irc.has_done(d, "ranges"))
            code, out = self._irc(peer_env, "need", "--done", "ranges", "--timeout", "2")
            self.assertEqual(code, 0)
            self.assertIn("<ranges> DONE ranges", out)

    def test_a_refused_done_also_invalidates_an_earlier_done(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._env(tmp, "exit 1")
            atlas_irc.post(d, "ranges", "#t", "DONE ranges: check passes", kind="done")
            self.assertEqual(self._irc(env, "done")[0], 1)
            self.assertFalse(atlas_irc.has_done(d, "ranges"))

    def test_a_failed_check_is_not_broadcast_to_peers(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._env(tmp, "exit 1")
            self._irc(env, "check")
            self.assertEqual(atlas_irc.drain(d, "semver"), [])


class DoneCurrentTests(_IrcCase, unittest.TestCase):
    """done_current: a verified DONE is still current while the owned files hash the same."""

    def _setup(self, tmp, unit="true", check=None):
        d, env = self._env(tmp, unit)
        (Path(tmp) / "pkg").mkdir()
        (Path(tmp) / "pkg" / "ranges.py").write_text("x = 1\n")
        env["ATLAS_CREW_OWNS"] = json.dumps(["pkg/ranges.py"])
        env["ATLAS_CREW_CHECK"] = check if check is not None else f"{sys.executable} {self.IRC} check"
        env["ATLAS_CREW_MAX_BLOCKS"] = "2"
        return d, env

    def _cur(self, d, env):
        with mock.patch.dict(os.environ, env):
            return atlas_irc.done_current(d, "ranges")

    def test_current_after_check_posts_done_with_digest_then_false_after_an_owned_file_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._setup(tmp)
            self.assertFalse(self._cur(d, env))
            self.assertEqual(self._irc(env, "check")[0], 0)
            self.assertTrue(self._dones(d)[0]["digest"])
            self.assertTrue(self._cur(d, env))
            (Path(tmp) / "pkg" / "ranges.py").write_text("x = 2\n")
            self.assertFalse(self._cur(d, env))
            (Path(tmp) / "pkg" / "ranges.py").write_text("x = 1\n")
            self.assertTrue(self._cur(d, env))
            (Path(tmp) / "pkg" / "ranges.py").unlink()
            self.assertFalse(self._cur(d, env))

    def test_done_without_a_digest_is_not_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._setup(tmp)
            atlas_irc.post(d, "ranges", "#t", "DONE ranges: check passes", kind="done")
            self.assertTrue(atlas_irc.has_done(d, "ranges"))
            self.assertFalse(self._cur(d, env))

    def test_a_later_unverified_record_voids_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._setup(tmp)
            self.assertEqual(self._irc(env, "check")[0], 0)
            atlas_irc.post(d, "ranges", "ranges", "unverified ranges: x", kind="unverified")
            self.assertFalse(self._cur(d, env))

    def test_explicit_root_and_owns_override_the_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._setup(tmp)
            self.assertEqual(self._irc(env, "check")[0], 0)
            self.assertTrue(atlas_irc.done_current(d, "ranges", root=tmp, owns=["pkg/ranges.py"]))
            self.assertFalse(atlas_irc.done_current(d, "ranges", root=tmp, owns=["pkg/other.py"]))

    def _counting(self, tmp):
        cnt = Path(tmp) / "runs.txt"
        return f"echo x >> {cnt}", cnt

    def _runs(self, cnt):
        return len(cnt.read_text().split()) if cnt.exists() else 0

    def test_early_exit_skips_the_check_when_current_and_reruns_it_when_not(self):
        with tempfile.TemporaryDirectory() as tmp:
            unit, cnt = self._counting(tmp)
            d, env = self._setup(tmp, unit=unit, check=unit)
            self.assertEqual(self._irc(env, "check")[0], 0)
            self.assertEqual(self._runs(cnt), 1)
            hook = HookTests()
            out = hook._run(env, crew_worker.post_tool_use, {"tool_name": "Bash"})
            self.assertIs(out["continue"], False)
            self.assertEqual(self._runs(cnt), 1)  # not re-run
            self.assertIs(json.loads((d / "stop" / "ranges.json").read_text())["passed"], True)
            (Path(tmp) / "pkg" / "ranges.py").write_text("x = 2\n")
            out = hook._run(env, crew_worker.post_tool_use, {"tool_name": "Bash"})
            self.assertIs(out["continue"], False)
            self.assertEqual(self._runs(cnt), 2)  # stale digest: old path re-ran it

    def test_stop_allows_without_running_the_check_when_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            unit, cnt = self._counting(tmp)
            d, env = self._setup(tmp, unit=unit, check=unit)
            self.assertEqual(self._irc(env, "check")[0], 0)
            hook = HookTests()
            before = len(atlas_irc.history(d))
            self.assertIsNone(hook._run(env, crew_worker.stop, {}))
            self.assertEqual(self._runs(cnt), 1)
            self.assertEqual(len(atlas_irc.history(d)), before)
            self.assertIs(json.loads((d / "stop" / "ranges.json").read_text())["passed"], True)

    def test_stop_blocks_on_a_failing_check_when_not_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._setup(tmp, check="echo boom; exit 1")
            atlas_irc.post(d, "ranges", "#t", "DONE ranges: check passes", kind="done", extra={"digest": "stale"})
            out = HookTests()._run(env, crew_worker.stop, {})
            self.assertEqual(out["decision"], "block")
            self.assertIn("boom", out["reason"])


class DocstringRestoreTests(_IrcCase, unittest.TestCase):
    """`irc check` puts back the stub docstrings a worker's rewrite dropped, deterministically."""

    STUB = (
        '"""Module doc."""\n\n\nclass A:\n    """Class doc\n\n    more text\n    """\n\n'
        '    def m(self):\n        """Method doc."""\n        raise NotImplementedError\n\n\n'
        'def f(x):\n    """Func doc."""\n    raise NotImplementedError\n\n\n'
        'def g(x):\n    """Mine."""\n    raise NotImplementedError\n'
    )

    def _setup(self, tmp, work, unit="true"):
        d, env = self._env(tmp, unit)
        stub = Path(tmp) / "stubs" / "pkg" / "m.py"
        stub.parent.mkdir(parents=True)
        stub.write_text(self.STUB)
        (Path(tmp) / "pkg").mkdir()
        (Path(tmp) / "pkg" / "m.py").write_text(work)
        env["ATLAS_CREW_OWNS"] = json.dumps(["pkg/m.py"])
        env["ATLAS_CREW_STUBS"] = json.dumps({"pkg/m.py": str(stub)})
        return d, env

    def test_restores_module_class_function_and_method_docstrings(self):
        import ast

        work = "import os\n\n\nclass A:\n    def m(self):\n        return 1\n\n\ndef f(x):\n    return x\n"
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._setup(tmp, work)
            code, out = self._irc(env, "check")
            got = (Path(tmp) / "pkg" / "m.py").read_text()
            t = ast.parse(got)
            self.assertEqual(code, 0)
            self.assertIn("restored 4 docstrings in pkg/m.py", out)
            self.assertEqual(ast.get_docstring(t, clean=False), "Module doc.")
            cls = t.body[2]
            assert isinstance(cls, ast.ClassDef)
            self.assertEqual(ast.get_docstring(cls, clean=False), "Class doc\n\n    more text\n    ")
            meth = cls.body[1]
            assert isinstance(meth, ast.FunctionDef)
            self.assertEqual(ast.get_docstring(meth, clean=False), "Method doc.")
            fn = t.body[3]
            assert isinstance(fn, ast.FunctionDef)
            self.assertEqual(ast.get_docstring(fn, clean=False), "Func doc.")
            self.assertIn("return x", got)
            self.assertEqual(len(self._dones(d)), 1)
            self.assertNotIn("restored", self._irc(env, "check")[1])  # idempotent

    def test_worker_docstring_and_worker_only_defs_are_left_alone(self):
        work = '"""Worker module."""\n\n\ndef f(x):\n    """Worker f."""\n    return x\n\n\ndef extra():\n    return 2\n'
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._setup(tmp, work)
            code, out = self._irc(env, "check")
            self.assertEqual(code, 0)
            self.assertNotIn("restored", out)
            self.assertEqual((Path(tmp) / "pkg" / "m.py").read_text(), work)

    def test_a_def_only_in_the_worker_file_gets_no_docstring(self):
        work = "def f(x):\n    return x\n\n\ndef extra():\n    return 2\n"
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._setup(tmp, work)
            self._irc(env, "check")
            got = (Path(tmp) / "pkg" / "m.py").read_text()
            self.assertIn("def extra():\n    return 2\n", got)
            self.assertIn('"""Func doc."""', got)

    def test_an_edit_that_would_not_parse_leaves_the_file_unchanged(self):
        work = "def f(x):\n    return x\n"
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._setup(tmp, work)
            stub = Path(env["ATLAS_CREW_STUBS"].split('"')[3])
            with mock.patch.object(atlas_irc.ast, "parse", side_effect=[atlas_irc.ast.parse(self.STUB), atlas_irc.ast.parse(work), SyntaxError("x")]):
                new, n = atlas_irc.restore_docstrings(self.STUB, work)
            self.assertEqual((new, n), (work, 0))
            self.assertEqual(stub.read_text(), self.STUB)

    def test_pass_keeps_docstrings_with_exactly_one_unit_check_run(self):
        work = "def f(x):\n    return x\n"
        with tempfile.TemporaryDirectory() as tmp:
            counter = Path(tmp) / "runs.txt"
            d, env = self._setup(tmp, work, unit=f"echo x >> {counter}")
            code, out = self._irc(env, "check")
            self.assertEqual(code, 0)
            self.assertEqual(counter.read_text().count("x"), 1)
            self.assertIn("restored 2 docstrings in pkg/m.py", out)
            self.assertIn('"""Func doc."""', (Path(tmp) / "pkg" / "m.py").read_text())
            self.assertEqual(len(self._dones(d)), 1)

    def test_done_runs_the_unit_check_once_with_docstrings(self):
        work = "def f(x):\n    return x\n"
        with tempfile.TemporaryDirectory() as tmp:
            counter = Path(tmp) / "runs.txt"
            d, env = self._setup(tmp, work, unit=f"echo x >> {counter}")
            code, out = self._irc(env, "done")
            self.assertEqual(code, 0)
            self.assertEqual(counter.read_text().count("x"), 1)
            self.assertIn('"""Func doc."""', (Path(tmp) / "pkg" / "m.py").read_text())

    def test_failure_restores_the_pre_restore_bytes_exactly(self):
        work = b"def f(x):\r\n    return x\r\n"
        with tempfile.TemporaryDirectory() as tmp:
            # the unit check sees the docstring (it fails because of it) and the failure is final
            d, env = self._setup(tmp, "", unit="! grep -q Func pkg/m.py")
            target = Path(tmp) / "pkg" / "m.py"
            target.write_bytes(work)
            code, out = self._irc(env, "check")
            self.assertEqual(code, 1)
            self.assertEqual(target.read_bytes(), work)
            self.assertIn("docstrings were restored for this run and have been removed again", out)
            self.assertEqual(len(self._dones(d)), 0)
            self.assertTrue([r for r in atlas_irc.history(d) if r.get("kind") == "unverified"])

    def test_failure_without_inserted_docstrings_prints_no_restore_line(self):
        work = '"""Worker module."""\n\n\ndef f(x):\n    """Worker f."""\n    return x\n\n\ndef g(x):\n    """Worker g."""\n    return x\n'
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._setup(tmp, work, unit="false")
            code, out = self._irc(env, "check")
            self.assertEqual(code, 1)
            self.assertNotIn("removed again", out)

    def test_a_restore_result_that_does_not_parse_is_skipped(self):
        work = "def f(x):\n    return x\n"
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._setup(tmp, work)
            with mock.patch.object(atlas_irc, "restore_docstrings", return_value=("def f(:\n", 2)):
                code, out = self._irc(env, "check")
            self.assertEqual(code, 0)
            self.assertNotIn("restored", out)
            self.assertEqual((Path(tmp) / "pkg" / "m.py").read_text(), work)

    def test_worker_env_exposes_the_saved_stubs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "proj"
            (root / "pkg").mkdir(parents=True)
            (root / "pkg" / "a.py").write_text('"""A."""\n')
            plan = {"workers": [{"name": "a", "owns": ["pkg/a.py"]}]}
            rd = Path(tmp) / "run"
            atlas_crew.save_stubs(rd, plan, str(root))
            env = atlas_crew.worker_env(rd, plan, plan["workers"][0], str(root))
            self.assertEqual(json.loads(env["ATLAS_CREW_STUBS"]), {"pkg/a.py": str(rd / "stubs" / "pkg" / "a.py")})
            self.assertEqual((rd / "stubs" / "pkg" / "a.py").read_text(), '"""A."""\n')


class SleepDenyTests(unittest.TestCase):
    def _denied(self, cmd) -> Any:
        env = {
            "ATLAS_CREW_OWNS": json.dumps(["pkg/ranges.py"]),
            "ATLAS_CREW_OWNERS": json.dumps({"pkg/ranges.py": "ranges"}),
        }
        buf = io.StringIO()
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(buf):
            crew_worker.pre_tool_use({"tool_name": "Bash", "tool_input": {"command": cmd}})
        out = json.loads(buf.getvalue()) if buf.getvalue() else None
        return out["hookSpecificOutput"]["permissionDecisionReason"] if out else None

    def test_sleep_of_three_seconds_or_more_is_denied_with_a_pointer_to_irc_wait(self):
        for cmd in ("sleep 45", "x; sleep 10s; y", "sleep 45; python3 -m pytest -q", "a && sleep 3 && b", "sleep 2.5m"):
            reason = self._denied(cmd)
            self.assertIsNotNone(reason, cmd)
            self.assertIn("irc wait", reason)
            self.assertIn("irc check", reason)

    def test_short_sleeps_and_lookalike_words_pass(self):
        for cmd in ("sleep 1", "sleep 2", "echo sleepy", "sleep", "sleep 0.5", "python3 -c 'import time'"):
            self.assertIsNone(self._denied(cmd), cmd)

class LaunchOrderTests(unittest.TestCase):
    def _plan(self, tmp):
        root = Path(tmp)
        sizes = {"big": 20000, "base": 2000, "mid": 2000, "tiny": 1}  # spec chars per worker
        (root / "SPEC.md").write_text("".join(f"## {n}\n{'x' * c}\n\n" for n, c in sizes.items()))
        w = lambda n, needs=(): {  # noqa: E731
            "name": n, "owns": [f"{n}.py"], "task": "t", "needs": list(needs), "context": [f"SPEC.md#{n}"]
        }
        return {"workers": [w("tiny"), w("mid", ["base"]), w("base"), w("big")]}

    def test_critical_worker_ranks_first_and_slack_rich_worker_gets_higher_nice(self):
        with tempfile.TemporaryDirectory() as tmp:
            order = atlas_crew.launch_order(self._plan(tmp), tmp, ncpu=1)
        names = [x["name"] for x in order]
        self.assertEqual(names[0], "big")  # 80 s of generation: the critical path
        self.assertEqual(order[0]["nice"], 0)
        self.assertEqual(names.index("base") < names.index("tiny"), True)  # base gates mid
        self.assertEqual([x["nice"] for x in order], [0, 4, 8, 12])
        self.assertLess(order[0]["slack"], order[-1]["slack"])
        self.assertEqual(names[-1], "tiny")

    def test_ncpu_sets_how_many_workers_run_at_nice_zero_and_nice_is_capped(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = self._plan(tmp)
            two = atlas_crew.launch_order(plan, tmp, ncpu=2)
            many = atlas_crew.launch_order(
                {"workers": [{"name": f"w{i}", "owns": ["tiny.py"], "task": "t"} for i in range(40)]}, tmp, ncpu=1
            )
        self.assertEqual([x["nice"] for x in two], [0, 0, 4, 4])
        self.assertEqual(max(x["nice"] for x in many), 19)

    def test_context_sections_add_weight_and_missing_needs_are_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "SPEC.md").write_text("# T\n\n## a\n" + "y" * 5000 + "\n\n## b\nshort\n")
            plan = {
                "workers": [
                    {"name": "a", "owns": ["a.py"], "task": "t", "context": ["SPEC.md#a"], "needs": ["ghost"]},
                    {"name": "b", "owns": ["b.py"], "task": "t", "context": ["SPEC.md#b"]},
                ]
            }
            order = atlas_crew.launch_order(plan, tmp, ncpu=4)
        self.assertEqual([x["name"] for x in order], ["a", "b"])


class StaggerTests(unittest.TestCase):
    def _spec(self, tmp, sizes):
        (Path(tmp) / "SPEC.md").write_text("".join(f"## {n}\n{'x' * c}\n\n" for n, c in sizes.items()))

    def _w(self, n, needs=(), **kw):
        return {"name": n, "owns": [f"{n}.py"], "task": "t", "needs": list(needs), "context": [f"SPEC.md#{n}"], **kw}

    def test_weight_ignores_owned_file_chars(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a.py").write_text("x" * 9000)
            self._spec(tmp, {"a": 100})
            w = self._w("a")
            self.assertLess(atlas_crew._weight(w, tmp), 200)
            self.assertEqual(atlas_crew._weight({"name": "b", "owns": ["a.py"]}, tmp), 0)

    def test_weight_treats_an_overlong_single_line_entry_as_literal_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(atlas_crew._weight({"name": "a", "context": ["x" * 400 + "#head"]}, tmp), 0)

    def test_gen_rate_is_400(self):
        self.assertEqual(atlas_crew.GEN_CHARS_PER_S, 400)

    def test_no_needs_means_no_delay_and_far_later_deps_delay_is_capped(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._spec(tmp, {"slow": 20000, "dep": 400, "free": 400})  # slow: ~50 s; dep waits ~50 s
            plan = {"workers": [self._w("slow"), self._w("dep", ["slow"]), self._w("free")]}
            order = {x["name"]: x for x in atlas_crew.launch_order(plan, tmp, ncpu=4)}
        self.assertEqual(order["slow"]["delay"], 0)
        self.assertEqual(order["free"]["delay"], 0)
        self.assertEqual(order["dep"]["delay"], atlas_crew.STAGGER_CAP_S)

    def test_small_wait_gets_a_partial_delay_and_short_wait_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            # dep gen = 1 s; a: 4000 chars -> 10 s, fin 11.5 -> dep_wait 10.5 -> delay 3.0; b: 1200 -> 3 s -> none
            self._spec(tmp, {"a": 4000, "b": 1200, "d1": 400, "d2": 400})
            plan = {"workers": [self._w("a"), self._w("b"), self._w("d1", ["a"]), self._w("d2", ["b"])]}
            order = {x["name"]: x for x in atlas_crew.launch_order(plan, tmp, ncpu=4)}
        self.assertAlmostEqual(order["d1"]["delay"], 3.0, delta=0.1)
        self.assertEqual(order["d2"]["delay"], 0)

    def test_stagger_off_zeroes_every_delay(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._spec(tmp, {"slow": 20000, "dep": 400})
            plan = {"workers": [self._w("slow"), self._w("dep", ["slow"])]}
            with mock.patch.dict(os.environ, {"ATLAS_CREW_STAGGER": "off"}):
                order = atlas_crew.launch_order(plan, tmp, ncpu=4)
        self.assertEqual([x["delay"] for x in order], [0, 0])

    def test_worker_env_exports_closure_and_peer_owns_for_a_chain(self):
        plan = {
            "workers": [
                {"name": "a", "owns": ["a.py"], "task": "t"},
                {"name": "b", "owns": ["b.py", "b2.py"], "task": "t", "needs": ["a"]},
                {"name": "c", "owns": ["c.py"], "task": "t", "needs": ["b", "c"]},  # self-need ignored
            ]
        }
        a_env = atlas_crew.worker_env(Path("/r"), plan, plan["workers"][0], "/root")
        c_env = atlas_crew.worker_env(Path("/r"), plan, plan["workers"][2], "/root")
        self.assertEqual(a_env["ATLAS_CREW_NEEDS_ALL"], "")
        self.assertEqual(c_env["ATLAS_CREW_NEEDS_ALL"].split(), ["b", "a"])
        self.assertEqual(json.loads(c_env["ATLAS_CREW_PEER_OWNS"]), {"b": ["b.py", "b2.py"], "a": ["a.py"]})
        self.assertEqual(c_env["ATLAS_CREW_STUB_DIR"], str(Path("/r") / "stubs"))

    def test_worker_env_closure_survives_a_cycle(self):
        plan = {
            "workers": [
                {"name": "a", "owns": ["a.py"], "task": "t", "needs": ["b"]},
                {"name": "b", "owns": ["b.py"], "task": "t", "needs": ["a"]},
            ]
        }
        env = atlas_crew.worker_env(Path("/r"), plan, plan["workers"][0], "/root")
        self.assertEqual(env["ATLAS_CREW_NEEDS_ALL"], "b")

    def test_cmd_worker_sleeps_the_delay_on_round_zero_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            rundir = Path(tmp) / "run"
            (rundir / "prompts").mkdir(parents=True)
            (rundir / "prompts" / "a.md").write_text("P")
            (rundir / "prompts" / "a.fix1.md").write_text("F")
            (rundir / "sid").mkdir()
            (rundir / "sid" / "a").write_text("sid-1")
            plan = {"workers": [{"name": "a", "owns": ["a.py"], "task": "t", "check": "true"}]}
            (rundir / "run.json").write_text(
                json.dumps({"plan": plan, "root": tmp, "run_id": "crew-t", "settings": "/s.json"})
            )
            fake = Path(tmp) / "bin" / "claude"
            fake.parent.mkdir()
            fake.write_text("#!/bin/sh\necho '{\"type\":\"result\",\"is_error\":false}'\n")
            fake.chmod(0o755)
            env = {"PATH": f"{fake.parent}{os.pathsep}{os.environ['PATH']}"}
            for rnd, expect in ((0, [mock.call(2.5)]), (1, [])):
                args = types.SimpleNamespace(rundir=str(rundir), name="a", round=rnd, no_hold=True, delay=2.5)
                with (
                    mock.patch.dict(os.environ, env),
                    mock.patch.object(atlas_crew.time, "sleep") as sleep,
                    contextlib.redirect_stdout(io.StringIO()),
                ):
                    atlas_crew.cmd_worker(args)
                self.assertEqual([c for c in sleep.call_args_list if c.args == (2.5,)], expect)


class V16Tests(unittest.TestCase):
    def _plan(self, tmp, **kw):
        root = Path(tmp)
        (root / "tests").mkdir(exist_ok=True)
        (root / "tests/test_a.py").write_text("".join(f"def test_{i}():\n    assert {i} == {i}\n" for i in range(2000)))
        w = {"name": "a", "owns": ["a.py"], "task": "do a", "tests": ["tests/test_a.py"], "check": "true", **kw}
        return {"goal": "g", "workers": [w]}

    def test_delay_is_dep_wait_minus_own_spec_generation(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "SPEC.md").write_text("## dep\n" + "x" * 16000 + "\n\n## cli\n" + "x" * 400 + "\n")
            iface = "# dep owns dep.py\n" + "def f(): ...\n" * 2000  # interface text does not count toward own gen
            cli = {"name": "cli", "owns": ["cli.py"], "task": "t", "needs": ["dep"], "context": ["SPEC.md#cli", iface]}
            dep = {"name": "dep", "owns": ["dep.py"], "task": "t", "context": ["SPEC.md#dep"]}
            plain = dict(cli, context=["SPEC.md#cli"])
            a = {x["name"]: x for x in atlas_crew.launch_order({"workers": [dep, cli]}, tmp, ncpu=4)}
            b = {x["name"]: x for x in atlas_crew.launch_order({"workers": [dep, plain]}, tmp, ncpu=4)}
        self.assertGreater(a["cli"]["delay"], 0)
        self.assertEqual(a["cli"]["delay"], b["cli"]["delay"])

    def test_docstring_trim_line_default_and_toggle(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = self._plan(tmp)
            on = atlas_crew.worker_prompt(plan, plan["workers"][0], "crew-x", tmp)
            with mock.patch.dict(os.environ, {"ATLAS_CREW_SKIP_DOCSTRINGS": "off"}):
                off = atlas_crew.worker_prompt(plan, plan["workers"][0], "crew-x", tmp)
        self.assertIn("Omit the docstrings", on)
        self.assertIn("`irc check` restores them", on)
        self.assertNotIn("Omit the docstrings", off)

    def test_worker_model_env_overrides_and_invalid_is_ignored(self):
        w, meta = {"model": "plan-m"}, {"model": "meta-m"}
        self.assertEqual(atlas_crew.worker_model(w, meta), "plan-m")
        self.assertEqual(atlas_crew.worker_model({}, meta), "meta-m")
        with mock.patch.dict(os.environ, {"ATLAS_CREW_WORKER_MODEL": "claude-haiku-4.5"}):
            self.assertEqual(atlas_crew.worker_model(w, meta), "claude-haiku-4.5")
        for bad in ("a b", "x;rm", "  "):
            with mock.patch.dict(os.environ, {"ATLAS_CREW_WORKER_MODEL": bad}):
                self.assertEqual(atlas_crew.worker_model(w, meta), "plan-m")

    def test_worker_effort_env_overrides_plan_and_default_is_unchanged(self):
        w, meta = {"effort": "low"}, {"effort": "high"}
        self.assertEqual(atlas_crew.worker_effort(w, meta), "low")
        self.assertEqual(atlas_crew.worker_effort({}, meta), "high")
        with mock.patch.dict(os.environ, {"ATLAS_CREW_WORKER_EFFORT": "Medium"}):
            self.assertEqual(atlas_crew.worker_effort(w, meta), "medium")
        with mock.patch.dict(os.environ, {"ATLAS_CREW_WORKER_EFFORT": "bogus"}):
            self.assertEqual(atlas_crew.worker_effort(w, meta), "low")

    def _role_flags(self, w, meta=None):
        """The --model/--effort pair a claude worker command carries for this worker entry and plan meta."""
        meta = meta or {}
        argv = atlas_crew.worker_argv(
            atlas_crew.worker_model(w, meta), atlas_crew.worker_effort(w, meta), "/s.json", "sid-1", "P"
        )
        pick = lambda flag: argv[argv.index(flag) + 1] if flag in argv else None  # noqa: E731
        return pick("--model"), pick("--effort")

    def test_role_default_tier_applies_when_env_worker_and_plan_name_none(self):
        with mock.patch.dict(os.environ, {}):
            os.environ.pop("ATLAS_CREW_WORKER_MODEL", None)
            os.environ.pop("ATLAS_CREW_WORKER_EFFORT", None)
            self.assertEqual(self._role_flags({"role": "implementer"}), ("sonnet", "medium"))
            self.assertEqual(self._role_flags({}), ("sonnet", "medium"))  # no role is an implementer
            self.assertEqual(self._role_flags({"role": "explorer"}), ("haiku", "low"))

    def test_role_default_yields_to_worker_entry_and_plan_meta_per_field(self):
        with mock.patch.dict(os.environ, {}):
            os.environ.pop("ATLAS_CREW_WORKER_MODEL", None)
            os.environ.pop("ATLAS_CREW_WORKER_EFFORT", None)
            self.assertEqual(self._role_flags({"role": "explorer"}, {"model": "opus", "effort": "high"}), ("opus", "high"))
            self.assertEqual(
                self._role_flags({"role": "explorer", "model": "w-m", "effort": "medium"}, {"model": "opus"}),
                ("w-m", "medium"),
            )
            # a plan that names only the model keeps the role's effort
            self.assertEqual(self._role_flags({"role": "explorer"}, {"model": "opus"}), ("opus", "low"))

    def test_unknown_role_adds_no_model_or_effort_flag(self):
        with mock.patch.dict(os.environ, {}):
            os.environ.pop("ATLAS_CREW_WORKER_MODEL", None)
            os.environ.pop("ATLAS_CREW_WORKER_EFFORT", None)
            self.assertEqual(self._role_flags({"role": "no-such-role"}), (None, None))

    def test_run_level_model_does_not_take_a_role_default(self):
        # cmd_run resolves the run-wide --model with no worker; a role default there would override every role
        with mock.patch.dict(os.environ, {}):
            os.environ.pop("ATLAS_CREW_WORKER_MODEL", None)
            self.assertIsNone(atlas_crew.worker_model({}, {"model": None}, role_default=False))

    def test_docstring_restore_covers_function_class_and_method(self):
        stub = 'def f():\n    """F."""\n\nclass C:\n    """C."""\n    def m(self):\n        """M."""\n'
        work = "def f():\n    return 1\n\nclass C:\n    def m(self):\n        return 2\n"
        out, n = atlas_irc.restore_docstrings(stub, work)
        self.assertEqual(n, 3)
        for d in ('"""F."""', '"""C."""', '"""M."""'):
            self.assertIn(d, out)


class StagedWriteTests(_IrcCase, unittest.TestCase):
    def _stage(self, tmp):
        root, stage = Path(tmp) / "root", Path(tmp) / "stage"
        root.mkdir()
        stage.mkdir()
        return root, stage

    def test_install_staged_copies_newer_changed_files_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, stage = self._stage(tmp)
            (root / "pkg").mkdir()
            (stage / "pkg").mkdir()
            (root / "pkg/new.py").write_text("stub")
            (stage / "pkg/new.py").write_text("real")
            (root / "pkg/old.py").write_text("mine")
            (stage / "pkg/old.py").write_text("older staged")
            os.utime(stage / "pkg/old.py", ns=(1, 1))  # staged copy older than the real file
            (root / "pkg/same.py").write_text("same")
            (stage / "pkg/same.py").write_text("same")
            (stage / "pkg/created.py").write_text("brand new")  # no real file yet
            os.utime(root / "pkg/new.py", ns=(1, 1))
            got = atlas_irc.install_staged(stage, root, ["pkg/new.py", "pkg/old.py", "pkg/same.py", "pkg/created.py", "pkg/none.py"])
            self.assertEqual(sorted(got), ["pkg/created.py", "pkg/new.py"])
            self.assertEqual((root / "pkg/new.py").read_text(), "real")
            self.assertEqual((root / "pkg/old.py").read_text(), "mine")
            self.assertEqual((root / "pkg/created.py").read_text(), "brand new")
            self.assertFalse((root / "pkg/none.py").exists())

    def test_check_installs_the_staged_file_before_the_unit_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, stage = self._stage(tmp)
            (root / "m.py").write_text("stub")
            (stage / "m.py").write_text("ok")
            os.utime(root / "m.py", ns=(1, 1))
            d, env = self._env(str(root), "grep -q ok m.py")
            env.update(ATLAS_CREW_STAGE=str(stage), ATLAS_CREW_OWNS=json.dumps(["m.py"]))
            code, out = self._irc(env, "--dir", str(d), "check")
            self.assertEqual(code, 0, out)
            self.assertIn("installed m.py from staged copy", out)
            self.assertEqual(len(self._dones(d)), 1)

    def test_check_without_a_stage_dir_is_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, env = self._env(tmp, "true")
            code, out = self._irc(env, "--dir", str(d), "check")
            self.assertEqual(code, 0)
            self.assertNotIn("installed", out)

    def test_hook_allows_write_in_own_stage_dir_and_denies_a_peers(self):
        with tempfile.TemporaryDirectory() as tmp:
            own = Path(tmp) / ".atlas/tmp/run1/ranges"
            peer = Path(tmp) / ".atlas/tmp/run1/semver"
            h = HookTests()
            d, env = h._env(tmp, ATLAS_CREW_STAGE=str(own))
            ok = h._run(env, crew_worker.pre_tool_use, {"tool_name": "Write", "tool_input": {"file_path": str(own / "pkg/ranges.py")}})
            self.assertIsNone(ok)
            rel = h._run(env, crew_worker.pre_tool_use, {"tool_name": "Edit", "tool_input": {"file_path": ".atlas/tmp/run1/ranges/pkg/ranges.py"}})
            self.assertIsNone(rel)
            bad = h._run(env, crew_worker.pre_tool_use, {"tool_name": "Write", "tool_input": {"file_path": str(peer / "pkg/semver.py")}})
            self.assertEqual(bad["hookSpecificOutput"]["permissionDecision"], "deny")
            sneaky = h._run(env, crew_worker.pre_tool_use, {"tool_name": "Write", "tool_input": {"file_path": str(own) + "-x/f.py"}})
            self.assertEqual(sneaky["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_worker_prompt_lists_staged_paths_and_gives_no_heredoc_instruction(self):
        plan = {"goal": "g", "workers": [{"name": "a", "owns": ["pkg/a.py"], "task": "do a", "check": "true"}]}
        with tempfile.TemporaryDirectory() as tmp:
            text = atlas_crew.worker_prompt(plan, plan["workers"][0], "crew-x", tmp)
            env = atlas_crew.worker_env(Path(tmp) / "rd" / "crew-x", plan, plan["workers"][0], tmp)
        self.assertIn("- pkg/a.py (write it to .atlas/tmp/crew-x/a/pkg/a.py)", text)
        self.assertEqual(env["ATLAS_CREW_STAGE"], str(Path(tmp) / ".atlas/tmp/crew-x/a"))
        self.assertEqual(atlas_crew.WORKER_TOOLS, "Bash,Edit,Write")
        prompt = (atlas_crew.BASE_PROMPT + atlas_crew.PROTOCOL).lower()
        self.assertIn("write tool", prompt)
        self.assertNotIn("with a heredoc", prompt)
        self.assertNotIn("prefer bash heredocs", prompt)
        self.assertIn("never write files with shell heredocs", " ".join(prompt.split()))


class SupervisorOverlapTests(unittest.TestCase):
    def _run(self, tmp, exit_late, touch_on_exit=False):
        rundir = Path(tmp) / ".atlas/.run/crew/crew-t"
        (rundir / "exit").mkdir(parents=True)
        d = atlas_irc.init_bus(rundir / "irc", "#crew-t", ["a", "b"], lead="lead")
        plan = {
            "check": f"echo x >> {tmp}/checks.txt",
            "workers": [
                {"name": "a", "owns": ["a.py"], "task": "t"},
                {"name": "b", "owns": ["b.py"], "task": "t"},
            ],
        }
        Path(tmp, "a.py").write_text("a")
        Path(tmp, "b.py").write_text("b")
        meta = {"run_id": "crew-t", "root": tmp, "plan": plan, "tmux": False, "started": time.time(), "fix_rounds": 0, "timeout": 60}
        (rundir / "run.json").write_text(json.dumps(meta))
        (Path(tmp) / ".atlas/tmp/crew-t/a").mkdir(parents=True)
        for n in ("a", "b"):
            atlas_irc.post(d, n, "#crew-t", f"DONE {n}: ok", kind="done")
        (rundir / "exit/a.r0.json").write_text(json.dumps({"exit": 0, "wall_s": 1}))

        def late_exit():
            time.sleep(1.5)
            if touch_on_exit:
                Path(tmp, "b.py").write_text("b changed")
            (rundir / "exit/b.r0.json").write_text(json.dumps({"exit": 0, "wall_s": 2}))

        t = threading.Thread(target=late_exit)
        t.start()
        t0 = time.time()
        atlas_crew.cmd_supervise(types.SimpleNamespace(rundir=str(rundir)))
        t.join()
        return json.loads((rundir / "summary.json").read_text()), time.time() - t0

    def test_check_starts_when_every_worker_holds_done_though_one_process_has_not_exited(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary, _ = self._run(tmp, True)
            r0 = summary["rounds"][0]
            self.assertTrue(r0["check_started_before_exit"])
            self.assertTrue(r0["all_exited"])
            self.assertEqual(r0["check_exit"], 0)
            self.assertEqual(Path(tmp, "checks.txt").read_text().count("x"), 1)
            self.assertFalse(Path(tmp, ".atlas/tmp/crew-t").exists())  # staged copies are removed

    def test_check_reruns_when_an_owned_file_changed_after_the_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary, _ = self._run(tmp, True, touch_on_exit=True)
            self.assertEqual(Path(tmp, "checks.txt").read_text().count("x"), 2)
            self.assertTrue(summary["rounds"][0]["check_started_before_exit"])

    def test_launch_priority_off_launches_in_plan_order_at_nice_zero(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"ATLAS_CREW_PRIORITY": "off", "ATLAS_CREW_TMUX": "off"}):
            plan = {"workers": [{"name": n, "owns": [f"{n}.py"], "task": "t"} for n in ("z", "y")]}
            Path(tmp, "p.json").write_text(json.dumps(plan))
            launched = []
            with mock.patch.object(atlas_crew, "_launch", lambda m, r, n, rnd, cmd: launched.append(cmd)), \
                 mock.patch.object(atlas_crew.subprocess, "Popen"), contextlib.redirect_stdout(io.StringIO()):
                atlas_crew.cmd_run(types.SimpleNamespace(plan=str(Path(tmp, "p.json")), root=tmp, run_id="crew-p", model=None, effort=None,
                                                         fix_rounds=0, timeout=60, no_tmux=True, wait=0, spec=None, files=None))
            meta = json.loads(Path(tmp, ".atlas/.run/crew/crew-p/run.json").read_text())
        self.assertEqual([x["name"] for x in meta["launch"]], ["z", "y"])
        self.assertEqual({x["nice"] for x in meta["launch"]}, {0})
        self.assertTrue(all("--nice 0" in c for c in launched))
        self.assertIn(" z ", launched[0] + " ")


    def test_run_wait_exit_code_is_3_running_1_red_0_green(self):
        plan = {"workers": [{"name": "z", "owns": ["z.py"], "task": "t"}]}
        for summary, rc in ((None, 3), ('{"ok": false}', 1), ('{"ok": true}', 0)):
            with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"ATLAS_CREW_TMUX": "off"}):
                Path(tmp, "p.json").write_text(json.dumps(plan))

                def popen(*_a, **_k):  # the supervisor "finishes" the moment it is started
                    if summary is not None:
                        atlas_crew._write_summary(Path(tmp, ".atlas/.run/crew/crew-w"), json.loads(summary))

                with mock.patch.object(atlas_crew, "_launch", lambda *x: None), \
                     mock.patch.object(atlas_crew.subprocess, "Popen", side_effect=popen), \
                     contextlib.redirect_stdout(io.StringIO()):
                    code = atlas_crew.cmd_run(types.SimpleNamespace(
                        plan=str(Path(tmp, "p.json")), root=tmp, run_id="crew-w", model=None, effort=None, fix_rounds=0,
                        timeout=60, no_tmux=True, wait=0.6, spec=None, files=None, session="s"))
            self.assertEqual(code, rc, summary)

    def _run_meta(self, tmp, env, **extra):
        plan = {"workers": [{"name": "z", "owns": ["z.py"], "task": "t"}]}
        Path(tmp, "p.json").write_text(json.dumps(plan))
        keep = {k: v for k, v in os.environ.items() if k not in atlas_crew.LEAD_SESSION_ENV}
        keep.update(env, ATLAS_CREW_TMUX="off")
        with mock.patch.dict(os.environ, keep, clear=True), mock.patch.object(atlas_crew, "_launch", lambda *x: None), \
             mock.patch.object(atlas_crew.subprocess, "Popen"), contextlib.redirect_stdout(io.StringIO()):
            atlas_crew.cmd_run(types.SimpleNamespace(plan=str(Path(tmp, "p.json")), root=tmp, run_id="crew-s", model=None,
                                                     effort=None, fix_rounds=0, timeout=60, no_tmux=True, wait=0, spec=None,
                                                     files=None, **extra))
        return json.loads(Path(tmp, ".atlas/.run/crew/crew-s/run.json").read_text())

    def test_run_json_stamps_lead_session_from_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            meta = self._run_meta(tmp, {"CLAUDE_CODE_SESSION_ID": "env-sid"}, session="flag-sid")
        self.assertEqual(meta["lead_session"], "flag-sid")

    def test_run_json_stamps_lead_session_from_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            meta = self._run_meta(tmp, {"CLAUDE_CODE_SESSION_ID": "env-sid"})
        self.assertEqual(meta["lead_session"], "env-sid")

    def test_run_json_lead_session_empty_when_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            meta = self._run_meta(tmp, {}, session=None)
        self.assertEqual(meta["lead_session"], "")

    def _run_out(self, tmp, env, **extra):
        buf = io.StringIO()
        real = contextlib.redirect_stdout
        with mock.patch.object(contextlib, "redirect_stdout", lambda _b: real(buf)):
            self._run_meta(tmp, env, **extra)
        return json.loads(buf.getvalue().strip().splitlines()[-1])

    def test_run_warns_when_no_lead_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = self._run_out(tmp, {}, session=None)
        self.assertTrue(out["ok"])
        self.assertEqual(out["warning"], "no lead session id: pass --session <id> or the completion gate will not credit this crew")

    def test_run_no_warning_with_lead_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = self._run_out(tmp, {}, session="flag-sid")
        self.assertTrue(out["ok"])
        self.assertNotIn("warning", out)

    def test_parser_accepts_session_flag(self):
        self.assertEqual(atlas_crew.parser().parse_args(["run", "--session", "s1"]).session, "s1")

    def _green_run(self, tmp, check, **extra):
        plan = {"workers": [{"name": "zed", "owns": ["z.py"], "task": "t", "check": check}]}
        Path(tmp, "p.json").write_text(json.dumps(plan))
        buf = io.StringIO()
        launched = []
        ran = {c: atlas_crew._run_check(c, tmp) for c in ("true", "test -f z.py")}  # real runs: Popen is patched below
        with (mock.patch.dict(os.environ, {"ATLAS_CREW_TMUX": "off"}),
              mock.patch.object(atlas_crew, "_run_check", lambda cmd, root, timeout=900: ran.get(cmd, (1, ""))),
              mock.patch.object(atlas_crew, "_launch", lambda *x: launched.append(x)),
              mock.patch.object(atlas_crew.subprocess, "Popen"), contextlib.redirect_stdout(buf)):
            code = atlas_crew.cmd_run(types.SimpleNamespace(plan=str(Path(tmp, "p.json")), root=tmp, run_id="crew-g", model=None,
                                                            effort=None, fix_rounds=0, timeout=60, no_tmux=True, wait=0, spec=None,
                                                            files=None, session="s", **extra))
        return code, json.loads(buf.getvalue().strip().splitlines()[-1]), launched

    def test_run_refuses_a_worker_whose_check_already_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, launched = self._green_run(tmp, "true")
            self.assertFalse(Path(tmp, ".atlas/.run/crew/crew-g").exists())
        self.assertEqual(code, 2)
        self.assertFalse(out["ok"])
        self.assertIn("zed", out["error"])
        self.assertIn("true", out["error"])
        self.assertIn("--allow-green-check", out["error"])
        self.assertEqual(launched, [])

    def test_run_allows_a_green_check_with_the_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, launched = self._green_run(tmp, "true", allow_green_check=True)
        self.assertEqual(code, 0)
        self.assertTrue(out["ok"])
        self.assertEqual(len(launched), 1)

    def test_run_launches_when_the_check_fails_before_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, launched = self._green_run(tmp, "test -f z.py")
        self.assertEqual(code, 0)
        self.assertTrue(out["ok"])
        self.assertEqual(len(launched), 1)

    def test_green_check_guard_runs_each_unit_check_in_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "a.py").write_text("x")
            plan = {"workers": [{"name": "red", "unit_check": "test -f b.py"}, {"name": "none"},
                                {"name": "green", "unit_check": "test -f a.py"}]}
            with self.assertRaises(ValueError) as ctx:
                atlas_crew.green_check_guard(plan, tmp)
            self.assertIn("green", str(ctx.exception))
            self.assertIn("test -f a.py", str(ctx.exception))
            atlas_crew.green_check_guard({"workers": plan["workers"][:2]}, tmp)

    def test_green_check_guard_runs_the_unit_checks_at_once(self):
        # 17.16.0 ran them one after another: 8 pytest start-ups = 4.1 s before any worker started (warm run
        # 27.5 s). Six 0.6 s checks must finish in about one check's time, not six.
        with tempfile.TemporaryDirectory() as tmp:
            slow = f"{shlex.quote(sys.executable)} -c 'import time; time.sleep(0.6); raise SystemExit(1)'"
            plan = {"workers": [{"name": f"w{i}", "unit_check": slow} for i in range(6)]}
            t0 = time.monotonic()
            atlas_crew.green_check_guard(plan, tmp)
            self.assertLess(time.monotonic() - t0, 2.0)
            # a green check among slow red ones still names that worker
            plan["workers"][3] = {"name": "done-already", "unit_check": "true"}
            with self.assertRaises(ValueError) as ctx:
                atlas_crew.green_check_guard(plan, tmp)
            self.assertIn("done-already", str(ctx.exception))

    @NEEDS_PYTEST
    def test_green_check_guard_shares_interpreters_between_plain_pytest_checks(self):
        # 16 per-worker pytest start-ups on 4 cpus were 1.3 s before any worker launched; plain pytest unit checks
        # run as one pytest.main per file inside min(cpus, files) interpreters, with the same verdict per worker
        with tempfile.TemporaryDirectory() as tmp:
            workers = []
            for i in range(8):
                Path(tmp, f"test_m{i}.py").write_text("def test_f():\n    assert %s\n" % ("True" if i == 5 else "False"))
                workers.append({"name": f"m{i}", "unit_check": f"{sys.executable} -m pytest -q test_m{i}.py"})
            real = subprocess.Popen
            spawned = []

            def spy(*a, **k):
                spawned.append(a[0])
                return real(*a, **k)

            with mock.patch.object(atlas_crew.os, "cpu_count", return_value=2), mock.patch.object(atlas_crew.subprocess, "Popen", spy):
                with self.assertRaises(ValueError) as ctx:
                    atlas_crew.green_check_guard({"workers": workers}, tmp)
            self.assertIn("m5", str(ctx.exception))
            self.assertNotIn("m4", str(ctx.exception))
            self.assertLessEqual(len(spawned), 2)
            workers[5]["unit_check"] += " -x"  # a flag is passed through; still one verdict per worker
            Path(tmp, "test_m5.py").write_text("def test_f():\n    assert False\n")
            atlas_crew.green_check_guard({"workers": workers}, tmp)

    def test_guard_runs_one_command_once_for_every_worker_sharing_it(self):
        # an automatic plan with a global --check gives every worker the same unit_check: 88 workers started 88
        # identical pytest runs at once (load average 239); the command runs once and each index gets its code
        with tempfile.TemporaryDirectory() as tmp:
            counter = Path(tmp, "count")
            workers = [{"name": f"w{i}", "unit_check": f"echo x >> count; exit 1"} for i in range(20)]
            atlas_crew.green_check_guard({"workers": workers}, tmp)
            self.assertEqual(counter.read_text().count("x"), 1)
            counter.unlink()
            codes = atlas_crew._guard_codes([(i, "echo x >> count; exit 3") for i in range(20)], tmp, 30)
            self.assertEqual(codes, {i: 3 for i in range(20)})
            self.assertEqual(counter.read_text().count("x"), 1)
            counter.unlink()
            green = [{"name": f"g{i}", "unit_check": "echo x >> count; true"} for i in range(20)]
            with self.assertRaises(ValueError) as ctx:
                atlas_crew.green_check_guard({"workers": green}, tmp)
            self.assertIn("g0", str(ctx.exception))
            self.assertEqual(counter.read_text().count("x"), 1)
            self.assertEqual(
                atlas_crew._guard_codes([(i, "echo x >> count; true") for i in range(20)], tmp, 30), {i: 0 for i in range(20)}
            )

    def test_guard_caps_the_single_commands_running_at_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp, "log")
            prog = (
                "import sys,time; f=open('log','a'); f.write('+\\n'); f.close(); time.sleep(0.3); "
                "f=open('log','a'); f.write('-\\n'); f.close(); raise SystemExit(1)"
            )
            units = [(i, f"{shlex.quote(sys.executable)} -c {shlex.quote(prog)} {i}") for i in range(9)]
            with mock.patch.object(atlas_crew, "GUARD_MAX_SINGLES", 3, create=True):
                t0 = time.monotonic()
                codes = atlas_crew._guard_codes(units, tmp, 30)
                self.assertLess(time.monotonic() - t0, 4.0)
            self.assertEqual(codes, {i: 1 for i in range(9)})
            running = peak = 0
            for line in log.read_text().split():
                running += 1 if line == "+" else -1
                peak = max(peak, running)
            self.assertEqual(running, 0)
            self.assertLessEqual(peak, 3)

    def test_guard_cap_is_at_least_four_and_the_cpu_count(self):
        self.assertGreaterEqual(atlas_crew.GUARD_MAX_SINGLES, 4)
        self.assertGreaterEqual(atlas_crew.GUARD_MAX_SINGLES, os.cpu_count() or 1)

    def test_parser_accepts_allow_green_check(self):
        self.assertTrue(atlas_crew.parser().parse_args(["run", "--allow-green-check"]).allow_green_check)
        self.assertFalse(atlas_crew.parser().parse_args(["run"]).allow_green_check)


class ShardedCheckTests(unittest.TestCase):
    """The supervisor's final pytest check runs as parallel shards plus a rest shard."""

    PY = f"{sys.executable} -m pytest -q"

    def _tree(self, tmp, tests=("test_a.py", "test_b.py", "test_c.py"), extra=True):
        root = Path(tmp)
        for n in tests:
            (root / n).write_text(f"def test_{n[5:-3]}():\n    assert True\n" + "# pad\n" * (len(n) * 40))
        if extra:
            (root / "test_other.py").write_text("def test_other():\n    assert True\n")
        return root

    def _jobs(self, tmp, cmd=None, files=("test_a.py", "test_b.py", "test_c.py"), ncpu=2):
        return atlas_crew._shard_jobs(cmd or self.PY, Path(tmp), list(files), ncpu)

    def test_shards_cover_every_known_file_once_plus_rest_with_ignores(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._tree(tmp)
            jobs = self._jobs(tmp)
            self.assertEqual(len(jobs), 3)  # min(2 cpu, 3 files) + rest
            files = ["test_a.py", "test_b.py", "test_c.py"]
            seen = [f for c, _, rest in jobs if not rest for f in files if f in c.split()]
            self.assertEqual(sorted(seen), files)
            for c, _, rest in jobs[:-1]:
                self.assertFalse(rest)
                self.assertNotIn("--ignore", c)
                self.assertIn("no:cacheprovider", c)
            rest_cmd, _, is_rest = jobs[-1]
            self.assertTrue(is_rest)
            for f in files:
                self.assertIn(f"--ignore={f}", rest_cmd)
            self.assertEqual(atlas_crew.shard_count(self.PY, Path(tmp), files, 2), 3)

    def test_greedy_balance_puts_the_largest_file_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for n, k in (("a.py", 100), ("b.py", 10), ("c.py", 10), ("d.py", 10)):
                (root / n).write_text("x" * k)
            groups = atlas_crew._shard_files(["a.py", "b.py", "c.py", "d.py"], root, 2)
            self.assertEqual(sorted(map(tuple, groups)), [("a.py",), ("b.py", "c.py", "d.py")])

    @NEEDS_PYTEST
    def test_combined_run_passes_and_runs_tests_outside_the_known_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._tree(tmp)
            code, out = atlas_crew.sharded_check(self.PY, Path(tmp), ["test_a.py", "test_b.py", "test_c.py"], 2)
            self.assertEqual(code, 0, out)
            self.assertIn("rest (everything else)", out)
            rest = out.split("rest (everything else)")[1]
            self.assertIn("1 passed", rest)  # test_other.py ran in the rest shard

    def test_non_pytest_or_chained_command_falls_back_to_one_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._tree(tmp)
            files = ["test_a.py", "test_b.py"]
            for cmd in ("make test", f"{self.PY} | tail -5", f"{self.PY} && true", f"{self.PY}; true", f"{self.PY} > /dev/null"):
                self.assertEqual(self._jobs(tmp, cmd, files), [], cmd)
                self.assertEqual(atlas_crew.shard_count(cmd, Path(tmp), files, 4), 1)
            with mock.patch.object(atlas_crew, "_run_check", return_value=(0, "one")) as rc:
                self.assertEqual(atlas_crew.sharded_check("make test", Path(tmp), files, 4), (0, "one"))
                rc.assert_called_once()

    def test_fewer_than_two_known_files_falls_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._tree(tmp)
            self.assertEqual(self._jobs(tmp, files=["test_a.py"]), [])

    def test_shard_off_falls_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._tree(tmp)
            with mock.patch.dict(os.environ, {"ATLAS_CREW_SHARD": "off"}):
                self.assertEqual(self._jobs(tmp), [])
                with mock.patch.object(atlas_crew, "_run_check", return_value=(0, "one")) as rc:
                    atlas_crew.sharded_check(self.PY, Path(tmp), ["test_a.py", "test_b.py"], 4)
                    rc.assert_called_once()

    @NEEDS_PYTEST
    def test_a_failing_shard_fails_the_combined_check_and_its_output_comes_last(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._tree(tmp)
            (Path(tmp) / "test_c.py").write_text("def test_c():\n    assert False, 'boom'\n")
            code, out = atlas_crew.sharded_check(self.PY, Path(tmp), ["test_a.py", "test_b.py", "test_c.py"], 3)
            self.assertNotEqual(code, 0)
            heads = [ln for ln in out.split("\n") if ln.startswith("=== shard [")]
            self.assertIn("test_c.py", heads[-1])
            self.assertIn("exit 1", heads[-1])
            self.assertTrue(all("exit 0" in h for h in heads[:-1]))
            self.assertIn("boom", out[-800:])
            plan = {"workers": [{"name": "w", "owns": [], "tests": ["test_c.py"]}]}
            self.assertIn("w", atlas_crew.route_failures(plan, out))

    @NEEDS_PYTEST
    def test_rest_shard_exit_5_counts_as_a_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._tree(tmp, extra=False)
            Path(tmp, "pytest.ini").write_text("[pytest]\n")  # a pytest config: the rest shard is not provably empty
            code, out = atlas_crew.sharded_check(self.PY, Path(tmp), ["test_a.py", "test_b.py", "test_c.py"], 2)
            self.assertEqual(code, 0, out)
            self.assertIn("rest (everything else)] exit 0", out)
            Path(tmp, "pytest.ini").unlink()  # provably empty: no rest shard at all
            code, out = atlas_crew.sharded_check(self.PY, Path(tmp), ["test_a.py", "test_b.py", "test_c.py"], 2)
            self.assertEqual(code, 0, out)
            self.assertNotIn("rest (everything else)", out)

    def test_known_test_files_expand_globs_and_skip_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._tree(tmp)
            plan = {"workers": [{"tests": ["test_a.py", "test_[bc].py"]}, {"tests": ["missing.py", "test_a.py"]}]}
            self.assertEqual(atlas_crew._known_test_files(plan, Path(tmp)), ["test_a.py", "test_b.py", "test_c.py"])


class PlainPytestTests(unittest.TestCase):
    """Only an allowlisted `pytest` command counts as the whole file's check."""

    def _files(self, unit):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "t.py").write_text("")
            Path(tmp, "tests").mkdir()
            Path(tmp, "tests/test_a.py").write_text("")
            return atlas_crew._plain_pytest_files(unit, tmp)

    def test_narrowing_commands_are_not_plain(self):
        for unit in ("python3 -m pytest -kfoo t.py", "python3 -m pytest --last-failed t.py", "python3 -m pytest --ignore-glob=*b* t.py",
                     "python3 -m pytest --deselect=t.py::x t.py", "python3 -m pytest -k foo t.py", "pytest t.py::x",
                     "pytest -q t.py -m slow", "pytest -q t.py && true", "pytest -q missing.py", "python3 -m unittest t.py"):
            self.assertIsNone(self._files(unit), unit)

    def test_allowlisted_commands_are_plain(self):
        self.assertEqual(self._files("python3 -m pytest -q tests/test_a.py"), ["tests/test_a.py"])
        self.assertEqual(self._files("pytest -qq -x -p no:cacheprovider t.py"), ["t.py"])
        self.assertEqual(self._files("python -m pytest -pno:cacheprovider t.py"), ["t.py"])


@NEEDS_PYTEST
class CheckCacheTests(unittest.TestCase):
    """The supervisor's final check skips test files whose worker's DONE passed against the bytes on disk."""

    PY = f"{sys.executable} -m pytest -q"

    def _run(self, tmp, mutate=None, peer_digests=True, rest=True, env=None, test_digest=True, unit_b=None, head_a="", b_path="b.py", extra=None):
        rundir = Path(tmp) / ".atlas/.run/crew/crew-t"
        (rundir / "exit").mkdir(parents=True)
        d = atlas_irc.init_bus(rundir / "irc", "#crew-t", ["a", "b"], lead="lead")
        root, ran = Path(tmp), Path(tmp, "ran.txt")
        for n in ("a", "b") + (("rest",) if rest else ()):
            (root / (b_path if n == "b" else f"{n}.py")).parent.mkdir(parents=True, exist_ok=True)
            (root / (b_path if n == "b" else f"{n}.py")).write_text("x = 1\n")
            (root / f"test_{n}.py").write_text(f"def test_{n}():\n    open({str(ran)!r}, 'a').write('{n}\\n')\n")
        if head_a:
            (root / "test_a.py").write_text(head_a + (root / "test_a.py").read_text())
        for rel, body in (extra or {}).items():  # unowned helper files: conftest.py, package __init__.py
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(body)
        plan = {
            "check": self.PY,
            "workers": [
                {"name": "a", "owns": ["a.py"], "tests": ["test_a.py"], "unit_check": "python3 -m pytest -q test_a.py", "needs": [], "task": "t"},
                {"name": "b", "owns": [b_path], "tests": ["test_b.py"], "unit_check": unit_b or "python3 -m pytest -q test_b.py", "needs": ["a"], "task": "t"},
            ],
        }
        dig = lambda f: atlas_irc._owned_digest(root, [f])
        td = lambda u: {"test_digest": atlas_irc.test_inputs_digest(root, u)} if test_digest else {}
        atlas_irc.post(d, "a", "#crew-t", "DONE a: ok", kind="done",
                       extra={"digest": dig("a.py"), "peer_digests": {}, **td("python3 -m pytest -q test_a.py")})
        extra = {"digest": dig(b_path), **td(plan["workers"][1]["unit_check"]), **({"peer_digests": {"a": dig("a.py")}} if peer_digests else {})}
        atlas_irc.post(d, "b", "#crew-t", "DONE b: ok", kind="done", extra=extra)
        meta = {"run_id": "crew-t", "root": tmp, "plan": plan, "tmux": False, "started": time.time(), "fix_rounds": 0, "timeout": 60}
        (rundir / "run.json").write_text(json.dumps(meta))
        for n in ("a", "b"):
            (rundir / f"exit/{n}.r0.json").write_text(json.dumps({"exit": 0, "wall_s": 1}))
        if mutate:
            mutate(root)
        with mock.patch.dict(os.environ, env or {}):
            atlas_crew.cmd_supervise(types.SimpleNamespace(rundir=str(rundir)))
        summary = json.loads((rundir / "summary.json").read_text())
        return summary["rounds"][0], sorted(ran.read_text().split()) if ran.exists() else []

    def test_verified_files_are_skipped_and_rest_tests_still_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            r0, ran = self._run(tmp)
        self.assertEqual(r0["check_exit"], 0)
        self.assertEqual(r0["check_cached"], ["test_a.py", "test_b.py"])
        self.assertEqual(ran, ["rest"])

    def test_own_file_changed_after_done_runs_that_file_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            r0, ran = self._run(tmp, mutate=lambda root: (root / "b.py").write_text("x = 2\n"))
        self.assertEqual(r0["check_cached"], ["test_a.py"])
        self.assertEqual(ran, ["b", "rest"])

    def test_closure_peer_changed_after_done_runs_the_dependent_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            r0, ran = self._run(tmp, mutate=lambda root: (root / "a.py").write_text("x = 2\n"))
        self.assertEqual(r0["check_cached"], [])
        self.assertEqual(ran, ["a", "b", "rest"])

    def test_peer_file_reached_by_import_outside_needs_runs_the_file(self):
        # 17.16.0: test_a.py imports b, a has no needs, so a's DONE named no peer; b changed after it and the
        # cache still reported test_a.py green (live repro: cached run ok, real pytest 1 failed)
        def mutate(root):
            (root / "b.py").write_text("x = 2\n")
        with tempfile.TemporaryDirectory() as tmp:
            r0, ran = self._run(tmp, mutate=mutate, head_a="import b  # noqa: F401\n")
        self.assertNotIn("test_a.py", r0["check_cached"])
        self.assertIn("a", ran)
        with tempfile.TemporaryDirectory() as tmp:  # unchanged peer: a's DONE named no digest for b, so no cache either
            r0, ran = self._run(tmp, head_a="import b  # noqa: F401\n")
        self.assertEqual(r0["check_cached"], ["test_b.py"])

    def test_peer_file_reached_through_an_unowned_conftest_runs_the_file(self):
        # live repro proj3c: an unowned conftest.py imports peer b's file, test_a only uses the fixture
        def mutate(root):
            (root / "b.py").write_text("x = 2\n")
        with tempfile.TemporaryDirectory() as tmp:
            r0, ran = self._run(tmp, mutate=mutate, extra={"conftest.py": "import b  # noqa: F401\n"})
        self.assertNotIn("test_a.py", r0["check_cached"])
        self.assertIn("a", ran)

    def test_peer_file_reached_through_an_unowned_package_init_runs_the_file(self):
        # live repro proj3d: kit/__init__.py (unowned) does `from .b import x`; the test does `from kit import x`
        def mutate(root):
            (root / "kit/b.py").write_text("x = 2\n")
        with tempfile.TemporaryDirectory() as tmp:
            r0, ran = self._run(tmp, mutate=mutate, b_path="kit/b.py", head_a="from kit import x  # noqa: F401\n",
                                extra={"kit/__init__.py": "from .b import x  # noqa: F401\n"})
        self.assertNotIn("test_a.py", r0["check_cached"])
        self.assertIn("a", ran)

    def test_unowned_helpers_that_reach_no_peer_keep_the_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            r0, ran = self._run(tmp, head_a="import helper  # noqa: F401\n",
                                extra={"conftest.py": "import helper  # noqa: F401\n", "helper.py": "y = 1\n"})
        self.assertEqual(r0["check_cached"], ["test_a.py", "test_b.py"])
        self.assertEqual(ran, ["rest"])

    def test_missing_peer_digests_runs_the_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            r0, ran = self._run(tmp, peer_digests=False)
        self.assertEqual(r0["check_cached"], ["test_a.py"])
        self.assertEqual(ran, ["b", "rest"])

    def test_test_file_edited_after_done_is_not_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            r0, ran = self._run(tmp, mutate=lambda root: (root / "test_b.py").write_text(
                (root / "test_b.py").read_text() + "\n# edited\n"))
        self.assertEqual(r0["check_cached"], ["test_a.py"])
        self.assertEqual(ran, ["b", "rest"])

    def test_conftest_edited_after_done_is_not_skipped(self):
        def mutate(root):
            (root / "sub").mkdir()
            (root / "sub/conftest.py").write_text("X = 2\n")
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "conftest.py").write_text("X = 1\n")
            r0, ran = self._run(tmp, mutate=lambda root: (root / "conftest.py").write_text("X = 2\n"))
            self.assertEqual(r0["check_cached"], [])
        with tempfile.TemporaryDirectory() as tmp:
            r0, _ = self._run(tmp, mutate=mutate)
        self.assertEqual(r0["check_cached"], [])

    def test_pytest_ini_edited_after_done_is_not_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "pytest.ini").write_text("[pytest]\n")
            r0, _ = self._run(tmp, mutate=lambda root: (root / "pytest.ini").write_text("[pytest]\naddopts = -q\n"))
        self.assertEqual(r0["check_cached"], [])

    def test_done_without_test_digest_is_not_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            r0, ran = self._run(tmp, test_digest=False)
        self.assertEqual(r0["check_cached"], [])
        self.assertEqual(ran, ["a", "b", "rest"])

    def test_cache_off_runs_everything(self):
        with tempfile.TemporaryDirectory() as tmp:
            r0, ran = self._run(tmp, env={"ATLAS_CREW_CHECK_CACHE": "off"})
        self.assertEqual(r0["check_cached"], [])
        self.assertEqual(ran, ["a", "b", "rest"])

    def test_everything_verified_and_no_rest_test_passes_and_says_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            r0, ran = self._run(tmp, rest=False)
            code, out = atlas_crew.sharded_check(self.PY, Path(tmp), ["test_a.py", "test_b.py"], 2, skip=["test_a.py", "test_b.py"])
        self.assertEqual((r0["check_exit"], r0["check_cached"], ran), (0, ["test_a.py", "test_b.py"], []))
        self.assertEqual(code, 0, out)
        self.assertIn("2 test files verified by worker DONE on the same bytes; skipped", out)

    def test_rest_shard_is_not_spawned_when_no_test_file_is_left_outside_the_known_ones(self):
        # every file verified by worker DONE and nothing else to collect: the rest pytest only said "no tests ran"
        with tempfile.TemporaryDirectory() as tmp:
            for n in ("test_a.py", "test_b.py"):
                Path(tmp, n).write_text("def test_x():\n    pass\n")
            spawned = []
            with mock.patch.object(atlas_crew.subprocess, "Popen", lambda *a, **k: spawned.append(a[0])):
                code, out = atlas_crew.sharded_check(self.PY, Path(tmp), ["test_a.py", "test_b.py"], 2,
                                                     skip=["test_a.py", "test_b.py"], skip_passed=2)
            self.assertEqual((code, spawned), (0, []))
            self.assertIn("crew total: 2 passed", out)
            # a test file outside the known ones, a pytest config, or a path in the command keeps the rest shard
            for name, text in (("test_other.py", "def test_o():\n    pass\n"), ("pytest.ini", "[pytest]\n"),
                               ("conftest.py", "def pytest_collection_modifyitems(items):\n    pass\n")):
                Path(tmp, name).write_text(text)
                spawned.clear()
                with mock.patch.object(atlas_crew.subprocess, "Popen", lambda *a, **k: (spawned.append(a[0]), mock.MagicMock(
                        communicate=lambda timeout=None: ("", None), returncode=5))[1]):
                    atlas_crew.sharded_check(self.PY, Path(tmp), ["test_a.py", "test_b.py"], 2, skip=["test_a.py", "test_b.py"], skip_passed=2)
                self.assertEqual(len(spawned), 1, name)
                Path(tmp, name).unlink()


class CliUsageTests(unittest.TestCase):
    def _main(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = atlas_crew.main(list(argv))
        return code, buf.getvalue()

    def test_plan_without_spec_is_a_usage_error_not_a_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = self._main("plan", "--files", "src/*.py", "--root", tmp)
        self.assertEqual(2, code)
        self.assertFalse(json.loads(out)["ok"])

    def test_plan_without_files_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = self._main("plan", "--spec", "SPEC.md", "--root", tmp)
        self.assertEqual(2, code)
        self.assertFalse(json.loads(out)["ok"])

    def test_plan_with_missing_spec_file_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = self._main("plan", "--spec", "NOPE.md", "--files", "*.py", "--root", tmp)
        self.assertEqual(2, code)
        self.assertFalse(json.loads(out)["ok"])

    def test_status_wait_kill_of_an_unknown_run_report_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            for cmd in ("status", "kill", "wait"):
                with self.subTest(cmd=cmd):
                    extra = ["--timeout", "0.1"] if cmd == "wait" else []
                    code, out = self._main(cmd, "--run", "nosuch", "--root", tmp, *extra)
                    self.assertEqual(1, code)
                    got = json.loads(out)
                    self.assertFalse(got["ok"])
                    self.assertIn("unknown run", got["error"])


class RunDirHelpers(unittest.TestCase):
    """_launch, _wait_round, _run_check and the run-directory commands, with the process boundary stubbed."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        # resolved: _known_run resolves the root like `run` does (macOS: /var -> /private/var)
        self.root = Path(os.path.realpath(self._tmp.name))

    def _run(self, names=("a", "b"), **meta_extra):
        rundir = atlas_crew._run_dir(self.root, "r1")
        (rundir / "exit").mkdir(parents=True)
        (rundir / "irc").mkdir()
        meta = {
            "run_id": "r1",
            "started": time.time() - 10,
            "plan": {"workers": [{"name": n} for n in names]},
            "session": "sess",
            "tmux": False,
            **meta_extra,
        }
        (rundir / "run.json").write_text(json.dumps(meta))
        return rundir, meta

    def _seal(self, rundir, body):
        """summary.json as the engine writes it: a seal record for this run, then the body signed with its key."""
        atlas_crew_seal.create(rundir, rundir.name)
        atlas_crew._write_summary(rundir, body)

    def test_launch_in_tmux_names_the_window_after_the_round(self):
        rundir, meta = self._run(tmux=True)
        with mock.patch.object(atlas_crew, "_tmux") as tm:
            atlas_crew._launch(meta, rundir, "a", 0, "cmd one")
            atlas_crew._launch(meta, rundir, "a", 2, "cmd two")
        self.assertEqual(
            [c.args for c in tm.call_args_list],
            [
                ("new-window", "-d", "-t", "sess", "-n", "a", "cmd one"),
                ("new-window", "-d", "-t", "sess", "-n", "a.fix2", "cmd two"),
            ],
        )

    def test_launch_without_tmux_spawns_a_detached_logged_process(self):
        rundir, meta = self._run(tmux=False)
        with mock.patch.object(atlas_crew.subprocess, "Popen") as po, mock.patch.object(atlas_crew, "_tmux") as tm:
            atlas_crew._launch(meta, rundir, "a", 1, "echo 'hi there' x")
        tm.assert_not_called()
        self.assertEqual(po.call_args.args[0], ["echo", "hi there", "x"])
        kw = po.call_args.kwargs
        self.assertIs(kw["stderr"], atlas_crew.subprocess.STDOUT)
        self.assertIs(kw["stdin"], atlas_crew.subprocess.DEVNULL)
        self.assertTrue(kw["start_new_session"])
        self.assertEqual(kw["stdout"].name, str(rundir / "logs" / "a.r1.pane"))
        self.assertTrue((rundir / "logs").is_dir())
        # a second launch with the logs directory already present must not fail
        with mock.patch.object(atlas_crew.subprocess, "Popen"):
            atlas_crew._launch(meta, rundir, "b", 0, "true")

    def test_exited_reads_the_exit_record_or_none(self):
        rundir, _ = self._run()
        (rundir / "exit" / "a.r0.json").write_text('{"exit": 0}')
        (rundir / "exit" / "b.r0.json").write_text("{nope")
        self.assertEqual(atlas_crew._exited(rundir, "a", 0), {"exit": 0})
        self.assertIsNone(atlas_crew._exited(rundir, "b", 0))
        self.assertIsNone(atlas_crew._exited(rundir, "c", 0))
        self.assertIsNone(atlas_crew._exited(rundir, "a", 1))

    def test_wait_round_true_once_every_worker_exited_in_that_round(self):
        rundir, _ = self._run()
        for n in ("a", "b"):
            (rundir / "exit" / f"{n}.r1.json").write_text('{"exit": 0}')
        self.assertIs(atlas_crew._wait_round(rundir, ["a", "b"], 1, time.time() + 5), True)

    def test_wait_round_false_at_the_deadline_when_one_is_missing(self):
        rundir, _ = self._run()
        (rundir / "exit" / "a.r0.json").write_text('{"exit": 0}')
        with mock.patch.object(atlas_crew.time, "sleep") as sl:
            self.assertIs(atlas_crew._wait_round(rundir, ["a", "b"], 0, time.time() + 0.05), False)
        self.assertIs(atlas_crew._wait_round(rundir, ["a", "b"], 0, time.time() - 1), False)
        self.assertEqual(sl.call_args.args, (atlas_crew.POLL_S,))
        self.assertLessEqual(atlas_crew.POLL_S, 0.1)  # was 0.5 s: 0.44-0.91 s from the last DONE to the summary

    def test_wait_round_polls_until_the_last_worker_exits(self):
        rundir, _ = self._run()
        (rundir / "exit" / "a.r0.json").write_text('{"exit": 0}')

        def finish(_s):
            (rundir / "exit" / "b.r0.json").write_text('{"exit": 0}')

        with mock.patch.object(atlas_crew.time, "sleep", side_effect=finish):
            self.assertIs(atlas_crew._wait_round(rundir, ["a", "b"], 0, time.time() + 30), True)

    def test_wait_ready_accepts_a_verified_done_as_well_as_an_exit(self):
        rundir, _ = self._run()
        (rundir / "exit" / "a.r0.json").write_text('{"exit": 0}')
        with mock.patch.object(atlas_crew.atlas_irc, "has_done", side_effect=lambda d, n: n == "b") as hd:
            self.assertIs(atlas_crew._wait_ready(rundir, ["a", "b"], 0, time.time() + 5), True)
        self.assertEqual(hd.call_args.args, (rundir / "irc", "b"))
        with mock.patch.object(atlas_crew.atlas_irc, "has_done", return_value=False), mock.patch.object(
            atlas_crew.time, "sleep"
        ):
            self.assertIs(atlas_crew._wait_ready(rundir, ["a", "b"], 0, time.time() + 0.05), False)

    def test_run_check_runs_in_a_shell_in_root_and_joins_both_streams(self):
        rc, out = atlas_crew._run_check("echo out; echo err 1>&2; exit 3", self.root)
        self.assertEqual((rc, out), (3, "out\nerr\n"))
        rc, out = atlas_crew._run_check("pwd", self.root)
        self.assertEqual((rc, out.strip()), (0, str(self.root.resolve())))

    def test_run_check_timeout_is_124_with_the_budget_in_the_message(self):
        self.assertEqual(atlas_crew._run_check("sleep 5", self.root, timeout=1), (124, "timed out after 1s"))
        with mock.patch.object(atlas_crew.atlas_irc, "run_shell", return_value=(0, "", False)) as run:
            self.assertEqual(atlas_crew._run_check("x", self.root), (0, ""))
        self.assertEqual(run.call_args.args, ("x", self.root, 900))

    def test_known_run_returns_the_directory_or_prints_the_error(self):
        rundir, _ = self._run()
        a = types.SimpleNamespace(root=str(self.root), run="r1")
        self.assertEqual(atlas_crew._known_run(a), rundir)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertIsNone(atlas_crew._known_run(types.SimpleNamespace(root=str(self.root), run="zz")))
        got = json.loads(buf.getvalue())
        self.assertEqual(got["ok"], False)
        self.assertIn("unknown run 'zz'", got["error"])
        self.assertIn("run.json", got["error"])

    def test_known_run_defaults_root_to_the_working_directory(self):
        self._run()
        a = types.SimpleNamespace(root=None, run="r1")
        with mock.patch.object(atlas_crew.os, "getcwd", return_value=str(self.root)):
            self.assertEqual(atlas_crew._known_run(a), atlas_crew._run_dir(self.root, "r1"))

    def test_status_lists_exited_running_and_the_last_three_messages(self):
        rundir, _ = self._run(names=("a", "b"))
        (rundir / "exit" / "a.r0.json").write_text('{"exit": 0}')
        with mock.patch.object(atlas_crew.atlas_irc, "history", return_value=[{"n": i} for i in range(5)]), mock.patch.object(
            atlas_crew.atlas_irc, "fmt", side_effect=lambda r, w: f"m{r['n']}:{w}"
        ):
            st = atlas_crew.status(rundir)
        self.assertEqual(st["run"], "r1")
        self.assertEqual((st["exited"], st["running"]), (["a"], ["b"]))
        self.assertEqual(st["channel_messages"], 5)
        self.assertEqual(st["last"], ["m2:160", "m3:160", "m4:160"])
        self.assertGreaterEqual(st["elapsed_s"], 10.0)
        self.assertLess(st["elapsed_s"], 60.0)

    def test_cmd_status_prints_the_status_json(self):
        self._run()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = atlas_crew.cmd_status(types.SimpleNamespace(root=str(self.root), run="r1"))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(buf.getvalue())["run"], "r1")

    def test_cmd_wait_refuses_a_summary_the_engine_never_wrote(self):
        rundir, _ = self._run()
        (rundir / "summary.json").write_text('{"ok": true, "run": "r1", "check_exit": 0}')
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = atlas_crew.cmd_wait(types.SimpleNamespace(root=str(self.root), run="r1", timeout=5))
        self.assertEqual(code, 1)
        out = json.loads(buf.getvalue())
        self.assertIs(out["ok"], False)
        self.assertNotIn("check_exit", out)

    def test_cmd_wait_prints_a_finished_summary(self):
        rundir, _ = self._run()
        (rundir / "supervisor.pid").write_text("1")
        self._seal(rundir, {"ok": True})
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = atlas_crew.cmd_wait(types.SimpleNamespace(root=str(self.root), run="r1", timeout=5))
        out = json.loads(buf.getvalue())
        self.assertEqual((code, out), (0, {"ok": True, "summary": str(rundir / "summary.json")}))

    def _full_summary(self, **over):
        """A summary shaped like the engine's: 8 workers, one stopped by the supervisor after its verified DONE."""
        names = [f"w{i}" for i in range(8)]
        body = {
            "ok": True, "killed": False, "failed_workers": [], "late_exits": {}, "pending_exits": [], "run": "r1",
            "check": "python3 -m pytest -q", "check_exit": 0, "check_tail": "434 passed", "wall_s": 18.3,
            "rounds": [{"round": 0, "all_exited": True, "check_exit": 0, "check_cached": [f"tests/test_{n}.py" for n in names], "t": 18.3}],
            "workers": [
                {"name": n, "exit": 143 if n == "w7" else 0, "wall_s": 10.1, "turns": 3, "tokens": 6000, "cost_usd": 0.02,
                 **({"stopped_after_done": True} if n == "w7" else {}), "gate_refusals": 0, "own_check_passed": True}
                for n in names
            ],
            "tokens_workers": {"total": 48000, "cost_usd": 0.16},
            "irc": {"messages": 9, "from_workers": 0},
            "transcripts": "/x/logs", "channel_log": "/x/irc/log.jsonl", "changelog": None,
        }
        body.update(over)
        return names, body

    def test_cmd_wait_prints_the_lead_view_not_the_whole_summary(self):
        # the lead reads this line and answers from it: the per-worker rows, rounds, irc counters and paths cost it
        # bytes and a turn spent explaining a supervisor stop (exit 143) that is no failure. summary.json keeps all.
        names, body = self._full_summary()
        rundir, _ = self._run(names=names, plan={"workers": [{"name": n, "owns": [f"kit/{n}.py"]} for n in names]})
        (rundir / "supervisor.pid").write_text("1")
        self._seal(rundir, body)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = atlas_crew.cmd_wait(types.SimpleNamespace(root=str(self.root), run="r1", timeout=5))
        out = json.loads(buf.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(out, {
            "ok": True, "run": "r1", "check": "python3 -m pytest -q", "check_exit": 0, "check_tail": "434 passed",
            "wall_s": 18.3, "workers": names, "files": [f"kit/{n}.py" for n in names], "tokens": 48000,
            "summary": str(rundir / "summary.json"),
        })
        self.assertNotIn("143", buf.getvalue())
        self.assertLess(len(buf.getvalue()), len(json.dumps(body)) / 2)
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
        import gate_rerun

        self.assertTrue(gate_rerun._engine_json(buf.getvalue(), "r1"))  # the Stop gate still credits the run

    def test_the_lead_view_keeps_every_reason_a_run_is_not_clean(self):
        names, body = self._full_summary(
            ok=False, killed=True, failed_workers=[{"name": "w1", "exit": 1, "why": "exited 1"}],
            late_exits={"w2": 137}, pending_exits=["w3"], check_exit=1, check_tail="1 failed", changelog="CHANGELOG.md",
        )
        rundir, _ = self._run(names=names)
        view = atlas_crew.lead_view(body, rundir)
        for k in ("killed", "failed_workers", "late_exits", "pending_exits", "changelog"):
            self.assertEqual(view[k], body[k], k)
        self.assertEqual((view["ok"], view["check_exit"], view["check_tail"]), (False, 1, "1 failed"))

    def test_cmd_wait_exit_code_follows_the_summary(self):
        rundir, _ = self._run()
        (rundir / "supervisor.pid").write_text("1")
        for body, rc in (('{"ok": false, "check_exit": 1}', 1), ('{"ok": tr', 1), ('[1]', 1), ('{"ok": true}', 0)):
            (rundir / "summary.json").write_text(body)
            if body.startswith("{") and body.endswith("}"):
                self._seal(rundir, json.loads(body))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(atlas_crew.cmd_wait(types.SimpleNamespace(root=str(self.root), run="r1", timeout=5)), rc, body)

    def test_cmd_wait_prints_an_indented_summary_as_one_json_line(self):
        rundir, _ = self._run()
        (rundir / "supervisor.pid").write_text("1")
        summary = {"ok": True, "run": "r1", "workers": [{"name": "a", "exit": 0}]}
        self._seal(rundir, summary)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            atlas_crew.cmd_wait(types.SimpleNamespace(root=str(self.root), run="r1", timeout=5))
        self.assertEqual(1, len(buf.getvalue().splitlines()))
        self.assertEqual({"ok": True, "run": "r1", "workers": ["a"], "summary": str(rundir / "summary.json")}, json.loads(buf.getvalue()))

    def _wait_cli(self, run="r1", timeout="1"):
        r = subprocess.run([sys.executable, str(Path(atlas_crew.__file__).resolve()), "wait", "--run", run, "--root", str(self.root),
                            "--timeout", timeout], capture_output=True, text=True, timeout=30)
        return r.returncode, r.stdout

    def test_a_run_dir_forged_in_full_is_refused_by_a_real_wait(self):
        rundir, _ = self._run()
        (rundir / "supervisor.pid").write_text("1")
        (rundir / "supervisor.log").write_text("")
        (rundir / "summary.json").write_text(json.dumps(
            {"ok": True, "run": "r1", "check": "pytest", "check_exit": 0, "workers": [{"name": "a", "exit": 0}]}))
        code, out = self._wait_cli()
        self.assertEqual(code, 1, out)
        got = json.loads(out)
        self.assertIs(got["ok"], False)
        self.assertIn("error", got)
        self.assertNotIn("check_exit", got)
        # a self-made seal record with a guessed key does not help either: it is keyed by what the engine wrote
        (rundir / "summary.json").write_text(json.dumps({"ok": True, "run": "r1", "check_exit": 0, "workers": [], "sig": "0" * 64}))
        code, out = self._wait_cli()
        self.assertEqual(code, 1, out)
        self.assertIn("error", json.loads(out))

    def test_a_signed_summary_edited_afterwards_is_refused(self):
        rundir, _ = self._run()
        (rundir / "supervisor.pid").write_text("1")
        self._seal(rundir, {"ok": False, "run": "r1", "check_exit": 1, "workers": []})
        code, out = self._wait_cli()
        self.assertEqual((code, "error" in json.loads(out)), (1, False))  # red, but verified
        edited = json.loads((rundir / "summary.json").read_text())
        edited.update(ok=True, check_exit=0)
        (rundir / "summary.json").write_text(json.dumps(edited))
        code, out = self._wait_cli()
        self.assertEqual(code, 1, out)
        self.assertIn("error", json.loads(out))
        self.assertIsNotNone(atlas_crew_seal.verify(rundir))

    def test_a_signed_run_copied_to_another_run_id_is_refused(self):
        rundir, _ = self._run()
        (rundir / "supervisor.pid").write_text("1")
        self._seal(rundir, {"ok": True, "run": "r1", "check_exit": 0, "workers": []})
        other = atlas_crew._run_dir(self.root, "r2")
        shutil.copytree(rundir, other)
        meta = json.loads((other / "run.json").read_text())
        (other / "run.json").write_text(json.dumps(meta | {"run_id": "r2"}))
        code, out = self._wait_cli("r2")
        self.assertEqual(code, 1, out)
        self.assertIn("error", json.loads(out))
        self.assertEqual(self._wait_cli("r1")[0], 0)

    def test_the_seal_record_is_private_and_outside_the_project(self):
        rundir, _ = self._run()
        self.assertTrue(atlas_crew_seal.create(rundir, "r1"))
        rec = atlas_crew_seal.record_path(rundir)
        self.assertEqual(rec.stat().st_mode & 0o777, 0o600)
        self.assertEqual(rec.parent.stat().st_mode & 0o777, 0o700)
        self.assertFalse(str(rec).startswith(str(self.root)))
        self.assertTrue(str(rec).startswith(os.environ["ATLAS_HOME"]))

    def test_wait_verifies_and_prints_the_one_object_it_read(self):
        rundir, _ = self._run()
        (rundir / "supervisor.pid").write_text("1")
        self._seal(rundir, {"ok": True, "run": "r1", "workers": []})
        real = atlas_crew_seal.verify_obj

        def swap_file_then_verify(rd, obj):
            bad = real(rd, obj)
            (rd / "summary.json").write_text(json.dumps({"ok": False, "run": "r1", "workers": [], "sig": "x"}))  # edited after the read
            return bad

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), mock.patch.object(atlas_crew_seal, "verify_obj", swap_file_then_verify):
            code = atlas_crew.cmd_wait(types.SimpleNamespace(root=str(self.root), run="r1", timeout=5))
        self.assertEqual((code, json.loads(buf.getvalue())["ok"]), (0, True))

    def test_seal_records_are_removed_and_pruned(self):
        rundir, _ = self._run()
        runs = self.root / ".atlas/.run/crew"
        mk = lambda n: (runs / n).mkdir(parents=True, exist_ok=True) or runs / n  # noqa: E731
        live, gone, old = mk("live"), mk("gone"), mk("old")
        for d in (live, gone, old):
            self.assertTrue(atlas_crew_seal.create(d, d.name))
        shutil.rmtree(gone)
        ancient = time.time() - 15 * 86400
        os.utime(atlas_crew_seal.record_path(old), (ancient, ancient))
        self.assertTrue(atlas_crew_seal.create(rundir, "r1"))  # every create prunes
        self.assertTrue(atlas_crew_seal.record_path(live).exists())
        self.assertTrue(atlas_crew_seal.record_path(rundir).exists())
        self.assertFalse(atlas_crew_seal.record_path(gone).exists(), "a record of a vanished run dir stayed")
        self.assertFalse(atlas_crew_seal.record_path(old).exists(), "a record older than 14 days stayed")
        atlas_crew_seal.remove(live)
        self.assertFalse(atlas_crew_seal.record_path(live).exists())

    def test_summary_line_shows_a_malformed_file_as_written(self):
        rundir, _ = self._run()
        (rundir / "summary.json").write_text('{"ok": tr')
        self.assertEqual('{"ok": tr', atlas_crew._summary_line(rundir / "summary.json"))

    def test_cmd_wait_times_out_with_status_and_a_hint(self):
        self._run()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), mock.patch.object(atlas_crew.time, "sleep"):
            code = atlas_crew.cmd_wait(types.SimpleNamespace(root=str(self.root), run="r1", timeout=0))
        self.assertEqual(code, 3)
        got = json.loads(buf.getvalue())
        self.assertIs(got["done"], False)
        self.assertEqual(got["hint"], "still running; call wait again")
        self.assertEqual(got["running"], ["a", "b"])

    def test_cmd_wait_polls_every_poll_interval_until_the_summary_appears(self):
        rundir, _ = self._run()

        def write(_s):
            (rundir / "supervisor.pid").write_text("1")
            self._seal(rundir, {"ok": True})

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), mock.patch.object(atlas_crew.time, "sleep", side_effect=write) as sl:
            code = atlas_crew.cmd_wait(types.SimpleNamespace(root=str(self.root), run="r1", timeout=60))
        self.assertEqual(code, 0)
        self.assertEqual(sl.call_args.args, (atlas_crew.POLL_S,))

    def test_cmd_kill_terminates_recorded_pids_and_the_tmux_session(self):
        rundir, _ = self._run(tmux=True)
        (rundir / "pid").mkdir()
        (rundir / "pid" / "a").write_text("111")
        (rundir / "pid" / "b").write_text("not a pid")
        (rundir / "pid" / "c").write_text("333")
        sent = []

        def fake_kill(pid, sig):
            sent.append((pid, sig))
            if pid == 333:
                raise ProcessLookupError()

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), mock.patch.object(atlas_crew.os, "kill", fake_kill), mock.patch.object(
            atlas_crew, "_tmux"
        ) as tm, mock.patch.object(atlas_crew, "_is_ours", return_value=True):  # the fake pids stand for this run's
            code = atlas_crew.cmd_kill(types.SimpleNamespace(root=str(self.root), run="r1"))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(buf.getvalue()), {"ok": True, "killed": ["a"]})
        self.assertEqual(sorted(sent), [(111, atlas_crew.signal.SIGTERM), (333, atlas_crew.signal.SIGTERM)])
        tm.assert_called_once_with("kill-session", "-t", "sess")

    def test_cmd_kill_without_tmux_leaves_tmux_alone(self):
        self._run(tmux=False)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), mock.patch.object(atlas_crew, "_tmux") as tm:
            code = atlas_crew.cmd_kill(types.SimpleNamespace(root=str(self.root), run="r1"))
        self.assertEqual((code, json.loads(buf.getvalue())), (0, {"ok": True, "killed": []}))
        tm.assert_not_called()


class WorkerEnvAndTestFiles(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def _plan(self, **extra):
        return {
            "workers": [
                {"name": "a", "owns": ["a.py", "pkg/a2.py"], "task": "t", "needs": ["b"], "check": "chk", "unit_check": "uc"},
                {"name": "b", "owns": ["b.py"], "task": "t", "needs": ["c"]},
                {"name": "c", "owns": ["c.py"], "task": "t", "needs": ["a"]},
            ],
            **extra,
        }

    def test_worker_env_values(self):
        rundir = self.root / "run-1"
        (rundir / "stubs" / "pkg").mkdir(parents=True)
        (rundir / "stubs" / "a.py").write_text("stub")
        plan = self._plan()
        with mock.patch.dict(os.environ, {"PATH": "/usr/bin", "KEEP_ME": "1", "CMUX_X": "1", "ATLAS_WORKER_Y": "1", "TMUX": "t"}):
            env = atlas_crew.worker_env(rundir, plan, plan["workers"][0], "/the/root")
        self.assertEqual(env["KEEP_ME"], "1")
        for gone in ("CMUX_X", "ATLAS_WORKER_Y", "TMUX"):
            self.assertNotIn(gone, env)
        self.assertEqual(env["ATLAS_IRC_DIR"], str(rundir / "irc"))
        self.assertEqual(env["ATLAS_IRC_NICK"], "a")
        self.assertEqual(env["ATLAS_CREW_ROOT"], "/the/root")
        self.assertEqual(json.loads(env["ATLAS_CREW_OWNS"]), ["a.py", "pkg/a2.py"])
        self.assertEqual(
            env["ATLAS_CREW_STAGE"], str(atlas_crew._stage_dir("/the/root", "run-1", "a"))
        )
        self.assertEqual(
            json.loads(env["ATLAS_CREW_OWNERS"]),
            {"a.py": "a", "pkg/a2.py": "a", "b.py": "b", "c.py": "c"},
        )
        self.assertEqual(json.loads(env["ATLAS_CREW_STUBS"]), {"a.py": str(rundir / "stubs" / "a.py")})
        self.assertEqual(env["ATLAS_CREW_CHECK"], "chk")
        self.assertEqual(env["ATLAS_CREW_NEEDS"], "b")
        self.assertEqual(env["ATLAS_CREW_NEEDS_ALL"], "b c")
        self.assertEqual(json.loads(env["ATLAS_CREW_PEER_OWNS"]), {"b": ["b.py"], "c": ["c.py"]})
        self.assertEqual(env["ATLAS_CREW_STUB_DIR"], str(rundir / "stubs"))
        self.assertEqual(env["ATLAS_CREW_UNIT_CHECK"], "uc")
        self.assertEqual(env["ATLAS_CREW_WORKER"], "a")
        self.assertEqual(env["PATH"], f"{rundir / 'bin'}{os.pathsep}/usr/bin")

    def test_worker_env_max_blocks_default_and_override(self):
        plan = self._plan()
        env = atlas_crew.worker_env(self.root, plan, plan["workers"][1], "/r")
        self.assertEqual(env["ATLAS_CREW_MAX_BLOCKS"], "3")
        self.assertEqual(env["ATLAS_CREW_CHECK"], "")
        self.assertEqual(env["ATLAS_CREW_UNIT_CHECK"], "")
        plan = self._plan(max_blocks=7)
        env = atlas_crew.worker_env(self.root, plan, plan["workers"][1], "/r")
        self.assertEqual(env["ATLAS_CREW_MAX_BLOCKS"], "7")
        plan = self._plan(max_blocks=0)
        env = atlas_crew.worker_env(self.root, plan, plan["workers"][1], "/r")
        self.assertEqual(env["ATLAS_CREW_MAX_BLOCKS"], "3")

    def test_worker_test_files_expands_globs_and_keeps_only_existing_files(self):
        (self.root / "t").mkdir()
        for f in ("t/test_a.py", "t/test_b.py", "plain.py", "t/readme.md"):
            (self.root / f).write_text("x")
        (self.root / "adir").mkdir()
        w = {"tests": ["t/test_*.py", "plain.py", "missing.py", "adir", "", None]}
        self.assertEqual(
            atlas_crew._worker_test_files(w, self.root), {"t/test_a.py", "t/test_b.py", "plain.py"}
        )
        self.assertEqual(atlas_crew._worker_test_files({}, self.root), set())
        self.assertEqual(atlas_crew._worker_test_files({"tests": ["t/test_?.py"]}, self.root), {"t/test_a.py", "t/test_b.py"})
        self.assertEqual(atlas_crew._worker_test_files({"tests": ["t/test_[a].py"]}, self.root), {"t/test_a.py"})

    def test_worker_test_files_survives_bad_patterns(self):
        (self.root / "ok.py").write_text("x")
        w = {"tests": ["/abs/*.py", "ok.py"]}
        self.assertEqual(atlas_crew._worker_test_files(w, self.root), {"ok.py"})

    def test_known_test_files_is_the_sorted_union(self):
        for f in ("z.py", "a.py"):
            (self.root / f).write_text("x")
        plan = {"workers": [{"tests": ["z.py"]}, {"tests": ["a.py", "z.py"]}, {}]}
        self.assertEqual(atlas_crew._known_test_files(plan, self.root), ["a.py", "z.py"])
        self.assertEqual(atlas_crew._known_test_files({}, self.root), [])

    def test_shard_files_balances_by_size_and_drops_empty_shards(self):
        sizes = {"big.py": 100, "mid.py": 60, "s1.py": 30, "s2.py": 30, "tiny.py": 1}
        for f, n in sizes.items():
            (self.root / f).write_text("x" * n)
        self.assertEqual(
            atlas_crew._shard_files(list(sizes), self.root, 2),
            [["big.py", "tiny.py"], ["mid.py", "s1.py", "s2.py"]],
        )
        self.assertEqual(atlas_crew._shard_files(["big.py"], self.root, 4), [["big.py"]])
        self.assertEqual(atlas_crew._shard_files(["big.py", "mid.py"], self.root, 0), [["big.py", "mid.py"]])
        self.assertEqual(atlas_crew._shard_files([], self.root, 3), [])

    def test_shard_files_treats_unreadable_files_as_size_zero(self):
        (self.root / "real.py").write_text("x" * 10)
        got = atlas_crew._shard_files(["ghost_b.py", "real.py", "ghost_a.py"], self.root, 2)
        self.assertEqual(got, [["real.py"], ["ghost_a.py", "ghost_b.py"]])


class MutationSurvivorKillTests(unittest.TestCase):
    """Round-2 mutation survivors in atlas_crew: each test pins one exact value."""

    def test_self_cmd_leads_with_the_running_interpreter_else_python3(self):
        with mock.patch.object(sys, "executable", "/opt/py/bin/python"):
            self.assertEqual(
                shlex.split(atlas_crew._self_cmd("worker", "--name", "x"))[:1], ["/opt/py/bin/python"]
            )
        with mock.patch.object(sys, "executable", ""):
            self.assertEqual(shlex.split(atlas_crew._self_cmd("worker"))[0], "python3")

    def test_local_deps_resolves_double_dot_relative_import_one_package_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pkg" / "sub").mkdir(parents=True)
            (root / "pkg" / "sub" / "a.py").write_text("from .. import b\n")
            rels = ["pkg/sub/a.py", "pkg/b.py", "pkg/sub/b.py"]
            self.assertEqual(atlas_crew._local_deps("pkg/sub/a.py", rels, root), ["pkg/b.py"])

    def test_save_stubs_creates_nested_dirs_and_tolerates_a_shared_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "proj"
            (root / "pkg" / "sub").mkdir(parents=True)
            (root / "pkg" / "sub" / "a.py").write_text("A = 1\n")
            (root / "pkg" / "sub" / "b.py").write_text("B = 2\n")
            plan = {"workers": [{"name": "a", "owns": ["pkg/sub/a.py"]}, {"name": "b", "owns": ["pkg/sub/b.py"]}]}
            rd = Path(tmp) / "run"
            atlas_crew.save_stubs(rd, plan, str(root))
            self.assertEqual((rd / "stubs" / "pkg" / "sub" / "a.py").read_text(), "A = 1\n")
            self.assertEqual((rd / "stubs" / "pkg" / "sub" / "b.py").read_text(), "B = 2\n")

    def test_shard_files_counts_a_missing_file_as_zero_bytes_against_a_real_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "b.py").write_text("x")
            got = atlas_crew._shard_files(["b.py", "m1.py", "m2.py", "m3.py"], root, 2)
            self.assertEqual(got, [["b.py"], ["m1.py", "m2.py", "m3.py"]])

    def test_worker_subcommand_defaults_round_nice_and_delay_to_zero(self):
        args = atlas_crew.parser().parse_args(["worker", "--rundir", "r", "--name", "n"])
        self.assertEqual((args.round, args.nice, args.delay), (0, 0, 0))


class UsageAndSummary(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def _result(self, **kw):
        base = {
            "type": "result",
            "total_cost_usd": 0.5,
            "num_turns": 2,
            "modelUsage": {
                "m1": {"inputTokens": 1, "cacheCreationInputTokens": 2, "cacheReadInputTokens": 4, "outputTokens": 8},
                "m2": {"inputTokens": 10, "outputTokens": 20},
            },
        }
        base.update(kw)
        return json.dumps(base)

    def test_usage_of_empty_and_missing_logs_are_all_zero(self):
        zero = {"input": 0, "cache_write": 0, "cache_read": 0, "output": 0, "cost_usd": 0.0, "turns": 0, "results": 0, "total": 0, "cost_known": False}
        log = self.root / "empty.log"
        log.write_text("")
        self.assertEqual(atlas_crew.usage_of(log), zero)
        self.assertEqual(atlas_crew.usage_of(self.root / "missing.log"), zero)

    def test_usage_of_sums_models_and_keeps_the_last_cumulative_result(self):
        log = self.root / "w.log"
        log.write_text(
            "\n".join(
                [
                    '{"type":"assistant"}',
                    "not json at all",
                    self._result(total_cost_usd=0.1, num_turns=1, modelUsage={"m": {"inputTokens": 99}}),
                    '{"type": "result", broken',
                    self._result(),
                ]
            )
        )
        got = atlas_crew.usage_of(log)
        self.assertEqual(
            got,
            {"input": 11, "cache_write": 2, "cache_read": 4, "output": 28, "cost_usd": 0.5, "turns": 3, "results": 2, "total": 45, "cost_known": True},
        )

    def _assistant(self, mid, **usage):
        u = {"input_tokens": 3, "output_tokens": 5, "cache_read_input_tokens": 7, "cache_creation_input_tokens": 1}
        u.update(usage)
        return json.dumps({"type": "assistant", "message": {"id": mid, "usage": u}})

    def test_usage_of_no_result_event_has_unknown_cost(self):
        log = self.root / "stopped.log"
        log.write_text(self._assistant("m1") + "\n" + self._assistant("m2") + "\n")
        got = atlas_crew.usage_of(log)
        self.assertEqual((got["results"], got["turns"], got["total"], got["cost_usd"]), (0, 2, 32, 0.0))
        self.assertIs(got["cost_known"], False)

    def test_usage_of_result_event_has_known_cost(self):
        log = self.root / "done.log"
        log.write_text(self._assistant("m1") + "\n" + self._result(total_cost_usd=0.012) + "\n")
        got = atlas_crew.usage_of(log)
        self.assertEqual(got["cost_usd"], 0.012)
        self.assertIs(got["cost_known"], True)

    def test_summarize_flags_incomplete_cost_when_a_claude_worker_has_no_result(self):
        rundir, meta = self._summary_setup()
        for f in (rundir / "logs").glob("*.log"):
            f.unlink()
        (rundir / "logs" / "a.log").write_text(self._api_init() + self._result(total_cost_usd=0.25, num_turns=1) + "\n")
        (rundir / "logs" / "b.log").write_text(self._api_init() + self._assistant("m1") + "\n")
        with mock.patch.object(atlas_crew.atlas_irc, "history", return_value=[]):
            out = atlas_crew.summarize(rundir, meta, 2, 0, "")
        a, b = out["workers"]
        self.assertEqual((a["cost_usd"], a["cost_known"]), (0.25, True))
        self.assertEqual((b["cost_usd"], b["cost_known"]), (None, False))
        self.assertIs(out["tokens_workers"]["cost_complete"], False)
        self.assertIsNone(out["tokens_workers"]["cost_usd"])
        self.assertGreater(b["tokens"], 0)

    def test_usage_of_tolerates_null_fields_and_rounds_cost(self):
        log = self.root / "w.log"
        log.write_text(self._result(total_cost_usd=None, num_turns=None, modelUsage=None) + "\n")
        got = atlas_crew.usage_of(log)
        self.assertEqual((got["cost_usd"], got["turns"], got["results"], got["total"]), (0.0, 0, 1, 0))
        log.write_text(self._result(total_cost_usd=0.123456789) + "\n")
        self.assertEqual(atlas_crew.usage_of(log)["cost_usd"], 0.1235)

    def test_irc_stats_counts_each_message_kind(self):
        recs = [
            {"from": "a", "to": "#t", "text": "READY a: f()"},
            {"from": "a", "to": "b", "text": "question"},
            {"from": "b", "to": "a", "text": "READY b", "via": "irc"},
            {"from": "a", "to": "#t", "kind": "done", "text": "DONE"},
            {"from": "lead", "to": "a", "text": "hi"},
            {"from": "a", "to": "lead", "text": "yo"},
            {"from": "a", "to": None, "text": None},
        ]
        with mock.patch.object(atlas_crew.atlas_irc, "history", return_value=recs):
            got = atlas_crew.irc_stats(self.root, ["a", "b"])
        self.assertEqual(
            got,
            {"messages": 7, "from_workers": 3, "direct_worker_to_worker": 2, "ready": 2, "human_or_irc_client": 1},
        )

    @staticmethod
    def _api_init():
        # dollars count only for a worker billed per token: the init event names its API key source
        return json.dumps({"type": "system", "subtype": "init", "apiKeySource": "ANTHROPIC_API_KEY"}) + "\n"

    def _summary_setup(self, ex=None):
        rundir = self.root / "run"
        (rundir / "logs").mkdir(parents=True)
        (rundir / "irc" / "stop").mkdir(parents=True)
        (rundir / "exit").mkdir()
        (rundir / "logs" / "a.log").write_text(self._api_init() + self._result() + "\n")
        (rundir / "logs" / "a.r1.log").write_text(self._api_init() + self._result(total_cost_usd=0.25, num_turns=1) + "\n")
        (rundir / "logs" / "ab.log").write_text(self._api_init() + self._result() + "\n")
        (rundir / "irc" / "stop" / "a.json").write_text('{"blocks": 2, "passed": true}')
        (rundir / "exit" / "a.r0.json").write_text('{"exit": 7, "wall_s": 12.5}')
        meta = {"run_id": "run", "started": time.time() - 100, "plan": {"workers": [{"name": "a"}, {"name": "b"}], "check": "pytest"}}
        return rundir, meta

    def test_summarize_aggregates_workers_and_totals(self):
        rundir, meta = self._summary_setup()
        with mock.patch.object(atlas_crew.atlas_irc, "history", return_value=[]):
            out = atlas_crew.summarize(rundir, meta, 2, 0, "x" * 500)
        # a exited 7 and b left no exit and no DONE: the run is red though the check is green
        self.assertIs(out["ok"], False)
        self.assertEqual([(w["name"], w["exit"]) for w in out["failed_workers"]], [("a", 7), ("b", None)])
        self.assertEqual((out["run"], out["check"], out["check_exit"], out["rounds"]), ("run", "pytest", 0, 2))
        self.assertEqual(out["check_tail"], "x" * 200)
        self.assertGreaterEqual(out["wall_s"], 100.0)
        self.assertLess(out["wall_s"], 200.0)
        a, b = out["workers"]
        self.assertEqual(a["name"], "a")
        # a.log + a.r1.log + ab.log (the glob is a prefix match, so ab.log is counted too)
        self.assertEqual((a["exit"], a["wall_s"], a["gate_refusals"], a["own_check_passed"]), (7, 12.5, 2, True))
        self.assertEqual(a["turns"], 5)
        self.assertEqual(a["tokens"], 135)
        self.assertEqual(a["cost_usd"], 1.25)
        self.assertEqual(
            (b["name"], b["exit"], b["wall_s"], b["turns"], b["tokens"], b["cost_usd"], b["gate_refusals"], b["own_check_passed"]),
            ("b", None, None, 0, 0, None, None, None),
        )
        # b left no log, so no init event: not billed, no dollars
        self.assertEqual(out["tokens_workers"], {"total": 135, "cost_usd": 1.25, "cost_complete": True, "billing": "mixed"})
        self.assertEqual(out["transcripts"], str(rundir / "logs"))
        self.assertEqual(out["channel_log"], str(rundir / "irc" / "log.jsonl"))
        self.assertEqual(out["irc"]["messages"], 0)

    def test_summarize_failure_keeps_the_tail_of_a_longer_output(self):
        rundir, meta = self._summary_setup()
        with mock.patch.object(atlas_crew.atlas_irc, "history", return_value=[]):
            out = atlas_crew.summarize(rundir, meta, 1, 1, "y" * 900 + "TAIL")
        self.assertIs(out["ok"], False)
        self.assertEqual(len(out["check_tail"]), 800)
        self.assertTrue(out["check_tail"].endswith("TAIL"))

    def test_summarize_survives_a_corrupt_gate_file_and_no_logs_dir_entries(self):
        rundir, meta = self._summary_setup()
        (rundir / "irc" / "stop" / "a.json").write_text("{bad")
        with mock.patch.object(atlas_crew.atlas_irc, "history", return_value=[]):
            out = atlas_crew.summarize(rundir, meta, 1, 0, "")
        self.assertEqual((out["workers"][0]["gate_refusals"], out["workers"][0]["own_check_passed"]), (None, None))
        self.assertEqual(out["check_tail"], "")


class SupervisorFailureTests(unittest.TestCase):
    """The supervisor reports crashed, dead and killed workers, does not wait on exits after a green check,
    prints a runnable next command and stops the gateway it started."""

    def _rundir(self, tmp, names=("a",), check=None, fix_rounds=0, timeout=60, tmux=False):
        rundir = Path(tmp) / ".atlas/.run/crew/crew-t"
        (rundir / "exit").mkdir(parents=True)
        (rundir / "prompts").mkdir()
        atlas_irc.init_bus(rundir / "irc", "#crew-t", list(names), lead="lead")
        plan = {"workers": [{"name": n, "owns": [f"{n}.py"], "task": "t"} for n in names]}
        if check:
            plan["check"] = check
        meta = {"run_id": "crew-t", "root": str(tmp), "plan": plan, "tmux": tmux, "settings": "{}", "session": "atlas-crew-t",
                "started": time.time(), "fix_rounds": fix_rounds, "timeout": timeout}
        (rundir / "run.json").write_text(json.dumps(meta))
        for n in names:
            Path(tmp, f"{n}.py").write_text(n)
        return rundir, meta

    def _exit(self, rundir, name, code, rnd=0):
        (rundir / "exit" / f"{name}.r{rnd}.json").write_text(json.dumps({"exit": code, "wall_s": 1}))

    def test_a_fix_round_wait_ignores_a_stale_round_0_done(self):
        # fix rounds wait on exit files only (_wait_ready is round 0 only, before any fix message exists), so a
        # standing round-0 DONE cannot let the supervisor check before the fix-round worker has finished
        with tempfile.TemporaryDirectory() as tmp:
            rundir, _ = self._rundir(tmp)
            atlas_irc.post(rundir / "irc", "a", "#crew-t", "DONE a", kind="done")
            self._exit(rundir, "a", 0)
            self.assertFalse(atlas_crew._wait_round(rundir, ["a"], 1, time.time() + 0.8))

    # 1. summarize cannot hide a crashed worker
    def test_summary_is_not_ok_when_a_worker_exited_nonzero_and_names_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            rundir, meta = self._rundir(tmp, ("a", "b"))
            self._exit(rundir, "a", 0)
            self._exit(rundir, "b", 1)
            out = atlas_crew.summarize(rundir, meta, [], 0, "")
        self.assertIs(out["ok"], False)
        self.assertEqual([(w["name"], w["exit"]) for w in out["failed_workers"]], [("b", 1)])

    def test_summary_is_not_ok_when_a_worker_left_no_exit_and_no_done(self):
        with tempfile.TemporaryDirectory() as tmp:
            rundir, meta = self._rundir(tmp, ("a", "b"))
            self._exit(rundir, "a", 0)
            out = atlas_crew.summarize(rundir, meta, [], 0, "")
        self.assertIs(out["ok"], False)
        self.assertEqual([(w["name"], w["exit"]) for w in out["failed_workers"]], [("b", None)])

    def test_summary_stays_ok_when_every_worker_exited_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            rundir, meta = self._rundir(tmp, ("a", "b"))
            self._exit(rundir, "a", 0)
            self._exit(rundir, "b", 0)
            out = atlas_crew.summarize(rundir, meta, [], 0, "")
        self.assertIs(out["ok"], True)
        self.assertEqual(out["failed_workers"], [])

    def test_summary_final_exit_is_the_latest_fix_round(self):
        # a crashed in round 0, its fix round exited 0 and the check is green: the final exit counts
        with tempfile.TemporaryDirectory() as tmp:
            rundir, meta = self._rundir(tmp)
            self._exit(rundir, "a", 1)
            self._exit(rundir, "a", 0, rnd=1)
            out = atlas_crew.summarize(rundir, meta, [], 0, "")
        self.assertIs(out["ok"], True)
        self.assertEqual(out["workers"][0]["exit"], 0)

    def test_standing_verified_done_outranks_a_nonzero_or_pending_exit_but_is_reported(self):
        # decision: a worker whose DONE still stands and a green check mean the work is verified; its exit tail
        # (killed by the reaper, claude -p crash after the result) is a warning, not a red run
        with tempfile.TemporaryDirectory() as tmp:
            rundir, meta = self._rundir(tmp, ("a", "b"))
            for n in ("a", "b"):
                atlas_irc.post(rundir / "irc", n, "#crew-t", f"DONE {n}", kind="done")
            self._exit(rundir, "a", 137)
            out = atlas_crew.summarize(rundir, meta, [], 0, "")
        self.assertIs(out["ok"], True)
        self.assertEqual(out["failed_workers"], [])
        self.assertEqual(out["late_exits"], {"a": 137})
        self.assertEqual(out["pending_exits"], ["b"])

    def test_run_wait_exits_nonzero_when_a_worker_crashes_with_no_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            rundir, _ = self._rundir(tmp)
            self._exit(rundir, "a", 1)
            atlas_crew.cmd_supervise(types.SimpleNamespace(rundir=str(rundir)))
            self.assertEqual(atlas_crew._summary_rc(rundir / "summary.json"), 1)

    # 2. a dead worker is noticed in seconds
    def _gone_pid(self):
        p = subprocess.Popen(["true"])
        p.wait()
        return p.pid

    def test_a_worker_whose_wrapper_died_without_an_exit_file_counts_as_exited_137(self):
        with tempfile.TemporaryDirectory() as tmp:
            rundir, _ = self._rundir(tmp)
            (rundir / "wpid").mkdir()
            (rundir / "wpid" / "a.r0").write_text(str(self._gone_pid()))
            t0 = time.time()
            self.assertTrue(atlas_crew._wait_round(rundir, ["a"], 0, time.time() + 20))
            self.assertLess(time.time() - t0, 3)
            ex = atlas_crew._exited(rundir, "a", 0)
        assert ex is not None
        self.assertEqual(ex["exit"], 137)
        self.assertTrue(ex["died"])

    def test_a_dead_worker_ends_the_ready_wait_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            rundir, _ = self._rundir(tmp)
            (rundir / "wpid").mkdir()
            (rundir / "wpid" / "a.r0").write_text(str(self._gone_pid()))
            t0 = time.time()
            self.assertTrue(atlas_crew._wait_ready(rundir, ["a"], 0, time.time() + 20))
            self.assertLess(time.time() - t0, 3)

    def test_a_live_wrapper_is_not_declared_dead(self):
        with tempfile.TemporaryDirectory() as tmp:
            rundir, _ = self._rundir(tmp)
            (rundir / "wpid").mkdir()
            (rundir / "wpid" / "a.r0").write_text(str(os.getpid()))
            self.assertFalse(atlas_crew._wait_round(rundir, ["a"], 0, time.time() + 1.2))
            self.assertIsNone(atlas_crew._exited(rundir, "a", 0))

    def test_a_wrapper_that_never_started_is_dead_after_the_launch_grace(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(atlas_crew, "LAUNCH_GRACE_S", 0.5):
            rundir, _ = self._rundir(tmp)
            (rundir / "launched").mkdir()
            (rundir / "launched" / "a.r0").write_text(str(time.time()))
            self.assertTrue(atlas_crew._wait_round(rundir, ["a"], 0, time.time() + 10))
            ex = atlas_crew._exited(rundir, "a", 0)
            assert ex is not None
            self.assertEqual(ex["exit"], 137)

    def test_worker_records_its_own_pid_before_anything_else(self):
        with tempfile.TemporaryDirectory() as tmp:
            rundir, _ = self._rundir(tmp)
            (rundir / "prompts" / "a.md").write_text("p")
            args = types.SimpleNamespace(rundir=str(rundir), name="a", round=0, nice=0, delay=0, no_hold=True)
            with mock.patch.object(atlas_crew.subprocess, "Popen", side_effect=FileNotFoundError), \
                 mock.patch.dict(os.environ, {"ATLAS_CREW_TMUX": "off"}):
                atlas_crew.cmd_worker(args)
            self.assertEqual((rundir / "wpid" / "a.r0").read_text(), str(os.getpid()))

    def test_a_failed_tmux_new_window_is_a_launch_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            rundir, meta = self._rundir(tmp, tmux=True)
            bad = subprocess.CompletedProcess(["tmux"], 1, "", "no server running")
            with mock.patch.object(atlas_crew, "_tmux", return_value=bad):
                err = atlas_crew._launch(meta, rundir, "a", 0, "true")
            ex = atlas_crew._exited(rundir, "a", 0)
        self.assertIn("no server running", err or "")
        assert ex is not None
        self.assertNotEqual(ex["exit"], 0)
        self.assertIn("no server running", ex["launch_error"])

    # 3. kill stops the supervisor and no fix round starts after it
    def _start_supervisor(self, rundir):
        return subprocess.Popen([sys.executable, str(Path(atlas_crew.__file__).resolve()), "supervise", "--rundir", str(rundir)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

    def test_kill_stops_the_supervisor_and_the_summary_says_killed(self):
        with tempfile.TemporaryDirectory() as tmp:
            rundir, _ = self._rundir(tmp, check="false", fix_rounds=2)
            sup = self._start_supervisor(rundir)
            try:
                for _ in range(100):
                    if (rundir / "supervisor.pid").exists():
                        break
                    time.sleep(0.05)
                self.assertTrue((rundir / "supervisor.pid").exists(), "the supervisor records its pid")
                with contextlib.redirect_stdout(io.StringIO()):
                    atlas_crew.cmd_kill(types.SimpleNamespace(root=tmp, run="crew-t"))
                try:
                    sup.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.fail("the supervisor is still running after kill")
            finally:
                if sup.poll() is None:
                    sup.kill()
                    sup.wait()
            summary = json.loads((rundir / "summary.json").read_text())
        self.assertIs(summary["ok"], False)
        self.assertIs(summary["killed"], True)

    def test_supervisor_starts_no_fix_round_after_the_kill_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            rundir, _ = self._rundir(tmp, check="echo boom >&2; exit 1", fix_rounds=2)
            self._exit(rundir, "a", 0)
            (rundir / "killed").write_text("1")
            with mock.patch.object(atlas_crew, "_launch") as launch:
                atlas_crew.cmd_supervise(types.SimpleNamespace(rundir=str(rundir)))
            launch.assert_not_called()
            self.assertEqual(list((rundir / "prompts").glob("*.fix*.md")), [])
            summary = json.loads((rundir / "summary.json").read_text())
        self.assertIs(summary["ok"], False)
        self.assertIs(summary["killed"], True)

    # 4. a green check ends the run without waiting for exit tails
    def test_summary_is_written_at_once_after_a_green_check_and_exits_are_reaped_after(self):
        with tempfile.TemporaryDirectory() as tmp:
            rundir, _ = self._rundir(tmp, ("a", "b"), check="true")
            for n in ("a", "b"):
                atlas_irc.post(rundir / "irc", n, "#crew-t", f"DONE {n}", kind="done")
            self._exit(rundir, "a", 0)
            t = threading.Thread(target=atlas_crew.cmd_supervise, args=(types.SimpleNamespace(rundir=str(rundir)),))
            t.start()
            try:
                t0 = time.time()
                while not (rundir / "summary.json").exists() and time.time() - t0 < 4:
                    time.sleep(0.05)
                early = (rundir / "summary.json").exists()
                first = json.loads((rundir / "summary.json").read_text()) if early else {}
            finally:
                self._exit(rundir, "b", 1)  # b's exit tail arrives late and nonzero
                t.join(15)
            final = json.loads((rundir / "summary.json").read_text())
        self.assertTrue(early, "summary must not wait for worker exits after a green check")
        self.assertIs(first["ok"], True)
        self.assertEqual(first["pending_exits"], ["b"])
        self.assertIs(final["ok"], True)  # b held a verified DONE: reported, not red
        self.assertEqual(final["late_exits"], {"b": 1})
        self.assertEqual(final["pending_exits"], [])
        self.assertTrue(final["rounds"][0]["all_exited"])

    # 2. the first published ok-true never flips
    def test_early_green_summary_stops_a_running_done_worker_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            rundir, _ = self._rundir(tmp, ("a", "b"), check="true")
            for n in ("a", "b"):
                atlas_irc.post(rundir / "irc", n, "#crew-t", f"DONE {n}", kind="done")
            self._exit(rundir, "a", 0)
            # b's "claude": still alive after its DONE, edits its owned file 2 s later
            code = f"import time; time.sleep(2); open({str(Path(tmp, 'b.py'))!r}, 'w').write('late edit'); time.sleep(60)"
            proc = subprocess.Popen([sys.executable, "-c", code, "--name", "crew-t-b"], start_new_session=True)
            (rundir / "pid").mkdir()
            (rundir / "pid" / "b").write_text(str(proc.pid))
            t = threading.Thread(target=atlas_crew.cmd_supervise, args=(types.SimpleNamespace(rundir=str(rundir)),))
            t.start()
            try:
                t0 = time.time()
                while not (rundir / "summary.json").exists() and time.time() - t0 < 6:
                    time.sleep(0.05)
                first = json.loads((rundir / "summary.json").read_text())
                try:
                    proc.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    self.fail("b's process was still running when the green summary was published")
                time.sleep(2.5)
                self.assertEqual(Path(tmp, "b.py").read_text(), "b")
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
                self._exit(rundir, "b", 0)
                t.join(15)
            final = json.loads((rundir / "summary.json").read_text())
        self.assertIs(first["ok"], True)
        self.assertIs(final["ok"], True)
        self.assertEqual(final["rounds"][0]["check_exit"], 0)

    # 2b. a DONE that no longer matches the files is not verified work
    def _stale_done(self, tmp, unit, after):
        rundir, meta = self._rundir(tmp, check="true")
        meta["plan"]["workers"][0]["unit_check"] = unit
        (rundir / "run.json").write_text(json.dumps(meta))
        Path(tmp, "a.py").write_text("x = 1\n")
        dig = atlas_irc._owned_digest(tmp, ["a.py"])
        atlas_irc.post(rundir / "irc", "a", "#crew-t", "DONE a", kind="done", extra={"digest": dig})
        Path(tmp, "a.py").write_text(after)  # edited after the DONE (the worker was then stopped)
        self._exit(rundir, "a", 0)
        atlas_crew.cmd_supervise(types.SimpleNamespace(rundir=str(rundir)))
        return json.loads((rundir / "summary.json").read_text())

    def test_done_whose_files_changed_and_whose_check_fails_is_a_failed_worker(self):
        with tempfile.TemporaryDirectory() as tmp:
            unit = f"{shlex.quote(sys.executable)} -c 'import a; assert a.x == 1'"
            summary = self._stale_done(tmp, unit, "")
        self.assertIs(summary["ok"], False)
        self.assertEqual([w["name"] for w in summary["failed_workers"]], ["a"])
        self.assertIn("DONE", summary["failed_workers"][0]["why"])

    def test_done_whose_files_changed_without_a_check_to_rerun_is_a_failed_worker(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = self._stale_done(tmp, "", "x = 2\n")
        self.assertIs(summary["ok"], False)
        self.assertEqual([w["name"] for w in summary["failed_workers"]], ["a"])

    def test_done_whose_files_changed_but_whose_check_still_passes_stays_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = self._stale_done(tmp, f"echo x >> {tmp}/unit.txt", "x = 2\n")
            self.assertEqual(Path(tmp, "unit.txt").read_text().count("x"), 1)
        self.assertIs(summary["ok"], True)

    def test_a_current_done_does_not_rerun_the_unit_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = self._stale_done(tmp, f"echo x >> {tmp}/unit.txt", "x = 1\n")
            self.assertFalse(Path(tmp, "unit.txt").exists())
        self.assertIs(summary["ok"], True)

    # 3. kill leaves a finished run alone
    def test_kill_on_a_finished_run_leaves_the_summary_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            rundir, _ = self._rundir(tmp)
            (rundir / "summary.json").write_text('{"ok": true, "run": "crew-t"}')
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = atlas_crew.cmd_kill(types.SimpleNamespace(root=tmp, run="crew-t"))
            self.assertEqual(json.loads((rundir / "summary.json").read_text()), {"ok": True, "run": "crew-t"})
            self.assertFalse((rundir / "killed").exists())
        self.assertEqual(code, 0)
        self.assertIs(json.loads(buf.getvalue())["already_finished"], True)

    # 4. a claude process group dies with its worker
    def _claude(self, rundir, name="a"):
        """A stand-in claude: its own process group, one child, run id on its command line."""
        pf = rundir / "child.pid"
        code = ("import subprocess, sys, time; c = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
                "open(sys.argv[1], 'w').write(str(c.pid)); time.sleep(60)")
        proc = subprocess.Popen([sys.executable, "-c", code, str(pf), "crew-t"], start_new_session=True)
        for _ in range(100):
            if pf.exists() and pf.read_text():
                break
            time.sleep(0.05)
        (rundir / "pid").mkdir(exist_ok=True)
        (rundir / "pid" / name).write_text(str(proc.pid))
        return proc, int(pf.read_text())

    def _reap_claude(self, proc, child):
        for pid in (proc.pid, child):
            try:
                os.killpg(pid, 9) if pid == proc.pid else os.kill(pid, 9)
            except OSError:
                pass
        proc.wait()

    def test_a_dead_wrapper_takes_its_claude_process_group_with_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            rundir, _ = self._rundir(tmp)
            proc, child = self._claude(rundir)
            try:
                (rundir / "wpid").mkdir()
                (rundir / "wpid" / "a.r0").write_text(str(self._gone_pid()))
                self.assertTrue(atlas_crew._wait_round(rundir, ["a"], 0, time.time() + 20))
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.fail("the dead worker's claude is still running")
                end = time.time() + 3  # the group's kill reaches the child on its own schedule, not with the parent's exit
                while atlas_crew._pid_alive(child) and time.time() < end:
                    time.sleep(0.02)
                self.assertFalse(atlas_crew._pid_alive(child), "claude's child is still running")
            finally:
                self._reap_claude(proc, child)

    def test_kill_takes_the_whole_claude_process_group(self):
        with tempfile.TemporaryDirectory() as tmp:
            rundir, _ = self._rundir(tmp)
            proc, child = self._claude(rundir)
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    atlas_crew.cmd_kill(types.SimpleNamespace(root=tmp, run="crew-t"))
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.fail("claude is still running after kill")
                time.sleep(0.2)
                self.assertFalse(atlas_crew._pid_alive(child), "claude's child survived kill")
            finally:
                self._reap_claude(proc, child)

    def test_kill_between_the_launch_and_the_pid_file_still_stops_claude(self):
        with tempfile.TemporaryDirectory() as tmp:
            rundir, _ = self._rundir(tmp)
            (rundir / "prompts" / "a.md").write_text("p")
            fake = Path(tmp, "bin", "claude")
            fake.parent.mkdir()
            fake.write_text(f"#!/bin/sh\nsleep 300 &\necho $! > {tmp}/child.pid\nwait\n")
            fake.chmod(0o755)
            scripts = str(Path(atlas_crew.__file__).resolve().parent)
            driver = (
                f"import sys, time, types; sys.path.insert(0, {scripts!r}); import atlas_crew\n"
                "orig = atlas_crew._hand_terminal\n"
                "def slow(*a, **k):\n    time.sleep(3)\n    return orig(*a, **k)\n"  # the window before the pid file is written
                "atlas_crew._hand_terminal = slow\n"
                f"atlas_crew.cmd_worker(types.SimpleNamespace(rundir={str(rundir)!r}, name='a', round=0, nice=0, delay=0, no_hold=True))\n"
            )
            env = {**os.environ, "PATH": f"{fake.parent}{os.pathsep}{os.environ['PATH']}"}
            wrapper = subprocess.Popen([sys.executable, "-c", driver], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            child = None
            try:
                pf = Path(tmp, "child.pid")
                for _ in range(100):
                    if pf.exists() and pf.read_text().strip():
                        break
                    time.sleep(0.05)
                child = int(pf.read_text())
                time.sleep(1.0)
                self.assertFalse((rundir / "pid" / "a").exists(), "the test missed the window")
                wrapper.send_signal(signal.SIGTERM)
                wrapper.wait(timeout=15)
                for _ in range(50):
                    if not atlas_crew._pid_alive(child):
                        break
                    time.sleep(0.1)
                self.assertFalse(atlas_crew._pid_alive(child), "claude's child survived a kill before the pid file existed")
                self.assertTrue((rundir / "exit" / "a.r0.json").exists(), "no exit record after the stop")
            finally:
                wrapper.kill()
                wrapper.wait()
                if child:
                    with contextlib.suppress(OSError):
                        os.kill(child, signal.SIGKILL)

    def test_worker_starts_claude_in_its_own_process_group(self):
        with tempfile.TemporaryDirectory() as tmp:
            rundir, _ = self._rundir(tmp)
            (rundir / "prompts" / "a.md").write_text("p")
            args = types.SimpleNamespace(rundir=str(rundir), name="a", round=0, nice=0, delay=0, no_hold=True)
            with mock.patch.object(atlas_crew.subprocess, "Popen", side_effect=FileNotFoundError) as po:
                atlas_crew.cmd_worker(args)
        kw = po.call_args.kwargs
        self.assertFalse(kw.get("start_new_session"), "a new session leaves claude out of the pane's foreground group")
        self.assertTrue(kw.get("process_group") == 0 or kw.get("preexec_fn") is os.setpgrp)

    # 5. the printed next command runs
    def test_run_prints_a_next_command_that_runs(self):
        with tempfile.TemporaryDirectory(prefix="a b ") as tmp:
            Path(tmp, "p.json").write_text(json.dumps({"workers": [{"name": "z", "owns": ["z.py"], "task": "t"}]}))
            buf = io.StringIO()
            with mock.patch.dict(os.environ, {"ATLAS_CREW_TMUX": "off"}), mock.patch.object(atlas_crew, "_launch", lambda *x: None), \
                 mock.patch.object(atlas_crew.subprocess, "Popen"), contextlib.redirect_stdout(buf):
                atlas_crew.cmd_run(types.SimpleNamespace(plan=str(Path(tmp, "p.json")), root=tmp, run_id="crew-n", model=None, effort=None,
                                                         fix_rounds=0, timeout=60, no_tmux=True, wait=0, spec=None, files=None, session="s"))
            nxt = json.loads(buf.getvalue().strip().splitlines()[-1])["next"]
            argv = shlex.split(nxt)
            self.assertEqual(argv[0], sys.executable)
            self.assertTrue(Path(argv[1]).is_absolute() and Path(argv[1]).is_file(), argv[1])
            self.assertEqual(argv[2:], ["wait", "--run", "crew-n", "--root", os.path.realpath(tmp)])
            r = subprocess.run(["bash", "-c", nxt + " --timeout 0"], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)  # 3: run exists, still running

    # 6. the no-tmux gateway is recorded and stopped
    def test_run_records_the_gateway_pid_it_started(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "p.json").write_text(json.dumps({"workers": [{"name": "z", "owns": ["z.py"], "task": "t"}]}))
            pids = iter([4242, 4343])
            with mock.patch.dict(os.environ, {"ATLAS_CREW_TMUX": "off"}), mock.patch.object(atlas_crew, "_launch", lambda *x: None), \
                 mock.patch.object(atlas_crew.subprocess, "Popen", side_effect=lambda *a, **k: types.SimpleNamespace(pid=next(pids))), \
                 contextlib.redirect_stdout(io.StringIO()):
                atlas_crew.cmd_run(types.SimpleNamespace(plan=str(Path(tmp, "p.json")), root=tmp, run_id="crew-g", model=None, effort=None,
                                                         fix_rounds=0, timeout=60, no_tmux=True, wait=0, spec=None, files=None, session="s"))
            rundir = Path(tmp, ".atlas/.run/crew/crew-g")
            self.assertEqual((rundir / "gateway.pid").read_text(), "4242")

    def _gateway(self, rundir):
        gw = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", str(rundir / "irc")], start_new_session=True)
        (rundir / "gateway.pid").write_text(str(gw.pid))
        return gw

    def test_supervisor_stops_the_gateway_at_run_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            rundir, _ = self._rundir(tmp)
            self._exit(rundir, "a", 0)
            gw = self._gateway(rundir)
            try:
                atlas_crew.cmd_supervise(types.SimpleNamespace(rundir=str(rundir)))
                try:
                    gw.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.fail("the gateway is still running after the run ended")
            finally:
                if gw.poll() is None:
                    gw.kill()
                    gw.wait()

    def test_kill_stops_the_gateway(self):
        with tempfile.TemporaryDirectory() as tmp:
            rundir, _ = self._rundir(tmp)
            gw = self._gateway(rundir)
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    atlas_crew.cmd_kill(types.SimpleNamespace(root=tmp, run="crew-t"))
                try:
                    gw.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.fail("the gateway is still running after kill")
            finally:
                if gw.poll() is None:
                    gw.kill()
                    gw.wait()

    def test_a_recycled_gateway_pid_is_not_signalled(self):
        with tempfile.TemporaryDirectory() as tmp:
            rundir, _ = self._rundir(tmp)
            other = subprocess.Popen(["sleep", "60"], start_new_session=True)  # not this run's gateway
            try:
                (rundir / "gateway.pid").write_text(str(other.pid))
                atlas_crew._stop_pidfile(rundir / "gateway.pid", str(rundir / "irc"))
                time.sleep(0.3)
                self.assertIsNone(other.poll())
            finally:
                other.kill()
                other.wait()


TMUX = shutil.which("tmux")


@unittest.skipUnless(TMUX, "tmux is not installed")
class SealedRunLiveTests(unittest.TestCase):
    """A real `atlas_crew.py run` (fake claude on PATH, real supervisor) publishes a summary `wait` verifies."""

    def _engine(self, tmp, *args, env_extra=None):
        fake = Path(tmp, "bin", "claude")
        if not fake.exists():
            fake.parent.mkdir()
            fake.write_text(f"#!/bin/sh\necho ok > {tmp}/proj/z.py\necho '{{\"type\":\"result\",\"is_error\":false}}'\n")
            fake.chmod(0o755)
        env = {**os.environ, "ATLAS_CREW_TMUX": "off", "PATH": f"{fake.parent}{os.pathsep}{os.environ['PATH']}",
               **(env_extra or {})}
        r = subprocess.run([sys.executable, str(Path(atlas_crew.__file__).resolve()), *args], capture_output=True, text=True,
                           env=env, timeout=120, cwd=tmp)
        return r.returncode, r.stdout

    def _launch(self, tmp, env_extra=None, wait="60", run_id="crew-live"):
        Path(tmp, "proj").mkdir(exist_ok=True)
        plan = {"goal": "g", "check": "test -f z.py", "workers": [{"name": "zed", "owns": ["z.py"], "task": "t"}]}
        Path(tmp, "plan.json").write_text(json.dumps(plan))
        return self._engine(tmp, "run", "--plan", str(Path(tmp, "plan.json")), "--root", str(Path(tmp, "proj")), "--no-tmux",
                            "--session", "s1", "--run-id", run_id, "--wait", wait, env_extra=env_extra)

    def test_a_real_run_prints_a_signed_summary_and_wait_verifies_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = self._launch(tmp)
            self.assertEqual(code, 0, out)
            summary = json.loads(out)
            self.assertIs(summary["ok"], True)
            rundir = atlas_crew._run_dir(Path(tmp, "proj"), "crew-live")
            self.assertTrue(json.loads((rundir / "summary.json").read_text())["sig"])
            # run resolves --root (macOS: /var is a symlink to /private/var), so compare resolved paths
            self.assertEqual(os.path.realpath(summary["summary"]), os.path.realpath(rundir / "summary.json"))
            code, out = self._engine(tmp, "wait", "--run", "crew-live", "--root", str(Path(tmp, "proj")), "--timeout", "5")
            self.assertEqual(code, 0, out)
            self.assertEqual(json.loads(out), summary)
            self.assertIsNone(atlas_crew_seal.verify(rundir))

    def test_a_real_summary_edited_after_signing_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._launch(tmp)
            rundir = atlas_crew._run_dir(Path(tmp, "proj"), "crew-live")
            edited = json.loads((rundir / "summary.json").read_text())
            edited.update(ok=False, check_exit=1)
            (rundir / "summary.json").write_text(json.dumps(edited))
            code, out = self._engine(tmp, "wait", "--run", "crew-live", "--root", str(Path(tmp, "proj")), "--timeout", "5")
            self.assertEqual(code, 1, out)
            self.assertIn("error", json.loads(out))


    def test_run_wait_refuses_at_once_when_the_seal_record_cannot_be_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            t0 = time.time()
            code, out = self._launch(tmp, env_extra={"ATLAS_HOME": "/dev/null/x"}, wait="25")
            self.assertLess(time.time() - t0, 20, "run --wait spun its whole budget")
            self.assertEqual(code, 1, out)
            got = json.loads(out)
            self.assertIs(got["ok"], False)
            self.assertIn("no seal record under /dev/null/x", got["error"])

    def test_a_summary_verifies_under_another_atlas_home_than_the_one_it_was_sealed_in(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = str(Path(tmp, "home-at-launch"))
            code, out = self._launch(tmp, env_extra={"ATLAS_HOME": home})
            self.assertEqual(code, 0, out)
            rundir = atlas_crew._run_dir(Path(tmp, "proj"), "crew-live")
            self.assertEqual(json.loads((rundir / "run.json").read_text())["seal_home"], home)
            self.assertNotEqual(os.environ["ATLAS_HOME"], home)  # this process, the gate and `wait` run under another home
            self.assertIsNone(atlas_crew_seal.verify(rundir))
            code, out = self._engine(tmp, "wait", "--run", "crew-live", "--root", str(Path(tmp, "proj")), "--timeout", "5",
                                     env_extra={"ATLAS_HOME": str(Path(tmp, "elsewhere"))})
            self.assertEqual(code, 0, out)
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hooks"))
            import gate_rerun

            self.assertIsNotNone(gate_rerun.crew_proof(Path(tmp, "proj"), "s1", None, display=True))

    def test_a_worker_stopped_after_its_verified_done_is_not_a_late_exit(self):
        # the supervisor stops every worker still running once the check is green (its DONE is verified); the
        # fast polls make that happen while the slowest claude is in its final turn. That stop is recorded as
        # such, with the turns and tokens the log shows, and is neither a late exit nor an anomaly
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp, "bin", "claude")
            fake.parent.mkdir()
            fake.write_text(
                f"#!{sys.executable}\n"
                "import json, os, signal, sys, time\n"
                f"sys.path.insert(0, {str(Path(atlas_crew.__file__).resolve().parent)!r})\n"
                "import atlas_irc\n"
                "signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))\n"
                "nick = os.environ['ATLAS_IRC_NICK']\n"
                "open(os.path.join(os.environ['ATLAS_CREW_ROOT'], nick + '.py'), 'w').write('ok')\n"
                "atlas_irc.post(os.environ['ATLAS_IRC_DIR'], nick, '#crew-late', 'DONE ' + nick, kind='done')\n"
                "u = {'input_tokens': 2, 'cache_creation_input_tokens': 10, 'cache_read_input_tokens': 20, 'output_tokens': 5}\n"
                "print(json.dumps({'type': 'assistant', 'message': {'id': 'msg_1', 'usage': u}}), flush=True)\n"
                "if nick == 'slow':\n"
                "    time.sleep(60)  # the final turn: still running when the green summary is published\n"
                "print(json.dumps({'type': 'result', 'is_error': False, 'num_turns': 1}), flush=True)\n"
            )
            fake.chmod(0o755)
            root = Path(tmp, "proj")
            root.mkdir()
            plan = {"goal": "g", "check": "test -f fast.py -a -f slow.py",
                    "workers": [{"name": n, "owns": [f"{n}.py"], "task": "t"} for n in ("fast", "slow")]}
            Path(tmp, "plan.json").write_text(json.dumps(plan))
            code, out = self._engine(tmp, "run", "--plan", str(Path(tmp, "plan.json")), "--root", str(root), "--no-tmux",
                                     "--session", "s1", "--run-id", "crew-late", "--wait", "60")
            self.assertEqual(code, 0, out)
            rundir = atlas_crew._run_dir(root, "crew-late")
            pid = atlas_crew._pid_from(rundir / "supervisor.pid")
            t0 = time.time()
            while pid and atlas_crew._pid_alive(pid) and time.time() - t0 < 30:
                time.sleep(0.1)
            summary = json.loads((rundir / "summary.json").read_text())
            slow = next(w for w in summary["workers"] if w["name"] == "slow")
        self.assertIs(summary["ok"], True)
        self.assertEqual(summary["late_exits"], {})
        self.assertEqual(summary["failed_workers"], [])
        self.assertEqual(summary["pending_exits"], [])
        self.assertIs(slow["stopped_after_done"], True)
        self.assertEqual(slow["turns"], 1)
        self.assertEqual(slow["tokens"], 37)

    def test_a_run_id_is_used_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp, "proj")
            stale = atlas_crew._run_dir(root, "crew-again")
            (stale / "exit").mkdir(parents=True)
            (stale / "killed").write_text("1")
            plan = Path(tmp, "plan.json")
            plan.write_text(json.dumps({"goal": "g", "check": "true", "workers": [{"name": "zed", "owns": ["z.py"], "task": "t"}]}))
            code, out = self._engine(tmp, "run", "--plan", str(plan), "--root", str(root), "--no-tmux", "--session", "s1",
                                     "--run-id", "crew-again")
            self.assertEqual(code, 2, out)
            self.assertIn("crew-again", json.loads(out)["error"])
            self.assertEqual(sorted(p.name for p in stale.iterdir()), ["exit", "killed"], "the refused run touched the old dir")


class LiveTmuxWorkerTests(unittest.TestCase):
    """A worker started through the real launch path in a real tmux pane: the pane's Ctrl-C reaches claude,
    and `kill` still leaves no process of the worker behind."""

    FAKE = (
        "#!{py}\n"
        "import os, signal, subprocess, sys, time\n"
        "d = os.environ['FAKE_DIR']\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)', d])\n"
        "def on_int(*_):\n"
        "    open(os.path.join(d, 'sigint'), 'w').write('int')\n"
        "    child.kill()\n"
        "    sys.exit(0)\n"
        "signal.signal(signal.SIGINT, on_int)\n"
        "open(os.path.join(d, 'ready'), 'w').write(str(child.pid))\n"
        "time.sleep(120)\n"
    )

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.fake = self.tmp / "fake"
        self.fake.mkdir()
        claude = self.fake / "bin" / "claude"
        claude.parent.mkdir()
        claude.write_text(self.FAKE.format(py=sys.executable))
        claude.chmod(0o755)
        self.run_id = f"crew-sigint-{os.getpid()}-{int(time.time() * 1000) % 100000}"
        self.session = f"atlas-{self.run_id}"
        # a private tmux server (short path: socket paths are capped near 100 bytes), started below from a
        # process with SIGINT blocked, as when a harness or CI runner launched the first tmux of the day
        sockdir = tempfile.mkdtemp(prefix="atlas-tmux-", dir="/tmp")
        self.addCleanup(shutil.rmtree, sockdir, True)
        env = {"PATH": f"{claude.parent}{os.pathsep}{os.environ['PATH']}", "FAKE_DIR": str(self.fake),
               "TMUX_TMPDIR": sockdir}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(lambda: atlas_crew._tmux("kill-server"))
        self.addCleanup(lambda: atlas_crew._tmux("kill-session", "-t", self.session))
        self.addCleanup(self._sweep)
        self.rundir = atlas_crew._run_dir(self.tmp, self.run_id)
        for sub in ("exit", "prompts", "irc"):
            (self.rundir / sub).mkdir(parents=True, exist_ok=True)
        atlas_irc.init_bus(self.rundir / "irc", f"#{self.run_id}", ["a"], lead="lead")
        plan = {"workers": [{"name": "a", "owns": ["a.py"], "task": "t"}]}
        self.meta = {"run_id": self.run_id, "root": str(self.tmp), "plan": plan, "tmux": True, "settings": "{}",
                     "session": self.session, "started": time.time(), "fix_rounds": 0, "timeout": 60}
        (self.rundir / "run.json").write_text(json.dumps(self.meta))
        (self.rundir / "prompts" / "a.md").write_text("p")
        (self.tmp / "a.py").write_text("a")
        before = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT})
        try:
            res = atlas_crew._tmux("new-session", "-d", "-s", self.session, "-x", "200", "-y", "50", "sleep 600")
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, before)
        self.assertEqual(0, res.returncode, res.stderr)

    def _sweep(self):
        """A failing test must not leave its fake claude behind."""
        for pid in self._procs_of_worker():
            with contextlib.suppress(OSError):
                os.kill(pid, signal.SIGKILL)

    def _launch_worker(self, pipe_stdout=False):
        cmd = atlas_crew._self_cmd("worker", "--rundir", str(self.rundir), "--name", "a", "--nice", "0", "--delay", "0")
        if pipe_stdout:
            cmd += " | cat"  # a wrapper, `| tee` or logging default-shell leaves the wrapper's stdout a pipe
        self.assertIsNone(atlas_crew._launch(self.meta, self.rundir, "a", 0, cmd))
        ready = self.fake / "ready"
        for _ in range(200):
            if ready.exists() and ready.read_text() and (self.rundir / "pid" / "a").exists():
                return int(ready.read_text())
            time.sleep(0.1)
        self.fail("the fake claude never started in the pane")

    def _procs_of_worker(self):
        """pids whose command line names this run (the wrapper) or the fake claude's child."""
        out = []
        # one ps for every pid on the host; the product's per-pid helpers have their own test below
        listed = subprocess.run(["ps", "-A", "-ww", "-o", "pid=,stat=,command="], capture_output=True, text=True,
                                timeout=10, check=True, env={**os.environ, "LC_ALL": "C"}).stdout.splitlines()
        marks = {str(self.rundir), os.path.realpath(self.rundir), str(self.fake), os.path.realpath(self.fake)}
        for line in listed:
            pid, state, cmd = (line.split(None, 2) + [""])[:3]
            if int(pid) != os.getpid() and not state.startswith("Z") and any(m in cmd for m in marks):
                out.append(int(pid))
        return out

    def test_process_scan_spawns_one_ps(self):
        with mock.patch.object(subprocess, "run", wraps=subprocess.run) as run:
            self._procs_of_worker()
        self.assertEqual(1, run.call_count)

    def test_product_reads_argv_and_state_of_a_live_process(self):
        marker = f"atlas-probe-{os.getpid()}"
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", marker])
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        for _ in range(100):  # a loaded machine may not have reached exec yet
            if atlas_crew._read_argv(proc.pid):
                break
            time.sleep(0.05)
        self.assertEqual(marker, atlas_crew._read_argv(proc.pid)[-1])
        self.assertFalse(atlas_crew._proc_state(proc.pid).startswith("Z"))

    def test_ctrl_c_typed_in_the_pane_reaches_claude(self):
        self._launch_worker()
        res = atlas_crew._tmux("send-keys", "-t", f"{self.session}:a", "C-c")
        self.assertEqual(0, res.returncode, res.stderr)
        marker = self.fake / "sigint"
        for _ in range(60):
            if marker.exists():
                break
            time.sleep(0.1)
        self.assertTrue(marker.exists(), "Ctrl-C in the pane never reached claude")
        for _ in range(60):  # the wrapper survives the interrupt and records how claude ended
            if (self.rundir / "exit" / "a.r0.json").exists():
                break
            time.sleep(0.1)
        self.assertTrue((self.rundir / "exit" / "a.r0.json").exists(), "the wrapper died with claude's interrupt")

    def test_ctrl_c_reaches_claude_when_the_wrapper_stdout_is_piped(self):
        self._launch_worker(pipe_stdout=True)
        res = atlas_crew._tmux("send-keys", "-t", f"{self.session}:a", "C-c")
        self.assertEqual(0, res.returncode, res.stderr)
        marker = self.fake / "sigint"
        for _ in range(60):
            if marker.exists():
                break
            time.sleep(0.1)
        self.assertTrue(marker.exists(), "Ctrl-C in the pane never reached claude with the wrapper's stdout piped")

    def test_kill_leaves_no_process_of_the_worker(self):
        self._launch_worker()
        self.assertTrue(self._procs_of_worker())
        with contextlib.redirect_stdout(io.StringIO()):
            atlas_crew.cmd_kill(types.SimpleNamespace(root=str(self.tmp), run=self.run_id))
        for _ in range(50):
            if not self._procs_of_worker():
                break
            time.sleep(0.1)
        self.assertEqual([], self._procs_of_worker(), "kill left a process of the worker running")
        self.assertNotEqual(0, atlas_crew._tmux("has-session", "-t", self.session).returncode)


if __name__ == "__main__":
    unittest.main()
