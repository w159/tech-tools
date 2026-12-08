"""Local decision client: no network, mocked HTTP only."""

import os as _iso_os
import sys as _iso_sys

_iso_sys.path.insert(0, _iso_os.path.join(_iso_os.path.dirname(_iso_os.path.abspath(__file__)), "..", "scripts"))
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import json
import os
import sys
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import prompt_decision  # noqa: E402
from _decision_stub import StubDecisionServer, StubOllamaServer, choice, free_port, noul  # noqa: E402


class _Resp:
    def __init__(self, payload):
        self._b = json.dumps(payload).encode()

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class DecisionTests(unittest.TestCase):
    def test_off_skips_http(self):
        with mock.patch.dict(os.environ, {"ATLAS_DECISION": "off"}, clear=False):
            os.environ.pop("ATLAS_DECISION_URL", None)
            with mock.patch.object(prompt_decision, "_urlopen") as op:
                self.assertIsNone(prompt_decision.local_decision("explain the gate"))
        op.assert_not_called()

    def test_posts_string_criteria_without_auth(self):
        captured = {}

        def fake(req, timeout=None):
            captured["req"] = req
            captured["timeout"] = timeout
            return _Resp(
                {
                    "answers": {
                        "prompt_class": {
                            "type": "choice",
                            "choice": "conversation",
                            "confidence": 0.84,
                            "probabilities": {"conversation": 0.9},
                        }
                    }
                }
            )

        with mock.patch.dict(os.environ, {"ATLAS_DECISION": "on"}, clear=False):
            os.environ.pop("ATLAS_DECISION_URL", None)
            os.environ.pop("ATLAS_DECISION_MODEL", None)
            with mock.patch.object(prompt_decision, "_urlopen", fake):
                verdict = prompt_decision.local_decision("add a bow to the table")
        self.assertEqual(verdict, ("conversation", 0.84))
        req = captured["req"]
        self.assertIsNone(req.get_header("Authorization"))
        self.assertEqual(captured["timeout"], prompt_decision.TIMEOUT_S)
        body = json.loads(req.data)
        self.assertEqual(body["model"], "nimble")
        criteria = body["questions"]["prompt_class"]["criteria"]
        self.assertIsInstance(criteria["conversation"], str)

    def test_full_endpoint_url_is_normalized_to_base(self):
        with mock.patch.dict(
            os.environ, {"ATLAS_DECISION_URL": "http://127.0.0.1:11434/v1/systemone/"}
        ):
            self.assertEqual(prompt_decision.decision_url(), "http://127.0.0.1:11434")

    def test_remote_url_refused_unless_allowed(self):
        env = {"ATLAS_DECISION": "on", "ATLAS_DECISION_URL": "https://example.com:8443"}
        with mock.patch.dict(os.environ, env, clear=False):
            os.environ.pop("ATLAS_DECISION_ALLOW_REMOTE", None)
            with mock.patch.object(prompt_decision, "_urlopen") as op:
                self.assertIsNone(prompt_decision.local_decision("explain the gate"))
            op.assert_not_called()
            self.assertIsNone(prompt_decision.decision_url())
            os.environ["ATLAS_DECISION_ALLOW_REMOTE"] = "1"
            self.assertEqual(prompt_decision.decision_url(), "https://example.com:8443")

    def test_loopback_urls_allowed(self):
        for url in ("http://127.0.0.1:1", "http://127.5.5.5:9", "http://[::1]:2", "http://localhost:3"):
            with mock.patch.dict(os.environ, {"ATLAS_DECISION_URL": url}, clear=False):
                os.environ.pop("ATLAS_DECISION_ALLOW_REMOTE", None)
                self.assertEqual(prompt_decision.decision_url(), url, url)
        with mock.patch.dict(os.environ, {"ATLAS_DECISION_URL": "http://127.0.0.1.evil.com"}, clear=False):
            os.environ.pop("ATLAS_DECISION_ALLOW_REMOTE", None)
            self.assertIsNone(prompt_decision.decision_url())

    def test_unreachable_returns_none(self):
        def fake(req, timeout=None):
            raise urllib.error.URLError("refused")

        with mock.patch.dict(os.environ, {"ATLAS_DECISION": "on"}, clear=False):
            with mock.patch.object(prompt_decision, "_urlopen", fake):
                self.assertIsNone(
                    prompt_decision.local_decision("explain the gate please")
                )

    def test_apply_verdict(self):
        self.assertTrue(prompt_decision.apply_verdict(True, None))
        self.assertFalse(prompt_decision.apply_verdict(True, ("conversation", 0.9)))
        self.assertTrue(prompt_decision.apply_verdict(True, ("conversation", 0.4)))
        self.assertTrue(
            prompt_decision.apply_verdict(
                False,
                ("investigation", 0.95),
                "explain how the completion gate decides",
            )
        )
        self.assertFalse(
            prompt_decision.apply_verdict(
                False, ("investigation", 0.99), "what does this acronym mean"
            )
        )
        self.assertFalse(prompt_decision.apply_verdict(False, ("defect", 0.9)))


