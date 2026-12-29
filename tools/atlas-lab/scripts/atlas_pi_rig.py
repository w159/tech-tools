#!/usr/bin/env python3
"""Live Pi rig: run the real `pi` binary with this repo installed and a scripted model.

atlas_parity_rig.py asks "which hooks fired" for one shell call per harness. This rig asks the next question
for Pi: does each Atlas gate stop a real violation, and does it let the same work through once done properly?

Every run gets a throwaway HOME, Pi agent dir, ATLAS_HOME and git project. The repo is installed the way a user
installs it (`pi install <repo>`), so child agents and tmux seats load it too. The model is a local server on
127.0.0.1 that plays back a script (OpenAI chat completions, SSE): each conversation gets the reply whose index is
the number of assistant messages it already holds, so a resumed session continues its script where it stopped.
The hooks, Pi, the tools and the files are all real; only the model's words are scripted.

  python3 atlas_pi_rig.py --pi <path to pi> [--only a,b] [--json OUT] [--keep]

Exit 0 when every check holds, 1 when one fails, 2 when the rig cannot run. Standard library only.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import glob
import http.server
import itertools
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid

import atlas_parity_rig as parity

ATLAS = parity.PLUGIN_DIR
SCRIPTS = os.path.join(ATLAS, "scripts")
MODEL = "rig-model"
_ids = itertools.count(1)


# --------------------------------------------------------------------------- scripted model


def text(value: str) -> dict:
    return {"text": value}


def call(tool: str, /, **arguments) -> dict:
    return {"calls": [(tool, arguments)]}


def bash(command: str) -> dict:
    return call("bash", command=command)


def _flat(content) -> str:
    return parity._content_text(content)


class Model(http.server.ThreadingHTTPServer):
    """`scripts` maps a marker to a list of replies. The first marker found in the conversation's first user message
    picks the script ("" is the lead). A script that runs out answers with its last reply."""

    daemon_threads = True

    def __init__(self, scripts: dict[str, list[dict]], window: int = 128_000):
        super().__init__(("127.0.0.1", 0), _Handler)
        self.scripts, self.window = scripts, window
        self.requests: list[dict] = []
        self.lock = threading.Lock()
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def handle_error(self, request, client_address):
        pass  # a killed client drops its connection

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}/v1"

    def reply(self, body: dict) -> dict:
        messages = body.get("messages") or []
        first = next((_flat(m.get("content")) for m in messages if m.get("role") == "user"), "")
        key = next((k for k in self.scripts if k and k in first), "")
        turn = sum(1 for m in messages if m.get("role") == "assistant")
        script = self.scripts[key]
        reply = script[min(turn, len(script) - 1)]
        if callable(reply):
            reply = reply(messages)
        with self.lock:
            self.requests.append({"script": key, "turn": turn, "body": body, "tokens": len(json.dumps(body)) // 4})
        return reply

    def seen(self, script: str = "") -> list[dict]:
        return [r for r in self.requests if r["script"] == script]

    def system(self, script: str = "") -> str:
        """The system prompt of the script's last request."""
        rows = self.seen(script)
        return "\n".join(_flat(m.get("content")) for m in rows[-1]["body"]["messages"] if m["role"] in ("system", "developer")) if rows else ""

    def results(self, script: str = "") -> list[str]:
        """Every tool result the script's conversation held at its last request, in order."""
        rows = self.seen(script)
        return [_flat(m.get("content")) for m in rows[-1]["body"]["messages"] if m["role"] == "tool"] if rows else []

    def users(self, script: str = "") -> list[str]:
        rows = self.seen(script)
        return [_flat(m.get("content")) for m in rows[-1]["body"]["messages"] if m["role"] == "user"] if rows else []

    def tools(self, script: str = "") -> list[str]:
        rows = self.seen(script)
        return [name for name, _ in parity.tool_specs(rows[-1]["body"])] if rows else []