def _env(url, **extra):
    env = {"ATLAS_DECISION": "on", "ATLAS_DECISION_URL": url}
    env.update(extra)
    return mock.patch.dict(os.environ, env, clear=False)


class AskTests(unittest.TestCase):
    """The generic call and the routing/verify questions, against a loopback stub (no real model)."""

    def setUp(self):
        prompt_decision.reset_cache()

    def test_ask_returns_answers_for_several_questions_in_one_request(self):
        qs = {"a": {"type": "noul", "instructions": "x"}, "b": {"type": "noul", "instructions": "y"}}
        with StubDecisionServer(lambda body: {k: noul(0.5) for k in body["questions"]}) as srv:
            with _env(srv.url):
                answers = prompt_decision.ask("state text", qs, 2.0)
        assert answers is not None
        self.assertEqual(set(answers), {"a", "b"})
        self.assertEqual(len(srv.requests), 1)
        self.assertEqual(srv.requests[0]["state"], "state text")

    def test_ask_refused_connection_is_none_and_fast(self):
        import time

        with _env("http://127.0.0.1:%d" % free_port()):
            t0 = time.monotonic()
            self.assertIsNone(prompt_decision.ask("s", {"a": {"type": "noul"}}, 1.5))
        self.assertLess(time.monotonic() - t0, 0.5)

    def test_ask_refuses_remote_unless_allowed(self):
        with _env("https://example.com:8443"):
            os.environ.pop("ATLAS_DECISION_ALLOW_REMOTE", None)
            with mock.patch.object(prompt_decision, "_urlopen") as op:
                self.assertIsNone(prompt_decision.ask("s", {"a": {"type": "noul"}}))
            op.assert_not_called()

    def test_ask_malformed_body_is_none(self):
        class Bad:
            def read(self):
                return b"[1, 2]"

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        with _env("http://127.0.0.1:9"):
            with mock.patch.object(prompt_decision, "_urlopen", lambda *a, **k: Bad()):
                self.assertIsNone(prompt_decision.ask("s", {"a": {"type": "noul"}}))

    def test_prompt_questions_ride_one_request_with_string_criteria(self):
        def respond(body):
            return {
                "prompt_class": choice("code_change", 0.9),
                "task_class": choice("fix", 0.95),
                "effort": choice("low", 0.9),
            }

        with StubDecisionServer(respond) as srv:
            with _env(srv.url):
                self.assertEqual(prompt_decision.local_decision("fix the crash in a.py"), ("code_change", 0.9))
                routed = prompt_decision.route_choice("fix the crash in a.py")
        self.assertEqual(routed, {"task_class": "fix", "effort": "low"})
        self.assertEqual(len(srv.requests), 1, "one round trip per hook run")
        qs = srv.requests[0]["questions"]
        self.assertEqual(set(qs), {"prompt_class", "task_class", "effort"})
        self.assertEqual(set(qs["task_class"]["criteria"]), set(prompt_decision.scope_classes()))
        for q in qs.values():
            for value in q["criteria"].values():
                self.assertIsInstance(value, str)

    def test_route_choice_ignores_low_confidence_and_invalid_values(self):
        cases = [
            ({"task_class": choice("fix", 0.79), "effort": choice("high", 0.79)}, None, None),
            ({"task_class": choice("bogus", 0.99), "effort": choice("huge", 0.99)}, None, None),
            ({"task_class": choice("audit", 0.8), "effort": choice("medium", 0.8)}, "audit", "medium"),
            ({}, None, None),
        ]
        for answers, want_class, want_effort in cases:
            prompt_decision.reset_cache()
            with StubDecisionServer(lambda body, a=answers: a) as srv:
                with _env(srv.url):
                    got = prompt_decision.route_choice("p")
            self.assertEqual((got["task_class"], got["effort"]), (want_class, want_effort), answers)

    def test_verify_reply_reads_two_nouls_in_one_request(self):
        with StubDecisionServer(
            lambda body: {"asserts_success": noul(0.95), "names_observed_result": noul(0.1)}
        ) as srv:
            with _env(srv.url):
                self.assertEqual(prompt_decision.verify_reply("All fixed."), (0.95, 0.1))
        self.assertEqual(len(srv.requests), 1)
        self.assertEqual(set(srv.requests[0]["questions"]), {"asserts_success", "names_observed_result"})

    def test_verify_reply_none_when_an_answer_is_missing(self):
        with StubDecisionServer(lambda body: {"asserts_success": noul(0.9)}) as srv:
            with _env(srv.url):
                self.assertIsNone(prompt_decision.verify_reply("All fixed."))

    def test_verify_reply_times_out_inside_the_budget(self):
        import time

        with StubDecisionServer(lambda body: {}, delay=3.0) as srv:
            with _env(srv.url):
                t0 = time.monotonic()
                self.assertIsNone(prompt_decision.verify_reply("All fixed."))
                took = time.monotonic() - t0
        self.assertLess(took, prompt_decision.VERIFY_TIMEOUT_S + 0.6)