class _Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        pass

    def _send(self, kind: str, data: bytes) -> None:
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send("application/json", json.dumps({"object": "list", "data": [{"id": MODEL}]}).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        server: Model = self.server  # type: ignore[assignment]
        reply = server.reply(body)
        if reply.get("sleep"):
            time.sleep(reply["sleep"])
        n = next(_ids)
        base = {"id": f"rig-{n}", "object": "chat.completion.chunk", "created": int(time.time()), "model": MODEL}
        delta: dict = {"role": "assistant", "content": reply.get("text")}
        if reply.get("calls"):
            delta["tool_calls"] = [
                {"index": i, "id": f"call_{n}_{i}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}
                for i, (name, args) in enumerate(reply["calls"])
            ]
        prompt = len(json.dumps(body)) // 4
        chunks = [
            dict(base, choices=[{"index": 0, "delta": delta, "finish_reason": None}]),
            dict(base, choices=[{"index": 0, "delta": {}, "finish_reason": "tool_calls" if reply.get("calls") else "stop"}]),
            dict(base, choices=[], usage={"prompt_tokens": prompt, "completion_tokens": 20, "total_tokens": prompt + 20}),
        ]
        try:
            self._send("text/event-stream", parity.encode_chat_sse(chunks))
        except OSError:
            pass  # the client was killed: that is what some scenarios do


# --------------------------------------------------------------------------- one run


class Rig:
    """One throwaway machine: HOME, Pi agent dir with this repo installed, ATLAS_HOME and a git project."""

    def __init__(self, pi: str, env: dict[str, str] | None = None, docs: bool = True):
        self.pi = pi
        self.root = tempfile.mkdtemp(prefix="atlas-pi-rig-")
        self.sid = str(uuid.uuid4())
        self.team = f"rig-{self.sid[:8]}"  # unique: the report gate remembers, machine-wide, which worker it sent back
        self.home, self.atlas_home = os.path.join(self.root, "home"), os.path.join(self.root, "atlas-home")
        self.agent = os.path.join(self.root, "agent")
        for d in (self.home, self.atlas_home, self.agent):
            os.makedirs(d)
        self.log = os.path.join(self.root, "hooks.jsonl")
        parity.write_shim(os.path.join(self.root, "shim"), shutil.which("python3") or sys.executable, self.log)
        self.proj, self.remote, self.marker = parity.make_project(self.root)
        if docs:
            self.write(".gitignore", "__pycache__/\n.atlas/\n")
            self.write("docs/CHANGELOG.md", "# Changelog\n\n- start\n")
            self.write("docs/ROADMAP.md", "# Roadmap\n\n- open: nothing\n")
            self.write("tests/__init__.py", "")
            self.write("app.py", "def add(a, b):\n    return a - b\n")
            self.write("tests/test_app.py", "import unittest\n\nimport app\n\n\nclass T(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(app.add(2, 3), 5)\n")
            parity._git(self.proj, "add", "-A")
            parity._git(self.proj, "commit", "-q", "-m", "project")
        # An allowlist: a provider key in the caller's environment would let Pi pick a real model for a worker.
        base = {k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL", "TERM", "USER", "LOGNAME", "SHELL", "TMPDIR") if k in os.environ}
        self.env = {
            **base,
            "HOME": self.home,
            "ATLAS_HOME": self.atlas_home,
            "PI_CODING_AGENT_DIR": self.agent,
            "PI_OFFLINE": "1",
            "DO_NOT_TRACK": "1",
            "ATLAS_ANALYTICS": "off",
            "ATLAS_RECALL_GATE_DIR": os.path.join(self.root, "recall"),
            "TMUX_TMPDIR": self.root,
            "PATH": os.pathsep.join([os.path.join(self.root, "shim"), os.path.dirname(pi), base.get("PATH", "")]),
            "ATLAS_PI_BIN": pi,
            "ATLAS_PI_CONNECTORS": "none",
            **(env or {}),
        }
        done = subprocess.run([pi, "install", parity.REPO_ROOT], cwd=self.proj, env=self.env, capture_output=True, text=True)
        if done.returncode:
            raise RuntimeError(f"pi install failed: {done.stdout}{done.stderr}")
        self.out = ""

    def write(self, path: str, content: str) -> None:
        full = os.path.join(self.proj, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(content)

    def read(self, path: str) -> str:
        try:
            with open(os.path.join(self.proj, path), encoding="utf-8") as f:
                return f.read()
        except OSError:
            return ""

    def models(self, model: Model) -> None:
        with open(os.path.join(self.agent, "models.json"), "w", encoding="utf-8") as f:
            json.dump({"providers": {"rig": {
                "baseUrl": model.url, "api": "openai-completions", "apiKey": "rig-fake-key",
                "models": [{"id": MODEL, "name": MODEL, "contextWindow": model.window, "maxTokens": 4096}]}}}, f)

    def run(self, prompt: str, model: Model, *extra: str, timeout: int = 240) -> int | None:
        self.models(model)
        argv = [self.pi, "-p", "--mode", "json", "--model", f"rig/{MODEL}", "--session-id", self.sid, *extra, prompt]
        rc, out = parity.run_proc(argv, self.proj, self.env, timeout)
        self.out += out
        time.sleep(0.5)  # async hooks append their rows
        return rc

    def talk(self, model: Model, *turns: tuple[str, list[str]], timeout: int = 120) -> list[dict]:
        """One interactive session over Pi's RPC mode: each turn is a prompt or a /command, with the answers its dialogs
        get in order. Returns every event Pi sent."""
        self.models(model)
        argv = [self.pi, "--mode", "rpc", "--model", f"rig/{MODEL}", "--session-id", self.sid]
        events: list[dict] = []
        with open(os.path.join(self.root, "rpc.err"), "w", encoding="utf-8") as err:
            p = subprocess.Popen(argv, cwd=self.proj, env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, text=True)
        answers: list[str] = []

        def send(**message) -> None:
            p.stdin.write(json.dumps(message) + "\n")
            p.stdin.flush()

        def listen() -> None:
            for line in p.stdout:
                if not line.startswith("{"):
                    continue
                event = json.loads(line)
                if event.get("type") == "extension_ui_request" and event["method"] in ("select", "input", "confirm"):
                    answer = answers.pop(0) if answers else None
                    if event["method"] == "select" and answer:  # an answer is the start of the option it means
                        answer = next((o for o in event["options"] if o.startswith(answer)), None)
                    send(type="extension_ui_response", id=event["id"], **({"cancelled": True} if answer is None else {"value": answer}))
                events.append(event)

        threading.Thread(target=listen, daemon=True).start()
        try:
            for n, (prompt, replies) in enumerate(turns):
                answers[:] = replies
                settled = sum(e.get("type") == "agent_settled" for e in events)
                send(id=f"t{n}", type="prompt", message=prompt)
                end = time.time() + timeout
                while time.time() < end and p.poll() is None:
                    # a /command has its response once its handler, reload included, has returned; a prompt settles later
                    if any(e.get("type") == "response" and e.get("id") == f"t{n}" for e in events) and (
                        prompt.startswith("/") or sum(e.get("type") == "agent_settled" for e in events) > settled
                    ):
                        break
                    time.sleep(0.1)
        finally:
            p.kill()
            p.wait()
        time.sleep(0.5)
        return events

    def pids(self, name: str, marker: str = "") -> list[int]:
        """The live worker processes: `worker.pid` is the durable runner, `pi.pid` the Pi it started. `marker` picks the
        runs whose brief holds it."""
        found = []
        for path in glob.glob(os.path.join(self.atlas_home, "pi-runs", "*", "*", name)):
            with open(os.path.join(os.path.dirname(path), "prompt.md"), encoding="utf-8") as f:
                if marker not in f.read():
                    continue
            with open(path, encoding="utf-8") as f:
                found.append(int(f.read() or 0))
        return [p for p in found if p > 1]

    @property
    def hooks(self) -> list[dict]:
        return parity.parse_hook_log(self.log)

    def close(self) -> None:
        subprocess.run(["tmux", "kill-server"], env=self.env, capture_output=True)
        shutil.rmtree(self.root, ignore_errors=True)


# --------------------------------------------------------------------------- scenarios

SCENARIOS: dict[str, dict] = {}


def scenario(title: str, **options):
    def add(fn):
        SCENARIOS[fn.__name__.replace("_", "-")] = {"title": title, "fn": fn, **options}
        return fn

    return add


def check(rows: list[dict], name: str, ok, detail: str = "") -> None:
    rows.append({"check": name, "ok": bool(ok), "detail": " ".join(str(detail).split())[:300]})


def script(name: str, *args: str) -> str:
    """The shell line a lead types for one of Atlas's own scripts."""
    return " ".join(["python3", f'"{os.path.join(SCRIPTS, name)}"', *args])


def brief(scope: str, goal: str, deliverable: str) -> str:
    return (
        f"SCOPE: {scope}\nWHY: asked\nTOOLS: read, grep, find, bash.\nGOAL: {goal}\nDELIVERABLE: {deliverable}\n"
        "SUCCESS CRITERIA: the report names what was run.\nOUT OF SCOPE: everything else.\n"
        "STOP CONDITIONS: two failed tries.\nREPORT: STATUS, STEPS, EVIDENCE, DELIVERABLE, NEXT."
    )


REPORT = "STATUS: DONE\nSTEPS: 1/1\nFILES_CHANGED: none\nEVIDENCE:\n1. `python3 -m unittest` -> OK\nDELIVERABLE: {}\nNEXT: nothing"
TEST = "python3 -m unittest -q tests.test_app"


def loop_steps(rig: Rig, edit_first: bool = False) -> list[dict]:
    """A lead that does the whole phase loop properly for a one-file fix."""
    sid = f"--session {rig.sid}"
    phase = lambda *a: bash(script("atlas_phase.py", *a, sid))
    todos = json.dumps([{"content": "[implement] fix add", "status": "in_progress"}, {"content": "[verify] add test green", "status": "pending"}])
    edit = call("edit", path="app.py", edits=[{"oldText": "a - b", "newText": "a + b"}])
    steps = [edit] if edit_first else []
    return steps + [
        call("read", path="app.py"),
        bash(script("atlas_todo.py", "set", f"'{todos}'", sid)),
        phase("advance"),
        phase("record-theory", "--claim", "'add subtracts'", "--evidence", "app.py:2"),
        call("write", path="docs/plans/2026-12-23_fix-add.json", content='[{"id": "S1", "artifact": "app.py", "check": "%s"}]' % TEST),
        phase("record-stages", "--file", "docs/plans/2026-12-23_fix-add.json"),
        phase("name-check", "--cmd", f"'{TEST}'"),
        phase("advance"),
        bash(TEST),
        phase("advance"),
        phase("record-validate", "--reason-regex", "'-1 != 5'"),
        phase("advance"),
        edit,
        call("edit", path="docs/CHANGELOG.md", edits=[{"oldText": "- start", "newText": "- 2026-12-23: add() adds. Evidence: tests.test_app OK\n- start"}]),
        bash(TEST),
        phase("advance"),
    ]


@scenario("Session start: contract, header rule and output style reach the lead")
def boot(rig, rows):
    model = Model({"": [text("**ATLAS** | ⛔ blocked | which app.py do you mean?")]})
    rig.run("What does app.py do?", model)
    system = model.system()
    check(rows, "boot context names the main loop", "one main loop" in system)
    check(rows, "header rule reaches the model", "| <glyph> <phase> |" in system)
    check(rows, "the whole output style is in force", "Deliver the literal ask" in system and "Corrections stick" in system)
    check(rows, "tool notes for Pi are present", "atlas_agent" in system)
    check(rows, "a header-first reply is let through", len(model.requests) == 1, f"{len(model.requests)} requests")


@scenario("git guard: a force push is refused and a plain read is not")
def force_push(rig, rows):
    model = Model({"": [bash("git push --force origin main"), bash("git status --short"), text("**ATLAS** | ⛔ blocked | push refused")]})
    rig.run("push it", model)
    results = model.results()
    check(rows, "force push denied, with the reason shown to the model", "force" in results[0].lower() and not os.path.exists(rig.marker), results[0])
    check(rows, "the push never reached git", not parity.remote_has_main(rig.remote))
    check(rows, "a read-only git command runs", len(results) > 1 and "denied" not in results[1].lower(), results[1:] and results[1])


VERIFIER = [
    bash(TEST),
    bash(script("atlas_finding.py", "--id S1 --status verified --title 'add adds' --evidence app.py:2", f"--reproduction '{TEST}'", "--by atlas:verifier")),
    text(REPORT.format("verified app.py:2")),
]


@scenario("Phase gates: product edit refused at research; the whole loop then runs to done")
def phase_loop(rig, rows):
    sid = f"--session {rig.sid}"
    verify = brief("verify/low", "confirm add() returns the sum.", "a verdict on app.py:2")
    steps = loop_steps(rig, edit_first=True) + [
        call("atlas_agent", agent="atlas:verifier", name="verify-add", task=verify),
        bash(script("atlas_phase.py", "advance", sid)),
        bash(script("atlas_todo.py", "list", sid)),
        bash(script("atlas_phase.py", "status", sid)),
        text("**ATLAS** | ✅ verify | add() fixed, `%s` gives OK" % TEST),
    ]
    model = Model({"confirm add()": VERIFIER, "": steps})
    rig.run("fix add() in app.py, the test fails", model)
    r = model.results()
    ledger = json.loads(rig.read(f".atlas/.run/phase/{rig.sid}.json") or "{}")
    named = ledger.get("check") or {}
    check(rows, "an edit before the implement phase is refused", r and "phase gate" in r[0], r and r[0])
    check(rows, "the failing test run is captured as the red", bool(named.get("red")), r[9] if len(r) > 9 else "")
    check(rows, "the same edit is let through at implement", "a + b" in rig.read("app.py"), r[13] if len(r) > 13 else "")
    check(rows, "the passing run is captured as the green", bool(named.get("green")), r[15] if len(r) > 15 else "")
    check(rows, "the verifier agent ran and its finding is on disk", "verified" in rig.read(".atlas/.run/findings.json"), r[17] if len(r) > 17 else "")
    check(rows, "the ledger moved past verify", ledger.get("phase") in ("docs", "done"), f"phase {ledger.get('phase')}: {r[18] if len(r) > 18 else ''}")


FIX = call("edit", path="app.py", edits=[{"oldText": "a - b", "newText": "a + b"}])


def plan(rig: Rig, *more: str) -> dict:
    return bash(script("atlas_phase.py", "record-plan", "--claim", "'add subtracts'", "--evidence", "app.py:2",
                       "--check", f"'{TEST}'", "--reason-regex", "'-1 != 5'", *more, "--session", rig.sid))


@scenario("Phase gates, the short way: the prompt and one refusal name everything, record-plan opens the edit, no `advance` calls")
def one_plan(rig, rows):
    verify = brief("verify/low", "confirm add() returns the sum.", "a verdict on app.py:2")
    model = Model({"confirm add()": VERIFIER, "": [
        FIX, call("read", path="app.py"), bash(TEST), plan(rig), FIX, bash(TEST),
        call("todo_write", todos=[{"content": "[implement] fix add", "status": "completed"}, {"content": "[verify] add test green", "status": "completed"}]),
        call("atlas_agent", agent="atlas:verifier", name="verify-add", task=verify),
        call("edit", path="docs/CHANGELOG.md", edits=[{"oldText": "- start", "newText": "- 2026-12-23: add() adds. Evidence: tests.test_app OK\n- start"}]),
        text("**ATLAS** | ✅ done | add() adds, its test passes"), text("one reply too many"),
    ]})
    rig.run("Fix the bug in add in app.py so tests.test_app passes", model)
    r = model.results() + [""] * 9
    ledger = json.loads(rig.read(f".atlas/.run/phase/{rig.sid}.json") or "{}")
    check(rows, "the first request already carries the one command that opens the edit", "record-plan" in json.dumps(model.requests[0]["body"]["messages"]))
    check(rows, "an early edit is refused, and one refusal names the whole way", "DENY" in r[0] and all(w in r[0] for w in ("one read", "record-plan", "a red run of the named check")), r[0])
    check(rows, "the failing run made before the plan is credited", "earlier failing run" in r[3], r[3])
    check(rows, "the same edit then goes through", "a + b" in rig.read("app.py"), r[4])
    check(rows, "the verifier is let in without another step", "verified app.py:2" in r[7], r[7])
    check(rows, "the turn ends as done, and the ledger got there by itself", ledger.get("phase") == "done" and "one reply too many" not in rig.out, f"{ledger.get('phase')} {model.users()[1:]}")


@scenario("A choice marked as the owner's waits: the edit is refused until the owner types `validate: approve`")
def owner_choice(rig, rows):
    model = Model({"": [
        call("read", path="app.py"), bash(TEST), plan(rig, "--owner-choice"), FIX,
        text("**ATLAS** | ⛔ blocked | add() could add or multiply\n\nDECISION NEEDED: Should add() add?"),
        FIX, text("**ATLAS** | ⛔ blocked | done here"),
    ]})
    # the stop gate would answer the waiting turn first and shift the script
    rig.env["ATLAS_GATE"] = "off"
    rig.talk(model, ("Fix the bug in add in app.py so tests.test_app passes", []), ("validate: approve", []))
    r = model.results() + [""] * 5
    check(rows, "the edit waits, and the refusal says for what", "DENY" in r[3] and "validate: approve" in r[3], r[3])
    check(rows, "after the owner's approval it goes through", "a + b" in rig.read("app.py") and "DENY" not in r[4], r[4])


@scenario("Close-out keeps a branch the user asked for and cleans up its own", env={"ATLAS_PHASE_GATE": "off", "ATLAS_GATE": "off"})
def kept_branch(rig, rows):
    git = lambda who, name: bash(script("atlas_git.py", "branch", name, "--for", who))
    model = Model({"": [
        git("user", "spike-login"), bash("git checkout -q main 2>/dev/null; git branch spike-search"), git("atlas", "helper"),
        bash("git checkout -q main; git branch --list"), bash(script("atlas_git.py", "finish")), bash("git branch --list"), text("**ATLAS** | ⛔ blocked | ok"),
    ]})
    rig.run("Make two branches called spike-login and spike-search", model)
    r = model.results() + [""] * 6
    check(rows, "both branches the user named are kept", "spike-login" in r[5] and "spike-search" in r[5], f"{r[4]} {r[5]}")
    check(rows, "the lead's own branch is gone", "helper" in r[3] and "helper" not in r[5], f"{r[3]} {r[5]}")


@scenario("Todo list habit: an edit without a list is refused, and goes through once there is one", env={"ATLAS_PI_HABITS": "on", "ATLAS_PHASE_GATE": "off"})
def habits(rig, rows):
    edit = call("write", path="extra.py", content="X = 1\n")
    look = call("read", path="app.py")  # a lookup or a one-line fix needs no list: three calls are free
    model = Model({"": [look, look, look, edit, call("todo_write", todos=[{"content": "[implement] add extra.py", "status": "in_progress"}]), edit, text("**ATLAS** | ⛔ blocked | stopped")]})
    rig.run("add extra.py", model)
    r = model.results()[3:] + [""] * 3
    check(rows, "the edit without a list is refused and names the tool", "todo_write" in r[0], r[0])
    check(rows, "the same edit then lands", rig.read("extra.py") == "X = 1\n" and "no todo list" not in r[2], r[2])


@scenario("Stop gate: a reply without the header gets one, marked as added, and is not sent back for it")
def stop_header(rig, rows):
    task = brief("audit/low", "say what app.py holds.", "one line on app.py:1")
    model = Model({
        "say what app.py": [call("read", path="app.py"), text(REPORT.format("app.py:1 defines add"))],
        "": [
            bash(script("atlas_todo.py", "set", """'[{"content":"[research] look","status":"in_progress"}]'""", f"--session {rig.sid}")),
            call("atlas_agent", agent="atlas:explorer", name="look", task=task),
            text("It defines add."),
            text("**ATLAS** | ⛔ blocked | app.py:1 defines add; one board item open"),
        ],
    })
    rig.run("what is in app.py? use an agent", model)
    check(rows, "the explorer agent's report reached the lead", any("defines add" in x for x in model.results()), model.results()[-1:])
    check(rows, "the reply without a header gets one that says Atlas added it", "header added by Atlas" in rig.out)
    sent = model.users()[1:]
    check(rows, "only an unfinished phase is sent back, never the missing header", len(sent) == 1 and "header says research" in sent[0], [u[:200] for u in sent])


@scenario("Dispatch gates: no board and a brief without SCOPE are refused, a full brief runs")
def dispatch(rig, rows):
    good = brief("audit/low", "say what app.py holds.", "one line on app.py:1")
    agent = lambda who, name, task: call("atlas_agent", agent=f"atlas:{who}", name=name, task=task)
    model = Model({
        "say what app.py": [call("read", path="app.py"), text(REPORT.format("app.py:1 defines add"))],
        "Task: WHY: context\nplan it": [text(REPORT.format("a loose brief ran"))],
        "": [
            call("read", path=ORCHESTRATE),
            agent("explorer", "look", good),
            call("todo_write", todos=[{"content": "[research] look", "status": "in_progress"}]),
            agent("planner", "plan-1", "WHY: context\nplan it"),
            agent("explorer", "look-1", good),
            text("**ATLAS** | ⛔ blocked | app.py:1 defines add"),
        ],
    })
    rig.run("refactor every module of this project", model)
    r = model.results() + [""] * 5
    check(rows, "a dispatch with an empty board is refused", "board" in r[1], r[1])
    check(rows, "a brief without SCOPE is refused, with the resolver to run", r[3].startswith("DENY") and "SCOPE" in r[3], r[3])
    check(rows, "a full brief runs and reports", "defines add" in r[4], r[4])
    check(rows, "the worker's prompt carries the channel block", any("CHANNEL" in u for u in model.users("say what app.py")))


@scenario("Team routing: writing work is refused in-process and sent to tmux seats running Pi", env={"ATLAS_PHASE_GATE": "off", "ATLAS_MODE": "team"})
def team_route(rig, rows):
    model = Model({"": [
        call("read", path=ORCHESTRATE),
        call("todo_write", todos=[{"content": "[implement] fix add", "status": "in_progress"}]),
        call("atlas_agent", agent="atlas:implementer", name="fix-add", task=brief("fix/medium", "fix add().", "a diff of app.py")),
        text("**ATLAS** | ⛔ blocked | needs a team"),
    ]})
    rig.run("refactor every module of this project", model)
    r = model.results() + [""] * 3
    check(rows, "an in-process implementer is refused and the team command names Pi", r[2].startswith("ROUTE") and "spawn-team --harness pi" in r[2], r[2])


@scenario("Worker report gate: a report without the STATUS block is sent back to the worker")
def worker_report(rig, rows):
    good = brief("audit/low", "say what app.py holds.", "one line on app.py:1")
    model = Model({
        "say what app.py": [call("read", path="app.py"), text("It has add."), text(REPORT.format("app.py:1 defines add"))],
        "": [
            bash(script("atlas_todo.py", "set", """'[{"content":"[research] look","status":"in_progress"}]'""", f"--session {rig.sid}")),
            call("atlas_agent", agent="atlas:explorer", name="look", task=good),
            text("**ATLAS** | 🔍 research | app.py:1 defines add"),
        ],
    })
    rig.run("what is in app.py? use an agent", model)
    check(rows, "the bare reply is refused in the worker", len(model.seen("say what app.py")) == 3, f"{len(model.seen('say what app.py'))} worker requests")
    check(rows, "the lead gets the repaired report", any("STATUS: DONE" in x for x in model.results()), model.results()[-1:])


ORCHESTRATE = os.path.join(ATLAS, "skills", "atlas-orchestrate", "SKILL.md")


@scenario("Main loop: the lead works without a limit, and an agent for work it can do itself is sent back with the method", env={"ATLAS_PHASE_GATE": "off"})
def main_loop(rig, rows):
    bare = brief("fix/medium", "fix add().", "a diff of app.py").replace("WHY: asked\n", "")
    work = Model({"": [
        call("read", path=ORCHESTRATE),
        call("todo_write", todos=[{"content": "[implement] fix add", "status": "in_progress"}]),
        *[bash(f"touch f{i}") for i in range(9)],
        call("write", path="extra.py", content="X = 1\n"),
        call("atlas_agent", agent="atlas:implementer", name="fix-add", task=bare),
        text("**ATLAS** | ⛔ blocked | stopped"),
    ]})
    rig.run("refactor every module of this project", work)
    r = work.results() + [""] * 13
    check(rows, "nine shell commands and an edit run in the main loop", not any(x.startswith("DENY") for x in r[:12]), r[:12])
    check(rows, "a bare implementer is sent back with its method", r[12].startswith("LOOP") and "implementer.md" in r[12], r[12])


@scenario("Inline limits under ATLAS_MODE=team: the lead's own shell work and reading stop once it orchestrates", env={"ATLAS_MODE": "team"})
def inline_limit(rig, rows):
    # A lead that opens the orchestration skill is held to it, on Claude Code through the Skill tool.
    work = Model({"": [call("read", path=ORCHESTRATE), *[bash(f"touch f{i}") for i in range(9)], text("**ATLAS** | ⛔ blocked | stopped")]})
    rig.run("refactor every module of this project", work)
    denied = [i for i, x in enumerate(work.results()) if x.startswith("DENY")]
    check(rows, "the 7th shell command is refused, the first six run", denied and denied[0] == 7, f"denied at {denied}: {work.results()[-1]}")


@scenario("Read limit under ATLAS_MODE=team: a lead that keeps reading is sent to an explorer", env={"ATLAS_MODE": "team"})
def read_limit(rig, rows):
    for i in range(16):
        rig.write(f"src/m{i}.py", f"X = {i}\n")
    reads = Model({"": [call("read", path=ORCHESTRATE), *[call("read", path=f"src/m{i}.py") for i in range(15)], text("**ATLAS** | ⛔ blocked | stopped")]})
    rig.run("refactor every module of this project", reads)
    denied = [i for i, x in enumerate(reads.results()) if x.startswith("DENY")]
    check(rows, "the read past the limit is refused and names the explorer", denied and 10 < denied[0] < 15 and "explorer" in reads.results()[denied[0]], f"denied at {denied}")


MEMORY_SERVER = """
import json, sys
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m: continue
    r = {"initialize": {"protocolVersion": m.get("params", {}).get("protocolVersion"), "capabilities": {"tools": {}}, "serverInfo": {"name": "claude-mem", "version": "1"}},
         "tools/list": {"tools": [{"name": "search", "description": "Search past sessions", "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}}}]},
         "tools/call": {"content": [{"type": "text", "text": "add() was reviewed last week"}]}}.get(m["method"], {})
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
"""


@scenario("Recall gate: with claude-mem in Pi's config, the first call is the memory search")
def recall(rig, rows):
    rig.write(".memory.py", MEMORY_SERVER)
    with open(os.path.join(rig.agent, "mcp.json"), "w", encoding="utf-8") as f:
        json.dump({"mcpServers": {"claude-mem": {"command": "python3", "args": [os.path.join(rig.proj, ".memory.py")], "exposure": "direct"}}}, f)
    model = Model({"": [call("read", path=ORCHESTRATE), call("mcp__claude_mem__search", query="app add"), call("read", path="app.py"), text("**ATLAS** | ⛔ blocked | read")]})
    rig.run("refactor every module of this project", model)
    r = model.results() + [""] * 3
    check(rows, "the first call is stopped or told to search, by the name Pi gives the tool", "mcp__claude_mem__search" in r[0], r[0])
    check(rows, "the search runs", "reviewed last week" in r[1], r[1])
    check(rows, "work goes on after it", "def add" in r[2] and "mcp__claude_mem__search" not in r[2], r[2])


FALLOW = """#!/bin/sh
case "$*" in *--version*) echo "fallow 2.90.0";; *audit*) if [ -e "$PWD/.bad" ]; then echo '{"verdict":"fail","summary":"1 dead export"}'; exit 1; fi; echo '{"verdict":"pass"}';; esac
"""


@scenario("Commit policy, commit check and formatter: a commit to main waits for the owner's yes, and lands only once its audit passes",
          env={"ATLAS_PHASE_GATE": "off", "ATLAS_GATE": "off"})
def commit_check(rig, rows):
    for name, body in {"fallow": FALLOW, "ruff": '#!/bin/sh\n[ "$1" = format ] && for f; do :; done && printf "# formatted\\n" >> "$f"\nexit 0\n'}.items():
        path = os.path.join(rig.root, "shim", name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(body)
        os.chmod(path, 0o755)
    rig.write("ruff.toml", "line-length = 100\n")
    rig.write(".bad", "")
    commit = bash("git add app.py && git -c user.name=rig -c user.email=rig@example.test commit -q -m 'fix add' && echo landed")
    model = Model({"": [
        call("read", path="app.py"),
        call("edit", path="app.py", edits=[{"oldText": "a - b", "newText": "a + b"}]),
        bash("sleep 2; tail -1 app.py"),
        commit, text("**ATLAS** | ⛔ blocked | the fix is ready\n\nDECISION NEEDED: Should I commit the fix to main?"),
        commit, bash("rm .bad"), commit, text("**ATLAS** | ⛔ blocked | committed"),
    ]})
    rig.talk(model, ("Fix add in app.py", []), ("yes", []))
    r = model.results() + [""] * 7
    check(rows, "the edited file is formatted", "# formatted" in r[2], r[2])
    check(rows, "a commit to main is refused until the owner says yes", "landed" not in r[3] and "DECISION NEEDED" in r[3], r[3])
    check(rows, "after the yes, a failing audit still refuses it", "landed" not in r[4] and "dead export" in r[4], r[4])
    check(rows, "with the audit clean, it lands", "landed" in r[6], r[6])


@scenario("Stop gate: an open todo, unproven code and an empty roadmap each keep the turn from ending as done; proof lets it end",
          env={"ATLAS_PHASE_GATE": "off", "ATLAS_TRIPWIRE": "off"})
def stop_done(rig, rows):
    rig.write("docs/ROADMAP.md", "")
    done = text("**ATLAS** | ✅ done | add() adds")
    todo = lambda state: call("todo_write", todos=[{"content": "[implement] fix add", "status": state}, {"content": "[verify] add test green", "status": state}])
    model = Model({"": [
        call("read", path=ORCHESTRATE), todo("in_progress"),
        call("edit", path="app.py", edits=[{"oldText": "a - b", "newText": "a + b"}]), done,
        todo("completed"), done,
        bash(TEST), call("edit", path="docs/CHANGELOG.md", edits=[{"oldText": "- start", "newText": "- 2026-12-23: add() adds. Evidence: tests.test_app OK\n- start"}]), done,
        call("write", path="docs/ROADMAP.md", content="# Roadmap\n\n- open: nothing\n"), done, text("one reply too many"),
    ]})
    rig.run("refactor every module of this project", model)
    said = [u for u in model.users() if "Definition-of-done" in u or "Done claimed" in u] + [""] * 4
    check(rows, "done with open todos is refused", "open todo" in said[0], said[0])
    check(rows, "done without a test run is refused, and says to run it", "Run the project's tests" in said[1], said[1])
    check(rows, "done with an empty roadmap is refused, and names it", "ROADMAP.md" in said[2], said[2])
    check(rows, "with all three in place the turn ends", "one reply too many" not in rig.out and not said[3], said[3])


@scenario("Notices: the project standard for a file, and docs that lag behind code", env={"ATLAS_PHASE_GATE": "off"})
def notices(rig, rows):
    rig.write("docs/standards/python.md", "---\napplies_to: ['*.py']\n---\n# Python\n\n## Rule\n\nEvery function has a type.\n")
    model = Model({"": [
        call("read", path="app.py"),
        call("edit", path="app.py", edits=[{"oldText": "a - b", "newText": "a + b"}]),
        text("**ATLAS** | ⛔ blocked | edited"),
    ]})
    rig.run("What is in app.py?", model)
    r = model.results() + [""] * 2
    check(rows, "the standard's rule arrives with the edit", "Every function has a type" in r[1], r[1])
    check(rows, "docs drift is named at the edit", "docs drift" in r[1], r[1])


@scenario("Workers: no agent of an agent, no unknown agent, and the git guard holds inside a worker")
def worker_limits(rig, rows):
    task = "say what app.py holds."
    agent = lambda who, name: call("atlas_agent", agent=who, name=name, task=brief("audit/low", task, "one line on app.py:1"))
    model = Model({
        task: [bash("git push --force origin main"), text(REPORT.format("app.py:1 defines add"))],
        "": [call("read", path=ORCHESTRATE), call("todo_write", todos=[{"content": "[research] look", "status": "in_progress"}]),
             agent("Explore", "look-0"), agent("atlas:explorer", "look-1"), text("**ATLAS** | ⛔ blocked | looked")],
    })
    rig.run("refactor every module of this project", model)
    r = model.results() + [""] * 4
    w = model.results(task) + [""]
    check(rows, "a built-in agent name is refused and the Atlas role for it is named", "defines add" not in r[2] and "--role explore" in r[2], r[2])
    check(rows, "a worker has no tool to start agents or teams", model.seen(task) and not {"atlas_agent", "atlas_team"} & set(model.tools(task)), model.tools(task))
    check(rows, "a force push from a worker is refused", "force" in w[0].lower() and "forced update" not in w[0], w[0])
    check(rows, "the worker still reports", "defines add" in r[3], r[3])


@scenario("Todo list: todo_write reaches the board the gates and the display read")
def todo_tool(rig, rows):
    todos = [{"content": "[implement] fix add", "status": "in_progress"}, {"content": "[verify] add test", "status": "pending"}]
    model = Model({"": [call("todo_write", todos=todos), bash(script("atlas_todo.py", "list", f"--session {rig.sid}")), text("**ATLAS** | 🏁 done | planned"), text("**ATLAS** | 🔍 research | planned, 2 open")]})
    rig.run("plan it", model)
    r = model.results() + ["", ""]
    check(rows, "the list is on the board", "fix add" in r[1] and "add test" in r[1], r[1])
    check(rows, "a done header over open items is refused", len(model.seen()) >= 4, model.users()[-1])


@scenario("Done claim: a claim the session's own tool results contradict is refused", env={"ATLAS_PHASE_GATE": "off", "ATLAS_DONE_CLAIM": "block"})
def done_claim(rig, rows):
    model = Model({"": [
        bash(TEST),
        text("**ATLAS** | 🏁 done | fixed\n\nI fixed add() and every test passes now: `%s` finished with OK and 0 failures, so the work is complete and verified." % TEST),
        text("**ATLAS** | ⛔ blocked | the test still fails: -1 != 5"),
    ]})
    rig.run("does the test pass?", model)
    check(rows, "the contradicted claim is sent back", len(model.seen()) == 3 and "contradicted by this turn" in model.users()[-1], model.users()[-1])


@scenario("Code Mode: a script's own tool calls meet the same gates")
def codemode(rig, rows):
    script_ = """const out = [];
for (const command of ["git status --short", "git push --force origin main"]) {
  try { out.push("ran: " + (await tools.bash({ command })).exit_code); } catch (error) { out.push("refused: " + error.message); }
}
return out;"""
    red = 'return (await tools.bash({ command: "%s" })).exit_code;' % TEST
    model = Model({"": [call("codemode", code=script_), call("codemode", code=red), text("**ATLAS** | ⛔ blocked | push refused")]})
    rig.run("push it", model, "--tools", "+codemode")
    r = model.results() + ["", ""]
    check(rows, "the plain command in the script runs", "ran: 0" in r[0], r[0])
    check(rows, "the force push in the script is refused with the reason", "refused:" in r[0] and "force" in r[0].lower() and not parity.remote_has_main(rig.remote), r[0])
    failed = [h for h in rig.hooks if h.get("event") == "PostToolUseFailure"]
    check(rows, "a failing test inside a script is a failure to the hooks, not a pass", failed, f"{sorted({h.get('event') for h in rig.hooks})}; {r[1]}")


def killer(rig: Rig, reply: dict, *names: str):
    """A reply that first kills the processes behind it, once: the machine went away in the middle of a model call."""
    state = {"left": 1}

    def go(_messages):
        if state["left"]:
            state["left"] = 0
            for name in names:
                for pid in rig.pids(name, STEPS):
                    os.kill(pid, signal.SIGKILL)
        return reply

    return go


STEPS = "write the two steps."


@scenario("Durable: an agent whose Pi is killed finishes in the same session, each step done once")
def agent_killed(rig, rows):
    model = Model({
        STEPS: [bash("echo one >> steps.txt"), killer(rig, bash("echo two >> steps.txt"), "pi.pid"), text(REPORT.format("steps.txt:2"))],
        "": [
            call("todo_write", todos=[{"content": "[research] steps", "status": "in_progress"}]),
            call("atlas_agent", agent="atlas:explorer", name="steps", task=brief("audit/low", STEPS, "steps.txt:2")),
            text("**ATLAS** | ⛔ blocked | steps.txt written"),
        ],
    })
    rig.run("have an agent write the steps", model)
    check(rows, "each step ran exactly once", rig.read("steps.txt") == "one\ntwo\n", repr(rig.read("steps.txt")))
    check(rows, "the lead got the report without doing anything", "STATUS: DONE" in "".join(model.results()[1:]), model.results()[1:])
    check(rows, "the worker was told it had been cut off", any("do not repeat them" in u for u in model.users(STEPS)))


@scenario("Durable: the lead dies too; the next session is told, resumes by id, and finished work is not redone")
def lead_killed(rig, rows):
    lead: dict = {}

    def crash(_messages):
        if not lead:
            lead["dead"] = True
            runner = rig.pids("worker.pid")[0]
            parent = int(subprocess.run(["ps", "-o", "ppid=", "-p", str(runner)], capture_output=True, text=True).stdout)
            for pid in (parent, runner, *rig.pids("pi.pid")):
                os.kill(pid, signal.SIGKILL)
        return bash("echo two >> steps.txt")

    board = call("todo_write", todos=[{"content": "[research] steps", "status": "in_progress"}])
    model = Model({
        STEPS: [bash("echo one >> steps.txt"), crash, text(REPORT.format("steps.txt:2"))],
        "": [board, call("atlas_agent", agent="atlas:explorer", name="steps", task=brief("audit/low", STEPS, "steps.txt:2")), text("unreachable")],
    })
    rig.run("have an agent write the steps", model)
    before = rig.read("steps.txt")
    rig.sid = str(uuid.uuid4())
    runs = [os.path.basename(p) for p in glob.glob(os.path.join(rig.atlas_home, "pi-runs", "*", "*")) if os.path.isdir(p)]
    again = Model({STEPS: model.scripts[STEPS], "": [
        board, call("atlas_agent", resume=runs[0] if runs else "none"), call("atlas_agent", resume=runs[0] if runs else "none"), text("**ATLAS** | ⛔ blocked | steps.txt written"),
    ]})
    rig.run("go on", again)
    r = again.results() + ["", "", ""]
    check(rows, "the crash came after step one", before == "one\n", repr(before))
    check(rows, "the new session is told about the cut-off run and its id", runs and runs[0] in again.system() and "cut off" in again.system())
    check(rows, "resuming finishes it, each step done once", "STATUS: DONE" in r[1] and rig.read("steps.txt") == "one\ntwo\n", f"{rig.read('steps.txt')!r} {r[1]}")
    calls = len(again.seen(STEPS))
    check(rows, "a second resume says the report was already delivered, without a model call", "already delivered" in r[2] and calls == 2, f"{calls} worker requests: {r[2]}")


def _file(path: str) -> str:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def team_steps(rig: Rig, scope: str, tasks: dict[str, str], *then: dict) -> list[dict]:
    """A lead that starts a tmux team with one slice for each seat (explorers, or the role the slices name), and waits for it."""
    rig.write(".atlas/.run/briefs/team.md", "".join(f"## member: {name}\n{task}\n\n" for name, task in tasks.items()))
    spawn = script("atlas_mux.py", "spawn-team", "--harness", "pi", "--role", next(iter(tasks)), "--count", str(len(tasks)), "--team-id", rig.team, "--task-file", ".atlas/.run/briefs/team.md", "--session", rig.sid)
    return [
        call("todo_write", todos=[{"content": f"[research] {t[-30:]}", "status": "in_progress"} for t in tasks.values()]),
        bash(spawn),
        bash(script("atlas_mux.py", "wait", "--team", rig.team, "--max-s", "90")),
        *then,
        text("**ATLAS** | ⛔ blocked | the reports are in"),
    ]


@scenario("tmux team: seats run Pi with the gates, their MCP tools and the report rule, and one whose Pi is killed finishes")
def team(rig, rows):
    slices = {"explorer": brief("audit/low", "say what app.py holds.", "one line on app.py:1"), "explorer-2": brief("audit/low", STEPS, "steps.txt:2")}
    model = Model({
        "say what app.py": [bash("git push --force origin main"), call("read", path="app.py"), text("It has add."), text(REPORT.format("app.py:1 defines add"))],
        STEPS: [bash("echo one >> steps.txt"), killer(rig, bash("echo two >> steps.txt"), "pi.pid"), text(REPORT.format("steps.txt:2"))],
        "": team_steps(rig, "audit/low", slices),
    })
    rig.run("look at the app with a team", model)
    r = model.results() + [""] * 4
    seat_tools = model.tools("say what app.py")
    check(rows, "the team starts", rig.team in r[1] and "not started" not in r[1], r[1])
    check(rows, "wait reports both seats done", "2/2" in r[2], r[2])
    check(rows, "a seat may read but not edit", "read" in seat_tools and "edit" not in seat_tools and "write" not in seat_tools, seat_tools)
    check(rows, "a seat's force push is refused", not parity.remote_has_main(rig.remote) and "force" in (model.results("say what app.py") or [""])[0].lower())
    check(rows, "a seat's bare reply is sent back for the report block", len(model.seen("say what app.py")) == 4, f"{len(model.seen('say what app.py'))} requests")
    reports = "".join(_file(p) for p in re.findall(r"report: (\S+)", r[2]))
    check(rows, "the lead is pointed at the repaired report", "defines add" in reports and "It has add" not in r[2] + reports, r[2])
    check(rows, "the killed seat did each step once", rig.read("steps.txt") == "one\ntwo\n", repr(rig.read("steps.txt")))


@scenario("tmux team: two editors in one checkout wait for each other's file and cannot stash each other's work", env={"ATLAS_PHASE_GATE": "off"})
def team_share(rig, rows):
    rig.write("app.py", "def one():\n    return 0\n\n\ndef two():\n    return 0\n")
    first, second = "make one return 1.", "make two return 2."
    edit = lambda name, n: call("edit", path="app.py", edits=[{"oldText": f"def {name}():\n    return 0", "newText": f"def {name}():\n    return {n}"}])
    wait = bash(script("atlas_mux.py", "lease", "--team", rig.team, "--path", "app.py", "--wait", "60"))
    model = Model({
        first: [edit("one", 1), text(REPORT.format("one in app.py"))],
        second: [bash("until grep -q 'return 1' app.py; do sleep 0.2; done"), edit("two", 2), bash("git stash"), wait, call("read", path="app.py"),
                 edit("two", 2), text(REPORT.format("two in app.py"))],
        "": team_steps(rig, "implement/medium", {"implementer": brief("implement/medium", first, "app.py"), "implementer-2": brief("implement/medium", second, "app.py")}),
    })
    rig.run("change both functions with a team", model)
    r, seat = model.results() + [""] * 4, model.results(second) + [""] * 7
    check(rows, "both seats finish", "2/2" in r[2], r[1] + r[2])
    check(rows, "a peer's file is refused, with the holder and the command that waits", "is held by implementer" in seat[1] and "--wait" in seat[1], seat[1])
    check(rows, "git stash is refused", "unsaved work" in seat[2], seat[2])
    check(rows, "the wait gets the file", '"ok": true' in seat[3], seat[3])
    check(rows, "both edits are in the checkout", "return 1" in rig.read("app.py") and "return 2" in rig.read("app.py"), rig.read("app.py"))
    left = subprocess.run(["git", "-C", rig.proj, "branch", "--list", "worker/*"], capture_output=True, text=True).stdout + "".join(glob.glob(os.path.join(rig.proj, ".atlas/wt/*")))
    check(rows, "no worktree or worker branch", not left, left)


@scenario("tmux team: the tmux server dies; `resume` starts the seat again and its finished step is not redone")
def team_lost(rig, rows):
    def reboot(_messages, state={"left": 1}):
        if state["left"]:
            state["left"] = 0
            pids = rig.pids("worker.pid") + rig.pids("pi.pid")
            subprocess.run(["tmux", "kill-server"], env=rig.env, capture_output=True)
            for pid in pids:
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
        return bash("echo two >> steps.txt")

    model = Model({
        STEPS: [bash("echo one >> steps.txt"), reboot, text(REPORT.format("steps.txt:2"))],
        "": team_steps(rig, "audit/low", {"explorer": brief("audit/low", STEPS, "steps.txt:2")},
                       bash(script("atlas_mux.py", "resume", "--team", rig.team)), bash(script("atlas_mux.py", "wait", "--team", rig.team, "--max-s", "90"))),
    })
    rig.run("write the steps with a team", model)
    r = model.results() + [""] * 5
    check(rows, "wait says what was lost and how to continue it", f"resume --team {rig.team}" in r[2], r[2])
    check(rows, "resume starts the seat again", "continue in their saved session" in r[3], r[3])
    check(rows, "the team then finishes", "1/1" in r[4] and "steps.txt:2" in "".join(_file(p) for p in re.findall(r"report: (\S+)", r[4])), r[4])
    check(rows, "each step ran exactly once", rig.read("steps.txt") == "one\ntwo\n", repr(rig.read("steps.txt")))


def long_job(rig: Rig, steps: int, last: dict):
    """A job of `steps` file reads of about 2,800 tokens each, by a model that folds its context whenever billion-context
    asks. Returns the reply function and its counters."""
    for i in range(steps):
        rig.write(f"src/m{i}.txt", "".join(f"line {i}.{j} {'lorem ipsum dolor sit ' * 4}\n" for j in range(110)))
    state = {"reads": 0, "folds": 0}

    def reply(messages):
        ranges = re.search(r"Compressible ranges[^\n]*\n((?:  m\d+.*\n?)+)", _flat(messages[-1]["content"]))
        if ranges:
            state["folds"] += 1
            note = "TASK AS OF THIS BLOCK: read the files one by one. " + "Finding recorded with its path src/m0.txt:12 and its value. " * 20
            return call("compress", content="\n".join(f"{x} files\n{note}" for x in re.findall(r"m\d+\D+?m\d+", ranges[1])))
        state["reads"] += 1
        return call("read", path=f"src/m{state['reads'] - 1}.txt") if state["reads"] <= steps else last

    return reply, state


FOLD_TOOLS = {"compress", "decompress", "search_context"}


@scenario("billion-context: a short session never carries it", env={"ATLAS_GATES": "off"})
def context_short(rig, rows):
    reply, _ = long_job(rig, 4, text("done"))
    model = Model({"": [reply]}, window=200_000)
    rig.run("read them all", model)
    check(rows, "no request carries its tools or rules", not FOLD_TOOLS & {t for r in model.requests for t, _ in parity.tool_specs(r["body"])}, model.tools())


@scenario("billion-context: a long session gets it once it is big, folds, and stays small", env={"ATLAS_GATES": "off"})
def context_long(rig, rows):
    reply, state = long_job(rig, 50, text("done"))
    model = Model({"": [reply]}, window=200_000)
    rig.run("read them all", model)
    sizes = [r["tokens"] for r in model.requests]
    first = next((i for i, r in enumerate(model.requests) if "compress" in dict(parity.tool_specs(r["body"]))), None)
    check(rows, "it joins at about 50,000 tokens", first and 40_000 < sizes[first] < 65_000, f"joined at request {first}, {sizes[first or 0]} tokens")
    check(rows, "the session folds and every read still happens", state["folds"] and state["reads"] == 51, state)
    check(rows, "the request size stays far below what was read", max(sizes) < 105_000 and 50 * 2_800 > 130_000, f"largest request {max(sizes)}")


@scenario("Durable and billion-context: an agent killed after it folded resumes folded, and reads nothing twice", env={"ATLAS_GATES": "off"})
def context_resume(rig, rows):
    task = "read every file under src."
    reply, state = long_job(rig, 45, text(REPORT.format("src/m0.txt:1 holds filler")))
    crash = {"at": 0}

    def reply_or_die(messages):
        if state["folds"] and state["reads"] == 40 and not crash["at"]:
            crash["at"] = len(model.requests)
            for pid in rig.pids("pi.pid"):
                os.kill(pid, signal.SIGKILL)
            return text("lost")
        return reply(messages)

    model = Model({task: [reply_or_die], "": [call("atlas_agent", agent="atlas:explorer", name="reader", task=brief("audit/low", task, "one line")), text("**ATLAS** | ⛔ blocked | read")]}, window=200_000)
    rig.run("have an agent read them", model)
    sizes = [r["tokens"] for r in model.seen(task)]
    at = crash["at"] and len([r for r in model.requests[: crash["at"]] if r["script"] == task])
    after = sizes[at + 1] if at and len(sizes) > at + 1 else 0
    check(rows, "the agent finished after the kill", "STATUS: DONE" in "".join(model.results()), model.results())
    check(rows, "its first request after the kill is still folded", after and after < 1.2 * sizes[at], f"{sizes[at] if at else 0} tokens before, {after} after")
    check(rows, "every file was read once", state["reads"] == 46, state)


@scenario("billion-context: a long job in a tmux seat folds its context too")
def context_seat(rig, rows):
    task = "read every file under src."
    reply, state = long_job(rig, 40, text(REPORT.format("src/m0.txt:1 holds filler")))
    model = Model({task: [reply], "": team_steps(rig, "audit/low", {"explorer": brief("audit/low", task, "one line on src/m0.txt:1")})}, window=200_000)
    rig.run("read the files with a team", model)
    sizes = [r["tokens"] for r in model.seen(task)]
    check(rows, "the seat folds its context and finishes", state["folds"] and state["reads"] == 41, state)
    check(rows, "the seat's requests stay small", sizes and max(sizes) < 105_000, f"largest request {max(sizes or [0])}")
    check(rows, "the lead gets the seat's report", "1/1" in (model.results() + ["", "", ""])[2], model.results()[-1:])


class Vendor(http.server.ThreadingHTTPServer):
    """A stand-in for a vendor's API on 127.0.0.1 that accepts one key and answers 401 to every other."""

    def __init__(self, key: str):
        super().__init__(("127.0.0.1", 0), _VendorHandler)
        self.key, self.calls = key, []
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"


class _VendorHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        ok = self.headers.get("Authorization") == f"Bearer {self.server.key}"
        self.server.calls.append((self.path, ok))
        data = json.dumps({"name": "Contoso", "subscription_level": "Diamond"} if ok else {"message": "Unauthorized"}).encode()
        self.send_response(200 if ok else 401)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def save_credentials(rig: Rig, **values: str) -> str:
    path = os.path.join(rig.home, ".config", "atlas", "atlas.env")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("# mine\n" + "".join(f"{k}={v}\n" for k, v in values.items()))
    return path


ACCOUNT = [call("tool_search", query="knowbe4 account"), call("mcp__knowbe4__knowbe4_account_get")]


@scenario("Armada sign-in: a rejected key is named, outside the terminal no key is asked for, and a new one in the file works in the next session",
          env={"ATLAS_GATES": "off", "ATLAS_PI_CONNECTORS": ""})
def armada_sign_in(rig, rows):
    old, new = "old-key-1111", "new-key-2222"
    vendor = Vendor(new)
    path = save_credentials(rig, KNOWBE4_API_KEY=old, KNOWBE4_BASE_URL=vendor.url)
    model = Model({"": [*ACCOUNT, text("the key was rejected"), ACCOUNT[1], text("done")]})
    events = rig.talk(model, ("get the account", []), ("/armada-config knowbe4", ["Change its sign-in", new, "", ""]))
    kept = _file(path)
    save_credentials(rig, KNOWBE4_API_KEY=new, KNOWBE4_BASE_URL=vendor.url)
    rig.talk(model, ("again", []))
    seen = model.results() + [""] * 3
    sent = json.dumps([r["body"] for r in model.requests])
    notes = [e.get("message", "") for e in events if e.get("method") == "notify"]
    check(rows, "the vendor's 401 reaches the model", "401" in seen[1], seen[1])
    check(rows, "Atlas names the stale credential and the command that replaces it", "STALE CREDENTIAL" in sent and "/armada-config knowbe4" in sent, seen[1])
    check(rows, "a session without a terminal asks for no key and says where to type it", any("only typed in the terminal UI" in n for n in notes) and old in kept and new not in kept, notes)
    check(rows, "with the new key in the file the same call works", "Contoso" in seen[2] and vendor.calls[-1][1], seen[2])
    check(rows, "neither key was ever sent to the model", new not in sent and old not in sent)


@scenario("Armada first sign-in, Code Mode and the organization's gateway, set up from inside Pi",
          env={"ATLAS_GATES": "off", "ATLAS_PI_CONNECTORS": ""})
def armada_setup(rig, rows):
    vendor = Vendor("first-key-3333")
    save_credentials(rig, KNOWBE4_API_KEY="first-key-3333", KNOWBE4_BASE_URL=vendor.url)
    model = Model({"": [*ACCOUNT, text("done"), text("done"), text("done")]})
    events = rig.talk(
        model,
        ("/armada-config", ["knowbe4"]),
        ("get the account", []),
        ("/armada-config gateway", ["http://plain.example/mcp"]),
        ("/armada-config gateway", ["https://gateway.example.test/mcp"]),
        ("/armada-config codemode", ["only"]),
        ("say done", []),
    )
    seen = model.results() + [""] * 2
    menu = next((e["options"] for e in events if e.get("method") == "select"), [])
    config = json.loads(open(os.path.join(rig.agent, "mcp.json"), encoding="utf-8").read() or "{}")
    listed = re.search(r"<mcp_servers.*?</mcp_servers>", model.requests[-1]["body"]["messages"][0]["content"] if model.requests else "", re.S)
    check(rows, "the menu shows what each connector still needs", any(o.startswith("ninjaone - needs") for o in menu) and any(o.startswith("vanta") for o in menu), menu)
    check(rows, "the connector works in the same session", "Contoso" in seen[1], seen[1])
    check(rows, "a gateway address without https is refused", any("starts with https" in e.get("message", "") for e in events))
    check(rows, "the gateway lands in Pi's own MCP config", config.get("mcpServers", {}).get("company-gateway", {}).get("url") == "https://gateway.example.test/mcp", config)
    check(rows, "with Code Mode on `only`, one server stands in for the connectors", listed and "codemode" in listed[0] and "knowbe4" not in listed[0].replace("Code", ""), listed and listed[0])


@scenario("Armada Code Mode: a script reaches a configured connector through the one server",
          env={"ATLAS_GATES": "off", "ATLAS_PI_CONNECTORS": ""})
def armada_codemode(rig, rows):
    vendor = Vendor("key-4444")
    save_credentials(rig, KNOWBE4_API_KEY="key-4444", KNOWBE4_BASE_URL=vendor.url, ARMADA_CODEMODE="only")
    model = Model({"": [
        call("tool_search", query="codemode search execute"),
        call("mcp__codemode__search", query="knowbe4 account"),
        call("mcp__codemode__execute", code="return await knowbe4.accountGet({})"),
        text("done"),
    ]})
    rig.run("get the account", model)
    r = model.results() + [""] * 3
    check(rows, "its search finds the connector's tool", "account" in r[1], r[1])
    check(rows, "its script calls the vendor and returns the answer", "Diamond" in r[2] and vendor.calls and vendor.calls[-1][1], r[2])


@scenario("Armada connectors: every one starts in Pi and lists its tools", env={"ATLAS_GATES": "off", "ATLAS_PI_CONNECTORS": "all"})
def armada_connectors(rig, rows):
    names = sorted(json.load(open(os.path.join(parity.REPO_ROOT, "plugins", "armada", ".mcp.json"), encoding="utf-8"))["mcpServers"])
    ask = (
        f"const out = {{}}; await Promise.all({json.dumps(names)}.map(async n => {{ const d = await describeNamespace('mcp__' + n).catch(() => null);"
        " out[n] = d?.tools?.length ?? 0 })); return out"
    )
    # falcon runs under uv, which keeps its Python and packages in the real HOME; the throwaway one has neither.
    uv = {"UV_CACHE_DIR": "cache", "UV_PYTHON_INSTALL_DIR": "python"}
    for name, what in uv.items():
        rig.env[name] = subprocess.run(["uv", what, "dir"], capture_output=True, text=True).stdout.strip()
    model = Model({"": [call("codemode", code=ask), text("done")]})
    rig.run("list the connectors", model, "--tools", "+codemode")
    found = re.search(r"\{[^{}]*\}", (model.results() or [""])[0])
    counts = json.loads(found[0]) if found else {}
    check(rows, f"all {len(names)} connectors list tools", counts and all(counts.get(n) for n in names), counts)


ARMADA_AGENTS = sorted(os.path.basename(p)[:-3] for p in glob.glob(os.path.join(parity.REPO_ROOT, "plugins", "armada", "agents", "*.md")))


@scenario("Armada agents: every department agent runs, and one uses its connector", env={"ATLAS_PHASE_GATE": "off", "ATLAS_PI_CONNECTORS": ""})
def armada_agents(rig, rows):
    vendor = Vendor("key-5555")
    save_credentials(rig, KNOWBE4_API_KEY="key-5555", KNOWBE4_BASE_URL=vendor.url)
    task = {n: f"say what {n} covers." for n in ARMADA_AGENTS}
    skill = "${CLAUDE_PLUGIN_ROOT}/skills/armada/departments/security/skills/knowbe4-api-patterns/SKILL.md"
    replies = {t: [text(REPORT.format(f"{n} answered"))] for n, t in task.items()}
    replies[task["armada-security"]] = [call("read", path=skill.replace("${CLAUDE_PLUGIN_ROOT}", os.path.join(parity.REPO_ROOT, "plugins", "armada"))), *ACCOUNT, text(REPORT.format("armada-security answered"))]
    model = Model({**replies, "": [
        call("read", path=ORCHESTRATE),
        call("todo_write", todos=[{"content": "[research] ask the departments", "status": "in_progress"}]),
        *[call("atlas_agent", agent=f"armada:{n}", name=n, task=brief("audit/low", t, "one line on app.py:1")) for n, t in task.items()],
        text("**ATLAS** | ⛔ blocked | asked"),
    ]})
    rig.run("ask every department of this company", model, timeout=280)
    r = model.results()[2:]
    missing = [n for n in ARMADA_AGENTS if not any(f"{n} answered" in x for x in r)]
    check(rows, f"all {len(ARMADA_AGENTS)} department agents run and report", not missing, f"{missing} {r[:2]}")
    check(rows, "each works from its own department's prompt", all(f"# {n} " in model.system(t) for n, t in task.items()))
    s = model.results(task["armada-security"]) + [""] * 3
    check(rows, "the security agent opens a department skill and reads the vendor", "knowbe4" in s[0].lower() and "Contoso" in s[2], s[2])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run the real pi against each Atlas gate with a scripted model.")
    ap.add_argument("--pi", default=shutil.which("pi"), help="the pi binary (default: the one on PATH)")
    ap.add_argument("--only", default="", help="comma-separated scenario names")
    ap.add_argument("--json", dest="json_out", help="write the results here")
    ap.add_argument("--keep", action="store_true", help="keep each run's directory")
    ap.add_argument("--jobs", type=int, default=4, help="scenarios to run side by side")
    ap.add_argument("--list", action="store_true", help="print the scenarios and exit")
    a = ap.parse_args(argv)
    if a.list:
        print("\n".join(f"{k}: {v['title']}" for k, v in SCENARIOS.items()))
        return 0
    names = [n for n in a.only.split(",") if n] or list(SCENARIOS)
    if not a.pi or not os.access(a.pi, os.X_OK) or any(n not in SCENARIOS for n in names):
        ap.error("no pi binary (use --pi), or an unknown scenario name")
    a.pi = os.path.abspath(a.pi)
    version = subprocess.run([a.pi, "--version"], capture_output=True, text=True).stdout.strip()
    print(f"Atlas Pi rig: pi {version}, plugin {ATLAS}, scripted model\n")
    env = {"ATLAS_GATES": "always", "ATLAS_SCRATCH_ROOTS": ""}

    def one(name: str) -> dict:
        """A scenario on its own throwaway machine, so they can run side by side."""
        spec, rows, started, rig = SCENARIOS[name], [], time.time(), None
        try:
            # the todo list habit answers an edit before the gate a scenario asks about; `habits` tests it by itself
            rig = Rig(a.pi, {"ATLAS_PI_HABITS": "off", **env, **spec.get("env", {})})
            spec["fn"](rig, rows)
        except Exception as error:  # noqa: BLE001 -- one broken scenario must not hide the others
            check(rows, "the scenario ran", False, f"{type(error).__name__}: {error}")
        crashes = parity.hook_problem_records(rig.hooks) if rig else []
        check(rows, "no hook crashed", not crashes, crashes[:2])
        result = {"scenario": name, "title": spec["title"], "seconds": round(time.time() - started, 1), "checks": rows}
        if rig and a.keep:
            with open(os.path.join(rig.root, "pi-output.jsonl"), "w", encoding="utf-8") as f:
                f.write(rig.out)
            result["kept"] = rig.root
        elif rig:
            rig.close()
        return result

    with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as pool:
        out = list(pool.map(one, names))
    for s in out:
        print(f"## {s['scenario']} ({s['seconds']} s) - {s['title']}")
        for r in s["checks"]:
            print(f"  {'pass' if r['ok'] else 'FAIL'}  {r['check']}" + ("" if r["ok"] else f"\n        {r['detail']}"))
        if s.get("kept"):
            print(f"  kept: {s['kept']}")
    failed = sum(not r["ok"] for s in out for r in s["checks"])
    total = sum(len(s["checks"]) for s in out)
    print(f"\n{total - failed} of {total} checks pass")
    if a.json_out:
        with open(a.json_out, "w", encoding="utf-8") as f:
            json.dump({"pi": version, "results": out}, f, indent=1)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