class _RawServer:
    """A raw-socket loopback server that answers every connection with fixed bytes, then closes."""

    def __init__(self, reply: bytes):
        import socket
        import threading

        self._reply = reply
        self._sock = socket.socket()
        self._sock.bind(("127.0.0.1", 0))
        self._sock.listen(5)
        self.url = "http://127.0.0.1:%d" % self._sock.getsockname()[1]
        self.accepted = 0
        self._stop = False
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def _serve(self):
        while not self._stop:
            try:
                conn, _ = self._sock.accept()
            except OSError:
                return
            self.accepted += 1
            try:
                conn.settimeout(1.0)
                try:
                    conn.recv(65536)
                except OSError:
                    pass
                conn.sendall(self._reply)
            except OSError:
                pass
            finally:
                conn.close()

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop = True
        self._sock.close()
        return False


class ProxyAndMalformedTests(unittest.TestCase):
    def setUp(self):
        prompt_decision.reset_cache()

    def test_ask_ignores_http_proxy_env(self):
        """D1: http_proxy must not carry prompts off the loopback endpoint."""
        with _RawServer(b"") as proxy, StubDecisionServer(lambda b: {"a": noul(0.5)}) as srv:
            proxy_env = {
                "http_proxy": proxy.url,
                "HTTP_PROXY": proxy.url,
                "all_proxy": proxy.url,
                "ALL_PROXY": proxy.url,
                "no_proxy": "",
                "NO_PROXY": "",
            }
            with mock.patch.dict(os.environ, proxy_env, clear=False), _env(srv.url):
                answers = prompt_decision.ask("secret prompt", {"a": {"type": "noul"}}, 2.0)
        self.assertEqual(proxy.accepted, 0, "the proxy listener must receive nothing")
        self.assertEqual(len(srv.requests), 1, "the stub endpoint must receive the call")
        assert answers is not None
        self.assertEqual(set(answers), {"a"})

    def test_ask_never_raises_on_malformed_http(self):
        """D2: BadStatusLine, IncompleteRead and bad UTF-8 all fail open."""
        bad_utf8 = b"\xff\xfe{"
        cases = {
            "bad status line": b"garbage\r\n\r\n",
            "truncated body": b"HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\n{",
            "bad utf-8": b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(bad_utf8) + bad_utf8,
            "empty reply": b"",
        }
        for name, reply in cases.items():
            prompt_decision.reset_cache()
            with _RawServer(reply) as srv, _env(srv.url):
                self.assertIsNone(
                    prompt_decision.ask("s", {"a": {"type": "noul"}}, 1.5), name
                )

    def test_choice_of_rejects_bool_and_clamps_confidence(self):
        """D8."""
        co = prompt_decision.choice_of
        self.assertIsNone(co({"q": {"choice": "x", "confidence": True}}, "q"))
        self.assertIsNone(co({"q": {"choice": "x", "confidence": float("nan")}}, "q"))
        self.assertEqual(co({"q": {"choice": "x", "confidence": 1.5}}, "q"), ("x", 1.0))
        self.assertEqual(co({"q": {"choice": "x", "confidence": -2}}, "q"), ("x", 0.0))
        self.assertEqual(co({"q": {"choice": "x", "confidence": 0.8}}, "q"), ("x", 0.8))
        self.assertIsNone(prompt_decision.noul_of({"q": {"noul": float("nan")}}, "q"))


class NegativeCacheTests(unittest.TestCase):
    def setUp(self):
        prompt_decision.reset_cache()

    def test_refused_connection_is_skipped_for_60s_in_process_and_via_file(self):
        import stat

        with _env("http://127.0.0.1:%d" % free_port()):
            real = prompt_decision._urlopen
            calls = []

            def counting(req, timeout):
                calls.append(1)
                return real(req, timeout)

            with mock.patch.object(prompt_decision, "_urlopen", counting):
                self.assertIsNone(prompt_decision.ask("s", {"a": {"type": "noul"}}))
                self.assertIsNone(prompt_decision.ask("s", {"a": {"type": "noul"}}))
                self.assertEqual(len(calls), 1, "second call inside 60 s must not connect")
                # A new process has no in-process memory: the file alone must suppress the call.
                prompt_decision._NEG_MEM.clear()
                self.assertIsNone(prompt_decision.ask("s", {"a": {"type": "noul"}}))
                self.assertEqual(len(calls), 1, "file cache must suppress the call")
                path = prompt_decision._neg_path()
                self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
                # After the window passes the endpoint is tried again.
                import time as _t

                real_time, real_mono = _t.time, _t.monotonic
                with mock.patch.object(_t, "time", lambda: real_time() + 61), \
                     mock.patch.object(_t, "monotonic", lambda: real_mono() + 61):
                    self.assertIsNone(prompt_decision.ask("s", {"a": {"type": "noul"}}))
                self.assertEqual(len(calls), 2)

    def test_timeout_does_not_arm_the_negative_cache(self):
        with StubDecisionServer(lambda b: {}, delay=1.0) as srv, _env(srv.url):
            self.assertIsNone(prompt_decision.ask("s", {"a": {"type": "noul"}}, 0.2))
            self.assertFalse(prompt_decision._neg_active(srv.url))

    def test_cache_is_per_endpoint(self):
        with _env("http://127.0.0.1:%d" % free_port()):
            prompt_decision.ask("s", {"a": {"type": "noul"}})
        with StubDecisionServer(lambda b: {"a": noul(0.5)}) as srv, _env(srv.url):
            self.assertIsNotNone(prompt_decision.ask("s", {"a": {"type": "noul"}}))


class OllamaProtocolTests(unittest.TestCase):
    """Stock Ollama: /api/tags probe, then POST /api/chat with a JSON-schema `format` (docs: structured
    outputs; message.content holds the JSON string). Stub implements the documented request/response."""

    def setUp(self):
        prompt_decision.reset_cache()

    def _good(self, body):
        props = body["format"]["properties"]
        out = {}
        for qid, sch in props.items():
            if "noul" in sch["properties"]:
                out[qid] = {"noul": 0.9}
            else:
                labels = sch["properties"]["choice"]["enum"]
                out[qid] = {"choice": "fix" if "fix" in labels else labels[0], "confidence": 0.95}
        return out

    def test_auto_picks_ollama_when_tags_answers_and_routes_label(self):
        with StubOllamaServer(self._good) as srv, _env(srv.url):
            os.environ.pop("ATLAS_DECISION_PROTOCOL", None)
            os.environ.pop("ATLAS_DECISION_MODEL", None)
            routed = prompt_decision.route_choice("fix the crash in a.py")
            answers = prompt_decision.prompt_answers("fix the crash in a.py")
        assert answers is not None
        self.assertEqual(routed["task_class"], "fix")
        self.assertEqual(answers["task_class"]["choice"], "fix")
        self.assertEqual(len(srv.requests), 1, "one /api/chat round trip, cached for the second call")
        self.assertGreaterEqual(srv.tag_hits, 1)
        body = srv.requests[0]
        self.assertEqual(body["model"], prompt_decision.OLLAMA_DEFAULT_MODEL)
        self.assertIs(body["stream"], False)
        self.assertEqual(body["options"]["temperature"], 0)
        self.assertIn("keep_alive", body)
        self.assertEqual(body["format"]["type"], "object")
        self.assertEqual(set(body["format"]["properties"]), {"prompt_class", "effort", "task_class"})
        self.assertEqual(body["messages"][-1]["role"], "user")

    def test_hook_request_equals_decision_request(self):
        """prompt_answers ships exactly decision_request's messages and schema (what the eval measures)."""
        prompt = "fix the crash in a.py"
        with StubOllamaServer(self._good) as srv, _env(srv.url):
            os.environ.pop("ATLAS_DECISION_PROTOCOL", None)
            os.environ.pop("ATLAS_DECISION_MODEL", None)
            prompt_decision.prompt_answers(prompt)
        messages, schema, _ = prompt_decision.decision_request(prompt)
        body = srv.requests[0]
        self.assertEqual(body["messages"], messages)
        self.assertEqual(body["format"], schema)

    def test_model_env_overrides_default(self):
        with StubOllamaServer(self._good) as srv, _env(srv.url, ATLAS_DECISION_MODEL="qwen3:4b"):
            prompt_decision.ask("s", {"q": {"type": "noul", "instructions": "x"}})
        self.assertEqual(srv.requests[0]["model"], "qwen3:4b")

    def test_noul_question_filled_from_schema(self):
        qs = prompt_decision.VERIFY_QUESTIONS
        with StubOllamaServer(self._good) as srv, _env(srv.url):
            self.assertEqual(prompt_decision.verify_reply("All tests pass."), (0.9, 0.9))
        self.assertEqual(srv.requests[0]["format"]["properties"]["asserts_success"]["properties"]["noul"]["maximum"], 1)
        self.assertEqual(set(srv.requests[0]["format"]["properties"]), set(qs))

    def test_malformed_or_out_of_schema_is_no_answer(self):
        bad = [
            "not json at all",
            "[1, 2]",
            "{}",
            json.dumps({"task_class": {"choice": "bogus", "confidence": 0.99}}),
            json.dumps({"task_class": {"choice": "fix", "confidence": 7}}),
            json.dumps({"task_class": {"choice": "fix", "confidence": True}}),
            json.dumps({"task_class": {"choice": "fix"}}),
            json.dumps({"task_class": "fix"}),
        ]
        for content in bad:
            prompt_decision.reset_cache()
            with StubOllamaServer(lambda b, c=content: c) as srv, _env(srv.url):
                self.assertEqual(
                    prompt_decision.route_choice("fix the crash"),
                    {"task_class": None, "effort": None},
                    content,
                )
                self.assertIsNone(prompt_decision.verify_reply("done"), content)

    def test_noul_out_of_range_rejected(self):
        with StubOllamaServer(lambda b: {k: {"noul": 1.5} for k in b["format"]["properties"]}) as srv, _env(srv.url):
            self.assertIsNone(prompt_decision.verify_reply("done"))

    def test_one_bad_question_does_not_poison_the_others(self):
        def respond(body):
            out = self._good(body)
            out["effort"] = {"choice": "enormous", "confidence": 0.99}
            return out

        with StubOllamaServer(respond) as srv, _env(srv.url):
            routed = prompt_decision.route_choice("fix the crash")
        self.assertEqual(routed, {"task_class": "fix", "effort": None})

    def test_http_error_from_chat_is_no_answer(self):
        class Err(StubOllamaServer):
            pass

        with StubOllamaServer(self._good) as srv, _env(srv.url, ATLAS_DECISION_PROTOCOL="ollama"):
            os.environ["ATLAS_DECISION_URL"] = srv.url + "/nope"  # path is not stripped: /nope/api/chat is 404
            self.assertIsNone(prompt_decision.ask("s", {"q": {"type": "noul", "instructions": "x"}}))

    def test_explicit_systemone_skips_probe_and_uses_stub(self):
        with StubDecisionServer(lambda b: {"q": noul(0.4)}) as srv, _env(srv.url, ATLAS_DECISION_PROTOCOL="systemone"):
            answers = prompt_decision.ask("s", {"q": {"type": "noul", "instructions": "x"}})
        self.assertEqual(answers, {"q": noul(0.4)})
        self.assertEqual(srv.requests[0]["model"], "nimble")

    def test_auto_falls_back_to_systemone_when_tags_is_not_ollama(self):
        # the systemone-style stub answers GET with 501: not Ollama
        with StubDecisionServer(lambda b: {"q": noul(0.4)}) as srv, _env(srv.url):
            os.environ.pop("ATLAS_DECISION_PROTOCOL", None)
            answers = prompt_decision.ask("s", {"q": {"type": "noul", "instructions": "x"}})
        self.assertEqual(answers, {"q": noul(0.4)})

    def test_explicit_ollama_skips_probe(self):
        with StubOllamaServer(self._good) as srv, _env(srv.url, ATLAS_DECISION_PROTOCOL="ollama"):
            self.assertIsNotNone(prompt_decision.ask("s", {"q": {"type": "noul", "instructions": "x"}}))
        self.assertEqual(srv.tag_hits, 0)

    def test_probe_result_is_cached(self):
        with StubOllamaServer(self._good) as srv, _env(srv.url):
            for i in range(3):
                prompt_decision.ask("s%d" % i, {"q": {"type": "noul", "instructions": "x"}})
        self.assertEqual(srv.tag_hits, 1)

    def test_full_chat_url_is_normalized_to_base(self):
        with mock.patch.dict(os.environ, {"ATLAS_DECISION_URL": "http://127.0.0.1:11434/api/chat"}):
            self.assertEqual(prompt_decision.decision_url(), "http://127.0.0.1:11434")

    def test_refused_connection_arms_negative_cache_under_auto(self):
        with _env("http://127.0.0.1:%d" % free_port()) as _:
            self.assertIsNone(prompt_decision.ask("s", {"q": {"type": "noul", "instructions": "x"}}))
            self.assertTrue(prompt_decision._neg_active(os.environ["ATLAS_DECISION_URL"]))


class ScopeClassesCacheTests(unittest.TestCase):
    def test_matrix_is_read_once_per_path(self):
        prompt_decision._MATRIX_CLASSES.clear()
        real_open = open
        with mock.patch("builtins.open", side_effect=real_open) as spy:
            first = prompt_decision.scope_classes()
            second = prompt_decision.scope_classes()
        reads = [c for c in spy.call_args_list if str(c.args[0]) == prompt_decision._MATRIX_PATH]
        self.assertTrue(first)
        self.assertEqual(first, second)
        self.assertEqual(len(reads), 1)


class StateIsolationTests(unittest.TestCase):
    """reset_cache() unlinks decision-down.json: it must never be the real one under the user's home."""

    def test_negative_cache_file_is_not_under_the_real_home(self):
        real = os.path.realpath(os.path.join(_iso_os.environ["_ATLAS_TEST_REAL_HOME"], ".atlas"))
        self.assertFalse(os.path.realpath(prompt_decision._neg_path()).startswith(real + os.sep))


if __name__ == "__main__":
    unittest.main()
